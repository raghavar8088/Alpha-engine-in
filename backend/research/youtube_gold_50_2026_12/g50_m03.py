"""YouTube 50 (gold), 4 Dec 2026 - scalping / breakout / price-action strategies XS-03, XS-04, XS-05, XB-03, XP-02. Each
block codes one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the
app shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import math

import numpy as np

from g50_common import I, YI, TICK, PIP, XExits, _atr, _cached, _daily, _swings, sig
from yt_engine import Limits

RECORDS = []


def _ok_next(b, j) -> bool:
    """An order placed after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


# === XS-03  Forex Dham: four same-coloured 5-minute candles, break of the last one's extreme, stepped trail from 1:1
#     (video CCQNTpfr5Wg, strategy 0) =================================================================================

def xs03(m, B, p, cache):
    b = B[5]
    o, h, l, c = b.o, b.h, b.l, b.c
    n = p["run"]
    lo_m, hi_m = p["from_ist"], p["to_ist"]
    out = []
    green = c > o
    red = c < o
    for j in range(n - 1, len(c) - 1):
        if not _ok_next(b, j) or b.day[j - n + 1] != b.day[j]:
            continue
        nxt = int(b.ist0[j]) + int(b.tf)                      # the order rests during the next bar, which starts here
        if not (lo_m <= nxt < hi_m):
            continue
        if green[j - n + 1:j + 1].all():
            out.append(sig(b, j, 1, float(l[j]) - TICK, "XS03_LONG", entry_stop=float(h[j]), expire_k=int(b.i1[j + 1])))
        elif red[j - n + 1:j + 1].all():
            out.append(sig(b, j, -1, float(h[j]) + TICK, "XS03_SHORT", entry_stop=float(l[j]), expire_k=int(b.i1[j + 1])))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs03_x(m, B, p, cache):
    # stop to cost at 1R, then 1R behind the best price (whole-R steps: 2R -> stop 1R, 3R -> 2R ...), no fixed target
    return XExits(target_r=None, trail=("dist_r", p["step_start_r"], p["step_dist_r"]))


RECORDS.append(dict(
    sid="XS-03", name="Gold 5-minute four green (red) candles in a row, buy (sell) the break of the last candle's high "
    "(low); stop just past its other end; stop to cost at 1:1, then trailed one R behind; 12:00-22:00 IST",
    fn=xs03, ex=xs03_x, tfs=(5,), limits=Limits(99, False, False), chan="Forex Dham", video="CCQNTpfr5Wg", strategy=0,
    category="scalping",
    params={"run": 4, "from_ist": 12 * 60, "to_ist": 22 * 60, "step_start_r": 1.0, "step_dist_r": 1.0},
    assume=[
        "The 12:00-22:00 IST window is read on the IST clock (b.ist0), as the video states it; an order is placed only if the "
        "5-minute bar it rests in starts inside the window.",
        "A candle is green when its close is above its open, red when below; a doji counts as neither (the video says only the colour matters).",
        "The break order rests for the next 5-minute candle only (the video gives no expiry); it is a stop order at the last candle's extreme.",
        "'Just below (above)' the candle's other end is one tick ($0.01); a run of more than four candles also qualifies on each candle after the fourth.",
        "The video has no target and trails 'at 1:2 stop to 1:1, at 1:3 to 1:2 ...': coded as a trail one R behind the best price from 1R "
        "(stop to cost at 1R), which equals the video's steps at each whole R and runs smoothly between them (the engine has no stepped trail).",
        "The video states no trade cap or stop rule: one position at a time, no daily limit (Limits(99)); the book is flat at the gold day end.",
    ]))


# === XS-04  Trading Journal: 1-minute EMA 50/100/150 fanned, pullback through the 50 holding the 100, first candle back
#     above the 50 (video me6wp9ni614, strategy 0) ====================================================================

