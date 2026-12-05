"""YouTube 50 (gold), 5 Dec 2026 - intraday strategies XI-13..XI-15. Each block codes one video's rules (read/<video>.json);
the numbers the video states are the record's params (the defaults the app shows), the A rules are in its `assume` list.
Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, XExits, _cached, _swings, sig
from g50_m12 import _uk_minutes
from yt_engine import Limits

RECORDS = []


def _same_next(b):
    """An order after bar j needs a next bar on the same gold day."""
    return np.r_[b.day[1:] == b.day[:-1], False]


def _uk_weekday(t0):
    """UK calendar weekday (Monday 0 ... Sunday 6) of each bar start, with UK daylight saving."""
    t0 = np.asarray(t0, np.int64)
    off = ((_uk_minutes(t0) - (t0 // 60) % 1440) % 1440) * 60
    return (((t0 + off) // 86400) + 3) % 7


# === XI-13  TradeSmart: 15-minute +DI/-DI cross in the London session, Chande momentum (50) vs its EMA 50, close inside
#     the Keltner lines (ATR 50), stop at the NNFX ATR line (x3), 1.5R (video 0zOW0XTSBe8, strategy 0) ================

def xi13(m, B, p, cache):
    b = B[15]
    c = b.c
    N = len(c)
    _, pdi, mdi = _cached(cache, ("g50_xi13_dmi", p["di_n"]), lambda: I.adx(b, p["di_n"]))

    def cmo_calc():
        n = p["cmo_n"]
        d = np.r_[np.nan, np.diff(c)]
        up = np.where(d > 0, d, 0.0)
        dn = np.where(d < 0, -d, 0.0)
        cu, cd = np.cumsum(np.nan_to_num(up)), np.cumsum(np.nan_to_num(dn))
        su = np.full(N, np.nan)
        sd = np.full(N, np.nan)
        su[n:] = cu[n:] - cu[:-n]
        sd[n:] = cd[n:] - cd[:-n]
        with np.errstate(invalid="ignore", divide="ignore"):
            cmo = 100 * (su - sd) / (su + sd)
        sm = np.full(N, np.nan)
        sm[n:] = I.ema(np.nan_to_num(cmo[n:]), p["cmo_ema"])
        sm[:n + p["cmo_ema"]] = np.nan
        return cmo, sm
    cmo, cmo_e = _cached(cache, ("g50_xi13_cmo", p["cmo_n"], p["cmo_ema"]), lambda: cmo_calc())
    mid = _cached(cache, ("g50_xi13_mid", p["kc_len"]), lambda: I.ema(c, p["kc_len"]))
    katr = _cached(cache, ("g50_xi13_katr", p["kc_atr"]), lambda: I.atr(b, p["kc_atr"]))
    satr = _cached(cache, ("g50_xi13_satr", p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    uk = _cached(cache, ("g50_xi13_uk",), lambda: (_uk_minutes(b.t0), _uk_weekday(b.t0)))
    inside = (uk[0] >= p["from"]) & (uk[0] < p["to"]) & np.isin(uk[1], p["days"])
    pp, pm = np.r_[np.nan, pdi[:-1]], np.r_[np.nan, mdi[:-1]]
    with np.errstate(invalid="ignore"):
        kc = (c < mid + p["kc_mult"] * katr) & (c > mid - p["kc_mult"] * katr)
        base = inside & kc & _same_next(b) & np.isfinite(satr)
        lo = base & (pdi > mdi) & (pp <= pm) & (cmo > cmo_e)
        sh = base & (mdi > pdi) & (pm <= pp) & (cmo < cmo_e)
    out = []
    for side, flags in ((1, lo), (-1, sh)):
        for j in np.flatnonzero(flags):
            j = int(j)
            out.append(sig(b, j, side, float(c[j]) - side * p["sl_mult"] * float(satr[j]),
                           "XI13_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi13_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-13", name="Gold 15-minute +DI/-DI cross in the London session with Chande momentum (50) over its EMA 50 and a close "
    "inside the Keltner lines; stop at the NNFX ATR line (3 x ATR), 1.5R",
    fn=xi13, ex=xi13_x, tfs=(15,), limits=Limits(99, False, False), chan="TradeSmart", video="0zOW0XTSBe8", strategy=0,
    category="intraday",
    params={"di_n": 14, "cmo_n": 50, "cmo_ema": 50, "kc_atr": 50, "kc_len": 20, "kc_mult": 2.0, "atr_n": 14, "sl_mult": 3.0,
            "rr": 1.5, "from": 8 * 60, "to": 17 * 60, "days": (2, 3, 4)},
    assume=[
        "The DMI length is not stated: TradingView's default, 14, with Wilder smoothing; a cross is +DI above -DI on this close and at or below it on the previous close (mirrored for sells).",
        "The Keltner Channel's other settings are not stated (the video changes only the ATR period to 50 and hides the basis line): TradingView's defaults, a 20-bar EMA basis and a multiplier of 2, so the two lines are EMA (20) +/- 2 x ATR (50); the signal close must lie strictly between them.",
        "The Chande Momentum Oscillator (50) is (sum of up moves - sum of down moves) / (sum of both) x 100 over the last 50 closes; its EMA 50 is taken of that line itself, and the filter is the line above (long) or below (short) that EMA.",
        "'NNFX ATR stop value 3' is read as the usual NNFX ATR line: the entry price minus (plus for sells) 3 x ATR (14, Wilder's) of the signal bar; the stop is placed from the signal close and the target is 1.5 times that risk.",
        "The London hours are not stated (they come from the TradingView sessions indicator): 08:00-17:00 on the UK clock with UK daylight saving, and a signal counts when its 15-minute bar starts inside that window.",
        "The weekday rule is garbled ('not on a Saturday Sunday Monday or Tuesday'; the examples were a Wednesday and a Thursday): coded as spoken, only Wednesday, Thursday and Friday (UK calendar date of the signal bar) are traded.",
        "The speaker once says '50-minute' chart, a slip: the title, the 100-trade test and the results are the 15-minute chart.",
        "Entry is at the signal candle's close, filled in the engine at the next minute's open; no trade cap or re-entry rule is stated: one position at a time, any number a day (Limits(99)), and an open trade is closed at the gold day's end like every book.",
    ]))


# === XI-14  Pipnotion: 1-hour Heikin Ashi entry after a pullback into the EMA 20 / 50 band, 4-hour EMA 20 / 50 trend;
#     stop past the pullback extreme, 2R (video l4rv-5CF0e8, strategy 0) =================================================

def xi14(m, B, p, cache):
    b, b4 = B[60], B[240]
    N = len(b.c)
    ha = _cached(cache, ("g50_xi14_ha",), lambda: I.HABars(b))
    e20, e50 = _cached(cache, ("g50_xi14_e1", p["ema_f"], p["ema_s"]), lambda: (I.ema(b.c, p["ema_f"]), I.ema(b.c, p["ema_s"])))
    f4, s4 = _cached(cache, ("g50_xi14_e4", p["ema_f"], p["ema_s"]), lambda: (I.ema(b4.c, p["ema_f"]), I.ema(b4.c, p["ema_s"])))
    q = np.searchsorted(b4.i1, b.i1, "right") - 1          # the last 4-hour bar completed by each 1-hour bar
    qc = np.maximum(q, 1)
    ok4 = q >= 1
    with np.errstate(invalid="ignore"):
        up4 = ok4 & (f4[qc] > s4[qc]) & (f4[qc] > f4[qc - 1]) & (s4[qc] > s4[qc - 1])
        dn4 = ok4 & (f4[qc] < s4[qc]) & (f4[qc] < f4[qc - 1]) & (s4[qc] < s4[qc - 1])
        up1, dn1 = e20 > e50, e20 < e50
        bandL = (b.l <= e20) & (b.c > e50)
        bandS = (b.h >= e20) & (b.c < e50)
        gr = ha.c > ha.o
        rd = ha.c < ha.o
    arrs = [x.tolist() for x in (b.l, b.h, b.c)]
    lowl, highl, cl = arrs
    day = b.day.tolist()
    sn = _same_next(b).tolist()
    tr = (up4 & up1).tolist()
    ts = (dn4 & dn1).tolist()
    bl, bs, g, r = bandL.tolist(), bandS.tolist(), gr.tolist(), rd.tolist()
    out = []
    for side, trend, band, col, ext, px in ((1, tr, bl, g, lowl, lowl), (-1, ts, bs, r, highl, highl)):
        start = -1                 # first bar of the in-band run now running
        green_seen = False
        for j in range(N):
            if not band[j]:
                start, green_seen = -1, False
                continue
            if start < 0:
                start, green_seen = j, False
            if col[j] and not green_seen and trend[j] and sn[j]:
                seg = ext[start:j + 1]
                x = min(seg) if side > 0 else max(seg)
                stop = x - side * p["room_ticks"] * TICK
                if (cl[j] - stop) * side > 0 and day[start] == day[j]:
                    out.append(sig(b, j, side, stop, "XI14_" + ("LONG" if side > 0 else "SHORT")))
            if col[j]:
                green_seen = True
    return sorted(out, key=lambda s: (s.k, s.side))


def xi14_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-14", name="Gold 1-hour Heikin Ashi entry after a pullback into the EMA 20 / 50 band, 4-hour EMA 20 / 50 trend; stop "
    "one tick past the pullback extreme, 1:2",
    fn=xi14, ex=xi14_x, tfs=(60, 240), limits=Limits(99, False, False), chan="Pipnotion", video="l4rv-5CF0e8", strategy=0,
    category="intraday",
    params={"ema_f": 20, "ema_s": 50, "rr": 2.0, "room_ticks": 1},
    assume=[
        "Only completed 4-hour bars are used (the last one finished by the 1-hour bar's close); the EMAs are taken of the real closes of each chart (the traded prices), not of Heikin Ashi closes.",
        "'Both lines pointing upward' is each 4-hour EMA higher than on the previous completed 4-hour bar (lower for sells); 'a clear gap' is not quantified, so no gap size is coded beyond EMA 20 above (below) EMA 50.",
        "'Pulling back into the band' is a 1-hour candle whose low trades at or below the EMA 20 while its close stays above the EMA 50 (high at or above the EMA 20 and close below the EMA 50 for sells), with the 1-hour EMA 20 above (below) EMA 50; the pullback is the run of consecutive such candles.",
        "The signal is the first green (red for sells) Heikin Ashi 1-hour candle inside that run, taken at its close (filled at the next minute's open); a later green candle of the same run is not a new signal, and the run restarts after a candle outside the band.",
        "The pullback low (high) is the lowest low (highest high) of the real candles of the run up to the signal candle, not of Heikin Ashi candles, since the stop is placed on traded prices; 'slightly' beyond it is one tick (0.01).",
        "The optional 'ideally no lower wick' condition is not coded.",
        "The video held a trade over a weekend; every book here is flat at the gold day's end (16:55 New York), so no trade is held overnight or over a weekend.",
        "No trade cap or re-entry rule is stated: one position at a time, any number a day (Limits(99)).",
    ]))


# === XI-15  Backtest Lab: 30-minute change of character (close over the last lower high) with a limit at the broken
#     level, 1-hour EMA 200 side, stop below the lower low, target half the risk (video y42Xbf5nRVc, strategy 0) =========

def xi15(m, B, p, cache):
    b, b60 = B[30], B[60]
    N = len(b.c)
    ema = _cached(cache, ("g50_xi15_ema", p["ema"]), lambda: I.ema(b60.c, p["ema"]))
    q = np.searchsorted(b60.i1, b.i1, "right") - 1         # the last 1-hour bar completed by each 30-minute bar
    qc = np.maximum(q, 0)
    ok = q >= p["ema"]
    side_up = ok & (b60.c[qc] > ema[qc])
    side_dn = ok & (b60.c[qc] < ema[qc])
    hv, hi, lv, li, phv, plv = _swings(b, cache, "xi15", p["swing_n"])
    c = b.c
    dayend = np.asarray(b.i1, np.int64)[np.asarray(b.b1, np.int64)[b.day] - 1]
    sn = _same_next(b)
    cp = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        lo = side_up & sn & (hv < phv) & (lv < plv) & (c > hv) & (cp <= hv)
        sh = side_dn & sn & (lv > plv) & (hv > phv) & (c < lv) & (cp >= lv)
    out = []
    seen = set()
    for side, flags in ((1, lo), (-1, sh)):
        for j in np.flatnonzero(flags):
            j = int(j)
            if side > 0:
                lvl, stop = float(hv[j]), float(lv[j]) - TICK
                key = (1, int(hi[j]))
            else:
                lvl, stop = float(lv[j]), float(hv[j]) + TICK
                key = (-1, int(li[j]))
            if key in seen or (lvl - stop) * side <= 0:
                continue
            seen.add(key)
            out.append(sig(b, j, side, stop, "XI15_" + ("LONG" if side > 0 else "SHORT"), entry_limit=lvl,
                           expire_k=int(dayend[j])))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi15_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-15", name="Gold 30-minute change of character: a close over the last lower high (1-hour EMA 200 side), limit buy at "
    "the broken level, stop below the lower low, target half the risk",
    fn=xi15, ex=xi15_x, tfs=(30, 60), limits=Limits(99, False, False), chan="Backtest Lab", video="y42Xbf5nRVc", strategy=0,
    category="intraday",
    params={"ema": 200, "swing_n": 2, "rr": 0.5},
    assume=[
        "A swing is a 2-bar fractal on the 30-minute chart (two bars each side), usable only once the second following bar has closed ('a swing only counts after it's confirmed').",
        "The lower high is the last confirmed pivot high when it is below the pivot high before it, and the lower low is the last confirmed pivot low when it is below the pivot low before it; both must hold when the change of character happens (mirrored for sells).",
        "The change of character is the first 30-minute close above that last lower high (the previous close at or below it); each lower high gives one order, and the limit buy rests at that level (limit sell at the last higher low, mirrored).",
        "The stop is one tick (0.01) below the lower low that preceded the break (above the higher high for sells); the target is half the risk (0.5R, 'risk 10, target 5'), measured from the actual fill.",
        "The limit expires at the gold day's end (the book is flat by 16:55 New York); 'cancel if the low breaks first' needs no extra code because the lower low lies below the limit level, so price must trade through the limit before it can break that low.",
        "The 1-hour EMA 200 side is checked at the signal bar: the last completed 1-hour close above (below) the EMA 200 of 1-hour closes allows buys (sells); no trade is taken until 200 hours exist.",
        "No trade cap or re-entry rule is stated: one position at a time, any number a day (Limits(99)).",
    ]))
