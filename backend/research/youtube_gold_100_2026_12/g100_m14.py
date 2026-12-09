"""YouTube 100 (gold), 6 Dec 2026 - scalping strategies YS-14..YS-17. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (I, YI, PIP, T, TICK, XExits, _atr, _cached, _last_done, _nearest_beyond, _pivot_lists, _swings,
                        sig)
from yt_engine import Limits

RECORDS = []


def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, hi_idx, lo_val, lo_idx): the last n-bar-fractal pivots confirmed per bar (a short mirrors them)."""
    hv, hi, lv, li, _, _ = _swings(b, cache, ("g100m14", tag), n)
    if s > 0:
        return hv, hi, lv, li
    return -lv, li, -hv, hi


def _piv(b, cache, tag, n, s):
    """Signed confirmed pivot highs as (confirming bar, value) in order (a short uses the pivot lows, negated)."""
    hs, ls = _pivot_lists(b, cache, ("g100m14", tag), n)
    return list(hs) if s > 0 else [(k, -v) for k, v in ls]


# === YS-14  TrippaTrading: 1-minute Heikin Ashi scalp on the 4-hour EMA 50's side, an RSI extreme, a Heikin Ashi candle
#     closing past a short EMA; stop at the last extreme, 2R (video 9NG0hnwO70g, strategy 0) ==========================

def _ys14_arrays(b, big, cache, p):
    def calc():
        c = np.asarray(b.c, float)
        ho, hc = YI.heikin_ashi(b)
        ema_s = I.ema(c, p["ema_short"])
        rsi = I.rsi(c, p["rsi_period"])
        e4 = I.ema(np.asarray(big.c, float), p["ema_trend"])
        q = np.searchsorted(big.i1, np.asarray(b.i1), "right") - 1        # last 4-hour bar completed by each minute
        trend = np.where(q >= 0, e4[np.maximum(q, 0)], np.nan)
        return ho, hc, ema_s, rsi, trend
    return _cached(cache, ("g100_ys14_arr", p["ema_short"], p["rsi_period"], p["ema_trend"]), calc)


def ys14(m, B, p, cache):
    b, big = B[1], B[240]
    ho, hc, ema_s, rsi, trend = _ys14_arrays(b, big, cache, p)
    c = np.asarray(b.c, float)
    n = len(c)
    idx = np.arange(n)
    day = np.asarray(b.day, np.int64)
    hv, hi_i, lv, li_i, _, _ = _swings(b, cache, ("g100m14", 1), 2)
    out = []
    for s in (1, -1):
        # side s: +1 long (above the 4-hour EMA, RSI oversold, green candle past the EMA), -1 short
        with np.errstate(invalid="ignore"):
            ext_c = (rsi <= p["rsi_low"]) if s > 0 else (rsi >= p["rsi_high"])
            mid_c = (rsi >= p["rsi_mid"]) if s > 0 else (rsi <= p["rsi_mid"])
            ext = np.maximum.accumulate(np.where(ext_c, idx, -1))             # last bar with the RSI at its extreme
            mid = np.maximum.accumulate(np.where(mid_c, idx, -1))             # last bar with the RSI back at the middle
            armed = (ext > mid) & (ext >= 0) & (day[np.maximum(ext, 0)] == day)
            col = (hc > ho) if s > 0 else (hc < ho)
            past = ((hc - ema_s) * s > 0) & ((ho - ema_s) * s > 0)           # body entirely past the short EMA
            good = col & past
            first = np.r_[True, ~good[:-1]]
            side_ok = (c - trend) * s > 0
            cand = np.flatnonzero(good & first & armed & side_ok & np.isfinite(ema_s) & np.isfinite(trend))
        used = -2
        for j in cand:
            j = int(j)
            if j >= n - 1 or day[j + 1] != day[j] or int(ext[j]) == used:
                continue
            ref = lv[j] if s > 0 else hv[j]
            if not np.isfinite(ref) or (c[j] - ref) * s <= 0:
                continue
            stop = float(ref) - s * TICK
            used = int(ext[j])
            out.append(sig(b, j, s, stop, "YS14_" + ("LONG" if s > 0 else "SHORT")))
    return sorted(out, key=lambda x: (x.k, x.side))


