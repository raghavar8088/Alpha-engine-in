"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 6-7 - strategies GS93-1..GS96-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _cached, _rows_ny, _swings, sig
from yt_engine import Limits

RECORDS = []


def _next_ok(b) -> np.ndarray:
    """Per bar: an order after bar j has a next bar on the same gold day."""
    day = np.asarray(b.day)
    return np.r_[day[1:] == day[:-1], False]


# === GS93-1  Alexander Schmeichel: 5-minute fixed-range volume profile 03:00-07:00 New York (1,000 rows, 70% value
#     area); after 07:00 a close outside the value area, then a close back inside, in at that close; stop one tick past
#     the extreme made outside, 1:2 (list row 93, video Un9tBXidTVc, strategy 0) =====================================

GS93_MIN_ROWS = 120                   # A: a profile needs at least 120 of its 240 minutes of data (YS-07's rule)
GS93_DAY_END_NY = T(17, 0)            # A: the gold day's end bounds the trading window (the video names no end)


def _gs93_value_area(lo_a, hi_a, v, rows: int, va_frac: float):
    """(poc, vah, val) of one fixed-range profile: the minutes' low-high range split into `rows` equal price rows, each
    minute's volume spread evenly over the rows its high-low covers, the value area grown from the point of control one
    row at a time - whichever of the next row above and the next row below holds more volume (the row above on a tie)
    - until it holds va_frac of the volume. NaNs when the range is flat or there is no volume."""
    lo, hi = float(np.min(lo_a)), float(np.max(hi_a))
    tot = float(np.sum(v))
    if not (hi > lo and tot > 0):
        return np.nan, np.nan, np.nan
    w = (hi - lo) / rows
    i0 = np.clip(np.floor((lo_a - lo) / w + 1e-9).astype(np.int64), 0, rows - 1)
    i1 = np.clip(np.floor((hi_a - lo) / w + 1e-9).astype(np.int64), 0, rows - 1)
    share = v / (i1 - i0 + 1)
    diff = np.zeros(rows + 1)
    np.add.at(diff, i0, share)
    np.add.at(diff, i1 + 1, -share)
    # each row's volume as a share of the total, rounded to 1e-12, so the running sum's float noise never decides a
    # comparison (equal rows stay equal and the tie rules below apply)
    vol = np.round(np.cumsum(diff[:rows]) / tot * 1e12)
    poc = int(np.argmax(vol))                      # the lowest row on a tie
    vl = vol.tolist()
    need = va_frac * float(np.sum(vol))
    a = z = poc
    acc = vl[poc]
    while acc < need and (a > 0 or z < rows - 1):
        up = vl[z + 1] if z < rows - 1 else -1.0
        dn = vl[a - 1] if a > 0 else -1.0
        if up >= dn:
            z += 1
            acc += up
        else:
            a -= 1
            acc += dn
    return lo + (poc + 0.5) * w, lo + (z + 1) * w, lo + a * w


def _gs93_levels(m, p, cache):
    """Per gold day: (poc, vah, val) of the profile of its minutes from 03:00 to 06:59 New York (NaN when none)."""
    def calc():
        n = int(m.n_days)
        out = np.full((3, n), np.nan)
        L, H = np.asarray(m.l, float), np.asarray(m.h, float)
        V = np.asarray(m.vol, float)
        V = np.where(np.isfinite(V) & (V > 0), V, 0.0)
        for d in range(n):
            rows = _rows_ny(m, d, p["profile_from_ny"], p["profile_to_ny"])
            if rows is None or len(rows) < GS93_MIN_ROWS:
                continue
            out[:, d] = _gs93_value_area(L[rows], H[rows], V[rows], int(p["rows"]), p["value_area_pct"] / 100.0)
        return out
    key = ("gsc_gs93_1_prof", p["profile_from_ny"], p["profile_to_ny"], p["rows"], p["value_area_pct"])
    return _cached(cache, key, calc)


