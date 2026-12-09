"""YouTube 100 (gold), 7 Dec 2026 - price action strategy YP-09. The block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import TICK, XExits, _daily, sig
from yt_engine import Limits

RECORDS = []


# === YP-09  CoinDCX: a hammer, engulfing (half the body) or star at a daily traditional pivot line, stop-entry beyond
#     the pattern, stop beyond its other end, half at 1:1, rest at 1:2 (video iAfRTrQ-RyU, strategy 0) =============

def yp09(m, B, p, cache):
    b = B[5]
    D = _daily(m, cache)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    bl, bh = np.minimum(o, c), np.maximum(o, c)
    body = bh - bl
    up, lo = h - bh, bl - l
    gr, rd = c > o, c < o
    mh = p["engulf_cover"]
    out = []
    for d in range(1, len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        hp, lp, cp = float(D.h[d - 1]), float(D.l[d - 1]), float(D.c[d - 1])
        if not hp > lp:
            continue
        P = (hp + lp + cp) / 3.0
        lines = np.array([lp - 2 * (hp - P), P - (hp - lp), 2 * P - hp, P, 2 * P - lp, P + (hp - lp), hp + 2 * (P - lp)])
        for j in range(j0, z - 1):
            cands = []                                           # (side, pattern first bar, kind)
            # hammer / inverted hammer (one candle)
            if lo[j] > body[j] and lo[j] > up[j] and h[j] > l[j]:
                cands.append((1, j))
            if up[j] > body[j] and up[j] > lo[j] and h[j] > l[j]:
                cands.append((-1, j))
            # engulfing (two candles, the second covers at least half of the first's body)
            if j - 1 >= j0:
                k = j - 1
                if rd[k] and gr[j] and o[j] <= c[k] and c[j] >= bl[k] + mh * body[k]:
                    cands.append((1, k))
                if gr[k] and rd[j] and o[j] >= c[k] and c[j] <= bh[k] - mh * body[k]:
                    cands.append((-1, k))
            # morning / evening star (three candles)
            if j - 2 >= j0:
                a, k = j - 2, j - 1
                small = body[k] < body[a] and body[k] < body[j]
                if small and rd[a] and gr[j] and c[j] >= bl[a] + mh * body[a]:
                    cands.append((1, a))
                if small and gr[a] and rd[j] and c[j] <= bh[a] - mh * body[a]:
                    cands.append((-1, a))
            for side, a in cands:
                hi, lw_ = float(h[a:j + 1].max()), float(l[a:j + 1].min())
                on = lines[(lines >= lw_) & (lines <= hi)]
                if not len(on):
                    continue
                if not any((c[j] >= x) if side > 0 else (c[j] <= x) for x in on):
                    continue                                     # long = price above the line (support), short = below
                ent = hi + TICK if side > 0 else lw_ - TICK
                stp = lw_ - TICK if side > 0 else hi + TICK
                if not (ent - stp) * side > 0:
                    continue
                k0 = int(b.i1[j]) + 1
                ke = int(m.d1[d]) - 1
                if k0 > ke:
                    continue
                if side > 0:                                     # cancelled when price trades through the stop first
                    cut = np.flatnonzero(m.l[k0:ke + 1] <= stp)
                else:
                    cut = np.flatnonzero(m.h[k0:ke + 1] >= stp)
                exp = ke if not len(cut) else k0 + int(cut[0]) - 1
                if exp < k0:
                    continue
                out.append(sig(b, j, side, stp, "YP09_" + ("LONG" if side > 0 else "SHORT"), entry_stop=ent, expire_k=exp))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp09_x(m, B, p, cache):
    return XExits(target_r=p["rr2"], partial_at_r=p["rr1"])


RECORDS.append(dict(
    sid="YP-09", name="Gold 5-minute hammer, engulfing (half the body) or star at a daily pivot line, stop-entry one tick "
    "beyond the pattern, stop one tick past its other end, half at 1:1, rest at 1:2",
    fn=yp09, ex=yp09_x, tfs=(5,), limits=Limits(99, False, False), chan="CoinDCX", video="iAfRTrQ-RyU", strategy=0,
    category="price_action", params={"engulf_cover": 0.5, "rr1": 1.0, "rr2": 2.0},
    assume=[
        "The chart is the 5-minute one the video demonstrates; the 15-minute chart it only mentions is not used.",
        "The lines are the standard traditional pivots from the previous gold day's (17:00 to 17:00 New York) high, low and close: P = (H+L+C)/3, R1 = 2P-L, S1 = 2P-H, R2 = P+(H-L), S2 = P-(H-L), R3 = H+2(P-L), S3 = L-2(H-P); the video's R4/S4 are not defined there and are not used. All seven lines are used since the video leaves which lines open.",
        "'At a line' (the video accepts 'a little near') is read as the pattern's whole range (high to low of all its candles) including the line; a long needs the pattern's last close at or above that line (price above it = support) and a short at or below it (resistance).",
        "A hammer is a candle whose lower wick is longer than its body and longer than its upper wick (long); the inverted hammer, which the video uses for the sell side, is the mirror, with the upper wick longer than its body and its lower wick; the video gives no wick/body ratio and none is added.",
        "A bullish engulfing is a red candle followed by a green one that opens at or below the red close and closes at least 50% of the red body up (stated), the bearish one the mirror; it need not cover the whole body.",
        "A morning star is a red candle, a candle with a smaller body than both neighbours, then a green candle closing at least 50% into the red candle's body (the video's 50% close rule), the evening star the mirror; the video gives no other star definition.",
        "The entry is a stop order one tick (0.01) beyond the pattern's high (buy) or low (sell) and the stop one tick beyond the other end: the video's $10 buffer belongs to the crypto instrument and amounts are never converted between instruments.",
        "The order is placed once the pattern's last candle has closed and is cancelled if price trades through the stop level before it fills, or at the gold day's end; no bar count is invented. Overlapping patterns each place an order, the engine takes one position at a time.",
        "Half is booked at 1:1 and the rest goes to 1:2, the target the video shows for its first 100 trades; the swing-trail alternative for the rest is not coded. The engine's partial moves the stop to the entry after the half is booked; the video moves it to cost only before the trail option, so this is the engine's way of booking half, not a stated rule.",
        "Not TC-13 (Tradeciety: a pin at the central pivot, a strong candle away, S1/S2 target) and not YP-08 (round-number levels): this one uses every daily pivot line, three candle families and a pattern-based stop-entry with 1:1 / 1:2.",
        "The video gives no session, no daily cap and no re-entry rule: any hour of the gold day, one position at a time, no daily cap (Limits 99).",
    ]))
