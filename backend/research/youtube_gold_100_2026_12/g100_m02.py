"""YouTube 100 (gold), 6 Dec 2026 - scalping / price-action strategies YS-05, YS-06, YP-01, YP-02. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the
A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (TICK, T, XExits, sig, body, rng, uw, lw, _last_done, _daily, _atr, _swings)
from yt_engine import Limits

RECORDS = []


# === YS-05  Soheil PKO: a 5-minute close beyond the last closed 15-minute candle's high (low), 1.5R (video xC67KrMVE0M) ===

def ys05(m, B, p, cache):
    b, big = B[5], B[15]
    out, seen = [], set()
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a, z - 1):                            # z - 1: an order needs a next row in the same day
            q = _last_done(big, b, j)
            if q < 0 or big.day[q] != b.day[j] or j == a or int(b.i1[j - 1]) != int(big.i1[q]):
                continue                                     # only the first 5-minute candle after the 15-minute one closed
            r = rng(big, q)
            if r <= 0 or body(big, q) < p["doji_body"] * r:  # a doji / spinning top is not traded
                continue
            hi, lo = float(big.h[q]), float(big.l[q])
            if b.c[j] > hi and (q, 1) not in seen:
                seen.add((q, 1))
                out.append(sig(b, j, 1, hi - TICK, "YS05_LONG", info={"line": hi}))
            elif b.c[j] < lo and (q, -1) not in seen:
                seen.add((q, -1))
                out.append(sig(b, j, -1, lo + TICK, "YS05_SHORT", info={"line": lo}))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-05", name="Gold 5-minute close beyond the last closed 15-minute candle's high (low), in at the next open; "
    "stop just inside the line, 1.5R",
    fn=ys05, ex=ys05_x, tfs=(5, 15), limits=Limits(99, False, False), chan="Soheil PKO", video="xC67KrMVE0M", strategy=0,
    category="scalping", params={"rr": 1.5, "doji_body": 0.3},
    assume=[
        "The video offers two stops (below the line when the range is short, in the middle when far) with no threshold: the "
        "first stated is coded, a stop one tick the other side of the line (below the high for a long, above the low for a short).",
        "The line is the high and low of the last closed 15-minute candle; only the fourth 5-minute candle (the first one after it closed) may trigger, "
        "by closing beyond the line; if it does not, there is no trade from that 15-minute candle. This reading comes from the worked examples' wording "
        "('one two three ... and if the fourth candle breaks this line we enter', 02:05, 03:30, 04:14, 05:43).",
        "A doji or spinning top is a 15-minute candle whose body is under 30% of its range; no trade off its lines.",
        "'Works best when advancing or declining, loses reliability when flat' is a preference with no measure, so no flat-market filter is coded.",
        "No session, daily limit or re-entry rule is given: one position at a time, no daily cap (Limits 99).",
    ]))


# === YS-06  The Rumers: the opening 15-minute manipulation candle faded after a 5-minute hammer high break
#     (video T0H_jpQXdVI) =====================================================================================

def ys06(m, B, p, cache):
    b, big = B[5], B[15]
    D = _daily(m, cache)
    atr_d = _atr(D, cache, "g100_ys06_d", p["atr_n"])
    atr5 = _atr(b, cache, "g100_ys06_5", p["atr_n"])
    t_open, t_end = p["open_ny"], p["end_ny"]
    first5 = t_open + 15
    out = []
    for d in range(1, len(D.c)):
        if not np.isfinite(atr_d[d - 1]):
            continue
        qa, qz = int(big.b0[d]), int(big.b1[d])
        q = -1
        for k in range(qa, qz):
            if int(big.ny0[k]) == t_open:
                q = k
                break
        if q < 0:
            continue
        bo, bh, bl, bc = float(big.o[q]), float(big.h[q]), float(big.l[q]), float(big.c[q])
        if bh - bl <= p["atr_frac"] * atr_d[d - 1] or bc == bo:      # a manipulation candle only
            continue
        up = bc > bo                                                  # an up candle is faded short, a down one long
        side = -1 if up else 1
        a, z = int(b.b0[d]), int(b.b1[d])
        dh = np.maximum.accumulate(m.h[int(m.d0[d]):int(m.d1[d])])    # the day's high / low so far, per row
        dl = np.minimum.accumulate(m.l[int(m.d0[d]):int(m.d1[d])])
        r0 = int(m.d0[d])
        for j in range(a, z - 1):
            ny = int(b.ny0[j])
            if ny < first5 or ny >= t_end:
                continue
            n = (t_end - ny) // 5 - 1                                 # later 5-minute bars still inside the window
            if n < 1:
                continue
            exp = int(b.i1[min(j + n, z - 1)])
            r = rng(b, j)
            if r <= 0:
                continue
            bd = body(b, j)
            lowx, highx = float(dl[int(b.i1[j]) - r0]), float(dh[int(b.i1[j]) - r0])
            if side > 0:
                ent = None
                if lw(b, j) >= p["wick_x"] * bd and lw(b, j) >= 2 * uw(b, j):              # a hammer
                    ent, stop, tag = float(b.h[j]) + TICK, float(b.l[j]) - TICK, "hammer"
                elif j >= 1 and r >= p["big_atr"] * atr5[j - 1] and b.c[j] < b.o[j]:      # a big candle against the fade
                    ent, stop, tag = (float(b.h[j]) + float(b.l[j])) / 2, lowx - TICK, "engulf"
                if ent is not None and ent > b.c[j] and bh > ent:
                    out.append(sig(b, j, 1, stop, "YS06_LONG", entry_stop=ent, expire_k=exp, target_px=bh,
                                   info={"kind": tag}))
            else:
                ent = None
                if uw(b, j) >= p["wick_x"] * bd and uw(b, j) >= 2 * lw(b, j):              # an inverted hammer
                    ent, stop, tag = float(b.l[j]) - TICK, highx + TICK, "hammer"
                elif j >= 1 and r >= p["big_atr"] * atr5[j - 1] and b.c[j] > b.o[j]:
                    ent, stop, tag = (float(b.h[j]) + float(b.l[j])) / 2, highx + TICK, "engulf"
                if ent is not None and ent < b.c[j] and bl < ent:
                    out.append(sig(b, j, -1, stop, "YS06_SHORT", entry_stop=ent, expire_k=exp, target_px=bl,
                                   info={"kind": tag}))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys06_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YS-06", name="Gold opening 15-minute candle over 20% of the daily ATR faded: a 5-minute hammer (or a big candle "
    "retraced 50%) then its break; stop under the hammer (day extreme), target the other end of the opening candle",
    fn=ys06, ex=ys06_x, tfs=(5, 15), limits=Limits(99, False, False), chan="The Rumers", video="T0H_jpQXdVI", strategy=0,
    category="scalping", params={"atr_frac": 0.20, "atr_n": 14, "open_ny": T(9, 30), "end_ny": T(10, 30), "wick_x": 2.0, "big_atr": 2.0},
    assume=[
        "The video trades the stock open; gold has none, so the same clock window is kept: the first 15-minute candle from 09:30 New York, and 'the first hour' (09:30 to 10:30) as the trading window.",
        "The daily ATR is the standard 14-day ATR of the previous gold days (the video gives no period); the candle's size is its high minus low.",
        "A down opening candle is faded long and an up one short; a candle that closes at its open is skipped.",
        "A hammer is a 5-minute candle whose long wick is at least 2x its body and at least 2x the opposite wick (inverted for shorts); it must start after the opening candle closed (09:45) and inside the window.",
        "The entry is a stop order one tick through the hammer's high (low); it rests until the window ends (the video says the break may come 1 or 10 candles later).",
        "Stops as stated: a long's one tick under the hammer's low, a short's one tick past the gold day's high so far ('toward the high of the day'); the engulfing variant uses the day's low (high) for a long (short).",
        "The engulfing variant is coded as a big 5-minute candle against the fade (range at least 2x the 5-minute ATR 14 before it) followed by a stop order at 50% of its range; 'huge' is not defined in the video.",
        "The target is the opposite end of the opening candle (a fixed price); no time stop and no partial profit; a setup whose target lies behind the entry is skipped.",
        "No daily limit is stated: one position at a time, no daily cap (Limits 99).",
    ]))


# === YP-01  Trader Rob: a 5-minute inside bar in 8-9 AM Central, stop orders both ways, 1:1 (video fmHOO_cA5aw) =====

def yp01(m, B, p, cache):
    b = B[5]
    t_lo, t_hi = p["from_ny"], p["to_ny"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a + 1, z - 1):
            ny = int(b.ny0[j])
            if ny - int(b.ny0[j - 1]) != 5 or int(b.ny0[j - 1]) < t_lo or ny >= t_hi:
                continue                                              # the source candle and the inside bar both in the window
            if not (b.h[j] <= b.h[j - 1] and b.l[j] >= b.l[j - 1]) or b.h[j] <= b.l[j]:
                continue
            n = (t_hi - ny) // 5 - 1
            if n < 1:
                continue
            exp = int(b.i1[min(j + n, z - 1)])
            src_h, src_l = float(b.h[j - 1]), float(b.l[j - 1])
            short = sig(b, j, -1, src_h, "YP01_SHORT", entry_stop=float(b.l[j]) - TICK, expire_k=exp)
            out.append(sig(b, j, 1, src_l, "YP01_LONG", entry_stop=float(b.h[j]) + TICK, expire_k=exp, alt=short))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YP-01", name="Gold 5-minute inside bar between 8 and 9 AM Central: buy and sell stop orders at its high and low, "
    "stop at the far side of the candle before it, 1:1, one trade a session",
    fn=yp01, ex=yp01_x, tfs=(5,), limits=Limits(1), chan="Trader Rob", video="fmHOO_cA5aw", strategy=0,
    category="price_action", params={"rr": 1.0, "from_ny": T(9, 0), "to_ny": T(10, 0)},
    assume=[
        "8:00 to 9:00 AM Central is 09:00 to 10:00 New York (Central is New York minus one hour).",
        "An inside bar has a high no higher and a low no lower than the previous 5-minute candle (equal highs and lows count, as the video says); the source candle must start at or after 09:00 and the inside bar before 10:00 New York.",
        "The orders are stop orders one tick through the inside bar's high and low, in an OCO pair (the other side is cancelled when one fills; the video does not say).",
        "Orders rest until 10:00 New York when the window ends (the video does not say); every inside bar in the window places its own pair and the first fill is the day's one trade.",
        "The bar from 8:55 to 9:00 Central may be an inside bar (the video does not rule it out); the stop is exactly the source candle's far end.",
        "No size limit on the inside bar and no spread buffer on the orders (neither stated).",
    ]))


# === YP-02  Her Trading Journal: a 5-minute zone tap after a break of structure, stop outside the zone,
#     1:1 then 1:2 (video Gqm_Oi1t9qE) ==========================================================================

def yp02(m, B, p, cache):
    b = B[5]
    hv, hi, lv, li, phv, plv = _swings(b, cache, "g100_yp02", p["swing_n"])
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        zone = None                                                   # (side, zone low, zone high), the most recent only
        for j in range(a + 1, z - 1):
            if zone is not None:
                s, zl, zh = zone
                if (s > 0 and b.c[j] < zl) or (s < 0 and b.c[j] > zh):
                    zone = None                                       # closed through the zone: invalid
                elif (s > 0 and b.l[j] <= zh) or (s < 0 and b.h[j] >= zl):
                    out.append(sig(b, j, s, zl - TICK if s > 0 else zh + TICK, "YP02_LONG" if s > 0 else "YP02_SHORT",
                                   info={"zone_lo": zl, "zone_hi": zh}))
                    zone = None                                       # one tap per zone
                    continue
            p1 = j - 1
            if not np.isfinite(hv[p1]) or not np.isfinite(lv[p1]) or not np.isfinite(phv[p1]) or not np.isfinite(plv[p1]):
                continue
            if hv[p1] > phv[p1] and lv[p1] > plv[p1] and li[p1] > hi[p1] and b.c[j] > hv[p1] >= b.c[p1]:
                k = int(li[p1])                                       # up leg: the last down candle at or before its swing low
                while k >= max(a, int(li[p1]) - p["back"]) and not b.c[k] < b.o[k]:
                    k -= 1
                if k >= max(a, int(li[p1]) - p["back"]) and b.h[k] < b.c[j]:
                    zone = (1, float(b.l[k]), float(b.h[k]))
            elif hv[p1] < phv[p1] and lv[p1] < plv[p1] and hi[p1] > li[p1] and b.c[j] < lv[p1] <= b.c[p1]:
                k = int(hi[p1])
                while k >= max(a, int(hi[p1]) - p["back"]) and not b.c[k] > b.o[k]:
                    k -= 1
                if k >= max(a, int(hi[p1]) - p["back"]) and b.l[k] > b.c[j]:
                    zone = (-1, float(b.l[k]), float(b.h[k]))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp02_x(m, B, p, cache):
    return XExits(target_r=p["rr2"], partial_at_r=p["rr1"])


RECORDS.append(dict(
    sid="YP-02", name="Gold 5-minute trend, break of structure, then the most recent supply / demand zone tapped: in at the "
    "tap, stop outside the zone, half at 1:1 and the rest to 1:2",
    fn=yp02, ex=yp02_x, tfs=(5,), limits=Limits(99, False, False), chan="Her Trading Journal", video="Gqm_Oi1t9qE", strategy=0,
    category="price_action", params={"rr1": 1.0, "rr2": 2.0, "swing_n": 2, "back": 10},
    assume=[
        "Swings are 2-bar fractals on the 5-minute chart (the video marks them by eye); a pivot counts only once confirmed.",
        "An uptrend is the last confirmed swing high and low both above the ones before (downtrend mirrored); a sideways market is any other state and is not traded.",
        "A break of structure is the first 5-minute close beyond the last swing high (low) in the trend's direction, after a pullback swing (the low after the high for an uptrend).",
        "The zone is the last down candle (up candle for a downtrend) at or before the leg's swing low (high), searched up to 10 bars back, drawn wick to wick; the latest break replaces the zone.",
        "A zone is void once a 5-minute candle closes through it (below for a demand zone), and it is traded once; a zone never tapped is no trade.",
        "Of the three entry types the first stated, the aggressive one, is coded: the entry is the open after the first 5-minute bar that trades into the zone (the 5-minute bar is the finest clock used).",
        "The stop is one tick outside the zone's far edge (the video gives no buffer).",
        "'Trail toward 1:2' has no method: half is booked at 1:1 with the stop moved to the entry (the engine books halves only) and the rest runs to 1:2.",
        "No session or trade limit is stated: one position at a time, no daily cap (Limits 99); zones reset each gold day.",
    ]))
