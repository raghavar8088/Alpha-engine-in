"""Strategies of part s03."""
from btc200.kit import *   # noqa: F401,F403
from btc200.kit import B, DAY, NAN, V, ema, first, go, highest, lag, lists, lowest, np, once, rule, since, tail, was, when, xover, xup  # noqa: F401


# -- 9F18gQOFBak: a volume profile for each trading session ---------------------------------------------------------------------------------

TOKYO, LONDON, NEW_YORK, SYDNEY = (0, 540), (420, 960), (780, 1320), (1260, 1800)      # minutes of the UTC day, from .. to (1800 = 06:00 of the next day)


def _sessions(v, *spans):
    """The last FINISHED one of these sessions as known at each candle: (busiest price, value area high, value area low, its number)."""
    def make(W):
        h, l, vol = W.D.day()
        n, rows = len(h), []
        for d in range(n // DAY + 1):
            for a, b in spans:
                if d * DAY + b <= n:
                    rows.append((d * DAY + b, *B.profile(h, l, vol, d * DAY + a, d * DAY + b, 60, .7)[:3]))
        rows.sort()
        if not rows:
            return (np.full(W.n, NAN),) * 4
        q = np.array(rows)
        k = np.searchsorted(q[:, 0], W.e - W.tf, side="right") - 1
        p, hi, lo = (np.where(k >= 0, q[np.maximum(k, 0), j], NAN) for j in (1, 2, 3))
        return (p, hi, lo, k * 1.0) if W.sg > 0 else (-p, -lo, -hi, k * 1.0)
    return v._get(("s03sess", spans), make)


@rule("s03-01", tf=5, weeks=2, rr1=2.0, mh=480)
def s03_01(D, p):
    """First test of the busiest price of the last finished session: a 5-minute candle dips to it from above and closes above it again."""
    def f(v):
        poc, _, _, k = _sessions(v, TOKYO, LONDON, NEW_YORK, SYDNEY)
        touch = (v.l <= poc) & (v.h >= poc)
        test = once(touch, k != lag(k)) & (lag(v.c) > poc) & (lag(v.l) > poc) & (v.c > poc)
        return v.orders(test, sl=np.minimum(v.l, poc) - v.atr(14))
    return go(D, p, f)


@rule("s03-02", tf=15, weeks=2, rr1=2.0)
def s03_02(D, p):
    """New York stays above London's value area: four 15-minute closes in a row above its upper edge after London has ended."""
    def f(v):
        _, hi, _, k = _sessions(v, LONDON)
        ny = v.between(960, 1200)
        up = (v.c > hi) & ny
        on = up & lag(up, 1, False) & lag(up, 2, False) & lag(up, 3, False)
        return v.orders(once(on, k != lag(k)), sl=hi - .5 * v.atr(14), tx=v.e - v.mod - v.tf + 1320)
    return go(D, p, f, out=lambda v: v.c < _sessions(v, LONDON)[1])


@rule("s03-03", tf=15, weeks=2, f1=.5, bea=1)
def s03_03(D, p):
    """New York leaves London's value area at the bottom and closes back inside it: back to London's busiest price, then to the other edge."""
    def f(v):
        poc, hi, lo, k = _sessions(v, LONDON)
        back = v.between(960, 1320) & (v.c > lo) & (lag(v.c) < lo) & (k == lag(k))
        return v.orders(back & (v.c < poc), sl=v.lo(8) - .2 * v.atr(14), tp1=poc, tp2=hi, tx=v.e + DAY)
    return go(D, p, f)


# -- UoUWHdXgbUU: liquidity sweeps ----------------------------------------------------------------------------------------------------------

@rule("s03-04", tf=60, mh=7200)
def s03_04(D, p):
    """Sideways range of 48 hours: an hourly candle runs the stops under it and closes back inside; target the other side of the range."""
    def f(v):
        up, lo, _ = v.dc(48)
        flat = np.abs(v.sma(24) - lag(v.sma(24), 24)) < .35 * (up - lo)
        return v.orders(flat & (v.l < lo) & (v.c > lo) & (lag(v.c) > lo), sl=v.l - .1 * v.atr(14), tp1=up)
    return go(D, p, f)


@rule("s03-05", tf=15, rr1=2.0)
def s03_05(D, p):
    """With the 4-hour structure: a 15-minute wick under the last 20 lows closes back above them, the next candle confirms in the same direction."""
    def f(v):
        trend = v.htf(240, lambda W: W.struct(3)[0] > 0)
        _, lo, _ = v.dc(20)
        body = np.minimum(v.o, v.c)
        sweep = (v.l < lo) & (v.c > lo) & (body - v.l > .5 * v.rng)
        on = lag(sweep, 1, False) & v.green & (v.c > lag(np.maximum(v.o, v.c)))
        return v.orders(on & trend, sl=np.minimum(v.l, lag(v.l)) - .1 * v.atr(14))
    return go(D, p, f)


# -- yaGBA4atLZE: London pushes, New York turns ---------------------------------------------------------------------------------------------

@rule("s03-06", tf=5)
def s03_06(D, p):
    """Monday to Friday: London has pushed down; around the New York open price runs London's low and a 5-minute candle closes above it again."""
    def f(v):
        hi, lo, _ = v.window(420, 780)
        o, c = when(v.mod == 420, v.o), when(v.mod == 775, v.c)
        push = (c < o) & (c < lo + .4 * (hi - lo)) & (v.dow < 5)
        swept = v.between(780, 960) & (v.l < lo)
        back = v.between(780, 960) & (v.c > lo) & was(swept, 6) & push
        return v.orders(once(back, v.mod == 780), sl=v.lo(12) - .2 * v.atr(14), tp1=hi, tx=v.e - v.mod - v.tf + 1320)
    return go(D, p, f)


# -- DCtyfOCigdg: support and resistance zones ----------------------------------------------------------------------------------------------

def _zone(v, L, near):
    """The upper zone: the last two swing highs, when they lie close together (a share `near` of the price); nan otherwise."""
    a, _, b, _, *_ = v.swings(L)
    return np.where(np.abs(a - b) <= near * np.abs(v.c), np.maximum(a, b), NAN)


@rule("s03-07", tf=60)
def s03_07(D, p):
    """1-hour chart: price turned down twice from the same zone, now an hourly candle closes above it. Stop 3.5%, target 5%."""
    def f(v):
        z = _zone(v, 5, .008)
        return v.orders((v.c > z) & (lag(v.c) <= z), sl=v.c - v.pct(.035), tp1=v.c + v.pct(.05))
    return go(D, p, f)


@rule("s03-08", tf=15, rr1=3.0)
def s03_08(D, p):
    """15-minute chart: a zone with two swing highs is broken, price comes back to it for the first time and closes above it: old resistance is
    now support."""
    def f(v):
        z = _zone(v, 6, .004)
        brk = (v.c > z) & (lag(v.c) <= z)
        lev, k = when(brk, z), since(brk)
        held = since(v.c < lev) > k
        back = (k >= 3) & (k <= 48) & held & (v.l <= lev + .1 * v.atr(14)) & v.green
        return v.orders(once(back, brk), sl=lev - v.atr(14))
    return go(D, p, f)


# -- Vjt4ZKD8pbI: Renko bricks of 1% with the Ichimoku base line and cloud ------------------------------------------------------------------

@lists
def _bricks(y):
    """Renko bricks of one unit: (close of every brick, its upper edge, its lower edge, number of the last brick at each candle)."""
    out, up, dn, at, top = [], [], [], [], None
    for x in y:
        if top is None:
            top = math.floor(x) + 1
            out.append(float(top))
            up.append(float(top))
            dn.append(top - 1.0)
        while x >= top + 1:
            top += 1
            out.append(float(top))
            up.append(float(top))
            dn.append(top - 1.0)
        while x <= top - 2:
            top -= 1
            out.append(top - 1.0)
            up.append(float(top))
            dn.append(top - 1.0)
        at.append(len(out) - 1)
    return np.array(out), np.array(up), np.array(dn), np.array(at)


def _renko_cloud(v):
    """At each hourly close, for the last 1% brick: (its close, the base line, the upper edge of the cloud, its lower edge), all in bricks."""
    def make(W):
        c, h, l, at = _bricks(W.sg * np.log(np.abs(W.c)) / math.log(1.01))
        mid = lambda n: np.where(np.arange(len(c)) >= n - 1, (highest(h, n) + lowest(l, n)) / 2, NAN)      # noqa: E731
        base, two = mid(26), lag(mid(52), 25)
        one = lag((mid(9) + mid(26)) / 2, 25)
        return tuple(x[at] for x in (c, base, np.maximum(one, two), np.minimum(one, two)))
    return v._get(("s03renko",), make)


def _renko_out(v):
    c, base, up, _ = _renko_cloud(v)
    return c <= up if v.sg > 0 else c < base


@rule("s03-09", tf=60)
def s03_09(D, p):
    """1% Renko bricks: in when a brick closes beyond the Ichimoku base line and the cloud; a buy ends inside the cloud, a sell at the base line."""
    def f(v):
        c, base, up, _ = _renko_cloud(v)
        return v.orders(first((c > base) & (c > up)))
    return go(D, p, f, out=_renko_out)


# -- eg7v0olfzOA ----------------------------------------------------------------------------------------------------------------------------

@rule("s03-10", tf=5, dirn=1)
def s03_10(D, p):
    """Only buys: a 5-minute close under the lower Bollinger band (30, 2) while price is above the 200 EMA. Target 2%, stop 15%."""
    def f(v):
        _, _, lo = v.bb(30, 2)
        return v.orders((v.c < lo) & (v.c > v.ema(200)), sl=v.c - v.pct(.15), tp1=v.c + v.pct(.02))
    return go(D, p, f)


# -- Nca7hThBHyc: the ones that held up in 50 tests -----------------------------------------------------------------------------------------

@rule("s03-11", tf=1440, dirn=1)
def s03_11(D, p):
    """Only buys: the day closes above the 50-day average, out when it closes below."""
    return go(D, p, lambda v: v.orders(xup(v.c, v.sma(50))), out=lambda v: v.c < v.sma(50))


@rule("s03-12", tf=1440, dirn=1)
def s03_12(D, p):
    """Only buys: the day closes above the bull market support band (20-week average and 21-week EMA), out when it closes below both."""
    top, bottom = (lambda v: np.maximum(v.sma(140), v.ema(147))), (lambda v: np.minimum(v.sma(140), v.ema(147)))
    return go(D, p, lambda v: v.orders(xup(v.c, top(v))), out=lambda v: v.c < bottom(v))


SHORT, LONG_ = (3, 5, 8, 10, 12, 15), (30, 35, 40, 45, 50, 60)


@rule("s03-13", tf=1440, dirn=1)
def s03_13(D, p):
    """Only buys: all six short averages of the Guppy rainbow above all six long ones; out when the short group's mean is below the long one's."""
    def f(v):
        return v.orders(first(np.minimum.reduce([v.ema(n) for n in SHORT]) > np.maximum.reduce([v.ema(n) for n in LONG_])))
    return go(D, p, f, out=lambda v: sum(v.ema(n) for n in SHORT) < sum(v.ema(n) for n in LONG_))


# -- 2Q-shGHOYOc ----------------------------------------------------------------------------------------------------------------------------

@rule("s03-14", tf=1440, dirn=1)
def s03_14(D, p):
    """Only buys: the 9-day EMA crosses above the 21-day EMA; stop two average daily moves under the entry, out when it crosses back."""
    def f(v):
        return v.orders(xup(v.ema(9), v.ema(21)), sl=v.c - 2 * v.atr(14))
    return go(D, p, f, out=lambda v: v.ema(9) < v.ema(21))


@rule("s03-15", tf=60, dirn=1)
def s03_15(D, p):
    """Only buys: the hourly RSI climbs back over 30, out when it passes 70."""
    return go(D, p, lambda v: v.orders(xover(v.rsi(14), 30)), out=lambda v: v.rsi(14) > 70)


@rule("s03-16", tf=1440, dirn=1)
def s03_16(D, p):
    """Only buys: 9 EMA over 21 EMA, RSI over 50 and MACD over its signal on the daily chart; out when one of the three turns."""
    def agree(v):
        x, y, _ = v.macd(12, 26, 9)
        return (v.ema(9) > v.ema(21)) & (v.rsi(14) > 50) & (x > y)
    return go(D, p, lambda v: v.orders(first(agree(v))), out=lambda v: ~agree(v))


# -- DmNl196oZtQ ----------------------------------------------------------------------------------------------------------------------------

def _ny(v):
    """The minute of the New York day in which each candle opens (summer time included)."""
    def make(W):
        t = W.D.base + W.e - W.tf
        d = t // DAY
        u = np.unique(d)
        off = np.array([B.datetime.fromtimestamp((int(x) * DAY + 720) * 60, B.timezone.utc).astimezone(B.NEW_YORK).utcoffset().total_seconds() / 60 for x in u])
        return (t + off[np.searchsorted(u, d)].astype(np.int64)) % DAY
    return v._get(("s03ny",), make)


@rule("s03-17", tf=15, dirn=1, rr1=1.5)
def s03_17(D, p):
    """Only buys: a 15-minute candle opens inside and closes above the 09:30 candle of New York, until noon; closed at 17:00 New York time."""
    def f(v):
        m = _ny(v)
        hi, lo = when(m == 570, v.h), when(m == 570, v.l)
        on = (m >= 585) & (m <= 705) & (v.o < hi) & (v.c > hi)
        return v.orders(on, sl=lo, tx=v.e - v.tf - m + 1020)
    return go(D, p, f)


# -- VKVBzL--SE8 and 5sBhLQjof7M: the 15-minute chart with the trend of the daily chart, candles -----------------------------------------------

def _daily_up(v):
    return v.htf(1440, lambda W: W.struct(2)[0] > 0)


@rule("s03-18", tf=15, ber=1.0)
def s03_18(D, p):
    """Daily uptrend, 15-minute chart: price falls back to the middle (0.5) of the last upswing and closes above it; target the last high."""
    def f(v):
        a, ai, _, _, b, bi, b2, b2i = v.swings(8)
        low = np.where(bi < ai, b, np.where(b2i < ai, b2, NAN))
        mid, deep = a - .5 * (a - low), a - .75 * (a - low)
        ok = (ai >= 0) & (b2i >= 0) & (a - low > 4 * v.atr(14)) & (a > v.c) & _daily_up(v)
        on = ok & (v.l <= mid) & (v.c > mid) & v.green
        return v.orders(once(on, ai != lag(ai)), sl=deep - .1 * v.atr(14), tp1=a)
    return go(D, p, f)


@rule("s03-19", tf=15)
def s03_19(D, p):
    """Daily uptrend, 15-minute chart: a green candle swallows the red one before at the last support; target the last resistance."""
    def f(v):
        a, _, _, _, b, _, _, _ = v.swings(8)
        low = np.minimum(v.l, lag(v.l))
        sl = np.minimum(low, b) - .2 * v.atr(14)
        near = (low <= b + .5 * v.atr(14)) & (v.c > b)
        return v.orders(v.engulfing() & near & (a - v.c > v.c - sl) & _daily_up(v), sl=sl, tp1=a)
    return go(D, p, f)


@rule("s03-20", tf=30, rr1=2.0)
def s03_20(D, p):
    """30-minute chart: at the lowest price of ten candles a lower wick of at least four bodies: the buyers have taken over, whatever the colour."""
    def f(v):
        low = np.minimum(v.o, v.c) - v.l
        on = (low >= 4 * np.abs(v.c - v.o)) & (low >= .65 * v.rng) & (v.l <= v.lo(10)) & (v.rng > .8 * v.atr(14))
        return v.orders(on, sl=v.l - .1 * v.atr(14))
    return go(D, p, f)


# -- KM9YBgwX9kM: the New York open ---------------------------------------------------------------------------------------------------------

@rule("s03-21", tf=5, f1=.5, bea=1)
def s03_21(D, p):
    """Tuesday to Friday: price runs Monday's low, fails there, and a 5-minute candle closes above the last small swing high."""
    def f(v):
        hi, lo = v.monday()
        m = _ny(v)
        a = v.swings(3)[0]
        swept = v.l < lo
        shift = (v.c > a) & (lag(v.c) <= a) & (v.c > lo) & was(swept, 24)
        on = shift & (m >= 510) & (m < 960) & (v.dow >= 1) & (v.dow <= 4)
        return v.orders(on, sl=v.lo(24) - .2 * v.atr(14), tp1=(hi + lo) / 2, tp2=hi, tx=v.e + 2 * DAY)
    return go(D, p, f)


@rule("s03-22", tf=1, rr1=2.0, dmax=2)
def s03_22(D, p):
    """New York open with the hourly structure: price dips into a 5-minute gap, then a 1-minute candle closes above a bearish 1-minute gap."""
    def f(v):
        up = v.htf(60, lambda W: W.struct(3)[0] > 0)
        top, bottom = (v.htf(5, lambda W, j=j: when(W.fvg()[0] & (W.fvg()[1] - W.fvg()[2] > .2 * W.atr(14)), W.fvg()[j])) for j in (1, 2))
        inside = (v.l <= top) & (v.l >= bottom)
        gap = v.h < lag(v.l, 2)
        edge, k = when(gap, lag(v.l, 2)), since(gap)
        turn = (v.c > edge) & (lag(v.c) <= edge) & (k >= 1) & (k <= 15)
        m = _ny(v)
        return v.orders(turn & was(inside, 15) & up & (m >= 570) & (m < 690), sl=v.lo(15) - .2 * v.atr(14))
    return go(D, p, f)


@rule("s03-23", tf=5, rr1=2.0)
def s03_23(D, p):
    """With the 4-hour structure: the falling line through the last two swing highs of a pullback is broken by a 5-minute close."""
    def f(v):
        up = v.htf(240, lambda W: W.struct(3)[0] > 0)
        a, ai, a2, a2i, *_ = v.swings(6)
        ok = (a2i >= 0) & (a < a2)
        with np.errstate(all="ignore"):
            line = a + (a - a2) / (ai - a2i) * (np.arange(v.n) - ai)
        on = ok & (v.c > line) & (lag(v.c) <= lag(line)) & (ai == lag(ai)) & up
        return v.orders(once(on, ai != lag(ai)), sl=v.lo(24) - .1 * v.atr(14))
    return go(D, p, f)


# -- second setups of yaGBA4atLZE, UoUWHdXgbUU and DCtyfOCigdg ------------------------------------------------------------------------------

@rule("s03-24", tf=5)
def s03_24(D, p):
    """Monday to Friday: Tokyo has pushed down; at the London open price runs Tokyo's low and a 5-minute candle closes above it again."""
    def f(v):
        hi, lo, _ = v.window(0, 420)
        o, c = when(v.mod == 0, v.o), when(v.mod == 415, v.c)
        push = (c < o) & (c < lo + .4 * (hi - lo)) & (v.dow < 5)
        time = v.between(420, 600)
        back = time & (v.c > lo) & was(time & (v.l < lo), 6) & push
        return v.orders(once(back, v.mod == 420), sl=v.lo(12) - .2 * v.atr(14), tp1=hi, tx=v.e - v.mod - v.tf + 960)
    return go(D, p, f)


@rule("s03-25", tf=5)
def s03_25(D, p):
    """5-minute chart: price runs the stops under the last three hours at the rising 200 EMA and closes above both again."""
    def f(v):
        up, lo, _ = v.dc(36)
        e = v.ema(200)
        on = (v.l < lo) & (v.c > lo) & (v.l < e + .5 * v.atr(14)) & (v.c > e) & (v.ema(50) > e)
        return v.orders(on, sl=v.l - .2 * v.atr(14), tp1=up)
    return go(D, p, f)


@rule("s03-26", tf=15, rr1=2.0, mh=240)
def s03_26(D, p):
    """15-minute chart: price has moved in a very small range for six hours; a candle closes outside it; the trade lasts four hours at most."""
    def f(v):
        up, lo, _ = v.dc(24)
        small = (up - lo) < 3.5 * lag(v.atr(96))
        return v.orders(small & (v.c > up) & (lag(v.c) <= lag(up)), sl=np.maximum((up + lo) / 2, v.l - v.atr(14)))
    return go(D, p, f)


# -- qEflqman0-Q: hidden divergence of the RSI 3 --------------------------------------------------------------------------------------------

@lists
def _hidden(r, l, lim, gap):
    """Two dips of the oscillator under `lim`, the second one deeper, but price has made a higher low: (True on the candle that closes the second
    dip, the lowest price of that dip)."""
    on, low, last, dip = [False] * len(r), [NAN] * len(r), None, None
    for i, x in enumerate(r):
        if x < lim:
            dip = (min(dip[0], l[i]), min(dip[1], x)) if dip else (l[i], x)
        elif dip:
            p = min(dip[0], l[i])
            if last and i - last[2] <= gap and p > last[0] and dip[1] < last[1]:
                on[i], low[i] = True, p
            last, dip = (p, dip[1], i), None
    return np.array(on), np.array(low)


@rule("s03-27", tf=30, rr1=2.0, ber=1.0)
def s03_27(D, p):
    """30-minute uptrend: the RSI 3 falls deeper under 20 than at the dip before, but price makes a higher low; buy when the RSI is back over 20."""
    def f(v):
        on, low = v._get(("s03hidden",), lambda W: _hidden(W.rsi(3), W.l, 20.0, 60))
        return v.orders((on > 0) & (v.struct(5)[0] > 0), sl=low - .1 * v.atr(14))
    return go(D, p, f)
