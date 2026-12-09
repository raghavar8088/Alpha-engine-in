"""YouTube 100 (gold), 7 Dec 2026 - intraday strategies YI-12..YI-15. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, YI, XExits, _cached, sig
from yt_engine import Limits

RECORDS = []


def _emit(b, flags, side, stop_of, setup, out, info_of=None):
    """One signal per flagged bar that has a next row in its gold day (the order fills at the next open)."""
    for j in np.flatnonzero(flags):
        j = int(j)
        if j + 1 >= int(b.b1[int(b.day[j])]):
            continue
        st = stop_of(j)
        if not np.isfinite(st):
            continue
        out.append(sig(b, j, side, float(st), setup, info=(info_of(j) if info_of else {})))


# === YI-12  TradeSmart: 30-minute MACD pullback in the EMA 200 trend; stop 2 ATR, 2:1 (video JbqoJqnrM-Y, strategy 0) ====

def yi12(m, B, p, cache):
    b = B[30]
    c = np.asarray(b.c, float)
    ema = _cached(cache, ("g100_yi12_ema", 30, p["ema"]), lambda: I.ema(c, p["ema"]))
    mac = _cached(cache, ("g100_yi12_macd", 30, p["macd_fast"], p["macd_slow"], p["macd_sig"]),
                  lambda: I.macd(c, p["macd_fast"], p["macd_slow"], p["macd_sig"]))
    line, signal, _ = mac
    atr = _cached(cache, ("g100_yi12_atr", 30, p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    d = line - signal
    dp = np.r_[np.nan, d[:-1]]
    with np.errstate(invalid="ignore"):
        up = (d > 0) & (dp <= 0) & (line < 0) & (c > ema)
        dn = (d < 0) & (dp >= 0) & (line > 0) & (c < ema)
    out = []
    sd = lambda j: p["atr_x"] * atr[j]   # noqa: E731
    _emit(b, up, 1, lambda j: c[j] - sd(j), "YI12_LONG", out, lambda j: {"stop_dist": float(sd(j))})
    _emit(b, dn, -1, lambda j: c[j] + sd(j), "YI12_SHORT", out, lambda j: {"stop_dist": float(sd(j))})
    return sorted(out, key=lambda s: (s.k, s.side))


def yi12_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-12", name="Gold 30-minute MACD pullback in the EMA 200 trend: MACD crosses its signal line back while "
    "still on the far side of zero, stop 2 x ATR, 2:1 (short mirrored)",
    fn=yi12, ex=yi12_x, tfs=(30,), limits=Limits(99, False, False), chan="TradeSmart", video="JbqoJqnrM-Y", strategy=0,
    category="intraday", params={"ema": 200, "macd_fast": 12, "macd_slow": 26, "macd_sig": 9, "atr_n": 14,
                                 "atr_x": 2.0, "rr": 2.0},
    assume=[
        "MACD and ATR settings are not stated: the defaults MACD (12, 26, 9) and ATR 14 (Wilder smoothing) are used.",
        "The 'cross' is the MACD line crossing its signal line (the video says 'cross up' / 'cross back down' on the MACD): a long is the first bar where the MACD line closes above its signal line (it was at or below it on the bar before) while the MACD line is still below zero, i.e. the pullback below the zero line has happened and this is the next cross up; the short is the mirror (cross down while the MACD line is above zero). The cross back over the zero line itself is not used.",
        "The trend filter is the bar's close above (long) or below (short) the EMA 200 of 30-minute closes, read on the cross bar itself.",
        "The entry is a market order at the next open after the cross candle closes (the video implies the cross candle's close); the stop is 2 x the ATR of the cross candle, measured from the actual fill, and the target is 2 x that distance.",
        "The optional filters (two signals within 20 bars, too much volatility, many EMA crosses, price far from the EMA 200) are optional and not coded.",
        "Close to RU-01 / TL-01 (MACD cross in the EMA 200 trend) but this record differs by requiring the MACD line to be on the far side of zero, the 2 ATR stop, the 2:1 target and the 30-minute chart.",
        "The video gives no trade limit: one position at a time, no daily cap, any hour of the gold day. 30 minutes is the main test's timeframe (15 and 5 minutes are not coded).",
    ]))


# === YI-13  Real Tick Lab: 15-minute EMA 200 side, no-wick Heikin Ashi candle, Parabolic SAR agreeing; stop on the SAR
#     dot, 2R (video wugii1u5US8, strategy 0) ========================================================================

def yi13(m, B, p, cache):
    b = B[15]
    c, o, h, l = (np.asarray(x, float) for x in (b.c, b.o, b.h, b.l))
    ema = _cached(cache, ("g100_yi13_ema", 15, p["ema"]), lambda: I.ema(c, p["ema"]))
    ho, hh, hl, hc = _cached(cache, ("g100_yi13_ha", 15), lambda: I.ha_ohlc(b))
    sar, trend = _cached(cache, ("g100_yi13_sar", 15, p["sar_step"], p["sar_cap"]),
                         lambda: I.psar(b, p["sar_step"], p["sar_cap"]))
    tol = 1e-9
    with np.errstate(invalid="ignore"):
        nolow = np.minimum(ho, hc) - hl <= tol        # the Heikin Ashi candle has no lower wick
        noup = hh - np.maximum(ho, hc) <= tol
        up = (c > ema) & (hc > ho) & nolow & (trend == 1) & (sar < l)
        dn = (c < ema) & (hc < ho) & noup & (trend == -1) & (sar > h)
    out = []
    _emit(b, up, 1, lambda j: sar[j], "YI13_LONG", out)
    _emit(b, dn, -1, lambda j: sar[j], "YI13_SHORT", out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi13_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-13", name="Gold 15-minute EMA 200 side with a no-wick Heikin Ashi candle and Parabolic SAR (0.02 / 0.2) "
    "agreeing, entry at the candle close, stop on the SAR dot, 2R (short mirrored)",
    fn=yi13, ex=yi13_x, tfs=(15,), limits=Limits(99, False, False), chan="Real Tick Lab", video="wugii1u5US8", strategy=0,
    category="intraday", params={"ema": 200, "sar_step": 0.02, "sar_cap": 0.2, "rr": 2.0},
    assume=[
        "The EMA 200 is of the normal (real) 15-minute closes ('an exponential moving average of 200' on the close, 'the candle must close above the EMA'); only the no-wick candle is read on Heikin Ashi.",
        "'Close beyond the EMA 200' is a state, not a fresh cross: every 15-minute candle that closes on the right side of the EMA with the other two conditions true is a signal (the video says only 'the candle must close above').",
        "'No lower wick' is on the Heikin Ashi candle: its low equals the lower of its own open and close (no upper wick, high equal to the higher of open and close, for sells); 'strong' is not defined, so no body-size test is added; the candle must be green (red for sells).",
        "'SAR dot below the candle' is read as the Parabolic SAR (0.02 / 0.2, Wilder) being in its uptrend with the dot under the real candle's low (above the high for sells), at the signal bar.",
        "The stop is the SAR dot's value at the signal bar (the video's own gap reading), with no maximum distance; the entry is a market order at the next open after the close; the target is 2 x the stop distance.",
        "'One trade at a time': a signal that appears while a trade is open is ignored; no daily cap, no session filter, any hour of the gold day.",
        "Differs from YS-12 (Trading Journal, 5-minute: 3+ counter candles then the second trend candle) and XI-01, so it is coded as its own rules.",
    ]))


# === YI-14  Trading Notes: 1-hour turtle breakout; stop 2 x ATR (20), exit on the 20-bar low (video 2ElrQnn2cZE) ======

def yi14(m, B, p, cache):
    b = B[60]
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    sma = _cached(cache, ("g100_yi14_sma", 60, p["sma"]), lambda: I.sma(c, p["sma"]))
    hi = _cached(cache, ("g100_yi14_hi", 60, p["chan"]), lambda: I.prior_highest(h, p["chan"]))

    def atr_sma():
        pc = np.r_[c[0], c[:-1]]
        tr = np.maximum(h, pc) - np.minimum(l, pc)
        return I.sma(tr, p["atr_n"])
    atr = _cached(cache, ("g100_yi14_atr", 60, p["atr_n"]), atr_sma)
    with np.errstate(invalid="ignore"):
        up = (c > hi) & (c > sma)
    out = []
    _emit(b, up, 1, lambda j: c[j] - p["atr_x"] * atr[j], "YI14_LONG", out)
    return sorted(out, key=lambda s: (s.k, s.side))


def yi14_x(m, B, p, cache):
    b = B[60]
    l = np.asarray(b.l, float)
    lo = _cached(cache, ("g100_yi14_lo", 60, p["chan"]), lambda: I.prior_lowest(l, p["chan"]))
    with np.errstate(invalid="ignore"):
        brk = l < lo                                    # the candle's low breaks the previous 20-bar lowest low
    return XExits(target_r=None, xbars=b, xlong=brk, xshort=np.zeros(len(brk), bool))


RECORDS.append(dict(
    sid="YI-14", name="Gold 1-hour turtle breakout: a close above the previous 20-bar high while above the 200 SMA, "
    "stop the close minus 2 x ATR (20), exit when a candle breaks the 20-bar low, long only "
    "(breakout method on 1-hour entries)",
    fn=yi14, ex=yi14_x, tfs=(60,), limits=Limits(99, False, False), chan="Trading Notes", video="2ElrQnn2cZE", strategy=0,
    category="intraday", params={"chan": 20, "sma": 200, "atr_n": 20, "atr_x": 2.0},
    assume=[
        "Long only: the video never states the short (it only says to follow the 200 average's side), so no short is coded.",
        "The breakout is a 1-hour close above the highest high of the previous 20 bars (the current bar is not in the window: 'the previous highs'), while that close is above the 200-bar simple moving average of closes; entry is a market order at the next open after that close (the video enters at the candle's close).",
        "The stop is the breakout candle's close minus 2 x ATR (20), the ATR with SMA smoothing of the true range, as the video states; it is measured from the close, not from the fill.",
        "The exit is a candle whose low breaks (goes below) the lowest low of the previous 20 bars (the current bar is not in the window; a wick break counts, as the video shows the low being 'broken'); since orders fill at an open, the exit is taken at the next open after that candle closes; there is no fixed target.",
        "The video gives no trade limit and says each new valid breakout is a new trade: one position at a time, no daily cap; the 2% account risk rule is sizing and not coded. Gold's day end (16:55 New York) flattens the book as for every record.",
        "The 1-hour bars are cut at the gold day roll, so the 20-bar windows and the SMA run across days over the continuous series of 1-hour bars; the video's category (breakout) is filed as intraday.",
    ]))


# === YI-15  TradeGar Ali: 30-minute Ichimoku (9, 104, 312) cloud break; stop 1.1 x ATR (100), 2R
#     (video tSF6NWajJGg, strategy 0) ================================================================================

def yi15(m, B, p, cache):
    b = B[30]
    c, o, h, l = (np.asarray(x, float) for x in (b.c, b.o, b.h, b.l))
    _, _, ca, cb = _cached(cache, ("g100_yi15_ich", 30, p["tenkan"], p["kijun"], p["span_b"], p["disp"]),
                           lambda: I.ichimoku(h, l, c, p["tenkan"], p["kijun"], p["span_b"], p["disp"]))
    atr = _cached(cache, ("g100_yi15_atr", 30, p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    top, bot = np.maximum(ca, cb), np.minimum(ca, cb)
    with np.errstate(invalid="ignore"):
        inside = (o >= bot) & (o <= top)
        up = inside & (c > top)
        dn = inside & (c < bot)
    out = []
    sd = lambda j: p["atr_x"] * atr[j]   # noqa: E731
    _emit(b, up, 1, lambda j: c[j] - sd(j), "YI15_LONG", out, lambda j: {"stop_dist": float(sd(j))})
    _emit(b, dn, -1, lambda j: c[j] + sd(j), "YI15_SHORT", out, lambda j: {"stop_dist": float(sd(j))})
    return sorted(out, key=lambda s: (s.k, s.side))


def yi15_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-15", name="Gold 30-minute Ichimoku (9, 104, 312) cloud break: a candle opens inside the cloud and closes "
    "beyond it, next open, stop 1.1 x ATR (100), 2R (short mirrored)",
    fn=yi15, ex=yi15_x, tfs=(30,), limits=Limits(99, False, False), chan="TradeGar Ali", video="tSF6NWajJGg", strategy=0,
    category="intraday", params={"tenkan": 9, "kijun": 104, "span_b": 312, "disp": 104, "atr_n": 100, "atr_x": 1.1,
                                 "rr": 2.0},
    assume=[
        "The cloud's forward displacement is 104 bars: the settings are 'copied from MT5', whose standard Ichimoku shifts Senkou Span A and B forward by the Kijun-sen period (here 104), so the cloud at a bar is the spans computed 104 bars earlier; the cloud top/bottom are the higher/lower of the two.",
        "'Opens in the cloud' means the candle's open is between the cloud's bottom and top (inclusive); a candle that starts outside the cloud is not a signal. The break is the close above the top (long) or below the bottom (short); the sell is read as the stated mirror (tagged inferred in the video).",
        "The ATR (100, RMA smoothing) value is the signal candle's (the candle that closes beyond the cloud); the stop is 1.1 x that ATR from the actual fill at the next open and the target is 2 x the stop distance.",
        "The optional December pause has no exact rule and is not coded; no session filter.",
        "The video gives no trade limit: one position at a time, no daily cap, any hour of the gold day.",
    ]))
