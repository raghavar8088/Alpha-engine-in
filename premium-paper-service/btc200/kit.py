"""What the two hundred bitcoin strategies from YouTube share (27 Dec 2026): the market as a buyer sees it, the usual indicators, the registry.

A rule is written once, for a buyer. `V` is the chart; for the sells it is turned upside down (prices are negative, highs and lows change places),
so every indicator below is worked out on the turned chart and "RSI below 30" means "above 70" for a seller by itself. All prices of a rule (stop,
target, order price) are taken from V, never from outside it. A signal comes from FINISHED candles and fills from the next minute on.

The market, the fills, the charges and the recorded trades as memory are btc_youtube.py's."""

from __future__ import annotations

import math

import numpy as np

import btc_youtube as B
from btc_youtube import DAY, INF, NAN, WEEK, ema, highest, lag, lists, lowest, rma, rsum, sma, stdev, xup  # noqa: F401

RULES: dict = {}                                                      # id -> (function, settings, weeks of short charts it needs)


def rule(sid: str, *, tf: int, weeks: int | None = None, **p):
    """Registers a strategy. `tf`: its chart in minutes. Settings the desk itself reads:
      dirn   0 buys and sells, 1 only buys, 2 only sells
      rr1    target = this many times the stop distance (the whole trade, or the share f1 of it)
      f1     share closed at the first target (1.0 = all); bea=1: stop to the entry after it; rr2: target of the rest, in stop distances
      ber    stop to the entry once price has gone this many stop distances
      trk    after one stop distance in favour the stop trails the best price by this many stop distances
      tlm=1  the trail line given to go() moves the stop
      hs     a stop this far from the entry, as a share (0.02 = 2%), where an order brings none
      mh     longest hold in minutes; dmax: trades a day (UTC days)"""
    def deco(fn):
        if sid in RULES:
            raise ValueError(f"{sid} twice")
        RULES[sid] = fn, {"tf": tf, **p}, weeks or (6 if tf >= 5 else 2)
        return fn
    return deco


# -- helpers on plain series -------------------------------------------------------------------------------------------------------------

def tail(fn, x, *a):
    """fn on a series that starts with nan."""
    x = np.asarray(x, float)
    k = int(np.argmax(~np.isnan(x))) if len(x) and not np.isnan(x).all() else len(x)
    out = np.full(len(x), NAN)
    if k < len(x):
        out[k:] = fn(x[k:], *a)
    return out


def xdn(a, b):
    """a falls below b on this candle."""
    return xup(np.asarray(b, float) * np.ones(len(a)), np.asarray(a, float))


def xover(a, b):
    """a rises above b on this candle; b may be a number."""
    return xup(np.asarray(a, float), np.asarray(b, float) * np.ones(len(a)))


def count(on, n):
    """How many of the last n candles (this one included) were true."""
    return rsum(np.asarray(on, float), n)


def was(on, n):
    """True on one of the last n candles, this one included."""
    return count(on, n) > 0


def always(on, n):
    return count(on, n) >= n


def since(on):
    """Candles since `on` was last true (0 = now); inf before the first."""
    i = np.arange(len(on))
    last = np.maximum.accumulate(np.where(on, i, -1))
    return np.where(last >= 0, i - last, INF)


def when(on, x):
    """x at the last candle where `on` was true; nan before the first."""
    x = np.asarray(x, float) * np.ones(len(on))
    last = np.maximum.accumulate(np.where(on, np.arange(len(on)), -1))
    return np.where(last >= 0, x[np.maximum(last, 0)], NAN)


def first(on):
    """Only the candle where `on` turns true."""
    on = np.asarray(on, bool)
    return on & ~lag(on, 1, False)


def once(on, reset):
    """The first `on` after each `reset` (and before the next)."""
    out, ready = np.zeros(len(on), bool), False
    for i, (a, r) in enumerate(zip(np.asarray(on, bool).tolist(), np.asarray(reset, bool).tolist())):
        if r:
            ready = True
        if a and ready:
            out[i], ready = True, False
    return out


def wma(x, n):
    x = np.asarray(x, float)
    out = np.full(len(x), NAN)
    if len(x) >= n:
        w = np.arange(1, n + 1, dtype=float)
        out[n - 1:] = np.convolve(x, w[::-1], "valid") / w.sum()
    return out


