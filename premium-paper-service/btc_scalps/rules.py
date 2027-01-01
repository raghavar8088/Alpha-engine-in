"""The rules of the bitcoin scalps (the package btc_scalps): when each of the 83 strategies gives a signal (1 Jan 2027).

The study "Bitcoin scalps, 45 winning days" of 25 December 2026 (D:/intraday_ai_data/btc_daily, its code/st1.py to st5.py and old.py) wrote them after
YouTube videos, pages and open programs. These are its own functions, turned into the desk's names by a script and checked against the study: the same
trades. The text under a rule is the strategy as its author teaches it. Only its ENTRY is used here: the order, the stop, the target, the hours and the
end of the day are the chosen version's (rows.py, engine.py). Never tune them.

Every rule is written once for a buyer; a Look turns the market upside down for the sells. Signals come from finished candles only."""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

import btc_youtube as B
from btc_youtube import BUF, DAY, INF, NAN, View, lag, lists, rma, rsi, rsum, stdev, supertrend, xup

TICK = 0.5                                                            # Delta's BTCUSD moves in half dollars
FN: dict = {}                                                         # {strategy: its function}
OLD: dict = {s: B.RULES[s][:2] for s in ("A028-1", "A034-1", "A054-1", "B037-1", "B062-1", "B089-1", "B104-3", "B113-1")}     # (function, settings as taught)


def scalp(sid: str):
    def deco(fn):
        FN[sid] = fn
        return fn
    return deco


def taught(sid: str, **p):
    """A rule in btc_youtube.py's form, with its settings as taught."""
    def deco(fn):
        OLD[sid] = fn, p
        return fn
    return deco


# -- averages and indicators ------------------------------------------------------------------------------------------------------------


def ema(x, n):
    return B.ema(x, int(n))


def sma(x, n):
    """Added up afresh for every candle, so that exact ties do not depend on where the candles begin."""
    out = np.full(len(x), NAN)
    if len(x) >= n:
        w, s = sliding_window_view(x, n), 0.0
        for j in range(n):
            s = s + w[:, j]
        out[n - 1 :] = s / n
    return out


def after(x, n, fn):
    """An average of a line that begins with empty values."""
    k = int(np.argmax(~np.isnan(x))) if np.isnan(x[0]) else 0
    y = np.full(len(x), NAN)
    y[k:] = fn(np.nan_to_num(x[k:]), int(n))
    return y


def ema0(x, n):
    return after(x, n, ema)


def sma0(x, n):
    return after(x, n, sma)


def highest(x, n):
    return B.highest(x, n)


def lowest(x, n):
    return B.lowest(x, n)


def adx(h, l, c, n):
    """(ADX, +DI, -DI), Wilder's."""
    up, dn, pc = np.r_[0.0, np.diff(h)], np.r_[0.0, -np.diff(l)], np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = 0.0
    a, p, m = rma(tr, n), rma(np.where((up > dn) & (up > 0), up, 0.0), n), rma(np.where((dn > up) & (dn > 0), dn, 0.0), n)
    with np.errstate(all="ignore"):
        ok = a > 0
        p, m = np.where(ok, 100 * p / a, 0.0), np.where(ok, 100 * m / a, 0.0)
        dx = np.where(ok & (p + m > 0), 100 * np.abs(p - m) / (p + m), 0.0)
    return rma(dx, n), p, m


def stoch(h, l, c, n, k, d):
    hh, ll = highest(h, n), lowest(l, n)
    r = hh - ll
    with np.errstate(all="ignore"):
        x = np.where(r > 0, 100 * (c - ll) / r, 50.0)
    a = sma(x, k) if k > 1 else x
    return a, sma(np.where(np.isnan(a), 50.0, a), d)


@lists
def mfi(h, l, c, v, n):
    m = len(c)
    out, p, q, a, b = np.full(m, NAN), [0.0] * m, [0.0] * m, 0.0, 0.0
    t = [(h[i] + l[i] + c[i]) / 3 for i in range(m)]
    for i in range(1, m):
        f = t[i] * v[i]
        if t[i] > t[i - 1]:
            p[i] = f
        elif t[i] < t[i - 1]:
            q[i] = f
        a += p[i]
        b += q[i]
        if i > n:
            a -= p[i - n]
            b -= q[i - n]
        if i >= n:
            out[i] = 100.0 if b <= 1e-9 else 100 - 100 / (1 + a / b)
    return out


def cci(h, l, c, n):
    t = (h + l + c) / 3
    a, out = sma(t, n), np.full(len(c), NAN)
    w, s = sliding_window_view(t, n), 0.0
    for j in range(n):
        s = s + np.abs(w[:, j] - a[n - 1 :])
    with np.errstate(all="ignore"):
        out[n - 1 :] = np.where(s > 0, (t[n - 1 :] - a[n - 1 :]) / (0.015 * s / n), 0.0)
    return out


@lists
def heikin(o, h, l, c):
    a, b, H, L = [], [], [], []
    for i in range(len(c)):
        b.append((o[i] + h[i] + l[i] + c[i]) / 4)
        a.append((o[0] + c[0]) / 2 if i == 0 else (a[i - 1] + b[i - 1]) / 2)
        H.append(max(h[i], a[i], b[i]))
        L.append(min(l[i], a[i], b[i]))
    return np.array(a), np.array(H), np.array(L), np.array(b)


@lists
def vwap_from(h, l, c, v, e, step):
    """The volume-weighted average price since the last multiple of `step` minutes after 00:00 UTC, and its deviation."""
    w, s, pv, vv, pp, key = [], [], 0.0, 0.0, 0.0, -1
    for i in range(len(c)):
        k = (e[i] - 1) // step
        if k != key:
            pv = vv = pp = 0.0
            key = k
        p = (h[i] + l[i] + c[i]) / 3
        pv += p * v[i]
        vv += v[i]
        pp += p * p * v[i]
        if vv > 0:
            m = pv / vv
            w.append(m)
            s.append(max(pp / vv - m * m, 0.0) ** 0.5)
        else:
            w.append(p)
            s.append(0.0)
    return np.array(w), np.array(s)


class Side(View):
    """A View with what these rules need besides."""

    def on(self, tf):
        return Side(self.D, tf, self.sg)

    def struct(self, L, R=None, tf=None):
        return super().struct(L, tf)

    def atr(self, n=14):
        return self.D.atr(self.tf, n)

    def orders(self, on, sl=NAN, tp1=NAN, tp2=NAN, typ=0, px=NAN, bars=1, dead=NAN, dead_up=NAN, tx=INF, back=NAN):
        i = np.flatnonzero(on[: self.n])
        od = super().orders(on, sl, tp1, tp2, typ, px, bars, dead, tx)
        for j, x in ((6, dead_up), (11, back)):
            od[:, j] = x[i] if isinstance(x, np.ndarray) else x
        return od

    def events(self, fn, *a):
        """What a loop saw: rows of (known from, a pattern may start, the move's low, a price, look until, target)."""
        out = []
        fn(self.o, self.h, self.l, self.c, self.e, *a, out)
        return np.array(out, float).reshape(-1, 6)


def mirror(od, sg):
    """The sells of a rule that looked at the market upside down."""
    if sg > 0 or not len(od):
        return od
    q = od.copy()
    q[:, 1], q[:, 3], q[:, 5], q[:, 6] = -1, -od[:, 3], -od[:, 6], -od[:, 5]
    for j in (7, 8, 9, 11):
        q[:, j] = -od[:, j]
    return q


def merge(ods):
    ods = [x for x in ods if len(x)]
    od = np.concatenate(ods) if ods else np.empty((0, 12))
    return od[np.argsort(od[:, 0], kind="stable")]


def both(D, p, f, tf=None):
    """The rule for the buys, the sells or both."""
    return merge([mirror(f(Side(D, tf or p["tf"], sg)), sg) for sg in {0: (1, -1), 1: (1,), 2: (-1,)}[p.get("dirn", 0)]])


class Look(Side):
    """The buyer's view (for the sells the prices are upside down, so "above" means "below") with its indicators, each worked out once."""

    def m(self, key, f):
        return self.D.kept(("look", self.tf, self.sg) + key, f)

    def _of(self, key, f):
        """f of this view; from the long frame for an hour and more, so that no average starts anew."""
        D = self.D
        if D.long is None or self.tf < 60:
            return self.m(key, lambda: f(self))
        k = (D.base - D.long.base) // self.tf

        def cut():
            q = Look(D.long, self.tf, self.sg)._of(key, f)
            return tuple(x[k:] for x in q) if isinstance(q, tuple) else q[k:]

        return self.m(key, cut)

    def ma(self, n):
        return self._of(("ema", n), lambda V: ema(V.c, n))

    def sm(self, n):
        return self._of(("sma", n), lambda V: sma(V.c, int(n)))

    def rs(self, n):
        return self._of(("rsi", n), lambda V: rsi(V.c, int(n)))

    def at(self, n=14):
        return self.D.atr(self.tf, n)

    def mac(self, a=12, b=26, k=9):
        def f(V):
            x = ema(V.c, a) - ema(V.c, b)
            return x, ema0(x, k)

        return self._of(("macd", a, b, k), f)

    def ad(self, n=14):
        return self._of(("adx", n), lambda V: adx(V.h, V.l, V.c, int(n)))

    def sto(self, n, k, d):
        return self._of(("sto", n, k, d), lambda V: stoch(V.h, V.l, V.c, int(n), int(k), int(d)))

    def mf(self, n=14):
        if self.sg < 0:
            return 100 - Look(self.D, self.tf, 1).mf(n)
        return self._of(("mfi", n), lambda V: mfi(V.h, V.l, V.c, V.v, int(n)))

    def cc(self, n=20):
        return self._of(("cci", n), lambda V: cci(V.h, V.l, V.c, int(n)))

    def bb(self, n=20, k=2.0):
        return self.sm(n), k * self.D.sd(self.tf, n)

    def bbt(self, n=20, k=2.0):
        def f(V):
            t = (V.h + V.l + V.c) / 3
            return sma(t, n), k * stdev(t, n)

        return self._of(("bbt", n, k), f)

    def sup(self, n, k):
        return self._of(("st", n, k), lambda V: supertrend(V.h, V.l, V.c, V.at(n), float(k)))

    def vw(self, step=DAY):
        w, sd = self.D.kept(("vwap", self.tf, step), lambda: vwap_from(*(getattr(self.B, x) for x in "hlcve"), step))
        return self.sg * w, sd

    def ha(self):
        return self._of(("ha",), lambda V: heikin(V.o, V.h, V.l, V.c))

    def vs(self, n):
        return self.D.vsma(self.tf, n)

    def low(self, n):
        return self.lo(n)

    def swl(self, L=5):
        """The last confirmed swing low."""
        return self.piv(L)[4]

    def swh(self, L=5):
        return self.piv(L)[0]

    def hi_tf(self, tf):
        return Look(self.D, tf, self.sg)

    def up(self, x, tf):
        """The value of the last finished candle of the bigger chart."""
        return self.D.seen(self.tf, x, tf)


