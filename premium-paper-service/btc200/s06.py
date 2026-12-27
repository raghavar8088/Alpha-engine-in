"""Strategies of part s06."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import B, NAN, V, count, ema, first, go, lag, lists, np, once, rsum, rule, since, tail, was, when, xover, xup  # noqa: F401


@lists
def _low_since(l, start):
    """The lowest low since the last candle where `start` was true, this candle included."""
    out, x = [], NAN
    for a, s in zip(l, start):
        x = a if s else min(x, a) if x == x else NAN
        out.append(x)
    return np.array(out)


# -- jjgeQUnZyz0: HalfTrend arrows with an EMA filter and ATR stops ---------------------------------------------------------------------------

def _half_trend(v, ok):
    """HalfTrend (amplitude 6) turns up; the first candle of the arrow's and the next two on which `ok` holds. Stop 1.5 ATR, target 3 ATR."""
    side = v.halftrend(6) > 0
    turn = first(side)
    on = once(ok & side & (since(turn) <= 2), turn)
    return v.orders(on, sl=v.c - 1.5 * v.atr(14), tp1=v.c + 3 * v.atr(14))


@rule("s06-01", tf=60)
def s06_01(D, p):
    """HalfTrend arrow with the close on the right side of the EMA 60, 1-hour chart."""
    return go(D, p, lambda v: _half_trend(v, v.c > v.ema(60)))


@rule("s06-02", tf=15)
def s06_02(D, p):
    """HalfTrend arrow with the close beyond the EMA 60 and all of the EMAs 50, 100 and 200, 15-minute chart."""
    return go(D, p, lambda v: _half_trend(v, (v.c > v.ema(60)) & (v.c > v.ema(50)) & (v.c > v.ema(100)) & (v.c > v.ema(200))))


def _cmo(v, n):
    """Chande momentum oscillator, -100 to 100."""
    d = np.r_[0.0, np.diff(v.c)]
    a, b = rsum(np.maximum(d, 0), n), rsum(np.maximum(-d, 0), n)
    x = np.where(a + b > 0, 100 * (a - b) / np.where(a + b > 0, a + b, 1), 0.0)
    x[:n] = NAN
    return x


@rule("s06-03", tf=5)
def s06_03(D, p):
    """HalfTrend arrow with the close beyond the EMA 60 and the Chande momentum oscillator 50 above its EMA 20, 5-minute chart."""
    def f(v):
        m = _cmo(v, 50)
        return _half_trend(v, (v.c > v.ema(60)) & (m > tail(ema, m, 20)))
    return go(D, p, f)


# -- GWJSEtZYhs0: the New York open sweeps the night's range ------------------------------------------------------------------------------------

@rule("s06-04", tf=3, rr1=3.0, mh=480, dmax=1)
def s06_04(D, p):
    """After the New York open price takes the low of the night's range and a 3-minute candle closes back inside: buy, stop under that low, 3R."""
    def f(v):
        _, lo, _ = v.window(180, 870)                                # 03:00 to 14:30 UTC: the night and the morning of Buenos Aires
        start = v.mod == 870
        low = _low_since(v.l, start)
        on = v.between(870, 1020) & (low < lo) & (v.c > lo)
        return v.orders(once(on, start), sl=low - .1 * v.atr(14))
    return go(D, p, f)


# -- U7bjl7bI1ao: MACD, Parabolic SAR and the 200 EMA -------------------------------------------------------------------------------------------

@rule("s06-05", tf=240, rr1=1.0)
def s06_05(D, p):
    """The candle on which price over the EMA 200, SAR dots below price and MACD over its signal are all true for the first time; stop at the dot, 1R."""
    def f(v):
        m, s, _ = v.macd(12, 26, 9)
        dot, side = v.psar(.02, .02, .2)
        return v.orders(first((v.c > v.ema(200)) & (side > 0) & (m > s)), sl=dot)
    return go(D, p, f)


# -- GWJSEtZYhs0, second day: the 4-hour candle closes at 16:00 UTC and volume comes in ----------------------------------------------------------

