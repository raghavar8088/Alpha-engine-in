"""YouTube 100 (gold), 6 Dec 2026 - intraday, breakout and scalping strategies YI-03, YB-05, YS-09 and YS-10. Each block
codes one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app
shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _atr, _cached, _nearest_beyond, _pivot_lists, _swings, sig
from yt_engine import Limits

RECORDS = []


# === YI-03  Amar Bhatia: 15-minute Heikin Ashi doji reversal; the next candle opens at its low, buy its high break,
#     stop at the doji low, trail, out on the first red Heikin Ashi candle (video 3lQtfqba7tY, strategy 0) ============

def _yi03_arr(b, cache):
    return _cached(cache, ("g100_yi03_ha", 15), lambda: I.ha_ohlc(b))


def yi03(m, B, p, cache):
    b = B[15]
    ho, hh, hl, hc = _yi03_arr(b, cache)
    rg = hh - hl
    ok = rg > 0
    body = np.abs(hc - ho)
    doji = ok & (body <= p["doji_body_frac"] * rg)
    red = hc < ho
    grn = hc > ho
    open_low = ok & ((ho - hl) <= p["open_tol_frac"] * rg)
    open_high = ok & ((hh - ho) <= p["open_tol_frac"] * rg)
    nf = p["fall_bars"]
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        for jd in range(j0 + nf, z - 2):
            if not doji[jd]:
                continue
            up = bool(np.all(red[jd - nf:jd]))
            dn = bool(np.all(grn[jd - nf:jd]))
            if not (up or dn):
                continue
            for jn in (jd + 1, jd + 2):                    # the video waits one more candle if the first fails
                if jn >= z - 1:                            # the order needs the next bar in the same day
                    break
                if up and open_low[jn] and hh[jn] > hl[jd]:
                    out.append(sig(b, jn, 1, float(hl[jd]), "YI03_LONG", entry_stop=float(hh[jn]),
                                   expire_k=int(b.i1[jn + 1])))
                    break
                if dn and open_high[jn] and hl[jn] < hh[jd]:
                    out.append(sig(b, jn, -1, float(hh[jd]), "YI03_SHORT", entry_stop=float(hl[jn]),
                                   expire_k=int(b.i1[jn + 1])))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def yi03_x(m, B, p, cache):
    b = B[15]
    ho, hh, hl, hc = _yi03_arr(b, cache)
    # no fixed target: out at the next open after the first red (long) / green (short) Heikin Ashi candle; the stop
    # trails the last completed Heikin Ashi candle's low (high) and only moves in the trade's favour
    return XExits(target_r=None, xbars=b, xlong=hc < ho, xshort=hc > ho, trail=("level", b, hl, hh))


RECORDS.append(dict(
    sid="YI-03", name="Gold 15-minute Heikin Ashi doji reversal: a doji after a fall, the next candle opens at its low, "
    "buy its high break; stop at the doji low, trailed, out on the first red Heikin Ashi candle (shorts mirrored)",
    fn=yi03, ex=yi03_x, tfs=(15,), limits=Limits(99, False, False), chan="Stock Investment Academy by Amar Bhatia Sir",
    video="3lQtfqba7tY", strategy=0, category="intraday",
    params={"doji_body_frac": 0.10, "open_tol_frac": 0.05, "fall_bars": 3},
    assume=[
        "A Heikin Ashi doji is a candle whose body is at most 10% of its Heikin Ashi range (the video gives no size).",
        "'Open equals low' (high for shorts) is a Heikin Ashi open within 5% of the candle's range of its low (high); "
        "the video leaves the tolerance open.",
        "'The bottom of a fall' is at least 3 red Heikin Ashi candles in a row just before the doji, inside the same "
        "gold day (3 green for the top).",
        "If the first candle after the doji fails the open = low test, one more candle is tested against the same "
        "doji (the video's 'wait for one more candle'), then the setup is dropped.",
        "The buy order rests at the high of the open = low candle for the next bar only (the video gives no expiry); "
        "that high is a real price because a candle with open at its low has a Heikin Ashi high equal to the real high.",
        "The stop is the Heikin Ashi low of the doji (the displayed doji low), the short stop its Heikin Ashi high.",
        "'Trail the stop up' is read as the stop following the last completed Heikin Ashi candle's low (high for "
        "shorts), only in the trade's favour; the exit is at the next open after the first red (green for shorts) "
        "Heikin Ashi candle, the mirror being implied.",
        "The video gives no session and no trade limit: any hour of the gold day, one position at a time, no daily "
        "cap; the 15-minute chart is used, as for intraday.",
    ]))


# === YB-05  The Brain Titans: single-candle opening range on 5 minutes, close outside, retest, entry at the retest
#     candle's high, stop under it, 2R (video U-0rGsmIraE, strategy 0) ===============================================

def yb05(m, B, p, cache):
    b = B[5]
    atr = _atr(b, cache, 5, 14)
    ist0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        if z - j0 < 4:
            continue
        rel = (ist0[j0:z] - p["open_ist"]) % 1440
        sel = np.flatnonzero((rel >= p["skip_min"]) & (rel < p["skip_min"] + p["range_search_min"])) + j0
        jr = -1
        for j in sel:
            j = int(j)
            if j >= 1 and np.isfinite(atr[j - 1]) and (b.h[j] - b.l[j]) <= p["normal_atr_mult"] * atr[j - 1]:
                jr = j
                break
        if jr < 0:
            continue
        hi, lo = float(b.h[jr]), float(b.l[jr])
        st = {1: None, -1: None}                           # the breakout bar of a side; -1 once finished
        for j in range(jr + 1, z - 1):
            c, o = float(b.c[j]), float(b.o[j])
            for side in (1, -1):
                lvl = hi if side > 0 else lo
                if st[side] is None:
                    if (c - lvl) * side > 0:
                        st[side] = j
                    continue
                if st[side] == -1:
                    continue
                if j - st[side] > p["retest_bars"] or (c - lvl) * side <= 0:
                    st[side] = -1                          # no retest in time, or closed back inside: no trade
                    continue
                touched = (float(b.l[j]) <= lvl) if side > 0 else (float(b.h[j]) >= lvl)
                if touched and (c - o) * side > 0:
                    if side > 0:
                        stop, ent = float(b.l[j]) - TICK, float(b.h[j])
                    else:
                        stop, ent = float(b.h[j]) + TICK, float(b.l[j])
                    out.append(sig(b, j, side, stop, "YB05_" + ("LONG" if side > 0 else "SHORT"), entry_stop=ent,
                                   expire_k=int(b.i1[j + 1]), info={"range_hi": hi, "range_lo": lo}))
                    st[side] = -1
    return sorted(out, key=lambda s: (s.k, s.side))


def yb05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-05", name="Gold 5-minute single-candle opening range from 09:15 IST: the first normal candle after 10 "
    "minutes is the range, a close outside, a retest candle, stop order at its high; stop under it, 1:2 (shorts mirrored)",
    fn=yb05, ex=yb05_x, tfs=(5,), limits=Limits(1), chan="The Brain Titans", video="U-0rGsmIraE", strategy=0,
    category="breakout",
    params={"open_ist": T(9, 15), "skip_min": 10, "rr": 2.0, "normal_atr_mult": 1.5, "range_search_min": 60,
            "retest_bars": 12},
    assume=[
        "The session open is the Indian market's 09:15 IST (the video shows Indian indices), kept as the same clock "
        "window on gold; IST has no daylight saving so the IST clock is used.",
        "The 5-minute chart is used (the video's first choice; 3 minutes is its stated maximum alternative).",
        "A normal-size candle is one whose range (wicks included) is at most 1.5 times the 14-bar ATR of the bar before "
        "it (the video gives no size for an oversized candle); the range is the first such candle that starts at least "
        "10 minutes after the open, searched for 60 minutes only, else no trade that day.",
        "'Closes fully outside the range' is a candle close beyond the range high (low); a later close back inside "
        "before the retest cancels that side.",
        "The retest candle is a candle after the breakout whose low (high) trades back to the range edge and that "
        "closes in the trade's direction (bullish for longs, bearish for shorts), within 12 bars (one hour) of the "
        "breakout; no retest in that time means no trade, as the video says.",
        "The entry is a stop order at the retest candle's high (low), standing for the next bar only; the stop is one "
        "tick beyond the retest candle's other end; the target is exactly 2R, the video's 'at least'.",
        "The video gives no trade limit: one trade a day; the higher-timeframe resistance check is not coded (the "
        "video gives no way to find the level).",
    ]))


# === YS-09  XAUUSD STRATEGY: 5-minute EMA 50 trend flip, a long stay, a close through, entry on the retest, stop past
#     the last swing (option A), target the next swing (video AhKc6JzH6q4, strategy 0) ===============================

def _ys09_ema(b, cache, n):
    return _cached(cache, ("g100_ys09_ema", 5, n), lambda: I.ema(b.c, n))


def ys09(m, B, p, cache):
    b = B[5]
    ema = _ys09_ema(b, cache, p["ema"])
    c, h, l = b.c, b.h, b.l
    nb = len(c)
    below = np.zeros(nb, np.int64)                          # bars in a row closed below / above the EMA up to bar j
    above = np.zeros(nb, np.int64)
    for j in range(p["ema"], nb):
        below[j] = below[j - 1] + 1 if c[j] < ema[j] else 0
        above[j] = above[j - 1] + 1 if c[j] > ema[j] else 0
    sw = _swings(b, cache, 5, p["swing_n"])
    hs, ls = _pivot_lists(b, cache, 5, p["swing_n"])
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        for jf in range(max(j0, p["ema"] + 1), z - 1):
            side = 0
            if c[jf] > ema[jf] and below[jf - 1] >= p["stay_bars"]:
                side = 1
            elif c[jf] < ema[jf] and above[jf - 1] >= p["stay_bars"]:
                side = -1
            if side == 0:
                continue
            for j in range(jf + 1, min(z, jf + 1 + p["retest_bars"])):
                if (c[j] - ema[j]) * side <= 0:             # closed back through the EMA: the flip failed
                    break
                touched = (l[j] <= ema[j]) if side > 0 else (h[j] >= ema[j])
                if not touched:
                    continue
                if side > 0:
                    lastsw = sw[2][j]
                    stop = min(float(lastsw) if np.isfinite(lastsw) else np.inf, float(l[j])) - TICK
                else:
                    lastsw = sw[0][j]
                    stop = max(float(lastsw) if np.isfinite(lastsw) else -np.inf, float(h[j])) + TICK
                risk = (float(c[j]) - stop) * side
                if risk > 0:
                    tgt = _nearest_beyond(hs if side > 0 else ls, j, float(c[j]), side, risk, p["swing_lookback_bars"])
                    if np.isfinite(tgt):
                        out.append(sig(b, j, side, float(stop), "YS09_" + ("LONG" if side > 0 else "SHORT"),
                                       target_px=float(tgt)))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def ys09_x(m, B, p, cache):
    return XExits(target_r=None)                            # the target is the next swing (target_px)


RECORDS.append(dict(
    sid="YS-09", name="Gold 5-minute EMA 50 trend flip: a long stay on one side, a close through, a retest of the EMA, "
    "in at the retest candle's close; stop past the last swing, target the next swing",
    fn=ys09, ex=ys09_x, tfs=(5,), limits=Limits(99, False, False), chan="XAUUSD STRATEGY", video="AhKc6JzH6q4",
    strategy=0, category="scalping",
    params={"ema": 50, "stay_bars": 24, "retest_bars": 12, "swing_n": 2, "swing_lookback_bars": 288},
    assume=[
        "Option rule: the video offers two stops with no default ('pick one'); its examples use both, so the first "
        "stated is taken, option A, beyond the last structure high (low); option B (just beyond the EMA) is not coded.",
        "'A long stay' is at least 24 consecutive 5-minute closes (2 hours) on one side of the EMA 50 just before the "
        "bar that closes through it; the video gives no length.",
        "The flip is the first close on the other side of the EMA after that stay; the retest is the first later bar "
        "within 12 bars (1 hour) whose range trades back to the EMA while it still closes on the new side (a 'dip back "
        "that holds'); a close back through the EMA first, or no retest in time, means no trade.",
        "The entry is at the retest bar's close (a market order at the next open); the video names no entry candle.",
        "The last structure low (high) is the last confirmed 2-bar-each-side swing; the stop is one tick beyond the "
        "lower (higher) of that swing and the retest bar's extreme, so it is always beyond the entry.",
        "The target is the nearest confirmed swing high (low) in the trade's direction at least 1R from the entry "
        "within the last 288 bars (24 hours, the 'overnight high'); with no such swing there is no trade.",
        "No hours are set (Asian flips are only 'weaker', not excluded), no trade limit: one position at a time, no "
        "daily cap; a trade with neither target nor stop ends at the gold day's end.",
    ]))


# === YS-10  Strategic Stocks: the 5 EMA alert candle, a break of its high (low), 5-bar stop, 3.5R long / 5R short,
#     flat at 15:00 IST (video t_rYFyWQZ_w, strategy 0) ===============================================================

def _ys10_vol(m, b, cache, n):
    def calc():
        v = np.nan_to_num(np.asarray(m.vol, float), nan=0.0)
        cs = np.r_[0.0, np.cumsum(v)]
        bv = cs[b.i1 + 1] - cs[b.i0]
        s = np.cumsum(np.r_[0.0, bv])
        avg = np.full(len(bv), np.nan)
        avg[n - 1:] = (s[n:] - s[:-n]) / n
        return bv, avg
    return _cached(cache, ("g100_ys10_vol", 5, n), calc)


def ys10(m, B, p, cache):
    b = B[5]
    ema = _cached(cache, ("g100_ys10_ema", 5, p["ema"]), lambda: I.ema(b.c, p["ema"]))
    bv, avg = _ys10_vol(m, b, cache, p["vol_avg_bars"])
    ist0 = np.asarray(b.ist0, np.int64)
    nb5 = p["stop_bars"]
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        for j in range(max(j0, nb5 - 1), z - 1):
            if not (p["from_ist"] <= ist0[j] < p["exit_ist"] - 5) or not np.isfinite(ema[j]):
                continue
            expire = int(b.i1[j + 1])
            if b.h[j] < ema[j]:                              # a candle clear of the EMA below it: the long alert
                stop = float(np.min(b.l[j - nb5 + 1:j + 1]))
                if float(b.h[j]) > stop:
                    out.append(sig(b, j, 1, stop, "YS10_LONG", entry_stop=float(b.h[j]), expire_k=expire,
                                   target_px=float(b.h[j]) + p["rr_long"] * (float(b.h[j]) - stop)))
            elif b.l[j] > ema[j]:                            # clear of the EMA above it: the short alert
                if np.isfinite(avg[j]) and bv[j] > avg[j]:
                    stop = float(np.max(b.h[j - nb5 + 1:j + 1]))
                    if float(b.l[j]) < stop:
                        out.append(sig(b, j, -1, stop, "YS10_SHORT", entry_stop=float(b.l[j]), expire_k=expire,
                                       target_px=float(b.l[j]) - p["rr_short"] * (stop - float(b.l[j]))))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys10_x(m, B, p, cache):
    b = B[5]
    late = (np.asarray(b.ist0, np.int64) >= p["exit_ist"] - 5) | (np.asarray(b.ist0, np.int64) < 210)
    # each side's 3.5R / 5R is its signal's target_px; out at the open after the 14:55-15:00 bar closes
    return XExits(target_r=None, xbars=b, xlong=late, xshort=late)


RECORDS.append(dict(
    sid="YS-10", name="Gold 5-minute 5 EMA alert candle: a candle clear of the EMA, buy its high break (sell its low "
    "break on a volume above average), stop at the 5-bar extreme, 3.5R long / 5R short, flat at 15:00 IST",
    fn=ys10, ex=ys10_x, tfs=(5,), limits=Limits(99, False, False), chan="Strategic Stocks", video="t_rYFyWQZ_w",
    strategy=0, category="scalping",
    params={"ema": 5, "stop_bars": 5, "rr_long": 3.5, "rr_short": 5.0, "vol_avg_bars": 20, "from_ist": T(9, 0),
            "exit_ist": T(15, 0)},
    assume=[
        "Option rule (EMA period): the title says 5 and one remark says 'three period'; the first stated, 5, is used.",
        "Option rule (stop): the video says both a fixed 1% and the highest high of five bars; the 5-bar rule, the one "
        "its settings list as the stop, is used and the 1% is not coded.",
        "The alert candle for a long is a candle whose high is below the 5 EMA (clear of it, under it); for a short a "
        "candle whose low is above the EMA; the video says only 'does not touch the EMA'.",
        "The break order is a stop order at the alert candle's high (low) that stands for the next 5-minute bar only "
        "(the video gives no validity).",
        "The 5-bar stop is the lowest low (long) or highest high (short) of the five bars ending with the alert candle; "
        "the video states only the highest high, so the long side is its mirror.",
        "The short needs the alert candle's volume above its 20-bar average (the video gives no length); volume is "
        "the data's volume proxy; longs need no volume.",
        "The RSI filter (50 for shorts, 100 for buys, as spoken) cannot be used as stated and is not coded.",
        "The 09:00 start and the 15:00 exit are Indian clock times (the backtest was on Indian gold futures), kept as "
        "the same IST window on gold: no entry before 09:00 IST, an open trade closed at the open after the bar that ends at 15:00 IST (the exit is flagged on bar closes).",
        "The 3.5R / 5R targets are fixed prices worked from the stop order's price and the stop (the order fills there).",
        "The video gives no trade limit: one position at a time, no daily cap.",
    ]))