def ys14_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-14", name="Gold 1-minute Heikin Ashi scalp on the 4-hour EMA 50's side: RSI at its extreme, then the first "
    "Heikin Ashi candle of the trade's colour closing past a short EMA; stop at the last swing, 2R",
    fn=ys14, ex=ys14_x, tfs=(1, 240), limits=Limits(99, False, False), chan="TrippaTrading", video="9NG0hnwO70g",
    strategy=0, category="scalping",
    params={"ema_trend": 50, "rr": 2.0, "ema_short": 9, "rsi_period": 14, "rsi_high": 70.0, "rsi_low": 30.0,
            "rsi_mid": 50.0},
    assume=[
        "The short-term EMA's length is never shown in the reading; the charting platform's default EMA length, 9, is used (the video adds a second plain EMA 'close to the price').",
        "The RSI period and levels are not stated ('default lines'); the platform default RSI 14 with 70 / 30 is used.",
        "Trend side is the 1-minute close against the 4-hour EMA 50 value of the last completed 4-hour bar.",
        "The RSI extreme need not sit on the entry candle (the long example waits 'a little longer'): it arms the setup from the bar RSI reaches the extreme until RSI is back at 50 or the day ends, and one extreme gives one trade.",
        "'Closing completely beyond the EMA' is coded as the Heikin Ashi candle's open and close both past the short EMA, and 'first' as the previous Heikin Ashi candle not already so; the entry is at the next open, a market order.",
        "'The last high / lowest point' is the last confirmed 2-bar fractal swing high (low) on the 1-minute chart, one tick beyond; if that swing is not beyond the entry the signal is skipped.",
        "No trade limit is stated (a re-entry after a stop is shown), so one position at a time with no daily cap; no session filter is stated.",
    ]))


# === YS-15  Forex Strategy Explorer: gold 5-minute EMA 200 side, RSI (50) crossing 50 on a candle of the trade's
#     colour; stop at the last swing, 1:1.5 (video HlS5WlKVgaA, strategy 0) ==========================================

def ys15(m, B, p, cache):
    b = B[5]
    c, o = np.asarray(b.c, float), np.asarray(b.o, float)
    ema = _cached(cache, ("g100_ys15_ema", p["ema_len"]), lambda: I.ema(c, p["ema_len"]))
    rsi = _cached(cache, ("g100_ys15_rsi", p["rsi_period"]), lambda: I.rsi(c, p["rsi_period"]))
    hv, hi_i, lv, li_i, _, _ = _swings(b, cache, ("g100m14", 5), p["swing_n"])
    n = len(c)
    day = np.asarray(b.day, np.int64)
    out = []
    lvl = p["rsi_level"]
    for s in (1, -1):
        with np.errstate(invalid="ignore"):
            cross = (rsi > lvl) & (np.r_[np.nan, rsi[:-1]] <= lvl) if s > 0 else (rsi < lvl) & (np.r_[np.nan, rsi[:-1]] >= lvl)
            cand = np.flatnonzero(cross & ((c - o) * s > 0) & ((c - ema) * s > 0) & np.isfinite(ema))
        for j in cand:
            j = int(j)
            if j >= n - 1 or day[j + 1] != day[j]:
                continue
            ref = lv[j] if s > 0 else hv[j]
            if not np.isfinite(ref) or (c[j] - ref) * s <= 0:
                continue
            out.append(sig(b, j, s, float(ref), "YS15_" + ("LONG" if s > 0 else "SHORT")))
    return sorted(out, key=lambda x: (x.k, x.side))


def ys15_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-15", name="Gold 5-minute EMA 200 side with RSI (50) crossing 50 on a candle of the trade's colour; stop at "
    "the most recent swing, 1:1.5",
    fn=ys15, ex=ys15_x, tfs=(5,), limits=Limits(99, False, False), chan="Forex Strategy Explorer", video="HlS5WlKVgaA",
    strategy=0, category="scalping",
    params={"ema_len": 200, "rsi_period": 50, "rsi_level": 50.0, "rr": 1.5, "swing_n": 2},
    assume=[
        "The RSI cross and the bullish (bearish) candle are on the same 5-minute bar, and the bar's close is on the EMA 200's side (the reading marks this 'by implication'); the order is a market order at the next open, 'after the candle closes'.",
        "A cross is the RSI going from at-or-below 50 on the previous bar to above 50 (mirror for sells); a fresh cross is needed for every trade.",
        "The most recent swing is the last confirmed 2-bar fractal low (high) on the 5-minute chart, used the moment it is confirmed; a signal whose swing is not beyond the entry is skipped.",
        "No session, trade limit or sizing rule is stated (the compounding table is not a rule), so one position at a time with no daily cap.",
    ]))


