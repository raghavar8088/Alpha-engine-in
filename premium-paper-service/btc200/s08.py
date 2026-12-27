"""Strategies of part s08."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import NAN, B, V, ema, first, go, lag, lists, np, once, rule, since, tail, was, when, xdn, xover, xup  # noqa: F401


# lfrSEcqcCU8 ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-01", tf=5, rr1=2.0)
def s08_01(D, p):
    """Heikin Ashi candles over EMA 20 and EMA 200; a red pullback touches EMA 20, then the first green candle with a real body buys."""
    def f(v):
        o, h, l, c = v.ha()
        e20, e200 = ema(c, 20), ema(c, 200)
        red = c < o
        touch = red & (l <= e20)
        turn = (c > o) & (c - o >= .4 * (h - l)) & (c > e20) & (c > e200)
        return v.orders(once(turn, touch) & (since(touch) <= 3), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f)


# 2bHtkFnK0AM ----------------------------------------------------------------------------------------------------------------------------

@lists
def _back_over_line(new, o, h, l, c, R, life, on, sl):
    """After a divergence whose low is R candles back: a red close below that candle's close, then the first green close above it."""
    n = len(c)
    on, sl = [False] * n, [NAN] * n
    for i in range(n):
        if not new[i]:
            continue
        j = i - R
        line, broke, k = c[j], l[j + 1] < l[j], -1
        for m in range(j + 1, min(j + 1 + life, n)):
            if k < 0:
                if c[m] < o[m] and c[m] < line:
                    k = m
                continue
            if c[m] > o[m] and c[m] > line:
                if m >= i and (min(l[k + 1:m + 1]) < l[k]) == broke:
                    on[m], sl[m] = True, min(l[j:m + 1])
                break
    return np.array(on, bool), np.array(sl, float)


def _rsi_div(v, n=14, L=5, R=5, lo=5, hi=60):
    """The bullish label of TradingView's "RSI Divergence Indicator": a swing low of the RSI that is higher than the one before, price lower."""
    q = v.rsi(n)
    p = B.pivots(q, q, L, R)
    b, bi, b2, b2i = p[4], p[5].astype(np.int64), p[6], p[7].astype(np.int64)
    i = np.arange(v.n)
    return (bi >= 0) & (i == bi + R) & (b2i >= 0) & (bi - b2i >= lo) & (bi - b2i <= hi) & (b > b2) & (v.l[np.maximum(bi, 0)] < v.l[np.maximum(b2i, 0)])


@rule("s08-02", tf=15, rr1=2.0)
def s08_02(D, p):
    """RSI divergence, then the retest: a red close under the divergence candle's close, then the first green close back over it."""
    def f(v):
        on, sl = _back_over_line(_rsi_div(v), v.o, v.h, v.l, v.c, 5, 60, 0, 0)
        return v.orders(on, sl=sl - v.pct(.001))
    return go(D, p, f)


# PpyM8gwfJoY ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-03", tf=15, rr1=2.0)
def s08_03(D, p):
    """EMA 9 crosses EMA 11 over the EMA 45, near that line, with the 4-hour EMA 45; bought half of 0.27% lower, stop under the EMA 45."""
    def f(v):
        e = v.ema(45)
        up = v.htf(240, lambda W: W.c > W.ema(45))
        near = was(v.l <= e + v.pct(.0027), 6)
        px, sl = v.c - v.pct(.00135), np.minimum(e, v.lo(5)) - .1 * v.atr(14)
        return v.orders(xup(v.ema(9), v.ema(11)) & up & (v.c > e) & near & (px > sl), sl=sl, typ=2, px=px, bars=4)
    return go(D, p, f)


# ME4oBCiNCvY ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-04", tf=15, mh=2880)
def s08_04(D, p):
    """The liquidation weather: price on the same side of 1, 4, 12 and 24 hours ago; enters 0.72% back, target past the 24-hour extreme."""
    def f(v):
        up = np.logical_and.reduce([v.c > lag(v.c, k) for k in (4, 16, 48, 96)])
        far = v.hi(96)
        px = v.c - v.pct(.0072)
        return v.orders(first(up), sl=np.minimum(v.lo(48), px - v.pct(.005)), tp1=far + v.pct(.01), typ=2, px=px, bars=16, dead_up=far + v.pct(.01))
    return go(D, p, f)


# bLVS-Qoo9fQ ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-05", tf=15)
def s08_05(D, p):
    """In when a candle closes over the 20 line, out as soon as one closes back under the quick 5 line."""
    def f(v):
        return v.orders(xup(v.c, v.sma(20)) & (v.c > v.sma(5)), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < v.sma(5))


