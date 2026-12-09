"""YouTube 100 (gold), 6 Dec 2026 - scalping strategies YS-01..YS-04. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, YI, TICK, XExits, sig, _cached, _swings
from yt_engine import Limits

RECORDS = []


def _bands(b, cache, key, n, ks):
    """SMA(n) of the close and mid +/- k * population stdev for each k (same maths as TradingView's bands)."""
    def calc():
        c = np.asarray(b.c, float)
        mid = I.sma(c, n)
        sd = np.full(len(c), np.nan)
        if len(c) >= n:
            w = np.lib.stride_tricks.sliding_window_view(c, n)
            sd[n - 1:] = w.std(axis=1)
        return mid, {k: (mid + k * sd, mid - k * sd) for k in ks}
    return _cached(cache, ("g100_bands", key, n, tuple(ks)), calc)


# === YS-01  The Trade Meta: triple Bollinger (50; 2/3/4) + RSI 3 + Stochastic 5,3,3 re-entry fade, stop at the next
#     band, 1:1 (video 34De1q0Dego, strategy 0) ==========================================================

def ys01(m, B, p, cache):
    b = B[2]
    mid, bd = _bands(b, cache, 2, p["bb_len"], (p["dev1"], p["dev2"], p["dev3"]))
    u1, l1 = bd[p["dev1"]]
    u2, l2 = bd[p["dev2"]]
    u3, l3 = bd[p["dev3"]]
    rs = I.rsi(b.c, p["rsi_len"])
    K, D = I.stochastic(b, p["st_k"], p["st_ks"], p["st_d"])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a + 1, z - 1):                       # z - 1: an order needs a next row in the same day
            t = j - 1                                       # the touching candle; j is the next candle that closes back
            if not (np.isfinite(l1[j]) and np.isfinite(l3[j]) and np.isfinite(K[j]) and np.isfinite(D[j])
                    and np.isfinite(rs[t]) and np.isfinite(l1[t])):
                continue
            # long: candle t touches/passes the lower 2-sd band with RSI and Stochastic below 20
            if l[t] <= l1[t] and rs[t] < p["rsi_lo"] and K[t] < p["st_lo"] and D[t] < p["st_lo"]:
                if (c[j] > l1[j] and rs[j] > p["rsi_lo"] and K[t] <= D[t] + 1e-12 and K[j] > D[j]
                        and p["st_lo"] <= K[j] <= p["st_lo_hi"]):
                    far = l[t] <= l2[t]                     # the 3-sd (yellow) band was pierced too
                    stop = float(l3[j] if far else l2[j])   # red 2 sd, yellow 3 sd, orange 4 sd
                    if stop < c[j]:
                        out.append(sig(b, j, 1, stop, "YS01_LONG"))
            if h[t] >= u1[t] and rs[t] > p["rsi_hi"] and K[t] > p["st_hi"] and D[t] > p["st_hi"]:
                if (c[j] < u1[j] and rs[j] < p["rsi_hi"] and K[t] >= D[t] - 1e-12 and K[j] < D[j]
                        and p["st_hi_lo"] <= K[j] <= p["st_hi"]):
                    far = h[t] >= u2[t]
                    stop = float(u3[j] if far else u2[j])
                    if stop > c[j]:
                        out.append(sig(b, j, -1, stop, "YS01_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-01", name="Gold 2-minute triple Bollinger (50; 2/3/4) with RSI 3 and Stochastic 5,3,3: close back inside the 2-sd band, stop at the 3-sd band (4-sd if the 3-sd was pierced), 1:1",
    fn=ys01, ex=ys01_x, tfs=(2,), limits=Limits(99, False, False), chan="The Trade Meta", video="34De1q0Dego", strategy=0,
    category="scalping",
    params={"bb_len": 50, "dev1": 2.0, "dev2": 3.0, "dev3": 4.0, "rsi_len": 3, "rsi_lo": 20, "rsi_hi": 80,
            "st_k": 5, "st_ks": 3, "st_d": 3, "st_lo": 20, "st_lo_hi": 40, "st_hi": 80, "st_hi_lo": 60, "rr": 1.0},
    assume=["The video shows 2-minute USDCAD and says other markets and timeframes work; the 2-minute chart is coded on gold.",
            "The bands are built on the close (the indicator's default source), population standard deviation as TradingView.",
            "The touching candle is the candle just before the re-entry candle; its extreme reaches the 2-sd band and its RSI(3) and both Stochastic lines are beyond 20 (80).",
            "The Stochastic lines must have crossed on the re-entry candle itself (%K over %D for a buy, under for a sell, %K inside 20-40 / 60-80), as 'the skip if they have not crossed' rule is read.",
            "Entry is a market order at the next minute's open after the re-entry candle closes (the video's own example enters at that close).",
            "If the touching candle also pierced the 3-sd band the stop is the 4-sd band, otherwise the 3-sd band; both are taken at the re-entry candle.",
            "The ranging-market filter and the divergence exception are not coded (the video defines no test); the 'stop too far' note is not coded.",
            "No session and no trade cap is stated, so Limits(99): one position at a time, no daily cap (the video allows a new entry while one is open, which the engine cannot do)."]))


