"""Strategies of part s04."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import NAN, V, ema, first, go, highest, lag, lists, lowest, np, once, rule, sma, tail, was, when, xdn, xover, xup  # noqa: F401


# -- loops shared by some rules -----------------------------------------------------------------------------------------------------------

@lists
def _block(o, h, l, c, e, ph, phi, q, hold, rr):
    """After a close above the last swing high of the higher chart (its candles are q of these): the last red candle before the rise is the order
    block. It needs a gap just after it and a pullback on the way up. Each candle until price is back: (limit price, stop, target)."""
    n = len(c)
    px, sl, tp = [NAN] * n, [NAN] * n, [NAN] * n
    on, done, top, bot, hi, born = False, -1, 0.0, 0.0, 0.0, 0
    for i in range(n):
        if on:
            if l[i] <= top or i - born > hold:
                on = False
            else:
                hi = max(hi, h[i])
        j0 = phi[i]
        if j0 == j0 and j0 >= 0 and j0 != done and e[i] % (q * 5) == 0 and c[i] > ph[i]:
            done, a = j0, int(j0) * q
            j = min(range(a, i + 1), key=lambda x: l[x])
            k = j
            while k > max(j - 12, 0) and c[k] >= o[k]:
                k -= 1
            gap = any(l[m + 1] > h[m - 1] for m in range(k + 1, min(k + 7, i)))
            dip = any(l[m] < l[m - 1] and l[m] < l[m - 2] and l[m] <= l[m + 1] and l[m] <= l[m + 2] and l[m] > h[k] for m in range(j + 2, i - 1))
            if c[k] < o[k] and gap and dip and l[i] > h[k]:
                on, top, bot, hi, born = True, h[k], l[k], max(h[k:i + 1]), i
        if on:
            s = bot - .1 * (top - bot)
            if hi - top >= rr * (top - s):
                px[i], sl[i], tp[i] = top, s, hi
    return np.array(px), np.array(sl), np.array(tp)


@lists
def _gap_back(h, l, on, look, hold, rr, deep=0.0):
    """After a bullish gap (candles i-2 .. i): a limit order at its upper edge (deep=.5: its middle) until price is back there, stop a little
    under the gap, target the highest price of the last `look` candles. (limit price, stop, target) at each candle."""
    n = len(h)
    px, sl, tp = [NAN] * n, [NAN] * n, [NAN] * n
    live, top, bot, born = False, 0.0, 0.0, 0
    for i in range(2, n):
        if live and (l[i] <= top - deep * (top - bot) or i - born > hold):
            live = False
        if on[i]:
            live, top, bot, born = True, l[i], h[i - 2], i
        if live:
            x, s, t = top - deep * (top - bot), bot - .1 * (top - bot), max(h[max(i - look + 1, 0):i + 1])
            if t - x >= rr * (x - s):
                px[i], sl[i], tp[i] = x, s, t
    return np.array(px), np.array(sl), np.array(tp)


# -- the rules ------------------------------------------------------------------------------------------------------------------------------

@rule("s04-01", tf=1440, dirn=1)
def s04_01(D, p):
    """Long only: buys the first daily close above the 5 EMA, sells at the first daily close below it."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.ema(5))), out=lambda v: v.c < v.ema(5))


@rule("s04-02", tf=5, dmax=3)
def s04_02(D, p):
    """Ichimoku 9/26/52: conversion line crosses the base line on the right side of the cloud; stop at the last 10 candles, out at the opposite cross."""
    def f(v):
        t, k, a, b, _, _ = v.ichimoku()
        return v.orders(xup(t, k) & (v.c > np.maximum(a, b)), sl=v.lo(10))
    return go(D, p, f, out=lambda v: v.ichimoku()[0] < v.ichimoku()[1])


@rule("s04-03", tf=120)
def s04_03(D, p):
    """Ichimoku, all signals together on 2 hours: conversion over base, close over the cloud, cloud ahead green, lagging line over its candle."""
    def f(v):
        t, k, a, b, a2, b2 = v.ichimoku()
        return v.orders(first((t > k) & (v.c > np.maximum(a, b)) & (a2 > b2) & (v.c > lag(v.h, 26))), sl=v.lo(10))
    return go(D, p, f, out=lambda v: v.ichimoku()[0] < v.ichimoku()[1])