# ccBpTVHAhW0 ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-06", tf=240)
def s08_06(D, p):
    """4-hour breakout over the upper Bollinger band while the RSI is still under 70; out when the RSI is over 70."""
    def f(v):
        _, up, lo = v.bb(20, 2)
        return v.orders(xup(v.c, up) & (v.rsi(14) < 70), sl=lo)
    return go(D, p, f, out=lambda v: v.rsi(14) > 70)


# 9a3QI1chHA8 ----------------------------------------------------------------------------------------------------------------------------

def _kernel(c, h=8, r=8.0, x0=25):
    """The "kernel estimate" of the Lorentzian Classification indicator: a rational quadratic average of the last 27 closes."""
    k = np.arange(x0 + 2, dtype=float)
    w = (1 + k * k / (2 * r * h * h)) ** -r
    out = np.full(len(c), NAN)
    if len(c) > x0 + 1:
        out[x0 + 1:] = np.convolve(c, w, "valid") / w.sum()
    return out


@rule("s08-07", tf=240)
def s08_07(D, p):
    """The kernel line turns up; the first green candle at least one candle later buys; out when the line turns down."""
    def f(v):
        y = _kernel(v.c)
        up = y > lag(y)
        turn = first(up)
        return v.orders(once(up & v.green & ~turn, turn) & (since(turn) <= 4), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: _kernel(v.c) < lag(_kernel(v.c)))


# YZW8dzxGO8M ----------------------------------------------------------------------------------------------------------------------------

@lists
def _streak(c):
    """How many closes in a row went up (+) or down (-)."""
    s, out = 0.0, [0.0]
    for a, b in zip(c, c[1:]):
        s = (s + 1 if s > 0 else 1.0) if b > a else (s - 1 if s < 0 else -1.0) if b < a else 0.0
        out.append(s)
    return np.array(out[:len(c)])


def _connors(v, a=3, b=2, n=100):
    """Connors RSI: the average of a quick RSI, the RSI of the row of up or down closes, and the rank of the last change among the n before."""
    def make(W):
        r, rank = np.nan_to_num(W.roc(1)), np.full(W.n, NAN)
        if W.n > n:
            w = B.sliding_window_view(r, n + 1)
            rank[n:] = 100 * ((w[:, :-1] < w[:, -1:]).sum(1) + .5 * (w[:, :-1] == w[:, -1:]).sum(1)) / n
        return (B.rsi(W.c, a) + B.rsi(_streak(W.c), b) + rank) / 3
    return v._get(("connors", a, b, n), make)


@rule("s08-08", tf=5, trk=1.0)
def s08_08(D, p):
    """EMA 21 rising, ADX over 30, Connors RSI dips under 20; the close over that candle's high and the EMA buys."""
    def f(v):
        e, q = v.ema(21), _connors(v)
        dip = (q < 20) & (e > lag(e, 10)) & (v.l <= e)
        go_ = (v.c > when(dip, v.h)) & (v.c > e) & (v.adx(5, 14)[0] > 30)
        return v.orders(once(go_, dip) & (since(dip) <= 6), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: (v.c < v.ema(21)) | (v.c - v.o > 2.5 * v.atr(14)))


# gdrSo1Yclys ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-09", tf=1440, dirn=1)
def s08_09(D, p):
    """Daily, only buys: in while the 10-day average is above the 20-day average."""
    return go(D, p, lambda v: v.orders(xup(v.sma(10), v.sma(20))), out=lambda v: v.sma(10) < v.sma(20))


# second setups of the videos above --------------------------------------------------------------------------------------------------------

@rule("s08-11", tf=5, f1=.5, rr1=2.0)
def s08_11(D, p):
    """s08-02's entry on 5 minutes; half off at twice the stop, the rest where the fall began."""
    def f(v):
        on, sl = _back_over_line(_rsi_div(v), v.o, v.h, v.l, v.c, 5, 60, 0, 0)
        return v.orders(on, sl=sl - v.pct(.001), tp2=v.hi(60))
    return go(D, p, f)


@rule("s08-12", tf=15, rr1=2.0)
def s08_12(D, p):
    """Old resistance becomes support: after a close over the last swing high, with the 4-hour EMA 45, a limit order waits at that high."""
    def f(v):
        top, e = v.swings(10, 10)[0], v.ema(45)
        up = v.htf(240, lambda W: W.c > W.ema(45))
        over = (v.c > top) & (lag(v.c) <= top) & (v.c > e) & up
        return v.orders(over, sl=np.minimum(top - v.pct(.0039), e - .1 * v.atr(14)), typ=2, px=top, bars=48)
    return go(D, p, f)


@rule("s08-13", tf=15, mh=1440)
def s08_13(D, p):
    """Mixed liquidation weather: down on 4, 12 and 24 hours but up on the last hour; buys the hunt 1.2% lower, out back at the start."""
    def f(v):
        mix = np.logical_and.reduce([v.c < lag(v.c, k) for k in (16, 48, 96)]) & (v.c > lag(v.c, 4))
        px = v.c - v.pct(.012)
        return v.orders(first(mix), sl=px - v.pct(.0072), tp1=v.c, typ=2, px=px, bars=32)
    return go(D, p, f)


