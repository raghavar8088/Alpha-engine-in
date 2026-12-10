"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 2 - strategies GS16-1, GS17-1, GS51-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, TICK, XExits, _cached, _swings, sig
from yt_engine import Limits

RECORDS = []


def _next_ok(b) -> np.ndarray:
    """Per bar: an order after bar j has a next bar on the same gold day."""
    day = np.asarray(b.day)
    return np.r_[day[1:] == day[:-1], False]


# === GS16-1  GeekOnDaily: 1-minute EMA 8 over EMA 14 with the Parabolic SAR below price, a buy limit at the EMA 14 for
#     the pullback; stop at the SAR dot, target the previous swing high; long only
#     (list row 16, video OzSa0XAWcvE, strategy 0) ====================================================================

def _gs16_ind(b, p, cache):
    def calc():
        sar, trend = I.psar(b, p["sar_step"], p["sar_cap"])
        return I.ema(b.c, p["ema_fast"]), I.ema(b.c, p["ema_slow"]), sar, trend
    return _cached(cache, ("gsc_gs16_1_ind", 1, p["ema_fast"], p["ema_slow"], p["sar_step"], p["sar_cap"]), calc)


def gs16_1(m, B, p, cache):
    b = B[1]
    c = b.c
    if len(c) < 3:
        return []
    ef, es, sar, trend = _gs16_ind(b, p, cache)
    hv = _swings(b, cache, "gsc_gs16_1_m1", p["swing_n"])[0]          # the last confirmed swing high per bar
    i1 = np.asarray(b.i1, np.int64)
    with np.errstate(invalid="ignore"):
        ok = (_next_ok(b) & (trend == 1) & (ef > es)     # dots below price, EMA 8 over EMA 14
              & (c > es)                                 # price above the EMA 14: a pullback is needed to fill
              & (sar < es)                               # the dot (the stop) below the limit price
              & np.isfinite(hv) & (hv > c))              # the previous high above price: a pullback from it (the target)
    out = []
    for j in np.flatnonzero(ok):
        j = int(j)
        out.append(sig(b, j, 1, float(sar[j]), "GS16_LONG", entry_limit=float(es[j]), expire_k=int(i1[j + 1]),
                       target_px=float(hv[j])))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs16_1_x(m, B, p, cache):
    return XExits(target_r=None)                         # the target is the signal's previous high (target_px)


RECORDS.append(dict(
    sid="GS16-1", name="Gold 1-minute EMA 8 over EMA 14 with the Parabolic SAR below price: buy limit at the EMA 14 for "
    "the pullback; stop at the SAR dot, target the previous swing high (long only)",
    fn=gs16_1, ex=gs16_1_x, tfs=(1,), limits=Limits(99, False, False), chan="GeekOnDaily", video="OzSa0XAWcvE",
    strategy=0, category="scalping",
    params={"ema_fast": 8, "ema_slow": 14, "sar_step": 0.02, "sar_cap": 0.2, "swing_n": 2},
    assume=[
        "Long only: the video shows and explains buys only (two buy trades, no sell rules), so no sell side is coded; a "
        "mirrored short would be an invented rule.",
        "Both stated trend conditions are required together at the last closed 1-minute candle: the Parabolic SAR below "
        "price (its trend up) and the EMA 8 above the EMA 14 (trade 1 names the SAR, trade 2 both).",
        "The white marubozu (no lower wick) is left out: it is an extra confirmation in trade 1 only and is not mentioned "
        "in trade 2.",
        "Indicators: EMAs of 1-minute closes (the source is not stated); the Parabolic SAR at TradingView's defaults "
        "(start 0.02, increment 0.02, maximum 0.2), since the video gives no settings; both on the continuous 1-minute chart.",
        "Entry: a buy limit at the EMA 14's value at the last closed candle ('as close to the red EMA as possible', "
        "'touches or comes close to'), placed only while that close is above the EMA 14 (so price must pull back to fill "
        "it) and renewed at every close while the conditions hold, each order valid for the next minute only (it follows "
        "the EMA); the touch is the entry, no bounce candle is waited for.",
        "Stop: right at the SAR dot of the candle the order is placed from (trade 2's 'right at the SAR dot level'; no "
        "buffer), fixed for the trade: no trailing is shown, and the stated exit on a cross below the dot is that stop. An "
        "order is placed only when the dot is below the EMA 14, since a pullback to the EMA through the dot would flip "
        "the SAR.",
        "Target: 'the previous high' is the most recent confirmed swing high, a 2-bar fractal (higher than the two candles "
        "on each side) known two candles after it, on the continuous 1-minute chart, since the video gives no lookback; an "
        "order is placed only when that swing high lies above the last close (price is pulling back from it; a high "
        "already traded through is no longer 'the previous high' of the pullback), and the whole position exits there "
        "(no fixed R).",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)), any time "
        "of the gold day; an order placed while a trade is open is skipped.",
    ]))