def gs93_1(m, B, p, cache):
    b = B[5]
    lev = _gs93_levels(m, p, cache)
    h, l, c = b.h.tolist(), b.l.tolist(), b.c.tolist()
    ny = np.asarray(b.ny0, np.int64).tolist()
    start = int(p["profile_to_ny"])                # setups start once the profile is complete ("after seven")
    out = []
    for d in range(min(len(b.b0), lev.shape[1])):
        vah, val = float(lev[1, d]), float(lev[2, d])
        if not (np.isfinite(vah) and np.isfinite(val)):
            continue
        a, z = int(b.b0[d]), int(b.b1[d])
        below = above = False      # a close below the value area low (above the high) seen, waiting for the close back
        lo_x = hi_x = 0.0          # the lowest low (highest high) since that first close outside
        for j in range(a, z):
            if not (start <= ny[j] < GS93_DAY_END_NY):
                continue
            cj = c[j]
            if below:
                lo_x = min(lo_x, l[j])
                if cj > val:                                  # the reclaim: a close back above the value area low
                    below = False
                    if j + 1 < z:                             # the order needs a next minute on the same gold day
                        out.append(sig(b, j, 1, lo_x - TICK, "GS93_LONG", info={"val": val, "vah": vah}))
            elif cj < val:
                below, lo_x = True, l[j]
            if above:
                hi_x = max(hi_x, h[j])
                if cj < vah:                                  # a close back below the value area high
                    above = False
                    if j + 1 < z:
                        out.append(sig(b, j, -1, hi_x + TICK, "GS93_SHORT", info={"val": val, "vah": vah}))
            elif cj > vah:
                above, hi_x = True, h[j]
    return sorted(out, key=lambda s: (s.k, s.side))


def gs93_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS93-1", name="Gold 5-minute fixed-range volume profile 03:00-07:00 New York (1,000 rows, 70% value area): after "
    "07:00 a close outside the value area, then a close back inside, in at that close; stop one tick past the extreme "
    "made outside, 1:2",
    fn=gs93_1, ex=gs93_1_x, tfs=(1, 5), limits=Limits(99, False, False), chan="Alexander Schmeichel", video="Un9tBXidTVc",
    strategy=0, category="scalping",
    params={"profile_from_ny": T(3, 0), "profile_to_ny": T(7, 0), "rows": 1000, "value_area_pct": 70, "rr": 2.0},
    assume=[
        "The profile is built from the 1-minute candles of the same gold day whose New York clock reads 03:00-06:59 (the "
        "stated 03:00-07:00 New York window, on New York time with its daylight saving, so London's 08:00 is 04:00 New York "
        "in the weeks when UK and US clocks change on different dates); it is known once the 06:59 minute has closed, and "
        "setups start with the 07:00 5-minute candle ('after seven').",
        "'Row size 1,000' is TradingView's 'Number of Rows' layout: the window's low-high range is split into 1,000 equal "
        "price rows and each minute's volume is spread evenly over the rows its high-low covers (a profile of 1-minute "
        "candles only approximates TradingView's own data); 'up / down' only splits each row by candle direction for "
        "display, so the levels use the total volume.",
        "The point of control is the row with the most volume (the lowest such row on a tie), and the value area grows "
        "from it the way TradingView's volume profiles grow it - one row at a time, adding whichever of the next row above "
        "and the next row below holds more volume (the row above on a tie, the other side alone once one side reaches the "
        "range's edge) until it holds at least 70% of the window's volume, not the two-rows-at-a-time Market Profile "
        "variant - with the value area high at the top edge of its highest row and the value area low at the bottom edge "
        "of its lowest row.",
        "Volume is the data's own per-minute volume (m.vol: on the desk Delta's traded XAUTUSD volume, in the research "
        "data Dukascopy's hourly tick volume spread evenly over each hour's minutes), and a day whose window holds fewer "
        "than 120 of its 240 minutes of data (a holiday or a data gap) draws no profile and is not traded (YS-07's rule).",
        "A setup is a 5-minute close below the value area low (above the value area high for sells) and then a later "
        "5-minute close back above it (below it), the reclaim, with entry at the next minute's open; any number of "
        "candles may close outside in between with no time limit (the video gives none), a close exactly on the line "
        "counts as neither, and each trade needs a new close outside after the last reclaim.",
        "The stop is one tick ($0.01; the video gives no buffer) below the lowest low (above the highest high for sells) "
        "of the candles from the first close outside through the reclaim candle, the low 'created' outside the value "
        "area; the video's alternatives - just below the value area low when that low is 'far down', or below the "
        "'latest market structure' - have no number and are not coded.",
        "The whole position exits at 2R from the actual fill, because the video takes 'most of the position off' at 1:2 "
        "with no rule for the rest and quotes its statistics at 1:2; there is no break-even, which the video advises "
        "against.",
        "The profile-shape side filter (an even / D shape both sides, a P shape longs only, a b shape shorts only) and "
        "'if you're unsure, you don't take the trade' are judged by eye with no numbers and are not coded, so both sides "
        "trade every day.",
        "The check that the 1:2 target is 'not too far' beyond the opposite value-area edge is drawn by eye with no "
        "number and is not coded.",
        "The video's optional extras are not coded - a profile ending at 06:00 and traded from 06:00, the 50% "
        "retracement retest entry, half or the risk off at 1:1, the point of control as a first profit or break-even - "
        "nor is the 'aggressive push out is a breakout, not a reclaim' exception, which is only sketched.",
        "The video names no end for the trading window ('a small window'), so setups run from 07:00 to the gold day's "
        "end (17:00 New York, the book flat by 16:55), the structural bound.",
        "No daily cap is stated: one position at a time, any number a day and both sides (Limits(99, False, False)); a "
        "signal while a trade is open is skipped.",
    ]))