def two(D, p, f, tf=None):
    """A rule's buys and sells, and the candles that close them."""
    tf, ods, out = tf or p["tf"], [], {}
    for sg in (1, -1):
        r = f(Look(D, tf, sg))
        od, x = r if isinstance(r, tuple) else (r, None)
        ods.append(mirror(od, sg))
        out[sg] = x
    d = dict(od=merge(ods), tf=tf)
    if out[1] is not None:
        d["xl"], d["xs"] = np.asarray(out[1], bool), np.asarray(out[-1], bool)
    return d


def en(V, on, sl=NAN, tp1=NAN):
    """Buy at the market after the candles where `on` is true; the order remembers their close."""
    return V.orders(on if on.dtype == bool else np.nan_to_num(on.astype(float)) > 0, sl=sl, tp1=tp1, px=V.c)


def xdn(a, b):
    return xup(b, a)


def cr(x, level):
    return xup(x, np.full(len(x), float(level)))


def fresh(on, n):
    """Only the signals that have none in the n candles before."""
    return on & (rsum(on.astype(float), n + 1) <= 1)


def since(x):
    """Candles since x was last true."""
    i = np.arange(len(x))
    return i - np.maximum.accumulate(np.where(x, i, -(10**9)))


# -- the rules ----------------------------------------------------------------------------------------------------------------------------


@scalp("N01")
def n01(D, p):
    """Price closes below the lower Bollinger band 20 / 2 while the RSI 14 of the 4-hour chart is above 55: buy (above the upper band with the RSI under 45: sell). Stop 4.5 ATR from the signal candle, close at the middle band, at most three trades a day."""

    def f(V):
        mid, w = V.bb(p["n"], p["k"])
        r = V.up(V.hi_tf(240).rs(14), 240)
        return (en(V, (V.c < mid - w) & (r > p["r"]), sl=V.c - p["am"] * V.at(14)), V.c > mid)

    return two(D, p, f)


@scalp("N02")
def n02(D, p):
    """Price touches the VWAP band at two standard deviations and the Heikin Ashi candle turns green there: buy. Stop just beyond the signal candle, target the VWAP, at most three trades a day."""

    def f(V):
        w, sd = V.vw()
        a, _, _, b = V.ha()
        g = b > a
        t = since(V.l <= w - p["k"] * sd) < p["w"]
        return en(V, t & g & ~np.r_[True, g[:-1]] & (w > V.c), sl=np.fmin(V.l, lag(V.l)) - p["st"] * V.at(14), tp1=w)

    return two(D, p, f)


def lsma(x, n):
    """End point of the straight line fitted through the last n values."""
    y, s, q = np.full(len(x), NAN), 0.0, 0.0
    sx, sxx = n * (n - 1) / 2, (n - 1) * n * (2 * n - 1) / 6
    w, last = sliding_window_view(x, n), x[n - 1 :]
    for j in range(n):
        v = w[:, j] - last
        s = s + v
        q = q + j * v
    k = (n * q - sx * s) / (n * sxx - sx * sx)
    y[n - 1 :] = last + (s - k * sx) / n + k * (n - 1)
    return y


def lsma0(x, n):
    k = int(np.argmax(~np.isnan(x))) if np.isnan(x[0]) else 0
    y = np.full(len(x), NAN)
    y[k:] = lsma(np.nan_to_num(x[k:]), int(n))
    return y


@lists
def sar(h, l, a0, a1):
    """Parabolic SAR: value for each bar and direction."""
    n = len(h)
    out = np.empty(n)
    d = np.empty(n, np.int8)
    up = True
    af = a0
    ep = h[0]
    s = l[0]
    for i in range(n):
        if i == 0:
            out[0] = s
            d[0] = 1
            continue
        s = s + af * (ep - s)
        if up:
            s = min(s, l[i - 1], l[i - 2] if i > 1 else l[i - 1])
            if l[i] < s:
                up = False
                s = ep
                ep = l[i]
                af = a0
            elif h[i] > ep:
                ep = h[i]
                af = min(af + a0, a1)
        else:
            s = max(s, h[i - 1], h[i - 2] if i > 1 else h[i - 1])
            if h[i] > s:
                up = True
                s = ep
                ep = h[i]
                af = a0
            elif l[i] < ep:
                ep = l[i]
                af = min(af + a0, a1)
        out[i] = s
        d[i] = 1 if up else -1
    return (out, d)


@scalp("N03")
def n03(D, p):
    """Candle closes above the zero-lag average 50, the parabolic SAR gives a new buy signal and the bull / bear power turns green: buy. Stop below the average or the last low, target 2 times the risk, stop to entry at 1 to 1."""

    def f(V):

        def g():
            x = lsma0(V.c, p["n"])
            return 2 * x - lsma0(x, p["n"])

        z = V.m(("zl", p["n"]), g)
        s, d = V.m(("sar", p["a"]), lambda: sar(V.h, V.l, p["a"], 10 * p["a"]))
        q = since((d > 0) & (np.r_[0, d[:-1]] < 0))
        h = V.c - V.lo(50) - (V.hi(50) - V.c)
        L = (V.l > z) & (d > 0) & (q < p["w"]) & (h > 0)
        return en(V, L & ~np.r_[False, L[:-1]], sl=np.fmin(z, V.lo(10)))

    return two(D, p, f)


def _cycle(x, n, f):
    """Schaff trend cycle (0 to 100)."""

    def place(v, i0, keep):
        """Where v stands between the lowest and the highest of its last n values, in percent; as before while they are all the same."""
        lo, hi = lowest(v, n), highest(v, n)
        got, r = [], keep
        for a, b, y in zip(lo[i0:].tolist(), hi[i0:].tolist(), v[i0:].tolist()):
            if b > a:
                r = (y - a) / (b - a) * 100
            got.append(r)
        return got

    m = len(x)
    p, k = np.full(m, NAN), None
    for i, r in enumerate(place(x, n, 0.0), n):
        k = r if k is None else k + f * (r - k)
        p[i] = k
    out = np.full(m, 50.0)
    out[n : 2 * n] = p[n : 2 * n]
    if m > 2 * n:
        q = p.copy()
        q[:n] = p[n]
        k = out[2 * n - 1]
        for i, r in enumerate(place(q, 2 * n, 0.0), 2 * n):
            k = k + f * (r - k)
            out[i] = k
    return out


def stcyc(c, n, a, b, f):
    return _cycle(ema(c, a) - ema(c, b), n, f)


@lists
def utbot(c, a, key):
    """UT Bot trailing line and direction."""
    n = len(c)
    x = np.zeros(n)
    d = np.zeros(n, np.int8)
    for i in range(1, n):
        q = key * a[i] if a[i] == a[i] else 0.0
        p = x[i - 1]
        if c[i] > p and c[i - 1] > p:
            x[i] = max(p, c[i] - q)
        elif c[i] < p and c[i - 1] < p:
            x[i] = min(p, c[i] + q)
        else:
            x[i] = c[i] - q if c[i] > p else c[i] + q
        d[i] = 1 if c[i] > x[i] else -1
    return (x, d)


@scalp("N04")
def n04(D, p):
    """The UT Bot (key 2, ATR 6) gives a buy signal while the trend cycle (80, 27, 50) is under 25 and rising: buy. Stop at the last low, target 1.5 times the risk."""

    def f(V):
        x, d = V.m(("ut", p["k"], p["a"]), lambda: utbot(V.c, V.at(p["a"]), p["k"]))
        s = V.m(("stc", p["n"]), lambda: stcyc(V.c, int(p["n"]), 27, 50, 0.5))
        return en(V, (d > 0) & (np.r_[0, d[:-1]] < 0) & (s <= p["os"]) & (s > lag(s)), sl=V.lo(p["sw"]))

    return two(D, p, f)


@scalp("N05")
def n05(D, p):
    """EMA 10 crosses above EMA 60: buy. Stop 3%, target 10%."""

    def f(V):
        return en(V, xup(V.ma(p["a"]), V.ma(p["b"])))

    return two(D, p, f)


@scalp("N07")
def n07(D, p):
    """Every minute a buy limit 2% below the last close, moved along with price. Sell at +2%, or at the market after 4 hours. No stop."""
    r = []
    for sg in (1, -1):
        c = D.c[:-1]
        px = c * (1 - sg * p["k"])
        m = np.arange(1, D.n)
        hit = D.l[1:] <= px - TICK if sg > 0 else D.h[1:] >= px + TICK
        i = np.flatnonzero(hit)
        od = np.full((len(i), 12), NAN)
        od[:, 0] = m[i]
        od[:, 1] = sg
        od[:, 2] = 2
        od[:, 3] = px[i]
        od[:, 4] = m[i] + 1
        od[:, 10] = INF
        r.append(od)
    return dict(od=merge(r), tf=1)