# === YS-02  Daily Investments: Supertrend + EMA 200 (5-minute), confirmation candle close, stop at the Supertrend
#     line, 1.5R (video iCuyFW48agI, strategy 0) ====================================================

def ys02(m, B, p, cache):
    b = B[5]
    line, dr = _cached(cache, ("g100_ys02_st", 5, p["st_n"], p["st_mult"]), lambda: YI.supertrend(b, p["st_n"], p["st_mult"]))
    ema = I.ema(b.c, p["ema"])
    atr = _cached(cache, ("g100_ys02_atr", 5, p["st_n"]), lambda: I.atr(b, p["st_n"]))
    o, c = b.o, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a + 2, z - 1):
            if not (np.isfinite(line[j]) and np.isfinite(ema[j]) and np.isfinite(atr[j]) and np.isfinite(line[j - 1])):
                continue
            s = j - 1                                        # the signal candle (the Supertrend flip)
            for side in (1, -1):
                if not (dr[s] == side and dr[s - 1] == -side and dr[j] == side):
                    continue
                if side * (c[s] - ema[s]) <= 0 or side * (c[j] - ema[j]) <= 0:
                    continue
                if (c[j] - o[j]) * side <= 0:                # the confirmation candle is the trade's colour
                    continue
                if abs(ema[j] - line[j]) < p["near_atr"] * atr[j]:
                    continue                                 # EMA 200 close to the Supertrend line: accumulation
                if side * (c[j] - line[j]) > 0:
                    out.append(sig(b, j, side, float(line[j]), "YS02_LONG" if side > 0 else "YS02_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys02_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-02", name="Gold 5-minute Supertrend flip on the EMA 200 side, entry at the close of the confirmation candle, stop at the Supertrend line, 1:1.5",
    fn=ys02, ex=ys02_x, tfs=(5,), limits=Limits(99, False, False), chan="Daily Investments", video="iCuyFW48agI", strategy=0,
    category="scalping",
    params={"ema": 200, "st_n": 10, "st_mult": 3.0, "near_atr": 1.0, "rr": 1.5},
    assume=["Supertrend settings are not stated: TradingView's default (ATR 10, factor 3) is used.",
            "The setup is a fresh Supertrend flip (buy or sell signal) on a candle that closes on the EMA 200's side.",
            "The confirmation candle is the next candle: it closes in the trade's colour, on the EMA 200's side, with the Supertrend still in the new direction; entry is the next minute's open after its close (the video enters at that close).",
            "'EMA 200 close to the Supertrend line' is read as the two being less than 1 ATR (10) apart at the confirmation candle; the video gives no number.",
            "The stop is the Supertrend line value at the confirmation candle (the video's 'ATR line'); the trade is skipped if the close is not beyond it.",
            "No session, trade cap or re-entry rule is stated, so Limits(99): one position at a time, no daily cap."]))


