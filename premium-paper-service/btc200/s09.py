"""Strategies of part s09."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import V, go, rule  # noqa: F401


# -- helpers of this part -----------------------------------------------------------------------------------------------------------------

@lists
def _key_level(c, a, ph, phi, pl, pli, look, tol, need):
    """The newest swing high that at least `need` swings (itself included) of the last `look` candles lie within `tol` ATR of."""
    pts, out, lh, ll = [], [], -1, -1
    for i in range(len(c)):
        if phi[i] >= 0 and phi[i] != lh:
            lh = phi[i]
            pts.append((lh, ph[i], 1))
        if pli[i] >= 0 and pli[i] != ll:
            ll = pli[i]
            pts.append((ll, pl[i], 0))
        while pts and pts[0][0] < i - look:
            pts.pop(0)
        z = NAN
        if a[i] == a[i]:
            for _, x, top in reversed(pts):
                if top and sum(abs(x - y[1]) <= tol * a[i] for y in pts) >= need:
                    z = x
                    break
        out.append(z)
    return np.array(out, float)


@lists
def _turns(n, ph, phi, pl, pli, k):
    """At each candle the last k swings that take turns, high and low: prices, candles (the newest first) and the side of the newest (1 = a high)."""
    z, lh, ll, P, I, S = [], -1, -1, [], [], []

    def add(i, x, s):
        if z and z[-1][2] == s:
            if s * (x - z[-1][1]) > 0:
                z[-1] = (i, x, s)
        else:
            z.append((i, x, s))
            if len(z) > k + 2:
                z.pop(0)
    for i in range(n):
        new = []
        if phi[i] >= 0 and phi[i] != lh:
            lh = phi[i]
            new.append((lh, ph[i], 1))
        if pli[i] >= 0 and pli[i] != ll:
            ll = pli[i]
            new.append((ll, pl[i], -1))
        for q in sorted(new):
            add(*q)
        w = z[-k:][::-1] if len(z) >= k else [(-1, NAN, 0)] * k
        P.append([q[1] for q in w])
        I.append([float(q[0]) for q in w])
        S.append(w[0][2])
    return np.array(P, float).reshape(-1, k), np.array(I, float).reshape(-1, k), np.array(S, float)


def turns(v, L, R, k):
    a, ai, _, _, b, bi, _, _ = v.swings(L, R)
    return _turns(v.n, a, ai, b, bi, k)


# -- the rules ----------------------------------------------------------------------------------------------------------------------------

@rule("s09-01", tf=5, rr1=1.5)
def s09_01(D, p):
    """Daily greed only buys, daily fear only sells: a violent spike under the lows of two hours, then an engulfing candle back; 1.5 times the stop."""
    def f(v):
        greed = v.htf(1440, lambda W: W.rsi(14) > 55)
        spike = (v.l < lag(v.lo(24), 1)) & (v.rng > 2 * lag(v.atr(14), 1))
        return v.orders(v.engulfing() & was(spike, 6) & greed, sl=v.lo(7) - v.pct(.0002))
    return go(D, p, f)


@rule("s09-02", tf=240, rr1=2.0)
def s09_02(D, p):
    """4-hour level that three swings share: a close through it, then a limit order at the level for the retest; stop one ATR behind it."""
    def f(v):
        a = v.atr(14)
        ph, phi, _, _, pl, pli, _, _ = v.swings(3, 3)
        z = lag(_key_level(v.c, a, ph, phi, pl, pli, 180, .5, 3), 1)
        return v.orders((v.c > z + .1 * a) & (lag(v.c, 1) <= z), typ=2, px=z, bars=18, sl=z - a)
    return go(D, p, f)


@rule("s09-03", tf=60, rr1=2.0)
def s09_03(D, p):
    """1-hour triangle of five touches: a close over the line through the last two highs, then a limit order at that line; stop under the last low."""
    def f(v):
        P, I, S = turns(v, 3, 3, 5)
        x = np.arange(v.n)
        up = S > 0                                                       # newest swing a high: highs 0, 2, 4 and lows 1, 3
        h1, h1i, h2, h2i = (np.where(up, P[:, 0], P[:, 1]), np.where(up, I[:, 0], I[:, 1]), np.where(up, P[:, 2], P[:, 3]), np.where(up, I[:, 2], I[:, 3]))
        l1, l2 = np.where(up, P[:, 1], P[:, 0]), np.where(up, P[:, 3], P[:, 2])
        fifth = np.where(up, P[:, 4] > P[:, 2], P[:, 4] < P[:, 2])
        tri = (h1 < h2) & (l1 > l2) & fifth
        line = h1 + (h1 - h2) / np.maximum(h1i - h2i, 1) * (x - h1i)
        brk = tri & (v.c > line) & (lag(v.c, 1) <= lag(line, 1)) & (l1 < line)
        return v.orders(brk, typ=2, px=line, bars=12, sl=l1)
    return go(D, p, f)


@rule("s09-04", tf=30, dmax=2)
def s09_04(D, p):
    """Daily direction up: at the 30-minute support a hammer, doji or engulfing candle, buy over its high; stop under the zone, target the next resistance."""
    def f(v):
        up = v.htf(1440, lambda W: W.supertrend(10, 3)[1] > 0)
        a = v.atr(14)
        r, _, r2, _, s, _, _, _ = v.swings(8, 8)
        top = np.where(r > v.h + a, r, np.where(r2 > v.h + a, r2, NAN))
        shape = v.doji(.1) | v.pin(.6) | v.engulfing()
        return v.orders(up & shape & (v.l <= s + .5 * a) & (v.c > s) & np.isfinite(top), typ=1, px=v.h, bars=3, sl=np.minimum(s, v.l) - .5 * a, tp1=top)
    return go(D, p, f)


@rule("s09-05", tf=5, rr1=2.0)
def s09_05(D, p):
    """Heikin Ashi with EMA 20 and 200: over the 200 a red pullback touches the 20, the first real green candle buys; stop under the pullback, target 2x."""
    def f(v):
        o, h, l, c = v.ha()
        e, t = tail(ema, c, 20), tail(ema, c, 200)
        touch = (c < o) & (l <= e) & (c > t)
        real = (c > o) & (c - o > .35 * (h - l)) & (c > e) & (c > t)
        return v.orders(once(real, touch) & was(touch, 6), sl=v.lo(8))
    return go(D, p, f)


@rule("s09-06", tf=1440, dirn=1)
def s09_06(D, p):
    """Long only on the daily chart: buy when the MACD 12/26/9 histogram turns positive, sell when it turns negative."""
    return go(D, p, lambda v: v.orders(xover(v.macd(12, 26, 9)[2], 0)), out=lambda v: v.macd(12, 26, 9)[2] < 0)


@rule("s09-07", tf=1440, dirn=1)
def s09_07(D, p):
    """Long only on the daily chart: buy when the close rises over the close of 25 days ago, sell when it falls under it."""
    return go(D, p, lambda v: v.orders(xup(v.c, lag(v.c, 25))), out=lambda v: v.c < lag(v.c, 25))


def month_day(v):
    """(day of the month, days left in it after this one) of the UTC day each candle opens in: the calendar only."""
    d = np.datetime64("1970-01-01") + ((v.D.base + v.e - v.tf) // DAY).astype("timedelta64[D]")
    m = d.astype("datetime64[M]")
    return (d - m.astype("datetime64[D]")).astype(int) + 1, ((m + 1).astype("datetime64[D]") - d).astype(int) - 1


@rule("s09-08", tf=1440, dirn=1)
def s09_08(D, p):
    """Turn of the month: buy at the close of the fifth to last day of the month, sell at the close of the third day of the new month."""
    return go(D, p, lambda v: v.orders(month_day(v)[1] == 4), out=lambda v: month_day(v)[0] == 3)


@rule("s09-09", tf=15)
def s09_09(D, p):
    """Donchian breakout: a 15-minute close beyond the high of the 20 candles before; stop 2 ATR, target 16 ATR."""
    return go(D, p, lambda v: v.orders(v.c > v.dc(20)[0], sl=v.c - 2 * v.atr(14), tp1=v.c + 16 * v.atr(14)))


@rule("s09-10", tf=30, mh=150)
def s09_10(D, p):
    """Stochastic scalp on 30 minutes: under 20 and K back over D buys, over 80 sells; out after 5 candles or in the opposite zone."""
    def f(v):
        k, d = v.stoch(14, 3, 3)
        return v.orders((k < 20) & xup(k, d), sl=v.lo(10) - .25 * v.atr(14))
    return go(D, p, f, out=lambda v: v.stoch(14, 3, 3)[0] > 80)


@rule("s09-11", tf=240, tlm=1)
def s09_11(D, p):
    """RSI pullback with the trend: over the EMA 200 the RSI dips under 40 and comes back; the stop trails 2.5 ATR behind every close."""
    def f(v):
        return v.orders(xover(v.rsi(14), 40) & (v.c > v.ema(200)), sl=v.c - 2.5 * v.atr(14))
    return go(D, p, f, trail=lambda v: v.c - 2.5 * v.atr(14))


@lists
def _swing_volume(h, l, v, hi, li, nb, pct):
    """Volume by price of the swing between the last confirmed high and low: (busiest price, upper and lower edge of its value area) at each candle."""
    out, key, q = [], None, (NAN, NAN, NAN)
    for i in range(len(h)):
        a, b = int(min(hi[i], li[i])), int(max(hi[i], li[i]))
        if a >= 0 and (a, b) != key:
            key, q = (a, b), B.profile(h, l, v, a, b + 1, nb, pct)[:3]
        out.append(q)
    return np.array(out, float).reshape(-1, 3)


def swing_volume(v, L, nb=90, pct=.7):
    w = v.swings(L, L)
    q = _swing_volume(v.h, v.l, v.v, w[1], w[5], nb, pct)
    return q[:, 0], q[:, 1], q[:, 2]


@rule("s09-12", tf=15, f1=.5, rr1=1.0, bea=1, rr2=2.0)
def s09_12(D, p):
    """Volume profile of the last 15-minute swing: a close through its busiest price trades that way; stop behind the value area, half off at 1R, rest 2R."""
    def f(v):
        poc, _, val = (lag(x, 1) for x in swing_volume(v, 8))
        return v.orders((v.c > poc) & (lag(v.c, 1) <= poc), sl=val - .1 * v.atr(14))
    return go(D, p, f)


@rule("s09-13", tf=240, f1=.5, bea=1)
def s09_13(D, p):
    """Volume profile of the last 4-hour swing: a candle dips under the value area and closes back in; first target the busiest price, then the other edge."""
    def f(v):
        poc, vah, val = (lag(x, 1) for x in swing_volume(v, 4))
        return v.orders((v.l < val) & (v.c > val) & (v.c < poc), sl=v.l - .5 * v.atr(14), tp1=poc, tp2=vah)
    return go(D, p, f)


@rule("s09-14", tf=15)
def s09_14(D, p):
    """Price over the EMA 50 on the day, 4 hours, hour and 15 minutes: the stochastic 14/3/3 crosses up under 20 buys; out when it reaches 80."""
    def f(v):
        over = lambda W: W.c > W.ema(50)                                 # noqa: E731
        k, d = v.stoch(14, 3, 3)
        up = v.htf(1440, over) & v.htf(240, over) & v.htf(60, over) & over(v)
        return v.orders(up & xup(k, d) & (lag(d, 1) < 20), sl=v.lo(20) - .25 * v.atr(14))
    return go(D, p, f, out=lambda v: v.stoch(14, 3, 3)[0] > 80)


@rule("s09-15", tf=5, dmax=2)
def s09_15(D, p):
    """The low of the London morning is taken around the New York open and a 5-minute candle closes back over it: buy to half of the London range."""
    def f(v):
        hi, lo, _ = v.window(420, 720)
        back = (v.c > lo) & ((lag(v.c, 1) <= lo) | (v.l < lo))
        return v.orders(back & was(v.l < lo, 6) & v.between(720, 1020), sl=v.lo(7) - v.pct(.0005), tp1=(hi + lo) / 2)
    return go(D, p, f)


@lists
def _session_poc(h, l, v, m, cuts, nb):
    """(the busiest price of the session before this one, 1 on the first candle of a session); sessions start at 00:00 and at the minutes `cuts`."""
    out, new, now, a, z = [], [], None, 0, NAN
    for i in range(len(h)):
        k = sum(m[i] >= x for x in cuts)
        if k != now:
            if now is not None:
                z = B.profile(h, l, v, a, i, nb, .7)[0]
            a, now = i, k
            new.append(1.0)
        else:
            new.append(0.0)
        out.append(z)
    return np.array(out, float), np.array(new, float)


@rule("s09-16", tf=15, rr1=2.0, ber=1.0)
def s09_16(D, p):
    """Limit order at the busiest price of the session before (Asia, London, New York), on the side price stands; stop one hourly ATR, target 2x."""
    def f(v):
        poc, new = _session_poc(v.h, v.l, v.v, v.mod, (420, 780), 24)
        return v.orders((new > 0) & (v.c > poc), typ=2, px=poc, bars=24, sl=poc - v.htf(60, lambda W: W.atr(14)))
    return go(D, p, f)


@rule("s09-17", tf=60)
def s09_17(D, p):
    """MACD cross on the hour within 12 hours of a touch of the last 4-hour or daily swing low; target the last 4-hour swing high or the cross back."""
    def f(v):
        a = v.htf(240, lambda W: W.atr(14))
        s4, s1, r4 = v.htf(240, lambda W: W.swings(5, 5)[4]), v.htf(1440, lambda W: W.swings(3, 3)[4]), v.htf(240, lambda W: W.swings(5, 5)[0])
        near = ((np.abs(v.l - s4) < .5 * a) & (v.c > s4)) | ((np.abs(v.l - s1) < .5 * a) & (v.c > s1))
        m, s, _ = v.macd(12, 26, 9)
        return v.orders(xup(m, s) & was(near, 12), sl=v.lo(12) - .25 * v.atr(14), tp1=np.where(r4 > v.c + v.atr(14), r4, NAN))
    return go(D, p, f, out=lambda v: v.macd(12, 26, 9)[2] < 0)


@rule("s09-18", tf=60, rr1=2.0)
def s09_18(D, p):
    """Order block: the last red candle before a big green one that leaves a gap, untouched for two candles; limit order at its high, stop under its low."""
    def f(v):
        h, l, body = lag(v.h, 3), lag(v.l, 3), v.body()
        big = lag(v.c - v.o, 2) > 2 * lag(body, 3)
        ok = (lag(v.c, 3) < lag(v.o, 3)) & big & (lag(v.l, 1) > h) & (v.l > h) & (l < lag(v.l, 4))
        return v.orders(ok, typ=2, px=h, bars=72, sl=l - .1 * v.atr(14))
    return go(D, p, f)


@lists
def _speed_line(c, length, rise):
    """The moving average of the "Trend Speed Analyzer": its length and its pace follow price, and it speeds up on big steps."""
    out, m = [], c[0] if c else NAN
    for x, n, r in zip(c, length, rise):
        k = min(2 / (n + 1) * (1 + 5 * r), 1.0)
        m += k * (x - m)
        out.append(m)
    return np.array(out, float)


@lists
def _speed(c, m, d):
    """The run of (average close - average open) since price last changed the side of the line."""
    out, s, was_ = [], 0.0, 0
    for x, y, z in zip(c, m, d):
        side = 1 if x > y else -1
        s = z if side != was_ else s + z
        was_ = side
        out.append(s)
    return np.array(out, float)


def trend_speed(v):
    """(line, speed) with the indicator's own settings: 50 candles, factor 5."""
    a, step = np.abs(v.c), np.abs(np.r_[0.0, np.diff(v.c)])
    top, most = highest(a, 200), highest(step, 200)
    m = _speed_line(v.c, 5 + (a + top) / (2 * top) * 45, step / np.maximum(most, 1e-9))
    s = _speed(v.c, m, np.nan_to_num(rma(v.c, 10) - rma(v.o, 10)))
    return m, tail(wma, 2 * tail(wma, s, 2) - wma(s, 5), 2)


