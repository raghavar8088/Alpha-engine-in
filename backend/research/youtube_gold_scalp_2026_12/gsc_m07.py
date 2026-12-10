"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 2 - strategies GS33-1..GS35-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit.

The three videos (Forex Strategy Explorer) read public open-source TradingView indicators. Each one is ported below from
its published Pine source, statement by statement where the script keeps state, with Pine's semantics: x[1] is that
variable's value on the previous bar and every call site of a function keeps its own history (a call inside an `if`
block advances only on the bars where the block runs); nz() and na decide the first bars; stdev is the population
deviation; rsi and atr smooth with Wilder's RMA; ema and rma start from the SMA of their first n values. Every
indicator runs on the continuous bar series of its timeframe (across gold days), as on a TradingView chart."""
from __future__ import annotations

import math

import numpy as np

from g50_common import XExits, _cached, _swings, sig
from yt_engine import Limits

RECORDS = []

NAN = float("nan")


# --- Pine built-ins (TradingView's reference definitions) -------------------------------------------------------------

def _next_ok(b) -> np.ndarray:
    """Per bar: an order after bar j has a next bar on the same gold day."""
    day = np.asarray(b.day)
    return np.r_[day[1:] == day[:-1], False]


def _win(x, n):
    return np.lib.stride_tricks.sliding_window_view(np.asarray(x, float), n)


def _sma(x, n: int) -> np.ndarray:
    """sma(x, n): na until n values (and while any value in the window is na)."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = _win(x, n).mean(axis=1)
    return out


def _stdev(x, n: int) -> np.ndarray:
    """stdev(x, n): the population deviation (divide by n), as Pine."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = _win(x, n).std(axis=1)
    return out


def _highest(x, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = _win(x, n).max(axis=1)
    return out


def _lowest(x, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = _win(x, n).min(axis=1)
    return out


def _wma(x, n: int) -> np.ndarray:
    """wma(x, n): weights n (newest) down to 1 (oldest) over the sum n(n+1)/2; na while the window holds an na."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, np.arange(n, 0, -1, dtype=float), "valid") / (n * (n + 1) / 2.0)
    return out


def _seeded(x, n: int, alpha: float) -> np.ndarray:
    """Pine's ema / rma: na(sum[1]) ? sma(x, n) : alpha * x + (1 - alpha) * sum[1]. x is finite after its leading na's."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    fin = np.flatnonzero(np.isfinite(x))
    if not len(fin):
        return out
    f = int(fin[0])
    if f + n > len(x):
        return out
    s = float(x[f:f + n].mean())
    vals = [s]
    for v in x[f + n:].tolist():
        s = alpha * v + (1.0 - alpha) * s
        vals.append(s)
    out[f + n - 1:] = vals
    return out


def _ema(x, n: int) -> np.ndarray:
    return _seeded(x, n, 2.0 / (n + 1))


def _rma(x, n: int) -> np.ndarray:
    return _seeded(x, n, 1.0 / n)


def _rsi(c, n: int) -> np.ndarray:
    """rsi(c, n): u = max(c - c[1], 0), d = max(c[1] - c, 0) (na on bar 0), Wilder RMA of each;
    d == 0 -> 100, u == 0 -> 0, else 100 - 100 / (1 + u / d)."""
    c = np.asarray(c, float)
    ch = np.r_[np.nan, np.diff(c)]
    up = _rma(np.maximum(ch, 0.0), n)
    dn = _rma(np.maximum(-ch, 0.0), n)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(dn == 0, 100.0, np.where(up == 0, 0.0, 100.0 - 100.0 / (1.0 + up / dn)))
    return np.where(np.isfinite(up) & np.isfinite(dn), r, np.nan)


def _true_range(h, l, c) -> np.ndarray:
    """tr: na(high[1]) ? high - low : max(high - low, |high - close[1]|, |low - close[1]|)."""
    h, l, c = (np.asarray(a, float) for a in (h, l, c))
    pc = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        tr = np.maximum(np.maximum(h - l, np.abs(h - pc)), np.abs(l - pc))
    return np.where(np.isfinite(pc), tr, h - l)


def _shift_to(x, k: int) -> np.ndarray:
    """Per bar p: x[p + k] (na outside the series)."""
    N = len(x)
    out = np.full(N, np.nan)
    if k >= 0:
        if k < N:
            out[:N - k] = x[k:]
    elif -k < N:
        out[-k:] = x[:N + k]
    return out


# === GS33-1  Forex Strategy Explorer: 15-minute Hull Suite (200) side, Step-MA Filtered Stochastic (50) bar colour flip;
#     stop at the most recent swing, 1:1.5 (list row 33, video DS5b-kaaC3I, strategy 0) ================================
#
# Ported from "Hull Suite by InSilico" (InSilico, https://www.tradingview.com/script/hg92pFwS-Hull-Suite/) and
# "Step-MA Filtered Stochastic [Loxx]" (loxx, https://www.tradingview.com/script/kVxhJsex-Step-MA-Filtered-Stochastic-Loxx/).

def _hma(x, n: int) -> np.ndarray:
    """Hull Suite's HMA(src, len) = wma(2 * wma(src, len / 2) - wma(src, len), round(sqrt(len)))."""
    half = n // 2                                   # v4 integer division; 200 / 2 = 100 either way
    root = int(math.floor(math.sqrt(n) + 0.5))      # Pine round(): ties up; round(sqrt(200)) = 14
    return _wma(2.0 * _wma(x, half) - _wma(x, n), root)


