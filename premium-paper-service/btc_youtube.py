"""Bitcoin strategies from YouTube, sixty accounts paper traded forward on Delta's BTCUSD perpetual (25 Dec 2026).

The owner's ask (25 Dec 2026), on two tables of the study "142 YouTube strategies on Bitcoin, 500 versions of each"
(D:/intraday_ai_data/btc_yt_bt): "add this strategies for Premium Strategies module, module paper trading". The fifty versions that made the most
from 25 Nov to 24 Dec 2026, one of each strategy (BEST50), and the ten strategies that made the most exactly as taught (TAUGHT). They were
picked after that month was over and bitcoin fell 18.6% in it: only 12 of the fifty made money over the last two years. Not proven, so only
the trades from settings.BYT_START_T on test them. Never tune them.

The rules are the study's (its code/strat_*.py), trade for trade on its own data. Every rule is written once for a buyer; a View turns the
market upside down for the sells. A signal comes from FINISHED candles and fills from the next minute on, at its own price:
  at the market   the next minute's open, 0.01% worse
  a stop order    when price reaches it, 0.035% worse
  a limit order   when price goes through it, at the maker fee
One position at a time: a signal that fills while a trade is open is lost. Out at the stop, the target, a rule or the longest hold.

The money: Rs 10 lakh each, the whole account in every trade (1x), results reinvested. "Big-candle follow" A007-2 trades five times the account
after a row of losing trades, until one wins (`size_x`). Delta's fees with GST, the slippage above and the funding Delta paid.

What differs from the study:
  order flow      three strategies read who is buying: Binance's BTCUSDT perpetual, as in the study, from its public 5-minute candles
  B005-1          the study's program let it see 15-minute gaps far too late (it compared minutes with a count of 5-minute candles, so in
                  December 2026 it traded gaps of 2021). Here it sees them when they form, as taught
  history         candles of an hour and more go back to January 2025 (btc_youtube_seed.npz to 4 Nov 2026, then the desk's own minutes);
                  shorter ones start two to seven weeks back, long enough for every average and level to be the study's again

An account's recorded trades are its memory: a trade that is not sealed yet is followed on from the signal kept with it (`sig`), new ones are
looked for after it. Nothing here can reach an exchange."""

from __future__ import annotations

import functools
import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from btc_youtube_rows import BEST50, TAUGHT

NAN, INF = math.nan, math.inf
MARKET = "BTCUSD"
DAY, WEEK, EIGHT = 1440, 10080, 480                                  # minutes; Delta exchanges funding at 00, 08 and 16 UTC
FIRST = 26297280                                                     # Wednesday 1 Jan 2020 00:00 UTC, in minutes since 1970: the study's first
LONG = FIRST + 261 * WEEK                                            # Wednesday 1 Jan 2025: the hours are counted from here
JOIN = FIRST + 357 * WEEK                                            # Wednesday 4 Nov 2026: the seed ends, the desk's own minutes take over
SEED = Path(__file__).resolve().parent / "btc_youtube_seed.npz"
TAKER, MAKER, SLIP, STOP_SLIP = 0.00059, 0.000236, 0.0001, 0.00035
FUND_RATE = 0.01                                                     # percent per 8 hours, where no rate is stored
BUF = .0002                                                          # "a little beyond" a price
WAIT = 5 * DAY                                                       # no order waits longer than this
MEMORY_DAYS = 60                                                     # recorded trades an account goes on from (losing rows, trades a day)
WHY = {1: "stop", 2: "target", 3: "exit rule", 4: "longest hold", 5: "open", 6: "moved stop"}
NEW_YORK = ZoneInfo("America/New_York")


# -- averages and levels ---------------------------------------------------------------------------------------------------------------

def lists(fn):
    """The study compiles these loops. Here they get plain lists, which Python reads several times faster than arrays."""
    @functools.wraps(fn)
    def run(*a):
        return fn(*(x.tolist() if isinstance(x, np.ndarray) else x for x in a))
    return run


def _smooth(x: np.ndarray, n: int, k: float | None) -> np.ndarray:
    out = np.full(len(x), NAN)
    if len(x) < n:
        return out
    x, e, vals = x.tolist(), 0.0, []
    for v in x[:n]:
        e += v
    e /= n
    vals.append(e)
    if k is None:                                                     # Wilder's
        for v in x[n:]:
            e += (v - e) / n
            vals.append(e)
    else:
        for v in x[n:]:
            e += k * (v - e)
            vals.append(e)
    out[n - 1:] = vals
    return out


def ema(x, n):
    return _smooth(x, n, 2.0 / (n + 1))


def rma(x, n):
    return _smooth(x, n, None)


def sma(x, n):
    out, s = np.full(len(x), NAN), 0.0
    x, vals = x.tolist(), []
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        vals.append(s / n)
    out[n - 1:] = vals[n - 1:]
    return out


def stdev(x, n):
    out = np.full(len(x), NAN)
    if len(x) >= n:
        w, m, s = sliding_window_view(x, n), 0.0, 0.0
        for j in range(n):
            m = m + w[:, j]
        m = m / n
        for j in range(n):
            s = s + (w[:, j] - m) ** 2
        out[n - 1:] = np.sqrt(s / n)
    return out


def atr(h, l, c, n):
    pc = np.r_[NAN, c[:-1]]
    tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
    return rma(tr, n)


def rsi(c, n):
    x = np.r_[0.0, np.diff(c)]
    a, b = rma(np.where(x > 0, x, 0.0), n), rma(np.where(x > 0, 0.0, -x), n)
    with np.errstate(all="ignore"):
        return np.where(np.isnan(a), NAN, np.where(b == 0, 100.0, 100 - 100 / (1 + a / b)))


def highest(x, n):
    return sliding_window_view(np.r_[np.full(n - 1, -INF), x], n).max(1)


def lowest(x, n):
    return sliding_window_view(np.r_[np.full(n - 1, INF), x], n).min(1)


@lists
def supertrend(h, l, c, a, m):
    line, d, up, dn, di = [], [], 0.0, 0.0, 0
    for i in range(len(c)):
        if a[i] != a[i]:
            line.append(NAN)
            d.append(0)
            continue
        mid = (h[i] + l[i]) / 2
        u, w = mid + m * a[i], mid - m * a[i]
        if di == 0:
            up, dn, di = u, w, (1 if c[i] >= mid else -1)
        else:
            if u < up or c[i - 1] > up:
                up = u
            if w > dn or c[i - 1] < dn:
                dn = w
            if di < 0 and c[i] > up:
                di = 1
                dn = w if w > dn or c[i - 1] < dn else dn
            elif di > 0 and c[i] < dn:
                di = -1
        line.append(dn if di > 0 else up)
        d.append(di)
    return np.array(line), np.array(d, float)


def pivots(h, l, L, R):
    """At each candle the last two confirmed swing highs and lows (price, candle); a swing at j is known from candle j + R on."""
    n, now = len(h), np.arange(len(h))

    def last_two(x):
        """x is turned so that a swing is always a high."""
        at = np.empty(0, np.int64)
        if n > L + R:
            w = sliding_window_view(x, L + R + 1)
            at = np.flatnonzero((w[:, L] >= w[:, :L].max(1)) & (w[:, L] > w[:, L + 1:].max(1))) + L
        k = np.searchsorted(at + R, now, side="right")
        out = []
        for back in (1, 2):
            j = np.where(k >= back, at[np.maximum(k - back, 0)] if len(at) else -1, -1)
            out += [np.where(j >= 0, x[np.maximum(j, 0)], NAN), j]
        return out
    (a, ai, a2, a2i), (b, bi, b2, b2i) = last_two(h), last_two(-l)
    return a, ai, a2, a2i, -b, bi, -b2, b2i


@lists
def structure(c, ph, phi, pl, pli):
    """(+1 after a close above the last swing high, -1 after one below the last swing low; the breaking candle; 1 where it turned)."""
    n = len(c)
    st, ev, fl, s, bh, bl = [0.0] * n, [0.0] * n, [0] * n, 0, -1, -1
    for i in range(n):
        if phi[i] >= 0 and phi[i] != bh and c[i] > ph[i]:
            ev[i], bh, fl[i], s = 1.0, phi[i], int(s != 1), 1
        elif pli[i] >= 0 and pli[i] != bl and c[i] < pl[i]:
            ev[i], bl, fl[i], s = -1.0, pli[i], int(s != -1), -1
        st[i] = float(s)
    return np.array(st), np.array(ev), np.array(fl)


@lists
def vwap_day(h, l, c, v, e):
    """The volume-weighted average price since 00:00 UTC (5:30 am India) and its deviation."""
    w, s, pv, vv, pp, key = [], [], 0.0, 0.0, 0.0, -1
    for i in range(len(c)):
        k = (e[i] - 1) // DAY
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
            s.append(math.sqrt(max(pp / vv - m * m, 0.0)))
        else:
            w.append(p)
            s.append(0.0)
    return np.array(w), np.array(s)


def value_area(hist: list, tot: float, pct: float, x0: int, x1: int) -> tuple[int, int, int]:
    """(busiest row, lowest and highest row of the area that holds `pct` of the volume)."""
    p = x0
    for k in range(x0, x1 + 1):
        if hist[k] > hist[p]:
            p = k
    x = y = p
    s = hist[p]
    while s < pct * tot and (x > x0 or y < x1):
        dn = hist[x - 1] if x > x0 else -1.0
        up = hist[y + 1] if y < x1 else -1.0
        if up >= dn:
            y += 1
            s += up
        else:
            x -= 1
            s += dn
    return p, x, y


def profile(h: list, l: list, v: list, a: int, b: int, nb: int, pct: float) -> tuple:
    """Volume by price of minutes [a, b) in `nb` rows: (busiest price, upper and lower edge of the value area, lowest price, row height, rows)."""
    none = NAN, NAN, NAN, NAN, NAN, None
    if b <= a:
        return none
    hi, lo, hist, tot = max(h[a:b]), min(l[a:b]), [0.0] * nb, 0.0
    if hi <= lo:
        return none
    w = (hi - lo) / nb
    for i in range(a, b):
        x, y = min(max(int((l[i] - lo) / w), 0), nb - 1), min(max(int((h[i] - lo) / w), 0), nb - 1)
        q = v[i] / (y - x + 1)
        for k in range(x, y + 1):
            hist[k] += q
        tot += v[i]
    if tot <= 0:
        return none
    p, x, y = value_area(hist, tot, pct, 0, nb - 1)
    return lo + (p + 0.5) * w, lo + (y + 1) * w, lo + x * w, lo, w, hist


# -- the market ------------------------------------------------------------------------------------------------------------------------

@dataclass
class Bars:
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    e: np.ndarray                                                     # the minute after each candle, from the frame's first minute
    n: int