@rule("s06-06", tf=3, rr1=3.0, mh=480, dmax=1)
def s06_06(D, p):
    """The night's low was taken after the New York open; when the 4-hour candle closes (16:00 UTC) a green 3-minute candle with high volume: buy."""
    def f(v):
        _, lo, _ = v.window(180, 870)
        low = _low_since(v.l, v.mod == 870)
        on = v.between(960, 1020) & (low < lo) & v.green & (v.v > 1.5 * v.vsma(20)) & (v.c > low + .5 * v.atr(14))
        return v.orders(once(on, v.mod == 870), sl=low - .1 * v.atr(14))
    return go(D, p, f)


# -- eckZnnqrnjs: Wilder's directional movement on the daily chart ------------------------------------------------------------------------------

@rule("s06-07", tf=1440, dirn=1)
def s06_07(D, p):
    """Daily, only buys: +DI over -DI with the ADX over 25; out when -DI is back over +DI; no stop."""
    def f(v):
        a, up, dn = v.adx(14)
        return v.orders(first((up > dn) & (a > 25)))
    return go(D, p, f, out=lambda v: v.adx(14)[2] > v.adx(14)[1])


@rule("s06-08", tf=1440, dirn=1)
def s06_08(D, p):
    """Daily, only buys: +DI crosses over -DI, no ADX filter; out when -DI is back over +DI; no stop."""
    def f(v):
        _, up, dn = v.adx(14)
        return v.orders(xup(up, dn))
    return go(D, p, f, out=lambda v: v.adx(14)[2] > v.adx(14)[1])


# -- eDntJ9a9zEU: patterns of the RSI itself on the 12-hour chart -------------------------------------------------------------------------------

def _line_through(y2, j2, y1, j1, i):
    """The line through two swings (y1 at candle j1, y2 at candle j2), at candle i."""
    return y2 + (y2 - y1) / np.where(j2 > j1, j2 - j1, 1) * (i - j2)


@lists
def _back_to_the_line(r, a, ai, a2, a2i, near, last):
    """r closes above the falling line through its last two swing highs, comes back to within `near` points of that line in the next `last` candles,
    never closes under it, and then rises again: (True there, how many candles ago the break was)."""
    out, ago, line, at = [], [], None, 0
    touched = False
    for i, x in enumerate(r):
        on = False
        if line is not None:
            y = line[0] + line[1] * (i - line[2])
            if x < y or i - at > last:
                line = None
            else:
                touched = touched or (x - y <= near and x < r[i - 1])
                on = touched and x > r[i - 1]
        out.append(on)
        ago.append(i - at)
        if on:
            line = None
        if line is None and not on and i and a2i[i] >= 0 and a[i] < a2[i]:
            k = (a[i] - a2[i]) / (ai[i] - a2i[i])
            if x > a[i] + k * (i - ai[i]) and r[i - 1] <= a[i] + k * (i - 1 - ai[i]):
                line, at, touched = (a[i], k, ai[i]), i, False
    return np.array(out, bool), np.array(ago)


@rule("s06-11", tf=720, rr1=2.0)
def s06_11(D, p):
    """12-hour RSI breaks its falling line, comes back to the line, holds over it and turns up again: buy; stop under the low of the last 5 candles."""
    def f(v):
        r = v.rsi(14)
        on, _ = _back_to_the_line(r, *B.pivots(r, r, 2, 2)[:4], 5.0, 12)
        return v.orders(on, sl=v.lo(5) - .1 * v.atr(14))
    return go(D, p, f)


# -- Nt_JbEfJRck: Hull average and Chandelier Exit ------------------------------------------------------------------------------------------------

@rule("s06-09", tf=60)
def s06_09(D, p):
    """The Chandelier Exit (22, 3) gives a buy signal on a green candle while the Hull average 13 rises; out at the opposite signal."""
    def f(v):
        h = v.hma(13)
        return v.orders(first(v.chandelier(22, 3) > 0) & (h > lag(h)) & v.green, sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.chandelier(22, 3) < 0)


# -- hBs1nNjy3c4: trend line breakout that VWAP and the EMA 21 allow ------------------------------------------------------------------------------