def xs04(m, B, p, cache):
    b = B[1]
    c, l, h = b.c, b.l, b.h
    e1 = _cached(cache, ("g50_xs04_ema", p["e1"]), lambda: I.ema(c, p["e1"]))
    e2 = _cached(cache, ("g50_xs04_ema", p["e2"]), lambda: I.ema(c, p["e2"]))
    e3 = _cached(cache, ("g50_xs04_ema", p["e3"]), lambda: I.ema(c, p["e3"]))
    sl = p["slope_bars"]
    N = len(c)
    # 5 Dec 2026, speed only: the loop reads Python lists instead of numpy scalars (the desk replays every book every
    # two minutes); the same values in the same order give the same decisions
    fin = (np.isfinite(e1) & np.isfinite(e2) & np.isfinite(e3)).tolist()
    fin3 = np.isfinite(e3).tolist()
    dayl = np.asarray(b.day).tolist()
    e1, e2, e3 = e1.tolist(), e2.tolist(), e3.tolist()
    c, l, h = c.tolist(), l.tolist(), h.tolist()
    nxt = (np.r_[np.asarray(b.day)[1:] == np.asarray(b.day)[:-1], False]).tolist()   # _ok_next(b, j)
    out = []
    for side in (1, -1):
        st = 0                                      # 0 waiting, 1 pulling back (touched the 100), 2 pulling back
        pb_ext = np.nan
        touched = False
        day = -1
        for j in range(sl + 1, N - 1):
            if dayl[j] != day:                      # a pullback does not run across the gold day roll
                day, st, touched = int(dayl[j]), 0, False
            a, bb, cc = e1[j], e2[j], e3[j]
            if not (fin[j] and fin3[j - sl]):
                continue
            trend = (a > bb > cc and a > e1[j - sl] and bb > e2[j - sl] and cc > e3[j - sl]) if side > 0 else \
                    (a < bb < cc and a < e1[j - sl] and bb < e2[j - sl] and cc < e3[j - sl])
            if not trend:
                st, touched = 0, False
                continue
            below50 = c[j] < a if side > 0 else c[j] > a            # price on the far side of the 50
            if st == 0:
                if below50:
                    st, touched = 1, False
                    pb_ext = l[j] if side > 0 else h[j]
                else:
                    continue
            else:
                pb_ext = min(pb_ext, l[j]) if side > 0 else max(pb_ext, h[j])
            # the 150 broken, even by a shadow, voids the pullback until price is back on the near side of the 50
            if (l[j] <= cc) if side > 0 else (h[j] >= cc):
                st, touched = (0 if not below50 else -1), False
                continue
            if st == -1:
                if not below50:
                    st = 0
                continue
            if (l[j] <= bb) if side > 0 else (h[j] >= bb):
                touched = True
            if (c[j] < bb) if side > 0 else (c[j] > bb):            # a close through the 100 breaks it
                st, touched = -1, False
                continue
            if not below50:                                          # the first candle back past the 50
                if touched and nxt[j]:
                    stop = float(pb_ext) - TICK if side > 0 else float(pb_ext) + TICK
                    out.append(sig(b, j, side, stop, "XS04_" + ("LONG" if side > 0 else "SHORT")))
                st, touched = 0, False
    return sorted(out, key=lambda s: (s.k, s.side))


def xs04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-04", name="Gold 1-minute EMA 50/100/150 fanned and sloped: pullback through the 50 testing the 100 (never the 150), "
    "buy (sell) the first candle back past the 50; stop just beyond the pullback, 1.5R",
    fn=xs04, ex=xs04_x, tfs=(1,), limits=Limits(99, False, False), chan="Trading Journal", video="me6wp9ni614", strategy=0,
    category="scalping", params={"e1": 50, "e2": 100, "e3": 150, "rr": 1.5, "slope_bars": 10},
    assume=[
        "EMAs are on the 1-minute close; 'all in a row, apart, sloped' is coded as EMA 50 above 100 above 150 (below for shorts), "
        "each higher (lower) than 10 bars ago; no minimum gap, since the video gives none.",
        "'Price moves below the EMA 50' is a 1-minute close below it; the pullback runs while closes stay on that side.",
        "'Tests the EMA 100 without breaking it' is a low (high) reaching the EMA 100 while no close goes beyond it; a close beyond the 100 voids the pullback.",
        "'The first candle that opens above the EMA 50' is the candle after the first close back above it (a 1-minute candle opens at the previous close).",
        "A low (high) at or beyond the EMA 150 in the pullback voids it (the video skips even a shadow through it); a voided pullback waits for price to come back to the near side of the 50.",
        "The stop is one tick beyond the lowest low (highest high) of the pullback candles, from the first close below the 50 to the entry candle ('a little bit').",
        "Both exits are stated; the first, 1.5R (the worked examples' target), is coded. No daily cap or session is stated: Limits(99), the same trend may be traded again.",
    ]))


