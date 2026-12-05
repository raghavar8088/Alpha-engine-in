"""YouTube 50 (gold), 4 Dec 2026 - scalping strategies XS-11..XS-12. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, YI, TICK, PIP, XExits, _cached, _last_done, _swings
from yt_engine import Limits

RECORDS = []


def _lrc(x, n):
    """TradingView linreg(x, n, 0): the end point of the least-squares line over the last n values."""
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    w = np.lib.stride_tricks.sliding_window_view(np.asarray(x, float), n)
    xs = np.arange(n, dtype=float)
    xm = xs.mean()
    slope = ((w - w.mean(axis=1, keepdims=True)) @ (xs - xm)) / ((xs - xm) ** 2).sum()
    out[n - 1:] = w.mean(axis=1) + slope * (n - 1 - xm)
    return out


# === XS-11  CoinSwitch and Nifty Technicals by AK: EMA 10 reclaim + Stochastic RSI turning, retest, break of the
#     candle's high; stop at the swing low (high), 1:2 (video PYERl-R6G_0, strategy 0) ================================

def xs11(m, B, p, cache):
    b, b15 = B[1], B[15]
    c, o, h, l = b.c, b.o, b.h, b.l
    ema = _cached(cache, ("g50_xs11_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    K, Dd = _cached(cache, ("g50_xs11_st", p["rsi_n"], p["st_n"], p["k"], p["d"]),
                    lambda: YI.stoch_rsi(c, p["rsi_n"], p["st_n"], p["k"], p["d"]))
    ema15 = _cached(cache, ("g50_xs11_ema15", p["ema"]), lambda: I.ema(b15.c, p["ema"]))
    sw = _swings(b, cache, "xs11", p["swing_n"])
    hi_sw, lo_sw = sw[0], sw[2]
    q15 = np.searchsorted(b15.i1, b.i1, "right") - 1
    n = len(c)
    pc = np.r_[np.nan, c[:-1]]
    pe = np.r_[np.nan, ema[:-1]]
    pK = np.r_[np.nan, K[:-1]]
    pD = np.r_[np.nan, Dd[:-1]]
    with np.errstate(invalid="ignore"):
        long_t = (c > o) & (c > ema) & (pc <= pe) & (K > Dd) & (pK <= pD)
        short_t = (c < o) & (c < ema) & (pc >= pe) & (K < Dd) & (pK >= pD)
    cand = []
    for side, flags in ((1, long_t), (-1, short_t)):
        for t in np.flatnonzero(flags):
            t = int(t)
            d = int(b.day[t])
            z = int(b.b1[d])
            qq = int(q15[t])
            if qq < 0 or not np.isfinite(ema15[qq]) or t >= z - 2:
                continue
            if (side > 0 and not b15.c[qq] > ema15[qq]) or (side < 0 and not b15.c[qq] < ema15[qq]):
                continue
            trig_hi, trig_lo = float(h[t]), float(l[t])
            for j in range(t + 1, min(t + 1 + p["wait"], z - 1)):
                # the trigger fails if price closes beyond the candle's far end
                if (side > 0 and c[j] < trig_lo) or (side < 0 and c[j] > trig_hi):
                    break
                pulled = (side > 0 and l[j] < l[j - 1]) or (side < 0 and h[j] > h[j - 1])
                if not pulled:
                    continue
                if (side > 0 and c[j] > trig_hi) or (side < 0 and c[j] < trig_lo):
                    break                                   # already through the trigger level: no retest left to wait for
                ist = int(b.ist0[j])
                if not ((p["s1"][0] <= ist < p["s1"][1]) or (p["s2"][0] <= ist < p["s2"][1])):
                    break
                if side > 0:
                    sl, entry = lo_sw[j], trig_hi
                    if not (np.isfinite(sl) and sl - TICK < entry):
                        break
                    stop = float(sl) - TICK
                else:
                    sl, entry = hi_sw[j], trig_lo
                    if not (np.isfinite(sl) and sl + TICK > entry):
                        break
                    stop = float(sl) + TICK
                k_exp = int(b.i1[min(j + p["wait"], z - 1)])
                s = _sig(b, j, side, stop, entry, k_exp)
                cand.append((j, side, s))
                break
    cand.sort(key=lambda x: (x[0], x[1]))
    out, last = [], -10 ** 9
    for j, side, s in cand:
        if j - last >= p["gap_bars"] or int(b.day[j]) != int(b.day[last] if last >= 0 else -1):
            out.append(s)
            last = j
    return sorted(out, key=lambda s: (s.k, s.side))


def _sig(b, j, side, stop, entry, k_exp):
    from g50_common import sig
    return sig(b, j, side, stop, "XS11_" + ("LONG" if side > 0 else "SHORT"), entry_stop=float(entry), expire_k=k_exp)


def xs11_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-11", name="Gold 1-minute close back across the 10 EMA with the Stochastic RSI turning, retest then break of "
    "that candle's high (low); stop at the swing low (high), 1:2",
    fn=xs11, ex=xs11_x, tfs=(1, 15), limits=Limits(99, False, False), chan="CoinSwitch  and Nifty Technicals by AK",
    video="PYERl-R6G_0", strategy=0, category="scalping",
    params={"ema": 10, "rsi_n": 10, "st_n": 10, "k": 3, "d": 3, "rr": 2.0, "wait": 10, "swing_n": 2,
            "gap_bars": 60, "s1": (360, 600), "s2": (900, 1440)},
    assume=[
        "The 1-minute chart is used (the first timeframe stated); the 5-minute is not coded.",
        "'Stochastic RSI turning up' is %K crossing above %D on the trigger candle's close (mirror: below for sells), "
        "settings RSI 10 / stochastic 10 / smooth K 3 / D 3 as the reading states.",
        "The trigger candle is a green (red) candle whose close is above (below) the EMA 10 while the previous close was "
        "at or on the other side of it ('closes back across').",
        "A retest is a later bar (within 10 bars of the trigger) that makes a lower low (higher high for sells) than the "
        "bar before it while price has not yet closed beyond the trigger candle; entry is a stop order at the trigger "
        "candle's high (low), placed at that bar's close and good for 10 bars; the setup dies if a close breaks the "
        "trigger candle's far end. Entries without a retest are skipped.",
        "Stop: the swing low (high) of 2-bar fractals, last one confirmed, one tick beyond (the one he calls better); a "
        "setup whose swing point is not beyond the entry level is skipped.",
        "Target 1:2, the one his buy example uses; no partial or trail is coded (stated but with no rule for the trail).",
        "The 15-minute trend filter is read as the last completed 15-minute close above (below) its own EMA 10 for "
        "buys (sells), since the video does not name the level.",
        "Session: 06:00-10:00 and 15:00-24:00 IST, using the IST clock as the video gives IST times (no DST); tested at "
        "the bar where the order is placed.",
        "'About one trade an hour' is coded as signals at least 60 one-minute bars apart within a day, with no daily cap "
        "(Limits(99)).",
        "A gold pip is PIP ($0.10); no pip-based number is used, a tick (0.01) is the stop buffer.",
    ]))


# === XS-12  CoinSwitch and Nifty Technicals by AK: 1-minute rejection off the Linear Regression Curve (21) / EMA 21 in
#     the 15-minute trend direction; stop beyond the LRC, 1:1 (video a1fQlYNsO84, strategy 0) =========================

def xs12(m, B, p, cache):
    b, b15 = B[1], B[15]
    c, h, l = b.c, b.h, b.l
    lrc = _cached(cache, ("g50_xs12_lrc", 1, p["lrc_n"]), lambda: _lrc(c, p["lrc_n"]))
    ema = _cached(cache, ("g50_xs12_ema", 1, p["ema"]), lambda: I.ema(c, p["ema"]))
    lrc15 = _cached(cache, ("g50_xs12_lrc", 15, p["lrc_n"]), lambda: _lrc(b15.c, p["lrc_n"]))
    ema15 = _cached(cache, ("g50_xs12_ema", 15, p["ema"]), lambda: I.ema(b15.c, p["ema"]))
    q15 = np.searchsorted(b15.i1, b.i1, "right") - 1
    qs = np.maximum(q15, 1)
    with np.errstate(invalid="ignore"):
        bear15 = (q15 >= 1) & (lrc15[qs] < lrc15[qs - 1]) & (ema15[qs] > lrc15[qs])
        bull15 = (q15 >= 1) & (lrc15[qs] > lrc15[qs - 1]) & (ema15[qs] < lrc15[qs])
        pl = np.r_[np.nan, lrc[:-1]]
        pe = np.r_[np.nan, ema[:-1]]
        bear1 = (lrc < ema) & (lrc < pl) & (ema < pe)
        bull1 = (lrc > ema) & (lrc > pl) & (ema > pe)
        # rejection: the candle trades through the line and closes back on the trend's side
        rej_dn = ((h >= lrc) & (c < lrc)) | ((h >= ema) & (c < ema))
        rej_up = ((l <= lrc) & (c > lrc)) | ((l <= ema) & (c > ema))
        short_f = bear15 & bear1 & rej_dn & (lrc + TICK > c)
        long_f = bull15 & bull1 & rej_up & (lrc - TICK < c)
    out = []
    for side, flags, state in ((-1, short_f, bear1), (1, long_f, bull1)):
        idx = np.flatnonzero(flags)
        last_run_end = -1
        for j in idx:
            j = int(j)
            d = int(b.day[j])
            if j >= int(b.b1[d]) - 1:
                continue
            # one trade per run of the 1-minute LRC/EMA state: skip if a signal was already taken in this run
            a = int(b.b0[d])
            r0 = j
            while r0 > a and state[r0 - 1] and (lrc[r0 - 1] < ema[r0 - 1]) == (lrc[j] < ema[j]):
                r0 -= 1
            if last_run_end >= r0 and last_run_end <= j:
                continue
            last_run_end = j
            stop = float(lrc[j]) + TICK if side < 0 else float(lrc[j]) - TICK
            out.append(_sig12(b, j, side, stop))
    return sorted(out, key=lambda s: (s.k, s.side))


def _sig12(b, j, side, stop):
    from g50_common import sig
    return sig(b, j, side, stop, "XS12_" + ("LONG" if side > 0 else "SHORT"))


def xs12_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-12", name="Gold 1-minute rejection off the Linear Regression Curve (21) or EMA 21 in the 15-minute LRC/EMA "
    "trend; stop beyond the LRC, 1:1",
    fn=xs12, ex=xs12_x, tfs=(1, 15), limits=Limits(99, False, False), chan="CoinSwitch  and Nifty Technicals by AK",
    video="a1fQlYNsO84", strategy=0, category="scalping",
    params={"lrc_n": 21, "ema": 21, "rr": 1.0},
    assume=[
        "The Linear Regression Curve (21) is TradingView's linreg(close, 21, 0): the end point of a least-squares line "
        "over the last 21 closes, computed on both the 1-minute and 15-minute charts.",
        "15-minute trend: bearish = the last completed 15-minute LRC below its previous value (pointing down) with the "
        "15-minute EMA 21 above it; bullish is the mirror (the buy side is coded as the mirror, as the video says).",
        "1-minute state: for sells the LRC is below the EMA and both are lower than on the previous bar ('both pointing "
        "down'); buys mirror it.",
        "Rejection = the candle trades through the LRC or the EMA 21 (high at or above the line for sells) and closes "
        "back on the trend's side of it (below for sells); entry at that candle's close (next minute's open).",
        "Stop: the first place stated, one tick beyond the LRC at the signal candle; a signal whose LRC stop is not "
        "beyond the close is skipped. Exit: 1:1 (the first stated); no trail is coded.",
        "'Preferably one trade per crossover' is coded as one trade per run of the 1-minute LRC-below-EMA (above) state "
        "within a gold day; no daily cap (Limits(99)), any time of day (the video gives none).",
        "A gold pip is PIP ($0.10); no pip-based number is used, a tick (0.01) is the stop buffer.",
    ]))
