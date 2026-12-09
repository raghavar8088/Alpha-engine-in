"""YouTube 100 (gold), 7 Dec 2026 - intraday strategies YI-22..YI-24. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, YI, XExits, _cached, _swings, bull_engulf, bear_engulf, sig
from yt_engine import Limits

RECORDS = []


def _emit(b, flags, side, stop_of, setup, out):
    """One signal per flagged bar that has a next row in its gold day (the order fills at the next open)."""
    for j in np.flatnonzero(flags):
        j = int(j)
        if j + 1 >= int(b.b1[int(b.day[j])]):
            continue
        st = stop_of(j)
        if not np.isfinite(st):
            continue
        if (side > 0 and st >= b.c[j]) or (side < 0 and st <= b.c[j]):
            continue                                   # the swing is on the wrong side of the close: no valid stop
        out.append(sig(b, j, side, float(st), setup))


# === YI-22  TradeIQ: 1-hour EMA 5/8/13 cross into a stacked order, Parabolic SAR agreeing, swing stop, 3R
#     (video nJaVYBGk9HA, strategy 0) =================================================================================

def yi22(m, B, p, cache):
    b = B[60]
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    e1 = _cached(cache, ("g100_yi22_ema", 60, p["ema1"]), lambda: I.ema(c, p["ema1"]))
    e2 = _cached(cache, ("g100_yi22_ema", 60, p["ema2"]), lambda: I.ema(c, p["ema2"]))
    e3 = _cached(cache, ("g100_yi22_ema", 60, p["ema3"]), lambda: I.ema(c, p["ema3"]))
    sar, trend = _cached(cache, ("g100_yi22_sar", 60, p["sar_step"], p["sar_cap"]),
                         lambda: I.psar(b, p["sar_step"], p["sar_cap"]))
    sw = _swings(b, cache, "g100_yi22", p["swing_n"])
    with np.errstate(invalid="ignore"):
        up_st = (e1 > e2) & (e2 > e3)
        dn_st = (e1 < e2) & (e2 < e3)
        up = up_st & ~np.r_[False, up_st[:-1]] & (trend == 1) & (sar < l)
        dn = dn_st & ~np.r_[False, dn_st[:-1]] & (trend == -1) & (sar > h)
    out = []
    _emit(b, up, 1, lambda j: sw[2][j], "YI22_LONG", out)
    _emit(b, dn, -1, lambda j: sw[0][j], "YI22_SHORT", out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi22_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-22", name="Gold 1-hour EMA 5/8/13 cross into a stacked order with the Parabolic SAR agreeing, stop at "
    "the recent swing, 3R (short mirrored)",
    fn=yi22, ex=yi22_x, tfs=(60,), limits=Limits(99, False, False), chan="TradeIQ", video="nJaVYBGk9HA", strategy=0,
    category="intraday", params={"ema1": 5, "ema2": 8, "ema3": 13, "sar_step": 0.02, "sar_cap": 0.2, "swing_n": 2,
                                 "rr": 3.0},
    assume=[
        "The EMAs are of the 1-hour closes (the source is not stated). 'Crossing into a stacked order' is read as the first bar on which EMA 5 > EMA 8 > EMA 13 holds after a bar on which it did not (the mirror for shorts); the three crosses need not happen on one bar (the video does not say they must), the signal fires on the bar that completes the order.",
        "The Parabolic SAR settings are not stated: TradingView's default (start 0.02, increment 0.02, maximum 0.2) is used; 'agreeing' is the SAR in its up-trend with the dot under the signal bar's low (long), or in its down-trend with the dot above the bar's high (short), at the signal bar.",
        "The stop is 'slightly' beyond the recent swing but the buffer has no number, so the stop is at the swing itself: the last confirmed 2-bar fractal low (long) or high (short) at the signal bar; a signal whose swing is not beyond the close is skipped. The entry is a market order at the next open after the trigger candle's close (the video enters at the close); the target is 3 x the stop distance.",
        "The video gives no trade limit: one position at a time, no daily cap, any hour of the gold day.",
        "Not XI-02 (HowToTrade 30-minute 5/8/13: the 5 crosses the 8, then a close beyond all three, swing stop, 1:2) nor TradeIQ's own TIQ-01 / XI-04 (Supertrend triggers): this is the 1-hour first bar of the full 5/8/13 order with the Parabolic SAR agreeing, and a 3R target.",
    ]))


# === YI-23  TradeIQ: 1-hour EMA 20/50/100 pullback to the 50, engulfing, StochRSI break of 20/80, swing stop, 1.5R
#     (video nJaVYBGk9HA, strategy 1) =================================================================================

def yi23(m, B, p, cache):
    b = B[60]
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    e1 = _cached(cache, ("g100_yi23_ema", 60, p["ema1"]), lambda: I.ema(c, p["ema1"]))
    e2 = _cached(cache, ("g100_yi23_ema", 60, p["ema2"]), lambda: I.ema(c, p["ema2"]))
    e3 = _cached(cache, ("g100_yi23_ema", 60, p["ema3"]), lambda: I.ema(c, p["ema3"]))
    K, _D = _cached(cache, ("g100_yi23_srsi", 60, p["rsi_n"], p["st_n"], p["k"], p["d"]),
                    lambda: YI.stoch_rsi(c, p["rsi_n"], p["st_n"], p["k"], p["d"]))
    sw = _swings(b, cache, "g100_yi23", p["swing_n"])
    be = _cached(cache, ("g100_yi23_bull", 60), lambda: np.array([bool(bull_engulf(b, j)) for j in range(len(c))]))
    se = _cached(cache, ("g100_yi23_bear", 60), lambda: np.array([bool(bear_engulf(b, j)) for j in range(len(c))]))
    Kp = np.r_[np.nan, K[:-1]]
    ep = lambda x: np.r_[np.nan, x[:-1]]   # noqa: E731
    with np.errstate(invalid="ignore"):
        up_st = (e1 > e2) & (e2 > e3)
        dn_st = (e1 < e2) & (e2 < e3)
        # the previous (counter) candle touched the EMA 50 and closed on the trend side of the EMA 100
        up = (up_st & be & (Kp <= p["lo"]) & (K > p["lo"]) & (ep(l) <= ep(e2)) & (ep(c) > ep(e3)) & (c > e3))
        dn = (dn_st & se & (Kp >= p["hi"]) & (K < p["hi"]) & (ep(h) >= ep(e2)) & (ep(c) < ep(e3)) & (c < e3))
    out = []
    _emit(b, up, 1, lambda j: sw[2][j], "YI23_LONG", out)
    _emit(b, dn, -1, lambda j: sw[0][j], "YI23_SHORT", out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi23_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-23", name="Gold 1-hour EMA 20/50/100 stack, a pullback candle touching the EMA 50, then a bullish engulfing "
    "as the Stochastic RSI breaks above 20, stop at the recent swing low, 1.5R (short mirrored, break below 80)",
    fn=yi23, ex=yi23_x, tfs=(60,), limits=Limits(99, False, False), chan="TradeIQ", video="nJaVYBGk9HA", strategy=1,
    category="intraday", params={"ema1": 20, "ema2": 50, "ema3": 100, "lo": 20, "hi": 80, "rsi_n": 14, "st_n": 14,
                                 "k": 3, "d": 3, "swing_n": 2, "rr": 1.5},
    assume=[
        "The Stochastic RSI settings are not stated: TradingView's defaults (RSI length 14, Stochastic length 14, K smoothing 3, D smoothing 3) are used; the %K line is the one that must break the 20 (80) level.",
        "'Touching the EMA 50' is the previous candle's range reaching the EMA 50 (its low at or below the EMA 50 for a long, its high at or above it for a short); the video's 'bearish candle that touches' is not tested for colour beyond the engulfing candle itself, which by definition follows a candle of the opposite colour.",
        "The engulfing candle and the Stochastic RSI break are on the same candle (the video says 'at the same time'): the signal bar is a bullish engulfing (green candle whose body covers the previous red candle's body) on which %K closes above 20 after closing at or below 20 on the bar before (mirror: bearish engulfing, %K closes below 80 after being at or above it). The StochRSI having been oversold during the pullback is what the previous bar at or below 20 shows; no longer look-back is coded.",
        "The EMA stack (20 above 50 above 100, mirrored for shorts) is tested at the signal bar. The video's 'price beyond the EMA 100 makes the signal invalid' is coded as the pullback candle and the signal bar both closing on the trend side of the EMA 100.",
        "The stop is the last confirmed 2-bar fractal swing low (high for shorts) at the signal bar, no buffer (none is stated; a signal whose swing is not beyond the close is skipped); the entry is a market order at the next open after the signal candle's close; the target is 1.5 x the stop distance.",
        "The video gives no trade limit: one position at a time, no daily cap, any hour of the gold day.",
        "The same video and creator as YI-22 but a clearly separate method (EMA 20/50/100 pullback, engulfing and StochRSI trigger), so it is its own strategy.",
        "Not YS-29 (EMA 20/50/100 + CCI), TLB-01 (1-minute 20/50/100 + fractal) or TL-04 (EMA 200 + RSI 50 + engulfing): this is the 1-hour pullback to the EMA 50 with an engulfing candle and a Stochastic RSI break of 20/80.",
    ]))


# === YI-24  Quantum Algo: 15-minute Ichimoku 9/26/52 five-check signal, stop beyond the Kijun, 2R
#     (video aTftplAdX8k, strategy 0) =================================================================================

def yi24(m, B, p, cache):
    b = B[15]
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    tk, kj, ca, cb = _cached(cache, ("g100_yi24_ich", 15, p["tenkan"], p["kijun"], p["span_b"], p["disp"]),
                             lambda: I.ichimoku(h, l, c, p["tenkan"], p["kijun"], p["span_b"], p["disp"]))
    # the cloud projected ahead from this bar (the spans computed now, plotted disp bars later)
    fa = (tk + kj) / 2
    fb = (I.highest(h, p["span_b"]) + I.lowest(l, p["span_b"])) / 2
    atr = _cached(cache, ("g100_yi24_atr", 15, p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    old = np.r_[np.full(p["disp"], np.nan), c[:-p["disp"]]]
    tp, kp = np.r_[np.nan, tk[:-1]], np.r_[np.nan, kj[:-1]]
    top, bot = np.maximum(ca, cb), np.minimum(ca, cb)
    with np.errstate(invalid="ignore"):
        up = ((c > top) & (ca > cb) & (tk > kj) & (tp <= kp) & (c > old) & (fa > fb))
        dn = ((c < bot) & (ca < cb) & (tk < kj) & (tp >= kp) & (c < old) & (fa < fb))
    out = []
    _emit(b, up, 1, lambda j: kj[j] - p["atr_x"] * atr[j], "YI24_LONG", out)
    _emit(b, dn, -1, lambda j: kj[j] + p["atr_x"] * atr[j], "YI24_SHORT", out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi24_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-24", name="Gold 15-minute Ichimoku 9/26/52 five-check signal (price beyond a same-colour cloud, Tenkan "
    "crossing the Kijun, Chikou clear of the price 26 bars ago, cloud ahead the same colour), stop half an ATR beyond "
    "the Kijun, 2R (short mirrored)",
    fn=yi24, ex=yi24_x, tfs=(15,), limits=Limits(99, False, False), chan="Quantum Algo", video="aTftplAdX8k", strategy=0,
    category="intraday", params={"tenkan": 9, "kijun": 26, "span_b": 52, "disp": 26, "atr_n": 14, "atr_x": 0.5,
                                 "rr": 2.0},
    assume=[
        "The five checks are read at the signal bar's close: (1) the close above the cloud's top (below its bottom), (2) the cloud under price is green, Span A above Span B (red for shorts), as plotted at that bar, (3) the Tenkan crosses above (below) the Kijun on that bar (it was at or below it on the bar before), (4) the Chikou above (below) the price 26 bars ago, taken as the bar's close against the close 26 bars earlier, the standard reading, (5) the cloud ahead green (red): the spans computed at the signal bar (Span A = (Tenkan + Kijun) / 2, Span B = the 52-bar midpoint) with Span A above (below) Span B. Because (1) needs price outside the cloud, crosses inside the cloud are not traded, as the video says.",
        "The stop buffer is not a rule; the gold worked example puts the stop half an ATR beyond the Kijun, so the stop is the Kijun of the signal bar minus (plus for shorts) 0.5 x ATR (14, Wilder smoothing, the package default; no ATR length is stated); the worked example's choice is taken under the study's option rule. A signal whose stop is not beyond the close is skipped.",
        "The entry is a market order at the next open after the signal candle's close ('by the close'); the target is 2 x the stop distance.",
        "The 1-hour backdrop appears in one example only and has no rule: it is not coded. Short sells are coded as the stated mirror (the video shows a Nasdaq sell).",
        "The video gives no trade limit or session: one position at a time, no daily cap, any hour of the gold day.",
        "Not YI-15 (Ichimoku 9/104/312 on 30 minutes, a cloud-break rule) nor TH-03 (Renko plus Ichimoku): this is the plain 9/26/52 five-check signal on 15 minutes with a Kijun stop and 2R.",
    ]))
