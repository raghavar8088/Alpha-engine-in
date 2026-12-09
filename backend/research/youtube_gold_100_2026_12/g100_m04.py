"""YouTube 100 (gold), 6 Dec 2026 - smc strategies YM-01..YM-03. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (TICK, XExits, _atr, _cached, _daily, _last_done, _nearest_beyond, _pivot_lists, _swings, sig)
from yt_engine import Limits

RECORDS = []


# ---- shared helpers: every rule is coded for a long in "signed" prices (x side), so a short is the same code mirrored ----

def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, hi_idx, lo_val, lo_idx, prev_hi_val, prev_lo_val): the last 2-bar-fractal pivots confirmed per bar."""
    hv, hi, lv, li, phv, plv = _swings(b, cache, ("g100m04", tag), n)
    if s > 0:
        return hv, hi, lv, li, phv, plv
    return -lv, li, -hv, hi, -plv, -phv


def _pts(b, cache, tag, n, s):
    """Signed confirmed pivot highs as (confirming bar, value) in order (a short uses the pivot lows, negated)."""
    def calc():
        hs, ls = _pivot_lists(b, cache, ("g100m04", tag), n)
        return list(hs) if s > 0 else [(k, -v) for k, v in ls]
    return _cached(cache, ("g100_m04_pts", tag, n, s), calc)


def _prev_day_high(D, d, s):
    """Previous gold day's high (a short: its low, negated) in signed prices; NaN on day 0."""
    if d < 1:
        return np.nan
    return float(D.h[d - 1]) if s > 0 else -float(D.l[d - 1])


def _near_above(pts, known_by, ref, min_dist, pdh, lookback):
    """Nearest liquidity above ref (signed): the nearest confirmed swing high or the previous day's high, >= min_dist away."""
    best = _nearest_beyond(pts, known_by, ref, 1, min_dist, lookback)
    if np.isfinite(pdh) and pdh - ref >= min_dist and (not np.isfinite(best) or pdh < best):
        best = pdh
    return best


# === YM-01  Keepssy: 15-minute order block after a liquidity sweep and a displacement with a fair value gap; limit at the
#     block's mean threshold, stop beyond the block, liquidity target (video cyDxSfcUyWE, strategy 0) =====================

def ym01(m, B, p, cache):
    b = B[15]
    D = _daily(m, cache)
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, hi, lv, li, _, _ = _SW(b, cache, 15, n, s)
        pts = _pts(b, cache, 15, n, s)
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 8:
                continue
            pdh = _prev_day_high(D, d, s)
            used = set()
            for sw in range(a + 1, z - 2):
                if not (np.isfinite(lv[sw]) and np.isfinite(hv[sw]) and L[sw] < lv[sw]):
                    continue                                    # no swing low (high) swept by this candle's wick
                hold = float(hv[sw])                            # the last high at the time of the sweep
                for j in range(sw + 1, min(sw + 1 + p["disp_bars"], z - 1)):
                    if C[j] <= hold:
                        continue
                    if j not in used and C[j] > O[j]:
                        r = j
                        while r - 1 > sw and C[r - 1] > O[r - 1]:
                            r -= 1
                        ob = r - 1
                        fvg = any(L[t] > H[t - 2] for t in range(ob + 2, j + 1))
                        if ob >= sw and C[ob] < O[ob] and fvg:
                            mean = (O[ob] + C[ob]) / 2.0
                            stop = float(L[ob]) - TICK
                            tgt = _near_above(pts, j, max(hold, float(C[j])), TICK, pdh, p["liq_lookback"])
                            if np.isfinite(tgt) and stop < mean < C[j]:
                                used.add(j)
                                exp = int(b.i1[min(j + p["expire_bars"], z - 1)])
                                out.append(sig(b, j, s, s * stop, "YM01_" + ("LONG" if s > 0 else "SHORT"),
                                               entry_limit=s * mean, expire_k=exp, target_px=s * tgt,
                                               info={"close_stop": s * mean, "ob": int(ob)}))
                    break                                       # the first close beyond the high is the displacement
    return sorted(out, key=lambda x: (x.k, x.side))