@rule("s04-04", tf=120)
def s04_04(D, p):
    """The cloud ahead changes its colour: buy when it turns green, sell when it turns red; out when it turns back."""
    def f(v):
        *_, a, b = v.ichimoku()
        return v.orders(xup(a, b), sl=v.lo(26))
    return go(D, p, f, out=lambda v: v.ichimoku()[4] < v.ichimoku()[5])


@rule("s04-05", tf=240, dirn=1)
def s04_05(D, p):
    """Long only: the 3 SMA crosses above the 30 SMA; stop 2 x ATR(30), out when it crosses back."""
    return go(D, p, lambda v: v.orders(xup(v.sma(3), v.sma(30)), sl=v.c - 2 * v.atr(30)), out=lambda v: v.sma(3) < v.sma(30))


@rule("s04-06", tf=240, tlm=1)
def s04_06(D, p):
    """EMA 9 crosses EMA 21 on the side of the 200 EMA; the stop starts 2.5 x ATR away and follows every close; no target."""
    def f(v):
        return v.orders(xup(v.ema(9), v.ema(21)) & (v.c > v.ema(200)), sl=v.c - 2.5 * v.atr(14))
    return go(D, p, f, trail=lambda v: v.c - 2.5 * v.atr(14))


@rule("s04-07", tf=5)
def s04_07(D, p):
    """Order block: after a break of the last 15-minute swing high, back at the last red candle before the rise; target the top of the move."""
    def f(v):
        ph, phi = v.htf(15, lambda W: W.swings(3)[0]), v.htf(15, lambda W: W.swings(3)[1])
        px, sl, tp = _block(v.o, v.h, v.l, v.c, v.e, ph, phi, 3, 288, 2.0)
        return v.orders(np.isfinite(px), sl=sl, tp1=tp, typ=2, px=px)
    return go(D, p, f)


@rule("s04-08", tf=60)
def s04_08(D, p):
    """Back in the gap left by a big candle, with the trend of the day and of the hour; target the last high."""
    def f(v):
        big = lag((v.c - v.o) >= 1.5 * v.body(), 1, False)
        up = v.htf(1440, lambda W: W.c > W.ema(50)) & (v.c > v.ema(50))
        px, sl, tp = _gap_back(v.h, v.l, (v.l - lag(v.h, 2) >= .25 * v.atr(14)) & big & up, 48, 48, 2.0)
        return v.orders(np.isfinite(px), sl=sl, tp1=tp, typ=2, px=px)
    return go(D, p, f)


@rule("s04-09", tf=15, hs=.008, mh=1440)
def s04_09(D, p):
    """Quiet market: the near end of the last 24 hours has just been taken and price turns back; the trade goes for the other end."""
    def f(v):
        lo, hi = v.lo(96), v.hi(96)
        quiet = np.abs(v.c - lag(v.c, 96)) < .5 * (hi - lo)
        ok = (v.lo(16) <= lo + v.pct(.004)) & (v.c >= v.lo(16) + v.pct(.003)) & (hi - v.c >= v.pct(.02)) & quiet
        return v.orders(first(ok), tp1=hi)
    return go(D, p, f)


@rule("s04-10", tf=60, dirn=1, hs=.05)
def s04_10(D, p):
    """Long only: RSI falls to 35 or less (not under 30), out at 70, stop 5%."""
    def f(v):
        r = v.rsi(14)
        return v.orders((r <= 35) & (r >= 30) & (lag(r) > 35))
    return go(D, p, f, out=lambda v: v.rsi(14) >= 70)


@rule("s04-11", tf=1440, dirn=1)
def s04_11(D, p):
    """Long only: above the 5 EMA on the daily close, but no buying at a Friday close; out at the first daily close below it."""
    return go(D, p, lambda v: v.orders((v.c > v.ema(5)) & (v.dow != 4)), out=lambda v: v.c < v.ema(5))


