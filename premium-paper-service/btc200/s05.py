"""Strategies of part s05."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import V, go, lists, rule  # noqa: F401


# -- yvcrorvj448 ---------------------------------------------------------------------------------------------------------------------------

@lists
def _bullet(h, l, c, win, ph, phi, look, wait):
    """In a time window: the low of the hours before is swept, a close above the last small swing high, a price gap in that move up."""
    px, sl, top = [], [], []
    lev = hi = mn = NAN
    mi, bi, st = 0, -1, 9
    for i in range(len(c)):
        p = s = t = NAN
        if win[i] and not (i and win[i - 1]) and i >= look:
            lev, hi, st, mn = min(l[i - look:i]), max(h[i - look:i]), 0, INF
        if win[i] and st < 3:
            if st == 0 and l[i] < lev:
                st = 1
            if st and l[i] < mn:
                mn, mi, st = l[i], i, 1
            if st == 1 and phi[i] >= 0 and i > mi and c[i] > ph[i]:
                st, bi = 2, i
            if st == 2:
                if i - bi > wait:
                    st = 3
                else:
                    for j in range(i, mi, -1):
                        if j >= mi + 1 and l[j] > h[j - 2]:
                            p, s, t, st = l[j], mn, hi, 3
                            break
        px.append(p)
        sl.append(s)
        top.append(t)
    return np.array(px), np.array(sl), np.array(top)


@rule("s05-01", tf=1)
def s05_01(D, p):
    """Three hours of the day: a low of the 3 hours before is swept, a 1-minute close over the last swing high, limit order at the gap left behind."""
    def f(v):
        win = v.between(480, 540) | v.between(870, 960) | v.between(1140, 1200)
        a, ai = v.swings(3)[:2]
        px, low, top = _bullet(v.h, v.l, v.c, win, a, ai, 180, 5)
        sl = low - .1 * v.atr(14)
        tp = np.maximum(top, px + 2 * (px - sl))
        return v.orders(np.isfinite(px), sl=sl, tp1=tp, typ=2, px=px, bars=60, dead=sl, dead_up=tp)
    return go(D, p, f)


# -- DhnwMO6bjQg ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-02", tf=240, dirn=1)
def s05_02(D, p):
    """4-hour chart, buys only: close above the upper Keltner band (EMA 24, 2 ATR); out at a close below the middle line."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.kc(24, 2.0)[1])), out=lambda v: v.c < v.ema(24))


@rule("s05-03", tf=120, dirn=1)
def s05_03(D, p):
    """2-hour chart, buys only: close above the upper Bollinger band of 100 candles; out at a close below its middle line."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.bb(100, 2.0)[1])), out=lambda v: v.c < v.sma(100))


# -- rK2BrvgZhHA ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-04", tf=1440, dirn=1)
def s05_04(D, p):
    """Daily chart, buys only: MACD crosses above its signal line, price over the Supertrend 5/2, RSI below 73; out when MACD falls below it."""
    def f(v):
        m, s, _ = v.macd(12, 26, 9)
        return v.orders(xup(m, s) & (v.c > v.supertrend(5, 2.0)[0]) & (v.rsi(14) < 73))
    return go(D, p, f, out=lambda v: v.macd(12, 26, 9)[0] < v.macd(12, 26, 9)[1])


# -- 9td8RYTWDok ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-05", tf=1440, dirn=1)
def s05_05(D, p):
    """Daily chart, buys only: with the 10-day average above the 50-day average price closes back above the 10-day average; out below it."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.sma(10)) & (v.sma(10) > v.sma(50))), out=lambda v: v.c < v.sma(10))


# -- eDntJ9a9zEU ---------------------------------------------------------------------------------------------------------------------------

def _turns(x, L, R):
    """The last two confirmed swing highs and lows of an oscillator: (high, candle, high before, candle, low, candle, low before, candle)."""
    return B.pivots(x, x, L, R)