@scalp("N08")
def n08(D, p):
    """Price is more than 5 standard deviations below the VWAP: buy. Close back at the VWAP or after 4 hours."""

    def f(V):
        w, sd = V.vw(p["step"])
        z = (V.c - w) / np.maximum(sd, 1e-09)
        old = (V.e - 1) % p["step"] >= 45
        L = (z < -p["k"]) & old
        return (en(V, L & ~np.r_[False, L[:-1]]), V.c >= w)

    return two(D, p, f)


@scalp("N09")
def n09(D, p):
    """The last 5-minute return is more than 2 standard deviations below the mean of the last 40: buy, and close when that measure is back at zero. No new trade after a day's loss of 1%."""

    def f(V):

        def g():
            r = np.nan_to_num(np.log(np.abs(V.c) / np.abs(lag(V.c)))) * V.sg
            return (r - sma(r, int(p["w"]))) / np.maximum(stdev(r, int(p["w"])), 1e-12)

        z = V.m(("rz", p["w"]), g)
        return (en(V, z < -p["k"]), z >= p["x"])

    return two(D, p, f)


@scalp("N10")
def n10(D, p):
    """The RSI 14 crosses back above 30: buy. Close when it crosses above 60. No stop, no sells."""

    def f(V):
        r = V.rs(p["n"])
        return (en(V, cr(r, p["os"])), cr(r, p["x"]))

    return two(D, p, f)


@scalp("N11")
def n11(D, p):
    """Two red candles followed by a green one: buy. Target 2 times the risk."""

    def f(V):
        red = V.c < V.o
        L = V.c > V.o
        for j in range(1, p["n"] + 1):
            L = L & (lag(red.astype(float), j) > 0)
        if p["e"]:
            L = L & (V.c > V.ma(p["e"]))
        return en(V, L, sl=V.lo(p["n"] + 1))

    return two(D, p, f)


@scalp("N13")
def n13(D, p):
    """Price crosses above the EMA 50 and the MACD line crosses above zero at the same time: buy. Stop under the last low, target 2 times the risk, or close when both turn back."""

    def f(V):
        m = V.mac(12, 26, 9)[0]
        e = V.ma(p["e"])
        a = xup(V.c, e)
        b = cr(m, 0.0)
        L = (V.c > e) & (m > 0) & (since(a) < p["w"]) & (since(b) < p["w"])
        return (en(V, L & ~np.r_[False, L[:-1]], sl=V.lo(p["sw"])), (V.c < e) & (m < 0))

    return two(D, p, f)


@scalp("N14")
def n14(D, p):
    """The UT Bot (key 2, ATR 11) gives a buy signal; the first green linear regression candle that closes above its signal line 7: buy. Stop at that line, close at the first red candle."""

    def f(V):
        x, d = V.m(("ut", p["k"], p["a"]), lambda: utbot(V.c, V.at(p["a"]), p["k"]))
        lo, lc = V.m(("lrc", p["n"]), lambda: (lsma0(V.o, p["n"]), lsma0(V.c, p["n"])))
        s = V.m(("lrs", p["n"], p["s"]), lambda: sma(np.nan_to_num(lc, nan=float(V.c[0])), int(p["s"])))
        g = lc > lo
        q = since((d > 0) & (np.r_[0, d[:-1]] < 0))
        L = g & (lc > s) & (d > 0) & (q < p["w"])
        return (en(V, L & ~np.r_[False, L[:-1]], sl=np.fmin(s, V.l)), ~g)

    return two(D, p, f)


@scalp("W01")
def w01(D, p):
    """Candle opens below the EMA 5 of the lows, ADX above 30, fast stochastic %K crosses above %D while both are below 30: buy. Close when a candle opens above the EMA 5 of the highs or the stochastic crosses 70. Target 1%, stop 4%."""

    def f(V):
        el, eh = (V.m(("el", 5), lambda: ema(V.l, 5)), V.m(("eh", 5), lambda: ema(V.h, 5)))
        k, d = V.sto(p["n"], 1, 3)
        a = V.ad(14)[0]
        return (en(V, (V.o < el) & (a > p["adx"]) & (k < p["th"]) & (d < p["th"]) & xup(k, d)), (V.o >= eh) | cr(k, 70) | cr(d, 70))

    return two(D, p, f)


@scalp("W02")
def w02(D, p):
    """As 'Scalp', and the money flow index is below 30 and the CCI below -150: buy. Close when the CCI is above 150 and price is back over the EMA 5 band or the stochastic crosses 70. Target 1%."""

    def f(V):
        el, eh = (V.m(("el", 5), lambda: ema(V.l, 5)), V.m(("eh", 5), lambda: ema(V.h, 5)))
        k, d = V.sto(5, 1, 3)
        a = V.ad(14)[0]
        c = V.cc(20)
        return (
            en(V, (V.o < el) & (a > p["adx"]) & (V.mf(14) < p["mfi"]) & (k < 30) & (d < 30) & xup(k, d) & (c < -p["cci"])),
            ((V.o >= eh) | cr(k, 70) | cr(d, 70)) & (c > p["cci"]),
        )

    return two(D, p, f)


@scalp("W03")
def w03(D, p):
    """Band 40 / 2: the half width is above 0.7% of price, the candle falls more than 1.7%, closes near its low and below the lower band of the candle before: buy. Target 1.25%, stop 5%."""

    def f(V):
        mid, w = V.bb(40, 2.0)
        lo = lag(mid - w)
        c1 = lag(V.c)
        return en(
            V,
            (w > V.sg * V.c * p["bd"] / 1000)
            & (np.abs(V.c - c1) > V.sg * V.c * p["cd"] / 1000)
            & (V.c - V.l < w * p["tail"])
            & (V.c < lo)
            & (V.c <= c1),
        )

    return two(D, p, f)


@scalp("W04")
def w04(D, p):
    """5-minute close below the EMA 50 and 1.5% below the lower Bollinger band 20 / 2, volume not extreme: buy; close above the middle band. Target 1%, stop 5%."""

    def f(V):
        mid, w = V.bbt(20, 2.0)
        return (en(V, (V.c < V.ma(p["n"])) & (V.c < mid - w - p["k"] * V.sg * V.c) & (V.v < 20 * lag(V.vs(30)))), V.c > mid)

    return two(D, p, f)


@scalp("W05")
def w05(D, p):
    """1-minute close 2% below the lower Bollinger band 20 / 2: buy. Stop 1.5%, target 5%."""

    def f(V):
        mid, w = V.bb(p["n"], 2.0)
        return en(V, V.c <= mid - w - p["k"] * V.sg * V.c)

    return two(D, p, f)


@scalp("W06")
def w06(D, p):
    """5-minute: ADX above 30, price below the SMA 200, TEMA 9 below the middle Bollinger band and rising: buy. Target 1%."""

    def f(V):
        n = p["n"]

        def t():
            a = ema(V.c, n)
            b = ema0(a, n)
            return 3 * a - 3 * b + ema0(b, n)

        x = V.m(("tema", n), t)
        mid = V.sm(20)
        a = V.ad(14)[0]
        return (en(V, (a > p["adx"]) & (x < mid) & (x > lag(x)) & (V.sm(p["sm"]) > V.c)), (a > 70) & (x > mid) & (x < lag(x)))

    return two(D, p, f)


@scalp("W08")
def w08(D, p):
    """5-minute: MACD above zero and above its signal, upper Bollinger band 12 rising, RSI 7 above 70: buy; close when RSI 7 is above 80. Target 1%."""

    def f(V):
        a, b = V.mac()
        mid, w = V.bb(12, 2.0)
        u = mid + w
        r = V.rs(7)
        return (en(V, (a > 0) & (a > b) & (u > lag(u)) & (r > p["r"])), r > p["x"])

    return two(D, p, f)


@scalp("W09")
def w09(D, p):
    """5-minute: EMA 20 crosses above EMA 50 and the Heikin Ashi candle is green above the EMA 20: buy. Target 1% after an hour, stop 10%."""

    def f(V):
        o, h, l, c = V.ha()
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        return (en(V, xup(a, b) & (c > a) & (o < c)), xup(b, V.ma(100)) & (c < a) & (o > c))

    return two(D, p, f)


def fisher(r, n=1):
    x = np.clip(0.1 * (r - 50), -20, 20)
    return (np.exp(2 * x) - 1) / (np.exp(2 * x) + 1)


@scalp("W10")
def w10(D, p):
    """5-minute: RSI below 30, slow stochastic below 20, close under the lower Bollinger band and a hammer candle: buy; close when the parabolic SAR is above price and RSI is high again. Target 1% after an hour, stop 10%."""

    def f(V):
        mid, w = V.bbt(20, 2.0)
        s = V.m(("sar",), lambda: sar(V.h, V.l, 0.02, 0.2))
        r = V.rs(14)
        return (en(V, (r < p["r"]) & (V.sto(5, 3, 3)[0] < p["k"]) & (V.c < mid - w) & V.pin(p["wick"])), (s[1] < 0) & (fisher(r) > 0.3))

    return two(D, p, f)


@scalp("W14")
def w14(D, p):
    """A 1-minute move larger than 3 standard deviations of the last 60 minutes: trade against it and hold 30 minutes. No stop is taught."""

    def f(V):
        n = p["n"]
        r = V.m(("ret",), lambda: np.r_[0.0, np.diff(np.log(np.abs(V.c)))] * V.sg)
        s = V.m(("rsd", n), lambda: stdev(r, n))
        return en(V, r < -p["k"] * s)

    return two(D, p, f)