# === XS-05  Modern Scalping: 1-minute Heikin Ashi, EMA 21 side, Supertrend (21, 2.2) colour, first strong candle after
#     an EMA 21 pullback; swing stop, 1:1 (video 7wlw14cjMTc, strategy 0) ==============================================

def xs05(m, B, p, cache):
    b = B[1]
    ha = _cached(cache, ("g50_xs05_ha",), lambda: I.HABars(b))
    ho, hh, hl, hc = ha.o, ha.h, ha.l, ha.c
    ema = _cached(cache, ("g50_xs05_ema", p["ema"]), lambda: I.ema(hc, p["ema"]))
    line, dirn = _cached(cache, ("g50_xs05_st", p["st_n"], p["st_mult"]), lambda: YI.supertrend(ha, p["st_n"], p["st_mult"]))
    sw = _swings(ha, cache, "xs05ha", p["swing_n"])
    hi_v, lo_v = sw[0], sw[2]
    N = len(hc)
    k = p["flat_bars"]
    body_min, shadow_max = p["body_min"], p["shadow_max"]
    # 5 Dec 2026, speed only: the loop reads Python lists and a precomputed finite mask instead of numpy scalars (the
    # desk replays every book every two minutes); the same values in the same order give the same decisions
    fin = np.isfinite(ema) & np.isfinite(line)
    valid = np.zeros(N, bool)
    valid[k:] = fin[k:] & fin[:N - k]                   # ema, line finite at j and at j - k
    valid = valid.tolist()
    dayl = np.asarray(b.day).tolist()
    hcl, hol, hhl, hll = hc.tolist(), ho.tolist(), hh.tolist(), hl.tolist()
    emal, linel, dirl = ema.tolist(), line.tolist(), np.asarray(dirn).tolist()
    bcl, lol, hil = b.c.tolist(), lo_v.tolist(), hi_v.tolist()
    nxt = (np.r_[np.asarray(b.day)[1:] == np.asarray(b.day)[:-1], False]).tolist()   # _ok_next(b, j)
    isfin = math.isfinite
    out = []
    for side in (1, -1):
        green = ((hc > ho) if side > 0 else (hc < ho)).tolist()
        armed = pulled = False
        day = -1
        for j in range(max(k, 2), N - 1):
            if dayl[j] != day:
                day, armed, pulled = int(dayl[j]), False, False
            if not valid[j]:
                continue
            side_ok = (hcl[j] > emal[j]) if side > 0 else (hcl[j] < emal[j])
            st_ok = dirl[j] == side
            if not st_ok:
                armed = pulled = False
                continue
            # the three layers agree with two same-coloured candles in a row: the trend stack
            if side_ok and green[j] and green[j - 1]:
                if not pulled:
                    armed = True
            if not armed:
                continue
            if not pulled:
                if (hll[j] <= emal[j]) if side > 0 else (hhl[j] >= emal[j]):
                    pulled = True
                continue
            # after the pullback: the first strong confirmation candle on the trend's side
            rg = hhl[j] - hll[j]
            if rg <= 0 or not (green[j] and side_ok):
                continue
            bd = abs(hcl[j] - hol[j])
            sh = (min(hol[j], hcl[j]) - hll[j]) if side > 0 else (hhl[j] - max(hol[j], hcl[j]))
            flat = not ((linel[j] > linel[j - k] and emal[j] > emal[j - k]) if side > 0 else
                        (linel[j] < linel[j - k] and emal[j] < emal[j - k]))
            if bd / rg < body_min or sh / rg > shadow_max or flat:
                continue
            sv = lol[j] if side > 0 else hil[j]
            if not isfin(sv) or (sv >= bcl[j] if side > 0 else sv <= bcl[j]) or not nxt[j]:
                armed = pulled = False
                continue
            stop = float(sv) - TICK if side > 0 else float(sv) + TICK
            out.append(sig(b, j, side, stop, "XS05_" + ("LONG" if side > 0 else "SHORT")))
            armed = pulled = False
    return sorted(out, key=lambda s: (s.k, s.side))


