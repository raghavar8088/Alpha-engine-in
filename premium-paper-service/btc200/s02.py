"""Strategies of part s02."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import V, go, rule  # noqa: F401


@rule("s02-01", tf=1440)
def s02_01(D, p):
    """Daily chart: the 2-day SMA crosses the 116-day SMA; in the trade until the opposite cross."""
    return go(D, p, lambda v: v.orders(xup(v.sma(2), v.sma(116))), out=lambda v: v.sma(2) < v.sma(116))


@rule("s02-02", tf=15)
def s02_02(D, p):
    """The 50 EMA flips: after a range round it price closes on its other side, comes back to it and holds."""
    def f(v, trend=False):
        e = v.ema(50)
        n = since(xup(v.c, e))
        busy = count((v.l <= e) & (v.h >= e), 32) >= 4
        on = (n >= 1) & (n <= 12) & (since(xdn(v.c, e)) > n) & (v.l <= e + v.pct(.0005)) & (v.c > e) & v.green & busy
        if trend:
            on &= v.htf(240, lambda W: W.c > W.ema(50))
        return v.orders(once(on, xup(v.c, e)), sl=e - v.pct(.0036), tp1=v.c + v.pct(.0072))
    return go(D, p, f, sells=lambda v: f(v, True))


@rule("s02-03", tf=15)
def s02_03(D, p):
    """A pullback to the 50 EMA is rejected on the side of the 4-hour 50 EMA; entry beyond the candle that was rejected."""
    def f(v):
        e = v.ema(50)
        up = v.htf(240, lambda W: W.c > W.ema(50))
        came = always(lag(v.c > e, 1, False), 8) & was(v.l > e + v.atr(14), 24)
        return v.orders(up & came & (v.l <= e) & (v.c > e), sl=e - v.pct(.0036), tp1=v.h + v.pct(.0072), typ=1, px=v.h, bars=4, dead=e - v.pct(.0036))
    return go(D, p, f)


@rule("s02-04", tf=1, hs=.005, f1=.5, rr1=1.0, bea=1, rr2=1.5)
def s02_04(D, p):
    """RSI 14 of the 5-minute chart falls to 30; buy at the first uptick of the 1-minute MACD histogram; stop 0.5%, target 0.75%."""
    def f(v):
        low = v.htf(5, lambda W: W.rsi(14)) <= 30
        _, _, m = v.macd(12, 26, 9)
        tick = (m > lag(m)) & (lag(m) <= lag(m, 2)) & (m < 0)
        return v.orders(once(was(low, 10) & tick, first(low)))
    return go(D, p, f)


@rule("s02-05", tf=60, mh=10080)
def s02_05(D, p):
    """The low of a range is swept and taken back (a trap for the sellers), then the 9 EMA crosses above the 20 EMA."""
    def f(v):
        lo = v.dc(20)[1]
        swept = v.l < lo
        trap = was(swept, 4) & (v.c > when(swept, lo))
        sl = v.lo(16) - .1 * v.atr(14)
        on = xup(v.ema(9), v.ema(20)) & (v.c > v.ema(9)) & was(trap, 12)
        return v.orders(on, sl=sl, tp1=np.maximum(v.hi(48), v.c + 1.5 * (v.c - sl)))
    return go(D, p, f)


@rule("s02-06", tf=60, mh=10080)
def s02_06(D, p):
    """A fast one-way fall stops at an old swing low: three candles without a new low, the last one green; target two thirds of the way back."""
    def f(v):
        a, top, low = v.atr(14), lag(v.hi(10), 3), lag(v.lo(10), 3)
        _, _, _, _, b, _, b2, _ = v.piv(5)
        at = (np.abs(low - b) <= a) | (np.abs(low - b2) <= a)
        on = (top - low >= 3.5 * a) & (v.lo(3) > low) & (lag(v.lo(3), 3) <= low) & at & v.green
        sl, tp = low - .2 * a, low + (top - low) * 2 / 3
        return v.orders(on & (tp - v.c >= v.c - sl), sl=sl, tp1=tp)
    return go(D, p, f)


@rule("s02-07", tf=60, rr1=2.0, dirn=1)
def s02_07(D, p):
    """In a falling market price is at an old swing low and the volume spikes: buy the green candle; stop under the low, target 2R."""
    def f(v):
        a, low = v.atr(14), v.lo(3)
        _, _, _, _, b, _, b2, _ = v.piv(5)
        at = (np.abs(low - b) <= a) | (np.abs(low - b2) <= a)
        spike = was(v.v >= 2.5 * lag(v.vsma(20)), 3)
        return v.orders(first((v.c < v.ema(45)) & at & spike & v.green), sl=low - .2 * a)
    return go(D, p, f)


@rule("s02-08", tf=5, hs=.01, rr1=2.0)
def s02_08(D, p):
    """Above the 200 EMA the MACD crosses above its signal line while both are below zero; stop 1%, target 2%."""
    def f(v):
        m, s, _ = v.macd(12, 26, 9)
        return v.orders(xup(m, s) & (m < 0) & (s < 0) & (v.c > v.ema(200)))
    return go(D, p, f)


@rule("s02-09", tf=120, rr1=2.4)
def s02_09(D, p):
    """MACD 14/17/4 crosses its signal line on the side of a 45 EMA that has moved the same way for 13 candles."""
    def f(v):
        e = v.ema(45)
        m, s, _ = v.macd(14, 17, 4)
        return v.orders(xup(m, s) & (v.c > e) & (e > lag(e, 13)), sl=lag(v.lo(10)))
    return go(D, p, f)


@rule("s02-10", tf=5, rr1=2.0)
def s02_10(D, p):
    """Green cloud ahead, hidden bullish divergence of the RSI, then the RSI breaks its falling trend line; stop under the valley."""
    def f(v):
        r = v.rsi(14)
        _, _, a, b, one, two = v.ichimoku(9, 26, 52)
        x, xi, y, yi = B.pivots(r, r, 3, 3)[:4]
        line = x + (x - y) / np.maximum(xi - yi, 1) * (np.arange(v.n) - xi)
        hd, low = v.div(r, 3, 3, 60, hidden=True)
        on = first(was(hd, 20) & (x < y) & (yi >= 0) & (r > line)) & (one > two) & (v.c > np.minimum(a, b))
        sl = when(hd, low) - v.pct(.0002)
        return v.orders(on & (v.c > sl), sl=sl)
    return go(D, p, f)


@rule("s02-11", tf=1440, dirn=1)
def s02_11(D, p):
    """Gaussian Channel (144 days, 4 poles, 1.414 ranges): long while the daily close is above the upper band."""
    def top(v):
        b = (1 - math.cos(2 * math.pi / 144)) / (1.414 ** .5 - 1)
        k = -b + math.sqrt(b * b + 2 * b)

        def make(W):
            pc = np.r_[W.c[0], W.c[:-1]]
            x, y = (W.h + W.l + W.c) / 3, np.maximum(W.h, pc) - np.minimum(W.l, pc)
            for _ in range(4):
                x, y = B._smooth(x, 1, k), B._smooth(y, 1, k)
            return x + 1.414 * y
        return v._get(("gauss", 144, 4, 1.414), make)
    return go(D, p, lambda v: v.orders(xup(v.c, top(v))), out=lambda v: v.c < top(v))


@rule("s02-12", tf=1440, dirn=1)
def s02_12(D, p):
    """Daily close breaks out of the Keltner channel (20 EMA, 2 ATR) with the MACD above its signal line; stop 2.5 ATR, out under the 20 EMA."""
    def f(v):
        m, s, _ = v.macd(12, 26, 9)
        return v.orders(xup(v.c, v.kc(20, 2.0, 10)[1]) & (m > s), sl=v.c - 2.5 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < v.ema(20))


@rule("s02-13", tf=60)
def s02_13(D, p):
    """Mean reversion: the close falls below the 100 EMA less 2 ATR; stop 3 ATR, out when price is back at the EMA."""
    def f(v):
        a, e = v.atr(14), v.ema(100)
        return v.orders(xdn(v.c, e - 2 * a), sl=v.c - 3 * a)
    return go(D, p, f, out=lambda v: v.c > v.ema(100))


@lists
def _ny_monday(day, o, h, l):
    """High, low and open of the last New York Monday, from Tuesday to Sunday."""
    hi, lo, op, out = NAN, NAN, NAN, ([], [], [])
    for i, d in enumerate(day):
        if d == 0:
            hi, lo, op = (h[i], l[i], o[i]) if i == 0 or day[i - 1] != 0 else (max(hi, h[i]), min(lo, l[i]), op)
        for q, x in zip(out, (hi, lo, op)):
            q.append(NAN if d == 0 else x)
    return tuple(np.array(q) for q in out)


def _week(v):
    """(New York weekday, 0 = Monday; Monday's high, low and open; the daily Supertrend points up)"""
    day = ((v.e - v.tf - 300) // 1440 + 2) % 7
    return day, *_ny_monday(day, v.o, v.h, v.l), v.htf(1440, lambda W: W.supertrend(10, 3.0)[1] > 0)


@lists
def _run_low(out, l):
    """The lowest low of the candles in a row that closed outside, the candle that comes back included."""
    r, x = [], INF
    for i, a in enumerate(out):
        x = min(x, l[i]) if a or (i and out[i - 1]) else INF
        r.append(x)
        if not a:
            x = INF
    return np.array(r)


@rule("s02-14", tf=60, dmax=2)
def s02_14(D, p):
    """Monday range: a close outside, then the first close back inside, with the daily Supertrend; target the other side of the range."""
    def f(v):
        day, hi, lo, _, up = _week(v)
        out = v.c < lo
        sl = _run_low(out, v.l)
        on = lag(out, 1, False) & (v.c >= lo) & up & np.isin(day, (1, 2, 3, 6)) & (hi - v.c >= 2 * (v.c - sl))
        return v.orders(on, sl=sl, tp1=hi, back=(hi + lo) / 2)
    return go(D, p, f)


@rule("s02-15", tf=60, dmax=2)
def s02_15(D, p):
    """Monday's opening price is swept and taken back by a candle in the direction of the daily Supertrend; target the end of Monday's range."""
    def f(v):
        day, hi, lo, op, up = _week(v)
        sl = v.lo(3)
        on = (v.lo(2) < op) & (v.c > op) & v.green & (op <= (hi + lo) / 2) & up & np.isin(day, (1, 2, 3, 6)) & (hi - v.c >= 2 * (v.c - sl))
        return v.orders(first(on), sl=sl, tp1=hi)
    return go(D, p, f)


@rule("s02-16", tf=60, dirn=1)
def s02_16(D, p):
    """A quiet zone at the 45 EMA, then a volume spike lifts price out of it; out when a candle closes below the 45 EMA."""
    def f(v):
        hi, lo, e = lag(v.hi(16)), lag(v.lo(16)), v.ema(45)
        quiet = (hi - lo <= 4 * lag(v.atr(14))) & (np.abs((hi + lo) / 2 - lag(e)) <= 2 * lag(v.atr(14)))
        return v.orders(quiet & (v.c > hi) & (v.c > e) & (v.v >= 2 * lag(v.vsma(20))), sl=lo)
    return go(D, p, f, out=lambda v: v.c < v.ema(45))


@lists
def _pullback(o, h, l, c, top, topi, low, lowi, fast):
    """After a close above the last swing high: the zone is the lowest candle of that leg. fast = 0: price comes back slowly, makes a small swing
    low and sweeps it inside the zone; fast = 1: it falls straight through the zone, sweeps the low of the leg and closes above it again."""
    n = len(c)
    on, sl, broke, bos, zl, zh, peak, pk = [False] * n, [NAN] * n, -1, -1, NAN, NAN, NAN, 0
    for i in range(n):
        if topi[i] >= 0 and topi[i] != broke and c[i] > top[i]:
            broke = topi[i]
            j = min(range(topi[i], i + 1), key=l.__getitem__)
            zl, zh, bos, peak, pk = l[j], h[j], i, h[i], i
            continue
        if bos < 0:
            continue
        if h[i] > peak:
            peak, pk = h[i], i
        small = lowi[i] > pk
        if not fast and small and l[i] < low[i] <= c[i] and l[i] <= zh and c[i] > zl:
            on[i], sl[i], bos = True, min(l[i], zl), -1
        elif fast and not small and l[i] < zl <= c[i] and i - pk <= 16:
            on[i], sl[i], bos = True, l[i], -1
        elif c[i] < zl:
            bos = -1
    return np.array(on), np.array(sl)


@rule("s02-17", tf=15, rr1=3.0)
def s02_17(D, p):
    """Trend pullback: a slow fall into the demand zone sweeps a small low on the way; stop beyond the zone, target 3R."""
    def f(v):
        a, b = v.piv(8), v.piv(2)
        on, sl = _pullback(v.o, v.h, v.l, v.c, a[0], a[1], b[4], b[5], 0)
        return v.orders(on & ~v.between(990 - v.tf, 1110 - v.tf), sl=sl - v.pct(.0003))
    return go(D, p, f)


@rule("s02-18", tf=15, rr1=3.0)
def s02_18(D, p):
    """Trend pullback: a fast fall goes through the zone, sweeps the low where the leg began and closes above it again; target 3R."""
    def f(v):
        a, b = v.piv(8), v.piv(2)
        on, sl = _pullback(v.o, v.h, v.l, v.c, a[0], a[1], b[4], b[5], 1)
        return v.orders(on & ~v.between(990 - v.tf, 1110 - v.tf), sl=sl - v.pct(.0003))
    return go(D, p, f)


@lists
def _shift(h, l, c, hi, hii, lo, loi, wait):
    """A small swing low is swept; the first close above the last swing high before the lowest candle is the turn. (True there, the top of the
    lowest candle, its low)"""
    n = len(c)
    on, px, sl, at, k, used = [False] * n, [NAN] * n, [NAN] * n, -1, 0, -1
    for i in range(n):
        if at < 0:
            if loi[i] >= 0 and loi[i] != used and l[i] < lo[i]:
                at, k, used = i, i, loi[i]
        else:
            if l[i] < l[k]:
                k = i
            if i - at > wait:
                at = -1
                continue
        if at >= 0 and 0 <= hii[i] < k and c[i] > hi[i] and i > k:
            on[i], px[i], sl[i], at = True, h[k], l[k], -1
    return np.array(on), np.array(px), np.array(sl)


@rule("s02-19", tf=5, rr1=3.0)
def s02_19(D, p):
    """With the 1-hour structure: a small low is swept, price closes above the last small high, buy the return to the candle of the low."""
    def f(v):
        q = v.piv(3)
        on, px, sl = _shift(v.h, v.l, v.c, q[0], q[1], q[4], q[5], 30)
        up = v.htf(60, lambda W: W.struct(5)[0] > 0)
        sl = sl - v.pct(.0003)
        return v.orders(on & up & ~v.between(990 - v.tf, 1110 - v.tf) & (px - sl >= v.pct(.0015)), sl=sl, typ=2, px=px, bars=24, dead=sl)
    return go(D, p, f)


@rule("s02-20", tf=15, dmax=2)
def s02_20(D, p):
    """Price is stretched to the third daily pivot and the MFI is below 20: buy back towards the first pivot, stop at the fourth."""
    def f(v):
        h, l, c, _ = v.days()
        m = (h + l + c) / 3
        on = (v.l <= 2 * m - 2 * h + l) & (v.c > 3 * m - 3 * h + l) & (v.mfi(14) < 20)
        return v.orders(on, sl=3 * m - 3 * h + l - v.pct(.0005), tp1=2 * m - h)
    return go(D, p, f)


@rule("s02-21", tf=240, dirn=1, mh=5760)
def s02_21(D, p):
    """4-hour RSI 14 falls below 30: buy, out when it is back at 50 or after four days."""
    return go(D, p, lambda v: v.orders(xdn(v.rsi(14), 30)), out=lambda v: v.rsi(14) >= 50)


@rule("s02-22", tf=240, dirn=1)
def s02_22(D, p):
    """The fast RSI: RSI 2 falls below 10: buy, out when it is above 70."""
    return go(D, p, lambda v: v.orders(xdn(v.rsi(2), 10)), out=lambda v: v.rsi(2) > 70)


def _signal(v):
    """A green candle that swallows the red one before it, or a green hammer."""
    return v.engulfing() | (v.pin(.5) & v.green)


@rule("s02-23", tf=5, rr1=3.0)
def s02_23(D, p):
    """The third touch of a rising 30-minute trend line, with a buying candle on the 5-minute chart; stop under the touch, target 3R."""
    def line(W):
        b, bi, b2, b2i = W.piv(5)[4:8]
        k, i = (b - b2) / np.maximum(bi - b2i, 1), np.arange(W.n)
        y = b + k * (i - bi)
        return np.where((b2i >= 0) & (k > 0) & (since(W.c < y) > i - bi - 5), y, NAN)

    def f(v):
        y = v.htf(30, line)
        sl = np.minimum(v.lo(6), y) - v.pct(.0003)
        return v.orders((v.lo(3) <= y + v.pct(.0005)) & (v.c > y) & _signal(v) & (v.c - sl >= v.pct(.0015)), sl=sl)
    return go(D, p, f)


@rule("s02-24", tf=5, rr1=3.0)
def s02_24(D, p):
    """A falling 30-minute trend line is broken by a close, price comes back to it and a buying candle forms on the 5-minute chart; target 3R."""
    def line(W):
        a, ai, a2, a2i = W.piv(5)[:4]
        k = (a - a2) / np.maximum(ai - a2i, 1)
        y = a + k * (np.arange(W.n) - ai)
        brk = (a2i >= 0) & (k < 0) & (W.c > y) & (lag(W.c) <= y - k)
        n = since(brk)
        return np.where((n >= 1) & (n <= 24), when(brk, y) + when(brk, k) * np.where(n < INF, n, 0), NAN)

    def f(v):
        y = v.htf(30, line)
        sl = np.minimum(v.lo(6), y) - v.pct(.0003)
        return v.orders((v.lo(3) <= y + v.pct(.0005)) & (v.c > y) & _signal(v) & (v.c - sl >= v.pct(.0015)), sl=sl)
    return go(D, p, f)


@rule("s02-25", tf=60, rr1=2.0)
def s02_25(D, p):
    """20/50 EMA cross, then the first touch of the 20 EMA; the stop is as far away as the last swing high, the target twice that."""
    def f(v):
        a, b = v.ema(20), v.ema(50)
        cross = xup(a, b)
        on = once((v.l <= a) & (v.c > b) & (a > b) & (since(cross) >= 1), cross)
        far = lag(v.hi(12)) - v.c
        return v.orders(on & (far >= .3 * v.atr(14)), sl=v.c - far)
    return go(D, p, f)


@rule("s02-26", tf=60, hs=.05)
def s02_26(D, p):
    """Heikin Ashi doji, then two green candles, with the stochastic oversold; out at the opposite signal."""
    def signal(v):
        o, h, l, c = v.ha()
        r, body, green = h - l, np.abs(c - o), c > o
        doji = (body <= .15 * r) & (h - np.maximum(o, c) >= .25 * r) & (np.minimum(o, c) - l >= .25 * r)
        return lag(doji, 2, False) & lag(green, 1, False) & green & was(v.stoch(14, 3, 3)[0] < 20, 3)
    return go(D, p, lambda v: v.orders(signal(v)), out=lambda v: signal(V(v.D, v.tf, -v.sg)))
