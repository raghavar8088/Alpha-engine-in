"""YouTube 100 (gold), 7 Dec 2026 - price action and intraday strategies YP-07, YP-08 and YI-25. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows),
the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import bisect

import numpy as np

from g50_common import T, XExits, _atr, _cached, _pivot_lists, _swings, bear_engulf, bull_engulf, sig
from yt_engine import Limits

RECORDS = []


# === YP-07  SimplySafeFx: 5-minute supply / demand - a close through a swing marks the last opposite candle at the
#     origin as the zone, first return, rejection candle, entry next open, stop beyond zone / wick + 0.1 ATR(14),
#     prior-swing target, at least 2R (video 2MOqqIveus8, strategy 0) =================================================

def _sma_tr(b, n):
    """Simple average of the true range of the last n completed candles, per bar (NaN before n candles)."""
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    cs = np.r_[0.0, np.cumsum(tr)]
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out



class _NearestSorted:
    """g50_common._nearest_beyond(points, j, ref, side, 0.0) for calls made in increasing j, without its scan of every
    pivot since the start of the data: the values of the pivots confirmed by bar j are kept sorted, so a call is a
    bisection. Same answers: the lowest value at or above ref (side +1), the highest at or below it (side -1); NaN if
    none. A speed change only (7-9 Dec 2026): YP-07's five-year backtest is identical."""

    def __init__(self, points):
        self.points, self.i, self.vals = points, 0, []

    def get(self, j, ref, side):
        pts, vals = self.points, self.vals
        while self.i < len(pts) and pts[self.i][0] <= j:
            bisect.insort(vals, pts[self.i][1])
            self.i += 1
        if side > 0:
            k = bisect.bisect_left(vals, ref)
            return vals[k] if k < len(vals) else np.nan
        k = bisect.bisect_right(vals, ref) - 1
        return vals[k] if k >= 0 else np.nan


def yp07(m, B, p, cache):
    b = B[5]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    atr = _cached(cache, ("g100_yp07_satr", 5, p["atr_n"]), lambda: _sma_tr(b, p["atr_n"]))
    hv, hi_i, lv, lo_i = _swings(b, cache, 5, p["swing_n"])[:4]
    hs, ls = _cached(cache, ("g100_yp07_piv", 5, p["swing_n"]), lambda: _pivot_lists(b, cache, 5, p["swing_n"]))
    body_ = np.abs(c - o)
    uwk = h - np.maximum(o, c)
    lwk = np.minimum(o, c) - l
    rg = h - l
    near_h, near_l = _NearestSorted(hs), _NearestSorted(ls)      # targets: nearest confirmed swing beyond the close
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        zones = []                       # [side, zlo, zhi, state(0 waiting, 1 in the testing sequence), deepest]
        used_h = used_l = -1             # the last pivot (bar index) already broken by a close
        for j in range(a + 1, z):
            # 1) the open zones: first return only
            keep = []
            fired = False
            for zn in zones:
                side, zlo, zhi, st, deep = zn
                touch = l[j] <= zhi and h[j] >= zlo
                if side > 0:
                    beyond = h[j] < zlo                       # a candle entirely below demand: the zone is broken
                    away = l[j] > zhi
                else:
                    beyond = l[j] > zhi
                    away = h[j] < zlo
                if beyond:
                    continue
                if touch:
                    zn[3] = 1
                    zn[4] = min(deep, l[j]) if side > 0 else max(deep, h[j])
                    rej = False
                    if side > 0:
                        rej = lwk[j] > body_[j] and lwk[j] > uwk[j] and c[j] >= l[j] + 0.5 * rg[j]
                    else:
                        rej = uwk[j] > body_[j] and uwk[j] > lwk[j] and c[j] <= l[j] + 0.5 * rg[j]
                    if rej:                                   # the zone is spent whether or not the trade qualifies
                        if (not fired) and j + 1 < z and np.isfinite(atr[j]):
                            buf = p["atr_buffer"] * atr[j]
                            if side > 0:
                                stop = min(zlo, zn[4]) - buf
                                tgt = near_h.get(j, c[j], 1)
                                risk = c[j] - stop
                                ok = np.isfinite(tgt) and risk > 0 and (tgt - c[j]) >= p["min_rr"] * risk
                            else:
                                stop = max(zhi, zn[4]) + buf
                                tgt = near_l.get(j, c[j], -1)
                                risk = stop - c[j]
                                ok = np.isfinite(tgt) and risk > 0 and (c[j] - tgt) >= p["min_rr"] * risk
                            if ok:
                                out.append(sig(b, j, side, float(stop), "YP07_" + ("LONG" if side > 0 else "SHORT"),
                                               target_px=float(tgt)))
                                fired = True
                        continue
                    keep.append(zn)
                elif zn[3] == 1 and away:
                    continue                                  # the sequence ended on the reaction side: spent
                else:
                    keep.append(zn)
            zones = keep
            # 2) a new zone: this candle closes through an established (confirmed, same-day) swing
            hj, ij = hv[j - 1], int(hi_i[j - 1])
            if np.isfinite(hj) and ij >= a and ij != used_h and c[j] > hj:
                used_h = ij
                k = j - 1
                while k >= a and not c[k] < o[k]:
                    k -= 1
                if k >= a:
                    zones.append([1, float(l[k]), float(h[k]), 0, float(l[k])])
            lj, ij = lv[j - 1], int(lo_i[j - 1])
            if np.isfinite(lj) and ij >= a and ij != used_l and c[j] < lj:
                used_l = ij
                k = j - 1
                while k >= a and not c[k] > o[k]:
                    k -= 1
                if k >= a:
                    zones.append([-1, float(l[k]), float(h[k]), 0, float(h[k])])
    return sorted(out, key=lambda s: (s.k, s.side))