def _through(n, a, ai, a2, a2i):
    """The straight line through two swing points, carried on to each candle."""
    return np.where(a2i >= 0, a + (a - a2) / np.maximum(ai - a2i, 1) * (np.arange(n) - ai), NAN)


@rule("s05-06", tf=720, rr1=2.0, mh=28800)
def s05_06(D, p):
    """12-hour chart: the RSI squeezes between a falling line over its highs and a rising line under its lows and breaks out of the upper one."""
    def f(v):
        r = v.rsi(14)
        a, ai, a2, a2i, b, _, b2, b2i = _turns(r, 2, 2)
        line = _through(v.n, a, ai, a2, a2i)
        on = (a < a2) & (b > b2) & (b2i >= 0) & (r > line) & (lag(r) <= lag(line))
        return v.orders(on, sl=v.lo(6) - .1 * v.atr(14))
    return go(D, p, f)


@rule("s05-07", tf=720, dirn=2, rr1=2.0, mh=28800)
def s05_07(D, p):
    """12-hour chart, sells only: three RSI tops, the middle one the highest; sell when the third is confirmed. Written upside down: three lows."""
    def f(v):
        r = v.rsi(14)
        _, _, _, _, b, bi, b2, b2i = _turns(r, 2, 2)
        k = np.maximum(bi + 1, 0)                                     # the candle before the last low was confirmed: then b2 was the last one
        b3 = np.where(bi >= 0, b2[np.minimum(k, v.n - 1)], NAN)
        new = (bi >= 0) & (np.arange(v.n) == bi + 2)
        mid = v.l[np.maximum(b2i, 0)]
        on = new & (b2 < b) & (b2 < b3) & (b2 < 40)
        return v.orders(on, sl=np.minimum(mid, v.lo(5)) - .1 * v.atr(14))
    return go(D, p, f)


# -- LBSyM7DwzIg ---------------------------------------------------------------------------------------------------------------------------

@lists
def _renko_cloud(y, box, a, b, cc, shift):
    """Renko bricks of a fixed size on the logarithm of the price, Ichimoku worked out on the bricks. At each close: (close of the last brick,
    base line, top of the cloud, bottom of the cloud)."""
    hi, lo, A, S = [], [], [], []
    q, k, t, u = [], [], [], []
    edge, d = None, 0
    now = (NAN, NAN, NAN, NAN)
    for x in y:
        if edge is None:
            edge = math.floor(x / box)
        while True:
            if x >= (edge + (2 if d < 0 else 1)) * box:
                edge += 2 if d < 0 else 1
                d = 1
                hi.append(edge)
                lo.append(edge - 1)
            elif x <= (edge - (2 if d > 0 else 1)) * box:
                edge -= 2 if d > 0 else 1
                d = -1
                hi.append(edge + 1)
                lo.append(edge)
            else:
                break
            n = len(hi)
            mid = lambda m: (max(hi[-m:]) + min(lo[-m:])) / 2 if n >= m else NAN      # noqa: E731, B023
            base = mid(b)
            A.append((mid(a) + base) / 2)
            S.append(mid(cc))
            i = n - 1 - shift
            one, two = (A[i], S[i]) if i >= 0 else (NAN, NAN)
            now = (edge * 1.0, base, max(one, two), min(one, two)) if one == one and two == two else (edge * 1.0, base, NAN, NAN)
        q.append(now[0])
        k.append(now[1])
        t.append(now[2])
        u.append(now[3])
    return np.array(q), np.array(k), np.array(t), np.array(u)


def _bricks(v):
    return v._get(("s05renko",), lambda W: _renko_cloud(np.sign(W.c) * np.log(np.abs(W.c)), math.log(1.01), 9, 26, 52, 25))