# === YS-03  RSI Pro: RSI 8 (HLC3) 60/40 bias, Bollinger (20, 2) outside-and-back-in, confirmation candle, swing stop,
#     target at the opposite band (video yezZzTCY9QU, strategy 0) ====================================

def ys03(m, B, p, cache):
    b = B[5]
    mid, bd = _bands(b, cache, 5, p["bb_len"], (p["bb_dev"],))
    up, lo = bd[p["bb_dev"]]
    hlc3 = (b.h + b.l + b.c) / 3
    rs = I.rsi(hlc3, p["rsi_len"])
    hv, _, lv, _, _, _ = _swings(b, cache, 5, p["swing_n"])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a + 1, z - 1):
            if not (np.isfinite(up[j]) and np.isfinite(rs[j])):
                continue
            body_ = abs(c[j] - o[j])
            rg = h[j] - l[j]
            if rg <= 0:
                continue
            for side in (1, -1):
                if side > 0:
                    conf = (c[j] > o[j] and c[j] >= o[j - 1] and o[j] <= c[j - 1] and c[j - 1] < o[j - 1]) or \
                           ((min(o[j], c[j]) - l[j]) >= p["pin_wick"] * rg and (min(o[j], c[j]) - l[j]) >= 2 * body_)
                else:
                    conf = (c[j] < o[j] and c[j] <= o[j - 1] and o[j] >= c[j - 1] and c[j - 1] > o[j - 1]) or \
                           ((h[j] - max(o[j], c[j])) >= p["pin_wick"] * rg and (h[j] - max(o[j], c[j])) >= 2 * body_)
                if not conf:
                    continue
                # the touch: within the last `look` candles (incl. j) price reached the outer band on the trade's side
                for t in range(max(a, j - p["look"] + 1), j + 1):
                    if not np.isfinite(up[t]):
                        continue
                    if side > 0 and not l[t] <= lo[t]:
                        continue
                    if side < 0 and not h[t] >= up[t]:
                        continue
                    if t == a or not np.isfinite(rs[t - 1]):
                        continue
                    if side > 0 and not rs[t - 1] > p["rsi_hi"]:
                        continue
                    if side < 0 and not rs[t - 1] < p["rsi_lo"]:
                        continue
                    # back inside: a candle after (or at) the touch closed inside the band, and j itself closes inside
                    ins = [u for u in range(t, j + 1) if (c[u] > lo[u] if side > 0 else c[u] < up[u])]
                    if not ins or not (c[j] > lo[j] if side > 0 else c[j] < up[j]):
                        continue
                    sw = lv[j] if side > 0 else hv[j]
                    if not np.isfinite(sw):
                        continue
                    stop = float(sw - TICK) if side > 0 else float(sw + TICK)
                    tgt = float(up[j] if side > 0 else lo[j])
                    if side * (c[j] - stop) > 0 and side * (tgt - c[j]) > 0:
                        out.append(sig(b, j, side, stop, "YS03_LONG" if side > 0 else "YS03_SHORT", target_px=tgt))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def ys03_x(m, B, p, cache):
    return XExits(target_r=None)                            # the target is the band (target_px)