@rule("s09-19", tf=60, rr1=2.0)
def s09_19(D, p):
    """Trend Speed line: price over the line comes back to touch it and closes above with a green speed bar; stop under the touch, target 2x."""
    def f(v):
        m, s = trend_speed(v)
        return v.orders((v.l <= m) & (v.c > m) & always(lag(v.c > m, 1, False), 3) & (s > 0) & (np.arange(v.n) > 250), sl=v.l - .5 * v.atr(14))
    return go(D, p, f, out=lambda v: v.c < trend_speed(v)[0] - v.atr(14))


@lists
def _range_box(o, h, l, c, calm, m, a, n, far):
    """The "Range Detector": n closes in a row within one ATR of their average make a box. At the first close above it: its top, when both sides
    were touched twice and price rose before the box; nan elsewhere."""
    out, top, bot, a0, live = [], NAN, NAN, 0, False
    for i in range(len(c)):
        z = NAN
        if calm[i]:
            t, b = m[i] + a[i], m[i] - a[i]
            if live and i - n + 1 <= last + n:
                if not calm[i - 1]:
                    top, bot = max(top, t), min(bot, b)
            else:
                top, bot, a0, live = t, b, i - n + 1, True
            last = i
        if live:
            if c[i] > top:
                e = .25 * (top - bot)
                up, dn = sum(x >= top - e for x in h[a0:i]), sum(x <= bot + e for x in l[a0:i])
                if up >= 2 and dn >= 2 and a0 >= far and c[a0] > c[a0 - far]:
                    z = top
                live = False
            elif c[i] < bot:
                live = False
        out.append(z)
    return np.array(out, float)


