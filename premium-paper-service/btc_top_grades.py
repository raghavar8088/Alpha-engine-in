"""BTC Top Grades: ten Bitcoin futures accounts, each trading a team of up to 36 versions of nine chart rules, paper traded forward on Delta's BTCUSD
perpetual twice: once with the account's own money (1x) and once with ten times it (10x). Rs 10 lakh each, results reinvested.

The owner's ask (26 Dec 2026): "create a module below Gold Backtesting, BTC Top Grades strategies, add these 10 strategies for paper trading, two sets: 1 is
normal, no leverage, and the 2nd is 10x leverage". They are the ten best accounts of round 2,200 of a search on 25 December 2024 - 24 December 2026.
Chosen on those two years, they made +38% to +42% a month there; on 2017-2024, which the search never saw, the first made +20% in eight years (bitcoin:
+9,552%) and lost money in five of them. So nothing here is proven, and only the trades from settings.BTG_START_T on test them. Never re-tune them.

How an account works (as in the search):
  version   one rule with its settings (btc_top_grades_rows.MEMBERS). It runs on its own: one trade after another, whether an account takes them or not.
  account   its versions share one sum of money. When a version trades, the account puts its share (mostly all it has) behind it, less when the stop
            would cost more than the version allows, and only what other open trades leave free. With less than a fifth of that free it stays out.
  minute    trades that end by time go out at the minute's open, then the new ones come in, then stops and targets inside the minute; a minute that
            reaches both the stop and the target counts as the stop.
  10x       every size times ten. When the account, at the worst price of a minute, is down to 0.5% of its open position, the exchange closes everything:
            the money is gone and the account stops.

Signals come from finished candles only. Charges: taker 0.059%, maker 0.0236%, slippage 0.01% (0.035% at a stop), Delta's funding every 8 hours.

A pass reads the desk's minutes since the last one and goes on from the state it kept (a plain dict, in the database): each version's open trade and each
account's money and positions. Passes of any length give the same trades. A trade that this desk sees too late (settings.YC2_LATE_S) is not taken.

Nothing here can reach an exchange."""

from __future__ import annotations

import hashlib
import heapq
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from btc_top_grades_rows import ACCOUNTS, MEMBERS

NAN, INF = math.nan, math.inf
MARKET, STATE_ID = "BTCUSD", "btc_top_grades"                          # the state's place in the database
DAY, WEEK, EIGHT = 1440, 10080, 480
LONG = 28928160                                                       # minutes since 1970 of Wednesday 1 January 2025, 00:00 UTC: the first candle
JOIN = LONG + 96 * WEEK                                               # Wednesday 4 November 2026: the seed ends, the desk's own minutes take over
SEED = Path(__file__).resolve().parent / "btc_top_grades_seed.npz"
SHORT_WEEKS = 3                                                       # how far back the charts below one hour go
TAKER, MAKER, SLIP, STOP_SLIP = 0.00059, 0.000236, 0.0001, 0.00035
FUND_RATE = 0.01                                                      # percent per 8 hours, where no rate is stored
BUF = 0.0002                                                          # "a little beyond" = 0.02%
KEEP = 0.005                                                          # the share of the open position the exchange wants to see in the account
KEPT_DAYS = 3                                                         # a closed trade stays in the state this long: by then its day is sealed
STOP, TARGET, TIME, MOVED, FORCED = 1, 2, 4, 6, 7
WHY = {STOP: "stop", TARGET: "target", TIME: "longest hold", MOVED: "moved stop", FORCED: "closed by the exchange: the money was gone"}
IDEAS = {"A050-2": "Power candle", "A029-1": "Pullback to the zone", "B019-1": "Gap with the trend", "B062-2": "Turn after a run",
         "A003-1": "Last quarter of the range", "A029-2": "Breakout retest", "B145-1": "Two candles, one direction", "A018-4": "Fibonacci pullback",
         "A007-1": "Big candle follow"}
SETS = {"": 1.0, "-10X": 10.0}                                        # the end of an account's name: its leverage
IDS = tuple(f"BTG-{n:02d}{end}" for end in SETS for n in range(1, len(ACCOUNTS) + 1))
ROWS = hashlib.md5(repr((MEMBERS, ACCOUNTS)).encode()).hexdigest()    # a state belongs to these rows


def team(acct: str) -> tuple[tuple, float]:
    """The versions of an account, the first come first served, and its leverage."""
    return ACCOUNTS[int(acct[4:6]) - 1], SETS[acct[6:]]


# -- averages and levels ------------------------------------------------------------------------------------------------------------------------

def _smooth(x: np.ndarray, n: int, k: float | None) -> np.ndarray:
    """An exponential average that starts with the plain one of the first n values; k None: Wilder's."""
    out = np.full(len(x), NAN)
    if len(x) < n:
        return out
    x, e = x.tolist(), 0.0
    for v in x[:n]:
        e += v
    e /= n
    vals = [e]
    if k is None:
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


def atr(h, l, c, n):
    pc = np.r_[NAN, c[:-1]]
    return _smooth(np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc))), n, None)


def sma(x, n):
    out, s, x, vals = np.full(len(x), NAN), 0.0, x.tolist(), []
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        vals.append(s / n)
    out[n - 1:] = vals[n - 1:]
    return out


def highest(x, n):
    return sliding_window_view(np.r_[np.full(n - 1, -INF), x], n).max(1)


def lag(x, k=1, fill=NAN):
    y = np.full(len(x), fill, dtype=float if isinstance(fill, float) else x.dtype)
    if k < len(x):
        y[k:] = x[:len(x) - k]
    return y


