"""Five-year backtest of the YouTube 100 gold strategies: the code the paper desk runs (yc_run.run, the same fill engine,
daily limits and forced exits), on spot XAUUSD minutes (g50_data.py), with the costs the paper books pay on Delta
Exchange (half-spread $0.02 + $0.10 slippage a fill + 0.0118% of price a side) and the desk ledger's sizing on a
Rs 10 lakh account: 1% of the account's money at risk a trade, the position never worth more than 20 times the account
(5% margin), profits and losses compounding.

The rules and numbers are the videos' (read/<video>.json, coded in g100_m*.py): nothing is fitted here, so no optimised version exists. Trades
count from 18 Oct 2021 (a year of bars before it only warms the indicators up).

    python -I g100_backtest.py [SID,SID,...] [--costs spot]   -> results/backtest.json (+ results/bt/<sid>.json)
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "youtube_gold_50_2026_12"))   # g50_data: the YouTube 50's data, shared

import numpy as np  # noqa: E402

import g50_data as GD  # noqa: E402

CAPITAL = 1_000_000.0
RISK = 0.01
MARGIN = 0.05                       # of the position's value: the desk's ledger caps a position at 20 x the money
MIN_TRADES = 100                    # fewer trades in five years = too thin a sample to rank
SESSIONS = (("Asia (17:00-03:00 New York)", 17 * 60, 3 * 60), ("London (03:00-08:00)", 3 * 60, 8 * 60),
            ("New York (08:00-17:00)", 8 * 60, 17 * 60))


def _regimes(m) -> dict:
    """Per gold day, known at the day's start: trend = the 60-day change of the daily close (bull > +5%, bear < -5%,
    else sideways); volatility = the 20-day average daily range as a share of price against its own 250-day median
    (high > 1.25 x, low < 0.8 x, else normal)."""
    d0, d1 = np.asarray(m.d0, np.int64), np.asarray(m.d1, np.int64)
    c = np.asarray(m.c, float)[d1 - 1]
    h = np.maximum.reduceat(np.asarray(m.h, float), d0)
    l = np.minimum.reduceat(np.asarray(m.l, float), d0)
    n = len(c)
    trend = np.full(n, "sideways", dtype=object)
    vol = np.full(n, "normal", dtype=object)
    rp = (h - l) / c
    for i in range(n):
        if i >= 61:
            ch = c[i - 1] / c[i - 61] - 1
            trend[i] = "bull" if ch > 0.05 else "bear" if ch < -0.05 else "sideways"
        if i >= 21:
            a = float(np.mean(rp[i - 20:i]))
            base = float(np.median(rp[max(0, i - 250):i]))
            vol[i] = "high" if a > 1.25 * base else "low" if a < 0.8 * base else "normal"
    return {"trend": trend, "vol": vol}


def _session(ny_min: int) -> str:
    for name, a, z in SESSIONS:
        if (a <= ny_min < z) if a < z else (ny_min >= a or ny_min < z):
            return name
    return SESSIONS[0][0]


def _bucket(rows: list) -> dict:
    """Trades, win rate, average R, profit factor and rupees of a list of (r_net, pnl)."""
    if not rows:
        return {"trades": 0}
    r = np.array([x[0] for x in rows])
    p = np.array([x[1] for x in rows])
    gw, gl = float(p[p > 0].sum()), float(-p[p < 0].sum())
    return {"trades": len(rows), "win_rate": round(100 * float((p > 0).mean()), 1), "avg_r": round(float(r.mean()), 3),
            "pf": round(gw / gl, 2) if gl > 0 else None, "pnl": round(float(p.sum()), 0)}


def account(trades, m, reg) -> dict:
    """The Rs 10 lakh account of one book, as the desk's ledger walks it (one position at a time)."""
    k0 = int(np.searchsorted(m.t, int(np.datetime64(GD.TEST_FROM).astype("datetime64[s]").astype(np.int64)), "left"))
    tr = [t for t in trades if t.entry_k >= k0 and not t.excluded]
    dates = np.asarray(m.date).astype("datetime64[D]")
    day_of = np.asarray(m.day)
    first_day = int(day_of[k0])
    n_days = m.n_days - first_day
    cash = CAPITAL
    day_pnl = np.zeros(n_days)
    rows = []
    gross = charges = 0.0
    capped = 0
    for t in sorted(tr, key=lambda x: (x.exit_k, x.entry_k)):
        unit = float(t.risk)
        frac = RISK
        cap = unit / (MARGIN * float(t.entry))            # risk share when the position is worth 20 x the money
        if cap < frac:
            frac, capped = cap, capped + 1
        pnl = frac * cash * float(t.r_net)
        g = frac * cash * float(t.r_gross)
        gross += g
        charges += g - pnl
        cash += pnl
        d = int(day_of[t.exit_k]) - first_day
        day_pnl[d] += pnl
        e_day = int(day_of[t.entry_k])
        rows.append({"r": float(t.r_net), "pnl": pnl, "exit_k": int(t.exit_k), "entry_k": int(t.entry_k), "side": int(t.side),
                     "reason": t.reason, "mins": int(t.rows_held), "trend": reg["trend"][e_day], "vol": reg["vol"][e_day],
                     "sess": _session(int(m.ny[t.entry_k])), "date": str(dates[e_day]), "cost_r": float(t.cost_r),
                     "year": str(dates[e_day])[:4]})
    n = len(rows)
    eq = CAPITAL + np.cumsum(day_pnl)
    prev = np.r_[CAPITAL, eq[:-1]]
    ret = np.divide(day_pnl, prev, out=np.zeros_like(day_pnl, dtype=float), where=prev > 0)   # 0 once an account is gone
    peak = np.maximum.accumulate(np.r_[CAPITAL, eq])[1:]
    dd = np.where(peak > 0, (peak - eq) / peak, 0.0)
    out = {"trades": n, "capital": CAPITAL, "equity": round(float(cash), 0), "net": round(float(cash - CAPITAL), 0),
           "gross": round(float(gross), 0), "charges": round(float(charges), 0),
           "return_pct": round(100 * (cash / CAPITAL - 1), 2), "capped_trades": capped, "days": int(n_days),
           "from": str(dates[first_day]), "to": str(dates[-1])}
    if not n:
        return {**out, "ranked": False}
    r = np.array([x["r"] for x in rows])
    p = np.array([x["pnl"] for x in rows])
    wins, losses = p > 0, p < 0
    gw, gl = float(p[wins].sum()), float(-p[losses].sum())
    streak_w = streak_l = cur_w = cur_l = 0
    for x in p:
        cur_w = cur_w + 1 if x > 0 else 0
        cur_l = cur_l + 1 if x < 0 else 0
        streak_w, streak_l = max(streak_w, cur_w), max(streak_l, cur_l)
    traded = day_pnl != 0
    years = n_days / 252.0
    sd = float(ret.std(ddof=1)) if n_days > 1 else 0.0
    neg = ret[ret < 0]
    dsd = float(np.sqrt(np.mean(neg ** 2))) if len(neg) else 0.0
    max_dd_rs = float(np.max(np.maximum.accumulate(np.r_[CAPITAL, eq])[1:] - eq)) if n_days else 0.0
    mdates = np.array([str(x)[:7] for x in dates[first_day:]])
    months, monthly = [], []
    for mo in sorted(set(mdates)):
        sel = mdates == mo
        i0 = int(np.flatnonzero(sel)[0])
        start = CAPITAL if i0 == 0 else float(eq[i0 - 1])
        months.append(mo)
        monthly.append(round(100 * (float(eq[np.flatnonzero(sel)[-1]]) / start - 1), 2) if start > 0 else 0.0)
    by_year = {}
    for y in sorted({x["year"] for x in rows}):
        ys = [(x["r"], x["pnl"]) for x in rows if x["year"] == y]
        sel = np.array([str(x)[:4] == y for x in dates[first_day:]])
        i0 = int(np.flatnonzero(sel)[0])
        start = CAPITAL if i0 == 0 else float(eq[i0 - 1])
        end = float(eq[np.flatnonzero(sel)[-1]])
        # an account already gone before the year has no return for it (None, shown as a dash)
        by_year[y] = {**_bucket(ys), "return_pct": round(100 * (end / start - 1), 2) if start > 0 else None}
    t_stat = float(r.mean() / (r.std(ddof=1) / math.sqrt(n))) if n > 1 and r.std(ddof=1) > 0 else 0.0
    out.update({
        "ranked": n >= MIN_TRADES,
        "wins": int(wins.sum()), "losses": int(losses.sum()), "win_rate": round(100 * float(wins.mean()), 1),
        "pf": round(gw / gl, 2) if gl > 0 else None, "avg_r": round(float(r.mean()), 3),
        "expectancy": round(float(p.mean()), 0), "t_stat": round(t_stat, 2),
        "avg_win_r": round(float(r[r > 0].mean()), 2) if (r > 0).any() else None,
        "avg_loss_r": round(float(r[r < 0].mean()), 2) if (r < 0).any() else None,
        "payoff": round(float(r[r > 0].mean() / -r[r < 0].mean()), 2) if (r > 0).any() and (r < 0).any() else None,
        "cost_r": round(float(np.mean([x["cost_r"] for x in rows])), 3),
        "max_dd_pct": round(100 * float(dd.max()), 2), "max_dd_rs": round(max_dd_rs, 0),
        "max_wins_row": int(streak_w), "max_losses_row": int(streak_l),
        "trading_days": int(traded.sum()), "profit_days": int((day_pnl > 0).sum()),
        "day_win_rate": round(100 * float((day_pnl > 0).sum() / max(traded.sum(), 1)), 1),
        "avg_day_pnl": round(float(day_pnl[traded].mean()), 0) if traded.any() else 0.0,
        "avg_day_ret_pct": round(100 * float(ret.mean()), 4),
        "avg_month_ret_pct": round(float(np.mean(monthly)), 2) if monthly else 0.0,
        "pos_months": int(sum(1 for x in monthly if x > 0)), "months": len(monthly),
        "cagr_pct": round(100 * ((cash / CAPITAL) ** (1 / years) - 1), 2) if cash > 0 and years > 0 else -100.0,
        "sharpe": round(float(ret.mean() / sd * math.sqrt(252)), 2) if sd > 0 else 0.0,
        "sortino": round(float(ret.mean() / dsd * math.sqrt(252)), 2) if dsd > 0 else 0.0,
        "recovery": round(float((cash - CAPITAL) / max_dd_rs), 2) if max_dd_rs > 0 else None,
        "avg_hold_min": round(float(np.mean([x["mins"] for x in rows])), 1),
        "trades_per_day": round(n / max(n_days, 1), 2),
        "by_year": by_year,
        "by_trend": {k: _bucket([(x["r"], x["pnl"]) for x in rows if x["trend"] == k]) for k in ("bull", "bear", "sideways")},
        "by_vol": {k: _bucket([(x["r"], x["pnl"]) for x in rows if x["vol"] == k]) for k in ("high", "normal", "low")},
        "by_session": {s[0]: _bucket([(x["r"], x["pnl"]) for x in rows if x["sess"] == s[0]]) for s in SESSIONS},
        "by_side": {"long": _bucket([(x["r"], x["pnl"]) for x in rows if x["side"] > 0]),
                    "short": _bucket([(x["r"], x["pnl"]) for x in rows if x["side"] < 0])},
        "exits": {k: int(sum(1 for x in rows if x["reason"] == k)) for k in sorted({x["reason"] for x in rows})},
        "month_labels": months, "monthly_pct": monthly,
    })
    # weekly equity points (Fridays' closes) for the curve; the drawdown curve is read off them
    wk = [i for i in range(n_days) if i == n_days - 1 or (dates[first_day + i].astype("datetime64[W]") != dates[first_day + i + 1].astype("datetime64[W]"))]
    out["curve"] = [[str(dates[first_day + i]), round(float(eq[i]), 0)] for i in wk]
    out["_rows"] = rows
    return out


