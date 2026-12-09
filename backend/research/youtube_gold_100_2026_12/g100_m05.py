"""YouTube 100 (gold), 6 Dec 2026 - smc strategies YM-04..YM-06. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (TICK, XExits, _atr, _cached, _daily, _nearest_beyond, _pivot_lists, _swings, sig)
from yt_engine import Limits

RECORDS = []


# ---- shared helpers: a rule is coded for a long in "signed" prices (x side), so a short is the same code mirrored ----

def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, hi_idx, lo_val, lo_idx, prev_hi_val, prev_lo_val): the last n-bar-fractal pivots confirmed per bar."""
    hv, hi, lv, li, phv, plv = _swings(b, cache, ("g100m05", tag), n)
    if s > 0:
        return hv, hi, lv, li, phv, plv
    return -lv, li, -hv, hi, -plv, -phv


def _piv(b, cache, tag, n, s):
    """Signed confirmed pivot highs as (confirming bar, pivot bar, value) in order (a short uses the pivot lows, negated)."""
    def calc():
        hs, ls = _pivot_lists(b, cache, ("g100m05", tag), n)
        if s > 0:
            return [(k, k - n, v) for k, v in hs]
        return [(k, k - n, -v) for k, v in ls]
    return _cached(cache, ("g100_m05_piv", tag, n, s), calc)


# === YM-04  Brad Goh (The Trading Geek): 1-hour order block that caused a market shift, limit at the block on its first
#     return, stop beyond the block, target the next swing beyond the shift (video MxygA1AFspI, strategy 0) =================

def ym04(m, B, p, cache):
    b = B[60]
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, hi, lv, li, phv, plv = _SW(b, cache, 60, n, s)
        pts = [(k, v) for k, _, v in _piv(b, cache, 60, n, s)]
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 6:
                continue
            for j in range(a + 3, z - 1):                        # z - 1: an order needs a next row in the same day
                h0, p0 = hv[j - 1], phv[j - 1]
                if not (np.isfinite(h0) and np.isfinite(p0) and np.isfinite(lv[j - 1]) and np.isfinite(plv[j - 1])):
                    continue
                if not (h0 < p0 and lv[j - 1] < plv[j - 1]):
                    continue                                     # a downtrend: lower highs and lower lows
                if not (C[j] > h0 and C[j - 1] <= h0 and C[j] > O[j]):
                    continue                                     # the market shift: the first close through the last lower high
                r = j
                while r - 1 > a and C[r - 1] > O[r - 1]:
                    r -= 1
                ob = r - 1                                       # the last down candle before the run of up candles that made the shift
                if ob < a or not C[ob] < O[ob]:
                    continue
                if not any(L[t] > H[t - 2] for t in range(ob + 2, j + 1)):
                    continue                                     # no gap (inefficiency) left by the move
                top, bot = float(H[ob]), float(L[ob])
                if float(L[ob + 2:j + 1].min()) <= top:
                    continue                                     # mitigated: price came back into the block before the shift closed
                stop = bot - TICK
                risk = top - stop
                tgt = _nearest_beyond(pts, j, max(float(h0), top + risk), 1, TICK, p["lookback_bars"])
                if not (np.isfinite(tgt) and risk > 0):
                    continue
                exp = int(b.i1[min(j + p["expire_bars"], z - 1)])
                out.append(sig(b, j, s, s * stop, "YM04_" + ("LONG" if s > 0 else "SHORT"), entry_limit=s * top,
                               expire_k=exp, target_px=s * float(tgt), info={"ob": int(ob)}))
    return sorted(out, key=lambda x: (x.k, x.side))


