"""Strategies of part s01."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import NAN, V, first, go, lag, lists, np, rule, sma, stdev, tail, was, xup  # noqa: F401


@rule("s01-01", tf=1440, f1=.5, bea=1, rr1=2.0, rr2=4.0)
def s01_01(D, p):
    """Daily chart: the 13 EMA is above the 21 EMA, price comes back to them and closes above both again."""
    def f(v):
        a, b = v.ema(13), v.ema(21)
        on = (a > b) & (v.l <= a) & (v.c > a) & v.green
        return v.orders(on, sl=np.minimum(v.lo(3), b) - .25 * v.atr(14))
    return go(D, p, f)


@rule("s01-02", tf=15)
def s01_02(D, p):
    """Stop hunt: price dips under the last swing low and closes back over it; target the swing high on the other side of the range."""
    def f(v):
        q = v.swings(10)
        hi, lo = q[0], q[4]
        sl = v.lo(3) - .1 * v.atr(14)
        on = first((v.lo(3) < lo) & (v.c > lo)) & (hi - v.c >= 2 * (v.c - sl))
        return v.orders(on, sl=sl, tp1=hi)
    return go(D, p, f)


@rule("s01-03", tf=15, rr1=3.0)
def s01_03(D, p):
    """A close above the last swing high, then a limit order at that old resistance: the retest."""
    def f(v):
        hi = v.swings(10)[0]
        return v.orders((v.c > hi) & (lag(v.c) <= hi), sl=hi - v.atr(14), typ=2, px=hi, bars=16)
    return go(D, p, f)


@rule("s01-04", tf=15, rr1=2.0)
def s01_04(D, p):
    """A narrow box of 20 candles, then a close above it on high volume."""
    def f(v):
        hi, lo, _ = v.dc(20)
        w = hi - lo
        on = (w <= .6 * tail(sma, w, 96)) & (v.c > hi) & (v.v > 1.5 * lag(v.vsma(20)))
        return v.orders(on, sl=lo)
    return go(D, p, f)


@lists
def _touches(l, o, c, a, b):
    """In a trend (line a above line b) the number of the visit to line a since the lines crossed, on the green candle that ends the visit; else 0."""
    out, n, away, touch = [], 0, False, False
    for i in range(len(c)):
        k = 0
        if not a[i] > b[i]:
            n, away, touch = 0, False, False
        else:
            if away and l[i] <= a[i]:
                n, away, touch = n + 1, False, True
            if touch and c[i] > o[i] and c[i] > a[i]:
                k, touch = n, False
            if l[i] > a[i]:
                away = True
        out.append(k)
    return np.array(out, float)


@rule("s01-05", tf=1)
def s01_05(D, p):
    """1-minute chart: the visits to the 9 and 18 EMA in a trend, but never every fourth one; stop 0.06% behind the 18 EMA, target 0.4%."""
    def f(v):
        a, b = v.ema(9), v.ema(18)
        k = _touches(v.l, v.o, v.c, a, b)
        trend = (a - b >= .25 * v.atr(14)) & (b > lag(b, 10)) & v.htf(15, lambda W: W.ema(9) > W.ema(18))
        return v.orders((k > 0) & (k % 4 > 0) & trend, sl=b - v.pct(.0006), tp1=v.c + v.pct(.004))
    return go(D, p, f)


@rule("s01-06", tf=15, rr1=2.0)
def s01_06(D, p):
    """4-hour trend by the 9, 11 and 45 EMA; the 15-minute chart buys when price has come back to the 4-hour averages and closes above them."""
    def f(v):
        up = v.htf(240, lambda W: (W.ema(9) > W.ema(11)) & (W.c > W.ema(45)))
        a, b = v.htf(240, lambda W: W.ema(9)), v.htf(240, lambda W: W.ema(11))
        on = up & (v.lo(4) <= b) & (v.c > a) & (lag(v.c) <= a)
        return v.orders(on, sl=v.lo(16) - .1 * v.atr(14))
    return go(D, p, f)


@rule("s01-07", tf=15, rr1=2.0)
def s01_07(D, p):
    """4-hour price above its 9, 11 and 45 EMA; the 15-minute chart closes above the last 4-hour swing high."""
    def f(v):
        up = v.htf(240, lambda W: (W.c > W.ema(9)) & (W.c > W.ema(11)) & (W.c > W.ema(45)))
        r = v.htf(240, lambda W: W.swings(3)[0])
        return v.orders(up & (v.c > r) & (lag(v.c) <= r), sl=v.lo(16))
    return go(D, p, f)


@rule("s01-08", tf=5, rr1=2.0, dmax=1)
def s01_08(D, p):
    """From 5 to 10 pm India: a close above the last swing high on twice the usual volume; stop at the last swing low; one trade a day."""
    def f(v):
        q = v.swings(10)
        on = (v.c > q[0]) & (lag(v.c) <= q[0]) & (v.v > 2 * lag(v.vsma(20))) & v.between(690, 990)
        return v.orders(on, sl=q[4])
    return go(D, p, f)


@rule("s01-09", tf=15, dmax=1)
def s01_09(D, p):
    """From 5 pm India to midnight: price turns at the last 1-hour swing low on a volume spike; target the 1-hour swing high; one trade a day."""
    def f(v):
        s, r = v.htf(60, lambda W: W.swings(5)[4]), v.htf(60, lambda W: W.swings(5)[0])
        sl = np.minimum(v.lo(2), s) - v.pct(.001)
        on = (v.l <= s + v.pct(.002)) & (v.c > s) & v.green & (v.v > 1.5 * lag(v.vsma(20))) & v.between(690, 1110)
        return v.orders(on & (r - v.c >= 2 * (v.c - sl)), sl=sl, tp1=r)
    return go(D, p, f)


@rule("s01-10", tf=240, dirn=1)
def s01_10(D, p):
    """Long only: a 4-hour candle closes above the 140 Hull moving average; out when one closes below it."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.hma(140))), out=lambda v: v.c < v.hma(140))


