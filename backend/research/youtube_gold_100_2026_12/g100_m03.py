"""YouTube 100 (gold), 6 Dec 2026 - breakout strategies YB-01..YB-03. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, XExits, _bb, _cached, _in, sig
from yt_engine import Limits

RECORDS = []


# === YB-01  Trade Pro: 5-minute ADX (3,3) over 50 after being below 25, price direction, 1.5R (video EVCXasEAarQ) ===

def yb01(m, B, p, cache):
    b = B[5]
    adx = _cached(cache, ("g100_yb01_adx", 5, p["adx_len"]), lambda: I.adx(b, p["adx_len"])[0])
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        armed, trough, tv = False, -1, np.inf
        for j in range(a, z - 1):
            v = adx[j]
            if not np.isfinite(v):
                continue
            prev = adx[j - 1] if j > a else np.nan
            if armed and np.isfinite(prev) and prev <= p["hi_lvl"] < v:
                side = 1 if b.c[j] > b.o[j] else (-1 if b.c[j] < b.o[j] else 0)
                if side:
                    stop = float(b.l[trough] - 0.01) if side > 0 else float(b.h[trough] + 0.01)
                    if (b.c[j] - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "YB01_" + ("LONG" if side > 0 else "SHORT"),
                                       info={"turn": trough}))
                armed, trough, tv = False, -1, np.inf
            if v < p["lo_lvl"]:
                armed = True
                if v < tv or trough < 0:                       # the lowest ADX candle of the run below 25
                    trough, tv = j, v
            elif trough >= 0 and v >= p["lo_lvl"] and tv >= p["lo_lvl"]:
                trough, tv = -1, np.inf
    return sorted(out, key=lambda s: (s.k, s.side))


def yb01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-01", name="Gold 5-minute ADX (3,3) rising over 50 after being below 25: trade the candle's direction; stop "
    "past the ADX turning candle, 1.5R",
    fn=yb01, ex=yb01_x, tfs=(5,), limits=Limits(99, False, False), chan="Trade Pro", video="EVCXasEAarQ", strategy=0,
    category="breakout", params={"adx_len": 3, "lo_lvl": 25.0, "hi_lvl": 50.0, "rr": 1.5},
    assume=[
        "'ADX 3 and 3' is read as Wilder ADX with a DI length of 3 and an ADX smoothing of 3, on 5-minute bars.",
        "The turning candle is the candle with the lowest ADX in the run of candles below 25 (the point the ADX turns up from); the trade is armed once the ADX has been below 25 and stays armed within the gold day until it is used.",
        "The trigger is the first candle on which the ADX closes over 50 from at or below 50; the entry candle's direction is its colour (close above open: long; below: short; a doji is skipped), the order fills at the next open.",
        "The stop sits one tick beyond the turning candle's low (long) or high (short); a trade whose stop would lie on the wrong side of the entry candle's close is skipped.",
        "After a trade the setup needs the ADX below 25 again; state resets each gold day (17:00 to 17:00 New York) so a setup never carries overnight.",
        "Any time of the gold day; no session, no daily limit given, so one position at a time and no cap on trades a day.",
    ]))


# === YB-02  XAUUSD Global: Bollinger (20,2) squeeze, first close outside the band, 1.5 ATR stop, 3 ATR target
#     (video 9VFw5WRrsgs) ===

def yb02(m, B, p, cache):
    b = B[60]
    mid, up, lo = _bb(b, cache, ("g100_yb02", 60), p["bb_n"], p["bb_k"])
    atr = _cached(cache, ("g100_yb02_atr", 60, p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    width = up - lo
    n = p["squeeze_bars"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        armed = False
        for j in range(a, z - 1):
            if not (np.isfinite(width[j]) and np.isfinite(atr[j]) and j >= n - 1):
                continue
            if armed:
                side = 1 if b.c[j] > up[j] else (-1 if b.c[j] < lo[j] else 0)
                if side:
                    dist = p["stop_atr"] * float(atr[j])
                    out.append(sig(b, j, side, float(b.c[j]) - side * dist, "YB02_" + ("LONG" if side > 0 else "SHORT"),
                                   info={"stop_dist": dist}))
                    armed = False
                    continue
            w = width[j - n + 1:j + 1]
            if np.isfinite(w).all() and width[j] <= w.min():
                armed = True
    return sorted(out, key=lambda s: (s.k, s.side))


def yb02_x(m, B, p, cache):
    return XExits(target_r=p["tgt_atr"] / p["stop_atr"])


RECORDS.append(dict(
    sid="YB-02", name="Gold 1-hour Bollinger (20,2) squeeze at the narrowest of 120 hours, the first close outside a "
    "band; stop 1.5 ATR, target 3 ATR",
    fn=yb02, ex=yb02_x, tfs=(60,), limits=Limits(99, False, False), chan="XAUUSD Global", video="9VFw5WRrsgs", strategy=0,
    category="breakout", params={"bb_n": 20, "bb_k": 2.0, "atr_n": 14, "squeeze_bars": 120, "stop_atr": 1.5, "tgt_atr": 3.0},
    assume=[
        "The video gives 1-hour and 4-hour examples with no rule for choosing; the 1-hour chart is coded, because the 4-hour chart gives swing entries and every book here is intraday (the 120-hour window is 120 one-hour bars).",
        "'Narrowest' is measured on band width (upper minus lower band) at a bar's close: a squeeze bar has the lowest width of the last 120 one-hour bars, itself included (the 120 bars may span earlier days).",
        "After a squeeze bar the setup stays armed for the rest of the gold day (no time limit is stated, and no overnight holding) until the first close outside a band; that close is the entry (the order fills at the next open), long above the upper band, short below the lower.",
        "ATR is the 14-bar average true range on the entry bar; stop 1.5 ATR and target 3 ATR from the entry price (2R), measured from the actual fill.",
        "The news filter (no big news due) and the six-item sizing checklist cannot be coded without a calendar and are left out; sizing is the engine's.",
        "No daily limit or re-entry rule is stated: one trade per squeeze, one position at a time, no cap on trades a day.",
    ]))


# === YB-03  AbhishekXTrades: first 2-hour range of the day, 15-minute fake-out, 1:2, break-even at 1:1
#     (video Lrv64wYfCU8) ===

def yb03(m, B, p, cache):
    b = B[15]
    lo_t, hi_t = p["from_ny"], p["to_ny"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        rng_idx = [j for j in range(a, z) if _in(b, j, lo_t, hi_t)]
        if not rng_idx:
            continue
        r_hi, r_lo = float(max(b.h[j] for j in rng_idx)), float(min(b.l[j] for j in rng_idx))
        start = rng_idx[-1] + 1
        # up-break (a short fake-out) and down-break (a long fake-out) state: extreme since the first close outside
        ext = {-1: None, 1: None}
        for j in range(start, z - 1):
            for side in (-1, 1):
                lvl = r_hi if side < 0 else r_lo
                if ext[side] is None:
                    if (side < 0 and b.c[j] > r_hi) or (side > 0 and b.c[j] < r_lo):
                        ext[side] = float(b.h[j]) if side < 0 else float(b.l[j])
                    continue
                ext[side] = max(ext[side], float(b.h[j])) if side < 0 else min(ext[side], float(b.l[j]))
                if (side < 0 and b.c[j] < lvl) or (side > 0 and b.c[j] > lvl):
                    stop = ext[side] + p["buffer"] if side < 0 else ext[side] - p["buffer"]
                    if (b.c[j] - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "YB03_" + ("LONG" if side > 0 else "SHORT"), info={"level": lvl}))
                    ext[side] = None
    return sorted(out, key=lambda s: (s.k, s.side))


def yb03_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="YB-03", name="Gold 15-minute fake-out of the day's first 2-hour range: a close outside, then a close back inside; "
    "stop past the swing extreme, 1:2, break-even at 1:1",
    fn=yb03, ex=yb03_x, tfs=(15,), limits=Limits(3, False, False, 1), chan="AbhishekXTrades", video="Lrv64wYfCU8", strategy=0,
    category="breakout", params={"from_ny": T(17, 0), "to_ny": T(19, 0), "buffer": 0.20, "rr": 2.0, "be_r": 1.0},
    assume=[
        "The day is the gold day (17:00 to 17:00 New York); the video's 5:30 to 7:30 is a crypto day start, so the range is the first 2 hours of the gold day, 17:00 to 19:00 New York, built from the 15-minute bars (on a Sunday open that is the bars that exist).",
        "The range is used only after its last 15-minute bar closes (19:00 New York); closes inside the range before that do not count.",
        "The close outside the range and the close back inside can be any number of 15-minute bars apart within the same gold day; the first close outside starts the setup and the first later close back inside is the entry (market fill at the next open).",
        "The stop is the most extreme high (short) or low (long) reached from the first close outside up to the entry candle, plus a buffer of $0.20 (2 pips), since the video gives no buffer size and shows the extreme as the first choice.",
        "Further fake-outs in the day are allowed, to a cap of 3 trades (the video shows three in one day) and the day ends after one stop-out (the video says to close the day on that setup after a stop); a trade whose stop would lie on the wrong side of the entry close is skipped.",
        "Break-even at 1:1 moves the stop to the entry price with the target kept at 1:2, as the video lets the trade run; no time exit.",
    ]))