@rule("s04-12", tf=15, mh=240)
def s04_12(D, p):
    """The gap of a big candle on 15 minutes: entry at its middle, with the trend of the day and of the hour, held 4 hours at most."""
    def f(v):
        big = lag((v.c - v.o) >= 1.5 * v.body(), 1, False)
        up = v.htf(1440, lambda W: W.c > W.ema(50)) & v.htf(60, lambda W: W.c > W.ema(50))
        px, sl, tp = _gap_back(v.h, v.l, (v.l - lag(v.h, 2) >= .25 * v.atr(14)) & big & up, 96, 96, 2.0, .5)
        return v.orders(np.isfinite(px), sl=sl, tp1=tp, typ=2, px=px)
    return go(D, p, f)


@rule("s04-13", tf=15, hs=.008, mh=1440)
def s04_13(D, p):
    """Quiet market: price is on its way to the nearer end of the last 24 hours, which it has not touched for 12 hours; that end is the target."""
    def f(v):
        lo, hi = v.lo(96), v.hi(96)
        quiet = np.abs(v.c - lag(v.c, 96)) < .5 * (hi - lo)
        free = v.hi(48) < hi - v.pct(.004)
        ok = quiet & free & (hi - v.c < v.c - lo) & (hi - v.c >= v.pct(.007)) & (v.c > lag(v.hi(16)))
        return v.orders(ok, tp1=hi)
    return go(D, p, f)


@rule("s04-14", tf=240)
def s04_14(D, p):
    """Always in the market: long while the 3 SMA is above the 30 SMA, short while it is below; no stop."""
    return go(D, p, lambda v: v.orders(xup(v.sma(3), v.sma(30))), out=lambda v: v.sma(3) < v.sma(30))


@rule("s04-15", tf=60, rr1=2.0)
def s04_15(D, p):
    """The slow cross: EMA 50 crosses EMA 200; stop 2.5 x ATR, fixed target at twice the stop."""
    return go(D, p, lambda v: v.orders(xup(v.ema(50), v.ema(200)), sl=v.c - 2.5 * v.atr(14)))


@rule("s04-16", tf=240, tlm=1)
def s04_16(D, p):
    """EMA 9 crosses EMA 21 while the ADX shows a trend; the stop starts 2.5 x ATR away and follows every close."""
    def f(v):
        return v.orders(xup(v.ema(9), v.ema(21)) & (v.adx(14)[0] > 25), sl=v.c - 2.5 * v.atr(14))
    return go(D, p, f, trail=lambda v: v.c - 2.5 * v.atr(14))


@rule("s04-17", tf=15, dirn=1, hs=.02)
def s04_17(D, p):
    """Long only on 15 minutes: RSI falls to 35 or less (not under 30), out at 70, stop 2%."""
    def f(v):
        r = v.rsi(14)
        return v.orders((r <= 35) & (r >= 30) & (lag(r) > 35))
    return go(D, p, f, out=lambda v: v.rsi(14) >= 70)


@rule("s04-18", tf=60, dirn=1)
def s04_18(D, p):
    """Long only on 1 hour: CCI 20 climbs back above -100; out when it drops back below +100; no stop."""
    return go(D, p, lambda v: v.orders(xover(v.cci(20), -100)), out=lambda v: xdn(v.cci(20), 100))


@rule("s04-19", tf=1440, dirn=1)
def s04_19(D, p):
    """Long only on daily candles: CCI 20 climbs back above -100; out when it drops back below +100; no stop."""
    return go(D, p, lambda v: v.orders(xover(v.cci(20), -100)), out=lambda v: xdn(v.cci(20), 100))


@rule("s04-20", tf=5, dirn=2, hs=.02)
def s04_20(D, p):
    """Sells only: after a run 2% or more above the 24-hour EMA, the first time price is under it with a red Supertrend; out on a close back over it."""
    def f(v):
        e, d = v.ema(288), v.supertrend(10, 3)[1]
        return v.orders(once((v.c > e) & (d > 0), e - v.c >= v.pct(.02)))
    return go(D, p, f, out=lambda v: v.c < v.ema(288))