# === GS95-1  Unfiltered Finance With Sahil (The Forex Guide's method): 3-minute close above (below) the EMA 21 through
#     the last swing high (low) on lower volume than each of the two candles before it, in at that close; stop at the
#     EMA 21, 1:2 (list row 95, video hR4MSl8tJMU, strategy 0) ==========================================================

def _gs95_ind(m, b, p, cache):
    """(EMA of the 3-minute closes, each 3-minute candle's volume: the sum of its minute rows' volume)."""
    def calc():
        v = np.asarray(m.vol, float)
        v = np.where(np.isfinite(v), v, 0.0)
        return I.ema(np.asarray(b.c, float), p["ema"]), np.add.reduceat(v, np.asarray(b.i0, np.int64))
    return _cached(cache, ("gsc_gs95_1_ind", 3, p["ema"]), calc)


def gs95_1(m, B, p, cache):
    b = B[3]
    N = len(b.c)
    n = int(p["low_vol_bars"])
    if N < n + 2:
        return []
    ema, vol = _gs95_ind(m, b, p, cache)
    sw = _swings(b, cache, "gsc_gs95_1_m3", p["swing_n"])
    hv, lv = sw[0], sw[2]                          # the last confirmed swing high / low known at each candle
    c = np.asarray(b.c, float)
    cp = np.r_[np.nan, c[:-1]]
    low = np.ones(N, bool)                         # volume below each of the n candles before
    for k in range(1, n + 1):
        low &= np.r_[np.zeros(k, bool), vol[k:] < vol[:-k]]
    with np.errstate(invalid="ignore"):
        ok = _next_ok(b) & low & np.isfinite(ema)
        longs = ok & (c > ema) & (c > hv) & (cp <= hv)
        shorts = ok & (c < ema) & (c < lv) & (cp >= lv)
    out = []
    for side, flags, lvl in ((1, longs, hv), (-1, shorts, lv)):
        for j in np.flatnonzero(flags):
            j = int(j)
            out.append(sig(b, j, side, float(ema[j]), "GS95_" + ("LONG" if side > 0 else "SHORT"),
                           info={"level": float(lvl[j])}))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs95_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS95-1", name="Gold 3-minute close above (below) the EMA 21 through the last swing high (low) on lower volume than "
    "each of the two candles before it, in at that close; stop at the EMA 21, 1:2",
    fn=gs95_1, ex=gs95_1_x, tfs=(3,), limits=Limits(99, False, False), chan="Unfiltered Finance With Sahil",
    video="hR4MSl8tJMU", strategy=0, category="scalping",
    params={"ema": 21, "low_vol_bars": 2, "rr": 2.0, "swing_n": 2},
    assume=[
        "The recent resistance (support) the video marks by hand is the last confirmed swing high (low) on the continuous "
        "3-minute chart, a 2-bar Williams fractal - a candle whose high is above the two candles before it and not below "
        "the two after it, mirrored for lows, known two candles later - since that is the standard swing definition and "
        "this study's default for levels drawn by eye.",
        "'Breaks the resistance' is a 3-minute close above the swing high known at that candle after the previous close "
        "was at or below it (a fresh close through, as the entry is at the breakout candle's close), so a wick through "
        "does not count; mirrored below the support for sells.",
        "'Price above the EMA' is the breakout candle's close above the EMA 21 of 3-minute closes on the continuous chart "
        "(below it for sells).",
        "Option rule: 'lower than the previous two-three candles' takes the first stated, two, so the breakout candle's "
        "volume must be strictly below each of the two candles before it.",
        "Volume is each 3-minute candle's sum of the data's per-minute volume (m.vol: on the desk Delta's traded XAUTUSD "
        "volume, in the research data Dukascopy's hourly tick volume spread evenly over the hour's minutes, so candles "
        "inside one hour tie and the rule fires mostly on an hour's first candle).",
        "Entry is at the next minute's open after the breakout close and the stop is the EMA 21's value at the breakout "
        "candle, fixed for the trade with no buffer; when the EMA is on the wrong side of the entry there is no trade (a "
        "close above the EMA puts it below the close, and a fill at or beyond it is refused).",
        "The target is 2R from the actual fill, with no break-even, trailing or partial booking (none is stated).",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day, any time of the gold "
        "day (Limits(99, False, False)); a signal while a trade is open is skipped.",
        "The rules are the reviewer's one-paragraph retelling of The Forex Guide's method, and his Python backtest's level "
        "definition is not shown, so it is not used.",
    ]))