@lists
def _psar(h, l, start, inc, top):
    n = len(h)
    sar, d = [NAN] * n, [0.0] * n
    if n < 3:
        return np.array(sar), np.array(d)
    up, af, ep, s = h[1] >= h[0], start, h[1] if h[1] >= h[0] else l[1], l[0] if h[1] >= h[0] else h[0]
    for i in range(1, n):
        if i > 1:
            s = s + af * (ep - s)
            if up:
                s = min(s, l[i - 1], l[i - 2])
                if l[i] < s:
                    up, s, ep, af = False, ep, l[i], start
                elif h[i] > ep:
                    ep, af = h[i], min(af + inc, top)
            else:
                s = max(s, h[i - 1], h[i - 2])
                if h[i] > s:
                    up, s, ep, af = True, ep, h[i], start
                elif l[i] < ep:
                    ep, af = l[i], min(af + inc, top)
        sar[i], d[i] = s, 1.0 if up else -1.0
    return np.array(sar), np.array(d)


@lists
def _ha(o, h, l, c):
    ho, hc = [(o[0] + c[0]) / 2], []
    for i in range(len(c)):
        hc.append((o[i] + h[i] + l[i] + c[i]) / 4)
        if i:
            ho.append((ho[i - 1] + hc[i - 1]) / 2)
    return np.array(ho), np.array(hc)


@lists
def _utbot(c, a, k):
    """The ATR trailing stop of "UT Bot Alerts" and its side."""
    line, d, s, di = [], [], NAN, 0.0
    for i, x in enumerate(c):
        if a[i] != a[i]:
            line.append(NAN)
            d.append(0.0)
            continue
        z, was_ = k * a[i], c[i - 1] if i else x
        if s != s:
            s = x - z
        elif x > s and was_ > s:
            s = max(s, x - z)
        elif x < s and was_ < s:
            s = min(s, x + z)
        else:
            s = x - z if x > s else x + z
        di = 1.0 if x > s else -1.0 if x < s else di
        line.append(s)
        d.append(di)
    return np.array(line), np.array(d)


@lists
def _chandelier(h, l, c, hh, ll, a, k):
    d, di, lo, hi = [], 1.0, NAN, NAN
    for i, x in enumerate(c):
        if a[i] != a[i]:
            d.append(0.0)
            continue
        p, q = hh[i] - k * a[i], ll[i] + k * a[i]
        if lo == lo and i:
            p = max(p, lo) if c[i - 1] > lo else p
            q = min(q, hi) if c[i - 1] < hi else q
            di = 1.0 if x > hi else -1.0 if x < lo else di
        lo, hi = p, q
        d.append(di)
    return np.array(d)


@lists
def _halftrend(h, l, c, hma, lma, hh, ll):
    n, d = len(c), []
    trend = nxt = 0
    mx, mn = l[0], h[0]
    for i in range(n):
        if hma[i] != hma[i] or i < 1:
            d.append(0.0)
            continue
        if nxt == 1:
            mx = max(ll[i], mx)
            if hma[i] < mx and c[i] < l[i - 1]:
                trend, nxt, mn = 1, 0, hh[i]
        else:
            mn = min(hh[i], mn)
            if lma[i] > mn and c[i] > h[i - 1]:
                trend, nxt, mx = 0, 1, ll[i]
        d.append(1.0 if trend == 0 else -1.0)
    return np.array(d)


# -- the chart -----------------------------------------------------------------------------------------------------------------------------