def xs05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-05", name="Gold 1-minute Heikin Ashi: price on the EMA 21 side, Supertrend (21, 2.2) and two candles agreeing, "
    "enter after the first strong candle following a pullback to the EMA 21; stop behind the last swing, 1:1",
    fn=xs05, ex=xs05_x, tfs=(1,), limits=Limits(99, False, False), chan="Modern Scalping", video="7wlw14cjMTc", strategy=0,
    category="scalping",
    params={"ema": 21, "st_n": 21, "st_mult": 2.2, "rr": 1.0, "swing_n": 2, "body_min": 0.5, "shadow_max": 0.2, "flat_bars": 5},
    assume=[
        "The chart is Heikin Ashi, so 'price' is the Heikin Ashi close; the EMA 21 and the Supertrend are computed on the Heikin Ashi candles, as drawn on that chart.",
        "The stack (price on the EMA side, Supertrend colour, two same-coloured Heikin Ashi candles in a row) arms the setup; the pullback is a Heikin Ashi candle whose low (high) reaches the EMA 21 while the Supertrend keeps its colour.",
        "The confirmation candle is the first candle after the pullback candle that is the trend's colour, closes on the EMA's trend side, has a body of at least 50% of its range and a shadow on the entry side of at most 20% of its range ('strong body, small shadow').",
        "'Flat' is coded as the Supertrend line and the EMA 21 not moving in the trade's direction over the last 5 bars; such a candle is no entry.",
        "The stop is one tick beyond the last confirmed 2-bar swing low (high) of the Heikin Ashi candles, which clears a Heikin Ashi shadow; the optional support/resistance and Fibonacci extras are not used.",
        "Targets 1:1 and 1:1.5 are stated with no default and the walkthrough's 1.2 is unclear: the first, 1:1, is coded. No session or daily cap: Limits(99); the setup must re-form (a new stack) before another entry.",
    ]))


# === XB-03  Trading Steady: previous day's high / low stop orders, stop 10% and target 25% of the day's range
#     (video aHbP0lXLZOs, strategy 0) =================================================================================

def xb03(m, B, p, cache):
    b = B[1]
    D = _daily(m, cache)
    out = []
    for d in range(1, len(D.c)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 5:
            continue
        hi, lo = float(D.h[d - 1]), float(D.l[d - 1])
        rg = hi - lo
        if not rg > 0:
            continue
        j = a
        last = int(b.i1[z - 1])
        sd, td = p["stop_frac"] * rg, p["tgt_frac"] * rg
        lg = sig(b, j, 1, hi - sd, "XB03_LONG", entry_stop=hi, expire_k=last, target_px=hi + td,
                 info={"stop_dist": sd})
        sh = sig(b, j, -1, lo + sd, "XB03_SHORT", entry_stop=lo, expire_k=last, target_px=lo - td,
                 info={"stop_dist": sd})
        lg.alt = sh
        out.append(lg)
    return sorted(out, key=lambda s: (s.k, s.side))


def xb03_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XB-03", name="Gold previous day's high / low stop orders at the new day's start (one cancels the other); stop 10% "
    "and target 25% of the previous day's range from the entry",
    fn=xb03, ex=xb03_x, tfs=(1,), limits=Limits(1), chan="Trading Steady", video="aHbP0lXLZOs", strategy=0,
    category="breakout", params={"stop_frac": 0.10, "tgt_frac": 0.25},
    assume=[
        "The day is the gold day (17:00 to 17:00 New York); the orders are placed as it opens, from its first minute, as the video places them when the day closes.",
        "The range is the previous gold day's high minus low; the stop is 10% of it from the actual entry fill and the target 25% of it from the entry level (2.5 to 1 as drawn).",
        "The video's cutoff time is not stated: an unfilled order lives to the gold day's end (the book is flat by 16:55 New York); one trade a day, the other order cancelled when one fills.",
        "The presenter's other tests (0.15/0.3, 0.1/0.3) and a trailing stop are not used; the first drawn setting, 0.1 / 0.25, is coded. The 1% risk is the video's test sizing, not a rule.",
    ]))


# === XP-02  SamTeeTrades: a long run on one side of the 50 EMA, a break through it, a change of structure, the retest of
#     the broken swing (video B-IOU3IiU2A, strategy 0) =================================================================