def ym01_x(m, B, p, cache):
    return XExits(target_r=None, close_stop=(B[15],))


RECORDS.append(dict(
    sid="YM-01", name="Gold 15-minute order block after a liquidity sweep and a displacement with a fair value gap; limit at "
    "the block's mean threshold, stop under the block, target the liquidity above the old high; out on a body close through the threshold",
    fn=ym01, ex=ym01_x, tfs=(15,), limits=Limits(99, False, False), chan="Keepssy", video="cyDxSfcUyWE", strategy=0,
    category="smc", params={"swing_n": 2, "disp_bars": 6, "expire_bars": 8, "liq_lookback": 192},
    assume=[
        "The 15-minute chart is the entry and order-block frame (the video's examples use 1-hour, 15-minute and 5-minute); the 1-hour bias is context, not a filter.",
        "Swing points are 2-bar fractals (the video marks them by eye); liquidity is a pool of stops: a swing low (high) for the sweep, and for the target the nearest "
        "confirmed 15-minute swing high (low) above (below) the old high or the previous gold day's high (low), within 192 bars (two days).",
        "The sweep is a candle whose wick trades beyond the last confirmed swing low (high); 'the last high' is the last confirmed swing high (low) at that moment.",
        "Displacement is the first candle within 6 candles after the sweep that closes beyond that high (below that low) and closes in its direction, with a fair value gap in the run.",
        "The order block is the last down-close (up-close) candle before the run of up-close (down-close) candles that ends at the displacement candle; it must be the sweep candle or later.",
        "The fair value gap is the three-candle gap (the third candle's low above the first candle's high) whose first candle is the order block or later, so it sits behind the block; any size counts.",
        "Mean threshold is the middle of the block's body; the stop is one tick beyond the block's low (high) wick; the limit order rests 8 candles (two hours) then is cancelled, and no chasing.",
        "The early exit 'a body closes beyond the mean threshold' is a 15-minute close below (above) the threshold, taken at the next open once in the trade.",
        "No target multiple is stated, so the target is the liquidity level above; a signal needs such a level (liquidity waiting in the direction), else it is skipped.",
        "No trade limit is stated: one position at a time, no daily cap; the same displacement is traded once.",
    ]))


# === YM-02  Trading Notes: 1-hour trend and a fresh fair value gap after a break of structure in the lower half of the
#     move; a 5-minute liquidity grab with a change of character inside it; stop beyond the grab, target the next 1-hour
#     level (video aoI1JCbYr0s, strategy 0) =====================================================================

