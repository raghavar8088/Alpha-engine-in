"""YouTube 100 (gold), 6 Dec 2026 - scalping strategies YS-21, YS-22. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (TICK, XExits, sig, _last_done, _swings)
from yt_engine import Limits

RECORDS = []


# === YS-21  pipwhiz: 4-hour candle colour bias, 5-minute higher highs/lows, stop order beyond the last high (video -eVZHF8Mtgo) ===

def ys21(m, B, p, cache):
    b, big = B[5], B[240]
    hv, hi, lv, li, phv, plv = _swings(b, cache, "g100_ys21", p["swing_n"])
    out, seen = [], set()
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a, z - 1):
            q = _last_done(big, b, j)
            if q < 0 or q + 1 >= len(big.i1) or big.day[q] != b.day[j] or big.day[q + 1] != b.day[j]:
                continue
            if int(b.i0[j]) < int(big.i0[q + 1]) or int(b.i1[j]) > int(big.i1[q + 1]):
                continue                                         # only inside the 4-hour candle after the bias candle
            if not (np.isfinite(hv[j]) and np.isfinite(lv[j]) and np.isfinite(phv[j]) and np.isfinite(plv[j])):
                continue
            up = big.c[q] > big.o[q]
            dn = big.c[q] < big.o[q]
            exp = int(big.i1[q + 1])
            if up and hv[j] > phv[j] and lv[j] > plv[j] and b.h[j] < hv[j]:
                key = (1, q, round(float(hv[j]), 3), round(float(lv[j]), 3))
                if key not in seen:
                    seen.add(key)
                    out.append(sig(b, j, 1, float(lv[j]) - TICK, "YS21_LONG", entry_stop=float(hv[j]) + TICK, expire_k=exp))
            elif dn and hv[j] < phv[j] and lv[j] < plv[j] and b.l[j] > lv[j]:
                key = (-1, q, round(float(hv[j]), 3), round(float(lv[j]), 3))
                if key not in seen:
                    seen.add(key)
                    out.append(sig(b, j, -1, float(hv[j]) + TICK, "YS21_SHORT", entry_stop=float(lv[j]) - TICK, expire_k=exp))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys21_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-21", name="Gold 4-hour candle colour bias, then a 5-minute stop order beyond the last swing high (low) after "
    "higher highs and higher lows (lower lows, lower highs); stop beyond the previous swing low (high), 1:2",
    fn=ys21, ex=ys21_x, tfs=(5, 240), limits=Limits(99, False, False), chan="pipwhiz", video="-eVZHF8Mtgo", strategy=0,
    category="scalping", params={"rr": 2.0, "swing_n": 2},
    assume=[
        "The 'nice body / no huge wick / no indecision candle' quality of the 4-hour candle is judged by eye with no measure, so no body or wick filter is coded: the bias is the previous closed 4-hour candle's colour (close above open = buy).",
        "The 'no trade into a level where price reacted before' filter has no definition and is left out.",
        "Higher highs and higher lows (lower lows and lower highs) are the last two confirmed 2-bar fractal swing highs and the last two swing lows both rising (falling); the video marks them by eye.",
        "The stop order sits one tick beyond the last swing high (low) and the stop one tick beyond the last swing low (high), the 'previous low (high)' being read as the latest confirmed swing.",
        "The pending order rests until the 4-hour candle being traded ends (implied, not stated), and is placed once per swing pair; it is not placed if price already traded beyond the swing high (low).",
        "A 4-hour bias candle must lie in the same gold day as the bar traded (the day-roll candle is skipped); 4-hour bars sit on the UTC grid, not the 06:00 UK grid.",
        "Break even at 1.5 is optional ('or just hold') and is not coded; no daily cap or trade limit is stated (left to discretion): one position at a time, Limits 99.",
    ]))


# === YS-22  Nifty Technicals by AK: the last 15-minute candle's range broken, a 1-minute close back inside, a close beyond that candle (video 8ss5OdmjiTE) ===

def ys22(m, B, p, cache):
    b1, big = B[1], B[15]
    out = []
    nbig = len(big.i1)
    for q in range(nbig - 1):
        w = q + 1
        if big.day[w] != big.day[q]:
            continue
        hi, lo = float(big.h[q]), float(big.l[q])
        a, z = int(np.searchsorted(b1.i1, big.i0[w], "left")), int(np.searchsorted(b1.i1, big.i1[w], "right"))
        if z - a < 3 or float(np.max(b1.h[a:z])) <= hi and float(np.min(b1.l[a:z])) >= lo:
            continue
        zend = int(np.searchsorted(b1.day, b1.day[a], "right"))     # one past the last 1-minute bar of the day
        up_b = dn_b = False
        j = a
        while j < z:
            c = float(b1.c[j])
            inside = lo < c < hi
            if inside and up_b:                                      # short setup: mark this candle's low
                mark, hit = float(b1.l[j]), -1
            elif inside and dn_b:
                mark, hit = float(b1.h[j]), 1
            else:
                hit = 0
            if hit:
                fired = False
                for t in range(j + 1, min(j + 1 + p["wait_bars"], zend - 1)):
                    ct = float(b1.c[t])
                    if hit < 0 and ct < mark:
                        out.append(sig(b1, t, -1, float(b1.h[t]) + TICK, "YS22_SHORT"))
                        fired = True
                    elif hit > 0 and ct > mark:
                        out.append(sig(b1, t, 1, float(b1.l[t]) - TICK, "YS22_LONG"))
                        fired = True
                    if fired:
                        j = t
                        break
                if not fired:
                    j = min(j + p["wait_bars"], z - 1)
                up_b = dn_b = False
            else:
                if b1.h[j] > hi:
                    up_b = True
                if b1.l[j] < lo:
                    dn_b = True
            j += 1
    return sorted(out, key=lambda s: (s.k, s.side))


def ys22_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-22", name="Gold last 15-minute candle's range broken, a 1-minute close back inside, then a 1-minute close beyond "
    "that candle's low (high); stop at the trigger candle's far end, 1:2",
    fn=ys22, ex=ys22_x, tfs=(1, 15), limits=Limits(99, False, False), chan="CoinSwitch  and Nifty Technicals by AK",
    video="8ss5OdmjiTE", strategy=0, category="scalping", params={"rr": 2.0, "wait_bars": 3},
    assume=[
        "The title promises an RSI(10) reversal but the spoken method has no indicator ('no other indicator'); the spoken rules are coded.",
        "The range is the high and low of the last completed 15-minute candle; it is traded during the next 15-minute candle only (break and close back inside both happen in that window).",
        "A break is price trading beyond the range (a wick counts, 'a break by price'); the inside-closing candle must be a later 1-minute candle than the first break, and its close must be strictly inside the range.",
        "The trigger is a close beyond the marked low (high) within the next 3 candles after the inside-closing one (the video shows the next, the one after, the one after that); otherwise the setup expires.",
        "Entry is at the next 1-minute open after the trigger close (no waiting for a retracement; that is unspecified).",
        "The stop is stated two ways (the trigger candle's far end, or just outside the range); the trigger candle's high (low), one tick beyond, is coded as the worked example does.",
        "After a setup resolves (trade or expiry) a new break in the same window may start another; the trailing at 1:1.5 is undefined and not coded; no session filter, daily cap or limit is stated: Limits 99.",
    ]))
