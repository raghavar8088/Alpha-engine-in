"""Bull-Run Stocks backtest (see PLAN.md, written before this ran). Usage:

    D:/NSE-Intraday-Research/env/Scripts/python.exe -I study.py        -> results.json (+ REPORT.md via report.py)

Runs app/services/bull_run/tech.py unchanged over every NSE stock, 2011-2026, in column chunks.
"""

from __future__ import annotations

import gc
import json
import math
import os
import sys
import time
from collections import defaultdict
from datetime import date

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))

import panel  # noqa: E402
from app.services.bull_run import tech as T  # noqa: E402

START = date(2016, 1, 1)
PERIODS = (("dev", "2016-2020", date(2016, 1, 1), date(2020, 12, 31)),
           ("val", "2021-2023", date(2021, 1, 1), date(2023, 12, 31)),
           ("hold", "2024-2026", date(2024, 1, 1), date(2026, 12, 31)))
HORIZONS = (("1w", 5), ("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252), ("2y", 504), ("3y", 756))
TARGETS = (10, 20, 30, 50, 100)
THRESHOLDS = (65, 70, 75, 80, 85)
DEFAULT_THR = 75
LIQ_CR = 1.0
COST_SIDE = 0.0025
SLIP_LIQ, SLIP_THIN, THIN_CR = 0.0010, 0.0030, 5.0
CHUNK = 400
FC_HORIZONS = (("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252), ("3y", 756))
FC_Q = (0.05, 0.10, 0.50, 0.90)
FC_MIN = 300


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def nifty50(dates):
    p = os.path.join(panel.SRC, "data/raw/yahoo/1d/IDX_NSEI.json")
    js = json.load(open(p, encoding="utf-8"))
    res = js["chart"]["result"][0] if "chart" in js else js
    ts = res["timestamp"]
    cl = res["indicators"]["quote"][0]["close"]
    from datetime import datetime, timezone, timedelta
    ist = timezone(timedelta(hours=5, minutes=30))
    m = {}
    for t, c in zip(ts, cl):
        if c:
            m[datetime.fromtimestamp(t, ist).date()] = float(c)
    out = np.full(len(dates), np.nan)
    last = np.nan
    keys = sorted(m)
    k = 0
    for i, d in enumerate(dates):
        while k < len(keys) and keys[k] <= d:
            last = m[keys[k]]
            k += 1
        out[i] = last
    return out


def sectors():
    import csv
    p = os.path.join(panel.SRC, "data/meta/nifty500_industry_snapshot_2026-11-05.csv")
    out = {}
    try:
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            sym = (r.get("Symbol") or r.get("symbol") or "").strip().upper()
            ind = (r.get("Industry") or r.get("industry") or "").strip()
            if sym:
                out[sym] = ind or "Other"
    except OSError:
        pass
    return out


def period_of(d):
    for k, _, a, b in PERIODS:
        if a <= d <= b:
            return k
    return None


def main():
    t0 = time.time()
    dates, syms, M, splices, ren = panel.build()
    Tn, N = len(dates), len(syms)
    log(f"panel {Tn} sessions x {N} stocks, {len(splices)} splices, {len(ren)} renames")
    for k in M:
        M[k] = M[k].astype(np.float32)
    gc.collect()
    wk = T.period_index([d.isocalendar()[:2] for d in dates])
    mo = T.period_index([(d.year, d.month) for d in dates])
    t_start = next(i for i, d in enumerate(dates) if d >= START)

    # pass 1: closes, RS raw, 3/6-month returns, volatility, liquidity
    Cf = np.full((Tn, N), np.nan, dtype=np.float32)
    RSr = np.full((Tn, N), np.nan, dtype=np.float32)
    R63 = np.full((Tn, N), np.nan, dtype=np.float32)
    R126 = np.full((Tn, N), np.nan, dtype=np.float32)
    VOL = np.full((Tn, N), np.nan, dtype=np.float32)
    LIQ = np.full((Tn, N), np.nan, dtype=np.float32)
    import pandas as pd
    for a in range(0, N, CHUNK):
        b = min(N, a + CHUNK)
        c = T.ffill(M["C"][:, a:b].astype(np.float64), 5)
        Cf[:, a:b] = c
        RSr[:, a:b] = T.rs_raw(c)
        with np.errstate(invalid="ignore", divide="ignore"):
            R63[:, a:b] = c / T.shift(c, 63) - 1
            R126[:, a:b] = c / T.shift(c, 126) - 1
            lr = np.log(c / T.shift(c, 1))
        VOL[:, a:b] = T.roll_std(lr, 252)
        tv = pd.DataFrame(np.where(np.isnan(M["C"][:, a:b]), np.nan, M["TV"][:, a:b] / 1e7))
        LIQ[:, a:b] = tv.fillna(0.0).where(~np.isnan(c)).rolling(63, min_periods=40).median().to_numpy(np.float32)
    log("pass 1 done")
    rs = T.rank_pct(RSr.astype(np.float64)).astype(np.float32)
    del RSr
    with np.errstate(all="ignore"):
        mk63 = np.nanmedian(R63, axis=1)
        mk126 = np.nanmedian(R126, axis=1)
    del R63, R126
    vt = np.full((Tn, N), -1, dtype=np.int8)
    for t in range(Tn):
        row = VOL[t]
        ok = ~np.isnan(row)
        if ok.sum() >= 30:
            q1, q2 = np.nanquantile(row[ok], [1 / 3, 2 / 3])
            vt[t] = np.where(ok, np.where(row <= q1, 0, np.where(row <= q2, 1, 2)), -1)
    del VOL
    gc.collect()
    log("rs, market medians, volatility terciles done")

    # pass 2: indicators, stages, scores per chunk
    STG = np.zeros((Tn, N), dtype=np.int8)
    BULL = np.full((Tn, N), np.nan, dtype=np.float32)
    AGE = np.full((Tn, N), -1, dtype=np.int16)
    BOL = np.full((Tn, N), np.nan, dtype=np.float32)      # breakout level carried 20 sessions
    FBO = np.zeros((Tn, N), dtype=bool)
    stage_dist = np.zeros((Tn, 10), dtype=np.int32)
    for a in range(0, N, CHUNK):
        b = min(N, a + CHUNK)
        O, H, L, C, V, traded = T.prepare(M["O"][:, a:b].astype(np.float64), M["H"][:, a:b].astype(np.float64),
                                          M["L"][:, a:b].astype(np.float64), M["C"][:, a:b].astype(np.float64),
                                          M["V"][:, a:b].astype(np.float64))
        I = T.indicators(O, H, L, C, V, wk=wk, mo=mo)
        r = rs[:, a:b].astype(np.float64)
        ST = T.stages(I, C, r)
        S = T.scores(I, ST, C, r, mk63, mk126)
        STG[:, a:b] = ST["stage"]
        BULL[:, a:b] = S["bull"]
        AGE[:, a:b] = np.clip(ST["run_age"], -1, 32000)
        bo = C > I["hi252_prev"]
        BOL[:, a:b] = T.ffill(np.where(bo, I["hi252_prev"], np.nan), 20)
        FBO[:, a:b] = S["fresh_bo"]
        for s in range(10):
            stage_dist[:, s] += (ST["stage"] == s).sum(axis=1)
        del O, H, L, C, V, traded, I, ST, S
        gc.collect()
        log(f"chunk {a}-{b} of {N}")
    del rs
    gc.collect()

    n50 = nifty50(dates)
    sect = sectors()
    LV = np.maximum.accumulate(np.where(~np.isnan(M["C"]), np.arange(Tn)[:, None], -1), axis=0)

    # forward returns of every stock from every session, for the median-stock benchmark
    fwd_med = {}
    for hk, h in HORIZONS:
        med = np.full(Tn, np.nan)
        for t in range(t_start, Tn - h):
            end = LV[t + h]
            ok = (end >= 0) & ~np.isnan(Cf[t])
            if ok.sum() < 30:
                continue
            e = Cf[end[ok], np.nonzero(ok)[0]]
            med[t] = np.nanmedian(e / Cf[t, ok] - 1)
        fwd_med[hk] = med
    log("median-stock forward returns done")

    def fwd(t, j, h):
        if t + h >= Tn:
            return None
        e = LV[t + h, j]
        if e < t:
            return None
        return float(Cf[e, j] / Cf[t, j] - 1)

    def event_row(t, j):
        c0 = float(Cf[t, j])
        out = {"t": t, "j": j, "stage": int(STG[t, j]), "bull": float(BULL[t, j]), "liq": float(LIQ[t, j])}
        for hk, h in HORIZONS:
            r = fwd(t, j, h)
            out[hk] = r
            out[hk + "_xm"] = None if r is None or np.isnan(fwd_med[hk][t]) else r - fwd_med[hk][t]
            out[hk + "_xn"] = None if r is None or t + h >= Tn or np.isnan(n50[t]) else r - (n50[t + h] / n50[t] - 1)
        end = min(Tn, t + 757)
        path_h = M["H"][t + 1:end, j].astype(np.float64)
        path_c = Cf[t + 1:end, j].astype(np.float64)
        full = t + 756 < Tn
        out["full3y"] = full
        p252 = path_c[:252]
        out["mdd1y"] = float(np.nanmin(p252) / c0 - 1) if len(p252) and not np.all(np.isnan(p252)) else None
        for x in TARGETS:
            hit = np.nonzero(path_h >= c0 * (1 + x / 100))[0]
            out[f"hit{x}"] = int(hit[0]) + 1 if len(hit) else None
        up = np.nonzero(path_h >= c0 * 1.20)[0]
        dn = np.nonzero(path_c <= c0 * 0.85)[0]
        u = up[0] if len(up) else 10 ** 6
        d = dn[0] if len(dn) else 10 ** 6
        out["acc"] = None if (u == d == 10 ** 6 and not full) else (u < d)
        if FBO[t, j] and not np.isnan(BOL[t, j]):
            lvl = float(BOL[t, j])
            nxt = Cf[t + 1:min(Tn, t + 21), j]
            out["bo"] = True
            out["false_bo"] = bool(len(nxt) and np.nanmin(nxt) < 0.95 * lvl)
        else:
            out["bo"] = False
        out["sector"] = sect.get(syms[j], "Outside NIFTY 500")
        return out

    def find_events(cond, gap=20):
        """first session of `cond` after `gap`+ sessions without it, from START"""
        prev = T.roll_any(T.shift(cond.astype(float), 1) > 0, gap)
        ev = cond & ~prev
        ev[:t_start] = False
        return ev

    liq_ok = LIQ >= LIQ_CR
    conf = np.isin(STG, (3, 4, 5, 6, 7))
    results = {"meta": {"sessions": Tn, "stocks": N, "first": dates[0].isoformat(), "last": dates[-1].isoformat(),
                        "events_from": START.isoformat(), "splices": len(splices), "renames": len(ren)}}

    # events
    ev_rows = {}
    for name, cond in (("Q", conf & (BULL >= DEFAULT_THR) & liq_ok),
                       ("E", (STG == 2) & (AGE == 0) & liq_ok)):
        ev = find_events(cond)
        tt_, jj_ = np.nonzero(ev)
        ev_rows[name] = [event_row(int(t), int(j)) for t, j in zip(tt_, jj_)]
        log(f"events {name}: {len(ev_rows[name])}")
    # C: first stage 3-7 session in each run
    seen = np.zeros(N, dtype=bool)
    cev = np.zeros((Tn, N), dtype=bool)
    for t in range(Tn):
        seen = np.where(AGE[t] == 0, False, seen)
        hit = conf[t] & (AGE[t] >= 0) & ~seen & liq_ok[t]
        cev[t] = hit
        seen |= conf[t] & (AGE[t] >= 0)
    cev[:t_start] = False
    tt_, jj_ = np.nonzero(cev)
    ev_rows["C"] = [event_row(int(t), int(j)) for t, j in zip(tt_, jj_)]
    log(f"events C: {len(ev_rows['C'])}")

    def summarise(rows):
        out = {"n": len(rows)}
        if not rows:
            return out
        for hk, _ in HORIZONS:
            v = np.array([r[hk] for r in rows if r[hk] is not None])
            xm = np.array([r[hk + "_xm"] for r in rows if r[hk + "_xm"] is not None])
            xn = np.array([r[hk + "_xn"] for r in rows if r[hk + "_xn"] is not None])
            if len(v) < 10:
                out[hk] = {"n": int(len(v))}
                continue
            sd = float(np.std(v))
            out[hk] = {"n": int(len(v)), "pos": round(float((v > 0).mean() * 100), 1),
                       "neg": round(float((v < 0).mean() * 100), 1),
                       "mean": round(float(v.mean() * 100), 2), "median": round(float(np.median(v) * 100), 2),
                       "max": round(float(v.max() * 100), 1), "min": round(float(v.min() * 100), 1),
                       "p10": round(float(np.quantile(v, 0.1) * 100), 1), "p90": round(float(np.quantile(v, 0.9) * 100), 1),
                       "mean_over_sd": round(float(v.mean() / sd), 3) if sd > 0 else None,
                       "x_median_stock": round(float(np.median(xm) * 100), 2) if len(xm) else None,
                       "x_median_stock_mean": round(float(xm.mean() * 100), 2) if len(xm) else None,
                       "beat_median_stock": round(float((xm > 0).mean() * 100), 1) if len(xm) else None,
                       "x_nifty50": round(float(np.median(xn) * 100), 2) if len(xn) else None,
                       "beat_nifty50": round(float((xn > 0).mean() * 100), 1) if len(xn) else None}
        md = np.array([r["mdd1y"] for r in rows if r["mdd1y"] is not None])
        out["mdd1y_median"] = round(float(np.median(md) * 100), 1) if len(md) else None
        out["mdd1y_worst"] = round(float(md.min() * 100), 1) if len(md) else None
        full = [r for r in rows if r["full3y"]]
        out["n_full3y"] = len(full)
        for x in TARGETS:
            hits = [r[f"hit{x}"] for r in full if r[f"hit{x}"] is not None]
            out[f"hit{x}"] = {"pct": round(len(hits) / len(full) * 100, 1) if full else None,
                              "median_sessions": int(np.median(hits)) if hits else None}
        acc = [r["acc"] for r in rows if r["acc"] is not None]
        out["accuracy_20_before_15"] = round(sum(acc) / len(acc) * 100, 1) if acc else None
        bos = [r for r in rows if r["bo"]]
        out["breakouts"] = len(bos)
        out["false_breakout_pct"] = round(sum(r["false_bo"] for r in bos) / len(bos) * 100, 1) if bos else None
        return out

    results["events"] = {}
    for name, rows in ev_rows.items():
        block = {"all": summarise(rows)}
        for pk, plabel, a, b in PERIODS:
            block[pk] = summarise([r for r in rows if a <= dates[r["t"]] <= b])
        if name == "Q":
            block["by_stage"] = {str(s): summarise([r for r in rows if r["stage"] == s]) for s in (3, 4, 5, 6, 7)}
            bands = ((75, 80), (80, 85), (85, 90), (90, 101))
            block["by_bull"] = {f"{lo}-{min(hi, 100)}": summarise([r for r in rows if lo <= r["bull"] < hi])
                                for lo, hi in bands}
            # size: median traded value terciles within each calendar year
            by_year = defaultdict(list)
            for r in rows:
                by_year[dates[r["t"]].year].append(r["liq"])
            cut = {y: np.quantile(v, [1 / 3, 2 / 3]) for y, v in by_year.items() if len(v) >= 3}
            size = {"small": [], "mid": [], "large": []}
            for r in rows:
                q = cut.get(dates[r["t"]].year)
                if q is None:
                    continue
                size["small" if r["liq"] <= q[0] else "mid" if r["liq"] <= q[1] else "large"].append(r)
            block["by_size"] = {k: summarise(v) for k, v in size.items()}
            secs = defaultdict(list)
            for r in rows:
                secs[r["sector"]].append(r)
            block["by_sector"] = {k: summarise(v) for k, v in sorted(secs.items(), key=lambda kv: -len(kv[1]))
                                  if len(v) >= 30}
            block["by_year"] = {str(y): summarise([r for r in rows if dates[r["t"]].year == y])
                                for y in range(START.year, dates[-1].year + 1)}
        results["events"][name] = block
    log("event summaries done")

    # threshold check
    thr = {}
    for th in THRESHOLDS:
        ev = find_events(conf & (BULL >= th) & liq_ok)
        tt_, jj_ = np.nonzero(ev)
        rows = []
        for t, j in zip(tt_, jj_):
            r = fwd(int(t), int(j), 126)
            if r is None or np.isnan(fwd_med["6m"][t]):
                continue
            rows.append((dates[t], r - fwd_med["6m"][t], r))
        per = {}
        for pk, _, a, b in PERIODS:
            x = np.array([e for d, e, _ in rows if a <= d <= b])
            raw = np.array([r for d, _, r in rows if a <= d <= b])
            per[pk] = {"n": int(len(x)), "median_x6m": round(float(np.median(x) * 100), 2) if len(x) else None,
                       "median_6m": round(float(np.median(raw) * 100), 2) if len(raw) else None,
                       "beat_pct": round(float((x > 0).mean() * 100), 1) if len(x) else None}
        thr[str(th)] = per
    better = [th for th in THRESHOLDS if th != DEFAULT_THR and all(
        (thr[str(th)][pk]["median_x6m"] or -1e9) > (thr[str(DEFAULT_THR)][pk]["median_x6m"] or -1e9) for pk, *_ in PERIODS)]
    results["thresholds"] = {"table": thr, "beats_75_in_all_periods": better,
                             "decision": (f"{better} beat 75 in all three periods" if better else
                                          "no threshold beat 75 in all three periods; 75 stays")}
    log("threshold check done")

    # stage validity: every stock-day (every 5th session), forward 3/6/12-month excess over the median stock
    sv = {}
    for s in range(1, 10):
        sv[str(s)] = {}
    for hk, h in (("3m", 63), ("6m", 126), ("1y", 252)):
        acc = defaultdict(list)
        for t in range(t_start, Tn - h, 5):
            end = LV[t + h]
            ok = (end >= t) & ~np.isnan(Cf[t]) & liq_ok[t]
            js = np.nonzero(ok)[0]
            r = Cf[end[js], js] / Cf[t, js] - 1 - fwd_med[hk][t]
            st = STG[t, js]
            for s in range(1, 10):
                m = st == s
                if m.any():
                    acc[s].append(r[m])
        for s in range(1, 10):
            v = np.concatenate(acc[s]) if acc[s] else np.array([])
            v = v[~np.isnan(v)]
            sv[str(s)][hk] = {"n": int(len(v)), "median_x": round(float(np.median(v) * 100), 2) if len(v) else None,
                              "mean_x": round(float(v.mean() * 100), 2) if len(v) else None,
                              "beat_pct": round(float((v > 0).mean() * 100), 1) if len(v) else None}
    results["stage_validity"] = sv
    results["stage_share_latest"] = {str(s): int(stage_dist[-1, s]) for s in range(10)}
    log("stage validity done")

    # executable version
    trades = []
    nbook = np.zeros(Tn)
    rbook = np.zeros(Tn)
    evQ = find_events(conf & (BULL >= DEFAULT_THR) & liq_ok)
    tt_, jj_ = np.nonzero(evQ)
    exit_cond = np.isin(STG, (8, 9))
    Of = np.where(np.isnan(M["O"]), Cf, M["O"])
    for t, j in sorted(zip(tt_.tolist(), jj_.tolist())):
        if t + 1 >= Tn or np.isnan(Of[t + 1, j]):
            continue
        k = t + 1
        while k < Tn - 1 and not exit_cond[k, j] and not np.isnan(Cf[k + 1, j]):
            k += 1
        slip = SLIP_THIN if LIQ[t, j] < THIN_CR else SLIP_LIQ
        ent = float(Of[t + 1, j]) * (1 + COST_SIDE + slip)
        closed = k < Tn - 1 and bool(exit_cond[k, j]) and not np.isnan(Of[k + 1, j])
        if closed:
            ex_px = float(Of[k + 1, j]) * (1 - COST_SIDE - slip)
            ex_t = k + 1
        else:
            ex_t = k
            ex_px = float(Cf[ex_t, j]) * (1 - COST_SIDE - slip)
            closed = k < Tn - 1
        ret = ex_px / ent - 1
        n50r = (n50[ex_t] / n50[t + 1] - 1) if not np.isnan(n50[t + 1]) and not np.isnan(n50[ex_t]) else None
        trades.append({"t": t + 1, "x": ex_t, "ret": ret, "days": ex_t - (t + 1), "open": not closed, "n50": n50r})
        # daily book contribution: entry open -> closes -> exit
        path = Cf[t + 1:ex_t + 1, j].astype(np.float64)
        if len(path) >= 1:
            prev = np.r_[ent, path[:-1]]
            dr = path / prev - 1
            dr[-1] = (ex_px / prev[-1] - 1) if len(prev) else 0
            rbook[t + 1:ex_t + 1] += np.nan_to_num(dr)
            nbook[t + 1:ex_t + 1] += 1
    tr = np.array([x["ret"] for x in trades])
    with np.errstate(invalid="ignore", divide="ignore"):
        book = np.where(nbook > 0, rbook / nbook, 0.0)
    eq = np.cumprod(1 + book[t_start:])
    yrs = (Tn - t_start) / 252
    n50_seg = n50[t_start:]
    n50_eq = n50_seg / n50_seg[0]
    dd = eq / np.maximum.accumulate(eq) - 1
    dd_n = n50_eq / np.fmax.accumulate(n50_eq) - 1
    def per_trades(rows):
        r = np.array([x["ret"] for x in rows])
        if not len(r):
            return {"n": 0}
        w, lo = r[r > 0], r[r <= 0]
        nn = np.array([x["ret"] - x["n50"] for x in rows if x["n50"] is not None])
        return {"n": int(len(r)), "win_pct": round(float((r > 0).mean() * 100), 1),
                "avg": round(float(r.mean() * 100), 2), "median": round(float(np.median(r) * 100), 2),
                "avg_win": round(float(w.mean() * 100), 2) if len(w) else None,
                "avg_loss": round(float(lo.mean() * 100), 2) if len(lo) else None,
                "profit_factor": round(float(w.sum() / -lo.sum()), 2) if len(lo) and lo.sum() < 0 else None,
                "median_days": int(np.median([x["days"] for x in rows])),
                "beat_nifty50_pct": round(float((nn > 0).mean() * 100), 1) if len(nn) else None,
                "median_x_nifty50": round(float(np.median(nn) * 100), 2) if len(nn) else None}
    results["executable"] = {
        "trades": per_trades(trades),
        "by_period": {pk: per_trades([x for x in trades if a <= dates[x["t"]] <= b]) for pk, _, a, b in PERIODS},
        "book": {"cagr": round(float(eq[-1] ** (1 / yrs) - 1) * 100, 2), "max_dd": round(float(dd.min() * 100), 1),
                 "nifty50_cagr": round(float(n50_eq[-1] ** (1 / yrs) - 1) * 100, 2),
                 "nifty50_max_dd": round(float(np.nanmin(dd_n) * 100), 1),
                 "sharpe": round(float(book[t_start:].mean() / book[t_start:].std() * math.sqrt(252)), 2),
                 "avg_positions": round(float(nbook[t_start:].mean()), 1),
                 "curve": [[dates[t_start + i].isoformat(), round(float(eq[i]), 4), round(float(n50_eq[i]), 4)]
                           for i in range(0, len(eq), 5)]},
        "costs": f"{COST_SIDE * 100:.2f}% a side + slippage {SLIP_LIQ * 100:.2f}% ({SLIP_THIN * 100:.2f}% under Rs {THIN_CR:g} Cr a day)",
    }
    log("executable done")

    # forecast quantiles: stage x volatility tercile
    fc = {"fit": "2016-2021", "test": "2022 onward", "groups": {}, "coverage": {}}
    split = next(i for i, d in enumerate(dates) if d >= date(2022, 1, 1))
    for hk, h in FC_HORIZONS:
        samples = defaultdict(lambda: ([], []))   # (t, logret)
        for t in range(t_start, Tn - h, 5):
            end = LV[t + h]
            ok = (end >= t) & ~np.isnan(Cf[t]) & liq_ok[t] & (STG[t] > 0) & (vt[t] >= 0)
            js = np.nonzero(ok)[0]
            if not len(js):
                continue
            lr = np.log(Cf[end[js], js] / Cf[t, js])
            for s_, v_, x in zip(STG[t, js], vt[t, js], lr):
                if not np.isnan(x):
                    g = samples[(int(s_), int(v_))]
                    g[0].append(t)
                    g[1].append(float(x))
        inside = below = total = 0
        test_end = date(2023, 12, 31) if hk == "3y" else date(2026, 12, 31)
        for key, (ts, xs) in samples.items():
            ts, xs = np.array(ts), np.array(xs)
            fit = xs[ts < split]
            test = xs[(ts >= split) & np.array([dates[t] <= test_end for t in ts])]
            if len(fit) >= FC_MIN and len(test):
                q05, q10, q50, q90 = np.quantile(fit, FC_Q)
                inside += int(((test >= q10) & (test <= q90)).sum())
                below += int((test < q05).sum())
                total += len(test)
            if len(xs) >= FC_MIN:
                q = np.quantile(xs, FC_Q)
                fc["groups"].setdefault(hk, {})[f"{key[0]}_{key[1]}"] = {
                    "n": int(len(xs)), **{str(p): round(float(v), 4) for p, v in zip(FC_Q, q)}}
        cov = inside / total * 100 if total else None
        bel = below / total * 100 if total else None
        fc["coverage"][hk] = {"test_n": total, "inside_10_90": round(cov, 1) if cov is not None else None,
                              "below_5": round(bel, 1) if bel is not None else None,
                              "pass": bool(cov is not None and 72 <= cov <= 88 and bel <= 9)}
        log(f"forecast {hk}: coverage {cov} below {bel}")
    results["forecast"] = fc
    results["runtime_s"] = round(time.time() - t0)
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=1, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o))
    log("wrote results.json")


if __name__ == "__main__":
    main()
