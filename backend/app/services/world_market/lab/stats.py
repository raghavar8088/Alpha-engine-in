"""Performance from FORWARD paper trades only (no backtest anywhere): one function turns a book's closed trades into
the leaderboard row, the daily table, the equity and drawdown curves, the monthly grid and the breakdowns."""

from __future__ import annotations

import math
from collections import defaultdict


def _r(x, d=2):
    try:
        x = float(x)
        return round(x, d) if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def daily(trades: list[dict], capital: float) -> list[dict]:
    """One row per IST day with a closed trade (the day a trade closes carries its whole result)."""
    by = defaultdict(list)
    for t in trades:
        by[t["day"]].append(t)
    eq = capital
    out = []
    for d in sorted(by):
        ts = by[d]
        net = sum(t["net_inr"] for t in ts)
        row = {"day": d, "trades": len(ts), "wins": sum(1 for t in ts if t["net_inr"] > 0),
               "losses": sum(1 for t in ts if t["net_inr"] <= 0), "gross_inr": _r(sum(t["gross_inr"] for t in ts)),
               "charges_inr": _r(sum(t["charges_inr"] for t in ts)), "funding_inr": _r(sum(t["funding_inr"] for t in ts)),
               "net_inr": _r(net), "open_equity": _r(eq), "return_pct": _r(net / eq * 100 if eq else 0, 4),
               "long_net": _r(sum(t["net_inr"] for t in ts if t["side"] > 0)),
               "short_net": _r(sum(t["net_inr"] for t in ts if t["side"] < 0))}
        eq += net
        row["equity"] = _r(eq)
        row["cum_return_pct"] = _r((eq / capital - 1) * 100, 4)
        out.append(row)
    return out


def curve(trades: list[dict], capital: float) -> list[dict]:
    """Equity after each closed trade with the drawdown from the running peak."""
    eq = peak = capital
    pts = []
    for t in sorted(trades, key=lambda x: x["exit_t"]):
        eq += t["net_inr"]
        peak = max(peak, eq)
        pts.append({"t": t["exit_t"], "equity": _r(eq), "dd_pct": _r((eq / peak - 1) * 100, 4)})
    return pts


def monthly(days: list[dict], capital: float) -> list[dict]:
    by = defaultdict(lambda: {"net_inr": 0.0, "trades": 0, "days": 0, "start": None})
    for d in days:
        m = by[d["day"][:7]]
        m["net_inr"] += d["net_inr"] or 0.0
        m["trades"] += d["trades"]
        m["days"] += 1
        if m["start"] is None:
            m["start"] = d["open_equity"]
    return [{"month": k, "net_inr": _r(v["net_inr"]), "trades": v["trades"], "days": v["days"],
             "return_pct": _r(v["net_inr"] / (v["start"] or capital) * 100, 3)} for k, v in sorted(by.items())]


def streaks(trades: list[dict]) -> dict:
    mw = ml = cw = cl = 0
    for t in sorted(trades, key=lambda x: x["exit_t"]):
        if t["net_inr"] > 0:
            cw, cl = cw + 1, 0
        else:
            cl, cw = cl + 1, 0
        mw, ml = max(mw, cw), max(ml, cl)
    return {"max_wins": mw, "max_losses": ml, "cur_wins": cw, "cur_losses": cl}


def summary(trades: list[dict], capital: float) -> dict:
    """The leaderboard numbers of one book."""
    n = len(trades)
    wins = [t for t in trades if t["net_inr"] > 0]
    losses = [t for t in trades if t["net_inr"] <= 0]
    gross = sum(t["gross_inr"] for t in trades)
    charges = sum(t["charges_inr"] for t in trades)
    fund = sum(t["funding_inr"] for t in trades)
    net = sum(t["net_inr"] for t in trades)
    gw, gl = sum(t["net_inr"] for t in wins), -sum(t["net_inr"] for t in losses)
    days = daily(trades, capital)
    cv = curve(trades, capital)
    dd = min((p["dd_pct"] for p in cv), default=0.0) or 0.0
    st = streaks(trades)
    aw = gw / len(wins) if wins else 0.0
    al = gl / len(losses) if losses else 0.0
    rs = [t["r"] for t in trades]
    return {
        "trades": n, "wins": len(wins), "losses": len(losses), "win_rate": _r(len(wins) / n * 100, 2) if n else None,
        "gross_inr": _r(gross), "charges_inr": _r(charges), "funding_inr": _r(fund), "net_inr": _r(net),
        "return_pct": _r(net / capital * 100, 4) if capital else None,
        "trading_days": len(days), "profit_days": sum(1 for d in days if (d["net_inr"] or 0) > 0),
        "loss_days": sum(1 for d in days if (d["net_inr"] or 0) <= 0),
        "avg_day_inr": _r(net / len(days)) if days else None,
        "avg_day_pct": _r(sum(d["return_pct"] or 0 for d in days) / len(days), 4) if days else None,
        "max_dd_pct": _r(dd, 3), "pf": _r(gw / gl, 3) if gl > 0 else (None if not wins else 999.0),
        "avg_win_inr": _r(aw), "avg_loss_inr": _r(al), "rr": _r(aw / al, 3) if al > 0 else None,
        "expectancy_r": _r(sum(rs) / n, 4) if n else None, "avg_r_win": _r(sum(r for r in rs if r > 0) / len(wins), 3) if wins else None,
        "max_wins": st["max_wins"], "max_losses": st["max_losses"], "cur_wins": st["cur_wins"], "cur_losses": st["cur_losses"],
        "long_trades": sum(1 for t in trades if t["side"] > 0), "short_trades": sum(1 for t in trades if t["side"] < 0),
        "long_net": _r(sum(t["net_inr"] for t in trades if t["side"] > 0)),
        "short_net": _r(sum(t["net_inr"] for t in trades if t["side"] < 0)),
        "avg_hold_min": _r(sum(t["hold_s"] for t in trades) / n / 60, 1) if n else None,
        "last_trade_t": max((t["exit_t"] for t in trades), default=None),
        "first_trade_t": min((t["entry_t"] for t in trades), default=None),
        "maker_share": _r(sum(1 for t in trades if t.get("maker_entry")) / n, 3) if n else None,
        "avg_slip_bp": _r(sum(t.get("slip_bp") or 0 for t in trades if not t.get("maker_entry")) /
                          max(1, sum(1 for t in trades if not t.get("maker_entry"))), 3),
    }


