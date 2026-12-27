"""Strategies of part s07."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import V, go, lists, rule  # noqa: F401


# -- W6cKQFjfHGU ---------------------------------------------------------------------------------------------------------------------------

@lists
def _renko(c, box):
    """The colour of the last Renko brick at each close: 1 green, -1 red. Bricks stand on whole multiples of the box; a turn needs two boxes."""
    edge, d, out = None, 0, []
    for x in c:
        if edge is None:
            edge = math.floor(x / box) * box
        if x >= edge + (2 if d < 0 else 1) * box:
            edge, d = math.floor(x / box) * box, 1
        elif x <= edge - (2 if d > 0 else 1) * box:
            edge, d = math.ceil(x / box) * box, -1
        out.append(float(d))
    return np.array(out)


def _brick(v, box):
    return v._get(("s07renko", box), lambda W: _renko(W.c, box))


@rule("s07-01", tf=1)
def s07_01(D, p):
    """1-minute chart: last 100-dollar Renko brick green, price over EMA 10 and 30, EMA 10 over EMA 30; out when one of the two turns."""
    def f(v):
        up = (_brick(v, 100.0) > 0) & (v.ema(10) > v.ema(30)) & (v.c > v.ema(10)) & (v.c > v.ema(30))
        return v.orders(once(up, (_brick(v, 100.0) < 0) | (v.ema(10) < v.ema(30))), sl=v.c - 200.0)
    return go(D, p, f, out=lambda v: (_brick(v, 100.0) < 0) | (v.ema(10) < v.ema(30)))


@rule("s07-02", tf=1, tlm=1)
def s07_02(D, p):
    """1-minute Supertrend with ATR 1 and factor 3.1 is up and price is above EMA 10 and EMA 30; the line is the stop, out when it turns."""
    def f(v):
        line, d = v.supertrend(1, 3.1)
        up = (d > 0) & (v.c > v.ema(10)) & (v.c > v.ema(30)) & (v.ema(10) > v.ema(30))
        return v.orders(once(up, d < 0), sl=line)
    return go(D, p, f, out=lambda v: v.supertrend(1, 3.1)[1] < 0,
              trail=lambda v: np.where(v.supertrend(1, 3.1)[1] > 0, v.supertrend(1, 3.1)[0], NAN))


# -- 1HkTNXLEI9U ---------------------------------------------------------------------------------------------------------------------------

def _up45(W):
    """The 4-hour chart is bullish: EMA 9 and EMA 11 above EMA 45."""
    return (W.ema(9) > W.ema(45)) & (W.ema(11) > W.ema(45))


@rule("s07-03", tf=15, rr1=2.0)
def s07_03(D, p):
    """4-hour EMA 9 and 11 over EMA 45: buy when a 15-minute candle dips to the 4-hour EMA 45 and closes above it, green."""
    def f(v):
        e = v.htf(240, lambda W: W.ema(45))
        on = v.htf(240, _up45) & (v.l <= e) & (v.c > e) & v.green
        return v.orders(on, sl=np.minimum(v.lo(4), e) - .5 * v.atr(14))
    return go(D, p, f)


@rule("s07-04", tf=15, rr1=2.0)
def s07_04(D, p):
    """4-hour chart bullish: on the 15-minute chart price came back to EMA 45 in the last 12 candles and EMA 9 crosses above EMA 11 over EMA 45."""
    def f(v):
        on = xup(v.ema(9), v.ema(11)) & (v.c > v.ema(45)) & was(v.l <= v.ema(45), 12) & v.htf(240, _up45)
        return v.orders(on, sl=v.lo(12) - .1 * v.atr(14))
    return go(D, p, f)


# -- H6JwgwxtsEI ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-05", tf=15, dmax=2, mh=1440)
def s07_05(D, p):
    """Yesterday's low was swept today and yesterday's high not yet: buy the 15-minute close back above yesterday's low, target yesterday's high."""
    def f(v):
        hi, lo, _, _ = v.days()
        day = v.mod == 0
        i = np.arange(v.n)
        k = np.minimum(i - np.maximum.accumulate(np.where(day, i, 0)) + 1, 96)
        low = _since_open(v.l, day, np.minimum)
        top = _since_open(v.h, day, np.maximum)
        on = xover(v.c, lo) & (low < lo) & (top < hi) & (k > 1)
        return v.orders(on, sl=low - .25 * v.atr(14), tp1=hi)
    return go(D, p, f)


@lists
def _run(x, new, most):
    out, y = [], None
    for a, b in zip(x, new):
        y = a if b or y is None else (max(y, a) if most else min(y, a))
        out.append(y)
    return np.array(out)


def _since_open(x, new, how):
    return _run(x, new, how is np.maximum)


@rule("s07-06", tf=3, rr1=2.0)
def s07_06(D, p):
    """Support = the last swing low of the 1-hour chart. Price comes down to it, a 3-minute candle closes over the candle before: buy."""
    def f(v):
        s = v.htf(60, lambda W: W.swings(5)[4])
        a = v.htf(60, lambda W: W.atr(14))
        near = was(v.l <= s + .15 * a, 5) & (v.lo(5) > s - .5 * a)
        on = near & (v.c > s) & v.green & (v.c > lag(v.h))
        return v.orders(once(on, v.l > s + a), sl=np.minimum(v.lo(10), s) - .1 * a)
    return go(D, p, f)


# -- JXcsh-fPdgA ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-07", tf=60, dirn=1, rr1=2.0)
def s07_07(D, p):
    """1-hour chart, buys only: MACD line crosses above its signal line, RSI 14 was below 50 and is rising, not above 70."""
    def f(v):
        m, s, _ = v.macd()
        r = v.rsi(14)
        on = xup(m, s) & was(r < 50, 5) & (r > lag(r)) & (r < 70)
        return v.orders(on, sl=np.minimum(v.swings(3)[4], v.l))
    return go(D, p, f, out=lambda v: v.rsi(14) >= 70)


# -- 5RqTWAPjmBc ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-08", tf=240, dirn=2)
def s07_08(D, p):
    """Sells only, 4-hour chart: under EMA 225 a candle breaks through the upper Donchian band (20): sell; out under the middle or over the EMA."""
    def f(v):                                                         # a buyer's view: over the EMA, down through the lower band
        _, lo, _ = v.dc(20)
        on = (v.l < lo) & (v.c > v.ema(225))
        return v.orders(on)
    return go(D, p, f, out=lambda v: (v.c > (v.hi(20) + v.lo(20)) / 2) | (v.c < v.ema(225)))


# -- vdHhNsiuDzA ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-09", tf=240, rr1=1.0)
def s07_09(D, p):
    """4-hour chart: price over EMA 200, MACD crosses up, the Parabolic SAR dot is under the candle; stop at the dot, target the same distance."""
    def f(v):
        m, s, _ = v.macd()
        dot, d = v.psar()
        return v.orders(xup(m, s) & (v.c > v.ema(200)) & (d > 0) & (dot < v.l), sl=dot)
    return go(D, p, f)


# -- kPafNka35s0 ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-10", tf=240)
def s07_10(D, p):
    """Squeeze Momentum, 4-hour chart: histogram over zero and rising while the squeeze is off (white cross): buy; out when the bar gets smaller."""
    def f(v):
        on, m = v.squeeze(20, 2.0, 1.5)
        return v.orders(first(~on & (m > 0) & (m > lag(m))))
    return go(D, p, f, out=lambda v: (lambda m: (m < lag(m)) | (m < 0))(v.squeeze(20, 2.0, 1.5)[1]))


# -- second setups of the videos above -------------------------------------------------------------------------------------------------------

def _big(v):
    """The colour of the big Renko bricks, 0.66% of the price each (163 points of 24,700 in W6cKQFjfHGU)."""
    return v._get(("s07big",), lambda W: _renko(W.sg * np.log(np.abs(W.c)), .0066))


@rule("s07-11", tf=1)
def s07_11(D, p):
    """Big Renko bricks (0.66%) green; the small 100-dollar bricks went red against them and turn green again: buy, target one big brick."""
    def f(v):
        s = _brick(v, 100.0)
        return v.orders((_big(v) > 0) & (s > 0) & (lag(s) < 0), sl=v.c - 200.0, tp1=v.c + v.pct(.0066))
    return go(D, p, f, out=lambda v: _brick(v, 100.0) < 0)


@rule("s07-12", tf=15, rr1=2.0)
def s07_12(D, p):
    """4-hour EMA 9 and 11 over EMA 45: a 15-minute candle dips into the small zone between the 4-hour EMA 9 and 11 and closes above it, green."""
    def f(v):
        a, b = v.htf(240, lambda W: np.maximum(W.ema(9), W.ema(11))), v.htf(240, lambda W: np.minimum(W.ema(9), W.ema(11)))
        on = v.htf(240, _up45) & (v.l <= a) & (v.c > a) & v.green & (v.lo(4) > v.htf(240, lambda W: W.ema(45)))
        return v.orders(once(on, v.c > a + v.atr(14)), sl=np.minimum(v.lo(4), b) - .5 * v.atr(14))
    return go(D, p, f)


@rule("s07-13", tf=15, dirn=1, rr1=2.0)
def s07_13(D, p):
    """15-minute chart, buys only: the MACD line crossed its signal in the last 5 candles and is still above it, now RSI 14 crosses above 50."""
    def f(v):
        m, s, _ = v.macd()
        r = v.rsi(14)
        return v.orders(xover(r, 50) & was(xup(m, s), 5) & (m > s) & (r < 70), sl=np.minimum(v.swings(3)[4], v.l))
    return go(D, p, f, out=lambda v: v.rsi(14) >= 70)


@rule("s07-14", tf=60, tlm=1)
def s07_14(D, p):
    """1-hour chart: over EMA 200 the MACD crosses up with the Parabolic SAR dot below; the dots are the trailing stop, no target."""
    def f(v):
        m, s, _ = v.macd()
        dot, d = v.psar()
        return v.orders(xup(m, s) & (v.c > v.ema(200)) & (d > 0) & (dot < v.l), sl=dot)
    return go(D, p, f, out=lambda v: v.psar()[1] < 0, trail=lambda v: np.where(v.psar()[1] > 0, v.psar()[0], NAN))


# -- 61CHdPSd51A ---------------------------------------------------------------------------------------------------------------------------

@lists
def _best_since(on, h):
    """The highest high since `on` was last true (that candle not included); nan before the first and on that candle."""
    best, out = NAN, []
    for a, x in zip(on, h):
        if a:
            best = -INF
            out.append(NAN)
        else:
            best = max(best, x) if best == best else NAN
            out.append(best)
    return np.array(out)


def _cross920(W):
    """EMA 9 crosses above EMA 20 with a green candle and the EMA 20 already sloping up."""
    e = W.ema(20)
    return xup(W.ema(9), e) & W.green & (e - lag(e, 3) > .1 * W.atr(14))


def _hourly920(v):
    """(signal on the 5-minute candle that ends the hour, its stop price)"""
    return v.htf(60, _cross920) & (v.e % 60 == 0), v.htf(60, lambda W: W.ema(20)) - 100.0


@rule("s07-15", tf=5, f1=.5, rr1=2.0)
def s07_15(D, p):
    """1-hour EMA 9/20 cross with a candle of the same colour and a sloping EMA 20; half off at 1:2, the rest out on a 5-minute close under EMA 20."""
    def f(v):
        on, sl = _hourly920(v)
        return v.orders(on, sl=sl)

    def out(v):
        on, sl = _hourly920(v)
        goal = when(on, v.c + 2 * (v.c - sl))
        back = v.htf(60, lambda W: W.ema(9) < W.ema(20)) & (v.e % 60 == 0)
        return ((_best_since(on, v.h) >= goal) & (v.c < v.ema(20))) | back
    return go(D, p, f, out=out)


# -- KTzZ5DIRrX4 ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-16", tf=15, rr1=2.0)
def s07_16(D, p):
    """Yesterday was an inside day (its range inside the day before): buy the first 15-minute close above its high, stop at its low."""
    def f(v):
        hi, lo, _, _ = v.days()
        on = v.htf(1440, lambda W: W.inside()) & (v.c > hi)
        return v.orders(once(on, v.mod == 0), sl=lo)
    return go(D, p, f)


@rule("s07-17", tf=60, rr1=2.0)
def s07_17(D, p):
    """1-hour chart over yesterday's high: an inside bar forms and one of the next 4 candles closes above it: buy, stop at the inside bar's low."""
    def f(v):
        ib = v.inside()
        top, k = when(ib, v.h), since(ib)
        on = (k >= 1) & (k <= 4) & (v.c > top) & (lag(v.c) <= top) & (v.c > v.days()[0])
        return v.orders(on, sl=when(ib, v.l))
    return go(D, p, f)


# -- jYIXUajQq9k ---------------------------------------------------------------------------------------------------------------------------

@rule("s07-18", tf=60, dirn=1)
def s07_18(D, p):
    """1-hour Bollinger 32 / 3: after a close above the upper band the first candle that opens below it gives the buy; 850 / 965 dollars."""
    def f(v):
        _, up, _ = v.bb(32, 3.0)
        on = once(v.o < up, lag(v.c > up, 1, False))
        return v.orders(on, sl=v.c - 850.0, tp1=v.c + 965.0)
    return go(D, p, f, out=lambda v: xdn(v.sma(15), v.sma(25)))


# -- lAHPN8iKioo ---------------------------------------------------------------------------------------------------------------------------

def _ribbon(v):
    """Upper and lower edge of the EMA ribbon: EMA 20, 25, 30, 35, 40, 45, 50 and 55."""
    e = [v.ema(n) for n in range(20, 60, 5)]
    return np.maximum.reduce(e), np.minimum.reduce(e)


@rule("s07-19", tf=240, dirn=1)
def s07_19(D, p):
    """4-hour EMA ribbon (20 to 55), buys only: first close above all eight lines; out at a close below all of them; stop under the recent low."""
    def f(v):
        top, bot = _ribbon(v)
        return v.orders(once(v.c > top, v.c < bot), sl=v.lo(10))
    return go(D, p, f, out=lambda v: v.c < _ribbon(v)[1])


@rule("s07-20", tf=240, dirn=1)
def s07_20(D, p):
    """4-hour EMA ribbon, buys only: after the break above it price comes back to the ribbon and closes green above it again: buy the retest."""
    def f(v):
        top, bot = _ribbon(v)
        brk = once(v.c > top, v.c < bot)
        k = since(brk)
        on = (k >= 1) & (k <= 30) & (since(v.c < bot) > k) & (v.l <= top) & (v.c > top) & v.green
        return v.orders(once(on, brk), sl=np.minimum(v.lo(3), bot))
    return go(D, p, f, out=lambda v: v.c < _ribbon(v)[1])


# -- Oz3FEKbGZEg ---------------------------------------------------------------------------------------------------------------------------

def _turtle(D, p, n, x):
    """A stop order at the n-day high each day, stop two N (20-day ATR) under it, out at a new x-day low."""
    def f(v):
        px = v.hi(n)
        ok = np.isfinite(px) & (np.arange(v.n) >= n)
        return v.orders(ok, sl=px - 2 * v.atr(20), typ=1, px=px, bars=1)
    return go(D, p, f, trail=lambda v: v.lo(x))


@rule("s07-21", tf=1440, tlm=1)
def s07_21(D, p):
    """Turtle system 1, daily chart: buy the break of the 20-day high, stop two N away, out at a new 10-day low."""
    return _turtle(D, p, 20, 10)


@rule("s07-22", tf=1440, tlm=1)
def s07_22(D, p):
    """Turtle system 2, daily chart: buy the break of the 55-day high, stop two N away, out at a new 20-day low."""
    return _turtle(D, p, 55, 20)
