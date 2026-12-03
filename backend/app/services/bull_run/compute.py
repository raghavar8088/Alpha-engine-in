"""The price side of one Bull-Run scan, run in its own short-lived process (job.py) so the memory it needs - ten years
of daily prices for every NSE stock - goes back to the system when it ends, never staying with the backend.

compute_tech returns every stock's technical picture at the latest session; chart series are written to disk here
(DATA_DIR/charts) rather than passed back.
"""

from __future__ import annotations

import math
import os
from collections import defaultdict
from datetime import date

import numpy as np

from app.services.bull_run import store
from app.services.bull_run import tech as T

WINDOW = int(os.getenv("BULL_RUN_WINDOW", "1000"))
CHUNK = 400
CHART_SESSIONS = 500
HORIZONS = (("r1d", 1), ("r1w", 5), ("r2w", 10), ("r1m", 21), ("r2m", 42), ("r3m", 63), ("r6m", 126), ("r1y", 252),
            ("r2y", 504), ("r3y", 756), ("r5y", 1260), ("r10y", 2520))


def _f(x, d=2):
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return round(v, d)


# ── technicals ──────────────────────────────────────


def compute_tech(M: dict, actions: dict, sector_of: dict, index_closes: dict, parent_ath: dict) -> dict:
    """Every stock's technical picture at the latest session: {symbol: {...}} plus a market header."""
    dates, syms = M["dates"], M["syms"]
    Tf, N = len(dates), len(syms)
    W = min(WINDOW, Tf)
    a0 = Tf - W
    # full-length closes and the cumulative adjustment factor (ones -> factor), then the window's other fields
    Cfull = np.array(M["C"], dtype=np.float64)
    fac = np.ones_like(Cfull)
    splices = T.adjust_arrays(dates, syms, [Cfull, fac], [], Cfull, actions)
    fw = fac[a0:]
    O = np.array(M["O"][a0:], dtype=np.float64) * fw
    H = np.array(M["H"][a0:], dtype=np.float64) * fw
    L = np.array(M["L"][a0:], dtype=np.float64) * fw
    V = np.array(M["V"][a0:], dtype=np.float64) / fw
    TV = np.array(M["TV"][a0:], dtype=np.float64)
    DL = np.array(M["DL"][a0:], dtype=np.float64)
    C = Cfull[a0:].copy()
    del fac, fw
    wdates = dates[a0:]
    traded_last = ~np.isnan(C[-1])
    Cf_full = T.ffill(Cfull, 5)
    # cross-sectional pieces on the window
    Cfw = Cf_full[a0:]
    rs = T.rank_pct(T.rs_raw(Cfw))
    with np.errstate(invalid="ignore", divide="ignore"):
        R63 = Cfw / T.shift(Cfw, 63) - 1
        R126 = Cfw / T.shift(Cfw, 126) - 1
        R21 = Cfw / T.shift(Cfw, 21) - 1
        lr = np.log(Cfw / T.shift(Cfw, 1))
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            mk63 = np.nanmedian(R63, axis=1)
            mk126 = np.nanmedian(R126, axis=1)
    # sector medians of the 3-month return, per session
    groups = defaultdict(list)
    for j, s in enumerate(syms):
        sec = sector_of.get(s)
        if sec:
            groups[sec].append(j)
    sector_rel = np.full(C.shape, np.nan)
    sec_stats = {}
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for sec, js in groups.items():
            if len(js) < 3:
                continue
            med = np.nanmedian(R63[:, js], axis=1)
            sector_rel[:, js] = R63[:, js] - med[:, None]
            med1 = np.nanmedian(R21[:, js], axis=1)
            sec_stats[sec] = {"n": len(js), "r3m": _f(med[-1] * 100), "r1m": _f(med1[-1] * 100),
                              "r1m_prev": _f(med1[-22] * 100) if W > 22 else None,
                              "r6m": _f(np.nanmedian(R126[-1, js]) * 100)}
    vol1y = np.nanstd(lr[-252:], axis=0) * math.sqrt(252) * 100
    okv = ~np.isnan(vol1y) & traded_last
    q1, q2 = (np.nanquantile(vol1y[okv], [1 / 3, 2 / 3]) if okv.sum() > 30 else (np.nan, np.nan))
    del R63, R126, R21, lr
    # delivery ratio and liquidity
    with np.errstate(invalid="ignore", divide="ignore"):
        dl20 = T.roll_mean(DL, 20, 0.5)
        dl60 = T.roll_mean(DL, 60, 0.5)
        dratio = dl20 / dl60
    tv_raw = np.where(np.isnan(C), np.nan, TV)
    wk = T.period_index([d.isocalendar()[:2] for d in wdates])
    mo = T.period_index([(d.year, d.month) for d in wdates])
    # index closes aligned to the window
    idx_arr = {}
    for name, m in index_closes.items():
        a = np.array([m.get(d.isoformat(), np.nan) for d in wdates], dtype=np.float64)
        idx_arr[name] = T.ffill(a[:, None], 5)[:, 0]

    out: dict[str, dict] = {}
    t = W - 1
    for a in range(0, N, CHUNK):
        b = min(N, a + CHUNK)
        Op, Hp, Lp, Cp, Vp, traded = T.prepare(O[:, a:b], H[:, a:b], L[:, a:b], C[:, a:b], V[:, a:b])
        I = T.indicators(Op, Hp, Lp, Cp, Vp, wk=wk, mo=mo)
        r = rs[:, a:b]
        ST = T.stages(I, Cp, r)
        SC = T.scores(I, ST, Cp, r, mk63, mk126, deliv=dratio[:, a:b], sector_rel=sector_rel[:, a:b])
        for jj in range(b - a):
            j = a + jj
            sym = syms[j]
            if not traded_last[j] and np.isnan(Cp[t, jj]):
                continue
            out[sym] = _stock(sym, j, jj, t, wdates, Cf_full, a0, Op, Hp, Lp, Cp, Vp, I, ST, SC, r, tv_raw, DL,
                              dratio, vol1y, q1, q2, idx_arr, parent_ath.get(sym), sector_rel, traded_last[j])
        del Op, Hp, Lp, Cp, Vp, traded, I, ST, SC
    # market regime (CAN SLIM's M): NIFTY 500 against its 50- and 200-day averages
    reg = None
    n500 = idx_arr.get("Nifty 500")
    if n500 is not None and np.sum(~np.isnan(n500)) >= 200:
        s50 = np.nanmean(n500[-50:])
        s200 = np.nanmean(n500[-200:])
        last = n500[~np.isnan(n500)][-1]
        reg = {"close": _f(last), "sma50": _f(s50), "sma200": _f(s200),
               "uptrend": bool(last > s200 and s50 > s200), "label": "Confirmed uptrend" if last > s200 and s50 > s200
               else "Under pressure" if last > s200 else "Downtrend"}
    header = {"as_of": wdates[-1].isoformat(), "sessions": W, "history_sessions": Tf, "first_day": dates[0].isoformat(),
              "splices": len(splices), "market": reg, "sectors": sec_stats}
    return {"stocks": out, "header": header, "fy_closes": _fy_closes(dates, syms, Cf_full)}