# === YS-16  Laxarr Academy: M5 sweep + break of structure + order block, M1 sweep + shift + inverse FVG limit entry;
#     stop 5 pips under the M1 sweep low, target the M5 swing high at 2R or more, London and New York (video rM24xVmbf-s)

def ys16(m, B, p, cache):
    b5, b1 = B[5], B[1]
    out = []
    n5, n1 = len(b5.c), len(b1.c)
    day5 = np.asarray(b5.day, np.int64)
    for s in (1, -1):
        O5, H5, L5, C5 = _S(b5, s)
        O1, H1, L1, C1 = _S(b1, s)
        hv5, hi5, lv5, li5 = _SW(b5, cache, 5, p["swing_n"], s)
        hv1, hi1, lv1, li1 = _SW(b1, cache, 1, p["swing_n_m1"], s)
        pts5 = _piv(b5, cache, 5, p["swing_n"], s)
        gap = np.zeros(n1, bool)                                        # a bearish gap (signed) completed at bar k
        gap[2:] = H1[2:] < L1[:-2]
        for d in range(len(b5.b0)):
            a, z = int(b5.b0[d]), int(b5.b1[d])
            a1, z1 = int(b1.b0[d]), int(b1.b1[d])
            sdx = a + 2
            while sdx < z - 1:
                sw_lo, sw_hi = lv5[sdx - 1], hv5[sdx - 1]
                if not (np.isfinite(sw_lo) and np.isfinite(sw_hi)) or not (L5[sdx] < sw_lo < C5[sdx]):
                    sdx += 1
                    continue
                # break of structure: the first close above the last swing high, before price closes under the sweep low
                t = -1
                for x in range(sdx + 1, min(z, sdx + 1 + p["bos_bars"])):
                    if C5[x] < L5[sdx]:
                        break
                    if C5[x] > sw_hi:
                        t = x
                        break
                if t < 0:
                    sdx += 1
                    continue
                r = t
                while r - 1 > sdx and C5[r - 1] > O5[r - 1]:
                    r -= 1
                ob = r - 1
                if ob < sdx or not C5[ob] < O5[ob]:
                    sdx += 1
                    continue
                top = float(H5[ob])
                # the M1 phase: from the close of the break bar to the zone's expiry
                k_lo = int(b5.i1[t]) + 1
                k_hi = int(b5.i1[min(t + p["zone_bars"], z - 1)])
                # the 1-minute bars of this day are indexed like the rows (one bar per minute): find them by i1
                j0 = int(np.searchsorted(b1.i1, k_lo, "left"))
                j1 = min(int(np.searchsorted(b1.i1, k_hi, "right")), z1 - 1)
                tap = -1
                for j in range(max(j0, a1), j1):
                    if L1[j] <= top:
                        tap = j
                        break
                if tap < 0:
                    sdx = t + 1
                    continue
                swl = np.nan
                placed = False
                for j in range(tap, j1):
                    if np.isfinite(lv1[j - 1]) and L1[j] < lv1[j - 1]:
                        swl = L1[j] if not np.isfinite(swl) else min(swl, L1[j])
                    elif np.isfinite(swl):
                        swl = min(swl, L1[j])
                    if not np.isfinite(swl) or not (C1[j] > O1[j]) or not np.isfinite(hv1[j]) or not C1[j] > hv1[j]:
                        continue
                    if C1[j - 1] > hv1[j]:
                        continue                                        # the first close above the last lower high
                    lo_bound = max(int(hi1[j]) if hi1[j] >= 0 else a1, a1) + 2
                    edge = np.nan
                    for kk in range(j - 1, lo_bound - 1, -1):
                        if gap[kk]:
                            tp = float(L1[kk - 2])
                            if O1[j] <= tp < C1[j]:
                                edge = tp
                                break
                    if not np.isfinite(edge):
                        continue
                    ny = int(b1.ny0[j])
                    if not (p["from_ny"] <= ny < p["to_ny"]):
                        continue
                    stop = swl - p["stop_pips"] * PIP
                    risk = edge - stop
                    if not risk > 0:
                        continue
                    q = _last_done(b5, b1, j)
                    known = [(k, v) for k, v in pts5 if k <= q and k >= a]
                    tgt = _nearest_beyond(known, q, edge, 1, TICK)
                    if not (np.isfinite(tgt) and tgt - edge >= p["min_rr"] * risk):
                        continue
                    out.append(sig(b1, j, s, s * stop, "YS16_" + ("LONG" if s > 0 else "SHORT"),
                                   entry_limit=s * edge, expire_k=int(b1.i1[min(j + p["limit_bars"], z1 - 1)]),
                                   target_px=s * float(tgt)))
                    placed = True
                    break
                sdx = t + 1
    return sorted(out, key=lambda x: (x.k, x.side))


