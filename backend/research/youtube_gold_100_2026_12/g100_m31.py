"""YouTube 100 (gold), 7 Dec 2026 - intraday strategies YI-29..YI-30. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, XExits, _atr, _cached, _daily, _in, _swings, sig
from yt_engine import Limits

RECORDS = []


# === YI-29  First Mind: 15-minute rejection block, limit at 50% of the rejection wick, stop at the low, 1:2
#     (video HCbx3MjV8hU, strategy 0) ====================================================================

def yi29(m, B, p, cache):
    b = B[15]
    hv, _hi, lv, _li, _p1, _p2 = _swings(b, cache, "g100_yi29", p["swing_n"])
    low_ = np.asarray(m.l, float)
    high_ = np.asarray(m.h, float)
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        row_end = int(b.i1[z - 1])
        for j in range(max(j0, 1), z - 1):
            o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
            sl, sh = lv[j - 1], hv[j - 1]                       # swings confirmed before the rejection candle
            k0 = int(b.i1[j]) + 1                               # the order rests from the next bar
            if k0 > row_end:
                continue
            if sl == sl and l < sl < c and min(o, c) > l:       # swept the swing low, closed back above it
                px = l + (min(o, c) - l) / 2
                hit = np.flatnonzero(low_[k0:row_end + 1] <= l)  # price trades through the stop (the low)
                ek = row_end if len(hit) == 0 else k0 + int(hit[0]) - 1
                if ek >= k0:
                    out.append(sig(b, j, 1, l, "YI29_LONG", entry_limit=px, expire_k=ek))
            elif sh == sh and l < h and c < sh < h and max(o, c) < h:   # mirror at a swing high
                px = h - (h - max(o, c)) / 2
                hit = np.flatnonzero(high_[k0:row_end + 1] >= h)
                ek = row_end if len(hit) == 0 else k0 + int(hit[0]) - 1
                if ek >= k0:
                    out.append(sig(b, j, -1, h, "YI29_SHORT", entry_limit=px, expire_k=ek))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi29_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-29", name="Gold 15-minute sweep of a swing low (high) and a rejection candle, limit entry at 50% of its wick, "
    "stop at the candle's low (high), 1:2 (smart-money method on 15-minute entries)",
    fn=yi29, ex=yi29_x, tfs=(15,), limits=Limits(99, False, False), chan="First Mind", video="HCbx3MjV8hU", strategy=0,
    category="intraday", params={"swing_n": 2, "rr": 2.0},
    assume=[
        "The swing low (high) is the last 2-bar fractal confirmed before the rejection candle (the video marks swings by "
        "eye and gives no size); a sweep is one 15-minute candle whose low is below that swing low and whose close is back "
        "above it (mirror for highs).",
        "The wick is that same rejection candle's lower wick (its low to the bottom of its body; the upper wick for shorts); "
        "a single candle, never several, and its 50% is half-way between the low and the body bottom.",
        "'Enter when price taps the 50 percent area' is a limit order at that price, resting from the next 15-minute bar "
        "(not market after the tap).",
        "The video gives no expiry: the order is cancelled if price trades through the stop (the candle's low) before it "
        "fills, or at the gold day's end; no bar count is invented.",
        "The stop is the rejection candle's own low (high for shorts) with no buffer ('under the low').",
        "'At least 1:2' is coded as a 2R target.",
        "The optional confirmations (change in state of delivery, higher-timeframe PD array) are not coded.",
        "Different from SB-06 (a sweep at a tested level with a pause-candle or rejection trigger entered at market): this "
        "enters by a resting limit at the middle of the rejection wick, after the sweep candle has closed, and its stop is "
        "the sweep candle's extreme, so the fill price is set by the wick, not by a trigger candle.",
        "The video gives no daily cap, session or re-entry rule: Limits(99), one position at a time, any hour of the gold day.",
    ]))


# === YI-30  TradingGain: 1-hour previous-day high/low sweep, EMA 80/200 trend, 30% wick, London/NY hours, 1 ATR stop,
#     1.5R (video BIQ7g5dfvTc, strategy 0) ===============================================================

def yi30(m, B, p, cache):
    b = B[60]
    D = _daily(m, cache)
    e1 = _cached(cache, ("g100_yi30_ema", p["ema_fast"], 60), lambda: I.ema(np.asarray(b.c, float), p["ema_fast"]))
    e2 = _cached(cache, ("g100_yi30_ema", p["ema_slow"], 60), lambda: I.ema(np.asarray(b.c, float), p["ema_slow"]))
    atr = _atr(b, cache, "g100_yi30", p["atr_n"])
    out = []
    for d in range(1, len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        pl, ph = float(D.l[d - 1]), float(D.h[d - 1])
        for j in range(j0, z - 1):
            if not _in(b, j, p["from_ny"], p["to_ny"]):
                continue
            o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
            r = h - l
            a = float(atr[j])
            if not (r > 0 and a == a and e1[j] == e1[j] and e2[j] == e2[j]):
                continue
            if e1[j] > e2[j] and l < pl < c and (min(o, c) - l) / r >= p["wick_frac"]:
                out.append(sig(b, j, 1, l - p["atr_mult"] * a, "YI30_LONG"))
            elif e1[j] < e2[j] and h > ph > c and (h - max(o, c)) / r >= p["wick_frac"]:
                out.append(sig(b, j, -1, h + p["atr_mult"] * a, "YI30_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi30_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-30", name="Gold 1-hour sweep of the previous day's low (high) closing back inside, EMA 80/200 trend, wick of at "
    "least 30%, London/New York hours, stop 1 ATR beyond the candle, 1.5R (smart-money method on 1-hour entries)",
    fn=yi30, ex=yi30_x, tfs=(60,), limits=Limits(99, False, False), chan="TradingGain", video="BIQ7g5dfvTc", strategy=0,
    category="intraday",
    params={"ema_fast": 80, "ema_slow": 200, "wick_frac": 0.30, "atr_n": 14, "atr_mult": 1.0, "rr": 1.5,
            "from_ny": T(3, 0), "to_ny": T(17, 0)},
    assume=[
        "The previous day is the previous gold day (17:00 to 17:00 New York, the package's day), its high and low taken "
        "from the daily bar of day d-1.",
        "The wick is the lower wick (low to the bottom of the body) for a buy, the upper wick for a sell, measured against "
        "the candle's full high-low range, at least 30%.",
        "'London and New York open' has no clock times in the video (only 'afternoon to night' India time): the study's "
        "London and New York session hours are used, 03:00-17:00 New York, by the sweep candle's start; the New York clock "
        "is used all year.",
        "ATR period is not stated: ATR(14) of the 1-hour bars at the sweep candle, stop one ATR beyond the candle's low "
        "(above its high for sells), measured from the extreme, not from the entry.",
        "Entry is a market order at the next open after the sweep candle closes ('entry at the close'); the candle just "
        "before the gold day's end is skipped because the book is flat by 16:55.",
        "The short side and its EMA 80 below 200 sells-only filter are the video's mirror (an inferred rule); the EMAs are "
        "computed on 1-hour closes and the trend is read at the sweep candle's close.",
        "Different from XI-10 (a previous-day sweep on 1-hour closes, stop just beyond the sweep, target the previous "
        "day's other extreme), TU-01 and TS-04: this adds the EMA 80/200 trend filter, the 30% wick and the session window, "
        "and uses a 1-ATR stop with a fixed 1.5R target.",
        "The video's 1-2% risk per trade is sizing, not coded; no daily cap or re-entry rule is stated: Limits(99), one "
        "position at a time.",
    ]))