def yp07_x(m, B, p, cache):
    return XExits(target_r=None)                                # the target is the prior swing (target_px); no management


RECORDS.append(dict(
    sid="YP-07", name="Gold 5-minute fresh demand / supply: a close through a swing marks the last opposite candle as the "
    "zone, first-return rejection candle, next open; stop beyond the zone or the deepest wick plus 0.1 ATR(14), target the "
    "prior swing, skip under 2R",
    fn=yp07, ex=yp07_x, tfs=(5,), limits=Limits(99, False, False), chan="SimplySafeFx", video="2MOqqIveus8", strategy=0,
    category="price_action", params={"atr_n": 14, "atr_buffer": 0.1, "min_rr": 2.0, "swing_n": 2},
    assume=[
        "The timeframes are read from the video: the zone, the break, the rejection candle, the entry and the ATR(14) are all on the 5-minute chart; the 30-minute chart only gives the 'direction' the video 'prioritizes' (a preference, 'prefer', not a rule: its ranging market 'needs a different interpretation'), so it is not coded as a filter and trades are taken in both directions.",
        "A swing is the package's 2-bar fractal on 5-minute candles (the video gives no lookback); it counts as 'established' once confirmed (2 bars after it), only swings of the same gold day are used, and each swing can be broken by a close once (the first close beyond it creates the zone). The 'decisive movement, limited overlap' of the departure is not measured, so every close through a swing makes a zone.",
        "The zone is the full high-to-low range of the last bearish (supply: bullish) 5-minute candle before the candle that closed through the swing, searched back inside the same gold day; a doji is not bearish or bullish.",
        "The first return is the first run of consecutive candles whose range overlaps the zone; the first completed rejection candle in that run is the signal. The zone is spent after the first signal, after a candle entirely on the reaction side ends the run (the video's 'later return is a separate test'), or after a candle entirely beyond the zone's far side (the zone failed); a signal that fails the 2R check also spends it. A later return is not traded.",
        "The rejection candle (demand) is a candle in the run whose lower wick is longer than its body and longer than its upper wick, and whose close is in the upper half of its range; supply is the mirror. The video does not quantify 'long wick' or 'near the upper part'; body colour does not matter (stated).",
        "The stop is below the lower of the zone's low and the deepest low of the testing sequence (the candles of the run up to and including the signal), minus 0.1 x the simple (not Wilder) average of the true range of the last 14 completed 5-minute candles as of the signal candle; the buffer is applied to every trade although the video says 'these examples add' it. Supply is the mirror.",
        "The target is the nearest confirmed 5-minute swing high above the signal candle's close (swing low below for a sell), using swings confirmed by the signal candle; the 2R minimum is measured from the signal candle's close as the reference entry (the engine fills at the next open, the video's 'reference entry'), and a trade whose target is under 2R, or has no swing beyond the price, is skipped. The stop and target are not moved to rescue the ratio (stated).",
        "No partial, break-even or trailing exit (stated): the whole position exits at the swing target or the stop.",
        "The video gives no session, no maximum trades and no re-entry rule: any hour of the gold day, one position at a time, no daily cap.",
        "Same channel as XS-19 and YS-28 but a different trigger (a closed swing break marks the zone and a rejection wick on the first return triggers it, with an ATR buffer stop and a swing target), and not TP-01, whose zones and exits differ.",
    ]))


