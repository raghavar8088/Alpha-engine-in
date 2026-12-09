"""YouTube 100 (gold), 7 Dec 2026 - scalping and intraday strategies YS-40, YI-20, YI-21. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, XExits, sig, _cached, _last_done, _swings
from yt_engine import Limits

RECORDS = []


def _same_next(day, j):
    return j + 1 < len(day) and day[j + 1] == day[j]


# === YS-40  Investalogy: 15-minute and 5-minute EMA 200 side, 5-minute close through the recent swing high (low),
#     stop at the recent swing low (high), 1:2 (video WXQVcDksCno, strategy 0) ======================================

def ys40(m, B, p, cache):
    b5, b15 = B[5], B[15]
    c = np.asarray(b5.c, float)
    day = np.asarray(b5.day, np.int64)
    e5 = _cached(cache, ("g100_ys40_ema5", p["ema"]), lambda: I.ema(c, p["ema"]))
    c15 = np.asarray(b15.c, float)
    e15 = _cached(cache, ("g100_ys40_ema15", p["ema"]), lambda: I.ema(c15, p["ema"]))
    hv, _, lv, _, _, _ = _swings(b5, cache, "g100_ys40", p["swing_bars"])
    out = []
    for j in range(max(p["ema"], 2), len(c)):
        if not _same_next(day, j) or day[j - 1] != day[j]:
            continue
        q = _last_done(b15, b5, j)
        if q < p["ema"]:
            continue
        up = c15[q] > e15[q] and c[j] > e5[j]
        dn = c15[q] < e15[q] and c[j] < e5[j]
        if up:
            L, S = hv[j - 1], lv[j]
            if L == L and S == S and c[j] > L and c[j - 1] <= L and S < c[j]:
                out.append(sig(b5, j, 1, float(S), "YS40_LONG"))
        elif dn:
            L, S = lv[j - 1], hv[j]
            if L == L and S == S and c[j] < L and c[j - 1] >= L and S > c[j]:
                out.append(sig(b5, j, -1, float(S), "YS40_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys40_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-40", name="Gold 15-minute and 5-minute EMA 200 side, 5-minute close beyond the recent swing high (low), "
    "stop at the recent swing low (high), 1:2",
    fn=ys40, ex=ys40_x, tfs=(5, 15), limits=Limits(99, False, False), chan="Investalogy", video="WXQVcDksCno", strategy=0,
    category="scalping",
    params={"ema": 200, "swing_bars": 2, "rr": 2.0},
    assume=[
        "Swing points are the package's 2-bar fractals on the 5-minute chart (the video marks them by eye); a swing counts only once confirmed 2 bars later.",
        "The side filter is the last completed 15-minute close against its EMA 200 and the current 5-minute close against the 5-minute EMA 200 (both above for longs, both below for shorts, the stated mirror); both averages start after 200 bars.",
        "The trigger is the first 5-minute close above the most recent swing high confirmed before that candle (the previous 5-minute close at or below it); shorts mirror it with the swing low. The video's 'recent support line' for shorts is read as the most recent swing low.",
        "The entry is the package's market entry at the next open after the closing candle (the video says 'enter at that close'); the stop is the most recent confirmed swing low (high for shorts) with no buffer (none stated), and a signal whose swing is on the wrong side of the entry close is skipped.",
        "The target is the stated first target 1:2, measured from the actual fill; the later 'keep the profit until a red candle forms' and the re-entry are not coded (no position split or exact rule), and neither is the short's 'support zone if the swing is too far' alternative (no distance rule).",
        "No daily cap or session is stated: any time of the gold day, one position at a time with no daily cap (Limits 99).",
        "It differs from DR-02 (a 1-minute EMA 200 reclaim with the 15-minute side, 1:2): this one triggers on a 5-minute close through the recent swing high (low) with a swing stop.",
    ]))


# === YI-20  The FX Desk: 1-hour MACD (12, 26, 9) cross on the far side of zero, stop 1.5 ATR, 1.5R
#     (video _DNw3XAQIFc, strategy 0) =================================================================================

def yi20(m, B, p, cache):
    b = B[60]
    c = np.asarray(b.c, float)
    day = np.asarray(b.day, np.int64)
    line, sg, _ = _cached(cache, ("g100_yi20_macd", p["fast"], p["slow"], p["signal"]),
                          lambda: I.macd(c, p["fast"], p["slow"], p["signal"]))
    atr = _cached(cache, ("g100_yi20_atr", p["atr"]), lambda: I.atr(b, p["atr"]))
    out = []
    for j in range(p["slow"] + p["signal"], len(c)):
        if not _same_next(day, j) or day[j - 1] != day[j]:
            continue
        a = atr[j]
        if not a > 0:
            continue
        long_ = line[j - 1] <= sg[j - 1] and line[j] > sg[j] and line[j] < 0
        short_ = line[j - 1] >= sg[j - 1] and line[j] < sg[j] and line[j] > 0
        if long_ or short_:
            side = 1 if long_ else -1
            dist = p["atr_mult"] * float(a)
            out.append(sig(b, j, side, float(c[j]) - side * dist, "YI20_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi20_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-20", name="Gold 1-hour MACD (12, 26, 9) cross on the far side of zero, stop 1.5 ATR, 1.5R",
    fn=yi20, ex=yi20_x, tfs=(60,), limits=Limits(99, False, False), chan="The FX Desk", video="_DNw3XAQIFc", strategy=0,
    category="intraday",
    params={"fast": 12, "slow": 26, "signal": 9, "atr": 14, "atr_mult": 1.5, "rr": 1.5},
    assume=[
        "A cross is read on the closed 1-hour candle: the MACD line was at or below the signal line on the previous close and is above it on this one (mirrored for a bearish cross), and the line must be below zero for a buy and above zero for a sell at the cross.",
        "The entry is the package's market entry at the next 1-hour open after the signal candle (the video gives no entry price); the stop is 1.5 x ATR measured from the actual fill (stop_dist) and the target 1.5 times the stop, from the fill.",
        "The ATR period 14 is in the video's description only ('the average hourly range, the ATR'); it is also the package default.",
        "'One trade at a time' is stated and is how the desk works; no daily cap is stated (Limits 99).",
        "The 24-hour time exit is never reached, because the desk closes every trade by the gold day's end (16:55 New York), which comes first.",
        "The optional 200-hour EMA filter ('buy signals only above the 200 hour EMA') is the video's variant, not its base rules, and is not coded.",
        "It is not TL-01 / RU-01 (MACD beyond zero in the EMA 200 trend, stop past the EMA 200 or the swing, 1.5R), DT-01 (EMA 100 trend, swing stop) or YI-12 (30-minute, EMA 200, 2 ATR, 2:1): this one has no trend filter and an ATR stop.",
    ]))


# === YI-21  The FX Desk: 1-hour RSI (14) 30/70 cross fade, stop 1.5 ATR, 1:1 (video OOnvfrTfc48, strategy 0) ==========

def yi21(m, B, p, cache):
    b = B[60]
    c = np.asarray(b.c, float)
    day = np.asarray(b.day, np.int64)
    r = _cached(cache, ("g100_yi21_rsi", p["rsi"]), lambda: I.rsi(c, p["rsi"]))
    atr = _cached(cache, ("g100_yi21_atr", p["atr"]), lambda: I.atr(b, p["atr"]))
    out = []
    for j in range(p["rsi"] + 1, len(c)):
        if not _same_next(day, j) or day[j - 1] != day[j]:
            continue
        a = atr[j]
        if not a > 0 or r[j] != r[j] or r[j - 1] != r[j - 1]:
            continue
        long_ = r[j - 1] >= p["low"] and r[j] < p["low"]
        short_ = r[j - 1] <= p["high"] and r[j] > p["high"]
        if long_ or short_:
            side = 1 if long_ else -1
            dist = p["atr_mult"] * float(a)
            out.append(sig(b, j, side, float(c[j]) - side * dist, "YI21_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi21_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-21", name="Gold 1-hour RSI (14) 30/70 cross fade, stop 1.5 ATR, 1:1",
    fn=yi21, ex=yi21_x, tfs=(60,), limits=Limits(99, False, False), chan="The FX Desk", video="OOnvfrTfc48", strategy=0,
    category="intraday",
    params={"rsi": 14, "low": 30, "high": 70, "atr": 14, "atr_mult": 1.5, "rr": 1.0},
    assume=[
        "The cross is read as the video words it, on the closed 1-hour candle: RSI was at or above 30 on the previous close and is below 30 on this one (buy at the next candle); at or below 70 before and above 70 now (sell).",
        "The entry is the next 1-hour candle's open (the package's market entry); the stop is 1.5 x ATR(14) measured from the actual fill (stop_dist) and the target the same distance (1:1).",
        "The ATR period 14 is in the video's description only; it is also the package default.",
        "One trade at a time is stated, so a signal arriving while a trade is open is ignored; no daily cap is stated (Limits 99).",
        "The 24-hour exit is pre-empted by the desk's day-end close (16:55 New York), which always comes first.",
        "The video's second version adds a 200-hour moving-average filter to the same trigger; it is not a separate strategy and is not coded.",
        "Same creator as YI-20 but a different trigger (RSI cross fade vs MACD cross), so it is not a duplicate.",
    ]))