class Frame:
    """Candles and lines from `base` on, a Wednesday 00:00 UTC. The long frame is made of hours since January 2025, a short one of the minutes of
    the last weeks; a short frame's charts of an hour and more are cut out of the long one, so that none of its averages starts anew."""

    def __init__(self, base: int, unit: int, cols: tuple, long: "Frame | None" = None, flow: tuple | None = None, ether: tuple | None = None):
        self.base, self.unit, self.long, self.flow5, self.ether = base, unit, long, flow, ether
        self.o, self.h, self.l, self.c, self.v = cols
        self.n, self.memo = len(self.c) * unit, {}

    def kept(self, key, make):
        if key not in self.memo:
            self.memo[key] = make()
        return self.memo[key]

    def line(self, key: tuple, tf: int, make):
        """What `make` works out of a frame's chart `tf`, once; from the long frame for an hour and more."""
        if self.long is None or tf < 60:
            return self.kept(key, lambda: make(self))
        k = (self.base - self.long.base) // tf
        return self.kept(key, lambda: tuple(x[k:] for x in q) if isinstance(q := self.long.line(key, tf, make), tuple) else q[k:])

    def b(self, tf: int, off: int = 0) -> Bars:
        def make():
            if self.long is not None and tf >= 60:
                B, gone = self.long.b(tf, off), self.base - self.long.base
                k = gone // tf
                return Bars(*(getattr(B, x)[k:] for x in "ohlcv"), B.e[k:] - gone, max(B.n - k, 0))
            q, a = tf // self.unit, off // self.unit
            m = max((len(self.c) - a) // q, 0)
            r = lambda x: x[a:a + m * q].reshape(m, q)                # noqa: E731
            return Bars(r(self.o)[:, 0], r(self.h).max(1), r(self.l).min(1), r(self.c)[:, -1], r(self.v).sum(1), off + (np.arange(m) + 1) * tf, m)
        return self.kept(("b", tf, off), make)

    def ema(self, tf, n):
        return self.line(("ema", tf, n), tf, lambda D: ema(D.b(tf).c, n))

    def sma(self, tf, n):
        return self.line(("sma", tf, n), tf, lambda D: sma(D.b(tf).c, n))

    def vsma(self, tf, n):
        return self.line(("vsma", tf, n), tf, lambda D: sma(D.b(tf).v, n))

    def sd(self, tf, n):
        return self.line(("sd", tf, n), tf, lambda D: stdev(D.b(tf).c, n))

    def body(self, tf):
        """The usual body: the mean of the last 20."""
        return self.line(("body", tf), tf, lambda D: sma(np.abs(D.b(tf).c - D.b(tf).o), 20))

    def atr(self, tf, n=14):
        return self.line(("atr", tf, n), tf, lambda D: atr(D.b(tf).h, D.b(tf).l, D.b(tf).c, n))

    def rsi(self, tf, n):
        return self.line(("rsi", tf, n), tf, lambda D: rsi(D.b(tf).c, n))

    def macd(self, tf, a, b, s):
        def make(D):
            x, k = D.ema(tf, a) - D.ema(tf, b), max(a, b) - 1
            y = np.full(len(x), NAN)
            y[k:] = ema(x[k:], s)
            return x, y
        return self.line(("macd", tf, a, b, s), tf, make)

    def st(self, tf, n, m):
        return self.line(("st", tf, n, m), tf, lambda D: supertrend(D.b(tf).h, D.b(tf).l, D.b(tf).c, D.atr(tf, n), m))

    def hh(self, tf, n):
        return self.line(("hh", tf, n), tf, lambda D: highest(D.b(tf).h, n))

    def ll(self, tf, n):
        return self.line(("ll", tf, n), tf, lambda D: lowest(D.b(tf).l, n))

    def vwap(self, tf):
        return self.line(("vwap", tf), tf, lambda D: vwap_day(*(getattr(D.b(tf), x) for x in "hlcve")))

    def piv(self, tf, L, R=None, close=False):
        R, k = R or L, (self.base - self.long.base) // tf if self.long is not None and tf >= 60 else 0

        def make(D):
            B = D.b(tf)
            return pivots(B.c, B.c, L, R) if close else pivots(B.h, B.l, L, R)

        def cut():                                                    # a swing before the frame began counts as none
            return tuple(np.where(x >= k, x - k, -1) if j % 2 and k else x for j, x in enumerate(self.line(("piv", tf, L, R, close), tf, make)))
        return self.kept(("pivots", tf, L, R, close), cut)

    def struct(self, tf, L):
        def make(D):
            q = D.piv(tf, L)
            return structure(D.b(tf).c, q[0], q[1], q[4], q[5])
        return self.line(("struct", tf, L), tf, make)

    def seen(self, tf, x, high, off=0):
        """x (one value for each candle of the higher chart) as known at each close of chart `tf`: its last FINISHED candle's."""
        i = np.minimum((self.b(tf).e - off) // high - 1, len(x) - 1)
        return np.where(i >= 0, np.asarray(x, float)[np.maximum(i, 0)], NAN) if len(x) else np.full(len(i), NAN)

    def flow(self, tf):
        """(taker buys less taker sells, volume) of each candle on Binance's perpetual; nan where a 5-minute candle is missing."""
        def make():
            n5 = self.n // 5
            q = np.full((2, n5), NAN)
            if self.flow5 is not None and len(self.flow5[0]):
                k = (np.asarray(self.flow5[0], np.int64) - self.base) // 5
                ok = (k >= 0) & (k < n5)
                for j in (0, 1):
                    q[j, k[ok]] = np.asarray(self.flow5[1 + j], float)[ok]
            m = self.b(tf).n
            return tuple(x[:m * (tf // 5)].reshape(m, tf // 5).sum(1) for x in q)
        return self.kept(("flow", tf), make)

    def day(self) -> tuple:
        """Minutes as lists, for the volume profiles (a short frame's)."""
        return self.kept("lists", lambda: (self.h.tolist(), self.l.tolist(), self.v.tolist()))


# -- a rule, written for a buyer ---------------------------------------------------------------------------------------------------------

def at_market(ts, sl, tp1=NAN, tp2=NAN, tx=INF):
    return ts, 1, 0, NAN, 0, NAN, NAN, sl, tp1, tp2, tx, NAN


def limit(ts, px, te, dead, sl, tp1=NAN, back=NAN):
    """A limit order at px until minute te, off once price falls to `dead`; `back`: the price that brings the stop to the entry."""
    return ts, 1, 2, px, te, dead, NAN, sl, tp1, NAN, INF, back


def rsum(x, n):
    s = np.cumsum(np.r_[0, np.asarray(x, float)])
    i = np.arange(1, len(s))
    return s[i] - s[np.maximum(i - n, 0)]


def lag(x, k=1, fill=NAN):
    y = np.full(len(x), fill, dtype=float if isinstance(fill, float) else x.dtype)
    if k < len(x):
        y[k:] = x[:len(x) - k]
    return y


def xup(a, b):
    r = np.zeros(len(a), bool)
    r[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1])
    return r


class View:
    """The market as a buyer sees it (sg = 1), or upside down for the sells (sg = -1)."""

    def __init__(self, D: Frame, tf: int, sg: int):
        self.D, self.tf, self.sg = D, tf, sg
        B = self.B = D.b(tf)
        self.v, self.e, self.n = B.v, B.e, B.n
        self.o, self.h, self.l, self.c = (B.o, B.h, B.l, B.c) if sg > 0 else (-B.o, -B.l, -B.h, -B.c)

    def ema(self, n):
        return self.sg * self.D.ema(self.tf, n)

    def sma(self, n):
        return self.sg * self.D.sma(self.tf, n)

    def atr(self):
        return self.D.atr(self.tf)

    def body(self):
        return self.D.body(self.tf)

    def piv(self, L, R=None, tf=None, close=False):
        p = self.D.piv(tf or self.tf, L, R, close)
        return p if self.sg > 0 else (-p[4], p[5], -p[6], p[7], -p[0], p[1], -p[2], p[3])

    def struct(self, L, tf=None):
        q = self.D.struct(tf or self.tf, L)
        return q if self.sg > 0 else (-q[0], -q[1], q[2])

    def seen(self, x, high):
        return self.D.seen(self.tf, x, high)

    def hi(self, n):
        return self.D.hh(self.tf, n) if self.sg > 0 else -self.D.ll(self.tf, n)

    def lo(self, n):
        return self.D.ll(self.tf, n) if self.sg > 0 else -self.D.hh(self.tf, n)

    def on(self, tf):
        return View(self.D, tf, self.sg)

    def flow(self):
        d, v = self.D.flow(self.tf)
        return self.sg * d, v

    def pin(self, wick):
        r = self.h - self.l
        return (r > 0) & (np.minimum(self.o, self.c) - self.l >= wick * r)

    def engulfing(self):
        o, c = self.o, self.c
        o1, c1 = lag(o), lag(c)
        return (c > o) & (c1 < o1) & (c >= o1) & (o <= c1 + 0.05 * (o1 - c1))

    def orders(self, on, sl=NAN, tp1=NAN, tp2=NAN, typ=0, px=NAN, bars=1, dead=NAN, tx=INF):
        """One order for each candle where `on` is true."""
        i = np.flatnonzero(on[:self.n])
        od = np.empty((len(i), 12))
        od[:, 0], od[:, 1], od[:, 2], od[:, 4], od[:, 6], od[:, 11] = self.e[i], 1, typ, self.e[i] + bars * self.tf, NAN, NAN
        for j, x in ((3, px), (5, dead), (7, sl), (8, tp1), (9, tp2), (10, tx)):
            od[:, j] = x[i] if isinstance(x, np.ndarray) else x
        return od

    def loop(self, fn, *a):
        """The orders of one of the study's candle by candle loops."""
        out = []
        fn(self.o, self.h, self.l, self.c, self.e, *a, out)
        return np.array(out, float).reshape(-1, 12)


def both(D, p, f, tf=None):
    """The rule for the buys, the sells or both; an order's sell is its mirror image."""
    out = []
    for sg in {0: (1, -1), 1: (1,), 2: (-1,)}[p.get("dirn", 0)]:
        od = f(View(D, tf or p["tf"], sg))
        if sg < 0 and len(od):
            q = od.copy()
            q[:, 1], q[:, 3], q[:, 5], q[:, 6] = -1, -od[:, 3], -od[:, 6], -od[:, 5]
            for j in (7, 8, 9, 11):
                q[:, j] = -od[:, j]
            od = q
        if len(od):
            out.append(od)
    od = np.concatenate(out) if out else np.empty((0, 12))
    return od[np.argsort(od[:, 0], kind="stable")]


RULES: dict = {}


def rule(sid: str, weeks: int = 6, **p):
    """Registers a strategy with its settings as taught; `weeks`: how much of the shorter charts it needs."""
    def deco(fn):
        RULES[sid] = fn, p, weeks
        return fn
    return deco


# -- averages, bands, indicators ---------------------------------------------------------------------------------------------------------

def _cross(D, p, a, b, ok=None, sl=None):
    def f(V):
        x = xup(V.sg * a, V.sg * b)
        if ok is not None:
            x &= ok(V)
        return V.orders(x, sl(V) if sl else NAN)
    return dict(od=both(D, p, f), tf=p["tf"], xl=a < b, xs=a > b)


@rule("A004-1", tf=5, n1=9, n2=20, days=5, tol=.0015, near=12, sln=5, rr1=1.5)
def a004_1(D, p):
    def f(V):
        x, q, y = xup(V.ema(p["n1"]), V.ema(p["n2"])), V.piv(3, 3, 60), np.zeros(V.n, bool)
        at = np.flatnonzero(x)
        y[at[_at_level(V.l, V.e, at, q[4], q[5], p["days"] * DAY, p["tol"], p["near"])]] = True
        return V.orders(y, V.lo(p["sln"]))
    return dict(od=both(D, p, f))


@lists
def _at_level(l, e, idx, pl, pli, look, tol, near):
    """For each signal candle: did one of the last `near` lows come within tol of an hourly swing low of the last `look` minutes?"""
    r = np.zeros(len(idx), bool)
    for q, i in enumerate(idx):
        b = min(e[i] // 60 - 1, len(pl) - 1)
        if b < 0:
            continue
        lo, k, last = min(l[max(0, i - near + 1):i + 1]), b, -1
        while k >= 0 and (b - k) * 60 < look:
            if pli[k] >= 0 and pli[k] != last:
                last = pli[k]
                if (b - last) * 60 < look and abs(lo - pl[k]) <= tol * abs(lo):
                    r[q] = True
                    break
                k = last
            else:
                k -= 1
    return r


@rule("A037-3", tf=60, n1=7, n2=30, sln=10)
def a037_3(D, p):
    a, b, B = D.sma(p["tf"], p["n1"]), D.sma(p["tf"], p["n2"]), D.b(p["tf"])
    ok = _out_of_the_box(a, b, B.h, B.l, B.c)
    return _cross(D, p, a, b, lambda V: ok, lambda V: V.lo(p["sln"]))


@lists
def _out_of_the_box(a, b, h, l, c):
    """False while price stays inside the range of the last three losing crosses."""
    n = len(c)
    ok, s, px, last, lose, hi, lo, inbox, starts = [True] * n, 0, 0.0, 0, 0, NAN, NAN, False, [0, 0, 0]
    for i in range(1, n):
        if inbox and (c[i] > hi or c[i] < lo):
            inbox, lose = False, 0
        x = 1 if (a[i] > b[i] and a[i - 1] <= b[i - 1]) else -1 if (a[i] < b[i] and a[i - 1] >= b[i - 1]) else 0
        if x:
            if s != 0:
                lose = lose + 1 if s * (c[i] - px) < 0 else 0
                starts = [starts[1], starts[2], last]
                if lose >= 3 and not inbox:
                    hi, lo, inbox = max(h[starts[0]:i + 1]), min(l[starts[0]:i + 1]), True
            s, px, last = x, c[i], i
        ok[i] = not inbox
    return np.array(ok)


@rule("A053-1", tf=15, n1=9, n2=20, ht=60, hn=50)
def a053_1(D, p):
    t = D.seen(p["tf"], D.b(p["ht"]).c - D.ema(p["ht"], p["hn"]), p["ht"])
    return _cross(D, p, D.ema(p["tf"], p["n1"]), D.ema(p["tf"], p["n2"]), lambda V: V.sg * t > 0)


@rule("B089-1", tf=3, n1=9, n2=21)
def b089_1(D, p):
    return _cross(D, p, D.ema(p["tf"], p["n1"]), D.ema(p["tf"], p["n2"]))


@rule("A033-1", tf=15, a=30, b=50, cc=100, tight=.0015, look=30, pv=5, rr1=2.0)
def a033_1(D, p):
    def f(V):
        a, b, d, q = V.ema(p["a"]), V.ema(p["b"]), V.ema(p["cc"]), V.piv(p["pv"])
        w = np.maximum(np.maximum(a, b), d) - np.minimum(np.minimum(a, b), d)
        was = rsum(w < p["tight"] * np.abs(V.c), p["look"]) > 0
        return V.orders(was & (a > b) & (b > d) & (V.c > q[0]) & (lag(V.c) <= q[0]), np.minimum(q[4], d) - .0002 * np.abs(V.c))
    return dict(od=both(D, p, f))


@rule("A035-1", tf=15, n=200, rn=14, mid=50, k=2.0, rr1=2.0, dirn=1)
def a035_1(D, p):
    r = D.rsi(p["tf"], p["rn"])

    def f(V):
        on = (V.c > V.ema(p["n"])) & ((r if V.sg > 0 else 100 - r) > p["mid"]) & V.engulfing()
        return V.orders(on, V.c - p["k"] * (V.h - V.l))
    return dict(od=both(D, p, f))


@rule("A011-1", tf=15, n1=9, n2=20, sw=5, maxx=4, val=3, rr1=2.0)
def a011_1(D, p):
    def f(V):
        a, b = V.ema(p["n1"]), V.ema(p["n2"])
        lo, hi, s = np.minimum(a, b), np.maximum(a, b), V.c > b
        crossings = rsum(np.r_[False, s[1:] != s[:-1]], 30)
        on = (V.c > hi) & (V.lo(3) <= hi) & (rsum(V.c < lo, 3) == 0) & (V.c > V.o) & (crossings <= p["maxx"])
        return V.orders(on, V.lo(p["sw"]) - .0002 * np.abs(V.c), typ=1, px=V.h, bars=p["val"])
    return dict(od=both(D, p, f))


def _pullback(D, p, hours=None):
    def f(V):
        a, b = V.ema(p["n1"]), V.ema(p["n2"])
        hi = np.maximum(a, b)
        on = (a > b) & (V.c > hi) & (V.l <= hi) & (rsum(V.c < b, 3) == 0) & (V.c > V.o)
        if hours:                                                     # minutes after 5:30 am India
            x = V.e % DAY
            on &= (x >= hours[0]) & (x < hours[1])
        return V.orders(on, V.lo(p["sw"]) - .0002 * np.abs(V.c))
    return both(D, p, f)


@rule("A055-1", tf=15, n1=9, n2=20, sw=10, win=1, ride=1)
def a055_1(D, p):
    od = _pullback(D, p, (750, 1110) if p["win"] else None)
    if not p["ride"]:
        return dict(od=od)
    c, e = D.b(p["tf"]).c, D.ema(p["tf"], p["n2"])
    return dict(od=od, tf=p["tf"], xl=c < e, xs=c > e)


@rule("A055-2", tf=240, n1=9, n2=20, sw=10, pv=3, tlm=1)
def a055_2(D, p):
    q = D.piv(p["tf"], p["pv"])
    return dict(od=_pullback(D, p), tf=p["tf"], tl=q[4], ts=q[0])


@rule("B006-1", tf=5, n1=50, n2=200, ht=60, buf=.0002, val=6, rr1=1.5, rr2=2.0, f1=.5)
def b006_1(D, p):
    ht, k = p["ht"], p["val"]
    a, b = (D.seen(p["tf"], D.b(ht).c - D.ema(ht, n), ht) for n in (50, 200))

    def f(V):
        x, y = V.ema(p["n1"]), V.ema(p["n2"])
        on = (V.sg * a > 0) & (V.sg * b > 0) & (x > y) & (rsum(V.l <= x, k) > 0) & (rsum(V.c < x, k) == 0) & (V.c > V.o) & (V.c > lag(V.h))
        return V.orders(on & (V.h > lag(V.h)), V.lo(k) - p["buf"] * np.abs(V.c))
    return dict(od=both(D, p, f))


@lists
def _heikin_ashi(o, h, l, c):
    ho, hc = [(o[0] + c[0]) / 2], []
    for i in range(len(c)):
        hc.append((o[i] + h[i] + l[i] + c[i]) / 4)
        if i:
            ho.append((ho[i - 1] + hc[i - 1]) / 2)
    return np.array(ho), np.array(hc)


@rule("B113-1", weeks=1, tf=1, ht=5, n=21, big=2.0, val=5, sw=1, rr1=2.0)
def b113_1(D, p):
    ht, H, m = p["ht"], D.b(p["ht"]), D.ema(p["ht"], p["n"])
    ho, hc = _heikin_ashi(H.o, H.h, H.l, H.c)
    t = D.seen(p["tf"], np.where(np.minimum(ho, hc) > m, 1.0, np.where(np.maximum(ho, hc) < m, -1.0, 0.0)), ht)

    def f(V):
        x = V.ema(p["n"])
        on = (V.sg * t > 0) & (np.minimum(V.o, V.c) > x) & (V.c > V.o) & (V.h - V.l <= p["big"] * V.atr())
        return V.orders(on, V.lo(p["sw"]), typ=1, px=V.h, bars=p["val"])
    return dict(od=both(D, p, f))


@rule("A037-2", tf=5, n=10, m=3.0, near=12, sw=10, old=12, tlm=1)
def a037_2(D, p):
    tf = p["tf"]
    line, d = D.st(tf, p["n"], p["m"])

    def f(V):
        on = (V.sg * d > 0) & (V.sg * lag(d, 1, 0.0) < 0) & (rsum(_day_low(V.l, DAY // tf, p["old"]), p["near"]) > 0)
        return V.orders(on, V.lo(p["sw"]))
    return dict(od=both(D, p, f), tf=tf, xl=d < 0, xs=d > 0, tl=np.where(d > 0, line, NAN), ts=np.where(d < 0, line, NAN))


@lists
def _day_low(l, per, old):
    """Where a candle reaches the day's low, once the day is `old` candles old."""
    r, lo = np.zeros(len(l), bool), 0.0
    for i, x in enumerate(l):
        q = i % per
        if q == 0:
            lo = x
            continue
        if q >= old and x <= lo:
            r[i] = True
        lo = min(lo, x)
    return r


def _middle(D, tf, n):
    return (D.hh(tf, n) + D.ll(tf, n)) / 2


@rule("A040-1", tf=1440, a=9, b=26, cc=52, dirn=1)
def a040_1(D, p):
    tf, B = p["tf"], D.b(p["tf"])
    one, two = (_middle(D, tf, p["a"]) + _middle(D, tf, p["b"])) / 2, _middle(D, tf, p["cc"])
    f = lambda V: V.orders((V.c > V.o) & (V.sg * one > V.sg * two) & (V.c > V.sg * one) & (np.arange(V.n) >= p["cc"]))      # noqa: E731
    return dict(od=both(D, p, f), tf=tf, xl=(B.c < B.o) & (B.c < one), xs=(B.c > B.o) & (B.c > one))


@rule("A057-1", tf=60, a=9, b=26, cc=52, wait=2)
def a057_1(D, p):
    tf = p["tf"]
    t, k, two = (_middle(D, tf, p[x]) for x in ("a", "b", "cc"))
    one = (t + k) / 2

    def f(V):
        x, sl, on = xup(V.sg * t, V.sg * k), np.full(V.n, NAN), np.zeros(V.n, bool)
        sure = (V.c > lag(V.h, p["b"])) & (V.sg * one > V.sg * two) & (V.sg * t > V.sg * k)
        for w in range(p["wait"], -1, -1):                            # the confirmations come w candles after the cross
            y = lag(x, w, False) & sure
            for u in range(w):
                y = y & ~lag(sure, u + 1, False)
            on |= y
            sl[y] = lag(V.l, w)[y]
        return V.orders(on & (np.arange(V.n) > 80), sl)
    return dict(od=both(D, p, f), tf=tf, xl=t < k, xs=t > k)


@lists
def _money_flow(h, l, c, v, n):
    out, a, s, q = [], [], 0.0, 0.0
    for i in range(len(c)):
        r = h[i] - l[i]
        a.append(0.0 if r <= 0 else ((c[i] - l[i]) - (h[i] - c[i])) / r * v[i])
        s += a[i]
        q += v[i]
        if i >= n:
            s -= a[i - n]
            q -= v[i - n]
        out.append(s / q if i >= n - 1 and q > 0 else NAN)
    return np.array(out)


@rule("A040-2", tf=15, n=20, a=12, b=26, s=9, sw=10, rr1=1.5)
def a040_2(D, p):
    tf = p["tf"]
    m, s = D.macd(tf, p["a"], p["b"], p["s"])
    q = D.line(("cmf", tf, p["n"]), tf, lambda d: _money_flow(*(getattr(d.b(tf), x) for x in "hlcv"), p["n"]))
    return dict(od=both(D, p, lambda V: V.orders(xup(V.sg * m, V.sg * s) & (V.sg * q > 0), V.lo(p["sw"]))))


@rule("A364-1", tf=15, n=14, lo=30, m=9, w=10, bexit=1)
def a364_1(D, p):
    tf, c, r, m = p["tf"], D.b(p["tf"]).c, D.rsi(p["tf"], p["n"]), D.ema(p["tf"], p["m"])

    def f(V):
        q = r if V.sg > 0 else 100 - r
        a, b = xup(q, np.full(len(q), float(p["lo"]))), xup(V.c, V.sg * m)
        on = (a & (rsum(b, p["w"]) > 0) & (V.c > V.sg * m)) | (b & (rsum(a, p["w"]) > 0))
        return V.orders(on, np.minimum(lag(V.l), V.l))
    return dict(od=both(D, p, f), **(dict(tf=tf, xl=c < m, xs=c > m) if p["bexit"] else {}))


@rule("A019-1", tf=1, k=1.0, rr1=1.5)
def a019_1(D, p):
    def f(V):
        w, s = D.vwap(p["tf"])
        return V.loop(_band, V.sg * w - p["k"] * s)
    return dict(od=both(D, p, f))


@lists
def _band(o, h, l, c, e, lb, out):
    ext, lo, day = False, 0.0, -1
    for i in range(len(c)):
        d = (e[i] - 1) // DAY
        if d != day:
            day, ext = d, False
        if c[i] < lb[i] and not ext:
            ext, lo = True, l[i]
        if ext:
            lo = min(lo, l[i])
            if c[i] > o[i] and l[i] > lb[i]:
                out.append(at_market(e[i], lo - .0001 * abs(c[i])))
                ext = False


@rule("A392-1", tf=10, n=12, tol=.001, from_=120, buf=.002, rr1=2.0)
def a392_1(D, p):
    w = D.vwap(p["tf"])[0]

    def f(V):
        q, m = V.sg * w, V.sma(p["n"])
        on = (lag(V.c) > lag(q)) & (lag(V.c) > lag(m)) & (V.l <= q + p["tol"] * np.abs(q)) & (V.c > q) & (V.c > V.o) & (V.e % DAY >= p["from_"])
        return V.orders(on, np.minimum(V.l, q - p["buf"] * np.abs(q)), tx=(V.e // DAY + 1) * 1440.0 - 1)
    return dict(od=both(D, p, f))


@rule("A392-2", tf=10, n=15, m=2.0, sn=12, pct=.2, look=100, rec=5, from_=120, rr1=1.0)
def a392_2(D, p):
    tf = p["tf"]
    mid, sd, w = D.sma(tf, p["n"]), D.sd(tf, p["n"]), D.vwap(tf)[0]
    rank = D.line(("rank", tf, p["n"], p["look"]), tf, lambda d: _rank(d.sd(tf, p["n"]) / d.b(tf).c, p["look"]))

    def f(V):
        squeezed = lag(rsum(rank <= p["pct"], p["rec"])) > 0
        on = squeezed & (V.c > V.sg * mid + p["m"] * sd) & (V.c > V.sg * w) & (V.c > V.sma(p["sn"])) & (V.e % DAY >= p["from_"])
        return V.orders(on, V.sg * mid, tx=(V.e // DAY + 1) * 1440.0 - 1)
    return dict(od=both(D, p, f))


def _rank(x, n):
    """The share of the last n values that were smaller."""
    out = np.full(len(x), NAN)
    if len(x) > n:
        out[n:] = (sliding_window_view(x, n)[:-1] < x[n:, None]).sum(1) / n
    return out


# -- candle ranges, legs, gaps, trend lines ----------------------------------------------------------------------------------------------

@lists
def _gap_entry(o, h, l, c, e, tf, av, EV, kb, frac, TE, out):
    """After each event (known from, the pattern may start, low of the move, -, search until, target): the first gap up, a limit order inside it."""
    n = len(c)
    for known, begin, ext, _, until, tp in EV:
        i = max(int(begin) // tf + 2, 2)
        while i < n and e[i] <= until:
            if e[i] > known and l[i] < ext:
                break
            if l[i] > h[i - 2] and c[i - 1] > o[i - 1] and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
                px, ok, j = l[i] - frac * (l[i] - h[i - 2]), True, i + 1
                while j < n and e[j] <= known:
                    if l[j] <= px:
                        ok = False
                    j += 1
                if ok:
                    ts = max(e[i], int(known))
                    out.append(limit(ts, px, ts + TE * tf, ext, ext - BUF * abs(ext), tp))
                    break
            i += 1


@lists
def _line_entry(o, h, l, c, e, tf, EV, W, TE, out):
    """After each event: a line at the open of the last red run into the low; once a candle closes above it, a limit order at the line."""
    n = len(c)
    for known, begin, _, _, until, tp in EV:
        i, lo, line, cnt = max(int(begin) // tf, 3), 1e18, NAN, 0
        while i < n and e[i] <= until:
            if l[i] < lo:
                lo, m = l[i], i
                if c[m] >= o[m]:
                    m -= 1
                if c[m] >= o[m]:
                    m -= 1
                if c[m] < o[m]:
                    while m > 1 and c[m - 1] < o[m - 1]:
                        m -= 1
                    line = o[m]
                else:
                    line = h[i]
            if e[i] >= known:
                cnt += 1
                if c[i] > line and c[i] > o[i]:
                    out.append(limit(e[i], line, e[i] + TE * tf, lo, lo - BUF * abs(lo), tp))
                    break
                if cnt > W:
                    break
            i += 1


@lists
def _swept_range(h, l, c, e, tf, W):
    """A candle that takes out the low of the one before and closes back inside it."""
    out = []
    for i in range(1, len(c)):
        if l[i] < l[i - 1] < c[i] < h[i - 1] and h[i] <= h[i - 1]:
            out.append((e[i], e[i] - tf, l[i], h[i - 1], e[i] + W, NAN))
    return out


@rule("A018-1", ht=60, tf=5, w=60, kb=1.5, frac=0., te=24, rr1=2.0)
def a018_1(D, p):
    def f(V):
        H = V.on(p["ht"])
        return V.loop(_gap_entry, p["tf"], V.body(), _swept_range(H.h, H.l, H.c, H.e, p["ht"], p["w"]), p["kb"], p["frac"], p["te"])
    return dict(od=both(D, p, f))


@rule("A018-4", tf=60, pv=5, q=.62, slq=1.02, te=48, need=1, rr1=2.0)
def a018_4(D, p):
    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_leg, p["tf"], q[0], q[1], V.struct(p["pv"])[0], p["need"], p["q"], p["slq"], p["te"])
    return dict(od=both(D, p, f))


@lists
def _leg(o, h, l, c, e, tf, ph, phi, st, need, q, slq, TE, out):
    """A close above the last swing high starts a leg from its low; a limit order at q of the pull-back from the running high, placed anew at
    every candle; one entry for each leg."""
    on, lo, hi, used, t0 = False, 0.0, 0.0, -1, 0
    for i in range(1, len(c)):
        if phi[i] >= 0 and phi[i] != used and c[i] > ph[i] and (not need or st[i - 1] >= 0):
            used = phi[i]
            lo, hi, on, t0 = min(l[phi[i]:i + 1]), max(h[phi[i]:i + 1]), True, i
        elif on:
            px = hi - q * (hi - lo)                                   # the order that was live during this candle
            if l[i] <= px or l[i] <= lo or i - t0 > TE:
                on = False
                continue
            hi = max(hi, h[i])
        if on:
            r = hi - lo
            px = hi - q * r
            if c[i] > px:
                out.append(limit(e[i], px, e[i] + tf, NAN, hi - slq * r))


@rule("A018-5", tf=15, pv=2, gap=60, mind=0., rr1=2.0)
def a018_5(D, p):
    el, eh = D.ether[0], D.ether[1]                                   # ether's lows and highs, hour by hour

    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_divergence, el if V.sg > 0 else -eh, q[4], q[5], q[6], q[7], p["pv"], p["gap"], p["mind"])
    return dict(od=both(D, p, f))


@lists
def _divergence(o, h, l, c, e, xl, pl, pli, pl2, pl2i, R, gap, mind, out):
    """Bitcoin's swing low is higher than the one before, ether's at the same candles is lower."""
    seen = -1
    for i in range(1, len(c)):
        if pli[i] == seen or pl2i[i] < 0 or xl[i] != xl[i]:          # ether's candle is not here yet: the next pass looks again
            continue
        seen = a = pli[i]
        b = pl2i[i]
        if a - b > gap or i - a != R:
            continue
        x, y = min(xl[max(a - R, 0):a + R + 1]), min(xl[max(b - R, 0):min(b + R + 1, i + 1)])
        if pl[i] > pl2[i] + mind * abs(pl[i]) and x < y - mind * abs(y):
            out.append(at_market(e[i], pl[i] - .0002 * abs(pl[i])))


@rule("A016-2", tf=60, n=50, kb=1.5, frac=.5, sb=.1, cap=3.0, te=48)
def a016_2(D, p):
    return dict(od=both(D, p, lambda V: V.loop(_gap_middle, p["tf"], V.atr(), V.ema(p["n"]), p["kb"], p["frac"], p["sb"], p["cap"], 30, p["te"])))


@lists
def _gap_middle(o, h, l, c, e, tf, a, m, kb, frac, sb, cap, look, TE, out):
    for i in range(22, len(c)):
        if l[i] > h[i - 2] and c[i - 1] - o[i - 1] >= kb * a[i - 2] and c[i] > m[i]:
            g = l[i] - h[i - 2]
            px, sl = l[i] - frac * g, h[i - 2] - sb * g
            R, t = px - sl, max(h[max(0, i - look):i + 1])
            if t < px + R or t > px + cap * R:
                t = px + cap * R
            out.append(limit(e[i], px, e[i] + TE * tf, sl, sl, t))


@rule("A009-1", ht=60, tf=15, pv=3, rr1=2.0, ber=1.0)
def a009_1(D, p):
    def f(V):
        q = V.piv(p["pv"], None, p["ht"])
        return V.loop(_trend_line, p["ht"], *q[:5], 20)
    return dict(od=both(D, p, f))


@lists
def _trend_line(o, h, l, c, e, H, ph, phi, ph2, ph2i, pl, sln, out):
    """The first close across the line through the higher chart's last two falling highs."""
    used = -1
    for i in range(1, len(c)):
        b = min(e[i] // H - 1, len(ph) - 1)
        if b < 0 or ph2i[b] < 0 or ph[b] >= ph2[b]:
            continue
        s = (ph[b] - ph2[b]) / (phi[b] - ph2i[b])
        now, before = ph[b] + s * (e[i] / H - 1 - phi[b]), ph[b] + s * (e[i - 1] / H - 1 - phi[b])
        if phi[b] != used and c[i] > now and c[i - 1] <= before:
            used, sl = phi[b], pl[b]
            if not sl < c[i]:
                sl = min(l[max(0, i - sln):i + 1])
            out.append(at_market(e[i], sl - .0002 * abs(sl)))


@rule("A021-1", tf=15, n=200, pv=5, minr=2.0, xn=20, age=200, ber=1.0)
def a021_1(D, p):
    c, x = D.b(p["tf"]).c, D.ema(p["tf"], p["xn"])

    def f(V):
        return V.loop(_line_and_ema, V.ema(p["n"]), V.ema(p["xn"]), *V.piv(p["pv"])[:4], p["minr"], p["age"], .0003)
    return dict(od=both(D, p, f), tf=p["tf"], xl=c < x, xs=c > x)


@lists
def _line_and_ema(o, h, l, c, e, m, ma, ph, phi, ph2, ph2i, minr, maxage, buf, out):
    used = -1
    for i in range(1, len(c)):
        if ph2i[i] < 0 or ph[i] >= ph2[i] or phi[i] == used or i - ph2i[i] > maxage:
            continue
        s = (ph[i] - ph2[i]) / (phi[i] - ph2i[i])
        if c[i] > ph[i] + s * (i - phi[i]) and c[i - 1] <= ph[i] + s * (i - 1 - phi[i]):
            used = phi[i]
            if c[i] > m[i] and c[i] > ma[i] and c[i] > o[i] and ph2[i] - c[i] >= minr * (c[i] - l[i]):
                out.append(at_market(e[i], l[i] - buf * abs(l[i])))


@rule("A021-2", tf=15, n=200, st=.03, tol=.005, pv=5, look=100, dirn=2)
def a021_2(D, p):
    return dict(od=both(D, p, lambda V: V.loop(_stretched, V.ema(p["n"]), p["st"], p["tol"], p["look"], *V.piv(p["pv"]), .0003)))


@lists
def _stretched(o, h, l, c, e, m, st, tol, look, ph, phi, ph2, ph2i, pl, pli, pl2, pl2i, buf, out):
    """Written for buys, far below the EMA; the strategy uses it upside down."""
    used = -1
    for i in range(1, len(c)):
        if ph2i[i] < 0 or pl2i[i] < 0 or pli[i] == used:
            continue
        if i - pl2i[i] > look or abs(pl[i] - pl2[i]) > tol * abs(c[i]) or not min(pl[i], pl2[i]) < m[i] - st * abs(m[i]) or ph[i] >= ph2[i]:
            continue
        s = (ph[i] - ph2[i]) / (phi[i] - ph2i[i])
        if c[i] > ph[i] + s * (i - phi[i]) and c[i] < m[i]:
            used, sl = pli[i], min(pl[i], pl2[i])
            out.append(at_market(e[i], sl - buf * abs(sl), m[i]))


# -- open gaps, changes of character, New York --------------------------------------------------------------------------------------------

def _gaps(W: View, kb: float) -> tuple:
    """(upper edge, lower edge, known from) of every gap up of a chart that a big candle left."""
    a, g = W.body(), np.zeros(W.n, bool)
    g[2:] = (W.l[2:] > W.h[:-2]) & (W.c[1:-1] - W.o[1:-1] >= kb * np.nan_to_num(a[:-2], nan=1e18))
    return W.l[g], W.h[np.flatnonzero(g) - 2], W.e[g]


def open_gaps(l: list, e: list, gaps: tuple, T: list, B: list) -> tuple[np.ndarray, list, list]:
    """Per candle: does its low reach a gap that is still open? A gap is gone once price has gone through it; of more than 64 the oldest 16 go."""
    T, B, hit, (gt, gb, ge), g = list(T), list(B), np.zeros(len(l), bool), (x.tolist() for x in gaps), 0
    top, m = max(T, default=-INF), len(ge)
    for i, x in enumerate(l):
        if x <= top:
            hit[i] = True
            keep = [j for j, y in enumerate(B) if x > y]
            if len(keep) < len(T):
                T, B = [T[j] for j in keep], [B[j] for j in keep]
                top = max(T, default=-INF)
        while g < m and ge[g] <= e[i]:
            if len(T) == 64:
                T, B = T[16:], B[16:]
            T.append(gt[g])
            B.append(gb[g])
            top = max(T)
            g += 1
    return hit, T, B


class Gaps:
    """The open 15-minute gaps since JOIN. Which ones were open then comes with the seed: price may take years to come back to one."""

    def __init__(self, frame: Frame, seed: dict):
        self.D, self.seed = frame, seed                               # a frame of minutes that begins a week before JOIN

    def hit(self, sg: int, kb: float, tf: int) -> tuple[int, np.ndarray]:
        """(the minute the first candle begins, does each candle of chart `tf` reach an open gap?)."""
        def make():
            V, W, k = View(self.D, tf, sg), View(self.D, 15, sg), (JOIN - self.D.base) // tf
            gt, gb, ge = _gaps(W, kb)
            new, name = ge > JOIN - self.D.base, f"{'buy' if sg > 0 else 'sell'}_{kb}_{tf}"
            return JOIN, open_gaps(V.l[k:].tolist(), V.e[k:].tolist(), (gt[new], gb[new], ge[new]), self.seed[f"{name}_T"].tolist(), self.seed[f"{name}_B"].tolist())[0]
        return self.D.kept(("hit", sg, kb, tf), make)

    def of(self, V: View, kb: float) -> np.ndarray:
        """The same for the candles of a view."""
        begin, x = self.hit(V.sg, kb, V.tf)
        return x[(V.D.base - begin) // V.tf:][:V.n]


def _yesterday(V):
    """High and low of the last finished day, as known at each candle's close."""
    B = V.D.b(DAY)
    hi, lo = (B.h, B.l) if V.sg > 0 else (-B.l, -B.h)
    i = (V.e - 1) // DAY - 1
    return tuple(np.where(i >= 0, x[np.clip(i, 0, len(x) - 1)], NAN) if len(x) else np.full(V.n, NAN) for x in (hi, lo))


@lists
def _character(o, h, l, c, e, tf, evx, fl, ok, q0, q1, behind, TE, maxleg, out):
    """A candle that turns the structure up: limit order at the middle of the newest gap that lies in the wanted part of the pull-back."""
    for i in range(3, len(c)):
        if evx[i] != 1 or fl[i] != 1 or not ok[i]:
            continue
        x = i
        for j in range(i, max(i - maxleg, 2) - 1, -1):
            if l[j] < l[x]:
                x = j
        hi = max(h[x:i + 1])
        w = hi - l[x]
        if w <= 0:
            continue
        for g in range(i, x + 1, -1):
            if l[g] > h[g - 2] and g - 2 >= x - 1:
                px = (l[g] + h[g - 2]) / 2
                q = (hi - px) / w
                if q < q0 or q > q1 or any(l[j] <= px for j in range(g + 1, i + 1)):
                    continue
                sl = min(l[g - 1], l[g - 2]) if behind else l[x]
                out.append(limit(e[i], px, e[i] + TE * tf, sl, sl - BUF * abs(sl), NAN, hi))
                break


@rule("A028-1", weeks=1, tf=1, ht=15, pv=3, near=60, q0=.5, q1=1.0, slm_=0, te=60, rr1=4.0)
def a028_1(D, p):
    def f(V):
        s, (ph, pl), t = V.struct(p["pv"]), _yesterday(V), .0002 * np.abs(V.c)
        near = D.gaps.of(V, 1.5) | ((V.l <= pl + t) & (V.h >= pl - t)) | ((V.l <= ph + t) & (V.h >= ph - t))
        ok = rsum(near, max(1, p["near"] // p["tf"])) > 0
        return V.loop(_character, p["tf"], s[1], s[2], ok, p["q0"], p["q1"], p["slm_"], p["te"], 120)
    return dict(od=both(D, p, f))


def new_york_open(day: int) -> int:
    """9:30 am in New York on a UTC day (days since 1970), in minutes since 1970."""
    d = date(1970, 1, 1) + timedelta(days=day)
    return int(datetime(d.year, d.month, d.day, 9, 30, tzinfo=NEW_YORK).timestamp()) // 60


@rule("A030-1", weeks=2, tf=1, pv=3, win=120, q0=.45, q1=.70, slm_=1, te=60, rr1=4.0)
def a030_1(D, p):
    def f(V):
        s, d = V.struct(p["pv"]), V.e // DAY
        opens = np.array([new_york_open(D.base // DAY + k) - D.base for k in range(int(d[-1]) + 1)])
        x = V.e - opens[d]
        return V.loop(_character, p["tf"], s[1], s[2], (x > 0) & (x <= p["win"]), p["q0"], p["q1"], p["slm_"], p["te"], 120)
    return dict(od=both(D, p, f))


@rule("A034-1", weeks=2, tf=5, s0=825, ln=15, last=600, slm_=0, rr1=2.0, dmax=1)
def a034_1(D, p):
    return dict(od=both(D, p, lambda V: V.loop(_opening_range, p["tf"], p["s0"], p["ln"], p["last"], p["slm_"])))


@lists
def _opening_range(o, h, l, c, e, tf, s0, ln, last, far, out):
    """The first close beyond the day's range [s0, s0 + ln), if the other side did not break first."""
    n, nb = len(c), DAY // tf
    for d in range(n // nb + 1):
        a = d * nb + s0 // tf
        z = a + ln // tf
        if z >= n:
            break
        hi, lo = max(h[a:z]), min(l[a:z])
        if not hi > lo:
            continue
        for b in range(z, min(n, z + last // tf)):
            if c[b] < lo:
                break
            if c[b] > hi:
                out.append(at_market(e[b], lo if far else (hi + lo) / 2))
                break


@rule("A039-1", tf=5, ht=60, pv=3, sp=3, z0=.5, brk=.786, slq=.886, tpq=0., day=1)
def a039_1(D, p):
    def f(V):                                                         # `day` is 0 in the version here: no daily direction asked
        q, s = V.piv(p["pv"], None, p["ht"], True), V.piv(p["sp"], None, None, True)
        return V.loop(_swing_fibonacci, p["ht"], q[0], q[1], q[4], q[5], s[0], s[1], p["z0"], p["brk"], p["slq"], p["tpq"])
    return dict(od=both(D, p, f))


@lists
def _swing_fibonacci(o, h, l, c, e, H, ph, phi, pl, pli, sph, sphi, z0, brk, slq, tpq, out):
    """After a close in the pull-back zone of the higher chart's last upswing: buy when the last small swing high breaks."""
    key, on, hi, lo, mn, t0 = -1, False, 0.0, 0.0, 1e18, 0
    for i in range(1, len(c)):
        b = min(e[i] // H - 1, len(ph) - 1)
        if b < 0 or phi[b] < 0 or pli[b] < 0:
            continue
        if phi[b] > pli[b] and phi[b] != key:
            key, hi, lo, mn, t0, j = phi[b], ph[b], pl[b], 1e18, -1, i
            on = hi > lo
            while j > 0 and e[j] > (key + 1) * H:                     # closes since the swing high
                mn = min(mn, c[j])
                j -= 1
            if mn < hi - z0 * (hi - lo):
                t0 = i
        if not on:
            continue
        mn, w = min(mn, c[i]), hi - lo
        if c[i] > hi or mn < hi - brk * w:
            on = False
            continue
        if t0 < 0 and c[i] <= hi - z0 * w:
            t0 = i
        if t0 >= 0 and sphi[i] >= t0 - 20 and c[i] > sph[i] and c[i - 1] <= sph[i] and c[i] <= hi - (z0 - .15) * w:
            out.append(at_market(e[i], hi - slq * w, hi - tpq * w))
            on = False


# -- retests, traps, flips, bias ---------------------------------------------------------------------------------------------------------

@rule("A041-2", tf=15, ht=60, pv=5, maxc=2.5, tol=.001, look=24, sln=1, rr1=2.0)
def a041_2(D, p):
    def f(V):
        q = V.piv(p["pv"], None, p["ht"])
        level, no = V.seen(q[0], p["ht"]), np.nan_to_num(V.seen(q[1], p["ht"]), nan=-1.0)
        return V.loop(_retest, level, no, V.atr(), p["maxc"], p["tol"], p["look"], p["sln"])
    return dict(od=both(D, p, f))


@lists
def _retest(o, h, l, c, e, L, no, at, maxc, tol, look, sln, out):
    """The first close beyond a level (once for each), then the first candle that comes back to it and closes beyond it again."""
    used, n = -1, len(c)
    for i in range(20, n):
        if L[i] != L[i] or no[i] == used or not c[i] > L[i]:
            continue
        if not c[i - 1] <= L[i]:
            if no[i] != no[i - 1]:
                used = no[i]                                          # already beyond it when it became known
            continue
        used, v = no[i], L[i]
        if h[i] - l[i] > maxc * at[i]:
            continue
        for j in range(i + 1, min(n, i + 1 + look)):
            if c[j] < v - tol * abs(v):
                break
            if l[j] <= v + tol * abs(v) and c[j] > v and c[j] > o[j]:
                s = min(l[max(j - sln + 1, 0):j + 1])
                out.append(at_market(e[j], s - BUF * abs(s)))
                break


@rule("A054-1", tf=5, pv=12, mn=.0002, within=12, age=1440, hold=0)
def a054_1(D, p):
    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_trap, p["tf"], q[4], q[5], q[0], p["mn"], p["within"], p["age"], p["hold"])
    return dict(od=both(D, p, f))


rule("A065-1", tf=15, pv=5, mn=.0002, within=12, age=4320, hold=1, f1=.65, bea=1)(a054_1)


@lists
def _trap(o, h, l, c, e, tf, pl, pli, ph, mn, within, age, hold, out):
    """A swing low is broken and won back within some candles: buy; the target is the last swing high, or twice the stop if that is too close."""
    used, s, lv, ext, t0, held = -1, 0, 0.0, 0.0, 0, 0
    for i in range(1, len(c)):
        if s == 0 and pli[i] >= 0 and pli[i] != used and l[i] < pl[i] - mn * abs(pl[i]):
            used = pli[i]
            if (i - pli[i]) * tf > age:
                continue
            s, lv, ext, t0, held = 1, pl[i], l[i], i, 0
        if s == 1:
            ext = min(ext, l[i])
            if i - t0 > within:
                s = 0
                continue
            if c[i] > lv:
                held += 1
                if held > hold:
                    sl, t, s = ext - BUF * abs(ext), ph[i], 0
                    if not (t == t and t - c[i] >= c[i] - sl):
                        t = c[i] + 2 * (c[i] - sl)
                    out.append(at_market(e[i], sl, t, t + (t - c[i]) * .8))
            else:
                held = 0


@rule("A066-2", tf=1440, te=3, dirn=1)
def a066_2(D, p):
    B = D.b(p["tf"])

    def f(V):
        ph = lag(V.h)
        return V.orders((V.c > V.o) & (V.c > ph), V.l - BUF * np.abs(V.l), typ=2, px=ph, bars=p["te"], dead=V.l)
    return dict(od=both(D, p, f), tf=p["tf"], xl=B.c < lag(B.l), xs=B.c > lag(B.h))


@rule("A129-1", tf=1440, hold=1, slx=0)
def a129_1(D, p):
    def f(V):
        s = (V.h + V.l) / 2 if p["slx"] else V.l
        return V.orders((V.c > lag(V.h)) & (V.c >= V.o), s - BUF * np.abs(s), tx=V.e + p["hold"] * p["tf"] - 1.0)
    return dict(od=both(D, p, f))


# -- order flow and volume by price --------------------------------------------------------------------------------------------------------

@rule("A348-6", weeks=2, tf=15, pv=3, gap=60, rr1=2.0)
def a348_6(D, p):
    def f(V):
        d, _ = V.flow()
        run, q = np.cumsum(np.nan_to_num(d)), V.piv(p["pv"])
        a, b = q[5], q[7]
        new = (a != lag(a, 1, -1)) & (b >= 0) & (np.arange(V.n) - a == p["pv"]) & (a - b <= p["gap"]) & np.isfinite(d)
        return V.orders(new & (q[4] < q[6]) & (run[np.maximum(a, 0)] > run[np.maximum(b, 0)]), q[4] - BUF * np.abs(V.c))
    return dict(od=both(D, p, f))


@rule("B171-1", tf=15, sw=4, rr1=2.0, mv=0.)
def b171_1(D, p):
    def f(V):
        d, _ = V.flow()
        on = (lag(d, 2) < lag(d)) & (lag(d) < d) & (lag(d, 2) < 0) & (d > 0) & (V.c < lag(V.c, 3)) & (lag(V.c, 3) - V.c >= p["mv"] * V.atr())
        return V.orders(on, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=both(D, p, f))


@rule("B037-1", weeks=1, tf=5, pct=.7, te=2, vw=1, rr1=1.0)
def b037_1(D, p):
    tf, (h, l, v), w = p["tf"], D.day(), D.vwap(p["tf"])[0]
    poc, vah, val = np.array([profile(h, l, v, i * tf, i * tf + tf, 12, p["pct"])[:3] for i in range(D.b(tf).n)]).T

    def f(V):
        P, H, L = (poc, vah, val) if V.sg > 0 else (-poc, -val, -vah)
        on = (H > lag(H)) & (L > lag(L)) & (V.c > V.o) & (V.flow()[0] > 0) & (P < V.c)
        if p["vw"]:
            on &= V.c > V.sg * w
        return V.orders(on, L - BUF * np.abs(V.c), typ=2, px=P, bars=p["te"])
    return dict(od=both(D, p, f))


def _day_so_far(h, l, v, tf, pct, rb, n):
    """Volume by price of the day so far at each candle's close: busiest price, upper and lower edge of the value area."""
    out = np.full((3, n), NAN)
    for i in range(n):
        a = i * tf
        if a % DAY == 0:
            mid = (h[a] + l[a]) / 2
            w, H, x0, x1, tot = rb * (h[a] + l[a]) / 2, [0.0] * 4000, 3999, 0, 0.0
            base = mid - 2000 * w
        for m in range(a, a + tf):
            x, y = min(max(int((l[m] - base) / w), 0), 3999), min(max(int((h[m] - base) / w), 0), 3999)
            z = v[m] / (y - x + 1)
            for k in range(x, y + 1):
                H[k] += z
            x0, x1 = min(x0, x), max(x1, y)
            tot += v[m]
        if tot > 0:
            p, x, y = value_area(H, tot, pct, x0, x1)
            out[:, i] = base + (p + .5) * w, base + (y + 1) * w, base + x * w
    return out


@rule("A348-4", weeks=1, tf=15, pct=.7, frm=240, sw=2, rr1=2.0, poc=0)
def a348_4(D, p):
    tf, (h, l, v) = p["tf"], D.day()
    poc, vah, val = _day_so_far(h, l, v, tf, p["pct"], .0005, D.b(tf).n)

    def f(V):
        low = lag(val if V.sg > 0 else -vah)
        on = (V.l <= low) & (V.c > low) & (V.c > V.o) & (lag(V.c) > low) & (V.e % DAY >= p["frm"] + tf)
        return V.orders(on, V.lo(p["sw"]) - BUF * np.abs(V.c), lag(V.sg * poc) if p["poc"] else NAN)
    return dict(od=both(D, p, f))


@rule("A375-1", weeks=1, tf=3, first=6, te=3, near=.0005, maxs=.01, rr1=2.0)
def a375_1(D, p):
    tf, k, (h, l, v) = p["tf"], p["first"], D.day()
    line = np.array([profile(h, l, v, a, a + k, 20, .7)[0] for a in range(0, D.n - k + 1, DAY)])

    def f(V):
        x = V.sg * line[np.minimum((V.e - 1) // DAY, len(line) - 1)]
        on = (V.c > x) & (V.c > V.o) & (V.l <= x + p["near"] * np.abs(x)) & ((V.e - 1) % DAY + 1 - tf >= k) & (V.h - V.l <= p["maxs"] * np.abs(V.c))
        return V.orders(on, V.l - .0001 * np.abs(V.l), typ=1, px=V.h, bars=p["te"], dead=V.l)
    return dict(od=both(D, p, f))


@rule("B104-1", weeks=2, tf=5, thr=.35, mx=5, t0=630, t1=930, sln=1, body=.5)
def b104_1(D, p):
    h, l, v = D.day()
    days = D.kept("days", lambda: [profile(h, l, v, d * DAY, d * DAY + DAY, 60, .7) for d in range(D.n // DAY)])

    def f(V):
        rows = []                                                     # yesterday's rows with little volume between busier ones
        for *_, lo, w, H in days:
            t = p["thr"] * max(H) if H else 0.0
            few = [] if not H else sorted((H[k], k) for k in range(2, len(H) - 2) if H[k] <= t and H[k] <= min(H[k - 1], H[k + 1], H[k - 2], H[k + 2]))
            rows.append(sorted(V.sg * (lo + (k + .5) * w) for _, k in few[:p["mx"]]))
        return V.loop(_thin_rows, rows, p["t0"], p["t1"], p["sln"], p["body"])
    return dict(od=both(D, p, f))


@lists
def _thin_rows(o, h, l, c, e, R, t0, t1, sln, body, out):
    for i in range(1, len(c)):
        x, d = e[i] % DAY, (e[i] - 1) // DAY - 1
        if x < t0 or x > t1 or d < 0 or d >= len(R) or c[i] <= o[i] or c[i] - o[i] < body * (h[i] - l[i]):
            continue
        for a, v in enumerate(R[d]):
            if c[i] > v and c[i - 1] <= v:
                s = min(l[max(i - sln + 1, 0):i + 1])
                s -= BUF * abs(s)
                out.append(at_market(e[i], s, next((y for y in R[d][a + 1:] if y - c[i] >= c[i] - s), c[i] + 2 * (c[i] - s))))
                break


# -- breaks, gaps and lines on finished candles ---------------------------------------------------------------------------------------------

@rule("A418-3", tf=15, pv=10, kb=1.2, hold=1440, dirn=1)
def a418_3(D, p):
    def f(V):
        lv, b, s = lag(V.piv(p["pv"])[0]), lag(V.c) - lag(V.o), lag(V.h, 2)
        on = (b >= p["kb"] * lag(V.atr(), 2)) & (lag(V.c) > lv) & (lag(V.c, 2) <= lv) & (V.l > s)
        return V.orders(on, s - .0003 * np.abs(s), tx=V.e + float(p["hold"]))
    return dict(od=both(D, p, f))


@rule("B005-1", tf=5, ht=60, gt=15, pv=3, kb=1.0, sp=3, f1=.5, bea=1, rr2=3.0, dirn=2)
def b005_1(D, p):
    def f(V):
        q, st = V.piv(p["sp"], None, 15), V.seen(V.struct(p["pv"], p["ht"])[0], p["ht"])
        s, t = V.seen(q[4], 15), V.seen(q[0], 15)
        s = np.where(s < V.lo(3), s, V.lo(3))
        on = (st > 0) & (rsum(D.gaps.of(V, p["kb"]), 3) > 0) & (V.c > V.o) & (lag(V.c) <= lag(V.o)) & (t > V.c)
        return V.orders(on, s - BUF * np.abs(V.c), t)
    return dict(od=both(D, p, f))


@lists
def _first_touch(o, h, l, c, e, tf, av, kb, life, W):
    """Gaps up by a big candle; the first later candle that comes back into one gives the event."""
    out, n = [], len(c)
    for i in range(22, n):
        if l[i] > h[i - 2] and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
            for j in range(i + 1, min(n, i + 1 + life)):
                if l[j] <= l[i]:
                    if c[j] >= h[i - 2] - (l[i] - h[i - 2]):
                        out.append((e[j], e[j] - tf, l[j], h[i - 2], e[j] + W, NAN))
                    break
    return out


@rule("B019-1", tf=60, pv=3, kb=1.5, life=120, w=12, te=12, rr1=2.0)
def b019_1(D, p):
    def f(V):
        tf, st = p["tf"], V.struct(p["pv"])[0]
        E = _first_touch(V.o, V.h, V.l, V.c, V.e, tf, V.body(), p["kb"], p["life"], p["w"] * tf * 2)
        E = sorted((x for x in E if st[int(x[1]) // tf - 1] > 0), key=lambda x: x[0])
        return V.loop(_line_entry, tf, E, p["w"], p["te"])
    return dict(od=both(D, p, f))


@rule("B019-3", tf=60, kb=1.5, life=60, w=12, te=24, rr1=2.0)
def b019_3(D, p):
    def f(V):
        od = V.loop(_broken_gap, p["tf"], V.body(), p["kb"], p["life"], p["w"], p["te"])
        return od[np.argsort(od[:, 0], kind="stable")]
    return dict(od=both(D, p, f))


@lists
def _broken_gap(o, h, l, c, e, tf, av, kb, life, W, TE, out):
    """A gap down that a close breaks upward becomes support, once price also closes above the start of the last fall."""
    n, G = len(c), []
    for i in range(22, n):
        keep = []
        for g in G:
            if i - g > life:
                continue
            zt = l[g - 2]
            if not c[i] > zt:
                keep.append(g)
                continue
            x = g
            for j in range(g, i + 1):
                if l[j] < l[x]:
                    x = j
            q = x
            if c[q] >= o[q]:
                q -= 1
            if c[q] >= o[q]:
                q -= 1
            if c[q] < o[q]:
                while q > 1 and c[q - 1] < o[q - 1]:
                    q -= 1
                line = o[q]
            else:
                line = h[x]
            for b in range(i, min(n, i + W)):
                if l[b] < l[x] or (b > i and l[b] <= zt):             # a new low, or the first touch came before the confirmation
                    break
                if c[b] > line and c[b] > zt:
                    out.append(limit(e[b], zt, e[b] + TE * tf, l[x], l[x] - BUF * abs(l[x])))
                    break
        G = keep
        if h[i] < l[i - 2] and o[i - 1] - c[i - 1] >= kb * av[i - 2] and len(G) < 60:
            G.append(i)


@rule("B062-1", tf=5, N=36, tch=2, kb=1.5, xn=9, xon=1, rr1=3.0)
def b062_1(D, p):
    tf, N, c, m = p["tf"], p["N"], D.b(p["tf"]).c, D.ema(p["tf"], p["xn"])

    def f(V):
        hi = V.hi(N)
        on = (V.c > lag(hi)) & (V.c - V.o >= p["kb"] * lag(V.atr())) & (_touches(V.h, N, hi, V.lo(N)) >= p["tch"])
        return V.orders(on, V.l - BUF * np.abs(V.l))
    return dict(od=both(D, p, f), **(dict(tf=tf, xl=c < m, xs=c > m) if p["xon"] else {}))


def _touches(h, N, hi, lo):
    """How often price came close to the high of the last N candles, one visit counted once."""
    out = np.zeros(len(h))
    if len(h) > N:
        near = sliding_window_view(h, N)[:-1] >= (hi[N - 1:-1] - .15 * (hi[N - 1:-1] - lo[N - 1:-1]))[:, None]
        out[N:] = near[:, 0] + (near[:, 1:] & ~near[:, :-1]).sum(1)
    return out


@rule("B104-3", tf=5, pv=12, vr=1.5, body=0., sln=1, rr1=2.0)
def b104_3(D, p):
    usual = D.vsma(p["tf"], 20)

    def f(V):
        top = V.piv(p["pv"])[0]
        on = (V.c > top) & (lag(V.c) <= top) & (V.v >= p["vr"] * lag(usual)) & (V.c - V.o >= p["body"] * (V.h - V.l)) & (V.c > V.o)
        return V.orders(on, V.lo(p["sln"]) - BUF * np.abs(V.l))
    return dict(od=both(D, p, f))


@rule("B090-1", tf=1440, drop=.15, n=5, vr=2.0, wait=10, tlm=1, dirn=1)
def b090_1(D, p):
    tf, B, usual = p["tf"], D.b(p["tf"]), D.vsma(p["tf"], 20)

    def f(V):
        top = lag(V.hi(p["n"]))
        panic = (1 - V.l / top if V.sg > 0 else V.l / top - 1) >= p["drop"]
        panic &= rsum(V.v >= p["vr"] * lag(usual), p["n"]) > 0
        on = lag(rsum(panic, p["wait"]) > 0, 1, False) & (V.c > lag(V.h)) & (lag(V.c) <= lag(V.h, 2))
        return V.orders(on, V.lo(p["wait"]) - BUF * np.abs(V.c))
    return dict(od=both(D, p, f), tf=tf, tl=B.l, ts=B.h)


@rule("B101-2", tf=60, pv=5, q=.618, sq=.382, te=96, rr1=2.0)
def b101_2(D, p):
    return dict(od=both(D, p, lambda V: V.loop(_win_back, *V.piv(p["pv"])[4:6], p["q"], p["sq"], p["te"])))


@lists
def _win_back(o, h, l, c, e, pl, pli, q, sq, TE, out):
    """A leg down that broke the last swing low; a close back above its 61.8%."""
    used, on, hi, lo, t = -1, False, 0.0, 0.0, 0
    for i in range(1, len(c)):
        if pli[i] >= 0 and pli[i] != used and c[i] < pl[i]:
            used, hi, lo, on, t = pli[i], max(h[pli[i]:i + 1]), min(l[pli[i]:i + 1]), True, i
            continue
        if not on:
            continue
        if l[i] < lo:
            lo, t = l[i], i
        w = hi - lo
        if i - t > TE:
            on = False
        elif c[i] > lo + q * w:
            on = False
            if c[i] < hi:
                out.append(at_market(e[i], lo + sq * w))


@rule("B119-2", tf=15, per=10080, wick=.5, inn=0, rr1=2.0)
def b119_2(D, p):
    off = 5 * DAY                                                     # a week begins on Monday 5:30 am India
    B = D.b(p["per"], off)

    def f(V):
        j = (V.e - 1 - off) // p["per"] - 1
        g = lambda x: np.where(j >= 0, x[np.clip(j, 0, B.n - 1)], NAN)                                                         # noqa: E731
        lo, bd = g(B.l if V.sg > 0 else -B.h), g(np.minimum(B.o, B.c) if V.sg > 0 else -np.maximum(B.o, B.c))
        on = (V.l <= bd) & (V.l > lo) & (V.c > V.o) & (V.pin(p["wick"]) | V.engulfing())
        return V.orders(on, (V.l if p["inn"] else lo) - BUF * np.abs(V.c))
    return dict(od=both(D, p, f))


@rule("B145-1", tf=30, kb=1.0, q=.5, te=1, rr1=2.0)
def b145_1(D, p):
    def f(V):
        hi, lo = V.hi(2), V.lo(2)
        px = hi - p["q"] * (hi - lo)
        on = (lag(V.c) - lag(V.o) >= p["kb"] * lag(V.atr(), 2)) & (V.c > V.o) & (px < V.c)
        return V.orders(on, lo - BUF * np.abs(lo), typ=2, px=px, bars=p["te"])
    return dict(od=both(D, p, f))


# -- big candles: half at once, half after the next one, a size of its own ------------------------------------------------------------------

@rule("A007-1", tf=240, lo=.01, hi=.03, f0=.5, r4=0., boost=1., nl=5)
@rule("A007-2", tf=240, lo=.01, hi=.03, f0=.5, r4=4., boost=5., nl=5)
def a007(D, p):
    """No orders: Desk.big looks at the candles itself."""
    B = D.b(p["tf"])
    return dict(big=(B.o, B.h, B.l, B.c))


# -- when trades are allowed -----------------------------------------------------------------------------------------------------------------

HOURS = {1: (24, 40), 2: (14, 40), 3: (0, 14)}                       # half hours after 5:30 am India: 5:30 pm - 1:30 am, 12:30 pm - 1:30 am, 5:30 am - 12:30 pm
TREND = {1: (60, 200, 1), 2: (240, 50, 1), 3: (240, 200, 1), 4: (1440, 20, 1), 5: (1440, 50, 1), 6: (240, 50, -1), 7: (1440, 20, -1)}


def allowed(D: Frame, p: dict, minute: int, side: int) -> bool:
    """The version's hours, days, trend and volatility at the half hour `minute` lies in. D: the long frame."""
    t = (minute - D.base) // 30 * 30
    if p.get("sess") and not HOURS[p["sess"]][0] <= t % DAY // 30 < HOURS[p["sess"]][1]:
        return False
    if p.get("wk") and (t // DAY + 2) % 7 >= 5:                      # 0 = Monday; Monday to Friday only
        return False
    if p.get("trend"):
        tf, n, way = TREND[p["trend"]]
        c, m = D.b(tf).c, D.ema(tf, n)
        j = min(t // tf - 1, len(c) - 1)
        if j < 0 or not side * way * (c[j] - m[j]) > 0:
            return False
    if p.get("vol"):                                                  # the hour's ATR 24 against its median of 30 days
        a = D.kept("vol", lambda: D.atr(60, 24) / D.b(60).c)
        j = min(t // 60 - 1, len(a) - 1)
        k = j - j % 6                                                 # refreshed every 6 hours, as in the study
        if k < 720:
            return False
        z = a[j] - np.nanmedian(a[k - 719:k + 1])
        if not (z < 0 if p["vol"] == 1 else z > 0):
            return False
    return True


# -- the trades ------------------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Version:
    id: str                                                           # BYT-A007-2-V263; V000 is the strategy exactly as taught
    sid: str
    vid: str
    p: dict


VERSIONS = tuple(Version(f"BYT-{s}-V{n:03d}", s, f"V{n:03d}", {**RULES[s][1], **x}) for s, n, x in (*BEST50, *((s, 0, {}) for s in TAUGHT)))
BY_ID = {v.id: v for v in VERSIONS}


class Tape:
    """The minutes themselves from `first` on, and Delta's funding: what an order meets."""

    def __init__(self, first: int, o, h, l, c, fund: tuple):
        self.first, self.end = first, first + len(c)
        self.o, self.h, self.l, self.c = (x.tolist() for x in (o, h, l, c))
        self.ft, self.fr, self.rates = np.asarray(fund[0], np.int64), np.asarray(fund[1], float), {}

    def funding(self, a: int, b: int) -> float:
        """The rates a buyer paid at the exchanges after minute a up to minute b, as a share of the position."""
        got = 0.0
        for m in range(a // EIGHT + 1, b // EIGHT + 1):
            if m not in self.rates:
                j = int(np.searchsorted(self.ft, m * EIGHT * 60, side="right")) - 1
                fresh = j >= 0 and m * EIGHT * 60 - int(self.ft[j]) < EIGHT * 60
                self.rates[m] = (float(self.fr[j]) if fresh else FUND_RATE) / 100.0
            got += self.rates[m]
        return got

    def fill(self, od: list) -> tuple[int, float] | None:
        """The minute and the raw price at which an order fills on its own; a cancel level reached first, or in the same minute, kills it."""
        ts, sd, typ, px, te, dead_dn, dead_up = od[:7]
        n, a, o, h, l = self.end - self.first, int(ts) - self.first, self.o, self.h, self.l
        if a >= n or a < 0:
            return None
        if typ == 0:
            return a + self.first, o[a]
        up = (typ == 1) == (sd > 0)                                   # does price have to rise to the level?
        for m in range(a, min(n, int(te) - self.first)):
            if up:
                if o[m] >= px:
                    return m + self.first, o[m]
                if l[m] <= dead_dn:
                    return None
                if h[m] > px or (typ == 1 and h[m] >= px):
                    return m + self.first, px
                if h[m] >= dead_up:
                    return None
            else:
                if o[m] <= px:
                    return m + self.first, o[m]
                if h[m] >= dead_up:
                    return None
                if l[m] < px or (typ == 1 and l[m] <= px):
                    return m + self.first, px
                if l[m] <= dead_dn:
                    return None
        return None


def opened(p: dict, side: int, typ: int, raw: float, od: list) -> dict | None:
    """The stop and the targets of an order filled at `raw`; None when price is already beyond one of them."""
    sl, t1, t2, tx, back = od[7:12]
    risk = NAN
    if sl == sl:
        risk = side * (raw - sl)
        if risk <= raw * 1e-5:
            return None
        risk = max(risk * p.get("slm", 1.0), p.get("slf", 0.0) * raw)
    elif p.get("hs"):
        risk = p["hs"] * raw
    has = risk == risk
    if p.get("rr1") and has:
        t1 = raw + side * p["rr1"] * risk
    if p.get("rr2") and has:
        t2 = raw + side * p["rr2"] * risk
    if t1 == t1:
        if side * (t1 - raw) <= raw * 1e-5:
            return None
        if t2 == t2 and side * (t2 - t1) < 0:
            t2 = t1
    return {"typ": typ, "raw": raw, "risk": risk, "t1": t1, "t2": t2, "tx": tx, "back": back}


def follow(tape: Tape, p: dict, i0: int, sd: int, x: dict, exits: dict) -> dict:
    """The trade opened in minute i0, minute by minute. In a minute that reaches both the stop and the target the stop counts."""
    o, h, l, c, first, n = tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first
    raw, risk, t1, t2, tx, back, typ = (x[k] for k in ("raw", "risk", "t1", "t2", "tx", "back", "typ"))
    f1, bea, ber, trk = p.get("f1", 1.0), p.get("bea", 0), p.get("ber", NAN), p.get("trk", NAN)
    tf, base, xl, xs, tl, ts = (exits.get(k) for k in ("tf", "base", "xl", "xs", "tl", "ts"))
    if not p.get("tlm"):
        tl = ts = None
    out_on, trail = (xl if sd > 0 else xs), (tl if sd > 0 else ts)
    ruled = out_on is not None or trail is not None
    ep = raw * (1 + sd * (SLIP if typ == 0 else STOP_SLIP if typ == 1 else 0.0))
    stop = raw - sd * risk if risk == risk else -sd * 1e18
    m = i = i0 - first
    lim = min(tx, i0 + p.get("mh", INF)) - first
    left, got, fees, best, hit, moved, why = 1.0, 0.0, 0.0, raw, False, False, 5
    while m < n:
        if m > i:
            if ruled and (m + first - base) % tf == 0:
                b = (m + first - base) // tf - 1
                if out_on is not None and 0 <= b < len(out_on) and out_on[b]:
                    px, why = o[m] * (1 - sd * SLIP), 3
                    break
                if trail is not None and 0 <= b < len(trail):
                    z = trail[b]
                    if z == z and sd * (z - stop) > 0:
                        stop, moved = z, True
            if m >= lim:
                px, why = o[m] * (1 - sd * SLIP), 4
                break
        adv, fav = (l[m], h[m]) if sd > 0 else (h[m], l[m])
        if sd * (stop - adv) >= 0:
            px = o[m] if m > i and sd * (stop - o[m]) > 0 else stop
            px, why = px * (1 - sd * STOP_SLIP), 6 if moved else 1
            break
        if m > i or typ == 0:
            if not hit and t1 == t1 and sd * (fav - t1) >= 0:
                got += f1 * sd * (t1 / ep - 1)
                fees += f1 * TAKER * t1 / ep
                left -= f1
                hit = True
                if left < 1e-9:
                    left, px, why = 0.0, t1, 2
                    break
                if bea > 0 and sd * (raw - stop) > 0:
                    stop, moved = raw, True
            if (hit or t1 != t1) and t2 == t2 and sd * (fav - t2) >= 0:
                px, why = t2, 2
                break
            if sd * (fav - best) > 0:
                best = fav
            if ber == ber and risk == risk and sd * (best - raw) >= ber * risk and sd * (raw - stop) > 0:
                stop, moved = raw, True
            if back == back and sd * (fav - back) >= 0 and sd * (raw - stop) > 0:
                stop, moved = raw, True
            if trk == trk and risk == risk and sd * (best - raw) >= risk:
                z = best - sd * trk * risk
                if sd * (z - stop) > 0:
                    stop, moved = z, True
        m += 1
    if why == 5:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    got += left * sd * (px / ep - 1)
    fees += left * TAKER * px / ep + (MAKER if typ == 2 else TAKER)
    target = t2 if (hit or t1 != t1) else t1
    return {"j": m + first, "why": why, "part": hit and left > 0, "entry": ep, "gain": got, "net": got - fees - sd * tape.funding(i0, m + first),
            "stop": stop if abs(stop) < 1e17 else NAN, "target": target, "unit": risk if risk == risk else .01 * raw}


def follow_big(tape: Tape, p: dict, i0: int, sd: int, x: dict, big: tuple, base: int) -> dict:
    """Big-candle follow: half the account at the signal candle's close, half after the next such candle; the stop goes behind each new one.
    With r4, half of each part is closed at r4 times its own stop distance."""
    (bo, bh, bl, bc), o, h, l, c, first, n = big, tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first
    tf, f0, r4, stop, raw = p["tf"], p["f0"], p["r4"], x["stop"], x["raw"]
    E, W, T, H = [raw * (1 + sd * SLIP)], [f0], [raw + sd * r4 * abs(raw - stop) if r4 > 0 else NAN], [f0 / 2 if r4 > 0 else 0.0]
    m = i = i0 - first
    got, fees, paid, done = 0.0, W[0] * TAKER, 0.0, False
    while m < n:
        if m > i:
            if (m + first - base) % tf == 0:
                j = (m + first - base) // tf - 1
                if j < len(bc) and sd * (bc[j] / bo[j] - 1) > p["lo"]:
                    s2 = bl[j] if sd > 0 else bh[j]
                    if sd * (s2 - stop) > 0:
                        stop = s2
                    if len(E) == 1 and f0 < 1:
                        E.append(o[m] * (1 + sd * SLIP))
                        W.append(1 - f0)
                        fees += W[1] * TAKER
                        T.append(o[m] + sd * r4 * abs(o[m] - stop) if r4 > 0 else NAN)
                        H.append(W[1] / 2 if r4 > 0 else 0.0)
            if (m + first) % EIGHT == 0:
                paid += sd * sum(W) * tape.funding(m + first - 1, m + first)
        adv, fav = (l[m], h[m]) if sd > 0 else (h[m], l[m])
        if sd * (stop - adv) >= 0:
            px = o[m] if m > i and sd * (stop - o[m]) > 0 else stop
            px *= 1 - sd * STOP_SLIP
            done = True
            break
        for q in range(len(E)):
            if H[q] > 0 and sd * (fav - T[q]) >= 0:
                got += H[q] * sd * (T[q] / E[q] - 1)
                fees += H[q] * TAKER * T[q] / E[q]
                W[q] -= H[q]
                H[q] = 0.0
        m += 1
    if not done:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    for q in range(len(E)):
        got += W[q] * sd * (px / E[q] - 1)
        fees += W[q] * TAKER * px / E[q]
    return {"j": m + first, "why": (6 if stop != x["stop"] else 1) if done else 5, "part": False, "entry": E[0], "gain": got, "net": got - fees - paid,
            "stop": stop, "target": next((t for t, k in zip(T, H) if k > 0), NAN), "unit": abs(raw - x["stop"])}


class Pass:
    """The market once, then one account after another."""

    def __init__(self, long: Frame, shorts: dict, minutes: tuple, fund: tuple, start: int):
        self.long, self.shorts, self.minutes, self.fund, self.start = long, shorts, minutes, fund, start      # minutes: (first, o, h, l, c)
        self.first, self.now, self.tapes = minutes[0], minutes[0] + len(minutes[4]), {}

    def tape(self, since: int) -> Tape:
        """The minutes from `since` on (whole weeks, so that the accounts share them)."""
        a = max(self.first, self.first + (since - self.first) // WEEK * WEEK)
        if a not in self.tapes:
            _, o, h, l, c = self.minutes
            self.tapes[a] = Tape(a, *(x[a - self.first:] for x in (o, h, l, c)), self.fund)
        return self.tapes[a]

    def settled(self, v: Version) -> int:
        """From this minute on the rolling window gives the very orders the whole history gives (checked against it): its last week and the days
        since; three days less for the rules that only look back a week. Trades are looked for from here, however long the account has waited."""
        week = LONG + (self.now - LONG) // WEEK * WEEK - WEEK
        return week + (3 * DAY if RULES[v.sid][2] == 1 and v.p["tf"] < 60 else 0)

    def signals(self, v: Version) -> dict:
        """The version's orders (minutes since 1970) and the candles that close a trade by rule."""
        fn, _, weeks = RULES[v.sid]
        D = self.long if v.p["tf"] >= 60 else self.shorts[weeks]
        r = {"tf": None, **fn(D, v.p), "base": D.base}
        if "od" in r:
            r["od"][:, [0, 4, 10]] += D.base
        return r

    def run(self, v: Version, book: list[dict], late: float) -> tuple[list[dict], dict]:
        """(ledger documents, the last trade for the page). `book`: the account's recorded trades of the last weeks and every one that is not
        sealed, the oldest first. A sealed trade is left as it is, one not sealed is followed on from the signal kept with it; a trade the desk
        has not recorded is taken only on fresh minutes (entered at `late`, seconds since 1970, or after)."""
        free, losses, days, out, sig = self.start, 0, [], [], None
        trades = [(d["entry_t"] // 60, bool(d["open"])) for d in book if d.get("sealed")]
        for d in book:
            i0 = d["entry_t"] // 60
            days.append(i0 // DAY)
            if d.get("sealed"):
                j, why, net = d["exit_t"] // 60, d["reason"], d["r_net"]
            else:
                sig = sig or self.signals(v)
                x = {k: (NAN if q is None else q) for k, q in d["sig"].items()}
                if "tx" in x and x["tx"] != x["tx"]:
                    x["tx"] = INF
                r = self._follow(v, i0, d["side"], x, sig)
                out.append(self.doc(v, i0, d["side"], x, r))
                trades.append((i0, r["why"] == 5))
                j, why, net = r["j"], WHY[r["why"]], r["net"]
                if r["why"] == 5:
                    return out, self.fate(trades)
            losses = 0 if net > 0 else losses + 1
            free = j if why.endswith((WHY[3], WHY[4])) else j + 1      # out at a minute's open: that minute is free again
        sig = sig or self.signals(v)
        for i0, sd, x in self.found(v, sig, max(free, self.settled(v)), losses, days):
            r = self._follow(v, i0, sd, x, sig)
            if i0 * 60 >= late:
                out.append(self.doc(v, i0, sd, x, r))
                trades.append((i0, r["why"] == 5))
        return out, self.fate(trades)

    def _follow(self, v, i0, sd, x, sig) -> dict:
        tape = self.tape(i0)
        return follow_big(tape, v.p, i0, sd, x, sig["big"], sig["base"]) if "big" in sig else follow(tape, v.p, i0, sd, x, sig)

    def found(self, v: Version, sig: dict, free: int, losses: int, days: list):
        """The trades from minute `free` on, one after another: (minute, side, what was ordered)."""
        p, tape = v.p, self.tape(free - WAIT)
        if "big" in sig:
            (bo, bh, bl, bc), tf, i = sig["big"], p["tf"], max((free - 1 - sig["base"]) // p["tf"], 1)
            while i < len(bc):
                m0 = sig["base"] + (i + 1) * tf
                if m0 >= self.now:
                    return
                b = bc[i] / bo[i] - 1
                sd = 1 if b > 0 else -1
                if m0 >= free and p["lo"] < abs(b) < p["hi"] and allowed(self.long, p, m0, sd):
                    x = {"raw": tape.o[m0 - tape.first], "stop": float(bl[i] if sd > 0 else bh[i]), "size": p["boost"] if losses >= p["nl"] else 1.0}
                    yield m0, sd, x
                    r = follow_big(tape, p, m0, sd, x, sig["big"], sig["base"])
                    losses, free = (0 if r["net"] > 0 else losses + 1), r["j"] + 1
                    i = (r["j"] - sig["base"]) // tf
                    if r["why"] == 5:
                        return
                else:
                    i += 1
            return
        od = sig["od"]
        od = od[np.where(od[:, 2] == 0, od[:, 0], od[:, 4]) >= free].tolist()
        fills = sorted((f[0], k, f[1]) for k, f in ((k, tape.fill(x)) for k, x in enumerate(od)) if f is not None and f[0] >= free)
        for i0, k, raw in fills:
            sd = int(od[k][1])
            if i0 < free or not allowed(self.long, p, i0, sd) or (p.get("dmax") and days.count(i0 // DAY) >= p["dmax"]):
                continue
            x = opened(p, sd, int(od[k][2]), raw, od[k])
            if x is None:
                continue
            days.append(i0 // DAY)
            yield i0, sd, x
            r = follow(tape, p, i0, sd, x, sig)
            if r["why"] == 5:
                return
            free = r["j"] if r["why"] in (3, 4) else r["j"] + 1

    def fate(self, trades: list) -> dict:
        if not trades:
            return {}
        day, today = [t // DAY for t, _ in trades], (self.now - 1) // DAY
        return {"last_t": trades[-1][0] * 60, "taken": True, "why": None, "today": day[-1] == today, "n_today": sum(d == today for d in day)}

    def doc(self, v: Version, i0: int, sd: int, x: dict, r: dict) -> dict:
        num = lambda q: round(float(q), 6) if q == q and abs(q) != INF else None                          # noqa: E731
        day = lambda m: datetime.fromtimestamp(m * 60, timezone.utc).date().isoformat()                   # noqa: E731
        is_open, unit, px = r["why"] == 5, r["unit"], r["entry"]
        scale = px / unit
        why = WHY[r["why"]] if not r["part"] else f"part at the target, {WHY[r['why']]}"
        d = {"_id": f"{v.id}|{MARKET}|{MARKET}|{i0 * 60}|{sd}", "acct": v.id, "book": f"{v.id}|{MARKET}", "mkt": MARKET, "sym": MARKET, "variant": v.vid,
             "setup": "buy" if sd > 0 else "sell", "side": sd, "date": day(i0), "entry_t": i0 * 60, "exit_t": None if is_open else r["j"] * 60,
             "exit_date": day(r["j"]), "entry": num(px), "stop": num(r["stop"]), "target": num(r["target"]),
             "exit": num(self.minutes[4][-1] if is_open else px * (1 + sd * r["gain"])), "reason": why, "unit": num(unit), "r_net": num(r["net"] * scale),
             "r_gross": num(r["gain"] * scale), "cost_r": num((r["gain"] - r["net"]) * scale), "open": is_open, "last": num(self.minutes[4][-1]), "rank": None,
             "sig": {k: (float(q) if q == q and abs(q) != INF else None) for k, q in x.items()}}
        if x.get("size", 1.0) != 1.0:
            d["size_x"] = x["size"]
        return d


# -- the desk's prices, Binance's order flow -------------------------------------------------------------------------------------------------

BINANCE = "https://fapi.binance.com/fapi/v1/klines"
FLOW_DAYS = 14


def update_flow(path: Path, agent: str, now: float | None = None) -> int:
    """Adds the finished 5-minute candles of Binance's BTCUSDT perpetual since the last stored one (at most 5 days back): the volume that buyers
    took less the volume that sellers took, and all of it, in bitcoin."""
    now, have = now or time.time(), read_flow(path)
    since = max(int(have[0][-1]) + 5 if len(have[0]) else 0, int(now) // 300 * 5 - 5 * DAY)
    if since * 60 + 300 > now - 5:
        return 0
    q = {"symbol": "BTCUSDT", "interval": "5m", "startTime": since * 60000, "limit": 1500}
    with urllib.request.urlopen(urllib.request.Request(f"{BINANCE}?{urllib.parse.urlencode(q)}", headers={"User-Agent": agent}), timeout=6) as r:
        rows = [x for x in json.load(r) if int(x[0]) // 1000 + 300 <= now - 5]
    if not rows:
        return 0
    new = np.array([[int(x[0]) // 60000 for x in rows], [2 * float(x[9]) - float(x[5]) for x in rows], [float(x[5]) for x in rows]])
    cols = [np.r_[a, b] for a, b in zip(have, new)]
    keep = cols[0] >= int(now) // 60 - FLOW_DAYS * DAY
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: x[keep].tolist() for k, x in zip("tdv", cols)}))
    tmp.replace(path)
    return len(rows)


def read_flow(path: Path) -> tuple:
    d = json.loads(path.read_text()) if path.exists() else {}
    return tuple(np.asarray(d.get(k) or [], float) for k in "tdv")


def every_minute(first: int, t, o, h, l, c, v) -> tuple:
    """(o, h, l, c, v) of every minute from `first` to the last stored one; a minute without a trade is flat at the last close."""
    k = np.asarray(t, np.int64) // 60 - first
    ok = k >= 0
    k, n = k[ok], int(k[-1]) + 1
    at = np.zeros(n, np.int64)
    at[k] = np.arange(len(k))
    at = np.maximum.accumulate(at)
    o, h, l, c, v = (np.asarray(x, float)[ok] for x in (o, h, l, c, v))
    have = np.zeros(n, bool)
    have[k] = True
    last = c[at]
    o, h, l = (np.where(have, x[at], last) for x in (o, h, l))
    return o, np.maximum(np.maximum(o, h), last), np.minimum(np.minimum(o, l), last), last, np.where(have, v[at], 0.0)


def hourly(cols: tuple) -> tuple:
    m = len(cols[3]) // 60
    r = [x[:m * 60].reshape(m, 60) for x in cols]
    return r[0][:, 0], r[1].max(1), r[2].min(1), r[3][:, -1], r[4].sum(1)


def build(first: int, cols: tuple, seed: dict, fund: tuple, flow: tuple | None, ether: tuple | None, start: int) -> Pass:
    """`cols`: every minute from `first` on, a Wednesday 00:00 UTC at least a week before JOIN; `ether`: (first minute, every minute since)."""
    k = JOIN - first
    hours = tuple(np.r_[seed[x], y] for x, y in zip("OHLCV", hourly(tuple(x[k:] for x in cols))))
    n, lows = len(hours[3]), None
    if ether is not None and len(ether[1][3]) >= 60:
        eh = hourly(ether[1])
        lows, at = np.full((2, n), NAN), (ether[0] - LONG) // 60
        m = min(len(eh[3]), n - at)
        lows[0, at:at + m], lows[1, at:at + m] = eh[2][:m], eh[1][:m]
    long = Frame(LONG, 60, hours, None, flow, lows)
    end = first + len(cols[3])
    gaps = Gaps(Frame(JOIN - WEEK, 1, tuple(x[JOIN - WEEK - first:] for x in cols)), seed)
    long.gaps, shorts = gaps, {}
    for w in {RULES[v.sid][2] for v in VERSIONS}:
        base = LONG + (end - LONG) // WEEK * WEEK - w * WEEK          # w to w + 1 weeks back
        if base < JOIN:                                               # never on the desk: seven weeks have passed since
            raise ValueError("the rules would look back beyond the end of the seed")
        shorts[w] = Frame(base, 1, tuple(x[base - first:] for x in cols), long, flow)
        shorts[w].gaps = gaps
    return Pass(long, shorts, (first, *cols[:4]), fund, start)


def open_pass(feeds, fund: tuple, folder: Path, start_t: int, note=None) -> Pass | None:
    """The market up to the last stored minute. `feeds`: the desk's feeds module; `fund`: Delta's rates; `folder`: where the order flow is kept."""
    with np.load(SEED) as z:
        seed = {k: z[k] for k in z.files}
    first = JOIN - WEEK
    t, *q = feeds._read_cols(feeds.DELTA_STORES[MARKET], feeds._ym(first * 60), ("t", "o", "h", "l", "c", "v"))
    if not len(t) or int(t[0]) > first * 60 + 3600:
        raise RuntimeError("the desk's bitcoin minutes do not reach back to the seed")
    cols = every_minute(first, t, *q)
    end = first + len(cols[3])
    ether, begin = None, (end - LONG) // WEEK * WEEK + LONG - 5 * WEEK
    t, *q = feeds._read_cols(feeds.DELTA_STORES["ETHUSD"], feeds._ym(begin * 60), ("t", "o", "h", "l", "c", "v"))
    if len(t):
        ether = begin, every_minute(begin, t, *q)
    path = Path(folder) / "flow_5m.json"
    try:
        update_flow(path, feeds.UA)
    except Exception as exc:  # noqa: BLE001 - three accounts wait for it, the others do not
        if note:
            note(str(exc)[:200])
    return build(first, cols, seed, fund, read_flow(path), ether, start_t // 60)