# === GS17-1  ForexMindsHub: 1-minute EMA 8/21/50 stack, a pullback into the EMA 21-50 zone, then a bullish (bearish)
#     close back beyond the EMA 8 with +DI (-DI) over 25 and rising; stop 3 pips past the candle, 2R, break-even at 1R,
#     London and New York opening hours (list row 17, video 5U-dIJtAg1o, strategy 0) ==================================

def _gs17_ind(b, p, cache):
    def calc():
        c = b.c
        _, pdi, mdi = I.adx(b, p["di_n"])
        return I.ema(c, p["ema_fast"]), I.ema(c, p["ema_mid"]), I.ema(c, p["ema_slow"]), pdi, mdi
    return _cached(cache, ("gsc_gs17_1_ind", 1, p["ema_fast"], p["ema_mid"], p["ema_slow"], p["di_n"]), calc)


def gs17_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 3:
        return []
    e8a, e21a, e50a, pdia, mdia = _gs17_ind(b, p, cache)
    ny = np.asarray(b.ny0, np.int64)
    win = (((ny >= p["lon_from_ny"]) & (ny < p["lon_to_ny"])) | ((ny >= p["nyc_from_ny"]) & (ny < p["nyc_to_ny"])))
    okl = (win & _next_ok(b)).tolist()
    o, h, l, c = b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist()
    e8, e21, e50 = e8a.tolist(), e21a.tolist(), e50a.tolist()
    day = np.asarray(b.day).tolist()
    buf = p["buf_pips"] * PIP
    di_min = p["di_min"]
    out = []
    for side in (1, -1):
        di = (pdia if side > 0 else mdia).tolist()
        armed = False                       # a pullback into the 21-50 zone happened; waiting for the confirmation candle
        for j in range(1, N):
            if day[j] != day[j - 1]:
                armed = False               # a setup is not carried over the gold day's roll
            f, mi, s = e8[j], e21[j], e50[j]
            if not ((f > mi > s) if side > 0 else (f < mi < s)):
                armed = False               # the stack broke
                continue
            if armed and ((c[j] > f and c[j] > o[j]) if side > 0 else (c[j] < f and c[j] < o[j])):
                armed = False               # the first bullish (bearish) close back beyond the EMA 8 decides
                if di[j] > di_min and di[j] > di[j - 1] and okl[j]:
                    stop = l[j] - buf if side > 0 else h[j] + buf
                    out.append(sig(b, j, side, float(stop), "GS17_" + ("LONG" if side > 0 else "SHORT"),
                                   info={"di": float(di[j])}))
                continue
            if (c[j] <= s) if side > 0 else (c[j] >= s):
                armed = False               # closed through the EMA 50: not a pullback between the 21 and the 50
                continue
            if (l[j] <= mi) if side > 0 else (h[j] >= mi):
                armed = True                # traded into the zone between the EMA 21 and the EMA 50
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def gs17_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="GS17-1", name="Gold 1-minute EMA 8/21/50 stack, a pullback into the EMA 21-50 zone, then a bullish (bearish) "
    "close back beyond the EMA 8 with +DI (-DI) over 25 and rising; stop 3 pips past the candle, 2R, break-even at 1R, "
    "London and New York opening hours",
    fn=gs17_1, ex=gs17_1_x, tfs=(1,), limits=Limits(99, False, False), chan="ForexMindsHub", video="5U-dIJtAg1o",
    strategy=0, category="scalping",
    params={"ema_fast": 8, "ema_mid": 21, "ema_slow": 50, "di_n": 14, "di_min": 25, "rr": 2.0, "be_r": 1.0,
            "buf_pips": 3, "lon_from_ny": T(3, 0), "lon_to_ny": T(5, 30), "nyc_from_ny": T(8, 0),
            "nyc_to_ny": T(11, 0)},
    assume=[
        "EMAs of 1-minute closes (the source is not stated); the DMI is Wilder's (TradingView's) with the stated period "
        "14, only +DI and -DI used.",
        "The pullback is a candle that trades down to or below the EMA 21 (into the zone between the EMA 21 and the EMA 50) "
        "while the stack is in order (8 over 21 over 50) and that closes above the EMA 50; a close at or below the EMA 50, "
        "or a broken stack, cancels the setup. Sells mirror it (a candle up to or above the EMA 21, closing below the "
        "EMA 50, with 8 under 21 under 50).",
        "The confirmation is a later candle than the pullback candle ('wait for confirmation'): the first bullish candle "
        "(close above open) closing above the EMA 8 decides, and it is taken only if +DI is above 25 and above the previous "
        "candle's +DI (his examples compare with the previous candle); either way the setup ends and a new pullback is "
        "needed. Candles closing above the EMA 8 that are not bullish do not decide. Entry at the next minute's open.",
        "+DI above -DI is not required, as the video does not say so (mirrored: -DI for sells).",
        "'A few pips' past the entry candle is three gold pips, $0.30 (a pip is $0.10), below the candle's low (above its "
        "high for sells), fixed at that price; the video never sizes it.",
        "Exits as stated: the target is 2 x the distance from the fill to the stop, and the stop moves to the entry once the "
        "trade is 1R in favour; no trailing.",
        "Sessions on the New York clock, London opening at 03:00 and New York at 08:00 New York (this study's convention; "
        "London's local open can be an hour off in the weeks when UK and US daylight saving dates differ): signal candles "
        "starting 03:00-05:30 (the upper end of 'the first two to two and a half hours') or 08:00-11:00 ('around 3 hours'); "
        "a pullback may come before the window, only the confirmation candle is bound to it.",
        "Not coded, as the video gives no number or definition: market structure (higher highs / higher lows, ranging), "
        "the confirmation candle's 'good body', a pullback that 'barely touches' the EMA 21, consolidation instead of a "
        "clean pullback, room for 2R to the next level, and the oversized news candle; the news-calendar filter cannot be "
        "coded (no calendar on the desk).",
        "No trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a signal while a "
        "trade is open is skipped. The 1-2% risk per trade is the desk's sizing, not coded.",
    ]))