@lists
def _clean(on, c, a, ai, a2, a2i):
    """Keeps a break of the line through two highs only where no candle from the first high to the break closed above the line."""
    out = [False] * len(on)
    for i, x in enumerate(on):
        if x:
            j = int(a2i[i])
            k = (a[i] - a2[i]) / (int(ai[i]) - j)
            out[i] = all(c[t] <= a2[i] + k * (t - j) for t in range(j, i))
    return np.array(out, bool)


@rule("s06-10", tf=15, f1=.5, bea=1, rr1=1.0, rr2=2.0)
def s06_10(D, p):
    """EMA 21 over VWAP, price dips to the EMA and closes over the falling line of its last two highs: stop order over that candle; half at 1R, rest 2R."""
    def f(v):
        i, m = np.arange(v.n), v.ema(21)
        a, ai, a2, a2i, b, _, _, _ = v.swings(2, 2)
        broke = (v.c > _line_through(a, ai, a2, a2i, i)) & (lag(v.c) <= _line_through(a, ai, a2, a2i, i - 1))
        near = was(v.l <= m + .5 * v.atr(14), 5)
        on = _clean(broke & (a2i >= 0) & (a < a2) & (m > v.vwap()[0]) & (v.c > m) & near, v.c, a, ai, a2, a2i)
        sl = np.minimum(b, v.lo(5)) - v.pct(.0005)
        return v.orders(on, sl=sl, typ=1, px=v.h + v.pct(.0005), bars=4, dead=sl)
    return go(D, p, f)


# -- 0jzwrqtzeiU: price goes to the nearer pile of stops of the last 12 hours ---------------------------------------------------------------------

@rule("s06-12", tf=15, mh=720)
def s06_12(D, p):
    """The 12-hour high is near and the 12-hour low at least six times as far away: buy, target the high, stop the same distance below."""
    def f(v):
        top, low = v.hi(48), v.lo(48)
        up, dn = top - v.c, v.c - low
        on = once((up >= v.pct(.004)) & (dn >= 6 * up), top != lag(top))         # one trade for each 12-hour high
        return v.orders(on, sl=v.c - up, tp1=top)
    return go(D, p, f)


# -- qRAyffUW0Wg: EMA 20 touch with the ADX over 30 -----------------------------------------------------------------------------------------------

@rule("s06-13", tf=60, tlm=1)
def s06_13(D, p):
    """ADX over 30, a candle touches the EMA 20 and closes above it: buy; stop under the last low; over the last swing high the stop follows the EMA."""
    def f(v):
        m, a, sl = v.ema(20), v.swings(3, 3)[0], v.lo(5) - v.pct(.0005)
        far = v.c + 3 * (v.c - sl)
        on = (v.adx(14)[0] > 30) & (v.l <= m) & (v.c > m) & v.between(480, 1260)
        return v.orders(on, sl=sl, tp1=np.where(a > far, far, NAN))
    return go(D, p, f, trail=lambda v: np.where(v.c > v.swings(3, 3)[0], v.ema(20), NAN))


# -- 4aruR8Kufg8: EMA 8 and 15 with volume and the ADX --------------------------------------------------------------------------------------------

@rule("s06-14", tf=1)
def s06_14(D, p):
    """1-minute EMA 8 crosses EMA 15 on the side of the 5-minute EMAs with the 5-minute ADX over 30 and high volume; out at the opposite cross."""
    def f(v):
        side = v.htf(5, lambda W: (W.ema(8) > W.ema(15)) & (W.adx(14)[0] > 30))
        return v.orders(xup(v.ema(8), v.ema(15)) & side & (v.v > v.vsma(20)), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.ema(8) < v.ema(15))


@rule("s06-15", tf=5, rr1=3.0)
def s06_15(D, p):
    """5-minute ADX rises through 30 while the EMA 8 is over the EMA 15, price over both, volume over its average; stop under the last lows, 3R."""
    def f(v):
        on = xover(v.adx(14)[0], 30) & (v.ema(8) > v.ema(15)) & (v.c > v.ema(8)) & (v.v > v.vsma(20))
        return v.orders(on, sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f)


