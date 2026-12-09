"""YouTube 100 (gold), 6 Dec 2026 - breakout and smc strategies YB-08, YB-09, YM-10. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import PIP, T, XExits, sig
from yt_engine import Limits

RECORDS = []


def _bar_at(b, d, ny_min):
    """Index of the bar of gold day d that starts at New York minute ny_min, or -1."""
    a, z = int(b.b0[d]), int(b.b1[d])
    hit = np.flatnonzero(np.asarray(b.ny0[a:z]) == ny_min)
    return a + int(hit[0]) if len(hit) else -1


# === YB-08  The Simplified Trader: 09:30 New York 15-minute range, 5-minute close out with an overlapping fair value
#     gap, retest, engulfing close, stop at the swing, 2R (video oDLt9zh33LE, strategy 0) ===========================

def yb08(m, B, p, cache):
    br = B[15]
    b = B[5]
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(br, d, p["open_ny"])
        if q < 0:
            continue
        hi, lo = float(br.h[q]), float(br.l[q])
        a, z = int(b.b0[d]), int(b.b1[d])
        t_start = br.t0[q] + 60 * 15                      # the range candle must be complete
        nxt = a                                           # a new break candle must come after the last entry
        for k in range(a + 1, z - 2):
            if k < nxt or b.t0[k] < t_start:
                continue
            if int(b.ny0[k]) >= p["cutoff_ny"]:
                break
            side = 0
            if c[k] > hi and h[k - 1] <= hi < l[k + 1]:          # up-break; the gap (h[k-1], l[k+1]) spans the high
                side = 1
                g_far, g_near = float(h[k - 1]), float(l[k + 1])  # gap bottom, gap top
            elif c[k] < lo and l[k - 1] >= lo > h[k + 1]:
                side = -1
                g_far, g_near = float(l[k - 1]), float(h[k + 1])  # gap top, gap bottom
            if side == 0:
                continue
            for j in range(k + 3, z - 1):
                if int(b.ny0[j]) >= p["cutoff_ny"]:
                    break
                r = j - 1
                if (side > 0 and c[r] < g_far) or (side < 0 and c[r] > g_far):
                    break                                  # the gap is closed through: the idea is over
                if side > 0:
                    if c[r] < o[r] and l[r] <= g_near and c[j] > o[j] and c[j] >= o[r] and o[j] <= c[r]:
                        stop = float(np.min(l[k - 1:j + 1]))
                        if stop < c[j]:
                            out.append(sig(b, j, 1, stop, "YB08_LONG"))
                            nxt = j + 1
                        break
                else:
                    if c[r] > o[r] and h[r] >= g_near and c[j] < o[j] and c[j] <= o[r] and o[j] >= c[r]:
                        stop = float(np.max(h[k - 1:j + 1]))
                        if stop > c[j]:
                            out.append(sig(b, j, -1, stop, "YB08_SHORT"))
                            nxt = j + 1
                        break
    return sorted(out, key=lambda s: (s.k, s.side))


def yb08_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-08", name="Gold 5-minute close out of the 09:30 New York 15-minute range with an overlapping fair value gap, retest, engulfing close; stop at the swing, 2R, two losses end the day",
    fn=yb08, ex=yb08_x, tfs=(5, 15), limits=Limits(99, False, False, 2), chan="The Simplified Trader", video="oDLt9zh33LE", strategy=0,
    category="breakout",
    params={"open_ny": T(9, 30), "cutoff_ny": T(12, 0), "rr": 2.0, "max_losses": 2},
    assume=["The video is taught on NQ at the 09:30 New York open; the same clock open and the first 15-minute candle are used on gold.",
            "Breakout candle k = a 5-minute candle that closes outside the range, starts after the range candle closed, and is the middle candle of a three-candle gap (the candle before it ends inside the range and the candle after it starts beyond it) whose span contains the range edge; a plain close out without such a gap is skipped (not a signal).",
            "Retest candle = a candle of the opposite colour after the gap formed (from the third candle on) that trades back into the gap (its low at or under the gap top for longs, mirrored for shorts); the engulfing candle is the very next 5-minute candle: right colour, body covering the retest candle's body (close beyond its open, open no beyond its close).",
            "A close back through the gap's far edge before the engulfing ends the idea (the video's 'fully filled' case is not stated); a retest candle not engulfed by the next one is passed over and a later retest candle may still qualify.",
            "Entry = market order at the next open after the engulfing close (the entry-at-close wording; fill the next minute); stop = the lowest low (highest high) from the candle before the breakout to the engulfing candle ('the swing of the move', no buffer); target 2R; the partial and the small runner are not coded (size and runner exit not given).",
            "No retest time limit is stated: entries and break candles until 12:00 New York; the setup may repeat after an entry (a new break candle after the last entry); 'done after two losses' = Limits max 2 stops a day, no other cap.",
            "The top-down bias is optional in the video and not coded."]))


# === YB-09  FX Playbook: London open, high/low of the last four Asian 1-hour candles, buy/sell stop orders, stop at the
#     opposite side, 1:2 (video 3pGWeS0_MZY, strategy 0) ==========================================================

def yb09(m, B, p, cache):
    b = B[60]
    b1 = B[1]
    out = []
    buf = p["buf_pips"] * PIP
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        jl = -1
        for j in range(a, z):
            if int(b.ny0[j]) == p["london_ny"] - 60:           # the last candle before London opens
                jl = j
                break
        n = p["candles"]
        if jl < a + n - 1:
            continue
        idx = range(jl - n + 1, jl + 1)
        if any(int(b.ny0[i]) not in (p["london_ny"] - 60 * (jl - i + 1) + (1440 if p["london_ny"] - 60 * (jl - i + 1) < 0 else 0),) for i in idx):
            continue                                            # four consecutive hourly candles only
        hi = float(np.max(b.h[jl - n + 1:jl + 1]))
        lo = float(np.min(b.l[jl - n + 1:jl + 1]))
        if hi <= lo or jl + 1 >= z:
            continue
        nb = (p["expire_ny"] - int(b.ny0[jl])) // 60 - 1       # hourly candles the orders rest through
        if nb < 1:
            continue
        exp = int(b.i1[min(jl + nb, z - 1)])
        short = sig(b, jl, -1, hi + buf, "YB09_SHORT", entry_stop=lo - buf, expire_k=exp)
        out.append(sig(b, jl, 1, lo - buf, "YB09_LONG", entry_stop=hi + buf, expire_k=exp, alt=short))
    return sorted(out, key=lambda s: (s.k, s.side))


def yb09_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-09", name="Gold London open: buy/sell stop orders above/below the last four Asian 1-hour candles' range, one cancels the other, stop at the opposite side, 1:2",
    fn=yb09, ex=yb09_x, tfs=(1, 60), limits=Limits(1), chan="FX Playbook", video="3pGWeS0_MZY", strategy=0,
    category="breakout",
    params={"london_ny": T(3, 0), "candles": 4, "expire_ny": T(8, 0), "buf_pips": 2, "rr": 2.0},
    assume=["The video's London open is 7:00 on an MT4 server clock with no offset given; London is taken as 03:00 New York (the study's clock), so the four candles are the 1-hour candles starting 23:00, 00:00, 01:00 and 02:00 New York.",
            "Differs from FXP-01 (the first 15-minute candle of each session): the range here is the four Asian hourly candles before the London open, orders placed at 03:00.",
            "Buffer 'just above/below' = 2 pips ($0.20) beyond the range for the stop orders and the stops (no number given); the stop is on the opposite side of the range beyond the same buffer.",
            "An untriggered order pair is cancelled at 08:00 New York, the New York open (no expiry stated); one setup a day, one trade (Limits 1).",
            "No range filter (the video skips nothing); sizing (fixed lot) is not coded; no trailing or partials, as stated."]))


# === YM-10  RBI FOREX: gold New York open, London high/low swept after 07:00 New York, a strong 5-minute candle closes
#     back, stop beyond it, 1:3 or the London extreme (video p1t9x-o5Lhg, strategy 0) ===============================

def ym10(m, B, p, cache):
    b = B[5]
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        ny = np.asarray(b.ny0[a:z])
        sel = (ny >= p["from_ny"]) & (ny < p["to_ny"])
        if not sel.any():
            continue
        lh = float(np.max(h[a:z][sel]))
        ll = float(np.min(l[a:z][sel]))
        gap = (ny >= p["to_ny"]) & (ny < p["open_ny"])            # London close to the New York open
        if gap.any() and (np.max(h[a:z][gap]) > lh or np.min(l[a:z][gap]) < ll):
            continue                                                # an extreme was taken early: no trade today
        js = np.flatnonzero((ny >= p["open_ny"]) & (ny < p["end_ny"]))
        side = 0
        for jj in js:
            j = a + int(jj)
            if j >= z - 1:
                break
            if side == 0:
                up, dn = h[j] > lh, l[j] < ll
                if up and dn:
                    break                                           # both swept in one candle: no clean setup
                if dn:
                    side = 1
                elif up:
                    side = -1
                else:
                    continue
            # the first candle from the sweep that closes back inside is the one reclaim attempt
            if side > 0 and c[j] > ll:
                rg = h[j] - l[j]
                if c[j] > o[j] and rg > 0 and (c[j] - o[j]) >= p["body_frac"] * rg:
                    stop = float(l[j])
                    risk = c[j] - stop
                    if risk > 0:
                        tp = float(c[j]) + p["rr"] * risk
                        if lh - c[j] >= p["far_rr"] * risk:
                            tp = lh
                        out.append(sig(b, j, 1, stop, "YM10_LONG", target_px=tp))
                break
            if side < 0 and c[j] < lh:
                rg = h[j] - l[j]
                if c[j] < o[j] and rg > 0 and (o[j] - c[j]) >= p["body_frac"] * rg:
                    stop = float(h[j])
                    risk = stop - c[j]
                    if risk > 0:
                        tp = float(c[j]) - p["rr"] * risk
                        if c[j] - ll >= p["far_rr"] * risk:
                            tp = ll
                        out.append(sig(b, j, -1, stop, "YM10_SHORT", target_px=tp))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def ym10_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YM-10", name="Gold New York open: London (02:00-05:00) high/low swept after 07:00 New York, first 5-minute candle back inside with a strong body; stop beyond it, 1:3 or the London extreme at 1:5 or more",
    fn=ym10, ex=ym10_x, tfs=(5,), limits=Limits(1), chan="RBI FOREX", video="p1t9x-o5Lhg", strategy=0,
    category="smc",
    params={"from_ny": T(2, 0), "to_ny": T(5, 0), "open_ny": T(7, 0), "end_ny": T(10, 0), "rr": 3.0, "far_rr": 5.0, "body_frac": 0.6},
    assume=["The sweep clock is 07:00 New York (the stated session start, 07:00-10:00); the 09:30 open is not used; the London range is the 02:00-05:00 high/low (stated indicator session) read from 5-minute candles.",
            "'Neither extreme taken between the London close and the New York open' = no 5-minute candle from 05:00 to 07:00 trades beyond the London high or low; otherwise no trade that day (stated).",
            "The sweep is the first 5-minute candle from 07:00 whose range trades beyond a London extreme (a candle beyond both is skipped); the reclaim attempt is the first candle from the sweep candle on that closes back inside; if that candle is not strong the day is skipped ('first attempt' rule).",
            "'Strong' = a candle in the trade's direction with a body of at least 60% of its range (the video shows no number); the entry candle must start before 10:00 New York.",
            "Entry is a market order at the next open after the reclaim candle closes; stop = the reclaim candle's low (long) / high (short), no buffer; the target is a mechanical 1:3 measured from that candle's close, or the opposite London extreme when it is at least 1:5 away (the video's 1:5-1:7 example).",
            "Only the 5-minute model (the video's backtested default) is coded; the 1-minute market-structure-shift + fair-value-gap alternative is not. One trade a day (none stated); no break-even or trailing (none stated)."]))