@rule("s01-11", tf=120, dirn=1)
def s01_11(D, p):
    """Long only: the slope of the 100 Hull moving average is exceptionally steep upwards; out when it is exceptionally steep downwards."""
    def z(v):
        h = v.hma(100)
        s = (h - lag(h)) / np.abs(v.c)
        return s, tail(sma, s, 200), tail(stdev, s, 200)

    def f(v):
        s, m, d = z(v)
        return v.orders(first(s > m + 1.5 * d))

    def out(v):
        s, m, d = z(v)
        return s < m - 1.5 * d
    return go(D, p, f, out=out)


@rule("s01-12", tf=1440, dirn=1)
def s01_12(D, p):
    """Long only: price crosses above the 200-day simple average; out when it is below it again."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.sma(200))), out=lambda v: v.c < v.sma(200))


@rule("s01-13", tf=15, rr1=2.0)
def s01_13(D, p):
    """A new low without volume is not real: price falls to a new low of a day on small volume, then a green candle closes above the last one."""
    def f(v):
        quiet = (v.l < v.dc(96)[1]) & (tail(sma, v.v, 4) < .8 * lag(v.vsma(96)))
        on = first(was(quiet, 3) & v.green & (v.c > lag(v.h)))
        return v.orders(on, sl=v.lo(4) - .1 * v.atr(14))
    return go(D, p, f)


@rule("s01-14", tf=5)
def s01_14(D, p):
    """Price above the Ichimoku cloud, a bullish divergence of the Stochastic 14/3/3 and its lines cross; target the resistance ahead."""
    def f(v):
        k, d = v.stoch(14, 3, 3)
        _, _, a, b, _, _ = v.ichimoku()
        ok, low = v.div(k, 3, 3, 40)
        sl, r = low - .1 * v.atr(14), v.hi(40)
        on = first(was(ok, 6) & was(xup(k, d), 6) & (k > d)) & (v.c > np.maximum(a, b))
        return v.orders(on & (r - v.c > v.c - sl), sl=sl, tp1=r)
    return go(D, p, f)


@rule("s01-15", tf=240)
def s01_15(D, p):
    """Supertrend 10/3 on the 4-hour chart: buy when it turns up, close and sell short when it turns down."""
    def f(v):
        d = v.supertrend(10, 3)[1]
        return v.orders((d > 0) & (lag(d) < 0))
    return go(D, p, f, out=lambda v: v.supertrend(10, 3)[1] < 0)


@rule("s01-16", tf=240, dirn=1)
def s01_16(D, p):
    """Long only, 4 hours: a new high of 20 candles buys, a new low of 10 candles sells (the Turtle breakout)."""
    return go(D, p, lambda v: v.orders(first(v.c > v.dc(20)[0])), out=lambda v: v.c < v.dc(10)[1])


@rule("s01-17", tf=240, dirn=1)
def s01_17(D, p):
    """Long only, 4 hours: a close below the lower Bollinger band buys, back at the middle band it is sold."""
    return go(D, p, lambda v: v.orders(first(v.c < v.bb(20, 2)[2])), out=lambda v: v.c > v.bb(20, 2)[0])


@rule("s01-18", tf=240, dirn=1)
def s01_18(D, p):
    """Long only, 4 hours: the MACD 12/26/9 line crosses above its signal line; out when it crosses back."""
    return go(D, p, lambda v: v.orders(xup(*v.macd(12, 26, 9)[:2])), out=lambda v: v.macd(12, 26, 9)[2] < 0)


@rule("s01-20", tf=240, dirn=1)
def s01_20(D, p):
    """Long only, 4 hours: RSI 14 under 30 buys, over 70 sells."""
    return go(D, p, lambda v: v.orders(first(v.rsi(14) < 30)), out=lambda v: v.rsi(14) > 70)


@rule("s01-19", tf=5, rr1=2.0)
def s01_19(D, p):
    """The Chandelier Exit 22/3 turns up while the MACD histogram is above zero; stop at the Chandelier line."""
    def f(v):
        s = v.chandelier(22, 3)
        up = first((s > 0) & (v.macd()[2] > 0) & was((s > 0) & (lag(s) < 0), 3))
        return v.orders(up, sl=v.hi(22) - 3 * v.atr(22))
    return go(D, p, f)


@rule("s01-21", tf=5, rr1=2.0)
def s01_21(D, p):
    """The Hull Suite 55 turns up, price is above it and the MACD histogram is above zero; stop at the Hull line."""
    def f(v):
        h = v.hma(55)
        up = h > lag(h, 2)
        on = first(up & (v.c > h) & (v.macd()[2] > 0) & was(up & ~lag(up, 1, False), 10))
        return v.orders(on, sl=np.minimum(h, lag(h, 2)))
    return go(D, p, f)


@rule("s01-22", tf=5, rr1=2.0)
def s01_22(D, p):
    """Price above the Supertrend 10/3, the Stochastic RSI crosses up under 20; stop at the Supertrend line."""
    def f(v):
        line, d = v.supertrend(10, 3)
        k, s = v.stochrsi(14, 14, 3, 3)
        return v.orders(xup(k, s + .1) & (lag(k) < 20) & (d > 0), sl=line)
    return go(D, p, f)


@rule("s01-23", tf=5, rr1=2.0)
def s01_23(D, p):
    """Price above the 200 EMA and a bullish divergence of the RSI 14; stop under the pullback."""
    def f(v):
        ok, low = v.div(v.rsi(14), 5, 5, 60)
        return v.orders(ok & (v.c > v.ema(200)), sl=low - .1 * v.atr(14))
    return go(D, p, f)


@rule("s01-24", tf=240)
def s01_24(D, p):
    """4 hours, always in the market: the 20 EMA crosses above the 50 EMA buys, the cross below sells short."""
    return go(D, p, lambda v: v.orders(xup(v.ema(20), v.ema(50))), out=lambda v: v.ema(20) < v.ema(50))


@rule("s01-25", tf=15, rr1=2.0)
def s01_25(D, p):
    """A falling 4-hour trend line through the last two swing highs; the 15-minute chart closes above it."""
    def f(v):
        def line(W):
            h1, i1, h2, i2 = W.swings(3)[:4]
            k = (h1 - h2) / np.maximum(i1 - i2, 1)
            z = h1 + k * (np.arange(W.n) + 1 - i1)
            return np.where((i2 >= 0) & (h1 < h2), z, NAN)
        z = v.htf(240, line)
        return v.orders((v.c > z) & (lag(v.c) <= z), sl=v.lo(16) - .1 * v.atr(14))
    return go(D, p, f)


@rule("s01-26", tf=1440, dirn=1)
def s01_26(D, p):
    """Long only, daily Heikin Ashi candles: the first green one buys, the first red one sells."""
    def up(v):
        o, _, _, c = v.ha()
        return c > o
    return go(D, p, lambda v: v.orders(first(up(v))), out=lambda v: ~up(v))