def ym04_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YM-04", name="Gold 1-hour order block that caused a market shift (first close through the last lower high, gap left, "
    "unmitigated); limit at the block on its return, stop beyond the block, target the next swing beyond the shift",
    fn=ym04, ex=ym04_x, tfs=(60,), limits=Limits(99, False, False), chan="Brad Goh (The Trading Geek)", video="MxygA1AFspI",
    strategy=0, category="smc", params={"swing_n": 2, "expire_bars": 12, "lookback_bars": 240},
    assume=[
        "The 1-hour chart gives the trend, the shift, the block and the order (the video suggests 4h or 1h for the trend and 15m or 5m for the entry; the first-named "
        "1-hour is taken for structure, and the order rests as a limit at the block, which the video places at the block, so no smaller chart is needed).",
        "Swing points are 2-bar fractals (the video marks them by eye), used once confirmed; a downtrend (uptrend for shorts) is the last confirmed swing high and low both lower (higher) than the ones before.",
        "The market shift is the first 1-hour close above the last lower high (below the last higher low) that is itself an up (down) candle; 'pierce' is coded as a close, as in a break of structure.",
        "The order block is the last down (up) candle before the unbroken run of up (down) candles that ends at the shift candle; its zone is that candle's high to low, wicks included.",
        "A gap (inefficiency) is a three-candle gap inside the move: some candle's low above the high of the candle two before, the first of the three being the block or later; any size counts, no minimum is given.",
        "Unmitigated: no candle after the block's neighbour (from two candles after the block up to the shift candle) trades down to the block's high (up to its low for shorts); a block touched by the move itself is skipped.",
        "The limit order sits at the block's near edge (its high for a long, low for a short) and rests 12 one-hour candles then is cancelled; the first return fills it, no waiting for a 15-minute shift (optional in the video).",
        "The stop is one tick beyond the block's far edge (below its low for a long); the video's 'last higher low' in one example is not used.",
        "The target is the nearest confirmed 1-hour swing high (low for shorts) beyond both the broken lower high and one stop distance above the entry, within 240 candles; the video gives no distance, and no such swing means no trade ('next block' not coded, a block being the same swing area).",
        "No break-even rule is stated (one example only), so none is coded; no trade limit is stated, so one position at a time and no daily cap.",
    ]))


# === YM-05  Hardik Sharma (Gautam Jha's method): 1-minute previous-day high/low broken, two back-to-back candles beyond it, in on
#     the break of the first candle's extreme, stop past the two candles, half at the previous swing and the rest trailed
#     (video PAGGZXHl2Bc, strategy 0) ======================================================================================

def ym05(m, B, p, cache):
    b = B[1]
    D = _daily(m, cache)
    o, h, l, c = b.o, b.h, b.l, b.c
    n = len(c)
    day = np.asarray(b.day, np.int64)
    ph = np.where(day >= 1, D.h[np.maximum(day - 1, 0)], np.nan)
    pl = np.where(day >= 1, D.l[np.maximum(day - 1, 0)], np.nan)
    atr = _atr(b, cache, ("g100m05", 1), p["atr_n"])
    hs, ls = _pivot_lists(b, cache, ("g100m05", 1), p["swing_n"])
    out = []
    zend = np.asarray(b.b1, np.int64)
    for side in (-1, 1):
        lvl = ph if side < 0 else pl
        col = (c < o) if side < 0 else (c > o)                   # the two candles are red for a short, green for a long
        beyond = (h > lvl) if side < 0 else (l < lvl)
        ok = col & beyond
        cand = np.zeros(n, bool)
        cand[2:-1] = (ok[2:-1] & ok[1:-2] & ~(ok[:-3] & (day[:-3] == day[2:-1]))
                      & (day[1:-2] == day[2:-1]) & (day[3:] == day[2:-1]))
        pts = ls if side < 0 else hs
        pk = np.array([k for k, _ in pts], np.int64)
        pv = np.array([v for _, v in pts], float)
        for j in np.flatnonzero(cand):
            j = int(j)
            d = int(day[j])
            z = int(zend[d])
            first = j - 1
            trig = float(l[first]) - TICK if side < 0 else float(h[first]) + TICK
            stop = float(max(h[first], h[j])) + TICK if side < 0 else float(min(l[first], l[j])) - TICK
            if (side < 0 and c[j] < trig) or (side > 0 and c[j] > trig):
                ref, kw = float(c[j]), {}                         # the first candle's extreme is already broken: a market order
            else:
                ref = trig
                kw = dict(entry_stop=trig, expire_k=int(b.i1[min(j + p["expire_bars"], z - 1)]))
            risk = (stop - ref) * -side
            if not risk > 0 or not np.isfinite(atr[j]) or abs(ref - float(lvl[j])) > p["far_atr"] * float(atr[j]):
                continue
            w = pv[int(np.searchsorted(pk, j - p["lookback_bars"], "left")):int(np.searchsorted(pk, j, "right"))]
            w = w[(w <= ref - risk)] if side < 0 else w[(w >= ref + risk)]
            if not len(w):
                continue
            tgt = float(w.max() if side < 0 else w.min())      # the nearest swing beyond the entry by one stop distance
            out.append(sig(b, j, side, stop, "YM05_" + ("SHORT" if side < 0 else "LONG"),
                           info={"partial_px": float(tgt), "level": float(lvl[j])}, **kw))
    return sorted(out, key=lambda x: (x.k, x.side))


def ym05_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