@rule("s05-08", tf=60)
def s05_08(D, p):
    """Renko bricks of 1% with the Ichimoku base line and cloud: a brick closes above both buys; out inside the cloud (buys), over the base line (sells)."""
    def f(v):
        q, k, top, _ = _bricks(v)
        return v.orders(first((q > k) & (q > top)))

    def out(v):
        q, k, top, _ = _bricks(v)
        return q < (top if v.sg > 0 else k)
    return go(D, p, f, out=out)


# -- LpaeJt9kT9A ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-09", tf=1, rr1=1.25)
def s05_09(D, p):
    """1-minute chart: in the direction of the 30-minute trend price pulls back to the 200 EMA and turns there; target 1.25 times the stop."""
    def f(v):
        e = v.ema(200)
        up = v.htf(30, lambda W: (W.c > W.ema(50)) & (W.ema(50) > lag(W.ema(50), 3)))
        away = always(lag(v.l > e, 1, False), 30) | (count(lag(v.l > e, 1, False), 60) >= 55)
        near = was(v.l <= e, 5)
        on = up & near & was(away, 5) & (v.c > e) & v.green & (v.c > lag(v.h))
        return v.orders(once(on, away & (v.l > e)), sl=v.lo(10) - v.atr(200))
    return go(D, p, f)


# -- KeTtOwj5mrQ ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-10", tf=15, hs=.006, rr1=2.5)
def s05_10(D, p):
    """Parabolic SAR flips below price while price is above the 50 EMA; stop 0.6%, target 2.5 times the stop."""
    def f(v):
        d = v.psar(.02, .02, .2)[1]
        return v.orders((d > 0) & (lag(d) < 0) & (v.c > v.ema(50)))
    return go(D, p, f)


# -- mTqDJxet7SY ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-12", tf=240)
def s05_12(D, p):
    """4-hour Stochastic 14/3/3: buy when it rises back over 20, turn round when it falls back under 80."""
    return go(D, p, lambda v: v.orders(xover(v.stoch(14, 3, 3)[0], 20)), out=lambda v: xdn(v.stoch(14, 3, 3)[0], 80))


# -- ecLBBRrlOoA ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-13", tf=1440, dirn=1)
def s05_13(D, p):
    """Daily Donchian breakout, buys only: close above the 20-day high while price is above its 200-day average; stop and exit at the middle."""
    def f(v):
        top, _, mid = v.dc(20)
        return v.orders((v.c > top) & (v.c > v.sma(200)), sl=mid)
    return go(D, p, f, out=lambda v: v.c < v.dc(20)[2])


# -- rOZzlU5QBoY ---------------------------------------------------------------------------------------------------------------------------

def _to_resistance(v, sl, n, least):
    """The highest high of the last n candles, but at least `least` times the stop distance away."""
    return np.maximum(v.hi(n), v.c + least * (v.c - sl))


@rule("s05-14", tf=5)
def s05_14(D, p):
    """5-minute chart: EMA 10 over EMA 55, squeeze momentum over zero and rising, ADX over 20 and rising."""
    def f(v):
        _, m = v.squeeze(20, 2.0, 1.5)
        a = v.adx(14)[0]
        on = (v.ema(10) > v.ema(55)) & (m > 0) & (m > lag(m)) & (a > 20) & (a > lag(a))
        sl = v.lo(20) - .1 * v.atr(14)
        return v.orders(first(on), sl=sl, tp1=_to_resistance(v, sl, 100, 1.5))
    return go(D, p, f)


@rule("s05-15", tf=5)
def s05_15(D, p):
    """5-minute chart, turn: EMA 10 under EMA 55, squeeze momentum below zero but rising, ADX over 20 and falling."""
    def f(v):
        _, m = v.squeeze(20, 2.0, 1.5)
        a = v.adx(14)[0]
        on = (v.ema(10) < v.ema(55)) & (m < 0) & (m > lag(m)) & (a > 20) & (a < lag(a))
        sl = v.lo(20) - .1 * v.atr(14)
        return v.orders(first(on), sl=sl, tp1=_to_resistance(v, sl, 40, 1.5))
    return go(D, p, f)