# === GS51-1  ForexMindsHub: 2-minute Heikin Ashi close beyond the EMA 50, an opposite-colour pullback, then a no-wick
#     trend candle with RSI (14) beyond 50 and moving the trade's way; stop 3 pips past the pullback, 1.5R,
#     London and New York (list row 51, video bipFpBbNUOo, strategy 0) ================================================

def _gs51_ind(b, p, cache):
    def calc():
        ho, hh, hl, hc = I.ha_ohlc(b)
        return ho, hh, hl, hc, I.ema(hc, p["ema_n"]), I.rsi(hc, p["rsi_n"])
    return _cached(cache, ("gsc_gs51_1_ind", 2, p["ema_n"], p["rsi_n"]), calc)


def gs51_1(m, B, p, cache):
    b = B[2]
    N = len(b.c)
    if N < 3:
        return []
    hoa, hha, hla, hca, ea, ra = _gs51_ind(b, p, cache)
    ny = np.asarray(b.ny0, np.int64)
    okl = ((ny >= p["from_ny"]) & (ny < p["to_ny"]) & _next_ok(b)).tolist()
    ho, hh, hl, hc, e, rs = hoa.tolist(), hha.tolist(), hla.tolist(), hca.tolist(), ea.tolist(), ra.tolist()
    day = np.asarray(b.day).tolist()
    tol = p["wick_ticks"] * TICK + 1e-9
    buf = p["buf_pips"] * PIP
    mid = p["rsi_mid"]
    out = []
    for side in (1, -1):
        st = 0                    # 0 none, 1 a trend-colour close beyond the EMA 50 seen, 2 in the opposite-colour pullback
        ext = 0.0                 # the pullback's extreme (lowest low for buys, highest high for sells)
        for j in range(N):
            if j and day[j] != day[j - 1]:
                st = 0            # a setup is not carried over the gold day's roll
            if not ((hc[j] > e[j]) if side > 0 else (hc[j] < e[j])):
                st = 0            # every candle of the setup closes beyond the EMA 50
                continue
            col = (hc[j] - ho[j]) * side
            if col > 0:           # the trend's colour
                if st == 0:
                    st = 1
                elif st == 2:
                    wick = (ho[j] - hl[j]) if side > 0 else (hh[j] - ho[j])
                    if wick > tol:
                        continue  # a wick on the pullback side: not considered, keep waiting
                    st = 1        # the first no-wick trend candle decides; the next trade needs a new pullback
                    if j and okl[j] and ((rs[j] > mid and rs[j] > rs[j - 1]) if side > 0
                                         else (rs[j] < mid and rs[j] < rs[j - 1])):
                        stop = ext - buf if side > 0 else ext + buf
                        out.append(sig(b, j, side, float(stop), "GS51_" + ("LONG" if side > 0 else "SHORT"),
                                       info={"pullback_ext": float(ext)}))
            elif col < 0:         # the opposite colour: a pullback candle
                if st == 1:
                    st, ext = 2, (hl[j] if side > 0 else hh[j])
                elif st == 2:
                    ext = min(ext, hl[j]) if side > 0 else max(ext, hh[j])
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def gs51_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS51-1", name="Gold 2-minute Heikin Ashi close beyond the EMA 50, an opposite-colour pullback, then a no-wick "
    "trend candle with RSI (14) beyond 50 and moving the trade's way; stop 3 pips past the pullback, 1.5R",
    fn=gs51_1, ex=gs51_1_x, tfs=(2,), limits=Limits(99, False, False), chan="ForexMindsHub", video="bipFpBbNUOo",
    strategy=0, category="scalping",
    params={"ema_n": 50, "rsi_n": 14, "rsi_mid": 50, "rr": 1.5, "buf_pips": 3, "wick_ticks": 1,
            "from_ny": T(3, 0), "to_ny": T(17, 0)},
    assume=[
        "Gold: the video shows the method on NASDAQ and names gold only in its description; the stated rules and numbers "
        "are applied unchanged to the 2-minute gold chart.",
        "Heikin Ashi candles are TradingView's formula on the 2-minute candles of the continuous chart; the EMA 50 and the "
        "RSI 14 are computed on the Heikin Ashi closes, as TradingView does when they sit on a Heikin Ashi chart.",
        "Orders fill on real prices: the entry is the next minute's real open after the signal candle closes ('right after "
        "the close'), and the stop and the 1.5R target are real price levels.",
        "Step 1 is any bullish Heikin Ashi candle closing above the EMA 50, not only the first one ('above the EMA 50 only "
        "buys'); every candle of the setup must close above the EMA 50 (a close at or below it resets the setup); the "
        "pullback need not reach the EMA 50: any bearish candle counts. Sells mirror it.",
        "After one or more bearish pullback candles, bullish candles with a lower wick are skipped (the video's 'wick on "
        "both sides, not considered') and later bearish candles extend the pullback; the first bullish candle with no "
        "lower wick decides: it is taken only if RSI is above 50 and above the previous candle's RSI, and either way the "
        "next trade needs a new pullback (the video's 'wait for the next pullback' in a running trend).",
        "'No wick' on real data: the Heikin Ashi open minus the Heikin Ashi low (the high minus the open for sells) is at "
        "most one tick ($0.01), a tolerance for computed Heikin Ashi prices.",
        "The stop is three gold pips ($0.30; 'a few pips', unsized) below the lowest low of the pullback's bearish candles "
        "(above the highest high of the bullish ones for sells); with several pullback candles the extreme of all of them "
        "is used. A bearish Heikin Ashi candle's low is the real candle's low, so the stop is past the real pullback too.",
        "Sessions: 'the New York and London sessions' are coded as signal candles starting 03:00-17:00 New York (London "
        "opens 03:00, New York closes at 17:00, the gold day's end); the Asian hours are left out. The video gives no "
        "clock times.",
        "Not coded, as the video gives no number or definition: the 'good momentum' size of the signal candle, higher "
        "highs / higher lows, a flat EMA 50, and round numbers / support and resistance.",
        "No trade cap, break-even or loss limit is stated: one position at a time, any number a day (Limits(99)); a "
        "signal while a trade is open is skipped. A setup is not carried over the gold day's roll.",
    ]))
