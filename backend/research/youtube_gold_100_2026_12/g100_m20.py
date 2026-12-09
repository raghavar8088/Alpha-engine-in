"""YouTube 100 (gold), 6 Dec 2026 - intraday, price action and scalping strategies YI-11, YP-04 and YS-29. Each block codes
one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows),
the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, XExits, _bb, _cached, _cci, _daily, _swings, sig
from yt_engine import Limits

RECORDS = []


# === YI-11  Online Trading Signals: 15-minute Bollinger (20, 2) pullback - upper-band candle, lower-band candle, middle-band
#     candle; a trend line from candle 1 to candle 3, entry on its breakout, stop below the lower band, 1:1.5
#     (video 9gW05E65JGI, strategy 0) ================================================================================

def _yi11_side(b, up, lo, mid, side, p, out):
    """One side on mirrored prices (price x side): the long reads as the video, the short is its exact mirror."""
    s = float(side)
    O, C = s * np.asarray(b.o, float), s * np.asarray(b.c, float)
    H = s * np.asarray(b.h if side > 0 else b.l, float)            # the candle's extreme towards candle 1 / the line
    L = s * np.asarray(b.l if side > 0 else b.h, float)            # the extreme towards the far band (candle 2)
    U = up if side > 0 else -lo
    Lo = lo if side > 0 else -up
    M = s * mid
    day = np.asarray(b.day)
    bot = np.minimum(O, C)
    body_mid = (O + C) / 2.0
    wick_mid = (L + bot) / 2.0
    ok = np.isfinite(U) & np.isfinite(Lo) & np.isfinite(M)
    c1 = ok & (H >= U)                                                  # touches or exits the upper band
    c2 = ok & (L < Lo) & ((Lo >= wick_mid) | (Lo >= body_mid))         # half its body or half its wick outside the band
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        i1 = i2 = i3 = -1
        for j in range(a, z - 1):                                       # a signal needs a next row in the same day
            if i3 >= 0 and j > i3 + 1:                                  # the breakout: a close beyond the trend line
                line = H[i1] + (H[i3] - H[i1]) * (j - i1) / (i3 - i1)
                if C[j] > line and np.isfinite(Lo[j]) and Lo[j] < C[j]:
                    out.append(sig(b, j, side, s * Lo[j], "YI11_" + ("LONG" if side > 0 else "SHORT"),
                                   info={"c1": int(i1), "c3": int(i3)}))
                    i1 = i2 = i3 = -1
            if i1 >= 0 and i2 >= 0 and i3 < 0 and j > i2 + 1 and C[j] < O[j] and H[j - 1] >= M[j - 1] and H[j - 1] < H[i1]:
                i3 = j - 1                                              # the middle-band candle, then a red candle
            if i1 >= 0 and c2[j] and j > i1:
                i2, i3 = j, -1                                          # a new candle 2 starts a new pattern
            if c1[j]:
                i1, i2, i3 = j, -1, -1                                  # a new upper-band touch drops the pattern


def yi11(m, B, p, cache):
    b = B[15]
    mid, up, lo = _bb(b, cache, ("g100_yi11", 15), p["bb_n"], p["bb_k"])
    out = []
    _yi11_side(b, np.asarray(up, float), np.asarray(lo, float), np.asarray(mid, float), 1, p, out)
    _yi11_side(b, np.asarray(up, float), np.asarray(lo, float), np.asarray(mid, float), -1, p, out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi11_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-11", name="Gold 15-minute Bollinger (20, 2) pullback: upper-band candle, lower-band candle, middle-band "
    "candle, long on the breakout of the trend line from candle 1 to 3; stop below the lower band, 1:1.5 (short mirrored)",
    fn=yi11, ex=yi11_x, tfs=(15,), limits=Limits(99, False, False), chan="Online Trading Signals ( Scalping Channel )",
    video="9gW05E65JGI", strategy=0, category="intraday", params={"bb_n": 20, "bb_k": 2.0, "rr": 1.5},
    assume=[
        "Candle 1 is a 15-minute candle whose high touches or exceeds the upper band; the latest such candle before candle 2 is used (the video fixes no distance back, so no bar count is used). A pattern stays live until its breakout, until a new candle 2 replaces its candle 2 (a later candle crossing the lower band by half its body or wick, which starts a new pattern), or until a candle touches the upper band again, which drops it and makes that candle the new candle 1.",
        "Candle 2 is a candle after candle 1 whose low is under the lower band and where the band reaches at least halfway into its body (band at or above the body's midpoint) or halfway down its lower wick (band at or above the wick's midpoint).",
        "Candle 3 is the first candle after candle 2 (not the next one) whose high touches the middle band and is lower than candle 1's high, and which is followed by a red candle ('even by one red candle'); the pattern is known at that red candle's close.",
        "The trend line runs from candle 1's high to candle 3's high (the video draws it through the tops); a breakout is a 15-minute close above the line, on a candle after the red one; the first such close is the signal and the pattern is then used up.",
        "The video's optional extras (the breakout candle crossing the middle band) are not required, and its 'fake breakout' exit is undefined and not coded.",
        "The entry is a market order at the next open after the breakout close; the stop is exactly the lower band of the breakout candle (no buffer, the video states none).",
        "The target is 1.5 R, the first number of 'one to 1.5 or even more'; 'or more' is not coded.",
        "The short is the stated mirror (lower-band candle 1, upper-band candle 2, trend line through the lows, close below it, stop at the upper band).",
        "The video gives no trade limit: one position at a time, no daily cap, any hour of the gold day.",
    ]))


# === YP-04  Market Pulse Xau: 1-hour pin bar or engulfing at the previous day's high or low, confirmed by the next candle,
#     stop beyond the pattern, 2R (video 4G_TcAbirNI, strategy 0) =====================================================

def yp04(m, B, p, cache):
    b = B[60]
    D = _daily(m, cache)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    r = h - l
    bh, bl = np.maximum(o, c), np.minimum(o, c)
    with np.errstate(invalid="ignore", divide="ignore"):
        bull_pin = (r > 0) & ((bl - l) >= p["wick_x"] * (bh - bl)) & (bl >= l + (1 - p["third"]) * r)
        bear_pin = (r > 0) & ((h - bh) >= p["wick_x"] * (bh - bl)) & (bh <= h - (1 - p["third"]) * r)
        pb, pt = np.r_[np.nan, bl[:-1]], np.r_[np.nan, bh[:-1]]
        po, pc = np.r_[np.nan, o[:-1]], np.r_[np.nan, c[:-1]]
        bull_eng = (r > 0) & (c > o) & (pc < po) & (o <= pc) & (c >= po) & (c >= l + (1 - p["close_q"]) * r)
        bear_eng = (r > 0) & (c < o) & (pc > po) & (o >= pc) & (c <= po) & (c <= h - (1 - p["close_q"]) * r)
    long_pat = bull_pin | bull_eng
    short_pat = bear_pin | bear_eng
    ny = np.asarray(b.ny0, np.int64)
    asia = (ny >= p["asia_from_ny"]) | (ny < p["asia_to_ny"])
    out = []
    for d in range(1, len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        pdh, pdl = float(D.h[d - 1]), float(D.l[d - 1])
        for j in range(a, z - 2):                                       # j + 1 is the confirming candle, needs a next row
            if asia[j]:
                continue
            at = (l[j] <= pdh <= h[j]) or (l[j] <= pdl <= h[j])         # the pattern candle's range holds a level
            if not at:
                continue
            k = j + 1
            if long_pat[j] and c[k] > h[j]:
                out.append(sig(b, k, 1, l[j], "YP04_LONG", info={"pat": int(j)}))
            elif short_pat[j] and c[k] < l[j]:
                out.append(sig(b, k, -1, h[j], "YP04_SHORT", info={"pat": int(j)}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YP-04", name="Gold 1-hour pin bar or engulfing at the previous day's high or low, confirmed by the next candle "
    "closing beyond it; stop beyond the pattern's extreme, 2R",
    fn=yp04, ex=yp04_x, tfs=(60,), limits=Limits(99, False, False), chan="Market Pulse Xau", video="4G_TcAbirNI",
    strategy=0, category="price_action",
    params={"wick_x": 2.0, "third": 1 / 3, "close_q": 0.25, "rr": 2.0, "asia_from_ny": T(19, 0), "asia_to_ny": T(3, 0)},
    assume=[
        "The only levels coded are the previous gold day's high and low; support/resistance zones are drawn by eye and round numbers have no stated step, so both are left out.",
        "'At a level' means the pattern candle's high-low range contains the previous day's high or low (either level for either direction); the level is known before the candle forms.",
        "Pin bar: the rejection wick (lower for a long) is at least 2 times the body and the whole body sits in the top third of the candle's range (bottom third for a short); the 2.5 to 3 times 'ideal' is not required.",
        "Engulfing: the candle's body covers the whole body of the prior candle (open at or beyond the prior close, close at or beyond the prior open, the prior candle of the opposite colour) and it closes in the top 25% of its range (bottom 25% for a short).",
        "The confirmation is the next 1-hour candle closing beyond the pattern candle's high (low for a short), the same trigger for pin and engulfing; the entry is a market order at the next open after that close ('on the close of the confirmation candle'); the retest entry has no trigger and is not coded.",
        "The stop is exactly the pattern candle's low (high for a short), the wick extreme for a pin and the engulfing low for an engulfing; the video's wick buffer has no size, so none is used.",
        "The target is exactly 2R, the stated minimum; 'the next level' is not defined numerically and is not used.",
        "The ATR size filter is garbled in the captions and is left out.",
        "The Asian session is 19:00 to 03:00 New York (the package's definition); patterns whose candle starts in it are not traded (a confirming candle may fall in London).",
        "The video gives no trade limit: one position at a time, no daily cap.",
    ]))


# === YS-29  scalping day trading fx: 5-minute EMA 20/50/100 stack, a retest of the EMA, the CCI leaving its outer band and
#     crossing the middle level, a candle of the trade's colour; stop at the last swing, 1:1.5
#     (video d8XpxWTla-A, strategy 0) ================================================================================

def _ys29_arr(b, cache, p):
    def calc():
        c = np.asarray(b.c, float)
        return I.ema(c, p["ema1"]), I.ema(c, p["ema2"]), I.ema(c, p["ema3"]), _cci(b, p["cci_n"])
    return _cached(cache, ("g100_ys29_arr", 5, p["ema1"], p["ema2"], p["ema3"], p["cci_n"]), calc)


def ys29(m, B, p, cache):
    b = B[5]
    e1, e2, e3, cci = _ys29_arr(b, cache, p)
    sw = _swings(b, cache, "g100_ys29", p["swing_n"])
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day)
    n = len(c)
    idx = np.arange(n)
    out = []
    for side in (1, -1):
        s = float(side)
        stack = (s * e1 > s * e2) & (s * e2 > s * e3)
        retest = stack & ((l <= e1) if side > 0 else (h >= e1))      # the candle trades into the EMA 20
        band = (s * cci <= -p["band"])
        u = np.maximum.accumulate(np.where(band, idx, -1))              # the latest bar in the outer band
        first = band & ~np.r_[False, band[:-1]]
        vs = np.maximum.accumulate(np.where(first, idx, -1))            # the first bar of the visit that bar belongs to
        r = np.maximum.accumulate(np.where(retest, idx, -1))
        colour = (c > o) if side > 0 else (c < o)
        cand = np.flatnonzero(stack & colour & (s * cci >= p["mid"]) & (u >= 0) & (idx > u) & (r >= 0)
                              & (r >= vs[np.maximum(u, 0)]))
        used = set()
        for j in cand:
            j = int(j)
            uj = int(u[j])
            if uj in used or vs[uj] in used:
                continue
            if side > 0:
                sv, si = sw[2][j], sw[3][j]
            else:
                sv, si = sw[0][j], sw[1][j]
            if si < 0 or day[int(si)] != day[j] or not np.isfinite(sv) or (c[j] - sv) * side <= 0:
                continue
            if j + 1 >= int(b.b1[int(day[j])]):
                continue
            used.add(int(vs[uj]))
            out.append(sig(b, j, side, float(sv), "YS29_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys29_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-29", name="Gold 5-minute EMA 20/50/100 stack: retest of the EMA 20, the CCI leaving its outer band across "
    "zero, a candle of the trade's colour; stop at the last swing, 1:1.5",
    fn=ys29, ex=ys29_x, tfs=(5,), limits=Limits(99, False, False), chan="scalping day trading fx", video="d8XpxWTla-A",
    strategy=0, category="scalping",
    params={"ema1": 20, "ema2": 50, "ema3": 100, "cci_n": 20, "band": 100.0, "mid": 0.0, "rr": 1.5, "swing_n": 2},
    assume=[
        "The CCI is the default one: length 20 on the typical price, outer bands +100 / -100, middle level 0.",
        "The stack must hold at the signal candle: EMA 20 above 50 above 100 for a buy, the reverse for a sell.",
        "'A retest of the EMA area' is read as a candle whose range trades into the EMA 20 (low at or under it for a buy, high at or over it for a sell) while the stack holds.",
        "The order follows the video: the episode starts at the CCI's most recent visit beyond the outer band (-100 for a buy, +100 for a sell); a retest of the EMA 20 must happen from the first bar of that visit up to the signal candle; the signal is the first candle of the trade's colour (green for a buy, red for a sell) that closes with the CCI back across 0 after the visit; each visit gives at most one signal. No bar count is used.",
        "The stop is the last confirmed 2-bar fractal swing low (high for a sell) (the package's swing helper; the video gives no lookback); it must belong to the signal's own gold day (the day's first bars have no earlier swing in the day, and a stop from the previous day's session is not used), and if it is not beyond the close, there is no trade.",
        "The entry is a market order at the next open after the signal candle's close ('after the candle has closed').",
        "The 5-minute chart is used as the reading says (the video's worked example is on 5 minutes; 1 and 15 are only named); the target is 1.5 R.",
        "The video gives no session or trade limit: one position at a time, no daily cap, any hour of the gold day.",
    ]))