def xp02(m, B, p, cache):
    b = B[5]
    o, h, l, c = b.o, b.h, b.l, b.c
    ema = _cached(cache, ("g50_xp02_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    sw = _swings(b, cache, "xp02", p["swing_n"])
    hi_v, lo_v = sw[0], sw[2]
    N = len(c)
    need = p["min_run"]
    out = []
    # run[j]: consecutive closes before bar j on the far side of the EMA (above: +, below: -)
    run_up = np.zeros(N + 1, np.int64)
    run_dn = np.zeros(N + 1, np.int64)
    for j in range(N):
        if np.isfinite(ema[j]):
            run_up[j + 1] = run_up[j] + 1 if c[j] > ema[j] else 0
            run_dn[j + 1] = run_dn[j] + 1 if c[j] < ema[j] else 0
    for side in (-1, 1):                     # side -1: a sell after a run above the EMA; +1: a buy after a run below
        st = 0                               # 0 waiting, 1 broke the EMA, 2 structure changed
        lvl = ext = anchor = np.nan
        for j in range(1, N - 1):
            if not np.isfinite(ema[j]):
                continue
            cross = (c[j] < ema[j]) if side < 0 else (c[j] > ema[j])
            back = (c[j] > ema[j]) if side < 0 else (c[j] < ema[j])
            if st == 0:
                prior = run_up[j] if side < 0 else run_dn[j]
                if cross and prior >= need and np.isfinite(lo_v[j] if side < 0 else hi_v[j]) \
                        and np.isfinite(hi_v[j] if side < 0 else lo_v[j]):
                    st = 1
                    lvl = float(lo_v[j] if side < 0 else hi_v[j])        # the last swing point: the structure to be broken
                    anchor = float(hi_v[j] if side < 0 else lo_v[j])     # the last swing beyond it (the higher high / lower low)
                    ext = float(l[j] if side < 0 else h[j])
                continue
            if back:                                                      # price is back across the EMA: no setup
                st = 0
                continue
            if (side < 0 and c[j] > anchor) or (side > 0 and c[j] < anchor):
                st = 0
                continue
            ext = min(ext, l[j]) if side < 0 else max(ext, h[j])
            if st == 1:
                if (side < 0 and c[j] < lvl) or (side > 0 and c[j] > lvl):   # the lower low (higher high): structure changed
                    st = 2
                continue
            # st == 2: the retest of the broken structure point, rejected at it
            touched = (h[j] >= lvl and c[j] < lvl) if side < 0 else (l[j] <= lvl and c[j] > lvl)
            if touched and _ok_next(b, j):
                stop = anchor + TICK if side < 0 else anchor - TICK
                tgt = ext
                if (side < 0 and stop > c[j] and tgt < c[j]) or (side > 0 and stop < c[j] and tgt > c[j]):
                    out.append(sig(b, j, side, stop, "XP02_" + ("SHORT" if side < 0 else "LONG"), target_px=float(tgt)))
                st = 0
    return sorted(out, key=lambda s: (s.k, s.side))


def xp02_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XP-02", name="Gold 5-minute long run on one side of the 50 EMA, break through it, change of structure, then the "
    "retest of the broken swing; stop past the last structure, target the extreme the break made",
    fn=xp02, ex=xp02_x, tfs=(5,), limits=Limits(99, False, False), chan="SamTeeTrades", video="B-IOU3IiU2A", strategy=0,
    category="price_action", params={"ema": 50, "swing_n": 2, "min_run": 24},
    assume=[
        "Swing points are 2-bar fractals of the 5-minute chart (the video marks them by eye), used only once confirmed.",
        "'Traded on one side of the EMA for a long time' is at least 24 consecutive 5-minute closes (two hours) on that side just before the break; such a run is also what rules out chop.",
        "The break is the first close through the EMA after that run; the structure point is the last confirmed swing low (swing high for buys) at that moment, and the change of structure is a close beyond it (the lower low); price closing back across the EMA, or beyond the last swing high (low) of the run, cancels the setup.",
        "The retest is a candle whose high (low) reaches the broken structure point and closes back beyond it (a clean rejection; the video allows an area, so the touch is not required to be exact); the trade is a market order at the next open.",
        "Of the two stops, the first stated is coded: one tick beyond the last swing high (low) of the run, i.e. the last bit of structure (the safer one); the EMA stop is not used.",
        "'The next set of decent lows (highs)' is read as the video's 'first barrier': the lowest low (highest high) the break made since it began, as a fixed target; no stated risk-to-reward, and a trade whose target is on the wrong side of the entry is skipped. No daily cap: Limits(99).",
    ]))