def swings(x, L):
    """At each candle the last confirmed swing high of x (price, candle): higher than L candles on each side, so it is known L candles later."""
    n, at = len(x), np.empty(0, np.int64)
    if n > 2 * L:
        w = sliding_window_view(x, 2 * L + 1)
        at = np.flatnonzero((w[:, L] >= w[:, :L].max(1)) & (w[:, L] > w[:, L + 1:].max(1))) + L
    k = np.searchsorted(at + L, np.arange(n), side="right")
    j = np.where(k >= 1, at[np.maximum(k - 1, 0)] if len(at) else -1, -1)
    return np.where(j >= 0, x[np.maximum(j, 0)], NAN), j


def structure(c, ph, phi, pl, pli):
    """+1 from a close above the last swing high on, -1 from a close below the last swing low on."""
    out, s, bh, bl = [], 0.0, -1, -1
    for c_, ph_, phi_, pl_, pli_ in zip(*(x.tolist() for x in (c, ph, phi, pl, pli))):
        if phi_ >= 0 and phi_ != bh and c_ > ph_:
            bh, s = phi_, 1.0
        elif pli_ >= 0 and pli_ != bl and c_ < pl_:
            bl, s = pli_, -1.0
        out.append(s)
    return np.array(out)


# -- the market ---------------------------------------------------------------------------------------------------------------------------------

class Chart:
    """The finished candles of one length; e: the minute (since 1970) after each candle."""

    def __init__(self, tf: int, base: int, cols: tuple, unit: int):
        q, m = tf // unit, len(cols[3]) // (tf // unit)
        o, h, l, c = (x[:m * q].reshape(m, q) for x in cols)
        self.tf, self.base, self.n, self.memo = tf, base, m, {}
        self.o, self.h, self.l, self.c = o[:, 0], h.max(1), l.min(1), c[:, -1]
        self.e = base + (np.arange(m) + 1) * tf

    def kept(self, key, make):
        if key not in self.memo:
            self.memo[key] = make()
        return self.memo[key]

    def atr(self, n=14):
        return self.kept(("atr", n), lambda: atr(self.h, self.l, self.c, n))

    def ema(self, n):
        return self.kept(("ema", n), lambda: ema(self.c, n))

    def body(self):
        """The usual body: the mean of the last 20."""
        return self.kept("body", lambda: sma(np.abs(self.c - self.o), 20))

    def top(self, n):
        return self.kept(("top", n), lambda: highest(self.h, n))

    def low(self, n):
        return self.kept(("low", n), lambda: -highest(-self.l, n))

    def pivots(self, L):
        """(last swing high, its candle, last swing low, its candle)"""
        def make():
            a, b = swings(self.h, L), swings(-self.l, L)
            return a[0], a[1], -b[0], b[1]
        return self.kept(("piv", L), make)

    def trend(self, L):
        return self.kept(("trend", L), lambda: structure(self.c, *self.pivots(L)))