def ys16_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YS-16", name="Gold 5-minute sweep, break of structure and order block, then a 1-minute sweep, shift and "
    "inverse-FVG limit entry; stop 5 pips under the 1-minute sweep low, target the 5-minute swing high at 2R or more, "
    "London and New York (smart-money method on 1-minute entries)",
    fn=ys16, ex=ys16_x, tfs=(1, 5), limits=Limits(99, False, False), chan="Laxarr Academy", video="rM24xVmbf-s",
    strategy=0, category="scalping",
    params={"stop_pips": 5, "min_rr": 2.0, "from_ny": T(3, 0), "to_ny": T(16, 0), "swing_n": 2, "swing_n_m1": 2,
            "bos_bars": 12, "zone_bars": 36, "limit_bars": 30},
    assume=[
        "Pip size is 0.1 dollar as the video says, so 5 pips is $0.50.",
        "A 'clear low' is the last confirmed 2-bar fractal low on the 5-minute chart (the video marks it by eye); the sweep is one bar that trades under it and closes back above it.",
        "The break of structure is the first 5-minute close above the last swing high known before the sweep, within 12 bars of the sweep (no count is stated), abandoned if a bar closes under the sweep low first.",
        "The order block is the last down candle before the unbroken run of up candles that ends at the break bar, no earlier than the sweep bar; its high is the zone's edge and a tap is a 1-minute low at or under that high; the zone is waited for up to 36 five-minute bars after the break (no expiry is stated).",
        "On the 1-minute chart a local low is the last confirmed 2-bar fractal low; the sweep is a low under it, the sweep low being the lowest low since; the shift is the first up bar to close above the last confirmed 1-minute swing high (the last lower high).",
        "The bearish fair value gap that is closed through is the latest three-candle gap since that swing high whose top edge the shift bar opens under and closes above; with several, the latest one is used (the reading leaves it open).",
        "The limit order rests at the gap's top edge for 30 one-minute bars then is cancelled (no expiry is stated); one order per zone, no retries.",
        "The M5 swing high target is the nearest confirmed 5-minute swing high above the entry within the same gold day; the trade is skipped when it pays under 2R, as the video says.",
        "'London and New York only' is read as the order being placed between 03:00 and 16:00 New York time (London open to the stock-market-hours close); the news filter is not coded (no calendar data).",
        "Trades: the shift's mirror gives the sells; no trade limit is stated, so one position at a time with no daily cap. The 1% sizing is the app's.",
    ]))


# === YS-17  Bulls, Bears and Backtests: EMA 20 trend resumption - slope of 30 degrees or more, 4+ candles off the
#     EMA, a pullback and a strong rejection candle; in at the next open, stop at the swing, target the prior extreme
#     (video PRumxncTwBw, strategy 0) ================================================================================