# === GS96-1  Candle Pe Command: 10-minute two-candle reversal after 16:00 IST - a red candle, then a candle breaking its
#     low and closing green: buy the break of that candle's high, stop below its low (mirrored: sell the break of the
#     low, stop at the high), 1:1 (list row 96, video Tis4_gK-FH8, strategy 0) ========================================

GS96_US_DST_OFFSET = 570              # IST minus New York in minutes while the US is on daylight saving time (9:30)


def gs96_1(m, B, p, cache):
    b = B[10]
    N = len(b.c)
    if N < 3:
        return []
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day, np.int64)
    ist0 = np.asarray(b.ist0, np.int64)
    ny0 = np.asarray(b.ny0, np.int64)
    both = np.zeros(N, bool)                       # bar j has a previous and a next bar on the same gold day
    both[1:-1] = (day[:-2] == day[1:-1]) & (day[2:] == day[1:-1])
    longs = np.zeros(N, bool)
    shorts = np.zeros(N, bool)
    longs[1:] = (c[:-1] < o[:-1]) & (l[1:] < l[:-1]) & (c[1:] > o[1:])      # red, then below its low and closing green
    shorts[1:] = (c[:-1] > o[:-1]) & (h[1:] > h[:-1]) & (c[1:] < o[1:])     # green, then above its high and closing red
    # the order rests in bar j + 1, which must start from 16:00 IST and before MCX's evening close (US daylight saving
    # time: 23:30 IST, US standard time: 23:55 IST)
    nx_ist = np.r_[ist0[1:], -1]
    us_dst = np.r_[(ist0[1:] - ny0[1:]) % 1440 == GS96_US_DST_OFFSET, False]
    end = np.where(us_dst, int(p["mcx_close_us_dst_ist"]), int(p["mcx_close_us_std_ist"]))
    win = both & (nx_ist >= p["from_ist"]) & (nx_ist < end)
    ist = np.asarray(m.ist, np.int64)
    out = []
    for side, flags in ((1, longs & win), (-1, shorts & win)):
        for j in np.flatnonzero(flags):
            j = int(j)
            r0, r1 = int(b.i0[j + 1]), int(b.i1[j + 1])
            inside = np.flatnonzero(ist[r0:r1 + 1] < end[j])        # never past the window's end
            if not len(inside):
                continue
            k_exp = r0 + int(inside[-1])
            if side > 0:
                out.append(sig(b, j, 1, float(l[j]) - TICK, "GS96_LONG", entry_stop=float(h[j]) + TICK,
                               expire_k=k_exp))
            else:
                out.append(sig(b, j, -1, float(h[j]), "GS96_SHORT", entry_stop=float(l[j]) - TICK, expire_k=k_exp))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs96_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS96-1", name="Gold 10-minute two-candle reversal after 16:00 IST: a red (green) candle, then a candle breaking its "
    "low (high) and closing green (red); buy (sell) the break of that candle's high (low), stop below its low (at its "
    "high), 1:1",
    fn=gs96_1, ex=gs96_1_x, tfs=(10,), limits=Limits(99, False, False), chan="Candle Pe Command", video="Tis4_gK-FH8",
    strategy=0, category="scalping",
    params={"from_ist": T(16, 0), "mcx_close_us_dst_ist": T(23, 30), "mcx_close_us_std_ist": T(23, 55), "rr": 1.0},
    assume=[
        "The clock is IST, the video's own (IST has no daylight saving), so the window moves against New York time with "
        "US daylight saving.",
        "An order may rest only in a 10-minute candle starting at or after 16:00 IST ('no trade before 4 PM'); the video "
        "gives no end, so the structural one is used, MCX's evening close - 23:30 IST while the US is on daylight saving "
        "time, 23:55 IST while it is on standard time, as MCX moves its close with US daylight saving - and no order rests "
        "past it, while a trade still open then keeps its stop and target (the book is flat by 16:55 New York).",
        "A red candle closes below its open and a green one above it; the signal candle 'breaks the low' when it trades "
        "below the red candle's low (a wick is enough) and must close green, though not necessarily back above that low, "
        "mirrored for sells (a green candle, then a candle trading above its high and closing red).",
        "The entry waits for the signal candle to close, and 'when its high breaks' is a buy stop order one tick ($0.01) "
        "above its high (a sell stop one tick below its low for sells), good for the next 10-minute candle only (the "
        "video gives no expiry) and then cancelled.",
        "The stop is one tick below the green signal candle's low for buys ('below its low') and exactly at the red signal "
        "candle's high for sells ('at its high'), each as the video states it.",
        "The video's 100 points are an MCX amount (rupees per 10 grams) and the study never converts pip or point sizes "
        "from another market into gold prices, so the video's own stated alternative, a target equal to the stop (1:1), "
        "is coded: 1R from the actual fill.",
        "'Do not take signals on big candles' is not coded, as the video gives no size.",
        "The doji exclusion is not coded, as the video shows it on one example only and gives no body size.",
        "The range advice (in a small range, wait until it breaks and one scalp works before trading again) is not coded, "
        "as the video defines no range.",
        "No trade cap or loss limit is stated (the video expects 3-4 signals a day, which is not a cap): one position at a "
        "time, any number a day (Limits(99, False, False)); an order placed while a trade is open is skipped.",
        "The video trades MCX's October gold future; the rules run unchanged on the desk's gold (XAUUSD, booked as Delta's "
        "XAUTUSD) 10-minute candles, whose UTC grid matches MCX's 10-minute candles from 09:00 IST.",
    ]))