def ym02(m, B, p, cache):
    b1, b5 = B[60], B[5]
    D = _daily(m, cache)
    n = p["swing_n"]
    atr1 = _atr(b1, cache, ("g100m04", 60), p["atr_n"])
    out = []
    for s in (1, -1):
        O1, H1, L1, C1 = _S(b1, s)
        O5, H5, L5, C5 = _S(b5, s)
        hv1, hi1, lv1, li1, phv1, plv1 = _SW(b1, cache, 60, n, s)
        hv5, _, lv5, _, _, _ = _SW(b5, cache, 5, n, s)
        pts1 = _pts(b1, cache, 60, n, s)
        for d in range(len(b1.b0)):
            a1, z1 = int(b1.b0[d]), int(b1.b1[d])
            a5, z5 = int(b5.b0[d]), int(b5.b1[d])
            if z1 - a1 < 4 or z5 - a5 < 20:
                continue
            pdh = _prev_day_high(D, d, s)
            gaps = []                                            # fair value gaps of this gold day, known when bar t completes
            for t in range(a1 + 2, z1):
                lo_i = int(li1[t - 2])
                if not (L1[t] > H1[t - 2] and lo_i >= 0 and np.isfinite(hv1[t - 2]) and np.isfinite(lv1[t - 2])):
                    continue
                if not (hv1[t - 2] > phv1[t - 2] and lv1[t - 2] > plv1[t - 2]):
                    continue                                     # the trend at the first candle: higher highs and higher lows
                if not max(C1[t - 1], C1[t]) > hv1[t - 2]:
                    continue                                     # a break of structure right before / with the gap
                top, bot = float(L1[t]), float(H1[t - 2])
                if np.isfinite(pdh) and top <= pdh <= top + atr1[t]:
                    continue                                     # right under the previous day's high (low): a major barrier
                dead = z1
                for x in range(t + 1, z1):
                    if C1[x] < bot:
                        dead = x
                        break
                known = int(np.searchsorted(b5.i1, b1.i1[t], "right"))
                gaps.append(dict(top=top, bot=bot, t=t, lo_i=lo_i, known=max(known, a5), dead=dead, touched=False, used=False))
            if not gaps:
                continue
            pend = []                                            # (grab bar, change-of-character level, lowest low, gap)
            for q in range(a5, z5 - 1):
                qh = _last_done(b1, b5, q)
                for g in gaps:
                    if g["known"] <= q and not g["touched"] and L5[q] <= g["top"]:
                        g["touched"] = True                      # the pull back into the gap (its first touch)
                        lo = float(L1[g["lo_i"]])
                        hi = float(H1[g["lo_i"]:max(qh, g["t"]) + 1].max())
                        if g["top"] > lo + 0.5 * (hi - lo):
                            g["used"] = True                     # not in the lower half of the move: skipped
                    if g["touched"] and not g["used"] and qh >= g["dead"]:
                        g["used"] = True                         # a 1-hour close below the gap: invalid
                    if g["touched"] and not g["used"] and not any(x[3] is g for x in pend) \
                            and np.isfinite(lv5[q]) and np.isfinite(hv5[q]) and L5[q] < lv5[q] < C5[q] \
                            and L5[q] <= g["top"] and H5[q] >= g["bot"]:
                        pend.append([q, float(hv5[q]), float(L5[q]), g])
                keep = []
                fired = False
                for x in pend:
                    if q > x[0] + p["choch_bars"]:
                        continue
                    x[2] = min(x[2], float(L5[q]))
                    if not fired and C5[q] > x[1]:
                        stop = x[2] - TICK
                        ref = float(C5[q])
                        if stop < ref and qh >= 0:
                            tgt = _near_above(pts1, qh, ref, ref - stop, pdh, 10 ** 9)
                            if np.isfinite(tgt):
                                out.append(sig(b5, q, s, s * stop, "YM02_" + ("LONG" if s > 0 else "SHORT"),
                                               target_px=s * tgt, info={"gap_top": s * x[3]["top"]}))
                                x[3]["used"] = True
                                fired = True
                        continue
                    keep.append(x)
                pend = [x for x in keep if not x[3]["used"]]
    return sorted(out, key=lambda x: (x.k, x.side))


def ym02_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YM-02", name="Gold 1-hour trend with a fresh fair value gap after a break of structure (lower half of the move); "
    "5-minute liquidity grab and change of character inside it; stop beyond the grab, target the next 1-hour level",
    fn=ym02, ex=ym02_x, tfs=(5, 60), limits=Limits(99, False, False), chan="Trading Notes", video="aoI1JCbYr0s", strategy=0,
    category="smc", params={"swing_n": 2, "choch_bars": 12, "atr_n": 14},
    assume=[
        "The video's suggested 1-hour and 5-minute combination is used (a half-ratio or finer entry frame is allowed; 5 minutes is the stated one).",
        "Swing points are 2-bar fractals (the video marks them by eye) on the 1-hour and 5-minute charts.",
        "Trend (higher highs and higher lows, mirrored for shorts) is the last two confirmed 1-hour swing highs and lows both rising at the gap's first candle.",
        "Break of structure: a 1-hour close above the last confirmed swing high on the gap's middle or last candle; the gap is the three-candle gap, any size, within the same gold day.",
        "The move for the 0 / 0.5 / 1 box runs from the last confirmed swing low at the gap's first candle to the highest completed 1-hour high when price first returns to the gap; the gap's upper edge must lie at or below the 0.5 level then (lower half; mirrored).",
        "Unmitigated and the pull back: the gap is traded only from its first touch by a 5-minute low; a 1-hour close below the gap's lower edge (above for shorts) invalidates it.",
        "'Too close to obvious barriers' is coded as the previous gold day's high (a short: low) lying within one 1-hour ATR(14) above (below) the gap; such gaps are skipped.",
        "Liquidity grab: a 5-minute candle in the gap whose wick trades below the last confirmed 5-minute swing low and closes back above it.",
        "Change of character (required, since the task names it): within 12 five-minute candles of the grab (the grab candle itself included), a 5-minute close above the last confirmed 5-minute swing high of the moment of the grab; the entry is a market order at the next open.",
        "The stop is one tick beyond the lowest low (highest high) from the grab until the change of character; the next important 1-hour level is the nearest confirmed 1-hour swing high or the previous day's high above the entry at least one stop distance away; no such level means no trade.",
        "One trade per gap; no session, risk or trade-count rules are stated, so one position at a time and no daily cap.",
    ]))