# === YP-08  The Trading Guide: 5-minute London round-number retest - a $5 level broken by a close, pullback to it, bullish
#     engulfing or hammer, stop at the pullback low, target the next $5 level (video Zc8G2VFAYJc, strategy 0) ============

def yp08(m, B, p, cache):
    b = B[5]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ny = np.asarray(b.ny0, np.int64)
    step = float(p["level_usd"])
    body_ = np.abs(c - o)
    uwk = h - np.maximum(o, c)
    lwk = np.minimum(o, c) - l
    lo_s, hi_s = p["from_ny"], p["to_ny"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        lv = {1: {}, -1: {}}      # side -> {level: [extreme of the move since the break, extreme of the pullback]}
        for j in range(a, z - 1):
            if not (lo_s <= ny[j] < hi_s):
                lv = {1: {}, -1: {}}
                continue
            nxt_in = lo_s <= ny[j + 1] < hi_s
            # 1) the levels already broken: failed break, or a pullback / trigger
            for side in (1, -1):
                for L in list(lv[side]):
                    st = lv[side][L]
                    if (c[j] - L) * side <= 0:                            # a close back through the level: the break failed
                        del lv[side][L]
                        continue
                    if side > 0:
                        st[1] = min(st[1], l[j])
                        if h[j] >= st[0]:                                 # still making the move's high: not a pullback yet
                            st[0], st[1] = h[j], l[j]
                        at = l[j] <= L
                        pat = bull_engulf(b, j) or (lwk[j] > body_[j] and lwk[j] > uwk[j])
                    else:
                        st[1] = max(st[1], h[j])
                        if l[j] <= st[0]:
                            st[0], st[1] = l[j], h[j]
                        at = h[j] >= L
                        pat = bear_engulf(b, j) or (uwk[j] > body_[j] and uwk[j] > lwk[j])
                    if at and pat and nxt_in and (c[j] - L) * side > 0:
                        stop = st[1]
                        tgt = (np.floor(c[j] / step) + 1) * step if side > 0 else (np.ceil(c[j] / step) - 1) * step
                        if (c[j] - stop) * side > 0 and (tgt - c[j]) * side > 0:
                            out.append(sig(b, j, side, float(stop), "YP08_" + ("LONG" if side > 0 else "SHORT"),
                                           target_px=float(tgt)))
                        del lv[side][L]                                   # the level is spent after its first trigger
            # 2) new breaks: a 5-minute close beyond a level the previous close was on the other side of
            if j > a:
                lo_c, hi_c = min(c[j - 1], c[j]), max(c[j - 1], c[j])
                k0, k1 = int(np.floor(lo_c / step)) + 1, int(np.floor(hi_c / step))
                for k in range(k0, k1 + 1):
                    L = k * step
                    if c[j - 1] <= L < c[j] and L not in lv[1]:
                        lv[1][L] = [h[j], l[j]]
                    elif c[j] < L <= c[j - 1] and L not in lv[-1]:
                        lv[-1][L] = [l[j], h[j]]
    return sorted(out, key=lambda s: (s.k, s.side))


def yp08_x(m, B, p, cache):
    return XExits(target_r=None)                                # the target is the next round number (target_px)


RECORDS.append(dict(
    sid="YP-08", name="Gold 5-minute London round-number retest: a $5 level broken by a close, then a bullish engulfing or "
    "hammer at the level; stop at the pullback low, target the next $5 level (shorts mirrored)",
    fn=yp08, ex=yp08_x, tfs=(5,), limits=Limits(99, False, False), chan="The Trading Guide", video="Zc8G2VFAYJc",
    strategy=0, category="price_action", params={"level_usd": 5, "from_ny": T(3, 0), "to_ny": T(8, 0)},
    assume=[
        "The levels are every $5 round number (stated: multiples of 5 dollars). A level is broken when a 5-minute candle closes beyond it and the previous close was on the other side; 'large bullish candles' are not measured, so every such close counts. A candle that crosses several levels breaks all of them.",
        "The session is the study's own London session, 03:00-08:00 New York (the backtest's session bucket), because the video names the London kill zone of an indicator without clock times; the break candle and the signal candle start inside it, and the entry candle must start inside it too. Levels do not carry from outside the session.",
        "'Price comes back to the level' is a candle whose low is at or below the level (a short: high at or above it) after the break; a level is dropped when a candle closes back through it (the break failed), and is spent after its first trigger (the video shows one entry per level).",
        "The bullish engulfing is the package's candle: a green candle whose body covers the previous red candle's body, and 'at the level' is read as the same condition as the hammer: the candle's low at or below the level and its close above it.",
        "The hammer is not defined in the video: a candle whose lower wick is longer than its body and longer than its upper wick, with the low at or below the level and the close above it (no number added). Shorts use the mirror (bearish engulfing, shooting star).",
        "The stop is exactly the lowest low of the pullback (wick, no buffer; stated): from the candle that made the highest high since the break (the break candle at first) to the signal candle, inclusive. A short mirrors with the pullback's highest high.",
        "The target is the next higher $5 level above the signal candle's close (the reference for the entry, whose open the engine fills); if several levels lie in between, the nearest above is used (the video's 'next higher round number level').",
        "Only longs are shown in the video, so the short side is the implied mirror: a close below a level, a pullback up to it, a bearish engulfing or shooting star, stop at the pullback's high, target the next lower $5 level.",
        "Not coded: the optional EMA 20 second confirmation and the news filter (it needs an economic calendar). The video's 1% risk is a sizing choice, not a rule.",
        "The video gives no maximum trades per day and no re-entry rule: one position at a time, no daily cap.",
        "Not TNU-01 (a 15-minute clean-level retest with a stop order and a 0.8R target) and not XS-17: this uses every $5 round number on 5 minutes in the London session, a market entry at the next open on an engulfing or hammer, the pullback low as the stop and the next round number as the target.",
    ]))


# === YI-25  Backtest Lab: 1-hour 20-candle breakout, a close beyond the highest high / lowest low, next open, 1.5 ATR
#     stop, 2R (video KM9PZgOW_bE, strategy 0) ========================================================================

def yi25(m, B, p, cache):
    b = B[60]
    c = np.asarray(b.c, float)
    h = np.asarray(b.h, float)
    l = np.asarray(b.l, float)
    n = int(p["lookback_bars"])
    atr = _atr(b, cache, 60, p["atr_n"])
    day = np.asarray(b.day)
    N = len(c)
    hh = np.full(N, np.nan)
    ll = np.full(N, np.nan)
    for j in range(n, N):                                       # the n candles before j (j itself is not counted)
        hh[j] = h[j - n:j].max()
        ll[j] = l[j - n:j].min()
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a, z - 1):                               # a signal needs a next bar in the same day
            if not (np.isfinite(hh[j]) and np.isfinite(atr[j]) and atr[j] > 0):
                continue
            dist = float(p["atr_mult"] * atr[j])
            if c[j] > hh[j]:
                out.append(sig(b, j, 1, float(c[j] - dist), "YI25_LONG", info={"stop_dist": dist}))
            elif c[j] < ll[j]:
                out.append(sig(b, j, -1, float(c[j] + dist), "YI25_SHORT", info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi25_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-25", name="Gold 1-hour 20-candle breakout: a close beyond the highest high (lowest low) of the last 20 candles, "
    "next open, 1.5 ATR stop, 2R (breakout method on 1-hour entries)",
    fn=yi25, ex=yi25_x, tfs=(60,), limits=Limits(99, False, False), chan="Backtest Lab", video="KM9PZgOW_bE", strategy=0,
    category="intraday", params={"lookback_bars": 20, "atr_mult": 1.5, "rr": 2.0, "atr_n": 14},
    assume=[
        "The 20 candles of the level are the 20 1-hour candles before the signal candle (the signal candle is not counted: the video does not say); they may include candles of the previous gold day, and the breakout is a close above the highest high (below the lowest low) of them.",
        "The ATR period is not stated: 14, the package default, is used (Wilder, as the package's ATR); the stop is 1.5 x that ATR at the signal candle's close, measured from the actual fill (the video's 1.5 ATR is exact).",
        "The target is 2 x the risk (stated, 'two times their risk'): XExits(target_r=2).",
        "Re-entry and one trade at a time are not stated: one position at a time, no daily cap, and any later candle that closes beyond its own 20-candle level is a new signal once the position is closed.",
        "No session filter is stated: any hour of the gold day (the book is flat by 16:55 New York anyway).",
        "Not YI-14 (the turtle: SMA 200 filter, 2 ATR(20) stop, exit on the 20-bar low), RU-10 or TL-06: this has no trend filter, a 1.5 ATR stop, a fixed 2R target and no channel exit.",
    ]))