class V(B.View):
    """The chart `tf` as a buyer sees it. V.o V.h V.l V.c V.v: the candles; V.e: the minute after each candle, from the frame's first minute."""

    def on(self, tf):
        """Another chart of the same market, same side."""
        return V(self.D, tf, self.sg)

    def _get(self, key, make):
        """What `make` works out of this chart, once; from the long history for charts of an hour and more."""
        return self.D.line(("b200", self.tf, self.sg, *key), self.tf, lambda D: make(V(D, self.tf, self.sg)))

    def htf(self, tf, make):
        """make(the higher chart) as known at each close of this chart: its last FINISHED candle's value. True/False stays True/False.
        V.htf(240, lambda W: W.c > W.ema(200))"""
        x = make(self.on(tf))
        y = self.D.seen(self.tf, np.asarray(x, float), tf)
        return np.nan_to_num(y, nan=0.0) > 0 if np.asarray(x).dtype == bool else y

    def pct(self, x):
        """x of the price (0.01 = 1%), as a distance: stop = V.c - V.pct(.01)."""
        return x * np.abs(self.c)

    # time, in UTC (India = UTC + 5:30); a candle belongs to the minute it OPENS in
    @property
    def mod(self):
        """The candle's opening minute of the UTC day (0..1439)."""
        return (self.e - self.tf) % DAY

    @property
    def dow(self):
        """0 = Monday .. 6 = Sunday, UTC (every frame begins on a Wednesday)."""
        return ((self.e - self.tf) // DAY + 2) % 7

    def between(self, a, b):
        """Candles that open from minute a (included) to minute b (not included) of the UTC day; a > b runs over midnight."""
        m = self.mod
        return (m >= a) & (m < b) if a <= b else (m >= a) | (m < b)

    @property
    def green(self):
        return self.c > self.o

    @property
    def rng(self):
        return self.h - self.l

    # averages of any series of this chart: ema(x, n), sma(x, n), wma(x, n), rma(x, n) for series without nan, tail(ema, x, n) for the others
    def atr(self, n=14):
        return self.D.atr(self.tf, n)

    def rma(self, n):
        return self._get(("rma", n), lambda W: rma(W.c, n))

    def wma(self, n):
        return self._get(("wma", n), lambda W: wma(W.c, n))

    def hma(self, n):
        return self._get(("hma", n), lambda W: tail(wma, 2 * wma(W.c, n // 2) - wma(W.c, n), max(int(math.sqrt(n)), 1)))

    def vwma(self, n):
        def make(W):
            v = np.maximum(W.v, 1e-9)
            return sma(W.c * v, n) / sma(v, n)
        return self._get(("vwma", n), make)

    def dema(self, n):
        return self._get(("dema", n), lambda W: 2 * W.ema(n) - tail(ema, W.ema(n), n))

    def tema(self, n):
        def make(W):
            a = W.ema(n)
            b = tail(ema, a, n)
            return 3 * a - 3 * b + tail(ema, b, n)
        return self._get(("tema", n), make)

    def zlema(self, n):
        return self._get(("zlema", n), lambda W: tail(ema, 2 * W.c - lag(W.c, (n - 1) // 2), n))

    def vsma(self, n):
        """Average volume of n candles."""
        return self.D.vsma(self.tf, n)

    def linreg(self, n):
        """(end point of the regression line over n closes, its slope per candle)."""
        def make(W):
            i = np.arange(W.n, dtype=float)
            mx, my, mxy = (n - 1) / 2, sma(W.c, n), sma(W.c * i, n)
            m = (mxy - my * (i - mx)) / ((n * n - 1) / 12)
            return my + m * mx, m
        return self._get(("linreg", n), make)

    # oscillators
    def rsi(self, n=14):
        return self._get(("rsi", n), lambda W: B.rsi(W.c, n))

    def macd(self, a=12, b=26, s=9):
        """(line, signal, histogram)"""
        def make(W):
            x = ema(W.c, a) - ema(W.c, b)
            y = tail(ema, x, s)
            return x, y, x - y
        return self._get(("macd", a, b, s), make)

    def stoch(self, n=14, k=3, d=3):
        """(K, D), 0 to 100"""
        def make(W):
            hi, lo = highest(W.h, n), lowest(W.l, n)
            with np.errstate(all="ignore"):
                r = np.where(hi > lo, 100 * (W.c - lo) / (hi - lo), 50.0)
            r[:n - 1] = NAN
            x = tail(sma, r, k)
            return x, tail(sma, x, d)
        return self._get(("stoch", n, k, d), make)

    def stochrsi(self, n=14, m=14, k=3, d=3):
        def make(W):
            r = B.rsi(W.c, n)
            q = np.nan_to_num(r, nan=50.0)
            hi, lo = highest(q, m), lowest(q, m)
            x = np.where(hi > lo, 100 * (q - lo) / np.where(hi > lo, hi - lo, 1), 50.0)
            x[:n + m] = NAN
            x = tail(sma, x, k)
            return x, tail(sma, x, d)
        return self._get(("stochrsi", n, m, k, d), make)

    def cci(self, n=20):
        def make(W):
            t = (W.h + W.l + W.c) / 3
            m, out = sma(t, n), np.full(W.n, NAN)
            if W.n >= n:
                w = B.sliding_window_view(t, n)
                dev = np.abs(w - m[n - 1:, None]).mean(1)
                out[n - 1:] = np.where(dev > 0, (t[n - 1:] - m[n - 1:]) / np.where(dev > 0, .015 * dev, 1), 0.0)
            return out
        return self._get(("cci", n), make)

    def willr(self, n=14):
        """Williams %R, -100 to 0."""
        def make(W):
            hi, lo = highest(W.h, n), lowest(W.l, n)
            x = np.where(hi > lo, -100 * (hi - W.c) / np.where(hi > lo, hi - lo, 1), -50.0)
            x[:n - 1] = NAN
            return x
        return self._get(("willr", n), make)

    def mfi(self, n=14):
        def make(W):
            t = (W.h + W.l + W.c) / 3
            up = np.r_[0.0, np.diff(t)]
            f = np.abs(t) * W.v
            a, b = sma(np.where(up > 0, f, 0.0), n), sma(np.where(up < 0, f, 0.0), n)
            with np.errstate(all="ignore"):
                return np.where(np.isnan(a), NAN, np.where(b <= 0, 100.0, 100 - 100 / (1 + a / np.where(b > 0, b, 1))))
        return self._get(("mfi", n), make)

    def roc(self, n):
        """Change over n candles in percent of the price."""
        return self._get(("roc", n), lambda W: 100 * (W.c - lag(W.c, n)) / np.abs(lag(W.c, n)))

    def ao(self):
        return self._get(("ao",), lambda W: sma((W.h + W.l) / 2, 5) - sma((W.h + W.l) / 2, 34))

    def adx(self, n=14, m=None):
        """(ADX, +DI, -DI); for a seller +DI and -DI have changed places."""
        def make(W):
            up, dn = np.r_[0.0, np.diff(W.h)], -np.r_[0.0, np.diff(W.l)]
            pc = np.r_[W.c[0], W.c[:-1]]
            tr = np.maximum(W.h, pc) - np.minimum(W.l, pc)
            a = rma(tr, n)
            with np.errstate(all="ignore"):
                p = 100 * rma(np.where((up > dn) & (up > 0), up, 0.0), n) / a
                q = 100 * rma(np.where((dn > up) & (dn > 0), dn, 0.0), n) / a
                dx = np.where(p + q > 0, 100 * np.abs(p - q) / np.where(p + q > 0, p + q, 1), 0.0)
            dx[np.isnan(p)] = NAN
            return tail(rma, dx, m or n), p, q
        return self._get(("adx", n, m or n), make)

    def aroon(self, n=25):
        """(up, down)"""
        def make(W):
            up, dn = np.full(W.n, NAN), np.full(W.n, NAN)
            if W.n > n:
                a, b = B.sliding_window_view(W.h, n + 1), B.sliding_window_view(W.l, n + 1)
                up[n:] = 100 * (n - np.argmax(a[:, ::-1], 1)) / n
                dn[n:] = 100 * (n - np.argmin(b[:, ::-1], 1)) / n
            return up, dn
        return self._get(("aroon", n), make)

    def tsi(self, a=25, b=13, s=13):
        def make(W):
            d = np.r_[0.0, np.diff(W.c)]
            x, y = tail(ema, ema(d, a), b), tail(ema, ema(np.abs(d), a), b)
            t = np.where(y > 0, 100 * x / np.where(y > 0, y, 1), 0.0)
            t[np.isnan(y)] = NAN
            return t, tail(ema, t, s)
        return self._get(("tsi", a, b, s), make)

    # volume
    def obv(self):
        """Its level means nothing on its own; compare it with its own average or its own past."""
        return self._get(("obv",), lambda W: np.cumsum(np.sign(np.r_[0.0, np.diff(W.c)]) * W.v))

    def cmf(self, n=20):
        def make(W):
            r = W.h - W.l
            x = np.where(r > 0, (2 * W.c - W.h - W.l) / np.where(r > 0, r, 1), 0.0) * W.v
            return sma(x, n) / np.maximum(sma(W.v, n), 1e-9)
        return self._get(("cmf", n), make)

    def vwap(self):
        """(volume-weighted average price since 00:00 UTC, its deviation)"""
        w, s = self.D.vwap(self.tf)
        return self.sg * w, s

    # bands and channels
    def bb(self, n=20, k=2.0):
        """(middle, upper, lower)"""
        m, s = self.sma(n), self.D.sd(self.tf, n)
        return m, m + k * s, m - k * s

    def kc(self, n=20, k=1.5, a=None):
        """Keltner channel round an EMA with the ATR: (middle, upper, lower)"""
        m, s = self.ema(n), self.atr(a or n)
        return m, m + k * s, m - k * s

    def dc(self, n=20):
        """Donchian channel of the n candles BEFORE this one: (upper, lower, middle)"""
        a, b = lag(self.hi(n), 1), lag(self.lo(n), 1)
        a, b = np.where(np.isfinite(a), a, NAN), np.where(np.isfinite(b), b, NAN)
        return a, b, (a + b) / 2

    def squeeze(self, n=20, bk=2.0, kk=1.5):
        """(Bollinger bands inside the Keltner channel, LazyBear's momentum)"""
        def make(W):
            m = sma(W.c, n)
            pc = np.r_[W.c[0], W.c[:-1]]
            tr = sma(np.maximum(W.h, pc) - np.minimum(W.l, pc), n)
            on = np.where(np.isnan(m), 0.0, (bk * stdev(W.c, n) < kk * tr) * 1.0)
            x = np.nan_to_num(W.c - ((highest(W.h, n) + lowest(W.l, n)) / 2 + m) / 2, nan=0.0, posinf=0.0, neginf=0.0)
            i = np.arange(W.n, dtype=float)
            mx, my = (n - 1) / 2, sma(x, n)
            slope = (sma(x * i, n) - my * (i - mx)) / ((n * n - 1) / 12)
            y = my + slope * mx
            y[:3 * n] = NAN
            return on, y
        on, y = self._get(("squeeze", n, bk, kk), make)
        return on > 0, y

    # trend followers
    def supertrend(self, n=10, m=3.0):
        """(line, side: 1 up, -1 down)"""
        line, d = self.D.st(self.tf, n, m)
        return self.sg * line, self.sg * d

    def psar(self, start=.02, inc=.02, top=.2):
        """(dots, side: 1 below price, -1 above)"""
        return self._get(("psar", start, inc, top), lambda W: _psar(W.h, W.l, start, inc, top))

    def utbot(self, key=1.0, n=10):
        """(trailing line, side)"""
        return self._get(("utbot", key, n), lambda W: _utbot(W.c, rma(np.r_[W.h[0] - W.l[0], np.maximum(W.h[1:], W.c[:-1]) - np.minimum(W.l[1:], W.c[:-1])], n), key))

    def chandelier(self, n=22, k=3.0):
        """The side of the Chandelier Exit."""
        return self._get(("ce", n, k), lambda W: _chandelier(W.h, W.l, W.c, highest(W.h, n), lowest(W.l, n), W.atr(n), k))

    def halftrend(self, amp=2):
        """The side of HalfTrend."""
        return self._get(("ht", amp), lambda W: _halftrend(W.h, W.l, W.c, sma(W.h, amp), sma(W.l, amp), highest(W.h, amp), lowest(W.l, amp)))

    def ichimoku(self, a=9, b=26, cc=52, shift=25):
        """(conversion line, base line, cloud line A and B above this candle, cloud line A and B drawn 26 candles ahead)"""
        def make(W):
            mid = lambda n: np.where(np.arange(W.n) >= n - 1, (highest(W.h, n) + lowest(W.l, n)) / 2, NAN)      # noqa: E731
            t, k, two = mid(a), mid(b), mid(cc)
            one = (t + k) / 2
            return t, k, lag(one, shift), lag(two, shift), one, two
        return self._get(("ichi", a, b, cc, shift), make)

    def ha(self):
        """Heikin Ashi candles: (open, high, low, close). Orders still fill at real prices."""
        def make(W):
            o, c = _ha(W.o, W.h, W.l, W.c)
            return o, np.maximum(W.h, np.maximum(o, c)), np.minimum(W.l, np.minimum(o, c)), c
        return self._get(("ha",), make)

    # levels
    def swings(self, L=5, R=None):
        """The last two CONFIRMED swing highs and lows at each candle: (high, its candle, the high before, its candle, low, its candle, the low
        before, its candle); a swing at candle j is known from candle j + R on; candle -1 = none yet."""
        return self.piv(L, R)

    def days(self):
        """(yesterday's high, low, close, today's open), UTC days, as known during today."""
        def make(W):
            D1 = W.on(DAY)
            i = (W.e - W.tf) // DAY
            f = lambda x, k: np.where((i - k >= 0) & (i - k < len(x)), x[np.clip(i - k, 0, max(len(x) - 1, 0))], NAN) if len(x) else np.full(W.n, NAN)  # noqa: E731
            n = max(DAY // W.tf, 1)
            op = when(W.mod == 0, W.o) if W.tf < DAY else W.o
            del n
            return f(D1.h, 1), f(D1.l, 1), f(D1.c, 1), op
        return self._get(("days",), make)

    def pivots(self):
        """Classic daily pivots from yesterday: (P, R1, S1, R2, S2)."""
        h, l, c, _ = self.days()
        p = (h + l + c) / 3
        return p, 2 * p - l, 2 * p - h, p + (h - l), p - (h - l)

    def cpr(self):
        """Central pivot range from yesterday: (pivot, its upper line, its lower line)."""
        h, l, c, _ = self.days()
        p, b = (h + l + c) / 3, (h + l) / 2
        t = 2 * p - b
        return p, np.maximum(t, b), np.minimum(t, b)

    def window(self, a, b):
        """High and low of the candles that open from minute a to minute b of the UTC day (b > a), known once the window is over and until the
        next one begins: (high, low, True on candles after it). Opening range, Asian range and the like."""
        def make(W):
            m, d = W.mod.tolist(), ((W.e - W.tf) // DAY).tolist()
            hi, lo, h, l, day, done = [NAN] * W.n, [NAN] * W.n, NAN, NAN, -1, False
            for i, (x, k, u, w) in enumerate(zip(m, d, W.h.tolist(), W.l.tolist())):
                if a <= x < b:
                    if day != k or done:
                        h, l, day, done = u, w, k, False
                    else:
                        h, l = max(h, u), min(l, w)
                    if x + W.tf >= b:
                        done = True
                elif day >= 0:
                    done = True
                    hi[i], lo[i] = h, l
            return np.array(hi), np.array(lo), np.isfinite(np.array(hi)) * 1.0
        hi, lo, on = self._get(("win", a, b), make)
        return hi, lo, on > 0

    def week(self):
        """(last week's high, low, close, this week's open), weeks from Monday 00:00 UTC, as known during this week."""
        def make(W):
            d = (W.e - W.tf) // DAY
            k = (d + 2) // 7
            out = [[], [], [], []]
            H, L, C, cur, ph, pl, pc, h, l, c, op = NAN, NAN, NAN, None, NAN, NAN, NAN, NAN, NAN, NAN, NAN
            for i, x in enumerate(k.tolist()):
                if x != cur:
                    ph, pl, pc = h, l, c
                    h, l, op, cur = W.h[i], W.l[i], W.o[i], x
                else:
                    h, l = max(h, W.h[i]), min(l, W.l[i])
                c = W.c[i]
                for q, z in zip(out, (ph, pl, pc, op)):
                    q.append(z)
            del H, L, C
            return tuple(np.array(q, float) for q in out)
        return self._get(("week",), make)

    def monday(self):
        """(Monday's high, Monday's low), known from Tuesday to the end of the week."""
        def make(W):
            w, hi, lo = W.dow.tolist(), [], []
            h = l = NAN
            for i, x in enumerate(w):
                if x == 0:
                    h, l = (W.h[i], W.l[i]) if i == 0 or w[i - 1] != 0 else (max(h, W.h[i]), min(l, W.l[i]))
                hi.append(NAN if x == 0 else h)
                lo.append(NAN if x == 0 else l)
            return np.array(hi), np.array(lo)
        return self._get(("monday",), make)

    # patterns
    def doji(self, x=.1):
        return np.abs(self.c - self.o) <= x * self.rng

    def inside(self):
        return (self.h <= lag(self.h)) & (self.l >= lag(self.l))

    def fvg(self):
        """A bullish gap between candle i-2 and i: (True where it forms, its upper edge = this low, its lower edge = the high two back)."""
        a = lag(self.h, 2)
        return self.l > a, self.l, a

    def div(self, osc, L=5, R=5, gap=60, hidden=False):
        """Bullish divergence, known when the second swing low is confirmed (R candles after it): price lower, `osc` higher than at the swing low
        before, at most `gap` candles apart; hidden: price higher, osc lower. (True on that candle, the second low)"""
        _, _, _, _, b, bi, b2, b2i = self.piv(L, R)
        bi, b2i = bi.astype(np.int64), b2i.astype(np.int64)
        new = (bi >= 0) & (np.arange(self.n) == bi + R)
        x, y = osc[np.maximum(bi, 0)], osc[np.maximum(b2i, 0)]
        ok = new & (b2i >= 0) & (bi - b2i <= gap)
        return ok & ((b > b2) & (x < y) if hidden else (b < b2) & (x > y)), b

    def orders(self, on, sl=NAN, tp1=NAN, tp2=NAN, typ=0, px=NAN, bars=1, dead=NAN, dead_up=NAN, tx=INF, back=NAN):
        """An order for each candle where `on` is true, given at its close.
          typ 0  at the market, the next minute's open
          typ 1  a stop order: buys when price rises to px       typ 2  a limit order: buys when price falls through px
          bars   how many candles it stays in the market; dead / dead_up: off once price falls / rises to that level before it fills
          sl     stop price; tp1, tp2: target prices (or none, with rr1 / rr2 in the settings); all on V's side (stop below, target above)
          tx     minute (as V.e) at which the trade is closed; back: a price that moves the stop to the entry"""
        on = np.asarray(on, bool)[:self.n]
        for z in (sl, tp1, px):
            if isinstance(z, np.ndarray):
                on = on & (np.isfinite(z) if z is not tp1 else True)
        i = np.flatnonzero(on)
        od = super().orders(on, sl, tp1, tp2, typ, px, bars, dead, tx)
        for j, x in ((6, dead_up), (11, back)):
            od[:, j] = x[i] if isinstance(x, np.ndarray) else x
        return od


def mirror(od, sg):
    """The sells of a rule that looked at the market upside down."""
    if sg > 0 or not len(od):
        return od
    q = od.copy()
    q[:, 1], q[:, 3], q[:, 5], q[:, 6] = -1, -od[:, 3], -od[:, 6], -od[:, 5]
    for j in (7, 8, 9, 11):
        q[:, j] = -od[:, j]
    return q


def go(D, p, entry, out=None, trail=None, sells=None):
    """The strategy. entry(V): its orders; out(V): True on the closes that end the trade; trail(V): a line that pulls the stop along (tlm=1).
    sells: a different entry for the sells, still written for a buyer on the turned chart."""
    ods = [mirror((sells or entry if sg < 0 else entry)(V(D, p["tf"], sg)), sg) for sg in {0: (1, -1), 1: (1,), 2: (-1,)}[p.get("dirn", 0)]]
    ods = [x for x in ods if len(x)]
    od = np.concatenate(ods) if ods else np.empty((0, 12))
    r = dict(od=od[np.argsort(od[:, 0], kind="stable")], tf=p["tf"])
    if out:
        r["xl"], r["xs"] = (np.asarray(out(V(D, p["tf"], sg)), bool) for sg in (1, -1))
    if trail:
        if not p.get("tlm"):
            raise ValueError("a trail line needs tlm=1 in the settings")
        r["tl"], r["ts"] = trail(V(D, p["tf"], 1)), -trail(V(D, p["tf"], -1))
    return r