@rule("s09-20", tf=15, weeks=9, rr1=2.0)
def s09_20(D, p):
    """Range after a rise with two touches on both sides: a close above it, then a limit order at its top for the retest; target 2x."""
    def f(v):
        n, a, m = 20, v.atr(500), v.sma(20)
        calm = np.maximum(highest(v.c, n) - m, m - lowest(v.c, n)) <= a
        z = _range_box(v.o, v.h, v.l, v.c, calm, m, a, n, 50)
        return v.orders(np.isfinite(z), typ=2, px=z, bars=32, sl=z - v.atr(14))
    return go(D, p, f)


@rule("s09-21", tf=15, f1=.5, rr1=1.0, bea=1, trk=1.0, rr2=5.0)
def s09_21(D, p):
    """Every light green at once: over VWAP, RSI over 60 (sells under 50), MACD up, ADX over 20, EMA 9 over 21, rising ribbon, high volume."""
    def f(level):
        def g(v):
            m, s, _ = v.macd(12, 26, 9)
            e = [v.ema(n) for n in (8, 13, 21, 34, 55)]
            ribbon = np.all([x > y for x, y in zip(e, e[1:])], 0) & np.all([x > lag(x, 3) for x in e], 0)
            on = (v.c > v.vwap()[0]) & (v.rsi(14) > level) & (m > s) & (v.adx(14)[0] > 20) & (v.ema(9) > v.ema(21)) & ribbon & (v.v > v.vsma(20))
            return v.orders(first(on), sl=v.c - 1.5 * v.atr(14))
        return g
    return go(D, p, f(60), sells=f(50))