RECORDS.append(dict(
    sid="YS-03", name="Gold 5-minute RSI 8 (HLC3) above 60 / below 40, Bollinger (20, 2) outside-and-back-in with an engulfing or pin bar, stop past the last swing, target at the opposite band",
    fn=ys03, ex=ys03_x, tfs=(5,), limits=Limits(99, False, False), chan="RSI Pro", video="yezZzTCY9QU", strategy=0,
    category="scalping",
    params={"rsi_len": 8, "rsi_hi": 60, "rsi_lo": 40, "bb_len": 20, "bb_dev": 2.0, "swing_n": 2, "look": 5, "pin_wick": 0.6},
    assume=["Option rule: the video gives the deviation as 'two or 2.2' with no default and no worked example; the first stated, 2, is coded.",
            "Option rule: the target band is never named; the buy example 'moves up and touches the band', so the opposite band is coded, fixed at its value on the confirmation candle.",
            "The 5-minute chart is coded (the video says 1 or 5 minutes and recommends 5 for beginners).",
            "The RSI bias is read on the candle before the candle that touches the band (RSI first, then the move to the band): above 60 for buys, below 40 for sells.",
            "The band touch (low at or under the lower band, high at or over the upper band) may be at most 5 candles before the confirmation candle (the video gives no limit); price must have closed back inside the band by the confirmation candle.",
            "A pin bar is a candle whose wick on the trade's side is at least 60% of its range and twice its body; an engulfing candle is the usual body-over-previous-body pattern.",
            "The last swing is the last confirmed 2-bar fractal; the stop is one tick beyond it.",
            "Bands are on the close, population standard deviation; no news filter is coded (no calendar); no trade cap is stated so Limits(99): one position at a time, no daily cap."]))


# === YS-04  King Trade Room: 5-minute EMA 20/50, 1-3 candle pullback after the cross, first trend-coloured candle,
#     stop beyond it, 1:1, 3 trades a day (video DlWIHHtod_w, strategy 0) ===========================

def ys04(m, B, p, cache):
    b = B[5]
    e1 = I.ema(b.c, p["ema_fast"])
    e2 = I.ema(b.c, p["ema_slow"])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a + 2, z - 1):
            if not (np.isfinite(e1[j]) and np.isfinite(e2[j])):
                continue
            for side in (1, -1):
                if not (side * (c[j] - o[j]) > 0 and side * (c[j] - e1[j]) > 0):
                    continue
                n = 0                                       # the consecutive counter-trend candles just before j
                while j - 1 - n >= a and side * (c[j - 1 - n] - o[j - 1 - n]) < 0:
                    n += 1
                if not 1 <= n <= p["pb_max"]:
                    continue
                f = j - n                                   # first pullback candle
                # the cross happened before the pullback began: the trend held from the candle before it to j
                if f - 1 < 0 or not all(side * (e1[x] - e2[x]) > 0 for x in range(f - 1, j + 1) if np.isfinite(e1[x])):
                    continue
                stop = float(l[j] - TICK) if side > 0 else float(h[j] + TICK)
                out.append(sig(b, j, side, stop, "YS04_LONG" if side > 0 else "YS04_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-04", name="Gold 5-minute EMA 20/50 trend: after the cross a 1-3 candle pullback, enter at the close of the first trend-coloured candle, stop beyond it, 1:1",
    fn=ys04, ex=ys04_x, tfs=(5,), limits=Limits(3, False, False), chan="King Trade Room", video="DlWIHHtod_w", strategy=0,
    category="scalping",
    params={"ema_fast": 20, "ema_slow": 50, "pb_max": 3, "rr": 1.0, "max_trades": 3},
    assume=["Option rule: the target is 1:1 (the speaker's choice, 1:1.5 only mentioned).",
            "The trend side is the 20 EMA over (under) the 50 EMA, and the cross counts as 'already happened' when that held from the candle before the pullback began; the video gives no limit on how long after the cross the setup stays valid.",
            "The pullback is 1 to 3 consecutive candles against the trend directly before the entry candle; 'one big candle' is read as any single such candle (no size is stated).",
            "The entry candle is the first candle of the trend's colour after the pullback and must close beyond the 20 EMA (price on the green line's side); entry is the next minute's open after its close.",
            "The stop is one tick beyond the entry candle's far extreme (low for buys, high for sells): the video's wording 'the high of it' for sells, mirrored for buys.",
            "At most 3 trades a day (the video says two to three, 'at most three')."]))
