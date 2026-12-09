"""YouTube 100 (gold), 6 Dec 2026 - intraday and scalping strategies YI-08, YS-19 and YS-20 (YS-18, a duplicate of TQ-02, was dropped). Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the
A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _atr, _cached, _day_vwap, _last_done, sig
from yt_engine import Limits

RECORDS = []


def _utc_min(b):
    """UTC minute of the day at which each bar starts."""
    return ((np.asarray(b.t0, np.int64) // 60) % 1440)


# === YI-08  The Trading Lab: London breakout, 00:00-06:00 UTC box under $45, first 15-minute close outside it
#     07:00-10:00 UTC, stop at the box middle, 2R (video aoO3N8xHMeo, strategy 0) ====================================

def yi08(m, B, p, cache):
    b = B[15]
    h, l, c = b.h, b.l, b.c
    um = _utc_min(b)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 8:
            continue
        u = um[a:z]
        inbox = np.flatnonzero((u >= p["box_from_utc"]) & (u < p["box_to_utc"])) + a
        if len(inbox) < 20:                       # the whole 6-hour box (24 bars) must be there, not a holiday scrap
            continue
        hi, lo = float(h[inbox].max()), float(l[inbox].min())
        if hi - lo > p["max_box"] or hi <= lo:
            continue
        mid = 0.5 * (hi + lo)
        for j in range(int(inbox[-1]) + 1, z - 1):
            if not (p["from_utc"] <= um[j] < p["to_utc"]):
                continue
            if c[j] > hi:
                out.append(sig(b, j, 1, mid, "YI08_LONG"))
                break
            if c[j] < lo:
                out.append(sig(b, j, -1, mid, "YI08_SHORT"))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def yi08_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-08", name="Gold London breakout: 00:00-06:00 UTC box under $45, the first 15-minute close outside it in "
    "07:00-10:00 UTC, stop at the box middle, 2R (breakout method on 15-minute entries)",
    fn=yi08, ex=yi08_x, tfs=(15,), limits=Limits(1), chan="The Trading Lab", video="aoO3N8xHMeo", strategy=0,
    category="intraday",
    params={"box_from_utc": T(0, 0), "box_to_utc": T(6, 0), "from_utc": T(7, 0), "to_utc": T(10, 0), "max_box": 45.0,
            "rr": 2.0},
    assume=[
        "All times are UTC as the video states them (bar starts read from the bar's UTC time; no daylight saving); 00:00-06:00 UTC and 07:00-10:00 UTC lie inside one gold day (17:00 New York roll).",
        "The box is the highest high and lowest low of the 15-minute bars starting 00:00 to 05:45 UTC, known once the 05:45 bar has closed; a day with fewer than 20 of its 24 bars is skipped.",
        "'Between 07:00 and 10:00' is a 15-minute bar starting 07:00 to 09:45 UTC (it closes by 10:00); the first such close beyond the box is the only trade of the day, with no flip after it (one trade a day, as stated).",
        "A box of exactly $45 is allowed; wider than $45 skips the day. The entry is the next minute's open after the signal close (the nearest to 'enter on that close').",
        "'The end of the New York session' is the desk's 16:55 New York day end, which closes any open trade.",
        "The big-news-day skip and the 'price already far past the box' skip cannot be coded (no calendar, no number given) and are left out; sizing (1% risk) is the desk's job.",
    ]))


# === YS-19  Modern Scalping: 5-minute EMA 9/21 cross, a pullback to the VWAP and a strong candle close, stop just
#     beyond the VWAP, 1:2 with half off and break even, 15-minute EMA filter (video -8li9vWpbD8, strategy 0) =========

def ys19(m, B, p, cache):
    b, b15 = B[5], B[15]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e9 = _cached(cache, ("g100_ys19_ema", 5, p["ema_fast"]), lambda: I.ema(c, p["ema_fast"]))
    e21 = _cached(cache, ("g100_ys19_ema", 5, p["ema_slow"]), lambda: I.ema(c, p["ema_slow"]))
    c15 = np.asarray(b15.c, float)
    f15 = _cached(cache, ("g100_ys19_ema", 15, p["ema_fast"]), lambda: I.ema(c15, p["ema_fast"]))
    s15 = _cached(cache, ("g100_ys19_ema", 15, p["ema_slow"]), lambda: I.ema(c15, p["ema_slow"]))
    vw = _day_vwap(m, b, cache, 5)
    q15 = _cached(cache, ("g100_ys19_q15",), lambda: np.array([_last_done(b15, b, j) for j in range(len(c))]))
    day = np.asarray(b.day)
    out = []
    armed = 0                  # +1 / -1: a cross happened and no trade has been taken since
    touched = False
    for j in range(p["ema_slow"] + 2, len(c)):
        if day[j] != day[j - 1]:
            armed, touched = 0, False                    # the session VWAP restarts with the gold day
        if not (np.isfinite(e9[j]) and np.isfinite(e21[j]) and np.isfinite(vw[j]) and np.isfinite(vw[j - 1])):
            continue
        if e9[j] > e21[j] and e9[j - 1] <= e21[j - 1]:
            armed, touched = 1, False
        elif e9[j] < e21[j] and e9[j - 1] >= e21[j - 1]:
            armed, touched = -1, False
        if armed == 0:
            continue
        side = armed
        if (e9[j] - e21[j]) * side <= 0:
            armed, touched = 0, False
            continue
        if (l[j] <= vw[j]) if side > 0 else (h[j] >= vw[j]):
            touched = True
        if not touched:
            continue
        rg = h[j] - l[j]
        strong = rg > 0 and (c[j] - o[j]) * side > p["strong_body"] * rg and (c[j] - vw[j]) * side > 0
        if not strong or (vw[j] - vw[j - 1]) * side <= 0:
            continue
        q = int(q15[j])
        if q < 0 or not np.isfinite(f15[q]) or not np.isfinite(s15[q]) or (f15[q] - s15[q]) * side <= 0:
            continue
        stop = float(vw[j]) - side * TICK
        if (c[j] - stop) * side <= 0:
            continue
        out.append(sig(b, j, side, stop, "YS19_LONG" if side > 0 else "YS19_SHORT"))
        armed, touched = 0, False
    return sorted(out, key=lambda s: (s.k, s.side))


def ys19_x(m, B, p, cache):
    return XExits(target_r=p["rr_final"], partial_at_r=p["rr_half"])


RECORDS.append(dict(
    sid="YS-19", name="Gold 5-minute EMA 9/21 cross, a pullback to the VWAP and a strong candle close above it with the "
    "15-minute EMA 9 over 21; stop just beyond the VWAP, half off at 1:2 and the rest to break even, final 1:2.5",
    fn=ys19, ex=ys19_x, tfs=(5, 15), limits=Limits(99, False, False), chan="Modern Scalping", video="-8li9vWpbD8", strategy=0,
    category="scalping",
    params={"ema_fast": 9, "ema_slow": 21, "strong_body": 0.5, "rr_half": 2.0, "rr_final": 2.5},
    assume=[
        "The VWAP is the desk's session VWAP from the gold day's 17:00 New York start (the video gives no anchor); the cross state resets with it each gold day.",
        "A cross arms the setup; it stays armed until the EMAs cross back or one trade is taken (one trade per cross, as the video's sequence cross, pullback, entry reads); price 'returns to VWAP' = a 5-minute candle whose low (high for shorts) reaches the VWAP after the cross.",
        "'A strong candle' is a candle in the trade's direction whose body is more than half its range (0.5 is my reading; the video gives no number) and that closes beyond the VWAP; it may be the touching candle or a later one while still armed. EMA 9 must still be beyond 21 on it.",
        "'VWAP slope must agree' = the VWAP of this candle is above (below for shorts) the previous candle's; the 15-minute EMA 9 over 21 (completed 15-minute bars only) is taken as a hard filter although the video words it as advice.",
        "The stop is one tick (0.01) beyond the VWAP at the signal candle ('just beyond' has no number); entry at the next open.",
        "The video says 1:2 or even 1:2.5 and 'half at the first target': coded as half off at 2R with the stop to entry, the rest to 2.5R (both the video's numbers); the 'beginners half size' note is the desk's sizing.",
        "No session, trade limit or re-entry is stated: no daily cap, one position at a time.",
    ]))


# === YS-20  StrategyLab: 5-minute RSI divergence, then a 1-minute close beyond the EMA 50 within 45 minutes,
#     13:00-17:00 UTC, stop beyond the last 15 candles, 4R, break even after $12 (video GcwDkKRYPC0, strategy 0) =====

def ys20(m, B, p, cache):
    b5, b = B[5], B[1]
    c = np.asarray(b.c, float)
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    e50 = _cached(cache, ("g100_ys20_ema", 1, p["ema_len"]), lambda: I.ema(c, p["ema_len"]))
    bull, bear = _cached(cache, ("g100_ys20_div", p["rsi_len"], p["pivot_bars"]),
                         lambda: I.rsi_divergences(b5, p["rsi_len"], p["pivot_bars"], p["pivot_bars"]))
    um = _utc_min(b)
    t0 = np.asarray(b.t0, np.int64)
    day = np.asarray(b.day)
    nb = len(c)
    seen = set()
    out = []
    for side, divs in ((1, bull), (-1, bear)):
        for _, kb in divs:
            if kb >= len(b5.t0):
                continue
            ws = int(b5.t0[kb]) + 300                          # the confirming 5-minute bar has closed
            we = ws + p["window_min"] * 60
            j0 = int(np.searchsorted(t0, ws, "left"))
            for j in range(j0, nb):
                if t0[j] >= we:
                    break
                if day[j] != day[j0] or j < p["stop_bars"]:
                    break
                if not (p["from_utc"] <= um[j] < p["to_utc"]):
                    continue
                if not np.isfinite(e50[j]):
                    continue
                if (c[j] - e50[j]) * side > 0:
                    if (j, side) not in seen:
                        seen.add((j, side))
                        if side > 0:
                            stop = float(l[j - p["stop_bars"] + 1:j + 1].min())
                        else:
                            stop = float(h[j - p["stop_bars"] + 1:j + 1].max())
                        if (c[j] - stop) * side > 0:
                            out.append(sig(b, j, side, stop, "YS20_LONG" if side > 0 else "YS20_SHORT"))
                    break                                      # the first close beyond the EMA 50 is this setup's entry
    return sorted(out, key=lambda s: (s.k, s.side))


def ys20_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_abs=p["be_move"])


RECORDS.append(dict(
    sid="YS-20", name="Gold 5-minute RSI divergence, then a 1-minute close beyond the EMA 50 within 45 minutes, "
    "13:00-17:00 UTC; stop beyond the last 15 one-minute candles, 4R, break even after $12",
    fn=ys20, ex=ys20_x, tfs=(1, 5), limits=Limits(99, False, False), chan="StrategyLab", video="GcwDkKRYPC0", strategy=0,
    category="scalping",
    params={"rsi_len": 14, "pivot_bars": 5, "ema_len": 50, "window_min": 45, "from_utc": T(13, 0), "to_utc": T(17, 0),
            "stop_bars": 15, "rr": 4.0, "be_move": 12.0, "trail_step": 4.0},
    assume=[
        "The 'RSI divergence V7' indicator gives no RSI length or pivot rule: RSI 14 and the shared helper's confirmed regular divergence (5 bars each side for the RSI pivots, 5-60 bars between them, price higher high / lower low against RSI) are used; the signal is known 5 bars after the second pivot.",
        "The 45-minute window starts when the divergence is confirmed (the close of the 5-minute bar that confirms it) and lasts 45 minutes.",
        "Inside the window the first 1-minute close beyond the EMA 50 (above for bullish, below for bearish) is the entry, even if price is already beyond it when the window opens (a fresh crossover is not needed, as stated); entry at the next open. Each divergence gives at most one trade.",
        "Entries only on 1-minute candles starting 13:00 to 16:59 UTC (UTC as printed in the video).",
        "The stop is the lowest low (longs) or highest high (shorts) of the last 15 one-minute candles including the signal candle, with no buffer (none stated); target 4R from the fill.",
        "Break even: the stop moves to the entry once price is $12 in favour (entry price itself, no costs added).",
        "The $4 step trailing stop cannot be expressed: the engine trails in R or in a fraction of price, not in fixed dollar steps from the break-even point, and any fixed fraction would be a made-up number; it is left out, so only break even and the 4R target manage the trade (the param trail_step is recorded, not used).",
        "The video gives no trade limit per day: no daily cap, one position at a time.",
    ]))
