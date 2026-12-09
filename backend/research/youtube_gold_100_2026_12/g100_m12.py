"""YouTube 100 (gold), 6 Dec 2026 - breakout, intraday and scalping strategies YB-10, YI-04, YI-05 and YS-11. Each block
codes one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app
shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _cached, _daily, sig
from yt_engine import Limits

RECORDS = []


def _bar_at(b, d, ny_min):
    """Index of the bar of gold day d that starts at New York minute ny_min, or -1."""
    a, z = int(b.b0[d]), int(b.b1[d])
    hit = np.flatnonzero(np.asarray(b.ny0[a:z]) == ny_min)
    return a + int(hit[0]) if len(hit) else -1


def _atr(b, cache, key, n):
    return _cached(cache, ("g100_m12_atr", key, n), lambda: I.atr(b, n))


# === YB-10  Deevestments: 5-minute opening range retest - break of the first 5-minute high, a higher-low retest, a
#     signal bar closed above and engulfed, stop under the signal bar, 2R (video 3A3ztI-QTs0, strategy 0) =============

def yb10(m, B, p, cache):
    b5, b = B[5], B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(b5, d, p["open_ny"])
        if q < 0:
            continue
        hi, lo, op = float(b5.h[q]), float(b5.l[q]), float(b5.o[q])
        a, z = int(b.b0[d]), int(b.b1[d])
        st = {1: None, -1: None}          # None: waiting for a break; [break bar, signal bar]; False: finished
        for j in range(a, z - 1):
            if b.t0[j] < b5.t0[q] + 300:  # the opening candle must be complete
                continue
            ny = int(b.ny0[j])
            if ny >= p["break_until_ny"] + p["retest_max_min"]:
                break
            for side in (1, -1):
                s = st[side]
                if s is False:
                    continue
                lvl = hi if side > 0 else lo
                if (c[j] - op) * side < 0:          # a close beyond the opening print the wrong way ends the side
                    st[side] = False
                    continue
                if s is None:
                    if ny < p["break_until_ny"] and (c[j] - lvl) * side > 0:
                        rg = h[j] - l[j]
                        wick = (h[j] - c[j]) if side > 0 else (c[j] - l[j])
                        if rg > 0 and wick <= p["max_wick_frac"] * rg:
                            st[side] = [j, -1]
                    continue
                jb, js = s
                if b.t0[j] - b.t0[jb] > p["retest_max_min"] * 60:
                    st[side] = False
                    continue
                # a confirming bar: closes beyond the signal bar's far side and engulfs its body
                if js >= 0 and j > js and j - js <= p["confirm_bars"]:
                    sb_hi = max(o[js], c[js]); sb_lo = min(o[js], c[js])
                    far = (h[js] if side > 0 else l[js])
                    if (c[j] - far) * side > 0 and max(o[j], c[j]) >= sb_hi and min(o[j], c[j]) <= sb_lo:
                        stop = (float(l[js]) - TICK) if side > 0 else (float(h[js]) + TICK)
                        if (float(c[j]) - stop) * side > 0:
                            out.append(sig(b, j, side, stop, "YB10_" + ("LONG" if side > 0 else "SHORT"),
                                           info={"range_hi": hi, "range_lo": lo}))
                        st[side] = False
                        continue
                # a retest bar: touches back to the level and holds a higher low (lower high) than the opening candle
                touched = (l[j] <= lvl) if side > 0 else (h[j] >= lvl)
                if j > jb and touched and ((l[j] > lo) if side > 0 else (h[j] < hi)):
                    st[side] = [jb, j]
    return sorted(out, key=lambda s: (s.k, s.side))


def yb10_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-10", name="Gold 1-minute retest of the first 5-minute candle (09:30 New York): break of its high, a "
    "higher-low retest, a bar closing above the signal bar and engulfing it; stop under the signal bar, 2R (shorts mirrored)",
    fn=yb10, ex=yb10_x, tfs=(1, 5), limits=Limits(1), chan="Deevestments", video="3A3ztI-QTs0", strategy=0,
    category="breakout",
    params={"open_ny": T(9, 30), "break_until_ny": T(10, 30), "retest_max_min": 30, "confirm_bars": 5,
            "max_wick_frac": 0.5, "rr": 2.0},
    assume=[
        "The session open is the US cash open, 09:30 New York (the video shows stocks and options; gold has none), kept as the "
        "same clock window on gold; the range is that 5-minute candle's high and low, the 'opening print' is its open.",
        "The break is a 1-minute close beyond the 5-minute high (low), allowed from 09:35 until 10:30 New York (the video gives no "
        "window); a breakout bar whose wick on the break side exceeds half its range is not a break ('no big wick', the video gives no size).",
        "The retest (valid higher low) is a later 1-minute bar that trades back to the 5-minute high (low) with its low (high) still above "
        "(below) the opening candle's low (high); the latest such bar is the signal bar. It must come within 30 minutes of the break, else the side is dropped.",
        "A close beyond the opening print the wrong way (below it for longs) ends that side for the day, as the video says.",
        "The entry bar closes beyond the signal bar's high (low) and covers its whole body, within 5 bars of the signal bar (the video gives no number); it is a market order at the next open.",
        "The stop is one tick beyond the signal bar's low (high); the target is exactly 2R (the video says 1.5R or 2R, most likely 2R).",
        "The 'clear trend of higher highs and higher lows' filter is a judgement and is not coded beyond the opening-print rule; one trade a day (no limit stated).",
    ]))


# === YI-04  XAUUSD Global: Asian range 19:00-02:00 New York, a 15-minute close outside it in 02:00-05:00, stop at the
#     middle, target one range beyond the edge, noon time stop, 25-45% range filter (video OCNj3jRoogM, strategy 0) ===

def _yi04_adr(m, cache, n):
    def calc():
        D = _daily(m, cache)
        rg = np.asarray(D["h"], float) - np.asarray(D["l"], float) if isinstance(D, dict) else np.asarray(D.h, float) - np.asarray(D.l, float)
        out = np.full(len(rg), np.nan)
        for d in range(n, len(rg)):
            out[d] = rg[d - n:d].mean()          # the n gold days before day d only
        return out
    return _cached(cache, ("g100_yi04_adr", n), calc)


def yi04(m, B, p, cache):
    b = B[15]
    adr = _yi04_adr(m, cache, p["adr_days"])
    h, l, c, ny0 = b.h, b.l, b.c, np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if d >= len(adr) or not np.isfinite(adr[d]) or z - a < 8:
            continue
        ny = ny0[a:z]
        inr = np.flatnonzero((ny >= p["start_ny"]) | (ny < p["end_ny"])) + a
        # the Asian range: bars starting 19:00 -> 02:00 (the gold day starts 17:00, so these are one block)
        inr = inr[(ny0[inr] >= p["start_ny"]) | (ny0[inr] < p["end_ny"])]
        if len(inr) < 20:
            continue
        hi, lo = float(h[inr].max()), float(l[inr].min())
        rng_ = hi - lo
        if rng_ <= 0 or not (p["min_frac"] * adr[d] <= rng_ <= p["max_frac"] * adr[d]):
            continue
        mid = 0.5 * (hi + lo)
        kn = np.flatnonzero((ny0[a:z] == p["noon_ny"] - 15))
        k_last = int(b.i1[a + int(kn[0])]) if len(kn) else int(b.i1[z - 1])
        done = {1: False, -1: False}
        for j in range(int(inr[-1]) + 1, z - 1):
            nj = int(ny0[j])
            if nj < p["end_ny"] or nj >= p["to_ny"]:
                continue
            if c[j] > hi and not done[1]:
                done[1] = True
                if mid < c[j]:
                    out.append(sig(b, j, 1, mid, "YI04_LONG", target_px=hi + rng_, info={"k_last": k_last}))
            elif c[j] < lo and not done[-1]:
                done[-1] = True
                if mid > c[j]:
                    out.append(sig(b, j, -1, mid, "YI04_SHORT", target_px=lo - rng_, info={"k_last": k_last}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi04_x(m, B, p, cache):
    return XExits(target_r=None)                     # the target is the measured move (target_px)


RECORDS.append(dict(
    sid="YI-04", name="Gold Asian range 19:00-02:00 New York, a 15-minute close outside it in 02:00-05:00 New York, "
    "stop at the range middle, target one range beyond the edge, out at noon, range 25-45% of the 14-day average "
    "(breakout method on 15-minute entries)",
    fn=yi04, ex=yi04_x, tfs=(15,), limits=Limits(2, False, False), chan="XAUUSD Global", video="OCNj3jRoogM", strategy=0,
    category="intraday",
    params={"start_ny": T(19, 0), "end_ny": T(2, 0), "to_ny": T(5, 0), "noon_ny": T(12, 0), "adr_days": 14,
            "min_frac": 0.25, "max_frac": 0.45},
    assume=[
        "Times are New York clock (the video states them); the gold day starts 17:00 New York, so the 19:00-02:00 range and the 02:00-05:00 window are inside one gold day.",
        "The Asian range is the highest high and lowest low of the 15-minute bars from 19:00 to 02:00; it is known after the 01:45 bar closes.",
        "The 'average daily range of the last 14 days' is the mean high-minus-low of the 14 gold days before today; the range must be 25% to 45% of it, else no trade.",
        "The signal is a 15-minute bar starting from 02:00 and before 05:00 whose close is beyond the range; entry at the next open (the close, as nearest to 'at that close').",
        "One attempt per side: the first close beyond each edge is the only signal on that side (a failed break is not re-taken); at most 2 trades a day, one position at a time.",
        "The target is one range size beyond the broken edge (the video's classic; the 2R option is not coded); the stop is the range middle; 'noon' is 12:00 New York, the position closed at the close of the 11:45 bar.",
        "The big-news-day rule cannot be coded (the desk has no calendar) and is left out.",
    ]))


# === YI-05 / YS-11  Trading Steady: 9:30 New York opening range, the 15-minute ORB and the 5-minute breakout-pullback
#     (video ZF8uKPqAu8M, strategies 0 and 1) ======================================================================

def yi05(m, B, p, cache):
    b = B[15]
    atr = _atr(b, cache, 15, p["atr_n"])
    h, l, c = b.h, b.l, b.c
    ny0 = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(b, d, p["open_ny"])
        if q < 1 or not np.isfinite(atr[q - 1]):
            continue
        hi, lo = float(h[q]), float(l[q])
        rg = hi - lo
        if not (p["small_atr"] * atr[q - 1] <= rg <= p["big_atr"] * atr[q - 1]):
            continue
        z = int(b.b1[d])
        for j in range(q + 1, z - 1):
            if ny0[j] > p["last_ny"]:
                break
            if c[j] > hi:
                out.append(sig(b, j, 1, lo, "YI05_LONG"))
                break
            if c[j] < lo:
                out.append(sig(b, j, -1, hi, "YI05_SHORT"))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def yi05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-05", name="Gold 15-minute ORB: the first close outside the 09:30 New York 15-minute range, in at the next "
    "open, stop at the range's other end, 1.5R, no entries after the 12:00 candle (breakout method on 15-minute entries)",
    fn=yi05, ex=yi05_x, tfs=(15,), limits=Limits(1), chan="Trading Steady", video="ZF8uKPqAu8M", strategy=0,
    category="intraday",
    params={"open_ny": T(9, 30), "last_ny": T(12, 0), "rr": 1.5, "atr_n": 14, "small_atr": 0.5, "big_atr": 2.0},
    assume=[
        "The video shows the S&P 500; its open is the US cash open, 09:30 New York, kept as the same clock window on gold.",
        "'Too small or too big a range by the recent ATR' has no numbers: the range (high minus low of the 09:30 candle) must be 0.5 to 2 times the 14-bar 15-minute ATR of the bar before it, else no trade that day.",
        "The first 15-minute candle that closes beyond the range sets the side (once a day); a candle starting at or before 12:00 may still be the signal ('no trades after the 12:00 candle').",
        "The short is the mirror (the video says it by implication); the stop is exactly the range's other end, no buffer; the target is 1.5R from the fill.",
        "Re-entry after a failed trade is not stated: one trade a day.",
    ]))


def ys11(m, B, p, cache):
    b = B[5]
    atr = _atr(b, cache, 5, p["atr_n"])
    o, h, l, c = b.o, b.h, b.l, b.c
    ny0 = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(b, d, p["open_ny"])
        if q < 0:
            continue
        z = int(b.b1[d])
        if q + p["range_bars"] >= z - 1:
            continue
        r0 = q + p["range_bars"] - 1
        hi, lo = float(h[q:r0 + 1].max()), float(l[q:r0 + 1].min())
        st = {1: None, -1: None}                     # the breakout bar of a side, or None
        for j in range(r0 + 1, z - 1):
            if ny0[j] > p["last_ny"]:
                break
            for side in (1, -1):
                lvl = hi if side > 0 else lo
                if st[side] is None:
                    if (c[j] - lvl) * side > 0 and j >= 1 and np.isfinite(atr[j - 1]) and \
                            ((h[j] - lvl) if side > 0 else (lvl - l[j])) >= p["breakout_atr"] * atr[j - 1]:
                        st[side] = j
                    continue
                if (c[j] - lvl) * side <= 0:
                    # closes back inside the range: the pullback went all the way in, no trade
                    st[side] = None
                    continue
                if j - st[side] > p["pullback_max_bars"]:
                    st[side] = None
                    continue
                dipped = (l[j] < lvl) if side > 0 else (h[j] > lvl)
                if dipped and j + p["order_bars"] < z:
                    stop = lo if side > 0 else hi
                    ent = float(h[j]) if side > 0 else float(l[j])
                    if (ent - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "YS11_" + ("LONG" if side > 0 else "SHORT"), entry_stop=ent,
                                       expire_k=int(b.i1[j + p["order_bars"]]), info={"range_hi": hi, "range_lo": lo}))
                    st[side] = None
    return sorted(out, key=lambda s: (s.k, s.side))


RECORDS.append(dict(
    sid="YS-11", name="Gold 5-minute ORB breakout and pullback: the 09:30 New York range of three candles, a close out "
    "(height at least 1 ATR), a candle dipping into the range and closing back out, buy its high break; stop at the "
    "range's other end, 1.5R (breakout method on 5-minute entries)",
    fn=ys11, ex=yi05_x, tfs=(5,), limits=Limits(2, False, False), chan="Trading Steady", video="ZF8uKPqAu8M", strategy=1,
    category="scalping",
    params={"open_ny": T(9, 30), "range_bars": 3, "last_ny": T(12, 0), "rr": 1.5, "atr_n": 14, "breakout_atr": 1.0,
            "pullback_max_bars": 12, "order_bars": 3},
    assume=[
        "The open is the US cash open, 09:30 New York, kept as the same clock window on gold; the range is the high and low of the first three 5-minute candles (stated).",
        "The breakout is a 5-minute close beyond the range edge whose high is at least 1 ATR(14, 5-minute, the bar before) beyond the edge (the video gives no ATR period or measure; the edge to the extreme is used).",
        "The pullback candle breaks the range edge (its low trades below the edge for longs) but closes back outside it, within 12 bars (one hour) of the breakout; a close inside the range cancels the setup ('invalid').",
        "'The most recent high' is the pullback candle's high: a stop order there, standing for the next 3 bars; the stop is the range's other end (stated), the target 1.5R.",
        "Entries until the 12:00 New York candle (the same video's cut-off; none is stated for this variant); the short is the mirror.",
        "The video took a second breakout and pullback, so up to 2 trades a day, one position at a time.",
        "Same creator and range as YI-05, but the entry trigger differs (YI-05: the first close out of the 15-minute range; here: a pullback candle dipping into the range and a break of its high), so it is a second book, not a duplicate.",
    ]))