# -- 5RibH7KZi3g: Supertrend with the Stochastic RSI, the 1-hour chart ----------------------------------------------------------------------------

@rule("s06-16", tf=60, rr1=2.0)
def s06_16(D, p):
    """Price over the Supertrend 10/3, the two lines of the Stochastic RSI cross upwards below 20; stop at the Supertrend line, target 2R."""
    def f(v):
        line, d = v.supertrend(10, 3)
        k, s = v.stochrsi(14, 14, 3, 3)
        return v.orders(xup(k, s) & (np.maximum(k, s) < 20) & (d > 0), sl=line)
    return go(D, p, f)


# -- KSUE6-koHq8: Keltner channel breakout with slope and volume ----------------------------------------------------------------------------------

def _keltner(D, p):
    """EMA 20 rising, a close above EMA 20 + 2 ATR(10) with 1.5 times the usual volume; stop at the lower band as it stands, out below the EMA 20."""
    def f(v):
        m, up, dn = v.kc(20, 2.0, 10)
        return v.orders((v.c > up) & (m > lag(m)) & (v.v > 1.5 * v.vsma(20)), sl=dn)
    return go(D, p, f, out=lambda v: v.c < v.ema(20))


@rule("s06-17", tf=240)
def s06_17(D, p):
    """The Keltner breakout on the 4-hour chart, the chart of the rule's author."""
    return _keltner(D, p)


@rule("s06-18", tf=1440)
def s06_18(D, p):
    """The Keltner breakout on the daily chart, the chart the video uses."""
    return _keltner(D, p)


# -- 4ABM3nFj1jk: the 15-minute candle of 2:30 in the morning in India ----------------------------------------------------------------------------

@rule("s06-19", tf=15, mh=1440)
def s06_19(D, p):
    """First 15-minute close over the high of the 21:00 UTC candle: buy; 200 dollars target, 200 dollars stop."""
    def f(v):
        hi, _, _ = v.window(1260, 1275)
        return v.orders(once(v.c > hi, v.mod == 1260), sl=v.c - 200.0, tp1=v.c + 200.0)
    return go(D, p, f)


@rule("s06-20", tf=5, mh=1440)
def s06_20(D, p):
    """After the first 5-minute close over that range a limit order at its upper edge; 200 dollars target; out at a close under the range."""
    def f(v):
        hi, lo, _ = v.window(1260, 1275)
        return v.orders(once(v.c > hi, v.mod == 1260), sl=NAN, tp1=hi + 200.0, typ=2, px=hi, bars=144)
    return go(D, p, f, out=lambda v: v.c < v.window(1260, 1275)[1])


# -- 9GjZRbUTbok: Supertrend over the slow EMA, then the high of the breakout candle -----------------------------------------------------------------

@rule("s06-21", tf=5, rr1=3.0, dmax=2)
def s06_21(D, p):
    """Price and a green Supertrend come over the EMA 200 and stay near it; a later close over that candle's high buys; stop under the lows, 3R."""
    def f(v):
        m = v.ema(200)
        line, d = v.supertrend(10, 3)
        up = (d > 0) & (line > m) & (v.c > m)
        t = first(up)
        on = up & (v.c > when(t, v.h)) & (since(t) >= 1) & (since(t) <= 24) & (v.c - m <= 4 * v.atr(14))
        return v.orders(once(on, t), sl=np.minimum(v.lo(20), m) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < v.ema(200))


# -- tydC3ZjMR8s: Ichimoku cloud with the EMA 9 and 15 --------------------------------------------------------------------------------------------

@rule("s06-22", tf=5, rr1=2.75, dmax=3)
def s06_22(D, p):
    """Price over the cloud, the cloud ahead is green and the EMA 9 crosses over the EMA 15, in the evening of India; 22 to 8, three trades a day."""
    def f(v):
        _, _, a, b, one, two = v.ichimoku()
        on = xup(v.ema(9), v.ema(15)) & (v.c > np.maximum(a, b)) & (one > two) & v.between(810, 1200)
        return v.orders(on, sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f)


