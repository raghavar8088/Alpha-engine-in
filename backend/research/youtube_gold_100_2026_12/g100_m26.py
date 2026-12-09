"""YouTube 100 (gold), 7 Dec 2026 - scalping and intraday strategies YS-38, YS-39, YI-19. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, sig, _cached
from yt_engine import Limits

RECORDS = []


# === YS-38  Jesse Rogers | Casper Trading: 09:30 New York 5-minute range, 1-minute fair value gap outside it, engulfing
#     candle at the gap entered at its close, stop one tick beyond the engulfed candle, 3:1 (video yhC8pEkR-Wk, strategy 0) ===

def ys38(m, B, p, cache):
    b, b5 = B[1], B[5]
    o, h, l, c = b.o, b.h, b.l, b.c
    ny0 = np.asarray(b.ny0, np.int64)
    ny5 = np.asarray(b5.ny0, np.int64)
    tick = p["tick"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        qs = np.flatnonzero(ny5[int(b5.b0[d]):int(b5.b1[d])] == p["range_ny"])
        if len(qs) == 0:
            continue
        q = int(b5.b0[d]) + int(qs[0])
        hi, lo = float(b5.h[q]), float(b5.l[q])
        if not hi > lo:
            continue
        done = int(b5.i1[q])                                  # the range is known after this minute row
        js = np.flatnonzero((b.i0[a:z] > done) & (ny0[a:z] < p["cutoff_ny"]))
        if len(js) == 0:
            continue
        gaps = []                                              # (side, near edge, far edge, bar of the third candle)
        for j in range(a + int(js[0]), a + int(js[-1]) + 1):
            if j - 2 < a or j + 1 >= z:
                continue
            side = 0
            if red(b, j) and c[j] < lo:
                side = -1
            elif green(b, j) and c[j] > hi:
                side = 1
            if side:
                eng = bear_engulf(b, j) if side < 0 else bull_engulf(b, j)
                if eng:
                    for (gs, bot, top, gj) in gaps:
                        if gs == side and gj < j and h[j] >= bot and l[j] <= top:
                            stop = float(h[j - 1]) + tick if side < 0 else float(l[j - 1]) - tick
                            out.append(sig(b, j, side, stop, "YS38_" + ("SHORT" if side < 0 else "LONG")))
                            break
                    if out and out[-1].day == int(b.day[j]):
                        break
            c3 = c[j - 2:j + 1]
            if h[j] < l[j - 2] and float(c3.min()) < lo:
                gaps.append((-1, float(h[j]), float(l[j - 2]), j))
            elif l[j] > h[j - 2] and float(c3.max()) > hi:
                gaps.append((1, float(h[j - 2]), float(l[j]), j))
    return sorted(out, key=lambda s: (s.k, s.side))


def green(b, j):
    return b.c[j] > b.o[j]


def red(b, j):
    return b.c[j] < b.o[j]


def bull_engulf(b, j):
    return red(b, j - 1) and green(b, j) and b.o[j] <= b.c[j - 1] and b.c[j] >= b.o[j - 1]


def bear_engulf(b, j):
    return green(b, j - 1) and red(b, j) and b.o[j] >= b.c[j - 1] and b.c[j] <= b.o[j - 1]


def ys38_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-38", name="Gold 09:30 New York 5-minute range, 1-minute fair value gap outside it, engulfing candle at the gap "
    "entered at its close, stop one tick beyond the engulfed candle, 3:1 (breakout method on 1-minute entries)",
    fn=ys38, ex=ys38_x, tfs=(1, 5), limits=Limits(1), chan="Jesse Rogers | Casper Trading", video="yhC8pEkR-Wk", strategy=0,
    category="scalping",
    params={"range_ny": T(9, 30), "cutoff_ny": T(16, 0), "tick": TICK, "stop_ticks": 1, "rr": 3.0},
    assume=[
        "The tick is the package's gold constant (0.01 US dollars, Delta XAUTUSD's price step); the stop sits 1 tick beyond the engulfed candle's high (short) or low (long).",
        "The range is the high and low of the New York 5-minute candle starting 09:30; the 1-minute fair value gap's third candle must start after that candle has closed (09:35 or later), so the range is known when the gap forms.",
        "A fair value gap is the standard three-candle gap on the 1-minute chart (third candle's low above the first candle's high for a gap up; mirrored for a gap down); any size counts, and it counts as 'outside the range' when at least one of its three candles closes beyond the range's high (up) or low (down), as the video says; a down gap is a short, an up gap a long.",
        "'Engulfing at the gap' is read as an engulfing 1-minute candle (its body covers the previous candle's body, wicks ignored) whose high-low range trades into the gap (overlaps it); the gap must have completed on an earlier candle, and the engulfing candle itself may be the one that trades back into it.",
        "The engulfing candle must also close outside the range (below the low for a short, above the high for a long), since the video says not to trade while price is inside the range.",
        "How long the setup stays valid is not stated: gaps and entries are considered until the New York session close at 16:00 New York (as for this creator's other JR books on the desk); every gap formed that day stays usable until then.",
        "One trade a day (the video states no limit): the first qualifying engulfing candle of the day is taken, with the stop one tick beyond the engulfed (previous) candle and a fixed 3:1 target measured from the actual fill.",
        "It differs from this creator's other First Candle Rule books on the desk (JR-01 FVG limit entry with 2R, JR-03 market entry on the FVG break with 2R, JR-04 retest close with a midpoint stop): this one enters on an engulfing candle at the gap with the stop beyond the engulfed candle and a fixed 3:1.",
    ]))


# === YS-39  Daily Investments: 5-minute EMA 200 side, three or more opposite candles then an engulfing candle entered at
#     its close, stop 2x the engulfing candle's height, 2R (video vtB8kCvoruQ, strategy 0) ================================

def ys39(m, B, p, cache):
    b = B[5]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day, np.int64)
    n = len(c)
    ema = _cached(cache, ("g100_ys39_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    g, r = c > o, c < o
    ok = np.zeros(n, bool)
    if n > 5:
        jj = np.arange(4, n - 1)
        pre = (day[jj - 3] == day[jj]) & (day[jj + 1] == day[jj]) & (jj >= p["ema"])
        ok[jj] = pre
    run_r = np.ones(n, bool)
    run_g = np.ones(n, bool)
    for k in range(1, p["min_run"] + 1):
        sh_r = np.zeros(n, bool)
        sh_g = np.zeros(n, bool)
        sh_r[k:] = r[:-k]
        sh_g[k:] = g[:-k]
        run_r &= sh_r
        run_g &= sh_g
    prev_o, prev_c = np.roll(o, 1), np.roll(c, 1)
    long_ = ok & run_r & g & (o <= prev_c) & (c >= prev_o) & (c > ema)
    short_ = ok & run_g & r & (o >= prev_c) & (c <= prev_o) & (c < ema)
    out = []
    for j in np.flatnonzero(long_ | short_):
        j = int(j)
        side = 1 if long_[j] else -1
        dist = p["stop_height_mult"] * (h[j] - l[j])
        if not dist > 0:
            continue
        out.append(sig(b, j, side, float(c[j]) - side * dist, "YS39_" + ("LONG" if side > 0 else "SHORT"),
                       info={"stop_dist": float(dist)}))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys39_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-39", name="Gold 5-minute EMA 200 side, engulfing candle after three or more opposite-colour candles entered "
    "at its close, stop 2x the engulfing candle's height, 2R",
    fn=ys39, ex=ys39_x, tfs=(5,), limits=Limits(99, False, False), chan="Daily Investments", video="vtB8kCvoruQ", strategy=0,
    category="scalping",
    params={"ema": 200, "min_run": 3, "stop_height_mult": 2.0, "rr": 2.0},
    assume=[
        "'Three or more' opposite-coloured candles means at least 3: the three candles right before the engulfing candle are all of the opposite colour (a doji counts as neither colour), within the same gold day.",
        "Engulfing is the video's indicator reading: the body of the signal candle covers the previous candle's body (open and close at or beyond the previous close and open), wicks ignored; the previous candle is the last of the opposite-colour run.",
        "The trend side is the signal candle's close against the EMA 200 of 5-minute closes (long above, short below); the EMA starts after 200 bars.",
        "The stop distance (2x the engulfing candle's high-low height) is measured from the entry price, not from the candle's extreme (the video does not say).",
        "2R is the first stated target and is used; the 1.5R alternative the video calls acceptable is not coded.",
        "No session or daily limit is stated: any time of the gold day, one position at a time with no daily cap (Limits 99).",
        "It differs from MA-03 (smoothed averages 21/50/200, RSI and other exits) and TL-04 (RSI 50): this one uses only the EMA 200 side and a fixed 2R.",
    ]))


# === YI-19  Atif Hussain: 4-hour fair value gap touched, then a new same-direction 15-minute fair value gap in a key
#     session; stop at the extreme of the candles that formed it, 3:1 (video 6McDHuhdFUQ, strategy 0) =====================

def _h4(b15, p, cache):
    """4-hour bars built from the 15-minute bars, aligned to the 18:00 New York start of the gold session."""
    def calc():
        ny0 = np.asarray(b15.ny0, np.int64)
        slot = ((ny0 - p["h4_anchor_ny"]) % 1440) // 240
        key = np.asarray(b15.day, np.int64) * 8 + slot
        n = len(key)
        st = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        en = np.r_[st[1:], n] - 1
        hi = np.maximum.reduceat(np.asarray(b15.h, float), st)
        lo = np.minimum.reduceat(np.asarray(b15.l, float), st)
        return st, en, hi, lo
    return _cached(cache, ("g100_yi19_h4", p["h4_anchor_ny"]), calc)


def yi19(m, B, p, cache):
    b = B[15]
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    day = np.asarray(b.day, np.int64)
    ny0 = np.asarray(b.ny0, np.int64)
    st, en, H, L = _h4(b, p, cache)
    n = len(h)
    comp = np.searchsorted(en, np.arange(n), "right") - 1      # last 4-hour bar completed by the close of 15-minute bar j
    out = []
    seen = -1
    gap = None                                                   # (side, bottom, top, first 15-minute bar that may touch it)
    arm = None                                                   # (side, day, touch bar)
    def in_session(x):
        # Asia (from 20:00), London (from 02:00) and New York back to back to the gold day's 17:00 close: only the day's
        # opening hours before Asia (17:00/18:00-20:00 New York) are outside them
        return not (p["day_roll_ny"] <= x < p["asia_ny"])

    for j in range(n):
        q = int(comp[j])
        while seen < q:
            seen += 1
            if seen >= 2:
                if L[seen] > H[seen - 2]:
                    gap = (1, float(H[seen - 2]), float(L[seen]), int(en[seen]) + 1)
                elif H[seen] < L[seen - 2]:
                    gap = (-1, float(H[seen]), float(L[seen - 2]), int(en[seen]) + 1)
        if arm is not None and day[j] != arm[1]:
            arm = None
        if gap is not None and j >= gap[3] and h[j] >= gap[1] and l[j] <= gap[2]:
            arm = (gap[0], int(day[j]), j)                       # the first touch of this gap; it is used once
            gap = None
        if arm is None or j - 2 < arm[2] or day[j - 2] != day[j] or j + 1 >= n or day[j + 1] != day[j]:
            continue
        side = arm[0]
        if side > 0 and l[j] > h[j - 2] or side < 0 and h[j] < l[j - 2]:
            if not in_session(int(ny0[j])):
                continue
            if side > 0:
                stop = float(l[j - 2:j + 1].min())
            else:
                stop = float(h[j - 2:j + 1].max())
            out.append(sig(b, j, side, stop, "YI19_" + ("LONG" if side > 0 else "SHORT")))
            arm = None
    return sorted(out, key=lambda s: (s.k, s.side))


def yi19_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-19", name="Gold 4-hour fair value gap touched, then a new same-direction 15-minute fair value gap in the Asia/"
    "London/New York session; stop at the extreme of the gap's candles, 3:1 (smart-money method on 15-minute entries)",
    fn=yi19, ex=yi19_x, tfs=(15,), limits=Limits(99, False, False), chan="Atif Hussain", video="6McDHuhdFUQ", strategy=0,
    category="intraday",
    params={"asia_ny": T(20, 0), "london_ny": T(2, 0), "day_roll_ny": T(17, 0), "h4_anchor_ny": T(18, 0), "rr": 3.0},
    assume=[
        "It differs from XI-08 (a fresh-range structure break) and BJ2-03 (a 5-minute inverse fair value gap): this one needs a touched 4-hour gap and a new same-direction 15-minute gap in a key session.",
        "4-hour candles are aligned to the 18:00 New York start of the gold session (18:00, 22:00, 02:00, 06:00, 10:00, 14:00), built from the 15-minute bars; the 17:00-18:00 hour and the 14:00-17:00 hours are partial candles cut by the gold day roll.",
        "A fair value gap is the standard three-candle gap (third candle's low above the first candle's high for a bullish gap; mirrored for bearish), any size; a 4-hour gap is known once its third candle has completed, and a bearish 4-hour gap is a short setup, a bullish one a long setup.",
        "Only the most recent 4-hour gap is marked ('the most recent fair value gap'): a newer gap replaces an untouched older one; it counts as touched when a later 15-minute candle's range overlaps the gap, and only the first touch of each gap is used (the video does not say whether the gap must be fresh).",
        "How long after the touch the 15-minute gap may form is not stated: it must form on the same gold day (17:00-17:00 New York) as the touch, its first candle being the touch candle or later, with the same direction as the 4-hour gap.",
        "Session windows: the video gives Asia from 8 p.m. New York ('You're only going to look for your entries after this point', 04:38), London from 2 a.m. New York (08:26) and New York with no time, and no session end. Read as back-to-back sessions, they cover the gold day from 20:00 New York to its 17:00 close, so the new 15-minute gap counts when its completing candle starts at or after 20:00 or before 17:00 New York; only the gold day's opening hours before Asia (18:00-20:00 New York, where 'price will chop around until 8:00 p.m.') are excluded, and no New York start time is needed (london_ny is shown for the record and changes nothing).",
        "The entry is a market entry when the new 15-minute gap forms (at the close of its third candle, filling on the next row); one trade per touched 4-hour gap, with no daily cap on the book (Limits 99).",
        "The stop is the low (bullish) or high (bearish) of the three candles that formed the new 15-minute gap, with no buffer ('do not put it tight' gives no number).",
        "The target is 3R, the stated minimum; 'the nearest liquidity' is not coded, and neither is the order-block second entry (a lower-probability option).",
    ]))
