"""YouTube 100 (gold), 6 Dec 2026 - smc strategies YM-08..YM-09. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import TICK, T, XExits, _daily, _swings, sig
from yt_engine import Limits

RECORDS = []


def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, lo_val): the last 2-bar-fractal pivot high / low confirmed by each bar (a short: mirrored)."""
    hv, hi, lv, li, _, _ = _swings(b, cache, ("g100m10", tag), n)
    return (hv, lv) if s > 0 else (-lv, -hv)


# === YM-08  Funded Trading Plus: ICT Silver Bullet on 5 minutes - previous-day liquidity swept in a New York hour, a
#     market structure shift, entry back into the fair value gap, stop past its first candle, opposing liquidity
#     (video zI0lDk0lHQw, strategy 0) ===============================================================================

def ym08(m, B, p, cache):
    b = B[5]
    D = _daily(m, cache)
    n = p["swing_n"]
    ny = b.ny0
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, lv = _SW(b, cache, 5, n, s)
        body = C - O
        for d in range(1, len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 30:
                continue
            low_lvl = float(D.l[d - 1]) if s > 0 else -float(D.h[d - 1])     # signed: the liquidity swept (below)
            opp = float(D.h[d - 1]) if s > 0 else -float(D.l[d - 1])         # signed: the opposing liquidity (above)
            for lo, hi in p["windows_ny"]:
                idx = [j for j in range(a, z) if lo <= ny[j] < hi]
                if len(idx) < 4:
                    continue
                last = idx[-1]
                sw = -1
                for j in idx:
                    if L[j] < low_lvl:
                        sw = j                                              # the latest bar sweeping the level
                        continue
                    if sw < 0 or j - sw > p["mss_bars"] or not np.isfinite(hv[sw]):
                        continue
                    if not (C[j] > hv[sw] and C[j] > O[j]):
                        continue                                            # market structure shift up (signed)
                    prior = body[max(a, j - p["disp_lookback_bars"]):j]
                    if len(prior) < 5 or body[j] <= np.mean(np.abs(prior)):
                        continue                                            # displacement: a bigger-than-usual body
                    k = -1
                    for t in range(j, sw, -1):                              # latest three-candle gap with its middle candle >= sweep
                        if t - 1 >= sw and t - 2 >= a and L[t] > H[t - 2]:
                            k = t
                            break
                    if k < 0:
                        continue
                    entry, stop = float(L[k]), float(L[k - 2]) - TICK
                    if not (entry > stop and opp - entry >= p["min_target_usd"]):
                        sw = -1
                        continue
                    out.append(sig(b, j, s, s * stop, "YM08_" + ("LONG" if s > 0 else "SHORT"),
                                   entry_limit=s * entry, expire_k=int(b.i1[last]), target_px=s * opp,
                                   info={"gap_bar": int(k)}))
                    sw = -1                                                 # a sweep is traded once
    return sorted(out, key=lambda x: (x.k, x.side))


def ym08_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YM-08", name="Gold 5-minute Silver Bullet: previous day's high/low swept in a New York window (03-04, 10-11, 14-15), "
    "a structure shift with displacement, limit into the fair value gap, stop past its first candle, target the opposing liquidity",
    fn=ym08, ex=ym08_x, tfs=(5,), limits=Limits(99, False, False), chan="Funded Trading Plus", video="zI0lDk0lHQw", strategy=0,
    category="smc", params={"windows_ny": ((T(3, 0), T(4, 0)), (T(10, 0), T(11, 0)), (T(14, 0), T(15, 0))),
                            "swing_n": 2, "mss_bars": 12, "disp_lookback_bars": 14, "min_target_usd": 1.5},
    assume=[
        "Liquidity level: the video offers the daily, weekly or previous-session high/low with no default; its worked example is yesterday's high/low, so the previous gold day's high/low is used (option rule).",
        "Target: 2:1 or the opposing liquidity with no default; the worked example takes the opposing liquidity (yesterday's low for a short), so the target is the previous day's other extreme (option rule).",
        "The three windows are the clock New York time (the video's), the first hour of each; the sweep, the shift and the gap's setup must all happen on bars starting inside one window (the video drops the idea if not in the first hour); the limit order rests to the window's end.",
        "A sweep is a 5-minute bar whose wick trades beyond the level inside the window; the latest sweeping bar counts and a sweep is traded once.",
        "The market structure shift is the first close, within 12 bars (one hour) of the sweep, beyond the last 2-bar-fractal swing high (low) confirmed when the sweep happened, on a candle in the trade direction (the video shows it only by example).",
        "Displacement ('the big momentum candle') is the shifting candle whose body exceeds the average body of the previous 14 candles.",
        "The fair value gap is the latest standard three-candle gap whose middle candle is the sweep bar or later and which is complete by the shifting candle; entry is a limit at its near edge (first touch, since the video does not say edge or midpoint); stop one tick past the gap's first candle.",
        "The 15-pip forex / 10-point index minimum to the next liquidity is taken as 15 pips with gold's pip = 0.10, i.e. $1.5 from entry to the target, else no trade.",
        "No trade limit is stated: one position at a time, no daily cap (up to one per window in practice).",
    ]))