def _ret(Cf_full, a0, t, j, n):
    i = a0 + t
    if i - n < 0:
        return None
    a, b = Cf_full[i - n, j], Cf_full[i, j]
    if np.isnan(a) or np.isnan(b) or a <= 0:
        return None
    return _f((b / a - 1) * 100)


def _idx_ret(arr, n):
    if arr is None or len(arr) <= n:
        return None
    a, b = arr[-1 - n], arr[-1]
    if np.isnan(a) or np.isnan(b) or a <= 0:
        return None
    return (b / a - 1) * 100


def _stock(sym, j, jj, t, wdates, Cf_full, a0, O, H, L, C, V, I, ST, SC, rs, tv_raw, DL, dratio, vol1y, q1, q2,
           idx_arr, p_ath, sector_rel, traded_today) -> dict:
    c = float(C[t, jj])
    g = lambda k: _f(I[k][t, jj], 4)  # noqa: E731
    d: dict = {"close": _f(c), "traded_today": bool(traded_today), "date": wdates[t].isoformat()}
    prev = C[t - 1, jj] if t > 0 else np.nan
    d["chg1d"] = _f((c / prev - 1) * 100) if prev and not np.isnan(prev) else None
    for k, n in HORIZONS:
        d[k] = _ret(Cf_full, a0, t, j, n)
    stage = int(ST["stage"][t, jj])
    d["stage"] = stage
    d["stage_key"], d["stage_label"] = T.STAGES[stage]
    d["tt"] = int(ST["tt"][t, jj])
    d["tt_points"] = {k: bool(v[t, jj]) for k, v in ST["tt_points"].items()}
    for k in ("momentum", "technical", "volume_pv", "rs_score", "breakout", "sustain", "breakout_sustain", "bull"):
        d[k] = _f(SC[k][t, jj], 1)
    d["rs_rating"] = _f(rs[t, jj], 0)
    for k in ("rsi", "adx", "pdi", "mdi", "mfi", "macd", "macd_sig", "macd_hist", "atr", "ud_vol", "dist25", "rv",
              "sma20", "sma50", "sma100", "sma150", "sma200", "vwap20", "st", "bbw"):
        d[k] = g(k)
    d["st_up"] = bool(I["st_dir"][t, jj] > 0)
    d["atr_pct"] = _f(I["atr"][t, jj] / c * 100) if c else None
    d["macd_cross_up"] = bool(np.any((I["macd"][t - 9:t + 1, jj] > I["macd_sig"][t - 9:t + 1, jj]) &
                                     (I["macd"][t - 10:t, jj] <= I["macd_sig"][t - 10:t, jj]))) if t > 10 else False
    d["macd_bear"] = bool(I["macd"][t, jj] < I["macd_sig"][t, jj])
    d["bb_expansion"] = _f(I["bbw"][t, jj] / I["bbw_min120"][t, jj]) if I["bbw_min120"][t, jj] else None
    d["obv_up"] = bool(I["obv"][t, jj] > I["obv_sma20"][t, jj] > I["obv_sma50"][t, jj])
    d["obv_high"] = bool(I["obv"][t, jj] >= I["obv_max252"][t, jj] - 0.02 * abs(I["obv_max252"][t, jj]))
    v50 = I["vol50"][t, jj]
    d["rv5"] = _f(np.nanmean(V[t - 4:t + 1, jj]) / v50) if v50 and v50 > 0 else None
    d["ext50"] = _f(ST["ext50"][t, jj] * 100)
    d["ext200"] = _f(ST["ext200"][t, jj] * 100)
    d["sma200_slope"] = _f(ST["s200_slope"][t, jj] * 100)
    d["accel"] = bool(ST["accel"][t, jj])
    d["bear_div"] = bool(I["bear_div"][t, jj])
    d["below50"] = bool(c < I["sma50"][t, jj]) if not np.isnan(I["sma50"][t, jj]) else None
    d["weekly_up"] = bool(c > I["w10"][t, jj] and c > I["w30"][t, jj] and I["w30"][t, jj] > I["w30_prev"][t, jj]) \
        if not np.isnan(I["w30"][t, jj]) and not np.isnan(I["w30_prev"][t, jj]) else None
    d["monthly_up"] = bool(c > I["m10"][t, jj]) if not np.isnan(I["m10"][t, jj]) else None
    d["daily_up"] = bool(c > I["sma20"][t, jj] > I["sma50"][t, jj]) if not np.isnan(I["sma50"][t, jj]) else None
    d["ma_aligned"] = bool(c > I["sma20"][t, jj] > I["sma50"][t, jj] > I["sma100"][t, jj] > I["sma200"][t, jj]) \
        if not np.isnan(I["sma200"][t, jj]) else None
    d["hi52"] = _f(I["hi252"][t, jj])
    d["lo52"] = _f(I["lo252"][t, jj])
    d["from_hi52"] = _f((c / I["hi252"][t, jj] - 1) * 100) if I["hi252"][t, jj] else None
    win_hi = float(np.nanmax(H[:t + 1, jj])) if np.any(~np.isnan(H[:t + 1, jj])) else None
    ath = max([x for x in (win_hi, p_ath) if x], default=None)
    d["ath"] = _f(ath)
    d["from_ath"] = _f(min(0.0, (c / ath - 1) * 100)) if ath else None
    d["ath_basis"] = "full history" if p_ath else "since the store began"
    d["new_hi52"] = bool(np.any(H[max(0, t - 4):t + 1, jj] >= I["hi252_prev"][max(0, t - 4):t + 1, jj]))
    d["new_ath"] = bool(ath and np.nanmax(H[max(0, t - 4):t + 1, jj]) >= ath * 0.999)
    d["fresh_bo"] = bool(SC["fresh_bo"][t, jj])
    d["fresh_bo_vol"] = bool(SC["fresh_bo_vol"][t, jj])
    d["near_pivot"] = bool(SC["near_pivot"][t, jj])
    d["failed_bo"] = bool(SC["failed_bo"][t, jj])
    d["ex3_mkt"] = _f(SC["ex3"][t, jj])
    d["sector_rel_3m"] = _f(sector_rel[t, j] * 100) if not np.isnan(sector_rel[t, j]) else None
    for name, key in (("Nifty 50", "n50"), ("Nifty 500", "n500")):
        arr = idx_arr.get(name)
        for hk, n in (("3m", 63), ("6m", 126), ("1y", 252)):
            ir = _idx_ret(arr, n)
            sr = d.get("r" + hk)
            d[f"rs_{key}_{hk}"] = _f(sr - ir) if sr is not None and ir is not None else None
    tv = tv_raw[max(0, t - 62):t + 1, j]           # full-width arrays are indexed by j, chunk arrays by jj
    tvf = np.where(np.isnan(tv), 0.0, tv)
    d["tv_3m"] = _f(float(np.median(tvf))) if len(tvf) >= 20 else None
    d["notrade_3m"] = int(np.isnan(tv).sum())
    dl = DL[max(0, t - 19):t + 1, j]
    d["deliv_20d"] = _f(np.nanmean(dl)) if np.any(~np.isnan(dl)) else None
    d["deliv_ratio"] = _f(dratio[t, j])
    d["vol_1y"] = _f(vol1y[j] if vol1y.shape[0] > j else None)
    v = vol1y[j]
    d["vol_tercile"] = None if np.isnan(v) or np.isnan(q1) else int(0 if v <= q1 else 1 if v <= q2 else 2)
    # closes at the day's high on a near-band rise (an upper-circuit pattern), last 20 sessions
    seg = slice(max(1, t - 19), t + 1)
    rr = C[seg, jj] / C[seg.start - 1:t, jj] - 1
    d["circuit_days"] = int(np.sum((np.abs(C[seg, jj] - H[seg, jj]) < 1e-6) & (rr >= 0.048)))
    rvs = I["rv"][max(0, t - 9):t + 1, jj]
    if np.any(rvs >= 8):
        k = int(np.nanargmax(rvs))
        d["spike_day"] = wdates[max(0, t - 9) + k].isoformat()
        d["spike_rv"] = _f(rvs[k], 1)
    # run, structure, patterns
    stc = {k: v[:, jj] for k, v in ST.items() if isinstance(v, np.ndarray)}
    Ic = {k: v[:, jj] for k, v in I.items() if isinstance(v, np.ndarray) and v.ndim == 2}
    det = T.details(O[:, jj], H[:, jj], L[:, jj], C[:, jj], V[:, jj], t, ST["stage"][:, jj], stc, Ic)
    if "start_i" in det:
        si, pi = det["start_i"], det["peak_i"]
        d["run_start"] = wdates[si].isoformat()
        d["run_start_px"] = _f(det["start_px"])
        d["run_start_clipped"] = si <= 1
        d["run_peak"] = _f(det["peak_px"])
        d["run_peak_date"] = wdates[pi].isoformat()
        d["run_days"] = t - si
        d["run_cal_days"] = (wdates[t] - wdates[si]).days
        d["run_ret"] = _f((c / det["start_px"] - 1) * 100) if det["start_px"] else None
        d["run_mdd"] = _f(det["run_mdd"] * 100)
        d["dd_from_peak"] = _f((c / det["peak_px"] - 1) * 100) if det["peak_px"] else None
        d["confirm_date"] = wdates[det["confirm_i"]].isoformat() if det.get("confirm_i") is not None else None
        d["run_b_date"] = wdates[det["b_i"]].isoformat()
        tp = (H[si:t + 1, jj] + L[si:t + 1, jj] + C[si:t + 1, jj]) / 3
        vv = np.nan_to_num(V[si:t + 1, jj])
        d["avwap"] = _f(np.nansum(tp * vv) / vv.sum()) if vv.sum() > 0 else None
        d["run_above50"] = _f(ST["run_above50"][t, jj] * 100, 0)
    d["golden_cross"] = wdates[det["golden_i"]].isoformat() if det.get("golden_i") is not None else None
    d["hh"], d["hl"] = det["hh"], det["hl"]
    d["resistance"] = _f(det["resistance"])
    d["swing_low"] = _f(det["swing_low"])
    d["support"] = _f(max([x for x in (det["swing_low"], I["sma50"][t, jj] if I["sma50"][t, jj] < c else None) if x],
                          default=None))
    d["vcp"] = det["vcp"]
    b = det["base"]
    if b:
        d["base"] = {"pivot": _f(b["pivot"]), "floor": _f(b["floor"]), "depth": b["depth"], "length": b["length"],
                     "ended_ago": b["ended_ago"], "start": wdates[b["start"]].isoformat()}
    d["retest"] = {"level": det["retest"]["level"], "date": wdates[det["retest"]["breakout_i"]].isoformat()} if det["retest"] else None
    d["recovery_10d"] = _f(det["recovery_10d"] * 100) if det["recovery_10d"] is not None else None
    # potential and fresh breakouts on a base or a VCP pivot
    pivot = (d.get("vcp") or {}).get("pivot") or (d.get("base") or {}).get("pivot")
    d["pivot"] = _f(pivot)
    d["potential_bo"] = bool(pivot and 0.95 * pivot <= c <= pivot * 1.0 and stage in (1, 2, 3, 4, 5, 6))
    d["healthy_pullback"] = bool(stage in (3, 4, 5, 6) and d["from_hi52"] is not None and -25 <= d["from_hi52"] <= -8
                                 and not np.isnan(I["sma50"][t, jj]) and c >= 0.97 * I["sma50"][t, jj]
                                 and (d["rv5"] or 1) < 1.0)
    # invalidation levels: what would end the bullish read
    inv = []
    if not np.isnan(I["sma50"][t, jj]):
        inv.append({"k": "sma50", "label": "a close below the 50-day average", "level": _f(I["sma50"][t, jj])})
    if det["swing_low"]:
        inv.append({"k": "swing_low", "label": "a close below the last swing low (higher-low structure breaks)",
                    "level": _f(det["swing_low"])})
    if not np.isnan(I["st"][t, jj]) and I["st_dir"][t, jj] > 0:
        inv.append({"k": "supertrend", "label": "a close below the Supertrend line", "level": _f(I["st"][t, jj])})
    if not np.isnan(I["sma200"][t, jj]):
        inv.append({"k": "sma200", "label": "a close below the 200-day average (the run ends)", "level": _f(I["sma200"][t, jj])})
    d["invalidation"] = inv
    if stage in (3, 4, 5, 6, 7, 8) and det.get("swing_low") and c < det["swing_low"]:
        d["support_break"] = f"closed below the last swing low ({det['swing_low']:.2f})"
    elif stage in (8, 9) and not np.isnan(I["sma200"][t, jj]) and c < I["sma200"][t, jj] and \
            np.any(C[max(0, t - 10):t, jj] > I["sma200"][max(0, t - 10):t, jj]):
        d["support_break"] = f"fell through the 200-day average ({I['sma200'][t, jj]:.2f}) in the last 10 sessions"
    # patterns from the shared library (commodity_patterns), on daily bars, scored nowhere
    d["patterns"] = _patterns(O[:, jj], H[:, jj], L[:, jj], C[:, jj], t) if stage in (1, 2, 3, 4, 5, 6) else []
    # stage and bull-run strength for the last 250 sessions, and the chart
    s_hist = ST["stage"][max(0, t - 249):t + 1, jj]
    d["_stage_hist"] = "".join(str(int(x)) for x in s_hist)
    d["_bull_hist"] = [_f(x, 0) for x in SC["bull"][max(0, t - 249):t + 1, jj]]
    # the last run that ended (stage 2-8 -> 9) in the last year: date, price and the return since
    d["last_run_end"] = d["last_run_end_px"] = d["since_end_ret"] = None
    sc = ST["stage"][:, jj]
    for k in range(t, max(0, t - 250), -1):
        if sc[k] == 9 and 2 <= sc[k - 1] <= 8:
            d["last_run_end"], d["last_run_end_px"] = wdates[k].isoformat(), _f(C[k, jj])
            d["since_end_ret"] = _f((c / C[k, jj] - 1) * 100) if C[k, jj] else None
            break
    # the chart goes straight to disk (one small file per stock), never back through the caller
    a = max(0, t - CHART_SESSIONS + 1)
    chart = {"d": [x.isoformat() for x in wdates[a:t + 1]],
             **{k: [_f(x) for x in arr[a:t + 1, jj]] for k, arr in (("o", O), ("h", H), ("l", L), ("c", C))},
             "v": [None if np.isnan(x) else int(x) for x in V[a:t + 1, jj]],
             **{k: [_f(x) for x in I[k][a:t + 1, jj]] for k in ("sma50", "sma200", "rsi")},
             "stage": [int(x) for x in ST["stage"][a:t + 1, jj]]}
    try:
        store._write_gz(store._p("charts", f"{sym}.json.gz"), chart)
    except OSError:
        pass
    return d