RECORDS.append(dict(
    sid="YM-05", name="Gold 1-minute previous day's high (low) broken, two back-to-back red (green) candles beyond it, in on the "
    "break of the first candle's low (high); stop past both candles, half at the previous swing, the rest held; two stops end the day",
    fn=ym05, ex=ym05_x, tfs=(1,), limits=Limits(99, False, False, 2), chan="Hardik Sharma", video="PAGGZXHl2Bc", strategy=0,
    category="smc", params={"swing_n": 2, "far_atr": 3.0, "atr_n": 14, "expire_bars": 5, "lookback_bars": 360},
    assume=[
        "The levels are the previous gold day's high and low (17:00 to 17:00 New York, the daily candle); the long side is the video's mirror (an inferred rule).",
        "'Two back-to-back candles beyond the level' are two consecutive 1-minute red (green) candles whose highs (lows) both trade beyond the level; only the first such pair of a run counts, so a longer run gives one signal.",
        "The entry is a stop order one tick under the first red candle's low (above its high for a long), placed when the second candle closes and cancelled after 5 candles; if that second candle already closed below it, a market order at the next open.",
        "'The previous red candle' is unclear (first or the one before the entry); the stop is one tick beyond the higher high (lower low) of the two candles, which covers both readings.",
        "'Far from the levels' is coded as the entry trigger lying more than 3 x the 1-minute ATR(14) from the level; such setups are skipped.",
        "The previous swing is the nearest confirmed 1-minute 2-bar fractal low (high for a long) beyond the entry by at least one stop distance, within 360 minutes; the video gives no measure, and no such swing means no trade.",
        "The engine books partials as half: the 80% / 20% split is coded as half at the swing and half for the rest, the stop moving to the entry after the half is booked.",
        "The trailing method of the last part is not stated and the engine cannot start a trail only after the half is booked, so the rest is held with its stop at the entry until gold's day end (16:55 New York), no trail.",
        "'Two back-to-back stop losses' is coded as two stops in the same gold day (not necessarily consecutive); no other limit is stated, so one position at a time.",
        "Any time of the gold day; no session is stated. The 5-minute chart, volume and VWAP double check is optional in the video and not coded.",
    ]))


# === YM-06  Chart Fanatics: 4-hour range and order block after a structure break; in the discount a 15-minute swing low is
#     swept then the high that made it broken; stop under the sweep, target the range high, 2R at least
#     (video coBMd1vk2Lo, strategy 0) ===================================================================================

def _ym06_setups(b4, cache, n, s):
    """Per 4-hour structure break (signed, a long): (known bar, block high, block low, range low, range high, dead bar)."""
    def calc():
        O, H, L, C = _S(b4, s)
        hv, hi, lv, li, _, _ = _SW(b4, cache, 240, n, s)
        pivs = _piv(b4, cache, 240, n, s)
        pidx = np.array([x[1] for x in pivs], np.int64)
        nb = len(C)
        res = []
        for q in range(2, nb):
            h0 = hv[q - 1]
            if not (np.isfinite(h0) and np.isfinite(lv[q - 1]) and C[q] > h0 >= C[q - 1]):
                continue
            sl = int(li[q - 1])
            if sl < 0 or sl >= q:
                continue
            pos = int(np.searchsorted(pidx, q, "left"))        # the swing high that formed after the break: the first pivot high at or after it
            if pos >= len(pivs):
                continue
            k, ti, top = pivs[pos]
            u = sl
            while u < q and not C[u] > O[u]:
                u += 1
            if u >= q:
                continue
            e = u - 1
            while e >= 0 and not C[e] < O[e]:
                e -= 1
            if e < 0:
                continue
            st = e
            while st - 1 >= 0 and C[st - 1] < O[st - 1]:
                st -= 1
            lo = float(L[sl:ti + 1].min())
            ob_hi, ob_lo = float(H[st:e + 1].max()), float(L[st:e + 1].min())
            dead = nb
            x = np.flatnonzero((C[k + 1:] < lo) | (H[k + 1:] > top))
            if len(x):
                dead = k + 1 + int(x[0])
            res.append((k, ob_hi, ob_lo, lo, float(top), dead))
        return res
    return _cached(cache, ("g100_m05_ym06setups", n, s), calc)