@rule("s09-22", tf=15)
def s09_22(D, p):
    """EMA 3 crosses over EMA 25, then the CCI 14 crosses up through zero: buy; out when the CCI is over 100, stop under the last 10 lows."""
    def f(v):
        a, b, x = v.ema(3), v.ema(25), v.cci(14)
        return v.orders(once(xover(x, 0) & (a > b), xup(a, b)), sl=v.lo(10) - .1 * v.atr(14))
    return go(D, p, f, out=lambda v: v.cci(14) > 100)


@rule("s09-23", tf=30)
def s09_23(D, p):
    """Sideways market (ADX under 20): price at the low end of its 50-candle range and the CCI 14 comes back over -100: buy to the other end."""
    def f(v):
        hi, lo = v.hi(50), v.lo(50)
        low_end = was(v.l < lo + .15 * (hi - lo), 3)
        return v.orders((v.adx(14)[0] < 20) & low_end & xover(v.cci(14), -100), sl=lo - .5 * v.atr(14), tp1=hi - .15 * (hi - lo))
    return go(D, p, f)


# -- 5ocPEzYc6w0: Renko bricks of 0.1% with the RSI ----------------------------------------------------------------------------------------

BOX = math.log(1.001)


@lists
def _renko_shift(y, n, gap):
    """Bricks of one unit on y, RSI n on their closes. For every candle: (True where a brick closes over the last swing high after a lower low
    with a higher RSI, that low, the closing brick, the last brick). The RSI was at 30 or less at the low before, all within `gap` bricks."""
    top, d, up, dn, last = None, 0, 0.0, 0.0, 0.0
    q, r, high = [], [], None
    setup = None                                                          # (low brick, swing high before it, number of the low brick)
    on, low, at, now = [], [], [], []
    for x in y:
        hit = (False, NAN, NAN)
        if top is None:
            top = last = float(math.floor(x))
        while True:
            if x >= last + (2 if d < 0 else 1):
                new, s = last + (2 if d < 0 else 1), 1
            elif x <= last - (2 if d > 0 else 1):
                new, s = last - (2 if d > 0 else 1), -1
            else:
                break
            if s < 0 < d:
                high = last
            up, dn = (up * (n - 1) + max(new - last, 0.0)) / n, (dn * (n - 1) + max(last - new, 0.0)) / n
            rsi = 100 * up / (up + dn)
            last, d = new, s
            if s < 0 and q and new < min(q[-gap:]):
                k = min(r[-gap:])
                setup = (new, high, len(q)) if k <= 30 and rsi > k and high is not None else None
            elif setup and s > 0 and new > setup[1]:
                if len(q) - setup[2] <= gap:
                    hit = (True, setup[0], new)
                setup = None
            q.append(new)
            r.append(rsi)
        on.append(hit[0])
        low.append(hit[1])
        at.append(hit[2])
        now.append(last)
    return np.array(on, bool), np.array(low, float), np.array(at, float), np.array(now, float)


