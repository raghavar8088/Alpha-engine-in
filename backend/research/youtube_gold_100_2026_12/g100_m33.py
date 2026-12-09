"""YouTube 100 (gold), 6 Dec 2026 - price_action strategies YP-10..YP-10. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, sig, _cached, _last_done, _swings
from yt_engine import Limits

RECORDS = []


# === YP-10  The Trading Lab: 15-minute break of structure in the 1-hour EMA 50 trend, 38% pullback, trigger candle
#     (video R03NMZRpJ6Y, strategy 0) ===========================================================================

def yp10(m, B, p, cache):
    b, hb = B[15], B[60]
    ema = _cached(cache, ("g100_yp10_ema", p["ema"]), lambda: np.asarray(I.ema(hb.c, p["ema"]), float))
    sw = _swings(b, cache, "g100_yp10", p["swing_n"])
    legn = int(p["leg_min"] // 15)
    t_start = (np.asarray(b.t0, np.int64) // 60) % 1440          # UTC minute of the day each bar starts
    out = []
    for side in (-1, 1):                                          # -1 = sell version, +1 = buy (everything flipped)
        s = -side
        # work in sell space: for buys the prices are negated
        H = b.h if side < 0 else -b.l
        L = b.l if side < 0 else -b.h
        C = b.c if side < 0 else -b.c
        O = b.o if side < 0 else -b.o
        lv, li = (sw[2], sw[3]) if side < 0 else (-sw[0], sw[1])  # last confirmed swing low (high for buys) and its bar
        hc, he = (hb.c, ema) if side < 0 else (-hb.c, -ema)
        last_broken = -1
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            st = None                                             # [leg start, leg low, low bar, pullback high]
            # the pullback high counts only candles after the one that made the leg's low (inside a candle the order of its
            # high and low is unknown), so it restarts at -inf whenever the leg extends
            for j in range(a, z - 1):                             # z - 1: an order needs a next row in the same day
                if st is not None:
                    if H[j] > st[0]:
                        st = None                                 # back above the leg's start: void
                    else:
                        reached = st[3] >= st[1] + p["pullback"] * (st[0] - st[1])
                        if reached and C[j] < O[j] and C[j] < L[j - 1]:
                            s0 = int(t_start[j])
                            q = _last_done(hb, b, j)
                            if (p["from_utc"] <= s0 and s0 + 15 <= p["to_utc"] and q >= 1
                                    and hc[q] < he[q] and he[q] < he[q - 1]):
                                stop = max(st[3], float(H[j])) + TICK
                                if C[j] - st[1] >= p["min_rr"] * (stop - C[j]):
                                    out.append(sig(b, j, side, -stop if side > 0 else stop,
                                                   "YP10_" + ("SHORT" if side < 0 else "LONG"),
                                                   target_px=(-st[1] if side > 0 else st[1]),
                                                   info={"leg_start": float(st[0] * side * -1)}))
                            st = None                             # spent at its first trigger candle, traded or not (the
                                                                  # same candle may still break a newer swing below)
                        if st is not None:
                            if L[j] < st[1]:
                                st[1], st[2], st[3] = float(L[j]), j, -np.inf
                            elif H[j] > st[3]:
                                st[3] = float(H[j])
                if j >= 1 and li[j - 1] >= 0 and li[j - 1] != last_broken and C[j] < lv[j - 1]:
                    last_broken = int(li[j - 1])
                    st = [float(H[max(0, j - legn + 1):j + 1].max()), float(L[j]), j, -np.inf]   # six hours back, across the day roll
    return sorted(out, key=lambda s: (s.k, s.side))


def yp10_x(m, B, p, cache):
    return XExits(target_r=None)                                  # the target is the signal's target_px


RECORDS.append(dict(
    sid="YP-10", name="Gold 15-minute break of structure in the 1-hour EMA 50 trend: a 38% pullback, then a candle "
    "closing past the previous one; stop just past the pullback high (low), target the impulse leg's end, only at 2R "
    "or more, 06:00-18:00 UTC",
    fn=yp10, ex=yp10_x, tfs=(15, 60), limits=Limits(99, False, False), chan="The Trading Lab", video="R03NMZRpJ6Y",
    strategy=0, category="price_action",
    params={"ema": 50, "swing_n": 4, "leg_min": 360, "pullback": 0.38, "min_rr": 2.0, "from_utc": T(6, 0),
            "to_utc": T(18, 0)},
    assume=[
        "The trend is read at the trigger candle from the last completed 1-hour bar: its close below its EMA 50 (above for "
        "buys) and that EMA below its value one 1-hour bar earlier (above for buys); the video gives no slope rule, and one bar is the most neutral reading of falling (rising).",
        "A swing low (high) is a 15-minute bar whose low is strictly below the 4 bars before it and no higher than the 4 after "
        "it (the engine's fractal: a tie on the right side still counts, a tie on the left does not), known 4 bars later.",
        "The break is a 15-minute close beyond the last swing confirmed by the previous bar; each swing can be broken only once, and a newer break replaces the pending setup of that side ('the last swing point').",
        "The leg starts at the highest wick high (lowest wick low for buys) of the 24 fifteen-minute bars (six hours) ending with the break candle, "
        "reaching back into the previous gold day when the break comes early in the day, and its end is the lowest low (highest high) from the break candle on; "
        "a new extreme extends the leg and the 38% is measured from the current end.",
        "The pullback counts only the candles after the one that made the leg's end (inside one candle the order of its high and low is unknown): it is reached when their highest high (lowest low) is at least 38% of the leg back, before the trigger candle; any high above the leg's start (low below, for buys) voids the setup.",
        "The trigger is a bearish candle (bullish for buys) closing below the previous candle's low (above its high); a setup is spent at its first trigger candle, whether it trades or is skipped (outside the UTC window, against the 1-hour trend, or by the 2R filter: 'wait for the next setup'), when voided, or at the gold day's end; the same candle may still break a newer swing and start the next setup.",
        "Entry is a market order after the trigger candle's close (the brief's default: the next minute's open); only the trigger candle must lie wholly inside 06:00-18:00 UTC, while breaks and pullbacks before 06:00 count.",
        "The stop is one price tick beyond the pullback high (the highest high after the leg end's candle, through the trigger candle; the lowest low for buys) ('just above' states no amount); the target is the leg's end; the trade is skipped unless target distance from the trigger close is at least 2 times the stop distance (a trigger closing beyond the leg end therefore fails the filter).",
        "The video's 'close the trade if nothing is hit within a day' needs no code: the desk closes every trade by 16:55 New York, which comes before a day has passed since an entry made by 18:00 UTC.",
        "Advice without a rule is not coded: avoiding news and choppy ranges, care with very deep pullbacks, clean strong break candles, and a London/New York preference beyond the stated UTC window.",
        "The video states no daily trade cap, so there is none (one position at a time).",
    ]))