# === YM-03  TradingLab: a fresh fair value gap after a break of structure, in the lower half of the move, a close in or
#     above the gap; stop at the gap candle's low, target the move's high (video ZTMregh_428, strategy 0) ===================

def ym03(m, B, p, cache):
    b = B[15]
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, hi, lv, li, _, _ = _SW(b, cache, 15, n, s)
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 6:
                continue
            gaps = []
            for j in range(a + 3, z - 1):                        # z - 1: an order needs a next row in the same day
                keep, done = [], False
                for g in gaps:
                    if L[j] <= g["top"]:                         # the first return into the gap; it is mitigated either way
                        if done or C[j] < g["bot"]:
                            continue                             # a close through and below the gap: invalid
                        lo = float(L[g["li"]:j + 1].min())
                        mv = float(H[g["li"]:j + 1].max())
                        stop = g["stop"]
                        if g["top"] <= lo + 0.5 * (mv - lo) and stop < C[j] < mv:
                            out.append(sig(b, j, s, s * stop, "YM03_" + ("LONG" if s > 0 else "SHORT"),
                                           target_px=s * mv, info={"gap_top": s * g["top"]}))
                            done = True
                        continue
                    keep.append(g)
                gaps = keep
                a0 = j - 2
                if L[j] > H[a0] and np.isfinite(hv[a0 - 1]) and li[a0] >= a and max(C[a0], C[j - 1]) > hv[a0 - 1]:
                    gaps.append(dict(top=float(L[j]), bot=float(H[a0]), li=int(li[a0]), stop=float(L[j - 1]) - TICK))
    return sorted(out, key=lambda x: (x.k, x.side))


def ym03_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YM-03", name="Gold 15-minute fresh fair value gap after a break of structure in the lower half of the move; "
    "a close in or above the gap; stop at the gap candle's low, target the high of the move",
    fn=ym03, ex=ym03_x, tfs=(15,), limits=Limits(99, False, False), chan="TradingLab", video="ZTMregh_428", strategy=0,
    category="smc", params={"swing_n": 2},
    assume=[
        "The video states no time frame and shows no gold example; the 15-minute chart is used, the frame of the other smart-money gold books of this collection.",
        "Swing points are 2-bar fractals (the video marks them by eye); a gap is the three-candle gap (the third candle's low above the first candle's high), any size, inside one gold day.",
        "Break of structure: a close above the last confirmed swing high on the gap's first or middle candle; the low of the move is the last confirmed swing low (on the same gold day).",
        "Unmitigated: the gap is traded only on its first return, the first candle whose low trades into it; if that candle closes below the gap's lower edge the gap is dead, otherwise it is mitigated after the trade.",
        "Lower half: at the entry candle the gap's upper edge is at or below the midpoint of the move (the move's low to the highest high so far); a short is the mirror.",
        "The candle closing in or above the gap is the entry candle, taken at the next open (the video's entry price is not stated; a market entry on that close is its example).",
        "'The candle that made the gap' is the big middle candle of the three; the stop is one tick below its low (a short: above its high). The target is the move's highest high (lowest low) at the entry; a trade needs it above the close.",
        "The support / resistance confluence is called a plus, not a rule, so it is not coded.",
        "No session, risk or trade-count rules are stated: one position at a time, no daily cap.",
    ]))