def _renko_rsi(v):
    return v._get(("s09renko",), lambda W: _renko_shift(W.sg * np.log(np.abs(W.c)) / BOX, 14, 60))


@rule("s09-24", tf=1, f1=.5, rr1=1.0, rr2=2.0)
def s09_24(D, p):
    """Renko bricks of 0.1%: RSI 14 under 30, then a lower low with a higher RSI, then a brick closes over the last swing high: buy, 1:1 and 1:2."""
    def f(v):
        on, low, _, _ = _renko_rsi(v)
        return v.orders(on, sl=v.sg * np.exp(v.sg * (low - 1) * BOX))

    def out(v):
        on, low, at, now = _renko_rsi(v)
        return now < when(on, at - .618 * (at - low))
    return go(D, p, f, out=out)


# -- xroNV7fn8Ro: VWAP ---------------------------------------------------------------------------------------------------------------------

@rule("s09-25", tf=5, f1=.5, bea=1)
def s09_25(D, p):
    """New York morning, 1-hour structure up: a strong candle goes through the day's VWAP at once; the first return to VWAP that holds is bought."""
    def f(v):
        (w, s), a = v.vwap(), v.atr(14)
        push = (v.o < w) & (v.c > w) & (v.c - v.o > lag(a))
        held = since(v.c < w) > since(push)
        on = v.htf(60, lambda W: W.struct(5)[0] > 0) & v.between(660, 1080) & ~push & held & (since(push) <= 36) & (v.l <= w + .1 * a) & v.green
        sl = np.minimum(v.l, w) - .5 * a
        return v.orders(once(on, push) & (w + s - v.c > v.c - sl), sl=sl, tp1=w + s, tp2=w + 2 * s, tx=((v.e - 1) // DAY + 1.0) * DAY)
    return go(D, p, f)