@scalp("W15")
def w15(D, p):
    """Price falls by more than 4 standard deviations within 2 hours: buy, sell exactly 2 hours later whatever happens."""

    def f(V):
        b = p["h"] // V.tf
        n = 1440 // V.tf
        r = V.m(("ret",), lambda: np.r_[0.0, np.diff(np.log(np.abs(V.c)))] * V.sg)
        s = V.m(("rsd", n), lambda: stdev(r, n))
        x = rsum(r, b)
        return en(V, fresh(x < -p["k"] * s * b**0.5, b))

    return two(D, p, f)


@scalp("W16")
def w16(D, p):
    """After a red 15-minute candle buy, after a green one sell, close 15 minutes later. The effect is larger after candles pushed by market orders (buy minus sell volume)."""

    def f(V):
        dl, dv = V.D.flow(V.tf)
        q = V.sg * dl[: V.n] / np.maximum(dv[: V.n], 1e-09)
        return en(V, (V.c < V.o) & (V.o - V.c >= p["z"] * V.at(14)) & (q <= -p["fl"] if p["fl"] > 0 else True))

    return two(D, p, f)


@lists
def pp_score(o, h, l, c, a, L, gate_):
    n = len(c)
    out = np.zeros(n)
    for i in range(L + 3, n):
        j = i - 2
        if not a[i] > 0:
            continue
        lo = l[j - L]
        for k in range(j - L, j):
            lo = min(lo, l[k])
        if l[j] >= lo or l[j + 1] < l[j] or l[i] < l[j]:
            continue
        ex = (lo - l[j]) / a[i]
        if ex < gate_ or c[i] <= o[i]:
            continue
        r = max(h[j] - l[j], 1e-09)
        r1 = max(h[j + 1] - l[j + 1], 1e-09)
        r2 = max(h[i] - l[i], 1e-09)
        s1 = min(ex / 0.5, 1.0)
        s2 = 0.6 * (min(o[j], c[j]) - l[j]) / r + 0.4 * (c[j + 1] - l[j + 1]) / r1
        s3 = min(max((c[j] - l[j]) / r, 0.0), 1.0) if c[j] <= o[j] else 1.0
        s4 = 0.5 * min((c[i] - o[i]) / a[i], 1.0) + 0.5 * min((c[i] - l[j]) / (2 * a[i]), 1.0)
        s5 = (c[i] - o[i]) / r2
        out[i] = s1 + s2 + s3 + s4 + s5
    return out


@scalp("W17")
def w17(D, p):
    """A fresh low that is rejected: five scores (reach beyond the last lows, rejection wick, failed candle, size and cleanness of the confirming green candle) must add up; buy at the close of the confirming candle. Stop and target 250 points each, an opposite signal closes, Asian hours, no weekends. The author does not publish the weights: equal weights are used."""
    ex = {}

    def f(V):

        L = V.m(("pp", p["L"], p["ga"]), lambda: pp_score(V.o, V.h, V.l, V.c, V.at(14), p["L"], p["ga"])) >= p["th"]
        ex[V.sg] = L
        return en(V, L, sl=V.c - p["pts"], tp1=V.c + p["pts"])

    d = two(D, p, f)
    d["xl"], d["xs"] = (ex[-1], ex[1])
    return d


@scalp("W20")
def w20(D, p):
    """Points for a break in the direction of the EMA 8 / 21 / 34 ribbon, a MACD 8 / 21 / 5 surge with RSI and MFI above 55 and high volume, a Bollinger squeeze release and a small pullback; 55 points and price 0.15% beyond the EMA 55: trade. Stop about 1 to 2 ATR, target about 1.8 times that, close when the MACD histogram or the ribbon turns."""

    def f(V):
        a, b, c3 = (V.ma(8), V.ma(21), V.ma(34))
        m, s = V.mac(8, 21, 5)
        h = ema0(m - s, 5)
        base = 1.15 * sma0(np.abs(h), 34)
        at = V.at(21)
        q = at / np.abs(V.c)
        vi = V.v > 1.15 * V.vs(34)
        rib = (a > b) & (b > c3) & (b > lag(b, 8))
        brk = V.c > lag(V.hi(p["brk"]))
        mid, w = V.bb(20, 1.5)
        kw = 1.8 * at
        sq = w < kw
        rel = ~sq & np.r_[False, sq[:-1]]
        S = (
            30.0 * (rib & brk)
            + 30.0 * ((h > base) & (m > s) & (V.rs(21) > 55) & (V.mf(21) > 55) & vi)
            + 25.0 * (rel & (V.c > mid) & (h > 0))
            + 15.0 * (rib & (V.l <= a) & (V.c > a) & (h > 0) & vi)
            + np.where(vi, 5.0, -5.0)
        )
        cyc = V.c - V.ma(55)
        al = cyc > 0.0015 * np.abs(V.c)
        S = S + np.where(al, 5.0, -5.0)
        k = np.where(q < 0.008, 1.05, np.where(q < 0.016, 1.55, 2.1))
        return (en(V, (S >= p["th"]) & al, sl=V.c - k * at), (h < 0) | (a < b))

    return two(D, p, f)


@scalp("W21")
def w21(D, p):
    """RSI 14 crosses above 40 or EMA 9 crosses above EMA 21: buy (mirror for sells). Close at the first red candle, a trailing stop of 0.2% after 0.4% profit, stop 1.5%, target 0.5%."""

    def f(V):
        r = V.rs(14)
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        x = cr(100 - r, 100 - (100 - p["r"])) | xdn(a, b)
        return (en(V, cr(r, p["r"]) | xup(a, b)), x | (V.c < V.o) if p["xr"] else x)

    return two(D, p, f)


@lists
def harsi(o, h, l, c, sm):
    n = len(c)
    a = np.zeros(n)
    b = np.zeros(n)
    for i in range(n):
        b[i] = (o[i] + h[i] + l[i] + c[i]) / 4
        a[i] = (o[i] + c[i]) / 2 if i == 0 else (a[i - 1] * sm + b[i - 1]) / (sm + 1)
    return (a, b)


@scalp("Y01")
def y01(D, p):
    """Price above the EMA 200, the Heikin Ashi RSI oscillator falls back to the zero line and prints its next green candle: buy. Stop below the last swing low, target 2 times the risk."""

    def f(V):

        def g():
            n = p["n"]
            c = rsi(V.c, n) - 50
            hi, lo = (rsi(V.h, n) - 50, rsi(V.l, n) - 50)
            a, b = (np.maximum(hi, lo), np.minimum(hi, lo))
            o = lag(c)
            return harsi(np.nan_to_num(o), np.nan_to_num(a), np.nan_to_num(b), np.nan_to_num(c), float(p["sm"]))

        ho, hc = V.m(("harsi", p["n"], p["sm"]), g)
        red = hc < ho
        was = np.r_[False, (red & (np.minimum(ho, hc) <= 0))[:-1]]
        return en(V, (V.c > V.ma(p["e"])) & (hc > ho) & was, sl=V.low(p["sw"] * 2))

    return two(D, p, f)


@scalp("Y02")
def y02(D, p):
    """EMA 50 above EMA 200, EMA 5 crosses above EMA 21, then %B above 0.75, Awesome Oscillator above zero and ADX above 15: buy. Stop 2 ATR, target 2 times the risk."""

    def f(V):
        mid, w = V.bb(20, 2.0)
        pb = (V.c - (mid - w)) / np.maximum(2 * w, 1e-09)
        md = (V.h + V.l) / 2
        ao = V.m(("ao",), lambda: sma(md, 5) - sma(md, 34))
        x = since(xup(V.ma(5), V.ma(21))) < p["w"]
        L = x & (V.ma(5) > V.ma(21)) & (V.ma(50) > V.ma(200)) & (pb > p["pb"]) & (ao > 0) & (V.ad(14)[0] > p["adx"])
        return en(V, fresh(L, p["w"]), sl=V.c - p["am"] * V.at(14))

    return two(D, p, f)