class View:
    """A chart as a buyer sees it (sg = 1), or upside down for the sells (sg = -1): each rule is written once, for buys."""

    def __init__(self, chart: Chart, sg: int):
        B = self.B = chart
        self.sg, self.tf, self.n, self.e = sg, B.tf, B.n, B.e
        self.o, self.h, self.l, self.c = (B.o, B.h, B.l, B.c) if sg > 0 else B.kept("upside down", lambda: (-B.o, -B.l, -B.h, -B.c))

    def atr(self):
        return self.B.atr()

    def body(self):
        return self.B.body()

    def hi(self, n):
        return self.B.top(n) if self.sg > 0 else -self.B.low(n)

    def lo(self, n):
        return self.B.low(n) if self.sg > 0 else -self.B.top(n)

    def pivots(self, L):
        a, ai, b, bi = self.B.pivots(L)
        return (a, ai, b, bi) if self.sg > 0 else (-b, bi, -a, ai)

    def trend(self, L):
        return self.sg * self.B.trend(L)

    def lists(self):
        return self.B.kept(("lists", self.sg), lambda: tuple(x.tolist() for x in (self.o, self.h, self.l, self.c, self.e)))

    def seen(self, high: "View", x):
        """x (one value for each candle of the higher chart) as known at each close here: its last finished candle's."""
        i = np.minimum((self.e - high.B.base) // high.tf - 1, len(x) - 1)
        return np.where(i >= 0, x[np.maximum(i, 0)], NAN) if len(x) else np.full(self.n, NAN)

    def from_(self, since: int, back: int = 0) -> int:
        """The first candle that closes at minute `since` or later, less `back` candles."""
        return max(int(np.searchsorted(self.e, since)) - back, 0)

    def breaks(self, L, ok=True):
        """For each swing high of L candles the first close above it (where `ok` holds), as true or false at every candle."""
        ph, phi, _, _ = self.pivots(L)
        i = np.flatnonzero((phi >= 0) & (self.c > ph) & ok)
        on = np.zeros(self.n, bool)
        on[i[np.unique(phi[i], return_index=True)[1]]] = True
        return on

    def at_market(self, on, stop, since):
        """An order at the next minute's open for each candle where `on` is true."""
        i = np.flatnonzero(on)
        i = i[i >= self.from_(since)]
        return [(e, 0, NAN, e + self.tf, NAN, s, NAN) for e, s in zip(self.e[i].tolist(), stop[i].tolist())]


# An order: live from this minute, 0 at market or 2 limit, limit price, off at this minute, off once price falls to, stop, first target (prices as the
# View has them, so that every order is a buy).

# -- the nine rules, for buys: V is the chart, H(tf) another one of the same side; what was over before minute `since` may be left out -----------

RULES = {}


def rule(sid: str):
    def deco(fn):
        RULES[sid] = fn
        return fn
    return deco


@rule("A050-2")
def power_candle(V, H, p, since):
    """A candle that is almost all body closes beyond the last swing of the 1-hour chart in its trend, or out of a box touched three times on each side."""
    a, N, high = lag(V.atr()), p["N"], H(max(p["ht"], V.tf))
    body, hi, lo = V.c - V.o, lag(V.hi(N)), lag(V.lo(N))
    strong = (body >= p["kb"] * a) & (body >= p["body"] * (V.h - V.l))
    level = V.seen(high, high.pivots(p["pv"])[0])
    on = strong & (V.seen(high, high.trend(p["pv"])) > 0) & (V.c > level) & (lag(V.c) <= level)
    for i in np.flatnonzero(strong & ~on & (V.c > hi) & (hi - lo <= p["box"] * a)).tolist():
        if i >= max(N, V.from_(since)):                                                    # a touch: candles in a row within a fifth of the box from its edge
            w = hi[i] - lo[i]
            on[i] = all((np.count_nonzero(x[1:] & ~x[:-1]) + x[0]) >= 3 for x in (V.h[i - N:i] >= hi[i] - .2 * w, V.l[i - N:i] <= lo[i] + .2 * w))
    return V.at_market(on, V.lo(p["sln"]) - BUF * np.abs(V.l), since)


@rule("B062-2")
def turn(V, H, p, since):
    """Several candles in a row the other way, then a strong one this way."""
    s = np.cumsum(np.r_[0.0, V.c < V.o])
    i = np.arange(1, V.n + 1)
    run = s[i] - s[np.maximum(i - p["red"], 0)] == p["red"]
    return V.at_market(lag(run, 1, False) & (V.c - V.o >= p["kb"] * lag(V.atr())), V.lo(p["sw"]) - BUF * np.abs(V.c), since)


@rule("B145-1")
def two_candles(V, H, p, since):
    """A strong candle and a second one the same way: a limit order inside the range of both."""
    hi, lo = V.hi(2), V.lo(2)
    px, stop = hi - p["q"] * (hi - lo), lo - BUF * np.abs(lo)
    i = np.flatnonzero((lag(V.c) - lag(V.o) >= p["kb"] * lag(V.atr(), 2)) & (V.c > V.o) & (px < V.c))
    i = i[i >= V.from_(since, p["te"])]
    return [(e, 2, x, e + p["te"] * V.tf, NAN, s, NAN) for e, x, s in zip(V.e[i].tolist(), px[i].tolist(), stop[i].tolist())]


@rule("A029-2")
def breakout(V, H, p, since):
    """A big candle leaves a tight range and a gap behind it: a limit order in the gap."""
    N, a, out = p["N"], V.atr(), []
    big = (lag(V.c) - lag(V.o) >= p["kb"] * lag(a, 2)) & (V.l > lag(V.h, 2))
    for i in np.flatnonzero(big).tolist():
        j = i - 1
        if i < max(N + 20, V.from_(since, p["te"])):
            continue
        hi, lo = V.h[j - N:j].max(), V.l[j - N:j].min()
        if hi - lo > p["bk"] * a[j - 1] or V.c[j] <= hi:
            continue
        under = float(V.h[i - 2])
        g = float(V.l[i]) - under
        stop = float(V.l[j]) - .0002 * abs(float(V.l[j])) if p["slm_"] else under - .1 * g
        e = int(V.e[i])
        out.append((e, 2, float(V.l[i]) - p["frac"] * g, e + p["te"] * V.tf, stop, stop, NAN))
    return out


def leg(V, H, p, since):
    """A close beyond the last swing starts a leg: a limit order at a share of the way back, moved with the leg's end at every candle; one entry a leg."""
    (o, h, l, c, e), phi, q, slq, tpq = V.lists(), V.pivots(p["pv"])[1], p["q"], p["slq"], p.get("tpq", NAN)
    new = V.breaks(p["pv"], lag(V.trend(p["pv"]), 1, 0.0) >= 0 if p["need"] else True)
    out, on, lo, hi, t0 = [], False, 0.0, 0.0, 0
    for i in range(V.from_(since, p["te"] + 2), V.n):                 # a leg is over after `te` candles: an older one no longer matters
        if new[i]:
            a = int(phi[i])
            lo, hi, on, t0 = min(l[a:i + 1]), max(h[a:i + 1]), True, i
        elif on:
            px = hi - q * (hi - lo)
            if l[i] <= px or l[i] <= lo or i - t0 > p["te"]:
                on = False
                continue
            hi = max(hi, h[i])
        if on:
            r = hi - lo
            px = hi - q * r
            if c[i] > px:
                out.append((e[i], 2, px, e[i] + V.tf, NAN, hi - slq * r, hi - tpq * r))
    return out


RULES["A003-1"] = RULES["A018-4"] = leg


@rule("A029-1")
def zone(V, H, p, since):
    """A close beyond the last swing: a limit order at the last opposite candle before the move; `need` below 2 waits for a newer small low above it."""
    (o, h, l, c, e), phi, (_, _, mpl, mpli), st = V.lists(), V.pivots(p["pv"])[1], V.pivots(p["mp"]), V.trend(p["pv"])
    new, need, life = V.breaks(p["pv"]), p["need"], p["te"]
    out, act, sent, zt, zl, x, t0 = [], False, False, 0.0, 0.0, 0, 0
    for i in range(max(3, V.from_(since, 2 * life + 4)), V.n):        # an order waits up to `life` candles, its zone up to `life` before that
        if act:
            if l[i] <= zt or i - t0 > life:
                act = False
            elif not sent and mpli[i] > x and mpl[i] > zt:
                sent = True
                out.append((e[i], 2, zt, e[t0] + life * V.tf, zl, zl - BUF * abs(zl), NAN))
        if new[i]:
            if need and st[i - 1] < 0:
                continue
            x = int(phi[i])
            for j in range(x, i + 1):
                if l[j] < l[x]:
                    x = j
            z = x
            while z > x - 10 and z > 0 and c[z] >= o[z]:
                z -= 1
            if c[z] >= o[z]:
                continue
            zt, zl = h[z] if h[z] < c[i] else o[z], min(l[x], l[z])
            if not zt < l[i]:
                continue
            act, sent, t0 = True, need >= 2, i
            if sent:
                out.append((e[i], 2, zt, e[i] + life * V.tf, zl, zl - BUF * abs(zl), NAN))
    return out


@rule("B019-1")
def gap(V, H, p, since):
    """In a trend the price leaves a gap and comes back into it. After a close across the start of the last run against the trend, a limit order there."""
    (o, h, l, c, e), st, n, w = V.lists(), V.trend(p["pv"]).tolist(), V.n, p["w"]
    big = (V.l > lag(V.h, 2)) & (lag(V.c) - lag(V.o) >= p["kb"] * lag(V.body(), 2))
    events, out = [], []
    for i in np.flatnonzero(big).tolist():
        if i < max(22, V.from_(since, p["life"] + 2 * w + p["te"] + 2)):
            continue
        near = V.l[i + 1:i + 1 + p["life"]] <= l[i]
        if near.any():
            j = i + 1 + int(near.argmax())
            if c[j] >= h[i - 2] - (l[i] - h[i - 2]) and st[j - 1] > 0:
                events.append(j)
    for j in sorted(events):
        i, lo, line, seen = max(j, 3), 1e18, NAN, 0
        while i < n and i - j <= 2 * w:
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
            seen += 1
            if c[i] > line and c[i] > o[i]:
                out.append((e[i], 2, line, e[i] + p["te"] * V.tf, lo, lo - BUF * abs(lo), NAN))
                break
            if seen > w:
                break
            i += 1
    return out


def big_candles(B: Chart, p) -> list:
    """A007-1, buys only: after each candle whose body is between `lo` and `hi`, in at the next open with the stop under the candle."""
    b = B.c / B.o - 1
    i = np.flatnonzero((b > p["lo"]) & (b < p["hi"]))
    return [(e, 0, NAN, e + B.tf, NAN, s, NAN) for e, s in zip(B.e[i].tolist(), B.l[i].tolist())]


# -- the market in one piece --------------------------------------------------------------------------------------------------------------------

HOURS = {1: (24, 40), 2: (14, 40), 3: (0, 14), 4: (26, 34)}          # half hours after 5:30 am India: 5:30 pm - 1:30 am, 12:30 pm - 1:30 am, 5:30 am - 12:30 pm,
#                                                                       6:30 pm - 10:30 pm
TREND = {1: (60, 200, 1), 2: (240, 50, 1), 3: (240, 200, 1), 4: (DAY, 20, 1), 5: (DAY, 50, 1), 6: (240, 50, -1), 7: (DAY, 20, -1), 8: (DAY, 100, 1),
         9: (DAY, 200, 1), 10: (240, 100, 1), 11: (DAY, 10, 1)}       # the chart, its average, with it (1) or against it (-1)


class Market:
    """Hours since 1 January 2025, the desk's own minutes since the seed ended, Delta's funding."""

    def __init__(self, first: int, cols: tuple, hours: tuple, days: np.ndarray, fund: tuple, base: int = LONG):
        """cols: (o, h, l, c) of every minute from `first` on; hours: the same of every hour from `base` on; days: the closes of the days before `base`."""
        self.first, self.end, self.cols, self.hours, self.days, self.base = first, first + len(cols[3]), cols, hours, days, base
        self.ft, self.fr, self.charts, self.views, self.memo = np.asarray(fund[0], np.int64), np.asarray(fund[1], float), {}, {}, {}
        self.short = max(first, base + (self.end - base) // WEEK * WEEK - SHORT_WEEKS * WEEK)     # where the charts below one hour begin

    def chart(self, tf: int) -> Chart:
        if tf not in self.charts:
            self.charts[tf] = Chart(tf, self.base, self.hours, 60) if tf >= 60 else Chart(tf, self.short, tuple(x[self.short - self.first:] for x in self.cols), 1)
        return self.charts[tf]

    def view(self, tf: int, sg: int) -> View:
        if (tf, sg) not in self.views:
            self.views[tf, sg] = View(self.chart(tf), sg)
        return self.views[tf, sg]

    def orders(self, sid: str, p: dict, since: int) -> list:
        """The version's orders that were still live at minute `since` or came later: (order, side), in the order of their time, buys first."""
        if sid == "A007-1":
            got = [(x, 1) for x in big_candles(self.chart(p["tf"]), p)]
        else:
            got = [(x, sg) for sg in {0: (1, -1), 1: (1,), 2: (-1,)}[p.get("dirn", 0)] for x in RULES[sid](self.view(p["tf"], sg), lambda tf, sg=sg: self.view(tf, sg), p, since)]
        return sorted((x for x in got if (x[0][3] > since if x[0][1] else x[0][0] >= since)), key=lambda x: x[0][0])

    def fill(self, od: tuple, sg: int, upto: int) -> tuple[int, float] | None:
        """The minute and the raw price at which an order fills before minute `upto`; a price that ends it first kills it."""
        e, typ, px, te, dead = od[:5]
        if typ == 0:
            return (e, float(self.cols[0][e - self.first])) if self.first <= e < upto else None
        a, b = max(e, self.first) - self.first, min(te, upto) - self.first
        if a >= b:
            return None
        o, l = self.cols[0][a:b], self.cols[2][a:b] if sg > 0 else -self.cols[1][a:b]
        o = o if sg > 0 else -o
        hit = (o <= px) | (l < px) | (l <= dead)
        k = int(hit.argmax())
        if not hit[k] or not (o[k] <= px or l[k] < px):
            return None
        return a + k + self.first, sg * float(o[k] if o[k] <= px else px)

    def averages(self, n: int) -> tuple:
        """The daily closes and their average of n days, both from before the first candle on, as (closes, averages) since `base`."""
        def make():
            c = self.chart(DAY).c
            return c, ema(np.r_[self.days, c], n)[len(self.days):]
        if n not in self.memo:
            self.memo[n] = make()
        return self.memo[n]

    def allowed(self, p: dict, minute: int, side: int) -> bool:
        """The version's hours, days, trend and volatility at the half hour `minute` lies in."""
        t = (minute - self.base) // 30 * 30
        if p.get("sess") and not HOURS[p["sess"]][0] <= t % DAY // 30 < HOURS[p["sess"]][1]:
            return False
        if p.get("wk") and (t // DAY + 2) % 7 >= 5:                   # Monday to Friday only
            return False
        if p.get("trend"):
            tf, n, way = TREND[p["trend"]]
            c, m = self.averages(n) if tf == DAY else (self.chart(tf).c, self.chart(tf).ema(n))
            j = min(t // tf - 1, len(c) - 1)
            if j < 0 or not side * way * (c[j] - m[j]) > 0:
                return False
        if p.get("vol"):                                              # the hour's ATR 24 against its median of 30 days, 1 below, 2 above
            B = self.chart(60)
            a = B.kept("vol", lambda: B.atr(24) / B.c)
            j = min(t // 60 - 1, len(a) - 1)
            k = j - j % 6                                             # the median is refreshed every 6 hours, as in the study
            if k < 720:
                return False
            z = a[j] - B.kept(("median", k), lambda: np.nanmedian(a[k - 719:k + 1]))
            if not (z < 0 if p["vol"] == 1 else z > 0):
                return False
        return True

    def rate(self, minute: int) -> float:
        """What a buyer pays at the exchange of funding at `minute`, as a share of the position."""
        j = int(np.searchsorted(self.ft, minute * 60, side="right")) - 1
        return (float(self.fr[j]) if j >= 0 and minute * 60 - int(self.ft[j]) < EIGHT * 60 else FUND_RATE) / 100.0


class Minutes:
    """The minutes of one pass, [a, b), as plain lists, and the funding a buyer has paid up to each of them."""

    def __init__(self, m: Market, a: int, b: int, paid: float):
        self.a, self.b = a, b
        self.o, self.h, self.l, self.c = (x[a - m.first:b - m.first].tolist() for x in m.cols)
        self.F = []
        for t in range(a, b):
            if t % EIGHT == 0:
                paid += m.rate(t)
            self.F.append(paid)


# -- one version: one trade after another -------------------------------------------------------------------------------------------------------

def opened(p: dict, od: tuple, sg: int, i0: int, raw: float, paid: float) -> dict | None:
    """The trade of an order filled at `raw`, or None when the price is already beyond its stop or target or the stop is too far."""
    sl, t1, t2 = sg * od[5], sg * od[6], NAN
    risk = sg * (raw - sl)
    if risk <= raw * 1e-5:
        return None
    risk = max(risk * p.get("slm", 1.0), p.get("slf", 0.0) * raw)
    if risk > p.get("slc", INF) * raw:
        return None
    if "rr1" in p:
        t1 = raw + sg * p["rr1"] * risk
    if "rr2" in p:
        t2 = raw + sg * p["rr2"] * risk
    if t1 == t1:
        if sg * (t1 - raw) <= raw * 1e-5:
            return None
        if t2 == t2 and sg * (t2 - t1) < 0:
            t2 = t1
    return {"i0": i0, "sd": sg, "typ": od[1], "raw": raw, "ep": raw * (1 + sg * SLIP) if od[1] == 0 else raw, "risk": risk, "t1": t1, "t2": t2,
            "stop": raw - sg * risk, "stop0": raw - sg * risk, "best": raw, "left": 1.0, "got": 0.0, "fee": 0.0, "hit": False, "moved": False, "F0": paid,
            "pm": None, "pp": None, "j": None, "why": None, "px": None, "net": None}


def follow(t: dict, p: dict, m: Minutes, big: Chart | None = None) -> None:
    """Takes the trade `t` through the minutes of the pass. In a minute that reaches both the stop and the target the stop counts."""
    sd, raw, ep, risk, t1, t2, i0 = (t[k] for k in ("sd", "raw", "ep", "risk", "t1", "t2", "i0"))
    stop, best, left, got, fee, hit, moved = (t[k] for k in ("stop", "best", "left", "got", "fee", "hit", "moved"))
    f1, bea, ber, trk, trf, lim = p.get("f1", 1.0), p.get("bea", 0), p.get("ber", NAN), p.get("trk", NAN), p.get("trf", 1.0), i0 + p.get("mh", INF)
    start, why, px, j = max(i0, m.a), None, NAN, None
    for k in range(start - m.a, m.b - m.a):
        j, o = k + m.a, m.o[k]
        if j > i0:
            if big is not None and (j - big.base) % big.tf == 0:      # A007-1: the stop goes behind each later big candle the same way
                q = (j - big.base) // big.tf - 1
                if big.c[q] / big.o[q] - 1 > p["lo"] and big.l[q] > stop:
                    stop = float(big.l[q])
            if j >= lim:
                px, why = o * (1 - sd * SLIP), TIME
                break
        adv, fav = (m.l[k], m.h[k]) if sd > 0 else (m.h[k], m.l[k])
        if sd * (stop - adv) >= 0:
            px = o if j > i0 and sd * (stop - o) > 0 else stop
            px, why = px * (1 - sd * STOP_SLIP), MOVED if moved or big is not None else STOP
            break
        if j > i0 or t["typ"] == 0:
            if not hit and t1 == t1 and sd * (fav - t1) >= 0:
                got += f1 * sd * (t1 / ep - 1)
                fee += f1 * TAKER * t1 / ep
                left -= f1
                hit = True
                if left < 1e-9:
                    left, px, why = 0.0, t1, TARGET
                    break
                t["pm"], t["pp"] = j, t1
                if bea > 0 and sd * (raw - stop) > 0:
                    stop, moved = raw, True
            if (hit or t1 != t1) and t2 == t2 and sd * (fav - t2) >= 0:
                px, why = t2, TARGET
                break
            if sd * (fav - best) > 0:
                best = fav
            if ber == ber and sd * (best - raw) >= ber * risk and sd * (raw - stop) > 0:
                stop, moved = raw, True
            if trk == trk and sd * (best - raw) >= trf * risk:
                z = best - sd * trk * risk
                if sd * (z - stop) > 0:
                    stop, moved = z, True
    if why is not None:
        got += left * sd * (px / ep - 1)
        fee += left * TAKER * px / ep
        t["j"], t["why"], t["px"] = j, why, px
        t["net"] = got - (MAKER if t["typ"] == 2 else TAKER) - fee - sd * (m.F[j - m.a] - t["F0"])
    t["stop"], t["best"], t["left"], t["got"], t["fee"], t["hit"], t["moved"] = stop, best, left, got, fee, hit, moved


def trades(m: Market, sid: str, p: dict, mem: dict, now: Minutes) -> list[dict]:
    """The version's trades of this pass, one after another, the one still open from before first. `mem`: {"free": minute, "t": its open trade}."""
    out, big, t = [], m.chart(p["tf"]) if sid == "A007-1" else None, mem["t"]
    if t is not None:
        follow(t, p, now, big)
        out.append(t)
    if t is None or t["j"] is not None:
        fills = []
        for k, (od, sg) in enumerate(m.orders(sid, p, now.a)):
            f = m.fill(od, sg, now.b)
            if f is not None and f[0] >= now.a:
                fills.append((f[0], k, f[1], od, sg))
        free = mem["free"] if t is None else after(t)
        for i0, _, raw, od, sg in sorted(fills, key=lambda x: x[:2]):
            if i0 < free or not m.allowed(p, i0, sg):
                continue
            t = opened(p, od, sg, i0, raw, now.F[i0 - now.a])
            if t is None:
                continue
            follow(t, p, now, big)
            out.append(t)
            if t["j"] is None:
                break
            free = after(t)
        mem["free"] = free
    mem["t"] = out[-1] if out and out[-1]["j"] is None else None
    return out


def after(t: dict) -> int:
    """The first minute a new trade may begin: out at a minute's open, that minute is free again."""
    return t["j"] if t["why"] == TIME else t["j"] + 1


# -- one account: its versions share the money --------------------------------------------------------------------------------------------------

def book(a: dict, rows: tuple, lev: float, did: list, now: Minutes, late: int) -> None:
    """Takes the account `a` through the pass. Money and sizes are counted in shares of what it began with. did: each version's trades of this pass.

    C is the cash if every position were sold at a price of zero, A the bitcoin held (sells count as minus), G what funding is charged on, H the
    bitcoin of buys and sells together: at price x the account is worth C + A x - G F, and its positions together H x."""
    if a["dead"] is not None:
        return
    C, pos, todo = a["C"], {x["k"]: x for x in a["pos"]}, []
    for k, (who, _) in enumerate(rows):
        for t in did[who]:
            if t["i0"] >= now.a:
                todo.append((t["i0"], 1, k, 0, t))
            elif k in pos:
                todo += _ends(k, t, now.a)
    heapq.heapify(todo)
    A, G, H = _sums(pos)
    last = now.a
    while True:
        t = todo[0][0] if todo else now.b
        if t > last:
            if (gone := _wiped(C, A, G, last, t, now)) is not None:
                return _end(a, pos, gone, C, now)
            last = t
        if not todo:
            break
        _, step, k, part, tr = heapq.heappop(todo)
        i, x = t - now.a, pos.get(k)
        if step == 1:                                                 # a version trades: as much as it asks for and the account has free
            who, w = rows[k]
            eq = C + A * now.o[i] - G * now.F[i]
            z = min(1.0, MEMBERS[who][1].get("rk", INF) / max(tr["risk"] / tr["raw"], 1e-6))
            want = lev * w * z * eq
            size = min(want, lev * eq - H * now.o[i])
            why = "seen too late: the desk was not running" if t < late else "the account's money was already in other trades" if (
                size < .2 * want or size < .01 * lev * eq) else None
            a["sig"] = {"last_t": t * 60, "taken": why is None, "why": why}
            if why:
                a["skipped"] += 1
                continue
            sd, ep = tr["sd"], tr["ep"]
            pos[k] = {"k": k, "i0": t, "N": size, "C": size * sd * now.F[i] - size * sd - size * TAKER, "A": size * sd / ep, "G": size * sd, "H": size / ep,
                      "sd": sd, "ep": ep, "raw": tr["raw"], "risk": tr["risk"], "t1": tr["t1"], "t2": tr["t2"], "stop": tr["stop0"], "got": 0.0}
            C += pos[k]["C"]
            a["n"] += 1
            for e in _ends(k, tr, t):
                heapq.heappush(todo, e)
        elif x is None or x["i0"] != tr["i0"]:                        # the account is not in this trade
            continue
        elif step == 2 and part == 0:                                 # its first target: a part is closed
            f, g = MEMBERS[rows[k][0]][1]["f1"], tr["pp"] / tr["ep"]
            gain = f * x["sd"] * (g - 1)
            cash = x["N"] * (gain - f * TAKER * g + f * x["sd"])
            C += cash
            x["C"] += cash
            x["A"] -= f * x["A"]
            x["H"] -= f * x["H"]
            x["got"] = gain
        else:                                                         # it is over
            if tr["why"] in (STOP, MOVED) and A * tr["sd"] > 0 and C + A * tr["px"] - G * now.F[i] <= KEEP * abs(A) * tr["px"]:
                return _end(a, pos, t, C, now, tr["px"])              # the money was gone before the stop was reached
            C += x["N"] * tr["net"] - x["C"]
            a["done"].append({**pos.pop(k), **{q: tr[q] for q in ("stop", "got", "net", "j", "why", "px", "hit")}})
        A, G, H = _sums(pos)
        if not pos and C <= 0:
            return _end(a, pos, t, C, now)
    a["C"], a["pos"] = C, list(pos.values())


def _ends(k: int, t: dict, since: int) -> list:
    """What is still to come of a trade from minute `since` on, as (minute, step of the minute, version, 0 a part or 1 all, trade). The steps: 0 out at
    the open, 1 in, 2 out inside the minute."""
    out = [(t["pm"], 2, k, 0, t)] if t["pm"] is not None and t["pm"] >= since else []
    return out + ([(t["j"], 0 if t["why"] == TIME else 2, k, 1, t)] if t["j"] is not None else [])


def _sums(pos: dict) -> tuple[float, float, float]:
    A = G = H = 0.0
    for x in pos.values():
        A, G, H = A + x["A"], G + x["G"], H + x["H"]
    return A, G, H


def _wiped(C: float, A: float, G: float, a: int, b: int, now: Minutes) -> int | None:
    """The first minute in [a, b) whose worst price leaves the account with no more than KEEP of its open position."""
    if A == 0:
        return None
    q, v = now.l if A > 0 else now.h, KEEP * abs(A)
    for i in range(a - now.a, b - now.a):
        if C - G * now.F[i] + (A - v) * q[i] <= 0:
            return i + now.a
    return None


def _end(a: dict, pos: dict, minute: int, C: float, now: Minutes, px: float | None = None) -> None:
    """The exchange closes everything and what is left goes with it: the account stands at zero and never trades again."""
    A, G, H = _sums(pos)
    i = minute - now.a
    px = px if px is not None else (now.l if A > 0 else now.h)[i]
    left = C + A * px - G * now.F[i]
    for x in pos.values():
        got = x["C"] + x["A"] * px - x["G"] * now.F[i] - left * x["H"] / H
        a["done"].append({**x, "net": got / x["N"], "j": minute, "why": FORCED, "px": px, "hit": False,
                          "got": x["got"] + abs(x["A"]) * x["ep"] / x["N"] * x["sd"] * (px / x["ep"] - 1)})
    a["C"], a["pos"], a["dead"] = 0.0, [], minute


def new_state(start: int) -> dict:
    """Every account at its start: no trade, all its money."""
    return {"rows": ROWS, "start": start, "at": start, "paid": 0.0, "m": [{"free": start, "t": None} for _ in MEMBERS],
            "a": {i: {"C": 1.0, "pos": [], "dead": None, "n": 0, "skipped": 0, "sig": {}, "done": []} for i in IDS}}


def advance(state: dict, m: Market, upto: int | None = None, late: int = 0) -> bool:
    """Brings the state up to minute `upto` (all of the market's minutes); a trade that began before minute `late` is not taken any more."""
    a, b = state["at"], min(upto or m.end, m.end)
    if state["rows"] != ROWS:
        raise RuntimeError("the kept state belongs to other rows")
    if b <= a:
        return False
    if a < m.first:
        raise RuntimeError("the desk's minutes begin after the last pass")
    now, did = Minutes(m, a, b, state["paid"]), []
    for (sid, p), mem in zip(MEMBERS, state["m"]):
        did.append(trades(m, sid, p, mem, now))
    for acct, x in state["a"].items():
        book(x, *team(acct), did, now, late)
        x["done"] = [d for d in x["done"] if d["j"] >= a - KEPT_DAYS * DAY]      # counted from the pass's first minute: after a long gap nothing is lost
    state["at"], state["paid"] = b, now.F[-1]
    return True


# -- what the desk writes down -------------------------------------------------------------------------------------------------------------------

def documents(state: dict, m: Market, acct: str, capital: float, dollar) -> list[dict]:
    """The account's trades for the ledger: the open ones, valued at the last price, and those that ended in the last days. dollar(day): rupees a
    dollar on that day. The ledger's P&L of a trade, quantity x r_net x unit x that rate, is then its result here in rupees."""
    a, (rows, lev) = state["a"][acct], team(acct)
    last, variant, out = float(m.cols[3][state["at"] - 1 - m.first]), f"{lev:g}x", []
    day = lambda t: datetime.fromtimestamp(t * 60, timezone.utc).date().isoformat()                            # noqa: E731
    num = lambda q: float(q) if q == q and abs(q) != INF else None                                             # noqa: E731
    for x in (*a["done"], *a["pos"]):
        who, k, i0, sd, ep, is_open = rows[x["k"]][0], x["k"], x["i0"], x["sd"], x["ep"], "j" not in x
        gain, net, stop, hit = (x.get(q) for q in ("got", "net", "stop", "hit"))
        if is_open:                                                   # sold at the last price, with what that costs
            t = state["m"][who]["t"]
            px, stop, hit = last * (1 - sd * SLIP), t["stop"], t["hit"]
            gain = t["got"] + t["left"] * sd * (px / ep - 1)
            net = gain - (MAKER if t["typ"] == 2 else TAKER) - t["fee"] - t["left"] * TAKER * px / ep - sd * (state["paid"] - t["F0"])
            why = "open"
        else:
            why = WHY[x["why"]]
        scale = ep / x["risk"]
        out.append({"_id": f"{acct}|{MARKET}|{MARKET}|{i0 * 60}|{sd}|{k + 1}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": MARKET,
                    "variant": variant, "setup": f"{IDEAS[MEMBERS[who][0]]}: {'buy' if sd > 0 else 'sell'}", "side": sd, "date": day(i0), "entry_t": i0 * 60,
                    "exit_t": None if is_open else x["j"] * 60, "exit_date": day(state["at"] - 1 if is_open else x["j"]), "entry": ep, "stop": num(stop),
                    "target": num(x["t2"] if hit or x["t1"] != x["t1"] else x["t1"]), "exit": last if is_open else ep * (1 + sd * gain),
                    "reason": f"part at the first target, then {why}" if hit and x.get("why") != TARGET and x["t1"] == x["t1"] else why, "unit": x["risk"],
                    "r_net": net * scale, "r_gross": gain * scale, "cost_r": (gain - net) * scale, "open": is_open, "last": last, "rank": k,
                    "fixed_qty": round(x["N"] * capital / (ep * dollar(day(i0))), 8)})
    return out


def signal(state: dict, acct: str) -> dict:
    """The account's last setup and how many trades it opened today, for the page's status."""
    a, today = state["a"][acct], (state["at"] - 1) // DAY
    if a["dead"] is not None:
        return {"n_today": 0, "last_t": a["dead"] * 60, "today": True, "taken": False, "why": WHY[FORCED]}
    n = sum(x["i0"] // DAY == today for x in (*a["done"], *a["pos"]))
    s = a["sig"]
    return {"n_today": n, "last_t": s.get("last_t"), "today": bool(s) and s["last_t"] // 60 // DAY == today, "taken": s.get("taken"), "why": s.get("why")}


# -- the desk's prices --------------------------------------------------------------------------------------------------------------------------

def every_minute(first: int, t, o, h, l, c) -> tuple:
    """(o, h, l, c) of every minute from `first` to the last stored one; a minute without a trade is flat at the last close."""
    k = np.asarray(t, np.int64) // 60 - first
    ok = k >= 0
    k, n = k[ok], int(k[-1]) + 1
    at = np.zeros(n, np.int64)
    at[k] = np.arange(len(k))
    at = np.maximum.accumulate(at)
    o, h, l, c = (np.asarray(x, float)[ok] for x in (o, h, l, c))
    have = np.zeros(n, bool)
    have[k] = True
    last = c[at]
    o, h, l = (np.where(have, x[at], last) for x in (o, h, l))
    return o, np.maximum(np.maximum(o, h), last), np.minimum(np.minimum(o, l), last), last


def hourly(cols: tuple) -> tuple:
    m = len(cols[3]) // 60
    o, h, l, c = (x[:m * 60].reshape(m, 60) for x in cols)
    return o[:, 0], h.max(1), l.min(1), c[:, -1]


def open_market(feeds, fund: tuple) -> Market:
    """The market up to the last stored minute. `feeds`: the desk's feeds module; `fund`: Delta's rates."""
    with np.load(SEED) as z:
        hours, days = tuple(z[k] for k in "OHLC"), z["D"]
    t, *q = feeds._read_cols(feeds.DELTA_STORES[MARKET], feeds._ym(JOIN * 60), ("t", "o", "h", "l", "c"))
    t = np.asarray(t, np.int64)
    k = int(np.searchsorted(t, JOIN * 60))
    if k >= len(t) or t[k] > JOIN * 60 + 3600:
        raise RuntimeError("the desk's bitcoin minutes do not reach back to the seed")
    cols = every_minute(JOIN, t[k:], *(x[k:] for x in q))
    return Market(JOIN, cols, tuple(np.r_[a, b] for a, b in zip(hours, hourly(cols))), days, fund)