def ym06(m, B, p, cache):
    b4, b = B[240], B[15]
    n4, n = p["swing_n_4h"], p["swing_n"]
    qarr = np.searchsorted(b4.i1, b.i1, "right") - 1             # the last 4-hour bar completed at each 15-minute bar
    nxt_same = np.zeros(len(b.day), bool)
    nxt_same[:-1] = b.day[1:] == b.day[:-1]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, hi, lv, li, _, _ = _SW(b, cache, 15, n, s)
        pivs = _piv(b, cache, 15, n, s)
        pidx = np.array([x[1] for x in pivs], np.int64)
        pval = np.array([x[2] for x in pivs], float)
        pos = np.searchsorted(pidx, li, "left") - 1               # the last pivot high before each bar's last swing low
        gen = np.where((li >= 0) & (pos >= 0), pval[np.maximum(pos, 0)] if len(pval) else np.nan, np.nan)
        for (known, ob_hi, ob_lo, rlo, rhi, dead) in _ym06_setups(b4, cache, n4, s):
            j0 = int(np.searchsorted(qarr, known, "left"))
            j1 = int(np.searchsorted(qarr, dead, "left"))
            mid = rlo + p["discount"] * (rhi - rlo)
            cd, touched, swept, low = -1, False, False, 0.0
            for j in range(j0, j1):
                if b.day[j] != cd:
                    cd, touched, swept = int(b.day[j]), False, False
                if not touched:
                    if L[j] <= ob_hi:
                        touched = True                            # price is back inside the 4-hour order block
                    else:
                        continue
                if not swept:
                    if np.isfinite(lv[j - 1]) and L[j] < lv[j - 1] and L[j] <= ob_hi and np.isfinite(gen[j - 1]):
                        swept, low, hold = True, float(L[j]), float(gen[j - 1])
                    else:
                        continue
                else:
                    low = min(low, float(L[j]))
                if C[j] > hold:
                    swept = False
                    ref, stop = float(C[j]), low - TICK
                    if not (nxt_same[j] and ref < mid and stop < ref and rhi - ref >= p["rr_min"] * (ref - stop)):
                        continue                                  # not in the discount, or under 2R to the range high: skipped
                    out.append(sig(b, j, s, s * stop, "YM06_" + ("LONG" if s > 0 else "SHORT"), target_px=s * rhi,
                                   info={"range_hi": s * rhi}))
    return sorted(out, key=lambda x: (x.k, x.side))


def ym06_x(m, B, p, cache):
    return XExits(target_r=None, partial_at_r=p["rr_min"])


RECORDS.append(dict(
    sid="YM-06", name="Gold 4-hour range and order block after a structure break; in the discount a 15-minute swing low swept then "
    "the high that made it broken; in on that close, stop under the sweep, target the range high (2R at least), half off at 2R",
    fn=ym06, ex=ym06_x, tfs=(15, 240), limits=Limits(99, False, False), chan="Chart Fanatics", video="coBMd1vk2Lo", strategy=0,
    category="smc", params={"swing_n_4h": 1, "swing_n": 1, "discount": 0.5, "rr_min": 2.0},
    assume=[
        "The video's own pairing is used: the 4-hour chart for the range and block (levels and direction only) and the 15-minute chart for the entry (daily/1h and weekly/daily are other pairs it names).",
        "Swings are the video's three-candle swings (1 bar each side), used once confirmed, on both charts.",
        "The structure break is the first 4-hour close above the last confirmed swing high; the range runs from the last confirmed swing low before it to the swing high that formed after the break (the first 3-candle high at or after the breaking candle).",
        "The order block is the unbroken run of down candles right before the up move that broke structure (the first up candle at or after the swing low): the whole run, high to low, since the video says 'one candle or the run'.",
        "Discount is the lower half of the range (the video implies 50%); the breaker close must be below the middle. The mirror short uses the upper half.",
        "Inside the block: a 15-minute candle trades down to the block's high; the sweep is a later or same 15-minute candle whose low trades below the last confirmed 15-minute swing low while still at or under that high; the 'high that generated the swing low' is the last confirmed swing high before that swing low.",
        "The break is the first 15-minute close above that high after the sweep; the breaker entry is a market order at the next open after that close (the video leaves edge, retest or market open), with the stop one tick under the lowest low since the sweep.",
        "The setup lives until a 4-hour close below the range low or a 4-hour high above the range high; the sweep and break must come within one gold day (the sweep resets at the day roll); after a stop a new sweep and break is needed ('multiple shots').",
        "The target is the range high; a setup with less than 2R to it (at the close) is skipped, 'at least 2R' counting as exactly 2R.",
        "At 2R the video says take half off or move to break even: the first, half off, is coded (the engine books half and moves the stop to the entry); the rest runs to the range high.",
        "The risk sizing (1% up to 2-3%) is not coded; no trade limit is stated, so one position at a time and no daily cap. The mirror short rules are implied by the video.",
    ]))