def _stoch(c, h, l, n: int) -> np.ndarray:
    """ta.stoch(close, high, low, n) = 100 * (close - lowest(low, n)) / (highest(high, n) - lowest(low, n))."""
    hh, ll = _highest(h, n), _lowest(l, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        k = 100.0 * (np.asarray(c, float) - ll) / (hh - ll)
    return np.where(hh > ll, k, np.nan)            # a zero range divides by zero: na


def _stepma(x, sense: float, size: float, step_multi: float) -> np.ndarray:
    """Loxx's _stepma(sense, size, stepMulti, x, x, x), one call site: its own trend / smax / smin history."""
    sensitivity = sense if sense != 0 else 0.000001
    step_size = size if size != 0 else 0.000001
    sizea = sensitivity * step_size
    out = []
    trend1 = smax1 = smin1 = NAN                    # trend[1], smax[1], smin[1] (na before bar 0)
    for v in np.asarray(x, float).tolist():
        smax = v + 2.0 * sizea * step_multi
        smin = v - 2.0 * sizea * step_multi
        trend = trend1 if trend1 == trend1 else 0.0                 # nz(trend[1])
        pmax = smax1 if smax1 == smax1 else 0.0                     # nz(smax[1])
        pmin = smin1 if smin1 == smin1 else 0.0                     # nz(smin[1])
        if v > pmax:
            trend = 1.0
        if v < pmin:
            trend = -1.0
        o = 0.0
        if trend == 1.0:
            if smin < pmin:
                smin = pmin
            o = smin + sizea * step_multi
        if trend == -1.0:
            if smax > pmax:
                smax = pmax
            o = smax - sizea * step_multi
        out.append(o)
        trend1, smax1, smin1 = trend, smax, smin
    return np.asarray(out, float)


def _gs33_ind(b, p, cache):
    def calc():
        hull = _hma(b.c, int(p["hull_len"]))
        prev2 = _shift_to(hull, -2)                                  # HULL[2]
        fin = np.isfinite(hull) & np.isfinite(prev2)
        with np.errstate(invalid="ignore"):
            up = hull > prev2
        hdir = np.where(fin, np.where(up, 1, -1), 0).astype(np.int8)  # green (#00ff00) / red (#ff0000); 0 = na
        step = _stepma(_stoch(b.c, b.h, b.l, int(p["stoch_period"])), p["step_sens"], p["step_size"], p["step_mult"])
        with np.errstate(invalid="ignore"):
            col = np.where(step > 50.0, 1, np.where(step < 50.0, -1, 0)).astype(np.int8)  # 'Middle Crosses' state
        return hdir, col
    key = ("gsc_gs33_1_ind", 15, p["hull_len"], p["stoch_period"], p["step_sens"], p["step_size"], p["step_mult"])
    return _cached(cache, key, calc)


def gs33_1(m, B, p, cache):
    b = B[15]
    N = len(b.c)
    if N < 3:
        return []
    hdir, col = _gs33_ind(b, p, cache)
    sw = _swings(b, cache, "gsc_m07_m15", int(p["swing_n"]))
    c = np.asarray(b.c, float)
    prev = np.r_[0, col[:-1]]
    nxt = _next_ok(b)
    out = []
    for side in (1, -1):
        lvl = sw[2] if side > 0 else sw[0]                  # the last confirmed swing low (high)
        with np.errstate(invalid="ignore"):
            beyond = (lvl < c) if side > 0 else (lvl > c)
        ok = (col == side) & (prev == -side) & (hdir == side) & nxt & np.isfinite(lvl) & beyond
        for j in np.flatnonzero(ok):
            j = int(j)
            out.append(sig(b, j, side, float(lvl[j]), "GS33_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs33_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS33-1", name="Gold 15-minute Hull Suite (200) green (red) and the Step-MA Filtered Stochastic (50) bar colour "
    "turning red to green (green to red), in after that close; stop at the most recent swing low (high), 1:1.5",
    fn=gs33_1, ex=gs33_1_x, tfs=(15,), limits=Limits(99, False, False), chan="Forex Strategy Explorer",
    video="DS5b-kaaC3I", strategy=0, category="intraday",
    params={"hull_len": 200, "stoch_period": 50, "rr": 1.5, "step_sens": 4.0, "step_size": 5.0, "step_mult": 0.5,
            "swing_n": 2},
    assume=[
        "Hull Suite is InSilico's published script at the script's defaults except the video's length 200 (source close, "
        "'Hma' variation, length multiplier 1, no higher timeframe): HULL = WMA(2 x WMA(close, 100) - WMA(close, 200), 14) "
        "(200 / 2 = 100 exactly, round(sqrt 200) = 14), on the continuous 15-minute chart. Green = HULL above its value "
        "two bars earlier (the script's own colour rule), red otherwise; no signal while either value is still na.",
        "Step-MA Filtered Stochastic [Loxx] at the script's defaults except the video's 'period' 50, read as the script's "
        "main 'Period' input (the stochastic length; the video does not say which input, and that is the neutral "
        "reading): %K (50) of close, high and low through the script's step filter (sensitivity 4, step size 5, step "
        "multiplier 0.5), ported line by line. The default signal type 'Middle Crosses' colours the bars: green while the "
        "stepped line is above 50, red below it, grey exactly at 50. The %D line (3) does not colour bars under that "
        "signal type, so it is not used; the long / short markers the video switches off are not used either.",
        "'The candle changes from red to green' = a bar coloured green whose previous bar was red (a grey bar between "
        "them does not count; the stepped line lands exactly on 50 practically never). The Hull Suite must be green on "
        "that same bar (the reading's code note). Sells mirror it: green to red with the Hull Suite red.",
        "Entry at the next 15-minute bar's open once the colour-change bar has closed ('after the candlestick has "
        "closed'); a change on the gold day's last bar is not traded.",
        "'The most recent low' = the most recent confirmed swing low, a 2-bar fractal (lower than the two bars on each "
        "side) known two bars after it, on the 15-minute chart; the stop sits at that low with no buffer (the video says "
        "'at'). If that low is not below the signal close (price already broke it) there is no trade, as the video gives "
        "no other low. Sells use the most recent swing high.",
        "Target 1.5 x the risk measured from the fill; no breakeven, trailing or other management (none is stated).",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a colour "
        "change while a trade is open is skipped.",
    ]))


# === GS34-1  Forex Strategy Explorer: 5-minute MA Ribbon (100/200) side, RSI Swing (8, 80/20) higher low (lower high),
#     a Williams fractal arrow on a bullish (bearish) close; stop at the fractal, half at 1.5R, rest at 2R
#     (list row 34, video cpL3gekciMg, strategy 0) ===================================================================
#
# Ported from "MA Ribbon R5.2 by JustUncleL" (JustUncleL, https://www.tradingview.com/script/ALNQAw4D-MA-Ribbon-R2-by-JustUncleL/),
# "RSI Swing Indicator" (BalintDavid, published as MrDinasty, https://www.tradingview.com/script/uHew29m1-RSI-Swing-Indicator-v2/)
# - both open-source in TradingView's public library - and TradingView's built-in
# "Williams Fractals" (periods 2).

def _tv_fractals(h, l, n: int):
    """TradingView's built-in Williams Fractals (periods n): (up, down) flags at the pivot bar, plotted n bars back once
    the n-th bar after it closes. Up: the n bars after are strictly lower; before it, either the n bars strictly lower
    or up to 4 bars right before it equal or lower followed by n strictly lower ones (the built-in's tie rule).
    Down mirrored. Up = the green arrow above the bar, down = the red arrow below it."""
    h = np.asarray(h, float)
    l = np.asarray(l, float)
    N = len(h)
    with np.errstate(invalid="ignore"):
        up_after = np.ones(N, bool)
        dn_after = np.ones(N, bool)
        for i in range(1, n + 1):
            up_after &= _shift_to(h, i) < h
            dn_after &= _shift_to(l, i) > l
        up_before = np.zeros(N, bool)
        dn_before = np.zeros(N, bool)
        for k in range(0, 5):
            ok_u = np.ones(N, bool)
            ok_d = np.ones(N, bool)
            for i in range(1, k + 1):
                ok_u &= _shift_to(h, -i) <= h
                ok_d &= _shift_to(l, -i) >= l
            for i in range(1, n + 1):
                ok_u &= _shift_to(h, -(k + i)) < h
                ok_d &= _shift_to(l, -(k + i)) > l
            up_before |= ok_u
            dn_before |= ok_d
    return up_after & up_before, dn_after & dn_before


def _rsi_swing(h, l, c, n: int, ob: float, os_: float):
    """BalintDavid's RSI Swing Indicator run bar by bar. Per bar, the state after that bar: laststate (0 / 1 overbought /
    2 oversold); the newest low label (first bar, current bar, price, text +1 'HL' / -1 'LL') and high label (+1 'HH' /
    -1 'LH'), exactly as drawn at that bar - a label keeps moving to new extremes until the opposite RSI extreme, so a
    later bar may show it elsewhere (repaint); each bar's record is what the chart showed then."""
    r = _rsi(c, n).tolist()
    H = np.asarray(h, float).tolist()
    L = np.asarray(l, float).tolist()
    N = len(H)
    st = np.zeros(N, np.int8)
    lo_c0 = np.full(N, -1, np.int64)
    lo_x = np.full(N, -1, np.int64)
    lo_y = np.full(N, np.nan)
    lo_t = np.zeros(N, np.int8)
    hi_c0 = np.full(N, -1, np.int64)
    hi_x = np.full(N, -1, np.int64)
    hi_y = np.full(N, np.nan)
    hi_t = np.zeros(N, np.int8)
    if not N:
        return st, lo_c0, lo_x, lo_y, lo_t, hi_c0, hi_x, hi_y, hi_t
    laststate = 0
    hh = L[0]                                       # var hh = low
    ll = H[0]                                       # var ll = high
    lab_lo = None                                   # [first bar, x, y, text]; None = na label
    lab_hi = None
    last_hh = 0.0                                   # var last_actual_label_hh_price = 0.0
    last_ll = 0.0
    for j in range(N):
        rv, hj, lj = r[j], H[j], L[j]
        is_ob = rv >= ob                            # na -> false
        is_os = rv <= os_
        if laststate == 2 and is_ob:                # oversold straight to overbought: a new high label
            hh = hj
            lab_hi = [j, j, NAN, 1 if last_hh < hj else -1]
            last_ll = lab_lo[2] if lab_lo is not None else NAN
        if laststate == 1 and is_os:                # overbought straight to oversold: a new low label
            ll = lj
            lab_lo = [j, j, NAN, 1 if last_ll < lj else -1]
            last_hh = lab_hi[2] if lab_hi is not None else NAN
        if is_ob:
            if hj >= hh:
                hh = hj
                if lab_hi is not None:
                    lab_hi[1:] = [j, hj, 1 if last_hh < hj else -1]
            laststate = 1
        if is_os:
            if lj <= ll:
                ll = lj
                if lab_lo is not None:
                    lab_lo[1:] = [j, lj, 1 if last_ll < lj else -1]
            laststate = 2
        if laststate == 1 and is_ob:
            if hh <= hj:
                hh = hj
                if lab_hi is not None:
                    lab_hi[1:] = [j, hj, 1 if last_hh < hj else -1]
        if laststate == 2 and is_os:
            if lj <= ll:
                ll = lj
                if lab_lo is not None:
                    lab_lo[1:] = [j, lj, 1 if last_ll < lj else -1]
        if laststate == 1:
            if hh <= hj:
                hh = hj
                if lab_hi is not None:
                    lab_hi[1:] = [j, hj, 1 if last_hh < hj else -1]
        if laststate == 2:
            if ll >= lj:
                ll = lj
                if lab_lo is not None:
                    lab_lo[1:] = [j, lj, 1 if last_ll < lj else -1]
        st[j] = laststate
        if lab_lo is not None:
            lo_c0[j], lo_x[j], lo_y[j], lo_t[j] = lab_lo
        if lab_hi is not None:
            hi_c0[j], hi_x[j], hi_y[j], hi_t[j] = lab_hi
    return st, lo_c0, lo_x, lo_y, lo_t, hi_c0, hi_x, hi_y, hi_t


def _gs34_ind(b, p, cache):
    def calc():
        fast = _ema(b.c, int(p["fast_ema"]))
        slow = _ema(b.c, int(p["slow_ema"]))
        fin = np.isfinite(fast) & np.isfinite(slow)
        with np.errstate(invalid="ignore"):
            rib = np.where(fin, np.where(fast > slow, 1, -1), 0).astype(np.int8)   # fill: fastMA > slowMA ? green : red
        sw = _rsi_swing(b.h, b.l, b.c, int(p["rsi_n"]), p["rsi_ob"], p["rsi_os"])
        up, dn = _tv_fractals(b.h, b.l, int(p["fractal_n"]))
        return rib, sw, up, dn
    key = ("gsc_gs34_1_ind", 5, p["fast_ema"], p["slow_ema"], p["rsi_n"], p["rsi_ob"], p["rsi_os"], p["fractal_n"])
    return _cached(cache, key, calc)


def gs34_1(m, B, p, cache):
    b = B[5]
    N = len(b.c)
    n = int(p["fractal_n"])
    if N <= n:
        return []
    rib, sw, up, dn = _gs34_ind(b, p, cache)
    st, _, lo_x, _, lo_t, _, hi_x, _, hi_t = sw
    o = np.asarray(b.o, float)
    c = np.asarray(b.c, float)
    h = np.asarray(b.h, float)
    l = np.asarray(b.l, float)
    nxt = _next_ok(b)
    out = []
    for side, flags in ((1, dn), (-1, up)):
        for q in np.flatnonzero(flags[:N - n]):
            q = int(q)
            j = q + n                                   # the arrow appears when this bar closes
            if not nxt[j] or rib[j] != side:
                continue
            if side > 0:                                # the newest label is a low label reading HL, sitting on the fractal
                ok = st[j] == 2 and lo_t[j] == 1 and lo_x[j] == q and c[j] > o[j]
                stop = float(l[q])
            else:
                ok = st[j] == 1 and hi_t[j] == -1 and hi_x[j] == q and c[j] < o[j]
                stop = float(h[q])
            if ok and (c[j] - stop) * side > 0:
                out.append(sig(b, j, side, stop, "GS34_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs34_1_x(m, B, p, cache):
    return XExits(target_r=p["tp2_r"], partial_at_r=p["tp1_r"], partial_be=False)


RECORDS.append(dict(
    sid="GS34-1", name="Gold 5-minute MA Ribbon (EMA 100/200) green (red), RSI Swing (8, 80/20) higher low (lower high), "
    "then a red (green) Williams fractal arrow on a bullish (bearish) close; stop at the fractal, half at 1.5R, rest at 2R",
    fn=gs34_1, ex=gs34_1_x, tfs=(5,), limits=Limits(99, False, False), chan="Forex Strategy Explorer",
    video="cpL3gekciMg", strategy=0, category="scalping",
    params={"fast_ema": 100, "slow_ema": 200, "rsi_n": 8, "rsi_ob": 80, "rsi_os": 20, "fractal_n": 2,
            "tp1_r": 1.5, "tp2_r": 2.0},
    assume=[
        "MA Ribbon is JustUncleL's published script (release R5.2, the saved source) with the video's fast length 100 and "
        "slow length 200; the MA types are not said, so the script's defaults stay: EMA and EMA, of close, medium MA "
        "off (length 1), no anchor timeframe. The ribbon is green while the fast EMA is above the slow EMA (the script's "
        "fill colour) and red otherwise; the EMAs start like TradingView's (the SMA of their first n bars) on the "
        "continuous 5-minute chart.",
        "RSI Swing Indicator is BalintDavid's published script (the video's 'Mr. Dynasty' upload) with RSI (Wilder) 8 of "
        "close, overbought 80 (RSI 80 or more) and oversold 20 (20 or less), ported statement by statement.",
        "Its labels repaint, so the code reads them causally, exactly as the script draws them after each 5-minute "
        "close using bars 0..j only: a low label is created on the first oversold bar after an overbought spell and "
        "reads HL when that bar's low is above the price where the previous low label ended, else LL; until the next "
        "overbought reading it moves to every new equal-or-lower low and its text is re-checked each time (an HL can "
        "turn into an LL, never back). 'The RSI Swing shows a higher low' = at the bar the trade is decided, the newest "
        "label is the low label and it reads HL as it stands at that bar. Sells mirror it with the high label reading "
        "LH. 'A higher low or a buy signal' is read as this one HL condition: the script draws no separate buy or sell "
        "signal (its labels HH / LH / HL / LL and swing lines are all it plots).",
        "Williams fractals are TradingView's built-in (periods 2): a low fractal's low is below the two lows after it and "
        "below the two before it (the built-in lets up to four equal-or-higher lows sit right before it); its red arrow "
        "is drawn under the pivot but appears only when the second bar after it closes, and that is the bar the code "
        "reads. Highs (green arrows) mirrored.",
        "Sequence: the fractal is the higher low itself (the indicator marks 'higher low points used as entries' and the "
        "stop goes at 'the lower fractal'): a red arrow appears at a close and, as the labels stand at that close, the "
        "newest label is the low label, it reads HL and it sits on the arrow's bar (that bar's low is the lowest since "
        "the label appeared); the candle that closes as the arrow appears must be bullish (close above open: 'the "
        "candlestick formed'); the ribbon must be green at that close. If that candle is not bullish this arrow gives "
        "no trade; if price later makes a lower low the label moves there and a new arrow under it can qualify while "
        "the label still reads HL. No bar limit beyond that: the HL is usable while it is the newest label (until RSI "
        "reaches 80). Sells mirror it (a green arrow over the LH label's high, a bearish close, a red ribbon).",
        "Entry at the next 5-minute bar's open; the stop at the fractal's tip (its low for buys, high for sells) with no "
        "buffer (the video says 'at the tip').",
        "TP1 1:1.5 and TP2 1:2 with the split not stated: the engine books half, so half at 1.5R and the rest at 2R; the "
        "stop stays at the fractal after TP1, since no breakeven or other move is stated. The '1:5' said once is the "
        "caption slip for the 1:1.5 stated twice before (the reading).",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a setup "
        "while a trade is open is skipped.",
    ]))


# === GS35-1  Forex Strategy Explorer: 15-minute Williams %R (144) back out of the -95 (-5) zone, then a Follow Line
#     red-to-blue (blue-to-red) flip on a bullish (bearish) close; stop at the latest swing, 1:1.5
#     (list row 35, video -ymNtsmhdPo, strategy 0) ===================================================================
#
# Ported from TradingView's built-in "Williams Percent Range" and "Follow Line Indicator" (Dreadblitz, open-source,
# https://www.tradingview.com/script/29iYBNku-Follow-Line-Indicator/).

def _wpr(h, l, c, n: int) -> np.ndarray:
    """Williams %R (n) of close: 100 * (close - highest(high, n)) / (highest(high, n) - lowest(low, n)); 0 top, -100 bottom."""
    hh, ll = _highest(h, n), _lowest(l, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = 100.0 * (np.asarray(c, float) - hh) / (hh - ll)
    return np.where(hh > ll, r, np.nan)


def _follow_line(h, l, c, bb_n: int, bb_dev: float, atr_filter: bool, atr_n: int):
    """Dreadblitz's Follow Line, statement by statement: (TrendLine, iTrend) per bar; iTrend 1 = blue, -1 = red, na
    before the first move. The two atr(ATRperiod) calls sit inside `if` blocks, so each call site keeps its own RMA
    history, advanced only on the bars where its block runs (BBSignal 1 or -1); true range uses the previous bar's close."""
    h = np.asarray(h, float)
    l = np.asarray(l, float)
    c = np.asarray(c, float)
    basis, sd = _sma(c, bb_n), _stdev(c, bb_n)
    upper = (basis + sd * bb_dev).tolist()
    lower = (basis - sd * bb_dev).tolist()
    tr = _true_range(h, l, c).tolist()
    H, L, C = h.tolist(), l.tolist(), c.tolist()
    alpha = 1.0 / atr_n
    site = {1: [[], NAN], -1: [[], NAN]}            # per call site: the values its sma seed has seen, its rma

    def atr_call(k, v):
        seen, s = site[k]
        if s != s:                                  # na(sum[1]) ? sma(tr, n) : ...
            seen.append(v)
            if len(seen) > atr_n:
                seen.pop(0)
            s = sum(seen) / atr_n if len(seen) == atr_n else NAN
        else:
            s = alpha * v + (1.0 - alpha) * s
        site[k][1] = s
        return s

    N = len(C)
    line = [NAN] * N
    trend = [NAN] * N
    tl1 = it1 = NAN                                 # TrendLine[1], iTrend[1]
    for j in range(N):
        cj = C[j]
        bbs = 1 if cj > upper[j] else (-1 if cj < lower[j] else 0)      # na bands -> 0
        if bbs == 1:
            tl = (L[j] - atr_call(1, tr[j])) if atr_filter else L[j]
            if tl < tl1:
                tl = tl1
        elif bbs == -1:
            tl = (H[j] + atr_call(-1, tr[j])) if atr_filter else H[j]
            if tl > tl1:
                tl = tl1
        else:
            tl = tl1
        it = it1
        if tl > tl1:
            it = 1.0
        if tl < tl1:
            it = -1.0
        line[j], trend[j] = tl, it
        tl1, it1 = tl, it
    return np.asarray(line, float), np.asarray(trend, float)


FL_ATR_FILTER = True                                # the script's default 'ATR Filter' on (the video keeps the defaults)


def _gs35_ind(b, p, cache):
    def calc():
        wr = _wpr(b.h, b.l, b.c, int(p["wr_n"]))
        line, trend = _follow_line(b.h, b.l, b.c, int(p["bb_n"]), p["bb_dev"], FL_ATR_FILTER, int(p["atr_n"]))
        return wr, line, trend
    key = ("gsc_gs35_1_ind", 15, p["wr_n"], p["bb_n"], p["bb_dev"], p["atr_n"])
    return _cached(cache, key, calc)


def gs35_1(m, B, p, cache):
    b = B[15]
    N = len(b.c)
    if N < 2:
        return []
    wr, _, trend = _gs35_ind(b, p, cache)
    sw = _swings(b, cache, "gsc_m07_m15", int(p["swing_n"]))
    hv, lv = sw[0].tolist(), sw[2].tolist()
    o, c = np.asarray(b.o, float).tolist(), np.asarray(b.c, float).tolist()
    w_ = wr.tolist()
    it = trend.tolist()
    nxt = _next_ok(b).tolist()
    top, bot = p["wr_upper"], p["wr_lower"]
    in_top = in_bot = False                       # %R inside the zone above -5 (below -95), not yet back out
    arm_s = arm_b = False                         # out of the zone, waiting for the Follow Line's flip
    out = []
    for j in range(N):
        w = w_[j]
        if in_top and w < top:                    # back down out of the upper zone: the sell setup starts
            in_top, arm_s = False, True
        if in_bot and w > bot:                    # back up out of the lower zone: the buy setup starts
            in_bot, arm_b = False, True
        if w > top:                               # a close inside a zone ends every waiting setup
            in_top, arm_s, arm_b = True, False, False
        if w < bot:
            in_bot, arm_s, arm_b = True, False, False
        if j == 0:
            continue
        flip_dn = it[j - 1] == 1.0 and it[j] == -1.0      # blue to red (the script's sell marker)
        flip_up = it[j - 1] == -1.0 and it[j] == 1.0      # red to blue
        if arm_s and flip_dn:
            arm_s = False                         # the first flip after the exit is the only trigger
            st = hv[j]
            if c[j] < o[j] and nxt[j] and st == st and st > c[j]:
                out.append(sig(b, j, -1, float(st), "GS35_SHORT"))
        if arm_b and flip_up:
            arm_b = False
            st = lv[j]
            if c[j] > o[j] and nxt[j] and st == st and st < c[j]:
                out.append(sig(b, j, 1, float(st), "GS35_LONG"))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs35_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS35-1", name="Gold 15-minute Williams %R (144) back out of the -95 (-5) zone, then a Follow Line flip red to "
    "blue (blue to red) on a bullish (bearish) close; stop at the latest swing low (high), 1:1.5",
    fn=gs35_1, ex=gs35_1_x, tfs=(15,), limits=Limits(99, False, False), chan="Forex Strategy Explorer",
    video="-ymNtsmhdPo", strategy=0, category="intraday",
    params={"wr_n": 144, "wr_upper": -5.0, "wr_lower": -95.0, "bb_n": 21, "bb_dev": 1.0, "atr_n": 5, "rr": 1.5,
            "swing_n": 2},
    assume=[
        "Coded on the 15-minute chart, the one shown; the 5- and 1-minute charts are offered with the same settings and "
        "are not separate books.",
        "Williams %R is TradingView's built-in with the video's length 144 of close: 100 x (close - highest high) / "
        "(highest high - lowest low) over 144 bars, on the continuous 15-minute chart; bands at the video's -5 and -95.",
        "'Fully entered and exited the upper band area' = a 15-minute close with %R above -5, then the first later close "
        "with %R back below -5 (a close exactly on -5 is neither); the lower band mirrored (below -95, then back above).",
        "Window (not stated): after the exit the setup waits, with no bar limit, for the first Follow Line change from "
        "blue to red (red to blue for buys), on the exit bar itself or later; it ends without a trade if %R closes "
        "inside either zone again first (a new visit to the same zone starts a new setup at its own exit, the opposite "
        "zone is the other side's setup). Only the first flip in the window counts, so one flip per zone visit.",
        "Follow Line is Dreadblitz's published script at its defaults, ported statement by statement: Bollinger (21, "
        "deviation 1, population deviation) of close; a close above the upper band sets the line to low - ATR (5), never "
        "lower than before; below the lower band to high + ATR (5), never higher than before; otherwise it holds; blue "
        "while its last move was up, red while down. As TradingView runs it, each of the two atr(5) calls inside an if "
        "block keeps its own Wilder average, advanced only on the bars where that block runs (Pine's rule for calls in "
        "local blocks); true range uses the previous bar's close.",
        "The flip bar must close in the trade's colour (bearish, close below open, for a sell; bullish for a buy), per "
        "the reading's code note; entry at the next 15-minute bar's open; a flip on the gold day's last bar is not traded.",
        "'The latest swing high (low)' = the most recent confirmed swing high (low), a 2-bar fractal known two bars after "
        "it on the 15-minute chart; the stop sits at it with no buffer (the video says 'at'). If it is not beyond the "
        "signal close there is no trade (the setup is spent by its flip).",
        "Target 1.5 x the risk measured from the fill; no breakeven, trailing or other management (none is stated).",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a setup "
        "while a trade is open is skipped.",
    ]))