@scalp("Y05")
def y05(D, p):
    """Price above the VWAP and EMA 9 above EMA 21, both rising; price dips to the EMA and a green candle closes back above it: buy. Stop below the pullback, target 1.5 times the risk."""

    def f(V):
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        L = (a > b) & (b > lag(b, 3)) & (V.l <= a) & (V.c > a) & (V.c > V.o) & (V.o - V.c < 0)
        if p["vw"]:
            L = L & (V.c > V.vw()[0]) & (V.l > V.vw()[0])
        return en(V, L, sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y07")
def y07(D, p):
    """Supertrend green and price above the EMA 200: buy. Stop 0.5%, target 3%."""

    def f(V):
        d = V.sup(p["n"], p["k"])[1]
        L = (d > 0) & (V.c > V.ma(p["e"]))
        return en(V, L & ~np.r_[False, L[:-1]])

    return two(D, p, f)


@scalp("Y10")
def y10(D, p):
    """Supertrend 10 / 3 green on the 15-minute and the 4-hour chart, ADX above 30, price above the 4-hour EMA 200: buy. Stop 2.5 ATR, target 3.2 ATR."""

    def f(V):
        L = (V.sup(10, 3.0)[1] > 0) & (V.ad(14)[0] > p["adx"])
        if p["htf"]:
            H = V.hi_tf(240)
            L = L & (V.up(H.sup(10, 3.0)[1].astype(float), 240) > 0) & (V.c > V.up(H.ma(200), 240))
        return en(V, L, sl=V.c - p["a"] * V.at(14))

    return two(D, p, f)


@scalp("Y11")
def y11(D, p):
    """The EMA 20 rises steeply, at least four candles in a row stay clear of it, price dips to it and a strong green candle closes above: buy at the next open. Stop below the swing low, target the last high."""

    def f(V):
        e = V.ma(p["n"])
        a = V.at(14)
        clear = V.l > e
        run = rsum(clear, p["k"]) >= p["k"]
        was = rsum(np.r_[False, run[:-1]], 4) > 0
        touch = rsum(V.l <= e, 3) > 0
        r = np.maximum(V.h - V.l, 1e-09)
        return en(
            V,
            (e - lag(e, 5) > p["sl"] * a) & was & touch & (V.c > e) & (V.c > V.o) & ((V.c - V.o) / r >= p["b"]),
            sl=V.low(4) - 0.1 * a,
            tp1=V.hi(p["k"] + 15),
        )

    return two(D, p, f)


@scalp("Y12")
def y12(D, p):
    """UT Bot (key 4, ATR 300) gives a buy signal while price is above the EMA 200: buy. Stop under the last wick, target 1.5 times the risk."""

    def f(V):
        d = V.m(("ut", p["k"], p["n"]), lambda: utbot(V.c, V.at(p["n"]), p["k"]))[1]
        return en(V, (d > 0) & (lag(d.astype(float)) <= 0) & (V.c > V.ma(200)), sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y13")
def y13(D, p):
    """EMA 50 above EMA 200 on the 5-minute chart; the 1-minute MACD histogram makes a larger down-tick than usual: buy at once. Target 0.5%, stop 0.4%, about five trades a day."""

    def f(V):
        a, b = V.mac()
        h = a - b
        H = V.hi_tf(max(p["htf"], V.tf))
        up = V.up(H.ma(50) - H.ma(200), H.tf)
        s = V.m(("mhs",), lambda: stdev(np.nan_to_num(h), 60))
        L = (up > 0) & (h < -p["x"] * s) & (h < lag(h))
        return en(V, fresh(L, 5))

    return two(D, p, f)


@lists
def chand(h, l, c, a, k):
    n = len(c)
    d = np.ones(n, np.int8)
    ls = ss = 0.0
    for i in range(1, n):
        q = k * a[i] if a[i] == a[i] else 0.0
        x = c[i] - q
        y = c[i] + q
        if i == 1:
            ls, ss = (x, y)
            continue
        nl = max(x, ls) if c[i - 1] > ls else x
        ns = min(y, ss) if c[i - 1] < ss else y
        d[i] = 1 if c[i] > ss else -1 if c[i] < ls else d[i - 1]
        ls, ss = (nl, ns)
    return d


@scalp("Y14")
def y14(D, p):
    """Chandelier Exit gives a buy on the same candle on which RSI 24 crosses above its 150-candle average, price above the SMA 200: buy. Stop below the last low, let it run (2 times the risk used)."""

    def f(V):
        d = V.m(("ce", p["k"]), lambda: chand(V.h, V.l, V.c, V.at(1), p["k"]))
        b = (d > 0) & (np.r_[0, d[:-1]] < 0)
        r = V.rs(24)
        x = xup(r, V.m(("r24m",), lambda: sma0(r, 150)))
        return en(V, (since(b) < p["w"]) & (since(x) < p["w"]) & (b | x) & (V.c > V.sm(p["e"])), sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y16")
def y16(D, p):
    """Price above the SMA 200, the MACD line crosses above its signal and the Heikin Ashi candle turns green: buy. Stop 0.1%, target 0.25%."""

    def f(V):
        a, b = V.mac()
        o, h, l, c = V.ha()
        g = c > o
        t = g & ~np.r_[False, g[:-1]]
        x = xup(a, b)
        return en(V, (V.c > V.sm(p["e"])) & (since(x) < p["w"]) & (since(t) < p["w"]) & (t | x) & g)

    return two(D, p, f)


def smma(x, n):
    return rma(x, int(n))


@scalp("Y20")
def y20(D, p):
    """Close above the blue jaw line while the green lips cross above the red teeth: buy; close when price falls below the lips."""

    def f(V):
        md = (V.h + V.l) / 2
        k = p["k"]
        j = lag(V.m(("al", 13 * k), lambda: smma(md, 13 * k)), 8)
        t = lag(V.m(("al", 8 * k), lambda: smma(md, 8 * k)), 5)
        g = lag(V.m(("al", 5 * k), lambda: smma(md, 5 * k)), 3)
        L = (V.c > j) & (g > t)
        return (en(V, L & ~np.r_[False, L[:-1]]), V.c < g)

    return two(D, p, f)


@scalp("Y21")
def y21(D, p):
    """A strong candle closes through EMA 9 and EMA 20; price drifts back to them on falling volume and a green candle closes above again: buy. Stop below the retest, close on the opposite cross (2 times the risk used)."""

    def f(V):
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        t = np.maximum(a, b)
        s = (V.c > t) & (V.o < np.minimum(a, b)) & (V.c - V.o > p["z"] * V.at(14))
        q = since(s)
        L = (q >= 1) & (q <= p["w"]) & (V.l <= t) & (V.c > t) & (V.c > V.o) & (V.v < V.vs(20))
        return (en(V, fresh(L, p["w"]), sl=V.low(3) - 0.1 * V.at(14)), xdn(a, b))

    return two(D, p, f)


@scalp("Y22")
def y22(D, p):
    """EMA 9 crosses above EMA 30, the candle at the cross is a strong green one that closes near the averages and breaks the last swing high: buy the next candle. Stop at the candle before, target 2 times the risk, close when price is back below the EMA 30."""

    def f(V):
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        r = np.maximum(V.h - V.l, 1e-09)
        L = (since(xup(a, b)) < 2) & (V.c > V.o) & ((V.c - V.o) / r > p["bd"]) & (V.c - b < p["near"] * V.at(14)) & (V.c > lag(V.hi(5)))
        return (en(V, fresh(L, 3), sl=np.minimum(V.l, lag(V.l))), V.c < b)

    return two(D, p, f)


@scalp("Y24")
def y24(D, p):
    """The 5 average crosses above the 8 and the 13 while the three are close together, after a small pullback: buy. Stop and trailing 0.5%, target 0.5% to 1%; stop when the day's goal is reached."""

    def f(V):
        a, b, c = (V.sm(5), V.sm(8), V.sm(13))
        L = (
            (a > b)
            & (a > c)
            & (since(xup(a, b)) < p["w"])
            & (lag(np.maximum.reduce([a, b, c]) - np.minimum.reduce([a, b, c]), 2) < p["conv"] * V.at(14))
            & (V.c > V.o)
        )
        return en(V, L & ~np.r_[False, L[:-1]])

    return two(D, p, f)


def strsi(V, n=14, m=14, k=3, d=3):

    def f():
        r = np.nan_to_num(rsi(V.c, n), nan=50.0)
        a, b = (highest(r, m), lowest(r, m))
        x = np.where(a > b, 100 * (r - b) / np.maximum(a - b, 1e-09), 50.0)
        q = sma(x, k)
        return (np.nan_to_num(q, nan=50.0), np.nan_to_num(sma(np.nan_to_num(q, nan=50.0), d), nan=50.0))

    return V.m(("srsi", n, m, k, d), f)


@scalp("Y25")
def y25(D, p):
    """Price above the EMA 200, the Supertrends (10 / 1, 11 / 2, 12 / 3) are green and the stochastic RSI turns up out of the oversold zone: buy. Stop at the Supertrend, target 1.5 times the risk."""

    def f(V):
        s = [V.sup(10, 1.0), V.sup(11, 2.0), V.sup(12, 3.0)]
        g = sum(((x[1] > 0).astype(int) for x in s))
        k, d = strsi(V)
        L = (V.c > V.ma(p["e"])) & (g >= p["need"]) & cr(k, p["os"])
        st = np.where(s[1][1] > 0, s[1][0], np.where(s[2][1] > 0, s[2][0], V.low(10)))
        return en(V, L, sl=np.minimum(st, V.c - 0.5 * V.at(14)))

    return two(D, p, f)


@scalp("Y26")
def y26(D, p):
    """RSI 14 closes below 30: buy and hold until it is above 70, then turn to a sell. No stop is taught (the speaker adds to losing trades; that part is not used)."""

    def f(V):
        r = V.rs(p["n"])
        return (en(V, (r <= p["os"]) & (lag(r) > p["os"])), r >= 100 - p["os"])

    return two(D, p, f)


@scalp("Y27")
def y27(D, p):
    """Both slow Supertrends are up: buy when price reaches the lower Bollinger band 20 / 2, close at the middle band."""

    def f(V):
        mid, w = V.bb(20, 2.0)
        L = (V.sup(10, p["a"])[1] > 0) & (V.sup(10, p["b"])[1] > 0) & (V.c <= mid - w + p["near"] * w)
        return en(V, L & ~np.r_[False, L[:-1]], tp1=mid)

    return two(D, p, f)


@scalp("Y28")
def y28(D, p):
    """EMA 50 above EMA 200 and every light of the Trend Meter turns green (MACD 8 / 21 / 5, RSI 13 and RSI 5 above 50, EMA 5 over 11 and 13 over 36): buy. Stop at the last low, target 2 times the risk."""

    def f(V):
        a, b = V.mac(8, 21, 5)
        g = (a > b) & (V.rs(13) > 50) & (V.rs(5) > 50) & (V.ma(5) > V.ma(11)) & ((V.ma(13) > V.ma(36)) | (p["dot"] == 0))
        L = g & (V.ma(50) > V.ma(200))
        return en(V, L & ~np.r_[False, g[:-1]], sl=V.low(p["sw"]))

    return two(D, p, f)


@lists
def chandn(h, l, c, a, n, k):
    m = len(c)
    d = np.ones(m, np.int8)
    H, L = (highest(c, n), lowest(c, n))
    ls = ss = 0.0
    for i in range(1, m):
        q = k * a[i] if a[i] == a[i] else 0.0
        x = H[i] - q
        y = L[i] + q
        if i == 1:
            ls, ss = (x, y)
            continue
        nl = max(x, ls) if c[i - 1] > ls else x
        ns = min(y, ss) if c[i - 1] < ss else y
        d[i] = 1 if c[i] > ss else -1 if c[i] < ls else d[i - 1]
        ls, ss = (nl, ns)
    return d


@scalp("Y32")
def y32(D, p):
    """Chandelier Exit gives a buy, RSI 25 is above RSI 100 and the Heikin Ashi candle is green: buy. Stop at the swing low, target 2 times the risk; the better form adds the EMA 200 and ADX above 20."""

    def f(V):
        d = V.m(("ce2", p["k"]), lambda: chandn(V.h, V.l, V.c, V.at(21), 21, p["k"]))
        b = (d > 0) & (np.r_[0, d[:-1]] < 0)
        o, h, l, c = V.ha()
        L = b & (V.rs(p["a"]) > V.rs(p["b"])) & (c > o)
        if p["e"]:
            L = L & (V.c > V.ma(200)) & (V.ad(14)[0] > 20)
        return en(V, L, sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y33")
def y33(D, p):
    """In a rising market draw the last swing from its low to its high; a dip to 50% that holds is bought. Stop some hundred points below, target the high of the swing and beyond."""

    def f(V):
        q = V.piv(p["L"])
        hi, hii, lo, loi = (q[0], q[1], q[4], q[5])
        leg = hi - lo
        ok = (hii > loi) & (leg > 3 * V.at(14)) & (hi > q[2])
        lv = hi - p["lev"] * leg
        L = ok & (V.l <= lv) & (V.c > lv) & (V.c > V.o)
        if p["e"]:
            L = L & (V.c > V.ma(200))
        return en(V, fresh(L, 5), sl=hi - p["st"] * leg, tp1=hi)

    return two(D, p, f)


@lists
def ppst(h, l, c, a, prd, k):
    """Pivot Point Supertrend: a Supertrend around the running centre of the swing points."""
    n = len(c)
    d = np.zeros(n, np.int8)
    ln = np.full(n, NAN)
    ce = NAN
    up = dn = NAN
    t = 1
    for i in range(2 * prd, n):
        j = i - prd
        ph = True
        pl = True
        for q in range(j - prd, j + prd + 1):
            if h[q] > h[j]:
                ph = False
            if l[q] < l[j]:
                pl = False
        z = h[j] if ph else l[j] if pl else NAN
        if z == z:
            ce = z if ce != ce else (ce * 2 + z) / 3
        if ce != ce or a[i] != a[i]:
            continue
        u, w = (ce - k * a[i], ce + k * a[i])
        if up != up:
            up, dn = (u, w)
        else:
            pu, pd = (up, dn)
            up = max(u, pu) if c[i - 1] > pu else u
            dn = min(w, pd) if c[i - 1] < pd else w
            if c[i] > pd:
                t = 1
            elif c[i] < pu:
                t = -1
        d[i] = t
        ln[i] = up if t > 0 else dn
    return (d, ln)


@scalp("Y35")
def y35(D, p):
    """Pivot Point Supertrend gives a buy, price above EMA 20 and EMA 50, EMA 20 above EMA 50: buy. Stop at the slow average, close when the Supertrend turns."""

    def f(V):
        d, ln = V.m(("pps", p["f"]), lambda: ppst(V.h, V.l, V.c, V.at(10), 2, p["f"]))
        a, b = (V.ma(p["a"]), V.ma(p["b"]))
        g = (d > 0) & (V.c > a) & (V.c > b) & (a > b) & (V.v >= p["v"] * V.vs(20))
        return (en(V, g & (since((d > 0) & (np.r_[0, d[:-1]] < 0)) < 3) & ~np.r_[False, g[:-1]], sl=np.minimum(b, V.c - 0.3 * V.at(14))), d < 0)

    return two(D, p, f)


@scalp("Y37")
def y37(D, p):
    """Price above the EMA 100; a candle dips below the lower Bollinger band 20 / 2.5 and closes back inside while the stochastic 5-3-3 turns up below 20: buy. Stop below that candle, target the middle band."""

    def f(V):
        mid, w = V.bb(20, p["k"])
        lo = mid - w
        k, d = V.sto(5, 3, 3)
        L = (V.c > V.ma(p["e"])) & ((V.l < lo) | (lag(V.l) < lag(lo))) & (V.c > lo) & xup(k, d) & (np.minimum(k, lag(k)) < p["os"])
        return (en(V, L, sl=np.minimum(V.l, lag(V.l)), tp1=mid), V.c < V.ma(p["e"]))

    return two(D, p, f)


@scalp("Y38")
def y38(D, p):
    """EMA 20 above 50 above 100, price dips below the 20 or the 50 and a Williams fractal marks the low: buy. Stop below the next slower average, target 2 times the risk."""

    def f(V):
        q = V.piv(2)
        new = (np.arange(V.n) - q[5] == 2) & (q[5] >= 0)
        a, b, c = (V.ma(p["a"]), V.ma(p["b"]), V.ma(p["c"]))
        L = new & (a > b) & (b > c) & (q[4] < lag(a, 2)) & (V.c > c)
        s = np.where(q[4] > b, b, c) if p["st"] else q[4]
        return en(V, L, sl=np.minimum(s, q[4] if not p["st"] else s))

    return two(D, p, f)


@scalp("Y39")
def y39(D, p):
    """Price above the day's VWAP, EMA 9 above EMA 21 and both rising, RSI crosses above 55 but is under 70: buy. Stop at the EMA 21, half off at 1.5 times the risk, the rest until a close below the EMA 21."""

    def f(V):
        w = V.vw()[0]
        a, b = (V.ma(9), V.ma(21))
        r = V.rs(14)
        L = cr(r, p["lv"]) & (r < 70) & (a > b) & (a > lag(a, p["sl"])) & (b > lag(b, p["sl"])) & (V.c > w) & (V.c > b)
        return (en(V, L, sl=b), (V.c < b) | (r >= 70) & (p["q"] == 1))

    return two(D, p, f)


def carry(flag, x):
    """Value of x at the last candle where flag was true."""
    i = np.arange(len(flag))
    j = np.maximum.accumulate(np.where(flag, i, -1))
    return np.where(j >= 0, np.asarray(x, float)[np.maximum(j, 0)], NAN)


@scalp("Y40")
def y40(D, p):
    """Price above the EMA of the last 24 hours (288 candles of 5 minutes) and the Supertrend turns green; buy when a later candle closes above the high of the signal candle. Close when the Supertrend turns red."""

    def f(V):
        e = V.ma(1440 // p["tf"])
        s, d = V.sup(p["n"], p["k"])
        fl = (d > 0) & (np.r_[0, d[:-1]] < 0)
        q = since(fl)
        L = (d > 0) & (V.c > e) & (q >= 1) & (q <= p["w"]) & (V.c > carry(fl, V.h))
        return (en(V, fresh(L, p["w"]), sl=s), d < 0)

    return two(D, p, f)


@scalp("Y43")
def y43(D, p):
    """A candle closes above the EMA 21; within the next 3 candles a red one closes that still holds above it: buy when its high breaks. Stop below that candle, target 1.5 times the risk, the rest until a close below the EMA 21."""

    def f(V):
        e = V.ma(p["e"])
        q = since(xup(V.c, e))
        red = V.c < V.o
        L = red & (q >= 1) & (q <= p["w"]) & (V.c > e)
        L = L & ~(lag(L.astype(float)) > 0)
        return V.orders(L, sl=V.l, typ=1, px=V.h, bars=p["b"], dead=V.l)

    return two(D, p, f)


@scalp("Y44")
def y44(D, p):
    """Between 7 and 10 pm a candle goes below the lower Bollinger band 20 / 2 and the next one closes green back inside: buy. Stop at the low, target the other band."""

    def f(V):
        mid, w = V.bb(20, p["k"])
        lo = mid - w
        m = (V.e + 330) % 1440
        t = (m > 1140) & (m <= 1320) if p["win"] == 1 else (m > 1020) & (m <= 1380) if p["win"] == 2 else np.ones(V.n, bool)
        return en(V, t & (lag(V.l) < lag(lo)) & (V.c > lo) & (V.c > V.o), sl=np.minimum(V.l, lag(V.l)), tp1=mid + w)

    return two(D, p, f)


@scalp("Y45")
def y45(D, p):
    """Price above the EMA 45 on the 1-hour and the 15-minute chart; buy when a 5-minute candle closes above its EMA 45. Stop at the last 5-minute low, target 1.2 times the risk."""

    def f(V):
        g = np.ones(V.n, bool)
        for t in (p["a"], p["b"]):
            if t <= p["tf"]:
                continue
            W = V.hi_tf(t)
            g &= V.up(W.c, t) > V.up(W.ma(p["n"]), t)
        return en(V, g & xup(V.c, V.ma(p["n"])), sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y46")
def y46(D, p):
    """Price above the day's VWAP and a gap up is left between candle 1 and candle 3: buy order in the middle of the gap. Stop below the last low, target the last high."""

    def f(V):
        a = lag(V.h, 2)
        gap = V.l - a
        L = (gap > p["g"] * V.at(14)) & (V.c > V.vw()[0])
        return V.orders(L, sl=V.low(p["sw"]), typ=2, px=V.l - p["at"] * gap, bars=p["w"], tp1=V.hi(20))

    return two(D, p, f)


@scalp("Y47")
def y47(D, p):
    """Supertrend green and price above the EMA 50; price dips to the EMA 50 and closes green above it: buy. Stop at the last low, target the last high."""

    def f(V):
        e = V.ma(p["e"])
        L = (V.sup(10, p["k"])[1] > 0) & (V.l <= e + 0.1 * V.at(14)) & (V.c > e) & (V.c > V.o)
        return en(V, L, sl=V.low(p["sw"]), tp1=V.hi(20))

    return two(D, p, f)


@scalp("Y48")
def y48(D, p):
    """Price above the SMA 100, the Heikin Ashi candle of the 30-minute chart is green and the MACD crosses up: buy. Stop about 0.18%, target about 0.4%."""

    def f(V):
        t = p["tf"] * p["x"]
        o, h, l, c = V.hi_tf(t).ha()
        g = V.up((c > o).astype(float), t) > 0
        a, b = V.mac()
        return en(V, (V.c > V.sm(p["n"])) & g & xup(a, b))

    return two(D, p, f)


@lists
def drives(c, ph, pl, pli, w):
    """Three falling swing lows, then a close above the last swing high within w candles of the third: +1, stop = the last low."""
    n = len(c)
    L = np.zeros(n, np.int8)
    st = np.full(n, NAN)
    a = b = d = NAN
    last = -1
    t = -(10**9)
    ok = False
    for i in range(1, n):
        if pli[i] != last and pli[i] >= 0:
            last = pli[i]
            a, b, d = (b, d, pl[i])
            if a == a and d < b and (b < a):
                ok = True
                t = i
            elif not d < b:
                ok = False
        if ok and i - t <= w and (ph[i] == ph[i]) and (c[i] > ph[i]):
            L[i] = 1
            st[i] = d
            ok = False
    return (L, st)


@scalp("Y50")
def y50(D, p):
    """Price makes three lower lows, each a false break; then a candle closes above the last swing high: buy. Stop at the lowest low, target 1 to 1.6 times the risk."""

    def f(V):
        q = V.piv(p["L"])
        L, st = drives(V.c, q[0], q[4], q[5], p["w"])
        return en(V, L > 0, sl=st)

    return two(D, p, f)


@scalp("Y52")
def y52(D, p):
    """On the 5-minute chart the Heikin Ashi RSI candles are red inside the oversold zone and the first green one appears: buy. Stop at the last low, half off at 1 and half at 2 times the risk."""

    def f(V):

        def g():
            n = p["n"]
            c = rsi(V.c, n) - 50
            hi, lo = (rsi(V.h, n) - 50, rsi(V.l, n) - 50)
            a, b = (np.maximum(hi, lo), np.minimum(hi, lo))
            return harsi(np.nan_to_num(lag(c)), np.nan_to_num(a), np.nan_to_num(b), np.nan_to_num(c), float(p["sm"]))

        ho, hc = V.m(("harsi", p["n"], p["sm"]), g)
        red = hc < ho
        was = np.r_[False, (red & (np.minimum(ho, hc) <= -p["os"]))[:-1]]
        return en(V, (hc > ho) & was, sl=V.low(p["sw"]))

    return two(D, p, f)


def sabs(V):
    return np.abs(V.c)


def wma(x, n):
    """Weighted average: the last value n times, the one before n - 1 times and so on."""
    out, s = np.full(len(x), NAN), 0.0
    w = sliding_window_view(x, n)
    for j in range(n):
        s = s + w[:, n - 1 - j] * (n - j)
    out[n - 1 :] = s / (n * (n + 1) / 2)
    return out


@scalp("Y53")
def y53(D, p):
    """SSL channel green, price above the moving average 100 and above the smoothed (Hama) candles: buy. Stop just below the average, half off at 1 time the risk, the rest when a candle closes back at the Hama candles."""

    def f(V):
        a, b = (sma(V.h, p["n"]), sma(V.l, p["n"]))
        x = np.where(V.c > a, 1.0, np.where(V.c < b, -1.0, NAN))
        d = carry(x == x, x)
        top = np.maximum(ema(np.nan_to_num(lag((V.o + V.c) / 2), nan=V.c[0]), 25), wma((V.o + V.h + V.l + V.c) / 4, 20))
        m = V.ma(p["m"])
        g = (d > 0) & (V.c > m) & (V.c > top) & (m > lag(m))
        return (en(V, g & ~np.r_[False, g[:-1]], sl=m - 0.001 * sabs(V)), V.c <= top)

    return two(D, p, f)


@scalp("Y54")
def y54(D, p):
    """RSI 7 is oversold and price comes back inside the lower Bollinger band 50 / 2, with the direction filter on its side: buy. Stop at the low of the last two candles, target 2 times the risk or the middle band."""

    def f(V):
        mid, w = V.bb(p["n"], 2.0)
        lo = mid - w
        r = V.rs(p["r"])
        a, pl, mi_ = V.ad(14)
        L = (lag(V.c) < lag(lo)) & (V.c > lo) & (np.fmin(r, lag(r)) < p["os"])
        if p["di"]:
            L = L & (mi_ < lag(mi_))
        return en(V, L, sl=np.minimum(V.l, lag(V.l)), tp1=mid)

    return two(D, p, f)


@scalp("Y55")
def y55(D, p):
    """Price above the smoothed SMA 100, the first parabolic SAR dot below price and a green MACD histogram: buy. Stop at the swing low, close at the first dot above price."""

    def f(V):
        m = sma(np.nan_to_num(V.sm(p["m"]), nan=V.c[0]), 10)
        s, d = V.m(("sar", p["a"]), lambda: sar(V.h, V.l, p["a"], 10 * p["a"]))
        a, b = V.mac(5, 8, 9)
        L = (d > 0) & (np.r_[0, d[:-1]] < 0) & (V.c > m) & (a > b)
        return (en(V, L, sl=V.low(p["sw"])), d < 0)

    return two(D, p, f)


@scalp("Y56")
def y56(D, p):
    """RSI 20 above RSI 100 and the Supertrend green; the RSI 20 crosses above its 14-candle average: buy. Stop just below the Supertrend, target 2 times the risk."""

    def f(V):
        r, q = (V.rs(p["a"]), V.rs(p["b"]))
        g = sma(np.nan_to_num(r, nan=50.0), p["s"])
        s, d = V.sup(10, p["k"])
        return en(V, (d > 0) & (r > q) & xup(r, g), sl=s)

    return two(D, p, f)


@scalp("Y57")
def y57(D, p):
    """The Bollinger band is at its narrowest, then a candle closes above the upper band and above the last high with the RSI over 50: buy. Stop at the last low, target 2 times the risk."""

    def f(V):
        mid, w = V.bb(p["n"], 2.0)
        z = np.nan_to_num(w, nan=1000000000.0)
        sq = since(z <= lowest(z, p["q"]) * 1.05)
        L = (sq >= 1) & (sq <= p["w"]) & (V.c > mid + w) & (V.rs(14) > 50) & (V.c > lag(V.hi(p["x"])))
        return en(V, fresh(L, 5), sl=V.low(10))

    return two(D, p, f)


@scalp("Y58")
def y58(D, p):
    """EMA 50 above EMA 100, the stochastic rises back above 20 and price is close to the EMA 50: buy. Stop at the last swing low, target 2 times the risk."""

    def f(V):
        k, d = V.sto(p["n"], 3, 3)
        e = V.ma(p["a"])
        return en(V, (e > V.ma(p["b"])) & cr(k, 20) & (np.abs(V.c - e) < p["nr"] * V.at(14)), sl=V.low(p["sw"]))

    return two(D, p, f)


@scalp("Y59")
def y59(D, p):
    """Supertrend turns green, the slow MACD 34 / 52 / 21 histogram is above zero and ADX is over 25: buy. Stop at the ATR band, target 1.5 times the risk."""

    def f(V):
        s, d = V.sup(10, p["k"])
        a, b = V.mac(34, 52, 21)
        return en(V, (d > 0) & (np.r_[0, d[:-1]] < 0) & (a > b) & (V.ad(14)[0] > p["adx"]), sl=V.l - p["am"] * V.at(14))

    return two(D, p, f)


def nwe(c, h, n, mult):
    """Nadaraya-Watson envelope worked out at the last candle only (no repainting): centre and half width."""
    m, k = len(c), min(n, int(6 * h) + 1)
    w, y, x = np.exp(-(np.arange(n) ** 2) / (2.0 * h * h)), np.full(m, NAN), 0.0
    r = sliding_window_view(c, k)
    for j in range(k):
        x = x + w[j] * r[:, k - 1 - j]
    y[k - 1 :] = x / w[:k].sum()
    z, a, q, e = [], 0.0, n - 1, np.abs(c - y)[k - 1 :].tolist()
    for i, v in enumerate(e):
        a += v
        if i >= q:
            a -= e[i - q]
        z.append(mult * a / min(q, i + 1))
    return y, np.r_[np.full(k - 1, NAN), z]


@scalp("Y60")
def y60(D, p):
    """Price goes below the lower envelope while the RSI 6 and the stochastic are under 20, then a green candle closes back over the line with both turning up: buy. Stop at the last low, target 1.5 times the risk."""

    def f(V):
        y, w = V.m(("nwe", p["h"], p["k"]), lambda: nwe(V.c, p["h"], 500, p["k"]))
        lo = y - w
        r = V.rs(6)
        k, d = V.sto(5, 3, 3)
        L = (
            (np.fmin(V.l, lag(V.l)) < np.fmin(lo, lag(lo)))
            & (V.c > lo)
            & (V.c > V.o)
            & (np.fmin(lag(r), lag(r, 2)) < p["os"])
            & (r > p["os"])
            & (k > d)
            & (np.fmin(lag(k), lag(k, 2)) < 40)
        )
        return en(V, fresh(L, 3), sl=V.low(5))

    return two(D, p, f)


@scalp("Y62")
def y62(D, p):
    """Mark the last swing low as the zone. EMA 9 crosses above EMA 20 close to that zone and price is still in the lower half of the last leg: buy. Stop below the zone, target 1.5 times the risk."""

    def f(V):
        q = V.piv(p["L"])
        hi, lo = (q[0], np.fmin(q[4], V.low(10)))
        return en(V, xup(V.ma(9), V.ma(20)) & (hi > lo) & (V.c < (hi + lo) / 2) & (V.low(10) - q[4] < p["nr"] * V.at(14)), sl=lo)

    return two(D, p, f)


@scalp("Y63")
def y63(D, p):
    """Draw a line at the last SAR dot above the candles; a candle closes above the line and above the EMA 100 while the squeeze momentum is positive: buy. Stop below the last low (or the EMA), target 1.25 times the risk."""

    def f(V):
        s, d = V.m(("sar", p["a"]), lambda: sar(V.h, V.l, p["a"], 10 * p["a"]))
        fl = (d > 0) & (np.r_[0, d[:-1]] < 0)
        ln = carry(fl, lag(s))
        q = since(fl)
        hh, ll = (V.hi(20), V.low(20))
        mo = V.c - ((hh + ll) / 2 + V.sm(20)) / 2
        L = (d > 0) & (q < 12) & (V.c > ln) & (lag(V.c) <= ln) & (V.c > V.ma(p["e"])) & (V.c > V.o)
        if p["sq"]:
            L = L & (mo > 0)
        return en(V, fresh(L, 5), sl=V.low(10))

    return two(D, p, f)


@scalp("Y64")
def y64(D, p):
    """Price closes above the 20 average and the Supertrend turns green within a few candles: buy. Close when price closes back under the average or the Supertrend turns."""

    def f(V):
        s, d = V.sup(10, p["k"])
        e = V.ma(p["n"])
        g = (d > 0) & (V.c > e) & (since((d > 0) & (np.r_[0, d[:-1]] < 0)) < p["w"]) & (since(xup(V.c, e)) < p["w"])
        return (en(V, g & ~np.r_[False, g[:-1]], sl=s), (d < 0) | (V.c < e))

    return two(D, p, f)


@scalp("Y65")
def y65(D, p):
    """EMA 21 above EMA 50 above EMA 200 and RSI over its middle line of 50: buy when all come together. Stop below the EMA 50, target 1.5 to 2 times the risk."""

    def f(V):
        a, b, c = (V.ma(p["a"]), V.ma(p["b"]), V.ma(p["c"]))
        g = (a > b) & (b > c) & (V.rs(14) > 50) & (V.c > a)
        return en(V, g & ~np.r_[False, g[:-1]], sl=V.low(10) if p["sl"] else b)

    return two(D, p, f)


@lists
def sweepup(h, l, c, ph, phi, pl, w):
    """Low under the last swing low, then a close above the last swing high within w candles: +1, stop = lowest low since the sweep."""
    n = len(c)
    L = np.zeros(n, np.int8)
    st = np.full(n, NAN)
    t = -1
    ext = hi = 0.0
    for i in range(1, n):
        if t < 0:
            if pl[i - 1] == pl[i - 1] and ph[i - 1] == ph[i - 1] and (l[i] < pl[i - 1]) and (c[i - 1] >= pl[i - 1]):
                t = i
                ext = l[i]
                hi = ph[i - 1]
        if t >= 0:
            ext = min(ext, l[i])
            if c[i] > hi:
                L[i] = 1
                st[i] = ext
                t = -1
            elif i - t > w:
                t = -1
    return (L, st)


@scalp("Y66")
def y66(D, p):
    """Price moves sideways, dips below the last low to take the stops, then a candle closes above the last high: buy. Stop below the dip, target 1 time the risk."""

    def f(V):
        q = V.piv(p["L"])
        L, st = sweepup(V.h, V.l, V.c, q[0], q[1], q[4], p["w"])
        return en(V, L > 0, sl=st)

    return two(D, p, f)


@scalp("A034-1")
def a034_1(D, p):
    """The day's range [s0, s0 + ln) minutes after 5:30 am India: a stop order at its high until `last` minutes later, off once price has been at its low; the stop at the
    range's other side. The sells are the mirror image."""

    def f(V):
        day, tf, od = DAY // V.tf, V.tf, []
        for d in range(V.n // day + 1):
            a = d * day + p["s0"] // tf
            z = a + p["ln"] // tf
            if z > V.n:                                               # the range is over as soon as its last candle has closed
                break
            hi, lo = V.h[a:z].max(), V.l[a:z].min()
            if hi > lo:
                od.append((V.e[z - 1], 1, 1, hi, V.e[z - 1] + p["last"], lo, NAN, lo if p["slm_"] else (hi + lo) / 2, NAN, NAN, INF, NAN))
        return np.array(od, float).reshape(-1, 12)

    return dict(od=both(D, p, f))


# -- two rules in btc_youtube.py's form that it does not have -------------------------------------------------------------------------------


@lists
def _wm(o, h, l, c, e, lb, ub, bigph, R, two, far, maxb, out):
    s = 0
    L1 = nl = lo2 = start = 0.0
    i1 = 0
    cnt = 0
    und = False
    for i in range(2 * R + 1, len(c)):
        if s > 0:
            if i - i1 > maxb:
                s = 0
            elif s < 3 and h[i] >= ub[i]:
                s = 0
        if s == 0 or s == 1:
            j = i - R
            ok = l[j] < lb[j]
            if ok:
                for q in range(j - R, j + R + 1):
                    if q != j and l[q] <= l[j] and (not (q < j and l[q] == l[j])):
                        ok = False
                        break
            if ok:
                s = 1
                L1 = l[j]
                i1 = j
                start = bigph[j]
                nl = -1e18
                und = False
                lo2 = 1e18
        if s == 1:
            nl = -1e18
            for q in range(i1, i + 1):
                nl = max(nl, h[q])
            if i - i1 >= R + 1 and l[i] < L1:
                lo2 = min(lo2, l[i])
                if c[i] > L1:
                    s = 3
                elif und:
                    s = 0
                else:
                    und = True
                if s == 3:
                    cnt = 0
                continue
            elif und:
                if c[i] > L1:
                    s = 3
                    cnt = 0
                    lo2 = min(lo2, l[i])
                    continue
                und = False
        if s == 3:
            lo2 = min(lo2, l[i])
            if c[i] < L1:
                s = 0
                continue
            cnt = cnt + 1 if c[i] > nl else 0
            if cnt >= two:
                H = nl - lo2
                if c[i] - nl <= far * H:
                    sl = lo2 - 0.0002 * abs(c[i])
                    r = c[i] - sl
                    t2 = start if start == start and start > c[i] + 1.2 * r else c[i] + 2 * r
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl, NAN, t2, INF, NAN))
                s = 0


@taught("A023-1", tf=5, n=20, m=2.0, piv=2, two=2, far=0.5, maxb=60, rr1=1.0, f1=0.55, bea=1)
def a023_1(D, p):
    """Swing = lowest of 2 candles each side and outside the band; false break = a wick or one close past it that closes back within a candle; entry after two closes above the neckline, skipped when price is already half the pattern's height away; stop below the second low; 55% out at 1:1, stop to entry, rest at the start of the earlier move (at least 1:2)."""
    tf = p["tf"]
    mid, sd = (D.sma(tf, p["n"]), D.sd(tf, p["n"]))

    def f(V):
        return V.loop(_wm, V.sg * mid - p["m"] * sd, V.sg * mid + p["m"] * sd, V.piv(5)[0], p["piv"], p["two"], p["far"], p["maxb"])

    return dict(od=both(D, p, f))


@lists
def _stack(o, h, l, c, e, a, b, d, ph, phi, ph2, pl, pli, pl2, q, mode, near, buf, hhhl, out):
    key = -1
    hi = 0.0
    hi_i = 0
    done = False
    for i in range(5, len(c)):
        if pli[i] < 0:
            continue
        if pli[i] != key:
            key = pli[i]
            hi = -1e18
            done = False
            for j in range(key, i + 1):
                if h[j] > hi:
                    hi = h[j]
                    hi_i = j
        elif h[i] > hi:
            hi = h[i]
            hi_i = i
            done = False
        if done or not a[i] > b[i] > d[i] or (hhhl and (not (hi > ph[i] and pl[i] > pl2[i]))):
            continue
        w = hi - pl[i]
        lev = hi - q * w
        if w <= 0 or l[i] > lev or i == hi_i:
            continue
        if l[i] < pl[i]:
            done = True
            continue
        gl = gh = NAN
        if mode:
            for g in range(max(key + 2, 2), hi_i + 1):
                if l[g] > h[g - 2] and h[g - 2] - near * abs(lev) <= lev <= l[g] + near * abs(lev):
                    ok = True
                    for j in range(g + 1, i + 1):
                        if c[j] < (l[g] + h[g - 2]) / 2:
                            ok = False
                            break
                    if ok:
                        gl = h[g - 2]
                        gh = l[g]
            if not gl == gl:
                continue
            if mode == 2 and (not gl - near * abs(lev) <= d[i] <= gh + near * abs(lev)):
                continue
        if c[i] > o[i] and c[i] >= (lev if mode == 0 else (gl + gh) / 2):
            sl = pl[i] if mode == 0 else min(gl, l[i])
            done = True
            out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl - buf * abs(sl), NAN, NAN, INF, NAN))


def stack(D, p, mode):
    tf = p["tf"]
    xt = max(p["xt"], tf)
    r = D.seen(tf, D.rsi(xt, 14), xt)

    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_stack, V.ema(20), V.ema(50), V.ema(200), q[0], q[1], q[2], q[4], q[5], q[6], p["q"], mode, p.get("near", 0.0005), BUF, p["hh"])

    return dict(od=both(D, p, f), tf=tf, xl=r > p["xr"], xs=r < 100 - p["xr"])


@taught("A046-1", tf=5, xt=15, pv=5, q=0.618, xr=70, hh=1)
def a046_1(D, p):
    """Swings of 5 candles each side on the 5-minute chart; EMA 20 / 50 / 200 in order; a candle touches the 0.618 pull-back and closes back above it; stop below the leg; the speaker's exit indicator is hidden, so the exit is the 15-minute RSI 14 above 70 (below 30 for sells)."""
    return stack(D, p, 0)