# -- 9DMzHxFELQk ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-16", tf=15, dmax=1)
def s05_16(D, p):
    """Power of three: range 19:00-04:00 UTC, false break of one side 04:00-10:00, trade the other way 10:00-19:00."""
    def f(v):
        a, b = v.mod == 240, v.mod == 600                              # the first candle after the range, the first after the false break
        top, low = when(a, lag(v.hi(36))), when(a, lag(v.lo(36)))
        m_top, m_low = when(b, lag(v.hi(24))), when(b, lag(v.lo(24)))
        on = v.between(600, 960) & (m_low < low) & (m_top < top) & (v.c > low) & v.green & (v.c > lag(v.h))
        sl = np.minimum(m_low, v.lo(8)) - .1 * v.atr(14)
        end = (v.e - v.tf) // DAY * DAY + 1140.0
        return v.orders(once(on, b), sl=sl, tp1=np.maximum(top, v.c + 1.5 * (v.c - sl)), tx=end)
    return go(D, p, f)


# -- S2vJcbVXNkQ ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-17", tf=5, dirn=1, hs=.06)
def s05_17(D, p):
    """5-minute chart, buys only: MACD crosses above its signal line while the CCI is under -50; target 1%, stop 6%."""
    def f(v):
        m, s, _ = v.macd(12, 26, 9)
        return v.orders(xup(m, s) & (v.cci(14) <= -50), tp1=v.c + v.pct(.01))

    def out(v):
        m, s, _ = v.macd(12, 26, 9)
        return xdn(m, s) & (v.cci(14) >= 100)
    return go(D, p, f, out=out)


# -- PL3aAT4jZ0U ---------------------------------------------------------------------------------------------------------------------------

def _last_leg(v, L):
    """The last upswing of the chart from confirmed swings: (its low, its high, the candle of the high)."""
    a, ai, _, _, b, bi, b2, b2i = v.swings(L)
    old = bi > ai                                                      # a new swing low came after the high: the leg began at the low before
    low, li = np.where(old, b2, b), np.where(old, b2i, bi)
    ok = (li >= 0) & (ai > li)
    return np.where(ok, low, NAN), np.where(ok, a, NAN), ai


@rule("s05-18", tf=15)
def s05_18(D, p):
    """A hammer candle at the 60% to 70% pullback of the last up move; stop under the hammer, target the top of the move."""
    def f(v):
        low, top, ti = _last_leg(v, 8)
        w = top - low
        body = np.abs(v.c - v.o)
        hammer = (np.minimum(v.o, v.c) - v.l >= 2 * body) & (v.h - np.maximum(v.o, v.c) <= .3 * v.rng) & (v.rng > .6 * v.atr(14))
        i = np.arange(v.n)
        held = v.lo(8) >= low                                          # the start of the move is not broken
        on = hammer & held & (w >= 4 * v.atr(14)) & (v.l <= top - .6 * w) & (v.c >= top - .7 * w) & (i - ti <= 96)
        return v.orders(on, sl=v.l - .1 * v.atr(14), tp1=top)
    return go(D, p, f)


# -- V7m0zdfmUWs ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-19", tf=5, rr1=3.0)
def s05_19(D, p):
    """Supertrend 10/2.1 turns up and EMA 7 crosses above EMA 13 with a steep angle; stop under the candle and the EMAs, target 3 times the stop."""
    def f(v):
        a, b, d = v.ema(7), v.ema(13), v.supertrend(10, 2.1)[1]
        flip = (d > 0) & (lag(d) < 0)
        on = (d > 0) & (a > b) & (a - lag(a, 3) >= .5 * v.atr(14)) & was(flip, 6) & was(xup(a, b), 6)
        return v.orders(first(on), sl=np.minimum(v.lo(2), b) - .1 * v.atr(14))
    return go(D, p, f)


