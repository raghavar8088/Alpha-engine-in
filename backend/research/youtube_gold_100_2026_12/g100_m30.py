"""YouTube 100 (gold), 7 Dec 2026 - intraday strategies YI-26, YI-27, YI-28. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from g50_common import I, YI, TICK, T, XExits, sig, _cached
from yt_engine import Limits

RECORDS = []


def _st_signals(b, line, dirn, side_stop_off, tag, htf_ok=None):
    """Signals on every Supertrend flip of bars b (the flip is known at the bar's close); the stop is the line at the
    flip bar, moved `side_stop_off` away from the price (0 or one tick). htf_ok(j) -> +1/-1/0 colour filter."""
    day = np.asarray(b.day, np.int64)
    out = []
    n = len(line)
    for j in range(1, n - 1):
        if not (np.isfinite(line[j]) and np.isfinite(line[j - 1])) or dirn[j] == dirn[j - 1]:
            continue
        if day[j + 1] != day[j]:
            continue
        side = int(dirn[j])
        if htf_ok is not None and htf_ok(j) != side:
            continue
        stop = float(line[j]) - side * side_stop_off
        out.append(sig(b, j, side, stop, tag + ("_LONG" if side > 0 else "_SHORT")))
    return out


def _st_levels(line, dirn, off):
    """Per-bar trailing levels: the line (moved off away from price) for longs while the line is below (up colour),
    for shorts while it is above; NaN otherwise."""
    up = np.isfinite(line) & (dirn > 0)
    dn = np.isfinite(line) & (dirn < 0)
    lo = np.where(up, line - off, np.nan)
    hi = np.where(dn, line + off, np.nan)
    return lo, hi


# === YI-26  Tested Pips: Supertrend (10, 3) flip on closed 1-hour candles, next open, stop one tick beyond the line
#     trailing with it, reverse on the opposite flip, no target (video 3tnv_lsvDq4, strategy 0) ===========================

def yi26(m, B, p, cache):
    b = B[p["tf_min"]]
    line, dirn = _cached(cache, ("g100_yi26_st", p["tf_min"], p["st_n"], p["st_mult"]),
                         lambda: YI.supertrend(b, p["st_n"], p["st_mult"]))
    out = _st_signals(b, line, dirn, p["stop_ticks"] * p["tick"], "YI26")
    return sorted(out, key=lambda s: (s.k, s.side))


def yi26_x(m, B, p, cache):
    b = B[p["tf_min"]]
    line, dirn = _cached(cache, ("g100_yi26_st", p["tf_min"], p["st_n"], p["st_mult"]),
                         lambda: YI.supertrend(b, p["st_n"], p["st_mult"]))
    lo, hi = _st_levels(line, dirn, p["stop_ticks"] * p["tick"])
    xl = np.isfinite(line) & (dirn < 0)
    xs = np.isfinite(line) & (dirn > 0)
    return XExits(target_r=None, trail=("level", b, lo, hi), xbars=b, xlong=xl, xshort=xs)


RECORDS.append(dict(
    sid="YI-26", name="Gold 1-hour Supertrend (10, 3) flip, market entry at the next open, stop one tick beyond the line "
    "trailing with it, reversal on the opposite flip, no target",
    fn=yi26, ex=yi26_x, tfs=(60,), limits=Limits(99, False, False), chan="Tested Pips", video="3tnv_lsvDq4", strategy=0,
    category="intraday",
    params={"tf_min": 60, "st_n": 10, "st_mult": 3.0, "stop_ticks": 1, "tick": TICK},
    assume=[
        "The 1-hour chart is used because the video's best gold result came from it (the 4-hour chart was also tested); both directions are traded, no filter and no target, as the video's coded version.",
        "Gold's pip size is not stated and the study never converts pips, so 'one pip beyond the line' is coded as one package tick (0.01 US dollars, the smallest step 'beyond'): the stop sits one tick below the line for a long and one tick above it for a short.",
        "The stop is the line at the flip candle at entry and then follows the line at each completed 1-hour candle (it only ever moves in the trade's favour); an opposite flip closes the trade at the next open, and the new trade in the other direction opens at that same open.",
        "The Supertrend is TradingView's (ATR 10 smoothed with Wilder's RMA, multiplier 3) on the closed 1-hour candles, which the package builds inside each gold day (bars cut at the 17:00 New York day roll); the book is flat by 16:55 New York as always, so a trade is never held over the roll.",
        "No daily cap is stated: any number of trades a day, one position at a time.",
        "It differs from DTR-02 (Supertrend (10, 3) plus a 200 EMA filter on the 15-minute chart), XI-04 (TradeIQ: 15-minute Supertrend (20, 5) agreeing, swing stop, 1:1.5), RU-05 and YI-27 (30-minute flip filtered by the 4-hour Supertrend colour): this one is the plain 1-hour Supertrend (10, 3) flip-and-reverse with the line trailed as the stop and no target or filter.",
    ]))


# === YI-27  Trading Nerd: 30-minute Supertrend flip in the direction of the 4-hour Supertrend colour, the 30-minute
#     line is the trailing stop, no target (video Yl5WCVMllC4, strategy 0) ===========================================

def _h4_ohlc(b, p, cache):
    """4-hour bars built from the 30-minute bars, aligned to the 18:00 New York start of the gold session; returns
    (bars namespace, last 30-minute bar index of each 4-hour bar)."""
    def calc():
        ny0 = np.asarray(b.ny0, np.int64)
        slot = ((ny0 - p["h4_anchor_ny"]) % 1440) // 240
        key = np.asarray(b.day, np.int64) * 8 + slot
        n = len(key)
        st = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        en = np.r_[st[1:], n] - 1
        o = np.asarray(b.o, float)[st]
        c = np.asarray(b.c, float)[en]
        h = np.maximum.reduceat(np.asarray(b.h, float), st)
        l = np.minimum.reduceat(np.asarray(b.l, float), st)
        return SimpleNamespace(o=o, h=h, l=l, c=c), en
    return _cached(cache, ("g100_yi27_h4", p["h4_anchor_ny"]), calc)


def yi27(m, B, p, cache):
    b = B[p["tf_min"]]
    line, dirn = _cached(cache, ("g100_yi27_st", p["tf_min"], p["st_n"], p["st_mult"]),
                         lambda: YI.supertrend(b, p["st_n"], p["st_mult"]))
    h4, en = _h4_ohlc(b, p, cache)
    l4, d4 = _cached(cache, ("g100_yi27_st4", p["h4_anchor_ny"], p["st_n_htf"], p["st_mult_htf"]),
                     lambda: YI.supertrend(h4, p["st_n_htf"], p["st_mult_htf"]))
    # last 4-hour bar completed by the close of 30-minute bar j
    comp = np.searchsorted(en, np.arange(len(line)), "right") - 1

    def htf(j):
        q = int(comp[j])
        return int(d4[q]) if q >= 0 and np.isfinite(l4[q]) else 0

    out = _st_signals(b, line, dirn, 0.0, "YI27", htf_ok=htf)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi27_x(m, B, p, cache):
    b = B[p["tf_min"]]
    line, dirn = _cached(cache, ("g100_yi27_st", p["tf_min"], p["st_n"], p["st_mult"]),
                         lambda: YI.supertrend(b, p["st_n"], p["st_mult"]))
    lo, hi = _st_levels(line, dirn, 0.0)
    return XExits(target_r=None, trail=("level", b, lo, hi))


RECORDS.append(dict(
    sid="YI-27", name="Gold 30-minute Supertrend flip in the direction of the 4-hour Supertrend colour, market entry at "
    "the next open, the 30-minute line as initial and trailing stop, no target",
    fn=yi27, ex=yi27_x, tfs=(30,), limits=Limits(99, False, False), chan="Trading Nerd", video="Yl5WCVMllC4", strategy=0,
    category="intraday",
    params={"tf_min": 30, "st_n": 10, "st_mult": 3.0, "st_n_htf": 10, "st_mult_htf": 3.0, "h4_anchor_ny": T(18, 0)},
    assume=[
        "The Supertrend period and multiplier are not stated for either timeframe: TradingView's default (ATR 10, multiplier 3) is used for both the 30-minute and the 4-hour line.",
        "The 4-hour colour is read on the last completed 4-hour bar (never the forming one); 4-hour bars are built from the 30-minute bars aligned to the 18:00 New York start of the gold session (18:00, 22:00, 02:00, 06:00, 10:00, 14:00 New York), the 17:00-18:00 hour and the 14:00-17:00 hours being partial bars cut by the gold day roll.",
        "A long is taken when the 30-minute line flips up (closed candle) while the 4-hour Supertrend is up (green), a short when it flips down while the 4-hour is down (red); a flip against the 4-hour colour is skipped, and entering on the 4-hour flip itself is not done; the order is a market order at the next open.",
        "The video gives no initial stop: the 30-minute Supertrend line at the flip candle is the initial stop, and it then trails with the line at each completed 30-minute candle (only ever in the trade's favour); no target and no other exit, and the optional ADX filter and optional take profit are not used (no value given).",
        "No daily cap or session filter is stated: any number of trades a day, one position at a time; the book is flat by 16:55 New York as always.",
        "It differs from YI-26 (plain 1-hour Supertrend flip-and-reverse, no higher-timeframe filter), DTR-02 (15-minute Supertrend (10, 3) plus a 200 EMA) and XI-04 (15-minute Supertrend (20, 5) agreeing, swing stop, 1:1.5 target): this one needs the 4-hour Supertrend colour to agree with a 30-minute flip and trails the 30-minute line with no target.",
    ]))


# === YI-28  The Golden Toad: 15-minute EMA 20/50 pullback with a 1-hour EMA 50 filter, trigger candle closing beyond
#     the 20 EMA and the previous candle, stop beyond the pullback + $0.50 (max $15), 2R, 13:00-01:00 Jakarta =========

def yi28(m, B, p, cache):
    b, b60 = B[15], B[60]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day, np.int64)
    n = len(c)
    e20 = _cached(cache, ("g100_yi28_e", 15, p["ema_fast"]), lambda: I.ema(c, p["ema_fast"]))
    e50 = _cached(cache, ("g100_yi28_e", 15, p["ema_slow"]), lambda: I.ema(c, p["ema_slow"]))
    c60 = np.asarray(b60.c, float)
    h50 = _cached(cache, ("g100_yi28_e", 60, p["ema_htf"]), lambda: I.ema(c60, p["ema_htf"]))
    q = np.searchsorted(np.asarray(b60.i1), np.asarray(b.i1), "right") - 1      # last 1-hour bar completed by 15-min bar j
    utc = (np.asarray(b.t0, np.int64) // 60) % 1440
    out = []
    warm = max(p["ema_slow"], p["ema_htf"]) + 2
    for side in (1, -1):
        armed = False
        cleared = False
        ext = np.nan
        touch_j = -1
        cur_day = -1
        for j in range(warm, n - 1):
            if day[j] != cur_day:
                cur_day, armed, cleared = int(day[j]), False, False
            qq = int(q[j])
            if qq < warm or not (np.isfinite(e20[j]) and np.isfinite(e50[j]) and np.isfinite(e50[j - 1])):
                armed = False
                continue
            # trend filters (flipped for buys)
            h_ok = (c60[qq] < h50[qq] and h50[qq] < h50[qq - 1]) if side < 0 else (c60[qq] > h50[qq] and h50[qq] > h50[qq - 1])
            t_ok = (e20[j] < e50[j] and e50[j] < e50[j - 1]) if side < 0 else (e20[j] > e50[j] and e50[j] > e50[j - 1])
            if not (h_ok and t_ok):
                armed = False
                continue
            beyond50 = c[j] > e50[j] if side < 0 else c[j] < e50[j]
            if beyond50:
                armed = False                                  # the pullback closed beyond the 50: too deep, setup over
                continue
            touched = (h[j] >= e20[j]) if side < 0 else (l[j] <= e20[j])
            if armed and j > touch_j:
                trig = (c[j] < o[j] and c[j] < e20[j] and c[j] < l[j - 1]) if side < 0 else \
                       (c[j] > o[j] and c[j] > e20[j] and c[j] > h[j - 1])
                if trig and day[j + 1] == day[j] and p["from_utc"] <= utc[j] < p["to_utc"]:
                    if side < 0:
                        ext = max(ext, float(h[j]))
                        stop = ext + p["buffer"]
                        dist = stop - float(c[j])
                    else:
                        ext = min(ext, float(l[j]))
                        stop = ext - p["buffer"]
                        dist = float(c[j]) - stop
                    armed = False
                    if dist <= p["max_stop"]:
                        out.append(sig(b, j, side, float(stop), "YI28_" + ("LONG" if side > 0 else "SHORT")))
                    continue
                if trig:
                    armed = False                              # a trigger outside the window is not taken, the setup is used up
                    continue
            if touched:
                if armed and not cleared:
                    ext = max(ext, float(h[j])) if side < 0 else min(ext, float(l[j]))   # the same pullback goes on
                else:
                    armed, touch_j = True, j                   # a new pullback starts
                    ext = float(h[j]) if side < 0 else float(l[j])
                cleared = False
            elif armed:
                cleared = True                                 # price left the 20 EMA again; the next touch is a new pullback
                ext = max(ext, float(h[j])) if side < 0 else min(ext, float(l[j]))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi28_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-28", name="Gold 15-minute EMA 20/50 pullback with a 1-hour falling/rising EMA 50 filter, bearish/bullish "
    "candle closing beyond the 20 EMA and the previous candle, stop beyond the pullback + $0.50 (skip over $15), 2R, "
    "13:00-01:00 Jakarta",
    fn=yi28, ex=yi28_x, tfs=(15, 60), limits=Limits(99, False, False), chan="The Golden Toad", video="JgR2R5cpLLI",
    strategy=0, category="intraday",
    params={"ema_fast": 20, "ema_slow": 50, "ema_htf": 50, "buffer": 0.50, "max_stop": 15.0, "rr": 2.0,
            "from_utc": T(6, 0), "to_utc": T(18, 0)},
    assume=[
        "EMAs are on closing prices (the source is not stated); the 1-hour EMA 50 is read on the last completed 1-hour candle, and 'price' on the 1-hour chart is that candle's close.",
        "'Falling' (a rising line for buys) means the EMA 50 is below (above) its own previous completed value: the 15-minute 50 against the previous 15-minute bar, the 1-hour 50 against the previous completed 1-hour bar.",
        "'Touches the 20 EMA' is read as the wick: a candle's high reaches the 20 EMA (its low for buys); a candle closing above the 50 EMA (below, for buys) ends the setup, and so does either trend filter failing or the day ending.",
        "The trigger is the first candle after the touching candle that is bearish (bullish for buys), closes below (above) the 20 EMA and closes below the low (above the high) of the candle just before it, entered at the next open; 'the next few candles' is not numbered, so the wait is bounded structurally and not by a bar count: the setup lasts until it triggers, a candle closes beyond the 50 EMA, a filter fails, the day ends, or a new pullback starts (a touch after price had left the 20 EMA again resets the setup and its pullback high).",
        "The pullback high (low for buys) is the highest high (lowest low) from the touching candle through the trigger candle, including the candles between them and the trigger itself; the stop is $0.50 above it (below for buys), a fixed price, and the setup is skipped when the stop is more than $15 from the trigger candle's close (the intended entry 'at the close'); the target is 2R from the actual fill.",
        "The trading window 1 pm to 1 am Jakarta (UTC+7, no daylight saving) is 06:00-18:00 UTC and gates the trigger candle's start time; a trigger outside the window ends the setup without a trade.",
        "No daily cap is stated: any number of trades a day, one position at a time, no trailing or breakeven; the book is flat by 16:55 New York as always.",
        "It differs from XS-17 (a 15-minute pullback to an EMA with a 1-hour EMA filter on different EMAs and trigger), XI-14 (1-hour Heikin Ashi EMA 20/50 band) and TLB-01: this one is the plain 15-minute EMA 20/50 trend pullback with a bearish/bullish close beyond the 20 EMA and the previous candle as trigger, a pullback-plus-$0.50 stop and a 2R target.",
    ]))
