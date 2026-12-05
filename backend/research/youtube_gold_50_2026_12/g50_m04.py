"""YouTube 50 (gold), 4 Dec 2026 - scalping / intraday strategies XS-06, XS-07, XI-02, XI-03. Each block codes one video's
rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, TICK, XExits, _cached, _cci, _swings, sig
from yt_engine import Limits

RECORDS = []


def _rollany(x, n):
    """True at i if x is True on any of bars i-n+1..i (fewer at the start)."""
    cs = np.r_[0, np.cumsum(np.asarray(x, np.int64))]
    i = np.arange(len(x))
    return (cs[i + 1] - cs[np.maximum(i + 1 - n, 0)]) > 0


def _usable(b):
    """True where bar j is not the last bar of its gold day (an order needs a next row in the same day)."""
    day = np.asarray(b.day, np.int64)
    b1 = np.asarray(b.b1, np.int64)[day]
    return np.arange(len(day)) < (b1 - 1)


# === XS-06  Switch Stats: 1-minute EMA 50/150 trend, pullback to the EMA 150, Stochastic (5,5,5) cross in the zone,
#     close back beyond the EMA 50; stop at the recent swing, 1.5R (video WaYwPTFSKw4, strategy 0) =====================

def xs06(m, B, p, cache):
    b = B[1]
    c, h, l = b.c, b.h, b.l
    e50 = _cached(cache, ("g50_xs06_e50", p["ema_fast"]), lambda: I.ema(c, p["ema_fast"]))
    e150 = _cached(cache, ("g50_xs06_e150", p["ema_slow"]), lambda: I.ema(c, p["ema_slow"]))
    K, D = _cached(cache, ("g50_xs06_st", p["st_k"], p["st_sk"], p["st_d"]),
                   lambda: I.stochastic(b, p["st_k"], p["st_sk"], p["st_d"]))
    hv, hi, lv, li, _, _ = _swings(b, cache, "xs06", p["swing_n"])
    n = len(c)
    ok = _usable(b)
    tol = p["near_pips"] * PIP
    z, nz = p["st_level"], p["st_near"]
    Kp, Dp, cp, e50p = (np.r_[np.nan, x[:-1]] for x in (K, D, c, e50))
    with np.errstate(invalid="ignore"):
        up_tr, dn_tr = e50 > e150, e50 < e150
        touch_l = _rollany(l <= e150 + tol, p["pull_bars"])
        touch_s = _rollany(h >= e150 - tol, p["pull_bars"])
        cross_l = (Kp <= Dp) & (K > D) & (np.minimum(K, D) <= z + nz)
        cross_s = (Kp >= Dp) & (K < D) & (np.maximum(K, D) >= 100 - z - nz)
        x_l = _rollany(cross_l, p["cross_bars"])
        x_s = _rollany(cross_s, p["cross_bars"])
        trg_l = (c > e50) & (cp <= e50p)
        trg_s = (c < e50) & (cp >= e50p)
        cand_l = np.flatnonzero(up_tr & touch_l & x_l & trg_l & ok)
        cand_s = np.flatnonzero(dn_tr & touch_s & x_s & trg_s & ok)
    out = []
    for j in cand_l:
        if li[j] < 0 or not np.isfinite(lv[j]) or j < p["swing_n"]:
            continue
        if float(np.min(l[li[j] + 1:j + 1])) <= lv[j]:          # the last swing low broken: the trend has switched
            continue
        stop = float(lv[j]) - TICK
        if stop < c[j]:
            out.append(sig(b, int(j), 1, stop, "XS06_LONG"))
    for j in cand_s:
        if hi[j] < 0 or not np.isfinite(hv[j]):
            continue
        if float(np.max(h[hi[j] + 1:j + 1])) >= hv[j]:
            continue
        stop = float(hv[j]) + TICK
        if stop > c[j]:
            out.append(sig(b, int(j), -1, stop, "XS06_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs06_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-06", name="Gold 1-minute EMA 50/150 trend: pullback to the EMA 150, Stochastic (5,5,5) cross in the zone, "
    "close back beyond the EMA 50; stop at the recent swing, 1.5R",
    fn=xs06, ex=xs06_x, tfs=(1,), limits=Limits(99, False, False), chan="Switch Stats", video="WaYwPTFSKw4", strategy=0,
    category="scalping",
    params={"ema_fast": 50, "ema_slow": 150, "st_k": 5, "st_sk": 5, "st_d": 5, "rr": 1.5, "st_level": 20, "st_near": 10,
            "near_pips": 20, "pull_bars": 20, "cross_bars": 5, "swing_n": 2},
    assume=[
        "The 1-minute chart is coded (the video's tested chart); EMAs are on the close, TradingView's Stochastic with %K = blue line and %D = orange line.",
        "Oversold / overbought are TradingView's default 20 / 80; 'in or very close to' the zone means the lower (upper) of the two lines is at most 10 points beyond the level, i.e. 30 (70), at the cross bar.",
        "'Touching or close to the EMA 150' means a bar's low (high) within 20 pips ($2.00, PIP = $0.10) of the EMA 150 or past it, at any of the last 20 bars.",
        "The Stochastic cross happened within the last 5 bars; the trigger is the first close back above (below) the EMA 50 (the previous close was on the other side), and the EMA 50 / 150 order holds at that bar.",
        "Swing points are 2-bar fractals; the key level is the last confirmed swing low (high), unbroken means no low (high) since that pivot reached it; the stop is one tick beyond it (the video's optional buffer, minimal).",
        "No session, trade limit or daily cap is stated: any time of the gold day, one position at a time, no daily cap.",
    ]))


# === XS-07  Daily Investments: Parabolic SAR flip with price beyond the EMA 50 and 200; stop at the first dot, 1.5R
#     (video B4FxWsf8Uo8, strategy 0) ====================================================================================

def xs07(m, B, p, cache):
    b = B[1]
    c = b.c
    e50 = _cached(cache, ("g50_xs07_e50", p["ema_fast"]), lambda: I.ema(c, p["ema_fast"]))
    e200 = _cached(cache, ("g50_xs07_e200", p["ema_slow"]), lambda: I.ema(c, p["ema_slow"]))
    sar, tr = _cached(cache, ("g50_xs07_sar", p["sar_step"], p["sar_cap"]), lambda: I.psar(b, p["sar_step"], p["sar_cap"]))
    ok = _usable(b)
    trp = np.r_[0, tr[:-1]]
    with np.errstate(invalid="ignore"):
        long_c = (tr == 1) & (trp == -1) & (c > e50) & (c > e200) & (e50 > e200) & (sar < c) & ok
        short_c = (tr == -1) & (trp == 1) & (c < e50) & (c < e200) & (e50 < e200) & (sar > c) & ok
    out = []
    for j in np.flatnonzero(long_c):
        out.append(sig(b, int(j), 1, float(sar[j]), "XS07_LONG"))
    for j in np.flatnonzero(short_c):
        out.append(sig(b, int(j), -1, float(sar[j]), "XS07_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs07_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-07", name="Gold 1-minute Parabolic SAR flip with price beyond the EMA 50 and 200 (50 over 200 for longs); "
    "stop at the first dot of the new side, 1.5R",
    fn=xs07, ex=xs07_x, tfs=(1,), limits=Limits(99, False, False), chan="Daily Investments", video="B4FxWsf8Uo8",
    strategy=0, category="scalping",
    params={"ema_fast": 50, "ema_slow": 200, "sar_step": 0.02, "sar_cap": 0.2, "rr": 1.5},
    assume=[
        "The title says '1 and 5 minute'; the 1-minute chart (first stated) is coded.",
        "EMAs are on the close; for shorts the EMA 50 below the EMA 200 is the mirror of the stated long rule.",
        "The signal is the bar on which the SAR flips (its first dot on the new side), taken at that bar's close, i.e. 'on the second dot'; the stop is that first dot's value.",
        "'Strong trend / no range' is judged only by the EMA filter, since the video gives no other definition; the optional live SAR-flip exit and the preference for a fresh EMA cross are not coded.",
        "No session, trade limit or daily cap is stated, and every new flip to the trend side is a new trade: one position at a time, no daily cap.",
    ]))


# === XI-02  HowToTrade: 30-minute 5/8/13 EMA - the 5 crosses the 8, then a close beyond all three; stop at the last
#     swing, 1:2 (video mHaKEqdS2lw, strategy 0) ===================================================================

def xi02(m, B, p, cache):
    b = B[30]
    c = b.c
    e5, e8, e13 = (_cached(cache, ("g50_xi02_ema", n), lambda n=n: I.ema(c, n)) for n in (p["e1"], p["e2"], p["e3"]))
    hv, hi, lv, li, _, _ = _swings(b, cache, "xi02", p["swing_n"])
    n = len(c)
    ok = _usable(b)
    lo_t, hi_t = p["sess_from"], p["sess_to"]
    out = []
    state = 0                                         # +1: the 5 crossed above the 8 and no entry yet; -1 mirrored
    for j in range(1, n):
        if not (np.isfinite(e13[j]) and np.isfinite(e13[j - 1])):
            continue
        if e5[j - 1] <= e8[j - 1] and e5[j] > e8[j]:
            state = 1
        elif e5[j - 1] >= e8[j - 1] and e5[j] < e8[j]:
            state = -1
        if state == 0 or not ok[j]:
            continue
        if not (lo_t <= int(b.ny0[j]) < hi_t):
            continue
        if state == 1 and e5[j] > e8[j] and c[j] > max(e5[j], e8[j], e13[j]):
            if li[j] >= 0 and lv[j] - TICK < c[j]:
                out.append(sig(b, j, 1, float(lv[j]) - TICK, "XI02_LONG"))
                state = 0
        elif state == -1 and e5[j] < e8[j] and c[j] < min(e5[j], e8[j], e13[j]):
            if hi[j] >= 0 and hv[j] + TICK > c[j]:
                out.append(sig(b, j, -1, float(hv[j]) + TICK, "XI02_SHORT"))
                state = 0
    return sorted(out, key=lambda s: (s.k, s.side))


def xi02_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-02", name="Gold 30-minute 5/8/13 EMA: the 5 crosses the 8, then a bar closes beyond all three EMAs; stop at "
    "the last swing, 1:2",
    fn=xi02, ex=xi02_x, tfs=(30,), limits=Limits(99, False, False), chan="HowToTrade", video="mHaKEqdS2lw", strategy=0,
    category="intraday",
    params={"e1": 5, "e2": 8, "e3": 13, "rr": 2.0, "swing_n": 2, "sess_from": T(3, 0), "sess_to": T(16, 0)},
    assume=[
        "The 30-minute chart is coded (the video's gold example; the 4-hour is the alternative he leaves open); EMAs on the close.",
        "Stop: the last swing (the option he recommends, over the signal bar), a 2-bar fractal, one tick beyond it; exit: a fixed 1:2 (the first option he states, over 1:3, 1:4, an order block or the crossover exit).",
        "The close beyond all three EMAs may be on the cross bar or any later bar while the 5 is still on the same side of the 8, with no limit on the number of bars; the first such close is the trade, and one trade per cross.",
        "The 13 EMA need not be in order with the 5 and 8; only the close beyond all three counts.",
        "'London, US and the overlap' is coded as signal bars starting 03:00 to 16:00 New York (London open to just before the gold day end); the cross itself may happen at any hour.",
        "No trade limit is stated: one position at a time, no daily cap.",
    ]))


# === XI-03  The Best Trading Strategy I Use Every Day: 15-minute EMA 10/20 cross with CCI(20) on the same side of zero;
#     stop at the last swing, 1.5R (video h6TnE7QClJg, strategy 0) ===============================================

def xi03(m, B, p, cache):
    b = B[15]
    c = b.c
    e10 = _cached(cache, ("g50_xi03_e10", p["ema_fast"]), lambda: I.ema(c, p["ema_fast"]))
    e20 = _cached(cache, ("g50_xi03_e20", p["ema_slow"]), lambda: I.ema(c, p["ema_slow"]))
    cci = _cached(cache, ("g50_xi03_cci", p["cci_n"]), lambda: _cci(b, p["cci_n"]))
    hv, hi, lv, li, _, _ = _swings(b, cache, "xi03", p["swing_n"])
    ok = _usable(b)
    pe10, pe20, pc = (np.r_[np.nan, x[:-1]] for x in (e10, e20, cci))
    with np.errstate(invalid="ignore"):
        up_x = (pe10 <= pe20) & (e10 > e20)
        dn_x = (pe10 >= pe20) & (e10 < e20)
        zc_up = _rollany((pc <= 0) & (cci > 0), p["cci_bars"] + 1)
        zc_dn = _rollany((pc >= 0) & (cci < 0), p["cci_bars"] + 1)
        cand_l = np.flatnonzero(up_x & ((cci > 0) | zc_up) & ok)
        cand_s = np.flatnonzero(dn_x & ((cci < 0) | zc_dn) & ok)
    out = []
    for j in cand_l:
        if li[j] >= 0 and np.isfinite(lv[j]) and lv[j] - TICK < c[j]:
            out.append(sig(b, int(j), 1, float(lv[j]) - TICK, "XI03_LONG"))
    for j in cand_s:
        if hi[j] >= 0 and np.isfinite(hv[j]) and hv[j] + TICK > c[j]:
            out.append(sig(b, int(j), -1, float(hv[j]) + TICK, "XI03_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi03_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-03", name="Gold 15-minute EMA 10/20 cross with CCI (20) on the same side of zero; entry at the close, stop "
    "at the last swing, 1.5R",
    fn=xi03, ex=xi03_x, tfs=(15,), limits=Limits(99, False, False), chan="Trading Data", video="h6TnE7QClJg", strategy=0,
    category="intraday",
    params={"ema_fast": 10, "ema_slow": 20, "cci_n": 20, "rr": 1.5, "cci_bars": 5, "swing_n": 2},
    assume=[
        "The 15-minute chart is coded (the first of 15m / 1h / 4h); EMAs on the close; CCI (20) on the typical price as TradingView, signal line off.",
        "Entry: the close of the confirmation candle (the first option he states, over the pullback to the EMA 10) - the candle on which the EMA 10 crosses the EMA 20.",
        "'Shortly before' for the CCI zero cross means within the last 5 bars; CCI above (below) zero at the cross bar also counts.",
        "Stop: the most recent swing low (high), the first option stated, over the EMA 20; swing points are 2-bar fractals and the stop sits one tick beyond.",
        "Target: 1.5R, the low end of '1.5 to 2 times' and the first stated.",
        "No session, trade limit or daily cap is stated: any time of the gold day, one position at a time, no daily cap.",
    ]))