# -- GLc_WSKq3m8 ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-11", tf=180, dirn=1)
def s05_11(D, p):
    """3-hour chart, buys only: the 10 EMA crosses above the 20 EMA; out when it crosses back below."""
    return go(D, p, lambda v: v.orders(xup(v.ema(10), v.ema(20))), out=lambda v: v.ema(10) < v.ema(20))


# -- EZmlBvt0f7k ---------------------------------------------------------------------------------------------------------------------------

@rule("s05-20", tf=5, rr1=2.0)
def s05_20(D, p):
    """5-minute chart: a close above the high of the last 24 hours is momentum: buy; stop under the last hour, target twice the stop."""
    def f(v):
        top = v.dc(288)[0]
        return v.orders(first(v.c > top), sl=v.lo(12) - .1 * v.atr(14))
    return go(D, p, f)


# -- 65Y8BEY1wN8 ---------------------------------------------------------------------------------------------------------------------------

@lists
def _swept(l, c, o, b, bi, most):
    """The last swing low was broken and a green candle closes back above it at most `most` candles later: (the low of the sweep there, else nan)."""
    out, lev, at, mn = [], NAN, -1, NAN
    seen = -1
    for i in range(len(c)):
        x = NAN
        if bi[i] != seen and bi[i] >= 0 and at < 0:
            seen, lev = bi[i], b[i]
        if at < 0 and l[i] < lev:
            at, mn = i, l[i]
        if at >= 0:
            mn = min(mn, l[i])
            if i - at > most:
                at, lev, seen = -1, NAN, bi[i]
            elif c[i] > lev and c[i] > o[i]:
                x, at, lev, seen = mn, -1, NAN, bi[i]
        out.append(x)
    return np.array(out)


def _sweep(v, L, most):
    _, _, _, _, b, bi, _, _ = v.swings(L)
    return _swept(v.l, v.c, v.o, b, bi, most)


@rule("s05-21", tf=1, rr1=2.0)
def s05_21(D, p):
    """1-minute chart in an up trend: price breaks the last swing low, a green candle closes back above it: buy. Not at the weekend."""
    def f(v):
        def up(W):
            a, ai, a2, _, b, _, b2, _ = W.swings(3)
            return (a > a2) & (b > b2) & (W.c > W.ema(50))
        low = _sweep(v, 5, 5)
        return v.orders(np.isfinite(low) & v.htf(5, up) & (v.dow < 5), sl=low - .2 * v.atr(14))
    return go(D, p, f)


@rule("s05-22", tf=1, rr1=2.0)
def s05_22(D, p):
    """1-minute chart, sideways: price breaks the lower edge of the last 2 hours' range and a green candle closes back inside: buy. Not at the weekend."""
    def f(v):
        top, low, mid = v.dc(120)
        wide = top - low
        flat = (np.abs(lag(v.ema(50)) - lag(v.ema(50), 60)) <= .2 * wide) & (wide >= 4 * v.atr(60))
        broke = v.l < low
        edge = when(first(broke), low)
        n = since(first(broke))
        on = (n <= 5) & (v.c > edge) & v.green & was(flat & first(broke), 6) & (v.dow < 5)
        return v.orders(once(on, first(broke)), sl=v.lo(6) - .2 * v.atr(14))
    return go(D, p, f)


# -- C03pssZkDRM ---------------------------------------------------------------------------------------------------------------------------

def _three(v):
    """True while the Supertrends 12/3, 10/1 and 11/2 are all up."""
    return (v.supertrend(12, 3.0)[1] > 0) & (v.supertrend(10, 1.0)[1] > 0) & (v.supertrend(11, 2.0)[1] > 0)


@rule("s05-23", tf=5)
def s05_23(D, p):
    """Three Supertrends (12/3, 10/1, 11/2) are all up: buy; out when one of them turns down."""
    return go(D, p, lambda v: v.orders(first(_three(v))), out=lambda v: ~_three(v))