@rule("s08-14", tf=15)
def s08_14(D, p):
    """The older method of the same trader: over the 20 line on the right side of the 200 line, out when a candle closes back under the 20 line."""
    def f(v):
        return v.orders(xup(v.c, v.sma(20)) & (v.c > v.sma(200)), sl=v.lo(20) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < v.sma(20))


@rule("s08-15", tf=5, f1=.5, bea=1, rr1=1.0, rr2=3.0)
def s08_15(D, p):
    """Engulfing candle at the EMA 21 right after the Connors RSI was under 20, ADX over 30; half off at 1R, rest at 3R."""
    def f(v):
        e, q = v.ema(21), _connors(v)
        at = np.minimum(v.l, lag(v.l)) <= e
        on = v.engulfing() & (lag(q) < 20) & at & (v.c > e) & (e > lag(e, 10)) & (v.adx(5, 14)[0] > 30)
        return v.orders(on, sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f)


# MunzYEs8AgI ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-16", tf=15)
def s08_16(D, p):
    """EMA 20 / EMA 40 flips: long over, short under, always out at the opposite cross."""
    return go(D, p, lambda v: v.orders(xup(v.ema(20), v.ema(40))), out=lambda v: v.ema(20) < v.ema(40))


@rule("s08-17", tf=5)
def s08_17(D, p):
    """In an hourly uptrend (EMA 20 over EMA 40) buys one deviation under the day's VWAP and sells when a candle closes over the VWAP."""
    def f(v):
        w, s = v.vwap()
        up = v.htf(60, lambda W: W.ema(20) > W.ema(40))
        return v.orders(xdn(v.c, w - s) & up & (s > v.pct(.001)) & (v.mod >= 120), sl=w - 2.5 * s)
    return go(D, p, f, out=lambda v: v.c > v.vwap()[0])


@rule("s08-18", tf=60, mh=10020)
def s08_18(D, p):
    """The weekend gap of the CME: on Sunday 23:00 UTC trades back to the price of Friday 22:00 UTC."""
    def f(v):
        fri = when((v.dow == 4) & (v.mod == 1260), v.c)
        gap = fri - v.c
        return v.orders((v.dow == 6) & (v.mod == 1320) & (gap >= v.pct(.005)), sl=v.c - gap, tp1=fri)
    return go(D, p, f)


# wW9KlutryUg ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-19", tf=1440)
def s08_19(D, p):
    """Daily squeeze momentum: the squeeze ends on the right side of the EMA 50 with the momentum bar in that direction; out when a new squeeze begins."""
    def f(v):
        on, y = v.squeeze(20, 2.0, 1.5)
        return v.orders(~on & lag(on, 1, False).astype(bool) & (y > 0) & (v.c > v.ema(50)), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.squeeze(20, 2.0, 1.5)[0])


# 0KwKRK0BUqc ----------------------------------------------------------------------------------------------------------------------------

def _demarker(v, n):
    """DeMarker, 0 to 1."""
    def make(W):
        up, dn = np.maximum(np.r_[0.0, np.diff(W.h)], 0), np.maximum(-np.r_[0.0, np.diff(W.l)], 0)
        a, b = B.sma(up, n), B.sma(dn, n)
        with np.errstate(all="ignore"):
            return np.where(np.isnan(a), NAN, np.where(a + b > 1e-9, a / np.where(a + b > 1e-9, a + b, 1), .5))
    return v._get(("demarker", n), make)


@rule("s08-20", tf=60)
def s08_20(D, p):
    """Williams %R 38 crosses up over -35; stop 3.9%, target 23.5%, out when the DeMarker 28 crosses up over 0.30."""
    def f(v):
        return v.orders(xover(v.willr(38), -35), sl=v.c - v.pct(.039), tp1=v.c + v.pct(.235))
    return go(D, p, f, out=lambda v: xover(_demarker(v, 28), .30))


# -h7LkRv7zQ0 ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-21", tf=1440, dirn=1)
def s08_21(D, p):
    """Daily, only buys: in the market only while the RSI 14 is over 50."""
    return go(D, p, lambda v: v.orders(xover(v.rsi(14), 50)), out=lambda v: v.rsi(14) < 50)


# -_nuIBLGuYc ----------------------------------------------------------------------------------------------------------------------------

def _rating(W):
    """TradingView's rating of the moving averages: the share of them under the price less the share over it, -1 to 1."""
    q = [g(n) for g in (W.ema, W.sma) for n in (10, 20, 30, 50, 100, 200)] + [W.vwma(20), W.hma(9)]
    return sum(np.sign(W.c - x) for x in q) / len(q)