# === YM-09  The Novel Trading: the previous day's high (low) taken, then a 15-minute structure break the other way is
#     traded; stop on the last high (low), 1:1 (video ni0Fk6fsstk, strategy 0) ========================================

def ym09(m, B, p, cache):
    b = B[15]
    D = _daily(m, cache)
    n = p["swing_n"]
    out = []
    for s in (1, -1):                      # signed long = after the previous day's LOW is taken, buy the break up
        O, H, L, C = _S(b, s)
        hv, lv = _SW(b, cache, 15, n, s)
        for d in range(1, len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 8:
                continue
            lvl = float(D.l[d - 1]) if s > 0 else -float(D.h[d - 1])
            taken = -1
            for j in range(a, z - 1):
                if taken < 0:
                    if L[j] < lvl:
                        taken = j
                    continue
                prev = hv[j - 1]
                if np.isfinite(prev) and C[j] > prev:
                    stop = float(np.min(L[taken:j + 1])) - TICK       # the extreme since the take (signed)
                    if float(C[j]) - stop <= p["max_stop_pips"] * p["pip_usd"]:
                        out.append(sig(b, j, s, s * stop, "YM09_" + ("LONG" if s > 0 else "SHORT"),
                                       info={"level": s * lvl}))
                    break
    return sorted(out, key=lambda x: (x.k, x.side))


def ym09_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YM-09", name="Gold 15-minute structure break after the previous day's high (low) is taken: sell (buy) the close through the "
    "last swing low (high); stop on the extreme of the take, 1:1",
    fn=ym09, ex=ym09_x, tfs=(15,), limits=Limits(1), chan="The Novel Trading", video="ni0Fk6fsstk", strategy=0,
    category="smc", params={"rr": 1.0, "swing_n": 2, "max_stop_pips": 500, "pip_usd": 0.10},
    assume=[
        "Direction: the video's examples show both a sell and a buy after the high is taken; the first stated is used - sell after the previous day's high is taken (the reversal), and the mirror (buy after the previous day's low is taken).",
        "The 15-minute structure break is the first close through the last confirmed 2-bar-fractal swing low (high), the shared pivot definition of a structure break (the video only draws it); taken on the close, the order is at the next open.",
        "'The last high' for the stop is the highest high (lowest low) since the previous day's high (low) was first taken, one tick beyond; the 500-pip alternative is not the stop (option rule: the example uses the last high), but a trade whose stop would exceed the 500-pip maximum is skipped.",
        "Gold's pip is 0.10 dollars, so 500 pips = $50.",
        "The previous day is the previous gold day (17:00 to 17:00 New York); the take may happen any time of the day and the break any time after it, same day, no session limit (none stated).",
        "One trade a day, as in the video's examples; target 1:1 (the 500-pip target is its approximate size, not a second rule).",
    ]))
