"""YouTube 50 (gold), 4 Dec 2026 - price action / intraday strategies XP-05, XI-12. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, _atr, _bb, _in, sig
from yt_engine import Limits  # noqa: F401  (same import path as the other modules)

RECORDS = []


def _next_ok(m, b, j) -> bool:
    k = int(b.i1[j]) + 1
    return k < len(m.c) and m.day[k] == b.day[j]


# === XP-05  CodeTrading: gold 1-hour pin bar in the EMA 50/200 trend, 1.5 ATR stop beyond the candle, 2:1, out after
#     50 candles (video z6OMf-HB5qE, strategy 0) ====================================================================

def xp05(m, B, p, cache):
    b = B[60]
    o, h, l, c = b.o, b.h, b.l, b.c
    n = len(c)
    ef = I.ema(c, p["ema_fast"])
    es = I.ema(c, p["ema_slow"])
    atr = _atr(b, cache, "xp05", p["atr_n"])
    out = []
    for j in range(p["ema_slow"], n):
        if not (np.isfinite(atr[j]) and np.isfinite(es[j]) and _next_ok(m, b, j)):
            continue
        rg = h[j] - l[j]
        if not rg > 0:
            continue
        bd = abs(c[j] - o[j])
        up = h[j] - max(o[j], c[j])
        lo = min(o[j], c[j]) - l[j]
        if not bd < p["body_max"] * rg:
            continue
        side = 0
        if ef[j] > es[j] and c[j] > ef[j] and lo >= p["wick_mult"] * bd and up < bd:
            side = 1
        elif ef[j] < es[j] and c[j] < ef[j] and up >= p["wick_mult"] * bd and lo < bd:
            side = -1
        if not side:
            continue
        stop = l[j] - p["atr_mult"] * atr[j] if side > 0 else h[j] + p["atr_mult"] * atr[j]
        d = int(b.day[j])
        jj = min(j + p["max_bars"], int(b.b1[d]) - 1)
        out.append(sig(b, j, side, float(stop), "XP05_LONG" if side > 0 else "XP05_SHORT",
                       info={"k_last": int(b.i1[jj])}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xp05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XP-05", name="Gold 1-hour pin bar (wick at least twice the body, body under 33%) with EMA 50/200 trend, "
                      "1.5 ATR stop beyond the candle, 2:1, out after 50 candles",
    fn=xp05, ex=xp05_x, tfs=(60,), limits=Limits(99, False, False), chan="CodeTrading", video="z6OMf-HB5qE", strategy=0,
    category="price_action",
    params={"ema_fast": 50, "ema_slow": 200, "wick_mult": 2.0, "body_max": 0.33, "atr_mult": 1.5, "rr": 2.0,
            "max_bars": 50, "atr_n": 14},
    assume=[
        "The ATR period is not stated anywhere in the transcript (he only names the multiplier 1.5 and says the period can be changed), so the usual 14 is used.",
        "The 1.5 ATR is added beyond the pin candle's extreme (below the low for a long, above the high for a short), as the video says the stop sits beyond the candle at an ATR distance.",
        "A bullish pin bar is the one with the long lower wick and a bearish pin bar the long upper wick; the candle's colour does not matter, as he says.",
        "The desk's 16:55 New York flat closes any trade still open then, so a trade can end before its 50 candles; the 50-candle exit is coded as stated and counted in 1-hour bars of the same gold day.",
        "The video gives no limit on trades, so one position at a time with no daily cap (a signal while a trade is open is skipped), and no session filter.",
        "The 50-candle exit closes the trade at the close of the 50th candle after the entry candle, and the entry is at the next row's open after the signal candle closes (the engine's market fill for 'trade on close').",
    ]))


# === XI-12  HOLD with Priyank: gold 15-minute Bollinger (20, 2) W / M, band touch, second low sweeps the first,
#     neckline break (two closes), stop under the low, 1.25R on half, then the middle line trail
#     (video jSce35pRyCA, strategy 0) =============================================================================

def xi12(m, B, p, cache):
    b = B[15]
    n = len(b.c)
    mid, up, dn = _bb(b, cache, "xi12", p["bb_n"], p["bb_k"])
    sw = p["swing_n"]
    ny = np.asarray(b.ny0, np.int64)
    out = []
    for side in (1, -1):
        if side > 0:
            H, L, C, BL = b.h, b.l, b.c, dn
        else:
            H, L, C, BL = -b.l, -b.h, -b.c, -up
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 10:
                continue
            l1 = None            # (index, low) of the marked first low
            st = 0               # 0 looking for the first low, 1 swept (W forming)
            neck = l2 = np.nan
            cnt = 0
            for j in range(a, z):
                # a pivot low at j - sw is confirmed now
                i = j - sw
                if st == 0 and i - sw >= a and np.isfinite(BL[i]) and L[i] <= BL[i] and                         L[i] <= L[i - sw:i].min() and L[i] < L[i + 1:j + 1].min():
                    l1 = (i, float(L[i]))
                if l1 is None:
                    continue
                if st == 0:
                    if j > l1[0] + sw and L[j] < l1[1] and C[j] >= l1[1]:    # wick sweep that closes back
                        nk = float(H[l1[0] + 1:j].max()) if j - l1[0] > 1 else np.nan
                        if np.isfinite(nk) and nk > l1[1]:
                            st, neck, l2, cnt = 1, nk, float(L[j]), 0
                    elif j > l1[0] + sw and C[j] < l1[1]:
                        l1 = None                                           # a close under the low: no W
                    continue
                # st == 1: the W is forming
                if C[j] < l1[1]:
                    l1, st = None, 0
                    continue
                l2 = min(l2, float(L[j]))
                cnt = cnt + 1 if C[j] > neck else 0
                if cnt >= p["closes"]:
                    if _in(b, j, p["from_ny"], p["to_ny"]) and j + 1 < z and _next_ok(m, b, j):
                        stop = l2 - TICK
                        if C[j] > stop:
                            s = stop if side > 0 else -stop
                            out.append(sig(b, j, side, float(s), "XI12_LONG" if side > 0 else "XI12_SHORT"))
                    l1, st = None, 0
    return sorted(out, key=lambda s: (s.k, s.side))


def xi12_x(m, B, p, cache):
    b = B[15]
    mid, _, _ = _bb(b, cache, "xi12", p["bb_n"], p["bb_k"])
    c = b.c
    return XExits(target_r=None, partial_at_r=p["rr1"], xbars=b, xlong=c < mid, xshort=c > mid, x_from_r=p["rr1"])


RECORDS.append(dict(
    sid="XI-12", name="Gold 15-minute Bollinger (20, 2) W/M: band touch, second low sweeps the first, entry after two "
                      "closes beyond the neckline, stop under the low, 1.25R on half, then trail on the middle line",
    fn=xi12, ex=xi12_x, tfs=(15,), limits=Limits(99, False, False), chan="HOLD with Priyank", video="jSce35pRyCA",
    strategy=0, category="intraday",
    params={"bb_n": 20, "bb_k": 2.0, "rr1": 1.25, "closes": 2, "swing_n": 2, "from_ny": T(3, 0), "to_ny": T(16, 0)},
    assume=[
        "First target: the video says 1.125 once (as a minimum) and 1:1.25 and 1.25R otherwise, so 1.25R is used (the value said most often).",
        "Entry: the video offers the neckline break and, in its live example, two candle closes beyond the neckline with entry at the next candle's open; the worked example's way (two closes, next open) is coded.",
        "Second target: the video offers 2.25-2.5R or a trail on the Bollinger middle line; the trail is coded because the live example uses it: after 1.25R the rest exits at the open after a 15-minute close back across the SMA 20.",
        "Immediate fake-out: the video calls it both a valid setup and a reason to cancel; the worked example treats it as valid (a sweep that closes back, then two closes beyond the neckline), so no cancel rule is coded and the loose one-or-two-candle re-entry is not coded either.",
        "Partial: the video books 60% at the first target but the engine books half, so half is booked at 1.25R and the stop moves to the entry.",
        "The first low is a 2-bar swing low at or below the lower band (upper band for an M); the neckline is the highest high (lowest low for an M) between it and the sweep candle; the sweep is a candle whose wick goes beyond the first low and closes back; a close beyond the first low cancels the pattern.",
        "The stop sits one tick under the lowest low (over the highest high for an M) of the sweep, the wick low, since the video says 'under the low'.",
        "Session times are not given, so entries are taken on bars starting 03:00-16:00 New York (London open to the desk's flat); the short side is the plain mirror; no daily trade cap (one position at a time).",
    ]))