# -- qLPr2Tr-hUs: 15-minute resistance, 5-minute break, retest and a candle with a wick -----------------------------------------------------------

@lists
def _retest(o, h, l, c, level, a, n):
    """A close through the level, then within n candles a green candle that dips to it, closes over it and has a lower wick of 40%."""
    out, at, x = [False] * len(c), -1, NAN
    for i in range(1, len(c)):
        if at >= 0:
            if c[i] < x or i - at > n:
                at = -1
            elif l[i] <= x + .25 * a[i] and c[i] > o[i] and o[i] - l[i] >= .4 * (h[i] - l[i]):
                out[i], at = True, -1
        if at < 0 and not out[i] and c[i] > level[i] and c[i - 1] <= level[i]:
            at, x = i, level[i]
    return np.array(out, bool)


@rule("s06-23", tf=5, f1=.5, bea=1, rr1=1.0, rr2=2.0)
def s06_23(D, p):
    """Two 15-minute highs at the same height are the resistance; a 5-minute close over it, the dip back to it and a green candle with a wick: buy."""
    def f(v):
        def wall(W):
            a, _, a2, _ = W.swings(3, 3)[:4]
            return np.where(np.abs(a - a2) <= .5 * W.atr(14), np.maximum(a, a2), NAN)
        on = _retest(v.o, v.h, v.l, v.c, v.htf(15, wall), v.atr(14), 24)
        return v.orders(on, sl=v.l - .1 * v.atr(14))
    return go(D, p, f)


# -- PuHUkW0UYQs: failed break of a low with a volume spike; breakout after the way back over VWAP ------------------------------------------------

@rule("s06-24", tf=5, f1=.4, mh=1440)
def s06_24(D, p):
    """The 24-hour low is taken on high volume and won back within 6 candles by a strong candle: buy; 40% off at VWAP, the rest at the 24-hour high."""
    def f(v):
        old, new = lag(v.lo(288), 6), v.lo(6)
        on = (new < old) & (v.c > old) & v.green & (v.c > lag(v.hi(3), 1)) & was(v.v > 2 * v.vsma(20), 6)
        return v.orders(first(on), sl=new - .1 * v.atr(14), tp1=v.vwap()[0], tp2=v.hi(288))
    return go(D, p, f)


@rule("s06-25", tf=15, mh=1440)
def s06_25(D, p):
    """After hours under VWAP a 15-minute candle closes over VWAP and over the 8-hour high on double volume: buy; stop under it; out under VWAP."""
    def f(v):
        w = v.vwap()[0]
        on = (v.c > w) & (v.c > lag(v.hi(32), 1)) & (v.v > 2 * v.vsma(20)) & (count(v.c < w, 32) >= 17)
        return v.orders(on, sl=v.l - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < v.vwap()[0])


# -- v3kcfCaQtB8: "Trendlines with Breaks" on the side of the EMA 200 --------------------------------------------------------------------------------

@lists
def _line_break(c, a, ai, atr, n):
    """From each confirmed swing high (a, at candle ai) a line falls by ATR / n a candle; True on the first close over it."""
    out, last, k, y, over = [], -1, NAN, NAN, True
    for i, x in enumerate(c):
        on = False
        if ai[i] >= 0 and ai[i] != last:
            last, y, k, over = ai[i], a[i], atr[i] / n, False
        elif not over and x > y - k * (i - last):
            on = over = True
        out.append(on)
    return np.array(out, bool)


@rule("s06-26", tf=15, rr1=2.0)
def s06_26(D, p):
    """Over the EMA 200 a close breaks the falling line from the last swing high (14 candles, slope ATR): buy over that candle's high; target 2R."""
    def f(v):
        a, ai = v.swings(14, 14)[:2]
        r = v.atr(14)
        on = _line_break(v.c, a, ai, r, 14) & (v.c > v.ema(200))
        sl = np.where(v.rng >= r, v.l, v.lo(5))
        return v.orders(on, sl=sl, typ=1, px=v.h, bars=4, dead=sl)
    return go(D, p, f)
