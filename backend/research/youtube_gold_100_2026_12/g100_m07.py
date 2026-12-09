"""YouTube 100 (gold), 6 Dec 2026 - scalping strategies YS-07 and YS-08. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, TICK, XExits, _cached, _pivot_lists, _profile, sig
from yt_engine import Limits

RECORDS = []


# === YS-07  Traders Dynasty: fixed-range volume profile 12:30-16:30 IST, sweep of a value-area edge that closes
#     back inside after 16:30 IST (video yBfV8KJpClE, strategy 0) ====================================================

YS07_MIN_ROWS = 120                  # A: a profile needs at least 120 of its 240 minutes of data


def ys07(m, B, p, cache):
    b = B[5]
    ist = np.asarray(m.ist, np.int64)
    out = []
    for d in range(m.n_days):
        a, z = int(m.d0[d]), int(m.d1[d])
        sel = np.flatnonzero((ist[a:z] >= p["range_from_ist"]) & (ist[a:z] < p["range_to_ist"]))
        if len(sel) < YS07_MIN_ROWS:
            continue
        r0, r1 = a + int(sel[0]), a + int(sel[-1]) + 1
        hi, lo = float(np.max(m.h[r0:r1])), float(np.min(m.l[r0:r1]))
        if hi - lo <= 0:
            continue
        poc, vah, val = _profile(m, r0, r1, (hi - lo) / p["rows"])
        if not np.isfinite(poc):
            continue
        j0, j1 = int(b.b0[d]), int(b.b1[d])
        swept = {1: False, -1: False}        # +1 = value area high swept, -1 = value area low swept
        ext = {1: 0.0, -1: 0.0}
        ret = {1: None, -1: None}            # (low, high) of the candle that closed back inside
        episode = 0
        for j in range(j0, j1 - 1):
            t0 = int(b.ist0[j])
            if t0 < p["range_to_ist"] or t0 >= p["end_ist"]:
                continue
            h, l, c = float(b.h[j]), float(b.l[j]), float(b.c[j])
            # an entry first (uses the return candle of an earlier bar)
            fired = False
            if ret[1] is not None and c < ret[1][0] and c < vah:
                if episode >= 2:
                    stop = ret[1][1] + p["buffer_ticks"] * TICK
                    risk = stop - c
                    if risk > 0 and poc < c and val < poc and (c - val) >= p["min_rr"] * risk:
                        out.append(sig(b, j, -1, stop, "YS07_SHORT", target_px=val, info={"partial_px": poc}))
                swept[1] = False
                ret[1] = None
                fired = True
            if ret[-1] is not None and c > ret[-1][1] and c > val:
                if episode >= 2:
                    stop = ret[-1][0] - p["buffer_ticks"] * TICK
                    risk = c - stop
                    if risk > 0 and poc > c and vah > poc and (vah - c) >= p["min_rr"] * risk:
                        out.append(sig(b, j, 1, stop, "YS07_LONG", target_px=vah, info={"partial_px": poc}))
                swept[-1] = False
                ret[-1] = None
                fired = True
            if fired:
                continue
            if h > vah:
                if not swept[1] and not swept[-1]:
                    episode += 1
                if not swept[1]:
                    ext[1] = h
                swept[1] = True
                ext[1] = max(ext[1], h)
                ret[1] = None
            if swept[1] and c < vah:
                ret[1] = (l, h)
            if l < val:
                if not swept[1] and not swept[-1]:
                    episode += 1
                if not swept[-1]:
                    ext[-1] = l
                swept[-1] = True
                ext[-1] = min(ext[-1], l)
                ret[-1] = None
            if swept[-1] and c > val:
                ret[-1] = (l, h)
    return sorted(out, key=lambda s: (s.k, s.side))


def ys07_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


RECORDS.append(dict(
    sid="YS-07", name="Gold 5-minute fixed-range volume profile 12:30-16:30 IST: after 16:30 a sweep of the value-area "
    "edge that closes back inside, entry on a close past the return candle; stop beyond the sweep, half at the POC, "
    "the rest at the other value-area edge, at least 1:2",
    fn=ys07, ex=ys07_x, tfs=(5,), limits=Limits(3, False, False), chan="Traders Dynasty", video="yBfV8KJpClE",
    strategy=0, category="scalping",
    params={"range_from_ist": T(12, 30), "range_to_ist": T(16, 30), "end_ist": T(19, 30), "rows": 120,
            "value_area_pct": 70, "min_rr": 2.0, "buffer_ticks": 30},
    assume=[
        "'Row size 120' is read as the 12:30-16:30 range split into 120 equal rows (bin width = range / 120); the value "
        "area is the shared helper's 70% around the point of control.",
        "The minute volume is the backtest proxy (Dukascopy tick volume), spread over the bins each minute's range covers.",
        "The clock is IST (the video's own), fixed all year, so the window moves against New York time with its DST.",
        "A setup bar may start from 16:30 up to 19:30 IST (the earlier of the video's 'about 7:30 or 8:00 PM').",
        "'The first attempt is let go' is read as: the first sweep episode of the day (either edge) is never traded; "
        "an episode starts when a bar's wick passes an edge and ends at the entry.",
        "A sweep is a bar whose wick passes the edge; the return candle is the first bar after it (or the same bar) "
        "that closes back inside; the entry is a market order at the close of the first later bar that closes beyond "
        "the return candle's low (short) or high (long) - the long is the mirror, as the video shows no long example.",
        "'The previous candle' (19:49, 'preeviyas jo bhee kaindal'; 21:25, 'esael vahee kaindal ke lo ke aasapaas') is read "
        "as the return candle, the candle that closed back inside after the sweep and sits just before the entry candle: "
        "the stop is 30 ticks ($0.30, the video says a buffer with no size) above its high (below its low for a long).",
        "The video's 35 pips is his usual stop size in the examples (22:08), not a filter; a wider stop (50-60 pips on "
        "a big-range day, 19:56) means a smaller quantity, which the study's 1% risk sizing does, so no trade is skipped "
        "for its stop width. A trade whose target gives less than 1:2 is skipped (the video's minimum).",
        "The first target (half) is the POC and the final target the opposite value-area edge (the video offers that or "
        "a liquidity point; the edge is the stated one); a trade that has already passed the POC is skipped.",
        "After the half at the POC the engine moves the stop to the entry; the video's 'risk-free when the POC is not "
        "reached' is not coded separately.",
        "Two trades is the video's goal and three its maximum; the cap is 3 a day.",
    ]))


# === YS-08  CoinSwitch: a trendline break plus a 9/13/21 EMA crossover on the 1-minute chart
#     (video x5VndK3Zd34, strategy 0) ==================================================================================

YS08_PIV = 2                         # A: pivots are 2-bar fractals
YS08_WINDOW = 10                     # A: the break and the crossover must fall within 10 bars of each other
YS08_MAX_AGE = 120                   # A: the line's newer pivot is at most 120 bars old at the break


def _ys08_arrays(b, cache, p):
    def calc():
        n = len(b.c)
        c = np.asarray(b.c, float)
        e9, e13, e21 = I.ema(c, p["ema_fast"]), I.ema(c, p["ema_mid"]), I.ema(c, p["ema_slow"])
        atr = I.atr(b, 14)
        day = np.asarray(b.day)
        hs, ls = _pivot_lists(b, cache, 1, YS08_PIV)
        idx = np.arange(n)

        def lines(pts):
            # per bar j: (older pivot bar, value, newer pivot bar, value) of the last two pivots confirmed by j
            ks = np.array([k for k, _ in pts], np.int64)
            vs = np.array([v for _, v in pts], float)
            pos = np.searchsorted(ks, idx, side="right") - 1
            ok = pos >= 1
            q = np.where(ok, pos, 1)
            i_new, i_old = ks[q] - YS08_PIV, ks[q - 1] - YS08_PIV
            return ok, i_old, vs[q - 1], i_new, vs[q]
        res = {}
        for name, pts in (("hi", hs), ("lo", ls)):
            if len(pts) < 2:
                res[name] = (np.zeros(n, bool), np.full(n, np.nan), np.full(n, np.nan))
                continue
            ok, io, vo, inn, vn = lines(pts)
            ok &= (inn > io) & (day[np.maximum(io, 0)] == day[inn]) & (day[inn] == day) & (idx - inn <= YS08_MAX_AGE)
            slope = np.where(ok, (vn - vo) / np.maximum(inn - io, 1), np.nan)
            ln = np.where(ok, vn + slope * (idx - inn), np.nan)
            res[name] = (ok, ln, slope)
        return c, e9, e13, e21, atr, day, res
    return _cached(cache, ("g100_ys08_arr", 1, p["ema_fast"], p["ema_mid"], p["ema_slow"]), calc)


def ys08(m, B, p, cache):
    b = B[1]
    c, e9, e13, e21, atr, day, res = _ys08_arrays(b, cache, p)
    o, h, l = np.asarray(b.o, float), np.asarray(b.h, float), np.asarray(b.l, float)
    n = len(c)
    idx = np.arange(n)
    pe9, pe13, pe21 = np.roll(e9, 1), np.roll(e13, 1), np.roll(e21, 1)
    pc = np.roll(c, 1)
    pday = np.roll(day, 1)
    same = day == pday
    out = []
    for side in (1, -1):
        ok, ln, slope = res["hi" if side == 1 else "lo"]
        # price crosses the line with its close (long: up through a falling high-line; short: down through a rising low-line)
        pln = ln - slope
        if side == 1:
            brk = ok & same & (c > ln) & (pc <= pln) & (slope < 0)
            xo = (e9 > e13) & (e9 > e21) & ~((pe9 > pe13) & (pe9 > pe21))
            trend = e21 < np.roll(e21, 5)
            cand = c > o
        else:
            brk = ok & same & (c < ln) & (pc >= pln) & (slope > 0)
            xo = (e9 < e13) & (e9 < e21) & ~((pe9 < pe13) & (pe9 < pe21))
            trend = e21 > np.roll(e21, 5)
            cand = c < o
        # slope filter: 45 degrees on equal axes = one ATR of price per bar
        brk &= np.abs(slope) <= atr * p["max_slope_atr"]
        brk &= trend
        xo &= same
        lb = np.maximum.accumulate(np.where(brk, idx, -10 ** 9))
        lx = np.maximum.accumulate(np.where(xo, idx, -10 ** 9))
        evt = (brk & (idx - lx <= YS08_WINDOW)) | (xo & (idx - lb <= YS08_WINDOW))
        evt &= cand & (lb >= 0) & (idx - lb <= YS08_WINDOW) & (lx >= 0) & (idx - lx <= YS08_WINDOW)
        for j in np.flatnonzero(evt):
            jb = int(lb[j])
            if day[jb] != day[j] or j >= int(b.b1[int(day[j])]) - 1:
                continue
            if side == 1:
                stop = float(l[jb]) - p["margin_ticks"] * TICK
                if stop >= c[j]:
                    continue
            else:
                stop = float(h[jb]) + p["margin_ticks"] * TICK
                if stop <= c[j]:
                    continue
            out.append(sig(b, int(j), side, stop, "YS08_LONG" if side == 1 else "YS08_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys08_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-08", name="Gold 1-minute trendline break plus EMA 9/13/21 crossover: entry at the close of the confirming "
    "candle, stop beyond the breaking candle, 1:1.5",
    fn=ys08, ex=ys08_x, tfs=(1,), limits=Limits(99, False, False), chan="CoinSwitch", video="x5VndK3Zd34", strategy=0,
    category="scalping",
    params={"ema_fast": 9, "ema_mid": 13, "ema_slow": 21, "rr": 1.5, "max_slope_atr": 1.0, "margin_ticks": 20},
    assume=[
        "The trendline runs through the last two confirmed pivot highs (long: they must be falling) or pivot lows "
        "(short: rising); pivots are 2-bar fractals, on the same gold day, and the newer one is at most 120 bars old.",
        "Trigger one is the first close across the line; trigger two is the 9 EMA crossing above (below) both the 13 "
        "and the 21 EMA; both must fall within 10 bars of each other, and the entry is the close of the later one's bar "
        "if that candle is green (red), as a market order.",
        "'EMAs trending the same way' is read as the 21 EMA lower (higher) than 5 bars before the break, for a long (short).",
        "The 'about 45 degrees' limit depends on the chart's scale; on equal axes 45 degrees is one unit of price per "
        "bar, taken here as one ATR(14) of price per bar, and a steeper line is not traded.",
        "The stop is 20 ticks ($0.20) beyond the low (high) of the breaking candle; the video says 'a small margin'.",
        "The target is 1:1.5, the ratio the worked examples show (about 1:1.4), as a single exit; the video's partial "
        "and trail has no defined method, so none is coded, and no EMA-close exit.",
        "The video gives no session or daily trade limit: any hour, one position at a time, no daily cap.",
    ]))
