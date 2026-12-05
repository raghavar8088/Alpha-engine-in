"""YouTube 50 (gold), 5 Dec 2026 - scalping strategies XS-15..XS-17. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import datetime as _dt

import numpy as np

from g50_common import I, TICK, T, XExits, _cached, _last_done, bear_engulf, bull_engulf, sig
from yt_engine import Limits

RECORDS = []


def _next_ok(b, j) -> bool:
    """An order after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


def _roll_min(x, n, fn):
    """Rolling min / max of the n values ending at each index (NaN before n values exist), vectorised."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        w = np.lib.stride_tricks.sliding_window_view(x, n)
        out[n - 1:] = fn(w, axis=1)
    return out


# === XS-15  The Sisodiya Trades: 1-minute wick-liquidity scalp: the next candle takes the wick's low and closes inside
#     the wick, enter as its high breaks, stop below it, 1:3 (video MCnRBtcccE8, strategy 0) ========================

def xs15(m, B, p, cache):
    b = B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    tick = TICK * p["buf_ticks"]
    ao, ah, al, ac = o[:-1], h[:-1], l[:-1], c[:-1]       # candle A = the bar before B
    bo, bh, bl, bc = o[1:], h[1:], l[1:], c[1:]
    same = b.day[1:] == b.day[:-1]
    bot = np.minimum(ao, ac)                              # A's body bottom / top: the wick areas end there
    top = np.maximum(ao, ac)
    with np.errstate(invalid="ignore"):
        long_ok = same & (bot - al >= p["min_wick_ticks"] * TICK) & (bl < al) & (bc >= al) & (bc <= bot)
        short_ok = same & (ah - top >= p["min_wick_ticks"] * TICK) & (bh > ah) & (bc <= ah) & (bc >= top)
    out = []
    for side, ok in ((1, long_ok), (-1, short_ok)):
        for r in np.flatnonzero(ok):
            j = int(r) + 1                                # B's index
            if j + 1 >= N or b.day[j + 1] != b.day[j]:
                continue
            e = min(j + p["valid_bars"], N - 1)
            while b.day[e] != b.day[j]:
                e -= 1
            if side > 0:
                out.append(sig(b, j, 1, float(l[j]) - tick, "XS15_LONG", entry_stop=float(h[j]) + tick,
                               expire_k=int(b.i1[e])))
            else:
                out.append(sig(b, j, -1, float(h[j]) + tick, "XS15_SHORT", entry_stop=float(l[j]) - tick,
                               expire_k=int(b.i1[e])))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs15_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-15", name="Gold 1-minute wick-liquidity scalp: the next candle takes a candle's wick and closes inside it, "
    "enter as its high (low) breaks, stop beyond it, 1:3", fn=xs15, ex=xs15_x, tfs=(1,), limits=Limits(99, False, False),
    chan="The Sisodiya Trades", video="MCnRBtcccE8", strategy=0, category="scalping",
    params={"rr": 3.0, "min_wick_ticks": 1, "buf_ticks": 1, "valid_bars": 3},
    assume=[
        "The higher-timeframe area filter the video prefers (daily candle liquidity, a Fibonacci area, a 'pending level') is set up in a different video and is not coded: the trigger is the 1-minute wick sweep alone, as this video states it, so it fires anywhere on the chart, at any hour.",
        "The minimum wick size is not stated: the neutral reading is any wick at all, so candle A needs a lower (upper) wick of at least one tick (0.01) between its low and its body.",
        "'Closes inside the wick area' is coded as candle B trading below A's low (above A's high for sells) and closing between A's low and the bottom of A's body (between the top of A's body and A's high for sells); B's colour does not matter, as the video says.",
        "'Enter as that candle's high is broken' is a stop order one tick above B's high (one tick below B's low for sells); the video gives no buffer or expiry, so the order is good for the 3 minutes after B (within the gold day) and then lapses.",
        "The stop is one tick below B's low (above B's high for sells), reading 'below the candle that took the liquidity' as that candle, not the wick's origin; the target is 1:3, the video's usual choice (1:2 and 1:4 are left to the trader).",
        "Re-entry 'only after the liquidity is taken again' follows from the setup itself, since every trade needs a new sweep candle; there is no daily cap or stop-after-loss rule in the video, so the book takes any number a day, one position at a time.",
    ]))


# === XS-16  trader misterius: 1-minute EMA 200 side, candle in the outer Bollinger (25, 2) zone, Stochastic (10, 3, 3)
#     cross out of the extreme, stop at the (25, 3) band, 1:1.5 (video y1yvfBjgOPU, strategy 0) =====================

def xs16(m, B, p, cache):
    b = B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    n = p["bb_n"]
    ema = _cached(cache, ("g50_xs16_ema", p["ema_n"]), lambda: I.ema(c, p["ema_n"]))

    def bands():
        mid = I.sma(c, n)
        sd = np.full(N, np.nan)
        if N >= n:
            sd[n - 1:] = np.lib.stride_tricks.sliding_window_view(c, n).std(axis=1)
        return mid, sd
    mid, sd = _cached(cache, ("g50_xs16_bb", n), bands)

    def stoch():
        lo = _roll_min(l, p["st_k"], np.min)
        hi = _roll_min(h, p["st_k"], np.max)
        with np.errstate(invalid="ignore", divide="ignore"):
            raw = np.where(hi > lo, 100 * (c - lo) / (hi - lo), 50.0)
        raw = np.where(np.isfinite(raw), raw, 50.0)
        K = I.sma(raw, p["st_smooth"])
        D = I.sma(np.where(np.isfinite(K), K, 50.0), p["st_d"])
        return K, D
    K, D = _cached(cache, ("g50_xs16_st", p["st_k"], p["st_smooth"], p["st_d"]), stoch)
    w = p["window"]
    pk = np.r_[np.nan, K[:-1]]
    pd_ = np.r_[np.nan, D[:-1]]
    with np.errstate(invalid="ignore"):
        up = (K > D) & (pk <= pd_)
        dn = (K < D) & (pk >= pd_)
        lo2 = mid - p["k_inner"] * sd
        hi2 = mid + p["k_inner"] * sd
        in_low = (l <= lo2).astype(np.int64)
        in_high = (h >= hi2).astype(np.int64)
        os_ = (D <= p["os"]).astype(np.int64)
        ob_ = (D >= p["ob"]).astype(np.int64)

    def win(x):                       # any True among the w bars ending at each bar
        cs = np.r_[0, np.cumsum(x)]
        idx = np.arange(N)
        return (cs[idx + 1] - cs[np.maximum(idx + 1 - w, 0)]) > 0
    zone_l, zone_h, ext_l, ext_h = win(in_low), win(in_high), win(os_), win(ob_)
    with np.errstate(invalid="ignore"):
        long_ok = up & zone_l & ext_l & (c > ema) & (c > o) & (mid - p["k_outer"] * sd < c)
        short_ok = dn & zone_h & ext_h & (c < ema) & (c < o) & (mid + p["k_outer"] * sd > c)
    out = []
    for side, ok in ((1, long_ok), (-1, short_ok)):
        for j in np.flatnonzero(ok):
            j = int(j)
            if not _next_ok(b, j):
                continue
            stop = float(mid[j] - side * p["k_outer"] * sd[j])
            if side * (c[j] - stop) <= 0:
                continue
            out.append(sig(b, j, side, stop, "XS16_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": float(side * (c[j] - stop))}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs16_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-16", name="Gold 1-minute EMA 200 side, candle in the outer Bollinger (25, 2) zone, Stochastic (10, 3, 3) "
    "cross out of the extreme with a candle of the trade's colour; stop at the 3-deviation band, 1:1.5",
    fn=xs16, ex=xs16_x, tfs=(1,), limits=Limits(99, False, False), chan="trader misterius", video="y1yvfBjgOPU",
    strategy=0, category="scalping",
    params={"ema_n": 200, "bb_n": 25, "k_inner": 2.0, "k_outer": 3.0, "st_k": 10, "st_smooth": 3, "st_d": 3,
            "rr": 1.5, "os": 20, "ob": 80, "window": 3},
    assume=[
        "The first Bollinger band uses TradingView's default deviation of 2 (the video says only 'default' and sets length 25); the second is (25, 3); both are on closes with a population standard deviation, as TradingView draws them.",
        "'The candle enters the lower (upper) area' is coded as the candle's low (high) reaching the 2-deviation band or beyond; the video says the candle enters the two outer lines without saying whether it must pass the 3-deviation band.",
        "The Stochastic's overbought / oversold levels are TradingView's default 20 and 80 (the video shows them on screen without saying them), tested on the %D signal line, which the video calls the signal line.",
        "How far back the extreme may lie is not said: the 2-deviation touch and the oversold (overbought) %D may fall on the signal candle or either of the 2 candles before it (a 3-candle window), and %K must cross %D on the signal candle itself.",
        "The signal candle is the one on which %K crosses %D; it must close on the EMA 200's side (above for buys, below for sells), be bullish (bearish), and close inside the 3-deviation band; the entry is the next minute's open after it closes.",
        "The stop is placed at the 3-deviation band's value on the signal candle, the target is 1:1.5 of the distance from the fill to the stop; the optional break-even ladder is not coded, and with no session, daily cap or stop rule in the video the book takes any number of trades a day, one position at a time.",
    ]))


# === XS-17  XAUUSD STRATEGY: London / New York open pullback: 1h and 15m EMA 50 / 200 agree, 15m EMA 50 touch, 5m 60%
#     wick or engulfing; stop past 3 candles + 50 cents, $3 partial, 2R (video qXelaVMAx44, strategy 0) ============

def _uk_minutes(t0):
    """UK clock minute of the day at each UTC second: GMT, plus one hour from the last Sunday of March 01:00 UTC to
    the last Sunday of October 01:00 UTC (UK daylight saving)."""
    t0 = np.asarray(t0, np.int64)
    yrs = np.unique(t0.astype("datetime64[s]").astype("datetime64[Y]").astype(int) + 1970)

    def last_sunday(y, mo):
        d = _dt.date(y, mo, 31)
        d -= _dt.timedelta(days=(d.weekday() + 1) % 7)
        return int(_dt.datetime(d.year, d.month, d.day, 1, tzinfo=_dt.timezone.utc).timestamp())
    off = np.zeros(len(t0), np.int64)
    for y in yrs:
        y = int(y)
        off[(t0 >= last_sunday(y, 3)) & (t0 < last_sunday(y, 10))] = 3600
    return ((t0 + off) // 60) % 1440


def xs17(m, B, p, cache):
    b, b15, b60 = B[5], B[15], B[60]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    e15 = _cached(cache, ("g50_xs17_e15", p["ema_f"], p["ema_s"]),
                  lambda: (I.ema(b15.c, p["ema_f"]), I.ema(b15.c, p["ema_s"])))
    e60 = _cached(cache, ("g50_xs17_e60", p["ema_f"], p["ema_s"]),
                  lambda: (I.ema(b60.c, p["ema_f"]), I.ema(b60.c, p["ema_s"])))
    q15 = np.searchsorted(b15.i1, b.i1, "right") - 1      # the last 15-minute / 1-hour bar completed by each bar
    q60 = np.searchsorted(b60.i1, b.i1, "right") - 1
    ok_q = (q15 >= 0) & (q60 >= 0)
    q15c, q60c = np.maximum(q15, 0), np.maximum(q60, 0)
    f15, s15, f60, s60 = e15[0][q15c], e15[1][q15c], e60[0][q60c], e60[1][q60c]
    with np.errstate(invalid="ignore"):
        up = ok_q & (f15 > s15) & (f60 > s60)
        dn = ok_q & (f15 < s15) & (f60 < s60)
    uk = _uk_minutes(b.t0)
    ny = np.asarray(b.ny0, np.int64)
    lon = (uk >= p["lon_from"]) & (uk < p["lon_to"])
    nyw = (ny >= p["ny_from"]) & (ny < p["ny_to"])
    rg = h - l
    with np.errstate(invalid="ignore"):
        lwick = (np.minimum(o, c) - l) >= p["wick"] * rg
        uwick = (h - np.maximum(o, c)) >= p["wick"] * rg
        touch = (l <= f15) & (h >= f15)
        ptouch = np.r_[False, touch[:-1]] & np.r_[False, b.day[1:] == b.day[:-1]]
    near = touch | ptouch
    low3 = np.full(N, np.nan)
    high3 = np.full(N, np.nan)
    if N >= 3:
        low3[2:] = np.minimum(np.minimum(l[2:], l[1:-1]), l[:-2])
        high3[2:] = np.maximum(np.maximum(h[2:], h[1:-1]), h[:-2])
    d3 = np.r_[False, False, (b.day[2:] == b.day[:-2])]
    cand = np.flatnonzero((lon | nyw) & near & d3 & (rg > 0) & (up | dn))
    out = []
    used = set()
    for j in cand:
        j = int(j)
        if not _next_ok(b, j):
            continue
        sess = (int(b.day[j]), 0 if lon[j] else 1)
        if sess in used:
            continue
        side = 0                                          # a wick trigger touches the EMA itself; an engulfing may
        if up[j] and ((lwick[j] and touch[j]) or bull_engulf(b, j)):    # have touched on its pullback bar (j-1)
            side = 1
        elif dn[j] and ((uwick[j] and touch[j]) or bear_engulf(b, j)):
            side = -1
        if side == 0:
            continue
        stop = float(low3[j] - p["buffer"]) if side > 0 else float(high3[j] + p["buffer"])
        dist = side * (float(c[j]) - stop)
        if dist <= 0 or dist > p["max_stop"]:
            continue
        used.add(sess)
        out.append(sig(b, j, side, stop, "XS17_" + ("LONG" if side > 0 else "SHORT"),
                       info={"stop_dist": dist, "partial_px": float(c[j]) + side * p["tp1"]}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs17_x(m, B, p, cache):
    return XExits(target_r=p["rr"], partial_px=True)


RECORDS.append(dict(
    sid="XS-17", name="Gold London / New York open pullback: 1h and 15m EMA 50/200 agree, 15m EMA 50 touch, 5-minute "
    "60% wick or engulfing at the close; stop past 3 candles + 50 cents, $3 partial, 2R",
    fn=xs17, ex=xs17_x, tfs=(5, 15, 60), limits=Limits(2, False, False), chan="XAUUSD STRATEGY", video="qXelaVMAx44",
    strategy=0, category="scalping",
    params={"ema_f": 50, "ema_s": 200, "wick": 0.6, "buffer": 0.5, "max_stop": 12.0, "tp1": 3.0, "rr": 2.0,
            "lon_from": T(8, 0), "lon_to": T(11, 0), "ny_from": T(8, 30), "ny_to": T(11, 30)},
    assume=[
        "London's 08:00-11:00 is read on the UK clock, including UK daylight saving (BST from the last Sunday of March to the last Sunday of October, computed from each bar's UTC time), so it is not always 03:00-06:00 New York; New York's 08:30-11:30 uses the New York clock (b.ny0, which follows US daylight saving). A trigger bar counts when it starts inside a window.",
        "Trend uses only completed 1-hour and 15-minute bars (the last bar finished by the trigger bar's close): both EMA 50 above EMA 200 for buys, both below for sells; 'touch' is the 5-minute trigger bar's range (or the bar before it, for an engulfing's pullback candle) containing the last completed 15-minute EMA 50.",
        "The 60% wick is the lower (upper) wick of at least 60% of the candle's full high-low range, for buys (sells), of either colour; the engulfing is the helpers' body engulfing of the previous bar; entry is the next minute's open, which is the trigger bar's close.",
        "The stop is 50 cents beyond the lowest low (highest high) of the trigger bar and the two before it; for the $12 skip rule its distance is measured from the trigger bar's close, which the market fill is next to (a stop over $12 away is skipped and the session stays open to a later trigger).",
        "The engine books a partial as half the position: the video's 60% at $3 is coded as half, with the stop moved to the entry, the rest at 2R; $3 is measured from the trigger bar's close, which the market fill is next to.",
        "Only the one-trade-per-session and two-trades-a-day limits are coded; the video's 2% daily loss stop is not (no account size or risk sizing in the book), and what remains open is closed at the gold day's end as for every book.",
    ]))
