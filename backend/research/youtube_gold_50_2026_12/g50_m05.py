"""YouTube 50 (gold), 4 Dec 2026 - breakout / smc strategies XB-04, XB-05, XM-04. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import TICK, PIP, XExits, _atr, _cached, _same, _swings, sig
from yt_engine import Limits

RECORDS = []


# === XB-04  Trading Steady: London 4-8 AM hourly range, close beyond it, next candle in, stop at the other side,
#     1.5R, ATR size filter (video MeCReaTLX2Q, strategy 0) ==========================================================

def xb04(m, B, p, cache):
    b = B[60]
    atr = _atr(b, cache, 60, p["atr_n"])
    out = []
    lo_ny = [(60 * p["range_from"] + 300 + 60 * k) % 1440 for k in range(p["range_to"] - p["range_from"] + 1)]   # London -> NY
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        idx = [j for j in range(a, z) if int(b.ny0[j]) in lo_ny]
        if len(idx) != len(lo_ny):
            continue
        hi = float(max(b.h[j] for j in idx))
        lo = float(min(b.l[j] for j in idx))
        for j in range(idx[-1] + 1, z - 1):
            if not (np.isfinite(atr[j - 1]) and (b.h[j] - b.l[j]) <= p["atr_max"] * atr[j - 1]):
                continue
            side = 0
            if lo <= b.o[j] <= hi and b.c[j] > hi:
                side = 1
            elif lo <= b.o[j] <= hi and b.c[j] < lo:
                side = -1
            if side:
                out.append(sig(b, j, side, lo if side > 0 else hi, "XB04_" + ("LONG" if side > 0 else "SHORT"),
                               info={"range_hi": hi, "range_lo": lo}))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def xb04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XB-04", name="Gold hourly breakout of the London 4-8 AM range: a candle opens inside and closes beyond it, "
    "enter on the next candle, stop at the opposite side of the range, 1.5R, skip a candle over 2x the previous ATR",
    fn=xb04, ex=xb04_x, tfs=(60,), limits=Limits(1), chan="Trading Steady", video="MeCReaTLX2Q", strategy=0,
    category="breakout", params={"range_from": 4, "range_to": 8, "atr_n": 14, "atr_max": 2.0, "rr": 1.5},
    assume=[
        "The 4-8 AM range uses London time, as the video sets its chart to London; London is mapped as New York + 5 hours "
        "(the two zones differ by 4 hours for about three weeks a year when their daylight-saving dates differ, accepted), "
        "so the range is the hourly candles starting 23:00 to 03:00 New York and the first breakout candle is the 09:00 "
        "London one.",
        "The ATR filter is the spoken rule (breakout candle high minus low at most 2x the previous ATR); his code's "
        "1x-2.5x band is not used.",
        "ATR period 14 (the video gives none), the previous bar's value (the ATR before the breakout candle).",
        "Any hourly candle after the range (not only the 09:00 one) may break out, the first valid one of the day is "
        "traded, one trade a day; a candle that fails the ATR filter is skipped and the next one may qualify.",
        "'Opens inside' counts an open on the range edge as inside; both long and short are traded (stated as the reverse).",
        "The entry is a market order at the next candle's open; a trade still open at gold's day end (16:55 New York) "
        "is closed by the book, as the video states no other exit.",
    ]))


# === XB-05  7:00 PM IST 5-minute candle box: first candle fully above/below it, in at its close, stop past the box's
#     50% line, 1:2 (video SNqYE13u53Y, strategy 0) ==================================================================

def xb05(m, B, p, cache):
    b = B[5]
    out = []
    buf = p["buf_pips"] * PIP
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        bx = [j for j in range(a, z) if int(b.ist0[j]) == p["box_ist"]]
        if not bx:
            continue
        i = bx[0]
        hi, lo = float(b.h[i]), float(b.l[i])
        mid = (hi + lo) / 2.0
        for j in range(i + 1, z - 1):
            if b.l[j] > hi:
                out.append(sig(b, j, 1, mid - buf, "XB05_LONG", info={"box_hi": hi, "box_lo": lo}))
                break
            if b.h[j] < lo:
                out.append(sig(b, j, -1, mid + buf, "XB05_SHORT", info={"box_hi": hi, "box_lo": lo}))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def xb05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XB-05", name="Gold 5-minute 7:00 PM IST candle box: the first candle wholly outside it, enter at its close, "
    "stop just past the box's 50% line, 1:2",
    fn=xb05, ex=xb05_x, tfs=(5,), limits=Limits(1), chan="The Trading Pinnacle",
    video="SNqYE13u53Y", strategy=0, category="breakout",
    params={"box_ist": 19 * 60, "rr": 2.0, "buf_pips": 5},
    assume=[
        "The box clock is IST as spoken (19:00 IST = 13:30 UTC, no daylight saving), read from the bars' IST start minute.",
        "'A little past the 50% line' is 5 pips ($0.50), a pip being $0.10 (g50_common PIP); the video gives no size.",
        "'No-touch' is strict: the candle's low is above the box high (long) or its high below the box low (short); "
        "colour is ignored.",
        "Any 5-minute candle after the box until gold's day end qualifies, the first one only; one trade a day.",
        "The entry is a market order at the next row's open (the engine's fill) after the candle closes, the video's 'at its close'.",
        "The target is a fixed 1:2 (his 'minimum 1:2'); nothing in the video exits the rest of the move, and an open "
        "trade is closed by the book at gold's day end (16:55 New York).",
    ]))


# === XM-04  RBI FOREX: pre-Asian 4-hour candle swept after 8 PM New York, 1-minute structure break with a fair value
#     gap, in from the gap, stop beyond the sweep, 1:3, break-even at 1:1 (video zCnAzVSIGIA, strategy 0) ============

def _xm04_levels(m, cache):
    """Per gold day: (row of 20:00 New York, high, low) of the 4-hour candle 16:00-20:00 New York, from minute rows."""
    def calc():
        t = np.asarray(m.t, np.int64)
        ny = np.asarray(m.ny, np.int64)
        res = {}
        for d in range(len(m.d0)):
            a, z = int(m.d0[d]), int(m.d1[d])
            w = np.flatnonzero(ny[a:z] == 1200)
            if not len(w):
                continue
            r1 = a + int(w[0])
            r0 = int(np.searchsorted(t, t[r1] - 4 * 3600, "left"))
            if r1 - r0 < 30:
                continue
            res[d] = (r1, float(np.max(m.h[r0:r1])), float(np.min(m.l[r0:r1])))
        return res
    return _cached(cache, ("g50_xm04_levels",), calc)


def xm04(m, B, p, cache):
    b = B[1]
    lv = _xm04_levels(m, cache)
    sw = _swings(b, cache, 1, p["swing_n"])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d, (r1, H, L) in lv.items():
        a, z = int(b.b0[d]), int(b.b1[d])
        s0 = int(np.searchsorted(b.i0[a:z], r1, "left")) + a        # first bar of the session (20:00 New York)
        for side in (-1, 1):                                      # -1: the high swept (short), +1: the low swept (long)
            lvl = H if side < 0 else L
            st, ext = 0, np.nan                                   # 0 waiting for the sweep, 1 swept, 2 shifted
            for j in range(s0, z - 1):
                if int(b.ny0[j]) < 1200:                           # the session ends at midnight New York
                    break
                if st == 0:
                    if (side < 0 and h[j] > lvl) or (side > 0 and l[j] < lvl):
                        st, ext = 1, (h[j] if side < 0 else l[j])
                    else:
                        continue
                else:
                    ext = max(ext, h[j]) if side < 0 else min(ext, l[j])
                if st == 2:
                    run = rh if side > 0 else rl
                    if (side > 0 and h[j] > run) or (side < 0 and l[j] < run):
                        break                                      # the next high (low) was taken first: skipped
                    if (side > 0 and l[j] <= edge) or (side < 0 and h[j] >= edge):
                        stop = float(ext) - TICK if side > 0 else float(ext) + TICK
                        out.append(sig(b, j, side, stop, "XM04_" + ("LONG" if side > 0 else "SHORT"),
                                       info={"gap_edge": edge, "level": lvl}))
                        break
                    continue
                if st == 1 and j - 2 >= s0 and j >= 1:
                    hv, hi_i, lv_, lo_i = sw[0][j - 1], sw[1][j - 1], sw[2][j - 1], sw[3][j - 1]
                    if side > 0 and np.isfinite(hv) and _same(b, int(hi_i), j) and c[j] > hv and l[j] > h[j - 2]:
                        st, edge, rh = 2, float(l[j]), float(h[j])        # break of the last high with a bullish gap
                    elif side < 0 and np.isfinite(lv_) and _same(b, int(lo_i), j) and c[j] < lv_ and h[j] < l[j - 2]:
                        st, edge, rl = 2, float(h[j]), float(l[j])        # break of the last low with a bearish gap
    return sorted(out, key=lambda s: (s.k, s.side))


def xm04_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="XM-04", name="Gold Asian session (8 PM New York): the pre-Asian 4-hour high (low) swept, a 1-minute break of "
    "the last low (high) with a fair value gap, in from the gap, stop beyond the sweep, 1:3, break-even at 1:1",
    fn=xm04, ex=xm04_x, tfs=(1,), limits=Limits(1), chan="RBI FOREX", video="zCnAzVSIGIA", strategy=0, category="smc",
    params={"rr": 3.0, "be_r": 1.0, "swing_n": 2, "session_from_ny": 20 * 60, "session_to_ny": 24 * 60},
    assume=[
        "The 4-hour candle before the Asian session is the one from 16:00 to 20:00 New York, built from the minute rows "
        "(the shared 4-hour grid is on UTC and does not hold it); its high and low are used once 20:00 has passed.",
        "The sweep, the structure break and the entry all happen between 20:00 and midnight New York (the video's Asian "
        "session, 8 PM to 12 AM); a sweep is any trade through the level.",
        "'The last high (low)' is the latest 1-minute swing high (low) confirmed before the break bar (2-bar fractal, "
        "the video marks it by eye) in the same gold day; the break is a 1-minute close beyond it.",
        "The fair value gap is the three-candle gap that the breaking candle completes (its low above the high of the "
        "candle two before, mirrored for shorts); any size counts.",
        "The entry is a market order at the close of the first 1-minute bar that trades back into the gap (the gap's "
        "near edge reached), as the video does not say limit or market.",
        "'Without taking the next high (low) first': if a bar makes a higher high (lower low) than the break leg before "
        "the pullback into the gap, the setup is skipped for that side that day.",
        "The stop sits one tick beyond the swept extreme (the lowest low or highest high since the sweep), as the "
        "video gives no buffer; one trade a day, as the video sets no limit; an open trade closes at gold's day end.",
    ]))