@rule("s08-22", tf=1)
def s08_22(D, p):
    """5-minute averages rated "buy"; on 1 minute the first touch of the line through the last two rising swing lows; stop under the older low."""
    def f(v):
        a, _, a2, _, b, bi, b2, b2i = v.swings(20, 20)
        line = b + (b - b2) / np.maximum(bi - b2i, 1) * (np.arange(v.n) - bi)
        hit = (v.l <= line) & (v.c > line) & (b > b2) & (b2i >= 0) & v.htf(5, lambda W: _rating(W) >= .1)
        return v.orders(once(hit, bi != lag(bi, 1, -1)), sl=b2 - .1 * v.atr(14), tp1=np.maximum(a, a2))
    return go(D, p, f)


# bpjuYxM7d0g ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-23", tf=15, rr1=3.0)
def s08_23(D, p):
    """A close out of the Ichimoku cloud, stop on the far side of the cloud, target three times the stop."""
    def f(v):
        _, _, a, b, _, _ = v.ichimoku()
        top, low = np.maximum(a, b), np.minimum(a, b)
        return v.orders((v.c > top) & (lag(v.c) <= lag(top)), sl=np.minimum(low, v.c - v.pct(.002)))
    return go(D, p, f)


# lvuH3TxLcQ4 ----------------------------------------------------------------------------------------------------------------------------

@rule("s08-10", tf=15, rr1=2.0)
def s08_10(D, p):
    """Price wins the EMA 200 back, leaves it, comes back to it; the first green candle that holds the line buys."""
    def f(v):
        e, a = v.ema(200), v.atr(14)
        over, under = xup(v.c, e), xdn(v.c, e)
        away = v.l > e + .5 * a
        test = (v.l <= e + .1 * a) & v.green & (v.c > e)
        return v.orders(once(test, away) & (since(over) < since(under)) & (since(over) <= 96), sl=v.lo(5) - .2 * a)
    return go(D, p, f)


@rule("s08-24", tf=15, mh=1440)
def s08_24(D, p):
    """Bollinger bands open up, price at the lower band and well under the EMA 200: buy the first close back inside, target the EMA 200."""
    def f(v):
        m, up, lo = v.bb(20, 2)
        w, a, e = up - lo, v.atr(14), v.ema(200)
        wide = (w > lag(w, 5)) & (w > tail(sma, w, 50))
        back = (v.c > lo) & (lag(v.c) <= lag(lo)) & v.green
        return v.orders(back & was(wide, 3) & (e - v.c > 1.5 * a), sl=v.lo(5) - a, tp1=e)
    return go(D, p, f)


@rule("s08-26", tf=15)
def s08_26(D, p):
    """After lower highs and lower lows a close over the last lower high; buys back in the gap of that move, target the lower high before."""
    def f(v):
        a, _, a2, _, b, _, b2, _ = v.swings(5, 5)
        gap, top, _ = v.fvg()
        px, sl = when(gap, top), v.lo(20) - .1 * v.atr(14)
        turn = (v.c > a) & (lag(v.c) <= a) & (a < a2) & (b < b2) & (since(gap) <= 8) & (px <= v.c) & (px > sl) & (a2 > v.c)
        return v.orders(turn, sl=sl, tp1=a2, typ=2, px=px, bars=24, dead_up=a2)
    return go(D, p, f)


# Mq0lIjDIYbw ----------------------------------------------------------------------------------------------------------------------------

@lists
def _jma(x, beta, alpha, ratio):
    j = e0 = x[0]
    e1 = e2 = 0.0
    out = []
    for q in x:
        e0 = (1 - alpha) * q + alpha * e0
        e1 = (q - e0) * (1 - beta) + beta * e1
        e2 = (e0 + ratio * e1 - j) * (1 - alpha) ** 2 + alpha ** 2 * e2
        j += e2
        out.append(j)
    return np.array(out)


def _jurik(v, n=21, phase=50, power=2):
    """The Jurik moving average as TradingView's scripts draw it."""
    b = .45 * (n - 1) / (.45 * (n - 1) + 2)
    return v._get(("jma", n, phase, power), lambda W: _jma(W.c, b, b ** power, phase / 100 + 1.5))


@rule("s08-25", tf=5, rr1=2.0, dmax=1)
def s08_25(D, p):
    """New York session: the Jurik line falls at the open; when it turns up with the smooth candle over it, buys the break of that candle."""
    def f(v):
        j = _jurik(v)
        up, start = j > lag(j), v.mod == 870
        turn = up & (v.linreg(7)[0] > j) & v.between(875, 1260) & (when(start, up * 1.0) == 0)
        return v.orders(once(turn, start), sl=np.minimum(v.l, j) - .1 * v.atr(14), typ=1, px=v.h, bars=6)
    return go(D, p, f)