def breakdown(trades: list[dict], field: str) -> list[dict]:
    by = defaultdict(list)
    for t in trades:
        k = t.get(field)
        if field == "side":
            k = "long" if t["side"] > 0 else "short"
        by[k if k is not None else "unknown"].append(t)
    out = []
    for k, ts in by.items():
        net = sum(t["net_inr"] for t in ts)
        w = sum(1 for t in ts if t["net_inr"] > 0)
        gw = sum(t["net_inr"] for t in ts if t["net_inr"] > 0)
        gl = -sum(t["net_inr"] for t in ts if t["net_inr"] <= 0)
        out.append({"key": k, "trades": len(ts), "wins": w, "win_rate": _r(w / len(ts) * 100, 1), "net_inr": _r(net),
                    "charges_inr": _r(sum(t["charges_inr"] for t in ts)),
                    "pf": _r(gw / gl, 3) if gl > 0 else None, "avg_r": _r(sum(t["r"] for t in ts) / len(ts), 3)})
    return sorted(out, key=lambda r: -(r["net_inr"] or 0))


def flagged(s: dict, min_trades: int, max_pf: float) -> bool:
    return bool(s["trades"] >= min_trades and (s["pf"] is not None and s["pf"] < max_pf))


def diagnose(trades: list[dict]) -> list[dict]:
    """Why a strategy's forward record is losing, from its own trades (feeds the improvement proposals)."""
    n = len(trades)
    if n < 10:
        return []
    out = []
    charges = sum(t["charges_inr"] for t in trades)
    gross = sum(t["gross_inr"] for t in trades)
    if gross > 0 and gross - charges + sum(t["funding_inr"] for t in trades) <= 0:
        out.append({"code": "costs_eat_edge", "msg": f"gross Rs {gross:,.0f} but charges Rs {charges:,.0f}: costs remove the edge"})
    losers = [t for t in trades if t["net_inr"] <= 0]
    if losers:
        gave_back = [t for t in losers if (t.get("mfe_r") or 0) >= 1.0]
        if len(gave_back) / len(losers) >= 0.3:
            out.append({"code": "gave_back", "msg": f"{len(gave_back)} of {len(losers)} losers were 1R+ in profit first"})
    timeouts = [t for t in trades if t["reason"] == "time limit"]
    if len(timeouts) / n >= 0.4:
        out.append({"code": "timeouts", "msg": f"{len(timeouts)} of {n} trades ended on the time limit"})
    by_reg = breakdown(trades, "regime")
    bad = [r for r in by_reg if r["trades"] >= 5 and (r["net_inr"] or 0) < 0 and (r["pf"] or 0) < 0.6]
    good = [r for r in by_reg if r["trades"] >= 5 and (r["net_inr"] or 0) > 0]
    if bad and good:
        out.append({"code": "regime", "msg": "losing in " + ", ".join(r["key"] for r in bad) +
                    "; positive in " + ", ".join(r["key"] for r in good), "bad": [r["key"] for r in bad]})
    sides = breakdown(trades, "side")
    if len(sides) == 2:
        s0, s1 = sides
        if (s0["net_inr"] or 0) > 0 > (s1["net_inr"] or 0) and s1["trades"] >= 5:
            out.append({"code": "one_side", "msg": f"{s0['key']} side positive, {s1['key']} side negative", "bad_side": s1["key"]})
    return out