def _n_break(v):
    """Line chart of the 5-minute closes: over the day's VWAP and the 25 EMA, a swing high, a pullback, and now a close above that high."""
    w, e, q = v.vwap()[0], v.ema(25), v.piv(2, 2, close=True)
    ph, phi = q[0], q[1]
    i = np.maximum(phi, 0).astype(np.int64)
    over = (ph > w[i]) & (ph > e[i]) & (phi >= 0) & (np.arange(v.n) - phi <= 48)
    return over & (v.c > w) & (v.c > e) & xup(v.c, ph)


def _n_back(v):
    """The 15-minute closes fall under their last swing low; true on the 5-minute candle that ends with that candle."""
    return v.htf(15, lambda W: first(W.c < W.piv(2, 2, close=True)[4])) & (v.e % 15 == 0)


@rule("s04-21", tf=5, dmax=2)
def s04_21(D, p):
    """6 to 11 pm India: price over VWAP and EMA 25 pulls back and closes over its last high; out when 15-minute closes break their last low."""
    def f(v):
        end = (v.e - v.tf) // 1440 * 1440 + 1050
        return v.orders(_n_break(v) & v.between(750, 1050) & (v.e < end), tx=end)
    return go(D, p, f, out=_n_back)


@rule("s04-22", tf=5, dmax=3)
def s04_22(D, p):
    """The same break at any hour, at most three trades a day; out when 15-minute closes break their last low, however long it takes."""
    return go(D, p, lambda v: v.orders(_n_break(v)), out=_n_back)


@lists
def _fake(l, c, lo):
    """After one or more closes under `lo`, the first close back over it: (True there, the lowest price of the time outside)."""
    on, ex, low = [False] * len(c), [NAN] * len(c), None
    for i, x in enumerate(c):
        if lo[i] != lo[i]:
            low = None
        elif x < lo[i]:
            low = l[i] if low is None else min(low, l[i])
        elif low is not None:
            on[i], ex[i], low = True, min(low, l[i]), None
    return np.array(on), np.array(ex)


def _first_candle(v):
    """The first 4-hour candle of the New York day (5 to 9 am UTC) and a false break of its low: (signal, stop, high, low, end of that day)."""
    hi, lo, _ = v.window(300, 540)
    on, ex = _fake(v.l, v.c, lo)
    return on & (v.c < hi), ex, hi, lo, ((v.e - v.tf - 300) // 1440 + 1) * 1440 + 300


@rule("s04-23", tf=5, rr1=2.0)
def s04_23(D, p):
    """First 4-hour candle of the New York day: a close outside and a later close back inside; stop at the extreme, target twice the stop, same day."""
    def f(v):
        on, ex, _, _, end = _first_candle(v)
        return v.orders(on, sl=ex, tx=end)
    return go(D, p, f)


@rule("s04-24", tf=5, rr1=2.0)
def s04_24(D, p):
    """The same false break, only where the stop is at least 0.5% away."""
    def f(v):
        on, ex, _, _, end = _first_candle(v)
        return v.orders(on & (v.c - ex >= v.pct(.005)), sl=ex, tx=end)
    return go(D, p, f)


@rule("s04-25", tf=5)
def s04_25(D, p):
    """The same false break, but the target is the middle of the 4-hour candle."""
    def f(v):
        on, ex, hi, lo, end = _first_candle(v)
        return v.orders(on, sl=ex, tp1=(hi + lo) / 2, tx=end)
    return go(D, p, f)


@rule("s04-26", tf=240)
def s04_26(D, p):
    """Close crosses the 20-candle average of the highs, with the 100 SMA, ADX over 25 and a daily ATR over 3%; out well under the average of the lows."""
    def f(v):
        wild = v.htf(1440, lambda W: W.atr(14)) > v.pct(.03)
        return v.orders(xup(v.c, sma(v.h, 20)) & (v.c > v.sma(100)) & (v.adx(14)[0] > 25) & wild)
    return go(D, p, f, out=lambda v: v.c < sma(v.l, 20) - .7 * v.atr(14))