class _Bar:
    __slots__ = ("open", "high", "low", "close", "volume")

    def __init__(self, o, h, l_, c):
        self.open, self.high, self.low, self.close, self.volume = o, h, l_, c, 0.0


_PATTERN_SPECS = None


def _patterns(o, h, l_, c, t) -> list[dict]:
    """Flag, pennant and cup-and-handle on daily bars with the commodity library's own detectors (never a third copy),
    on daily-scale parameters: a completed breakout in the last 5 sessions, or one forming (a synthetic bar just past
    the structure is appended and the unmodified detector re-run, the screener's probing method)."""
    global _PATTERN_SPECS
    try:
        from app.services import commodity_patterns as CP
    except Exception:                     # noqa: BLE001 - the library is optional here
        return []
    if _PATTERN_SPECS is None:
        _PATTERN_SPECS = [
            (CP.flag, CP.PatternSpec("BR_FLAG", "Bull flag", "chart", "flag", "1d", "",
                                     dict(impulse=20, consol=10, min_pole=0.20, max_flag_atr=6.0, target_atr=3.0, stop_atr=1.5), 40)),
            (CP.pennant, CP.PatternSpec("BR_PENNANT", "Pennant", "chart", "pennant", "1d", "",
                                        dict(impulse=20, consol=12, min_pole=0.20, converge=0.7, target_atr=3.0, stop_atr=1.5), 40)),
            (CP.cup_handle, CP.PatternSpec("BR_CUP", "Cup and handle", "chart", "cup_handle", "1d", "",
                                           dict(cup=100, handle=12, rim_tol=0.05, centre_tol=0.3, target_atr=4.0, stop_atr=2.0), 120)),
        ]
    n0 = max(0, t - 160)
    bars = [_Bar(float(o[i]), float(h[i]), float(l_[i]), float(c[i])) for i in range(n0, t + 1)
            if not (np.isnan(o[i]) or np.isnan(h[i]) or np.isnan(l_[i]) or np.isnan(c[i]))]
    out = []
    for fn, spec in _PATTERN_SPECS:
        if len(bars) < spec.min_bars:
            continue
        hit = None
        for k in range(0, 5):
            seg = bars[:len(bars) - k] if k else bars
            try:
                sig = fn(spec, seg)
            except Exception:             # noqa: BLE001
                sig = None
            if sig is not None and sig.side == "BUY":
                hit = {"name": sig.pattern, "state": "breakout", "ago": k, "why": sig.rationale}
                break
        if hit is None:
            look = bars[-(spec.params.get("consol") or spec.params.get("handle") or 10) - 1:]
            top = max(b.high for b in look)
            probe = bars + [_Bar(top, top * 1.012, top, top * 1.01)]
            try:
                sig = fn(spec, probe)
            except Exception:             # noqa: BLE001
                sig = None
            if sig is not None and sig.side == "BUY":
                hit = {"name": sig.pattern, "state": "forming", "pivot": _f(top), "why": "forming: " + sig.rationale}
        if hit:
            out.append(hit)
    return out



def _fy_closes(dates: list, syms: list, Cf) -> dict[str, dict]:
    """{symbol: {quarter-end iso: adjusted close on or before it}} for the last 7 years (P/E history)."""
    import bisect
    out: dict[str, dict] = defaultdict(dict)
    today = date.today()
    for y in range(today.year - 7, today.year + 1):
        for m, dd in ((3, 31), (6, 30), (9, 30), (12, 31)):
            d = date(y, m, dd)
            if d > today:
                continue
            i = bisect.bisect_right(dates, d) - 1
            if i < 0:
                continue
            row = Cf[i]
            for j in np.nonzero(~np.isnan(row))[0]:
                out[syms[j]][d.isoformat()] = round(float(row[j]), 2)
    return out