def split_at(res: dict, published: str | None) -> dict:
    """Trades before and after the video's upload date: the rule was fixed in public on that day, so what came after
    is out of sample for the creator as well as for us."""
    rows = res.get("_rows") or []
    if not published or not rows:
        return {}
    pub = f"{published[:4]}-{published[4:6]}-{published[6:8]}" if len(published) == 8 and published.isdigit() else published
    before = [(x["r"], x["pnl"]) for x in rows if x["date"] < pub]
    after = [(x["r"], x["pnl"]) for x in rows if x["date"] >= pub]
    return {"published": pub, "before": _bucket(before), "after": _bucket(after)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    costs = args[args.index("--costs") + 1] if "--costs" in args else "desk"
    study = args[args.index("--study") + 1] if "--study" in args else "g100"
    skip = {a for i, a in enumerate(args) if i and args[i - 1] in ("--costs", "--study")}
    only = next((a for a in args if not a.startswith("--") and a not in skip), None)
    if study == "gv":
        sys.path.insert(0, str(HERE.parent / "youtube_gold_v2_2026_11"))
        import gv_strategies as ZS
        published = {}
    else:
        import g100_strategies as ZS
        published = getattr(ZS, "PUBLISHED", {})
    import yc_run as YR
    ids = only.split(",") if only else list(ZS.NEW)
    t0 = time.time()
    m = GD.market(costs)
    reg = _regimes(m)
    print("market", len(m.t), "rows", m.n_days, "days", m.notes, round(time.time() - t0, 1), "s", flush=True)
    out_dir = HERE / "results" / ("bt" if costs == "desk" else f"bt_{costs}")
    out_dir.mkdir(parents=True, exist_ok=True)
    cache: dict = {}
    summary = {}
    for sid in ids:
        t1 = time.time()
        try:
            tr, rej, S = YR.run(sid, "XAUUSD", m, cache)
        except Exception as e:  # noqa: BLE001
            print(sid, "FAILED", repr(e)[:200], flush=True)
            summary[sid] = {"error": repr(e)[:200]}
            continue
        res = account(tr, m, reg)
        res["signals"] = len(S)
        res["rejects"] = {k: int(v) for k, v in sorted(rej.items())}
        res["publication"] = split_at(res, published.get(sid))
        rows = res.pop("_rows", [])
        (out_dir / f"{sid}.json").write_text(json.dumps({"sid": sid, **res}, indent=None), encoding="utf-8")
        summary[sid] = {k: v for k, v in res.items() if k not in ("curve", "monthly_pct", "month_labels")}
        print(f"{sid}: {res['trades']} trades, {res['return_pct']}% net, PF {res.get('pf')}, avg R {res.get('avg_r')}, "
              f"max DD {res.get('max_dd_pct')}%, cost {res.get('cost_r')}R ({time.time() - t1:.0f} s)", flush=True)
        del rows
    name = "backtest.json" if costs == "desk" else f"backtest_{costs}.json"
    path = HERE / "results" / name
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() and only else {"strategies": {}}
    old.setdefault("strategies", {}).update(summary)
    old.update({"built": date.today().isoformat(), "costs": costs, "capital": CAPITAL, "risk": RISK, "margin": MARGIN,
                "from": str(GD.TEST_FROM), "to": str(np.asarray(m.date).astype("datetime64[D]")[-1]),
                "rows": int(len(m.t)), "data": m.notes, "min_trades": MIN_TRADES})
    path.write_text(json.dumps(old, indent=1), encoding="utf-8")
    print("written", path, round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
