"""YouTube 100 (gold), 7 Dec 2026 - intraday / scalping strategies YI-16, YS-33, YS-34. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, XExits, sig, _cached, _atr
from yt_engine import Limits

RECORDS = []


# === YI-16  TRADING RUSH: 30-minute SMA 50 / 200 golden cross with price above both, stop at the cross, 1.5R
#     (video m_vjGoT5cJs, strategy 0) ================================================================================

def yi16(m, B, p, cache):
    b = B[30]
    c = b.c
    f = _cached(cache, ("g100_yi16_sma", 30, p["fast"]), lambda: I.sma(c, p["fast"]))
    s = _cached(cache, ("g100_yi16_sma", 30, p["slow"]), lambda: I.sma(c, p["slow"]))
    out = []
    for j in range(1, len(c) - 1):
        if not (np.isfinite(f[j]) and np.isfinite(s[j]) and np.isfinite(f[j - 1]) and np.isfinite(s[j - 1])):
            continue
        if f[j - 1] <= s[j - 1] and f[j] > s[j] and c[j] > f[j] and c[j] > s[j]:
            stop = 0.5 * (float(f[j]) + float(s[j]))              # where the two averages crossed (their value at the cross bar)
            if c[j] > stop:
                out.append(sig(b, j, 1, stop, "YI16_LONG"))
    return sorted(out, key=lambda x: (x.k, x.side))


def yi16_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-16", name="Gold 30-minute SMA 50 / 200 golden cross with price above both averages; stop at the cross, 1.5R (long only)",
    fn=yi16, ex=yi16_x, tfs=(30,), limits=Limits(99, False, False), chan="TRADING RUSH", video="m_vjGoT5cJs", strategy=0,
    category="intraday", params={"fast": 50, "slow": 200, "rr": 1.5},
    assume=[
        "'Below the golden cross' is not a stated level: the most literal reading is used, the price where the two averages crossed, i.e. the mean of the SMA 50 and SMA 200 values on the cross bar (they are nearly equal there), with no buffer.",
        "The cross is the first 30-minute bar whose SMA 50 is above its SMA 200 after the previous bar had it at or below; price above both is checked on that bar's close, and entry is a market order at the next open (the video gives neither the detection bar nor the entry price).",
        "The daily 9 EMA is only how the video classed its test results into good and bad markets ('I saw it as a trending price movement'), not a per-trade rule, so it is not coded; gold is traded long only, as stated.",
        "Averages are computed on the continuous 30-minute closes of the data (across the day roll); no session, trade cap or trailing is stated, so one position at a time with no daily cap (Limits 99), and no stop move.",
    ]))


# === YS-34  AlgoTrade Pro: Donchian (20, offset 1) break on the EMA 200 side, ATR-band (x2) stop, half at 1:1 with
#     the stop to entry, the rest out at the channel's middle line, on 5 minutes (video wWubClWwUHA, strategy 0) ======

def ys34(m, B, p, cache):
    b = B[5]
    c, h, l = b.c, b.h, b.l
    n = p["dc_len"]
    up = _cached(cache, ("g100_ys34_up", 5, n), lambda: I.prior_highest(h, n))
    dn = _cached(cache, ("g100_ys34_dn", 5, n), lambda: I.prior_lowest(l, n))
    ema = _cached(cache, ("g100_ys34_ema", 5, p["ema"]), lambda: I.ema(c, p["ema"]))
    atr = _atr(b, cache, "g100_ys34", p["atr_len"])
    out = []
    for j in range(1, len(c) - 1):
        if not (np.isfinite(up[j]) and np.isfinite(dn[j]) and np.isfinite(atr[j]) and np.isfinite(ema[j])):
            continue
        if b.day[j - 1] != b.day[j]:
            continue
        if c[j] > up[j] and c[j] > ema[j] and not c[j - 1] > up[j - 1]:
            stop = float(c[j]) - p["atr_mult"] * float(atr[j])
            out.append(sig(b, j, 1, stop, "YS34_LONG"))
        elif c[j] < dn[j] and c[j] < ema[j] and not c[j - 1] < dn[j - 1]:
            stop = float(c[j]) + p["atr_mult"] * float(atr[j])
            out.append(sig(b, j, -1, stop, "YS34_SHORT"))
    return sorted(out, key=lambda x: (x.k, x.side))


def ys34_x(m, B, p, cache):
    b = B[5]
    n = p["dc_len"]
    up = _cached(cache, ("g100_ys34_up", 5, n), lambda: I.prior_highest(b.h, n))
    dn = _cached(cache, ("g100_ys34_dn", 5, n), lambda: I.prior_lowest(b.l, n))
    mid = (up + dn) / 2.0
    c = b.c
    # the whole trade (or its second half) leaves at the open after a close back through the middle line; no x_from_r
    return XExits(target_r=None, partial_at_r=p["rr1"], xbars=b, xlong=c < mid, xshort=c > mid)


RECORDS.append(dict(
    sid="YS-34", name="Gold 5-minute Donchian (20, offset 1) break on the 200 EMA side, ATR-band (x2) stop, half off at 1:1 with "
    "the stop to entry, the rest out at the middle line (breakout method on 5-minute entries)",
    fn=ys34, ex=ys34_x, tfs=(5,), limits=Limits(99, False, False), chan="AlgoTrade Pro", video="wWubClWwUHA", strategy=0,
    category="scalping", params={"dc_len": 20, "dc_offset_bars": 1, "ema": 200, "atr_mult": 2.0, "atr_len": 14, "rr1": 1.0},
    assume=[
        "Timeframe: the video tests 5 minutes, 30 minutes, 1 hour and daily; the first stated, 5 minutes (also the test whose gold result it quotes), is coded.",
        "The ATR length is not stated (only the multiplier 2): the default 14 is used.",
        "A break is a close beyond the offset-1 band (the highest high / lowest low of the previous 20 bars, so the break bar is not in its own band); the signal is the first such close, i.e. the previous bar had not already closed beyond its band, and price must close on the 200 EMA's side (5-minute EMA 200).",
        "The ATR band's anchor is not stated: the band is taken from the break bar's close, stop = close minus (plus for a short) 2 x ATR(14).",
        "Entry is a market order at the next open after the break close.",
        "The middle line is the average of the offset-1 upper and lower band; 'crosses back through' is read as a 5-minute close below (above for a short) the middle line, and the exit is at the next open. It applies from the entry on, so a cross before 1:1 closes the whole trade, and after 1:1 it closes the remaining half, as the video says.",
        "Half off at 1:1 with the stop moved to the entry is the engine's partial (partial_at_r = 1.0, half booked, stop to entry), the same way as the half-off of the gold 50's XI-12.",
        "No session, trade cap or re-entry rule is stated: one position at a time with no daily cap (Limits 99).",
    ]))


# === YS-33  JadeCap: ICT Silver Bullet on 5 minutes - first fair value gap after 10:00 / 14:00 New York once an
#     Asian / London / 09:00 range high or low was swept since midnight; limit at the gap, stop behind candle one, 2R
#     (video _EQFJ_TLV58, strategy 0) =============================================================================

def ys33(m, B, p, cache):
    b = B[5]
    h, l = b.h, b.l
    ny = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 30:
            continue
        idx = np.arange(a, z)
        nyd = ny[a:z]
        post = nyd < T(17, 0)                                   # bars after midnight New York (the gold day starts 17:00)
        if not post.any():
            continue
        first_post = int(idx[post][0])
        eod = idx[post & (nyd <= p["close_ny"] - int(b.tf))]
        k_last = int(b.i1[int(eod[-1])]) if len(eod) else int(b.i1[z - 1])
        rg = []                                                 # (end index, low, high) of each finished range
        for lo, hi in (p["asian_ny"], p["london_ny"], p["nine_ny"]):
            sel = idx[(nyd >= lo) & (nyd < hi)]
            if len(sel):
                rg.append((int(sel[-1]), float(l[sel].min()), float(h[sel].max())))
        if not rg:
            continue
        for lo, hi in p["windows_ny"]:
            win = idx[(nyd >= lo) & (nyd < hi)]
            if len(win) < 3:
                continue
            last = int(win[-1])
            for j in win:
                j = int(j)
                if j - 2 < a:
                    continue
                bull = l[j] > h[j - 2]
                bear = h[j] < l[j - 2]
                if not (bull or bear):
                    continue
                # the first gap printed in the window decides the window, traded or not
                swept = False
                for end, rlo, rhi in rg:
                    t0 = max(end + 1, first_post)
                    if t0 > j:
                        continue
                    if bull and float(l[t0:j + 1].min()) < rlo:
                        swept = True
                    if bear and float(h[t0:j + 1].max()) > rhi:
                        swept = True
                if swept and j < last:
                    if bull:
                        out.append(sig(b, j, 1, float(l[j - 2]), "YS33_LONG", entry_limit=float(l[j]),
                                       expire_k=int(b.i1[last]), info={"k_last": k_last}))
                    else:
                        out.append(sig(b, j, -1, float(h[j - 2]), "YS33_SHORT", entry_limit=float(h[j]),
                                       expire_k=int(b.i1[last]), info={"k_last": k_last}))
                break
    return sorted(out, key=lambda x: (x.k, x.side))


def ys33_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-33", name="Gold 5-minute ICT Silver Bullet: first fair value gap after 10:00 / 14:00 New York once an Asian, London or "
    "09:00 range high/low was swept since midnight; limit at the gap, stop behind candle one, 2R or out by 16:00 "
    "(smart-money method on 5-minute entries)",
    fn=ys33, ex=ys33_x, tfs=(5,), limits=Limits(2, False, False), chan="JadeCap", video="_EQFJ_TLV58", strategy=0,
    category="scalping",
    params={"windows_ny": ((T(10, 0), T(11, 0)), (T(14, 0), T(15, 0))), "asian_ny": (T(20, 0), T(24, 0)),
            "london_ny": (T(2, 0), T(5, 0)), "nine_ny": (T(9, 0), T(10, 0)), "close_ny": T(16, 0), "rr": 2.0},
    assume=[
        "The '9:00 a.m. candle' is the one-hour candle 09:00-10:00 New York (the transcript calls it the candle before the 10 o'clock open, the 10 a.m. candle being the hourly candle); its high/low is the range of the 5-minute bars from 09:00 to 10:00, usable once the hour is complete.",
        "A range is swept when a 5-minute bar after midnight New York and after the range is complete trades beyond its low (for a bullish gap) or its high (for a bearish gap), at any time up to the close of the gap's third candle; a range counts only if it has bars that day.",
        "The fair value gap is the standard three-candle gap (candle 3's low above candle 1's high for a bullish gap, the mirror for bearish) and is 'printed' when candle 3 closes; candle 3 must start inside the window. The first gap of either direction in the window is the only candidate: if it has no sweep filter behind it, that window has no trade.",
        "The limit sits at the gap edge nearest price (candle 3's low for a bullish gap, candle 3's high for a bearish one), as drawn in the video's examples; the stop is candle 1's low (high), with no buffer (none is stated).",
        "An unfilled limit is cancelled at the end of its window (the video does not say); at most one trade per window, so at most two a day (Limits 2).",
        "Target 2R from the actual fill; a trade still open is closed at 16:00 New York (the last 5-minute bar ending by 16:00).",
        "The video teaches this on index futures; the same clock rules are applied to gold with New York times.",
    ]))