def ys17(m, B, p, cache):
    b = B[p["tf"]]
    c = np.asarray(b.c, float)
    o = np.asarray(b.o, float)
    n = len(c)
    ema = _cached(cache, ("g100_ys17_ema", p["tf"], p["ema_len"]), lambda: I.ema(c, p["ema_len"]))
    vr = _cached(cache, ("g100_ys17_vr", p["tf"], p["view_bars"]),
                 lambda: I.highest(np.asarray(b.h, float), p["view_bars"]) - I.lowest(np.asarray(b.l, float), p["view_bars"]))
    day = np.asarray(b.day, np.int64)
    k = p["off_candles"]
    slope = np.full(n, np.nan)
    slope[p["slope_bars"]:] = (ema[p["slope_bars"]:] - ema[:-p["slope_bars"]]) / p["slope_bars"]
    tan = float(np.tan(np.radians(p["min_angle_deg"])))
    # on-screen angle: the chart shows view_bars bars across its width and the last view_bars bars' range up its height
    deg_tan = slope * p["view_bars"] / vr * p["aspect"]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        E = ema * s
        with np.errstate(invalid="ignore"):
            off = L > E                                                  # the candle's whole range on the trend side of the EMA
            run = np.zeros(n, np.int64)
            cnt = 0
            for i in range(n):                                           # consecutive off-EMA candles ending at i
                cnt = cnt + 1 if (off[i] and (i == 0 or day[i] == day[i - 1])) else (1 if off[i] else 0)
                run[i] = cnt
            pre = np.r_[0, run[:-1]]                                     # candles off the EMA just before bar j
            steep = s * deg_tan >= tan
            touch = L <= E                                               # bar j's low reaches the EMA
            rej = (C > O) & (C > np.r_[np.nan, O[:-1]]) & (C > E)
            cand = np.flatnonzero((pre >= k) & steep & touch & rej & np.isfinite(ema) & np.isfinite(vr) & (vr > 0))
        hv, hi_i, lv, li_i, _, _ = _swings(b, cache, ("g100m14", p["tf"]), 2)
        for j in cand:
            j = int(j)
            if j >= n - 1 or day[j + 1] != day[j]:
                continue
            a = j - k
            if a < 0 or day[a] != day[j]:
                continue
            stop_s = float(np.min(L[a:j + 1]))                        # signed: the pullback's swing extreme
            # the leg's extreme: the best price since the last bar that was not on the trend side of the EMA
            q = a - 1
            while q >= 0 and day[q] == day[j] and C[q] * 1.0 > E[q]:
                q -= 1
            q0 = max(q + 1, int(b.b0[day[j]]))
            ext_s = float(np.max(H[q0:j + 1]))                        # signed: the highest price of the move
            entry_ref = float(C[j])
            if not (ext_s > entry_ref and entry_ref > stop_s):
                continue
            stop = (stop_s - TICK) * s
            out.append(sig(b, j, s, stop, "YS17_" + ("LONG" if s > 0 else "SHORT"), target_px=ext_s * s))
    return sorted(out, key=lambda x: (x.k, x.side))


def ys17_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YS-17", name="Gold 1-minute EMA 20 trend resumption: slope of 30 degrees or more, four candles off the EMA, a "
    "pullback to it and a strong rejection candle; in at the next open, stop beyond the pullback swing, target the "
    "move's extreme",
    fn=ys17, ex=ys17_x, tfs=(1,), limits=Limits(99, False, False), chan="Bulls, Bears and Backtests",
    video="PRumxncTwBw", strategy=0, category="scalping",
    params={"tf": 1, "ema_len": 20, "min_angle_deg": 30.0, "off_candles": 4, "slope_bars": 4, "view_bars": 100, "aspect": 0.5},
    assume=[
        "The video allows the 1, 5 or 15-minute chart and its gold example's chart is not stated in the reading, so the first stated, 1 minute, is used.",
        "A slope in degrees depends on the chart's scale, so it is taken as on a fitted screen: the last 100 bars span the chart's width, their high-low range spans its height, and the chart is twice as wide as high; the EMA's slope (its change over the last 4 bars divided by 4) gives tan(angle) = slope x 100 / range x 0.5, and 30 degrees or more is needed (YS-08 used equal axes with ATR for a trendline, but a 20-bar EMA never reaches half an ATR a bar, so equal axes would make the rule empty).",
        "'Candles close without touching the EMA' is coded as each of the four candles directly before the setup candle having its whole range (low to high) on the trend side of the EMA.",
        "The pullback and the rejection are one candle: its range reaches the EMA (its low at or under it for a long), it closes back on the trend side of the EMA, it is a candle of the trade's colour and it closes beyond the previous candle's open (the video's reading of 'strong': the engulfing or a close past the previous open).",
        "The swing for the stop is the extreme of the setup candles (the four off-EMA candles and the rejection candle), one tick beyond.",
        "'The lows / highs' is the extreme of the leg: the best price since the last candle that closed on the wrong side of the EMA; a setup whose extreme is not beyond the entry close is skipped. The entry is a market order at the next open.",
        "No session, sizing or trade limit is stated, so one position at a time with no daily cap.",
    ]))
