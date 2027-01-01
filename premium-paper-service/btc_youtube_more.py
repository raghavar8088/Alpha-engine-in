"""The other 75 bitcoin strategies from YouTube, paper traded forward on Delta's BTCUSD perpetual exactly as taught (1 Jan 2027).

The owner's ask (26 Dec 2026): "add the pending strategies to the paper trading in the Premium Strategies module", asked again on 30 Dec. The study "142
YouTube strategies on Bitcoin" (D:/intraday_ai_data/btc_yt_bt) tested 128 strategies that trade the perpetual; btc_youtube.py runs 53 of them. These are
the other 75, version V000: what each video teaches, its gaps filled as the study's notes say (the text under each rule). Nothing is tuned, never tune
it. Over the last two years 72 of the 75 lost money and none passed the luck test, so only the trades from settings.BYM_START_T on test them.

The rules are the study's own functions (its code/strat_*.py), turned into the desk's names by a script and checked against them: the same 10,564 trades
in the study's last six months, and the same orders again from the desk's short rolling history. The market, the money (Rs 10 lakh each, 1x, results
reinvested), the charges and the recorded trades as memory are btc_youtube.py's. Its `Pass` runs them; what they need besides stands at the end of this file:
  minrr   no trade when the target is closer than this many times the stop
  trf     the trailing stop starts once price has gone this many times the stop distance
  tlm 2   the trail line counts only after the first target
  A010-2  a ladder of small opposite trades on top of the position, closed step by step
A trade the desk has not recorded yet is taken while its entry lies within LATE_S of the last stored minute: in NSE hours the crypto pass comes round only
every 15 to 17 minutes. What is older, after an outage for example, is never filled in afterwards.

Nothing here can reach an exchange."""

from __future__ import annotations

import numpy as np

import btc_youtube as B
from btc_youtube import (
    BUF,
    DAY,
    INF,
    MAKER,
    NAN,
    SLIP,
    STOP_SLIP,
    TAKER,
    WEEK,
    View,
    ema,
    highest,
    lag,
    lists,
    new_york_open,
    profile,
    rsum,
    sma,
    xup,
)
from btc_youtube_more_rows import NAMES

RULES: dict = {}


def rule(sid: str, weeks: int = 6, **p):
    """Registers a strategy with its settings as taught; `weeks`: how much of the shorter charts it needs."""

    def deco(fn):
        RULES[sid] = B.RULES[sid] = fn, p, weeks  # btc_youtube's Pass looks its rules up there
        return fn

    return deco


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


def at_closes(e):
    """Buys at the market after the closes `e`, with neither stop nor target."""
    od = np.full((len(e), 12), NAN)
    od[:, 0], od[:, 1], od[:, 2], od[:, 10] = e, 1, 0, INF
    return od


def seen_or(D, tf, x, high, fill):
    """Frame.seen, with `fill` before the first finished candle."""
    return np.where(D.b(tf).e // high >= 1, D.seen(tf, x, high), fill)


def _hours(V, a, b):
    """Candles that close between a and b minutes after 5:30 am India."""
    x = V.e % DAY
    return (x >= a) & (x < b) if a <= b else (x >= a) | (x < b)


def _new_york(D):
    """9:30 am in New York on every day of the frame."""
    return np.array([new_york_open(D.base // DAY + k) - D.base for k in range(D.n // DAY + 2)])


def _profiles(D, A, Z, rows, pct):
    """(busiest price, upper and lower edge of the value area) of the minutes from A to Z."""
    h, l, v = D.day()
    return np.array([profile(h, l, v, int(a), int(z), rows, pct)[:3] for a, z in zip(A, Z)], float).reshape(-1, 3).T


def _day_profiles(D, pct):
    a = np.arange(D.n // DAY) * DAY
    return D.kept(("days", pct), lambda: _profiles(D, a, a + DAY, 60, pct))


# -- the rules, as the study wrote them ----------------------------------------------------------------------------------------------------


@lists
def _sva(o, h, l, c, e, v, vs, Z, hi, lo, minb, vr, far, sln, out):
    s = -1
    hit = False
    for i in range(25, len(c)):
        while s + 1 < len(Z) and Z[s + 1] <= e[i]:
            s += 1
            hit = False
        if s < 1:
            continue
        if l[i] <= hi[s] and h[i] >= lo[s]:
            hit = True
        if not hit or not (hi[s] > hi[s - 1] and lo[s] > lo[s - 1]):
            continue
        if c[i] > hi[s] and c[i] > o[i] and (c[i] >= h[i - 1] + minb * abs(c[i])) and (v[i] < vr * vs[i]) and (c[i] <= hi[s] + far * (hi[s] - lo[s])):
            sl = 1e18
            for j in range(i - sln + 1, i + 1):
                sl = min(sl, l[j])
            out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl - 0.0002 * abs(sl), NAN, NAN, INF, NAN))


SESS = ((0, 540), (480, 1020), (840, 1380))


def sessions(D, pct):

    def f():
        m = D.n // 1440 + 1
        d = np.arange(m, dtype=np.int64) * 1440
        A = np.concatenate([d + a for a, _ in SESS])
        Z = np.concatenate([d + b for _, b in SESS])
        k = np.argsort(Z, kind="stable")
        A, Z = (A[k], Z[k])
        q = Z <= D.n
        A, Z = (A[q], Z[q])
        return (Z, *_profiles(D, A, Z, 50, pct))

    return D.kept(("sess", pct), f)


@rule("A002-1", tf=15, pct=0.7, minb=0.0003, vr=1.0, far=1.0, sln=1, rr1=2.0)
def a002_1(D, p):
    """Sessions in UTC: Asia 0-9, London 8-17, New York 14-23; value area = 70% of the volume; 'moving up' = both edges of the last finished session above those of the one before; price touched the area since; the close is at least 0.03% beyond the last candle's high (about $20) and no farther than one area height away."""
    Z, poc, vah, val = sessions(D, p["pct"])
    vs = D.vsma(p["tf"], 20)
    return dict(
        od=both(
            D, p, lambda V: V.loop(_sva, V.v, vs, Z, vah if V.sg > 0 else -val, val if V.sg > 0 else -vah, p["minb"], p["vr"], p["far"], p["sln"])
        )
    )


@lists
def _leg(o, h, l, c, e, tf, ph, phi, pl, pli, st, need, q, slq, tpq, TE, turn, out):
    """A close above the last swing high starts a leg from its low; limit at q of the pull-back from the running high, re-placed every candle; one entry per leg."""
    on = False
    lo = hi = 0.0
    used = -1
    t0 = 0
    for i in range(1, len(c)):
        if phi[i] >= 0 and phi[i] != used and (c[i] > ph[i]) and (not need or st[i - 1] >= 0):
            used = phi[i]
            lo = 1e18
            for j in range(phi[i], i + 1):
                lo = min(lo, l[j])
            hi = -1e18
            for j in range(phi[i], i + 1):
                hi = max(hi, h[j])
            on = True
            t0 = i
        elif on:
            px = hi - q * (hi - lo)
            if l[i] <= px or l[i] <= lo or i - t0 > TE:
                on = False
                continue
            hi = max(hi, h[i])
        if on:
            r = hi - lo
            px = hi - q * r
            if c[i] > px:
                out.append((e[i], 1, 2, px, e[i] + tf, NAN, NAN, hi - slq * r, hi - tpq * r if tpq == tpq else NAN, NAN, INF, NAN))


def leg(D, p, need=0):

    def f(V):
        q = V.piv(p["pv"])
        s = V.struct(p["pv"])
        return V.loop(_leg, p["tf"], q[0], q[1], q[4], q[5], s[0], p.get("need", need), p["q"], p["slq"], p.get("tpq", NAN), p["te"], 0)

    return dict(od=both(D, p, f))


@rule("A003-1", tf=480, pv=2, q=0.75, slq=1.02, tpq=0.0, te=90, need=0, ber=1.0)
def a003_1(D, p):
    """Break = 8-hour close beyond the last swing (2 candles each side); limit order at the last quarter of the new range, valid 30 days; stop just beyond the range; target = the range's other end; stop to entry at 1:1."""
    return leg(D, p)


@rule("A010-1", tf=240, n=10, m=3.0, tp=0.1, re=1)
def a010_1(D, p):
    """Supertrend 10 / 3 (usual setting); no stop: a losing trade ends when the Supertrend turns; after the 10% target a new trade opens at the next 4-hour candle."""
    tf = p["tf"]
    d = D.st(tf, p["n"], p["m"])[1]

    def f(V):
        x = d == V.sg
        L = x if p["re"] else x & (lag(d, 1, 0) != V.sg)
        return V.orders(L, NAN, V.c + p["tp"] * np.abs(V.c))

    return dict(od=both(D, p, f), tf=tf, xl=d < 0, xs=d > 0)


@rule("A014-1", tf=60, a=15, b=21, cc=55, d=100, body=0.7, look=100, minrr=1.0)
def a014_1(D, p):
    """1-hour chart; crossover complete = both fast EMAs beyond both slow ones; strong candle = body at least 70% of its range that touches the fast EMAs; stop behind that candle; target = highest price of the last 100 candles, skipped below 1:1."""

    def f(V):
        a, b, c1, d = (V.ema(p["a"]), V.ema(p["b"]), V.ema(p["cc"]), V.ema(p["d"]))
        bull = np.minimum(a, b) > np.maximum(c1, d)
        r = V.h - V.l
        L = bull & (V.c > V.o) & (V.c - V.o >= p["body"] * r) & (V.l <= np.maximum(a, b)) & (V.c > np.minimum(a, b))
        return V.orders(L, V.l - 0.0002 * np.abs(V.c), V.hi(p["look"]))

    return dict(od=both(D, p, f))


# A015-1's levels on 1 January 2025, where the desk's hourly candles begin: swing lows, and swing highs (with a minus), not touched since they were made.
OLD = {
    1: (
        3621.81,
        4413.62,
        4815,
        4982.75,
        5246.50,
        5650,
        5670,
        5726.79,
        5850,
        6140,
        6465.33,
        6735.95,
        6759.16,
        6812.57,
        7020,
        7388,
        7433,
        7468.30,
        7476.86,
        7623.98,
        7662.49,
        7940,
        8151.12,
        8623.38,
        8657,
        8693.18,
        8816.40,
        8900,
        9044.02,
        9087,
        9108,
        9131.01,
        9145,
        9272,
        9439.86,
        9470,
        9515,
        9555,
        9655.20,
        9808.58,
        9842.01,
        10132.21,
        10371.03,
        10460,
        10491.11,
        10510.66,
        10523,
        10818.44,
        11011,
        11157,
        11175,
        11250,
        11404.01,
        11696,
        11851,
        12630,
        12715,
        12729,
        12876,
        12965,
        13100,
        13195,
        13276.33,
        13512,
        14350,
        14822,
        15071,
        15437.70,
        15443.20,
        15610.30,
        15984.10,
        16088,
        16210,
        16320,
        16461.80,
        16488,
        16524.60,
        16541.20,
        16600.30,
        16664.80,
        16900.10,
        16905,
        16910.20,
        17118.30,
        17306.40,
        17907.30,
        18711,
        19521.60,
        19752.50,
        20262.20,
        20270,
        21804,
        23888,
        24120.50,
        24581,
        24888,
        25750,
        25965,
        25977,
        26050,
        26525,
        26534.80,
        26670.10,
        26773.10,
        26790.40,
        28055,
        28076,
        28560,
        29304,
        29443.50,
        29606.60,
        29698,
        30333,
        30356.30,
        33244,
        33350,
        33930,
        33933,
        34016.80,
        34076,
        34123,
        34356,
        34446.30,
        35486.10,
        35610.70,
        36240,
        36700,
        36856,
        37442.90,
        37585,
        38209.60,
        38545,
        39493.30,
        39535.30,
        39880.90,
        41360.10,
        41600,
        41768.30,
        42220,
        42286.50,
        42335.50,
        42663,
        42805,
        42865,
        44444.50,
        46859.50,
        47734.50,
        48389,
        48980,
        49540,
        52565,
        53619,
        54578.50,
        54800,
        55555,
        57211,
        57331,
        57500,
        58923.50,
        62044.50,
        64797,
        65256,
        65586,
        66734.50,
        66823.50,
        68700,
        72746,
        74450,
        74565,
        75478.50,
        75631.50,
        75695,
        78556.50,
        85171.50,
        86180,
        86714,
        87820,
        88744.50,
        89419.50,
        90878,
        91186,
        91509,
        93146,
    ),
    -1: (-108347, -105335, -102757, -99949.50, -97504, -96236.50),
}


@lists
def _untouched(o, h, l, c, e, pl, pli, ph, wick, within, TE, tf, buf, old, out):
    n = len(c)
    lv = [0.0] * 400
    ix = [0] * 400
    m = 0
    for q in old:
        lv[m] = q
        m += 1
    seen = -1
    sw = -1
    lo = lev = 0.0
    for i in range(1, n):
        hit = -1
        w = 0
        for j in range(m):
            if l[i] < lv[j]:
                if hit < 0 or lv[j] < lev:
                    lev = lv[j]
                hit = i
            else:
                lv[w] = lv[j]
                ix[w] = ix[j]
                w += 1
        m = w
        if hit >= 0:
            if sw < 0 or i - sw > within:
                lo = l[i]
            sw = i
        if sw >= 0 and i - sw <= within:
            lo = min(lo, l[i])
            r = h[i] - l[i]
            if r > 0 and (min(o[i], c[i]) - l[i] >= wick * r or h[i] - max(o[i], c[i]) >= wick * r) and (c[i] > lev):
                out.append((e[i], 1, 1, h[i], e[i] + TE * tf, lo, NAN, lo - buf * abs(lo), ph[i], NAN, INF, NAN))
                sw = -1
        if pli[i] != seen:
            seen = pli[i]
            if m < 400 and seen >= 0:
                ok = True
                for j in range(seen + 1, i + 1):
                    if l[j] < pl[i]:
                        ok = False
                if ok:
                    lv[m] = pl[i]
                    ix[m] = i
                    m += 1
            elif m >= 400:
                m = 0


@rule("A015-1", tf=60, pv=5, wick=0.5, within=3, te=3, minrr=1.0)
def a015_1(D, p):
    """Zone = a swing (5 candles each side) not touched since; a hammer or inverted hammer within 3 candles after price goes beyond it; order at that candle's break, good for 3 candles; stop just beyond the sweep; target = last opposite swing, skipped below 1:1."""

    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_untouched, q[4], q[5], q[0], p["wick"], p["within"], p["te"], p["tf"], BUF, OLD[V.sg] if V.D.base == B.LONG else ())

    return dict(od=both(D, p, f))


@lists
def _dbl(o, h, l, c, e, pl, pli, ph, tol, look, wick, buf, out):
    P = [0.0] * 4000
    I = [0] * 4000
    m = 0
    seen = -1
    for i in range(1, len(c)):
        if pli[i] != seen:
            seen = pli[i]
            if m == 4000:
                P[:2000] = P[2000:].copy()
                I[:2000] = I[2000:].copy()
                m = 2000
            P[m] = pl[i]
            I[m] = seen
            m += 1
        r = h[i] - l[i]
        if r <= 0 or min(o[i], c[i]) - l[i] < wick * r:
            continue
        done = False
        a = m - 1
        while a >= 1 and i - I[a] <= look and (not done):
            b = a - 1
            while b >= 0 and i - I[b] <= look:
                if abs(P[a] - P[b]) <= tol * abs(c[i]):
                    lv = min(P[a], P[b])
                    if l[i] < lv and c[i] > lv:
                        done = True
                        break
                b -= 1
            a -= 1
        if done:
            out.append((e[i], 1, 0, NAN, 0, NAN, NAN, l[i] - buf * abs(l[i]), ph[i] - 0.0005 * abs(ph[i]), NAN, INF, NAN))


@rule("A016-1", tf=60, pv=3, tol=0.004, look=100, wick=0.5, minrr=1.0)
def a016_1(D, p):
    """Support = two swing lows (3 candles each side) within 0.4% in the last 100 candles; the wick is at least half of the candle, goes beyond the zone and closes back; stop just beyond the wick; target just before the last opposite swing, skipped below 1:1."""

    def f(V):
        q = V.piv(p["pv"])
        return V.loop(_dbl, q[4], q[5], q[0], p["tol"], p["look"], p["wick"], BUF)

    return dict(od=both(D, p, f))


@rule("A017-2", tf=1440, dd=0.309, dirn=1)
def a017_2(D, p):
    """Daily closes: buy when price closes back above the line 30.9% below the all-time high, sell when it closes below the line again."""
    B = D.b(p["tf"])
    up = B.c > np.maximum.accumulate(np.maximum(B.h, 19891.0)) * (1 - p["dd"])
    return dict(od=at_closes(B.e[up & (np.arange(B.n) >= 1)]), tf=p["tf"], xl=~up, xs=np.zeros(B.n, bool))


@lists
def _swp(o, h, l, c, e, tf, pl, pli, ph, W, inside, out):
    used = -1
    for i in range(1, len(c)):
        if pli[i] < 0 or pli[i] == used:
            continue
        if l[i] < pl[i]:
            if c[i] > pl[i]:
                out.append((e[i], e[i] - tf, l[i], ph[i], e[i] + W * tf, NAN))
                used = pli[i]
            elif not inside or c[i] < pl[i]:
                used = pli[i]


@lists
def cisd_ev(o, h, l, c, e, tf, EV, W, TE, buf, mode, out):
    """After each event: line at the open of the last red run into the low; a close above it confirms; mode 0 = limit at the line, 1 = buy at once."""
    n = len(c)
    for q in range(len(EV)):
        i = max(int(EV[q][1]) // tf, 3)
        lo = 1e18
        line = NAN
        cnt = 0
        while i < n and e[i] <= EV[q][4]:
            if l[i] < lo:
                lo = l[i]
                m = i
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
            if e[i] >= EV[q][0]:
                cnt += 1
                if c[i] > line and c[i] > o[i]:
                    sl = lo - buf * abs(lo)
                    if mode == 0:
                        out.append((e[i], 1, 2, line, e[i] + TE * tf, lo, NAN, sl, EV[q][5], NAN, INF, NAN))
                    else:
                        out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl, EV[q][5], NAN, INF, NAN))
                    break
                if cnt > W:
                    break
            i += 1


@rule("A018-2", tf=60, pv=3, w=12, te=12, now=0, rr1=2.0)
def a018_2(D, p):
    """Swing = 3 candles each side; CISD line = open of the first candle of the last one-colour run into the sweep; confirmation and retest within 12 candles each; stop just beyond the sweep."""

    def f(V):
        q = V.piv(p["pv"])
        E = V.events(_swp, p["tf"], q[4], q[5], q[0], p["w"], 1)
        return V.loop(cisd_ev, p["tf"], E, p["w"], p["te"], BUF, p["now"])

    return dict(od=both(D, p, f))


@lists
def _taps(o, h, l, c, e, tf, av, kb, life, W, out):
    """Up-gaps by a big candle; the first later candle that comes back into the gap gives the event."""
    n = len(c)
    for i in range(22, n):
        if l[i] > h[i - 2] and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
            for j in range(i + 1, min(n, i + 1 + life)):
                if l[j] <= l[i]:
                    if c[j] >= h[i - 2] - (l[i] - h[i - 2]):
                        out.append((e[j], e[j] - tf, l[j], h[i - 2], e[j] + W, NAN))
                    break


def ab(V, n=20):
    return V.D.kept(("ab", V.tf, n), lambda: sma(np.abs(V.B.c - V.B.o), n))


@rule("A018-3", ht=60, tf=15, kb=1.5, life=240, w=48, te=16, now=0, rr1=2.0, dirn=1)
def a018_3(D, p):
    """Gap candle body above 1.5 times normal; gap valid for 10 days; confirmation within 12 hours of the touch on the 15-minute chart; limit order kept 4 hours; stop just below the lowest price since the touch; buys only."""

    def f(V):
        H = V.on(p["ht"])
        E = H.events(_taps, p["ht"], ab(H), p["kb"], p["life"], p["w"] * p["tf"])
        E = E[np.argsort(E[:, 0], kind="stable")]
        return V.loop(cisd_ev, p["tf"], E, p["w"], p["te"], BUF, p["now"])

    return dict(od=both(D, p, f))


@lists
def _crt2(o, h, l, c, e, tf, st, ph, pl, at, near, life, W, out):
    """Uptrend: a red candle near support; within `life` candles one dips below its low and closes back inside."""
    n = len(c)
    for j in range(1, n):
        if not (st[j] > 0 and c[j] < o[j]):
            continue
        if near > 0 and (not l[j] - pl[j] <= near * at[j]):
            continue
        for i in range(j + 1, min(n, j + 1 + life)):
            if c[i] > h[j] or c[i] < l[j]:
                break
            if l[i] < l[j]:
                out.append((e[i], e[i] - tf, l[i], h[j], e[i] + W, NAN))
                break


@lists
def fvg_ev(o, h, l, c, e, tf, av, EV, kb, frac, TE, buf, out):
    """After each event (0 known from, 1 pattern may start, 2 low of the move, 3 -, 4 search until, 5 target or nan): first gap up, limit order inside it."""
    n = len(c)
    for q in range(len(EV)):
        ext = EV[q][2]
        i = max(int(EV[q][1]) // tf + 2, 2)
        while i < n and e[i] <= EV[q][4]:
            if e[i] > EV[q][0] and l[i] < ext:
                break
            if l[i] > h[i - 2] and c[i - 1] > o[i - 1] and (c[i - 1] - o[i - 1] >= kb * av[i - 2]):
                px = l[i] - frac * (l[i] - h[i - 2])
                ok = True
                j = i + 1
                while j < n and e[j] <= EV[q][0]:
                    if l[j] <= px:
                        ok = False
                    j += 1
                if ok:
                    ts = max(e[i], int(EV[q][0]))
                    out.append((ts, 1, 2, px, ts + TE * tf, ext, NAN, ext - buf * abs(ext), EV[q][5], NAN, INF, NAN))
                    break
            i += 1


@rule("A020-1", ht=60, tf=5, pv=3, near=1.0, life=10, w=120, kb=1.5, frac=0.0, te=24, rr1=2.0)
def a020_1(D, p):
    """Trend = the last 1-hour swing (3 candles each side) that was broken by a close; support = the last swing low, within 1 ATR of the candle; sweep within 10 hours; the gap within 2 hours after it, order kept 2 hours."""

    def f(V):
        H = V.on(p["ht"])
        q = H.piv(p["pv"])
        s = H.struct(p["pv"])
        E = H.events(_crt2, p["ht"], s[0], q[0], q[4], H.atr(), p["near"], p["life"], p["w"])
        E = E[np.argsort(E[:, 0], kind="stable")]
        return V.loop(fvg_ev, p["tf"], ab(V), E, p["kb"], p["frac"], p["te"], BUF)

    return dict(od=both(D, p, f))


def evmk(E):
    """Buys at the closes that an event list gives, the stop just beyond the event's low, the target in its last column."""
    od = at_closes(E[:, 0])
    od[:, 7], od[:, 8] = E[:, 2] - BUF * np.abs(E[:, 2]), E[:, 5]
    return od


@rule("A020-2", tf=60, pv=3, near=0.0, life=10, rr1=2.0, dirn=1)
def a020_2(D, p):
    """Trend = the last 1-hour swing (3 candles each side) that was broken by a close; the sweep may come within 10 candles; stop just below the sweep wick; buys only."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.struct(p["pv"])
        E = V.events(_crt2, p["tf"], s[0], q[0], q[4], V.atr(), p["near"], p["life"], 0)
        return evmk(E)

    return dict(od=both(D, p, f))


@lists
def _weekfalse(o, h, l, c, e, tf, dc, dl_, WO, R, life, hold, out):
    n = len(c)
    nd = len(dc)
    for w in range(1, nd // 7 + 1):
        d0 = 5 + 7 * w
        if d0 >= nd:
            break
        PL = 1e18
        PH = -1e18
        for b in range((d0 - 7) * 1440 // tf, d0 * 1440 // tf):
            PL = min(PL, l[b])
            PH = max(PH, h[b])
        lo = 1e18
        T = -1
        for d in range(d0, min(d0 + 7, nd)):
            lo = min(lo, dl_[d])
            if lo < PL and dc[d] > PL:
                T = (d + 1) * 1440
                break
        if T < 0:
            continue
        x = d0 * 1440 // tf
        hb = T // tf
        for b in range(d0 * 1440 // tf, hb):
            if l[b] < l[x]:
                x = b
        lev = NAN
        j = x + 1
        while j + R < n and e[j + R] <= T + life:
            ok = True
            for q in range(max(x, j - R), j + R + 1):
                if q != j and h[q] >= h[j]:
                    ok = False
                    break
            if ok:
                lev = h[j]
                break
            j += 1
        if not lev == lev:
            continue
        i = j + R
        ext = l[x]
        for b in range(j + 1, min(n, (T + life) // tf)):
            if b >= hb and l[b] < ext:
                break
            if c[b] > lev and b >= j + R:
                ts = max(e[b], T)
                if e[b] < T and (not c[hb - 1] > lev):
                    continue
                out.append((ts, 1, 0, NAN, 0, NAN, NAN, ext - 0.0003 * abs(ext), NAN, PH, ts + hold, NAN))
                break


@rule("A022-1", tf=60, R=2, life=4320, hold=10080, rr1=1.0, f1=0.5, bea=1)
def a022_1(D, p):
    """Week from Monday 5:30 am India; after the daily close back inside, the first 1-hour swing (2 candles each side) after the extreme must be broken by a close within 3 days (at once if it already is); stop beyond the week's extreme; half out at 1:1, stop to entry, rest at the other end of last week; closed after 7 days at the latest."""
    B = D.b(1440)

    def f(V):
        dc, dl = (B.c, B.l) if V.sg > 0 else (-B.c, -B.h)
        return V.loop(_weekfalse, p["tf"], dc, dl, 0, p["R"], p["life"], p["hold"])

    return dict(od=both(D, p, f))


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


@rule("A023-1", tf=5, n=20, m=2.0, piv=2, two=2, far=0.5, maxb=60, rr1=1.0, f1=0.55, bea=1)
def a023_1(D, p):
    """Swing = lowest of 2 candles each side and outside the band; false break = a wick or one close past it that closes back within a candle; entry after two closes above the neckline, skipped when price is already half the pattern's height away; stop below the second low; 55% out at 1:1, stop to entry, rest at the start of the earlier move (at least 1:2)."""
    tf = p["tf"]
    mid, sd = (D.sma(tf, p["n"]), D.sd(tf, p["n"]))

    def f(V):
        return V.loop(_wm, V.sg * mid - p["m"] * sd, V.sg * mid + p["m"] * sd, V.piv(5)[0], p["piv"], p["two"], p["far"], p["maxb"])

    return dict(od=both(D, p, f))


@lists
def _dawn(o, h, l, c, e, tf, a, clr, mn, t1, t2, mode, wick, buf, out):
    n = len(c)
    nb = 1440 // tf
    for d in range(1, n // nb + 1):
        z = d * nb
        s = z - a // tf
        hi = -1e18
        lo = 1e18
        for b in range(s, z):
            hi = max(hi, h[b])
            lo = min(lo, l[b])
        w = hi - lo
        if w < mn * abs(c[z - 1]) or abs(c[z - 1] - o[s]) < clr * w:
            continue
        up = c[z - 1] > o[s]
        mid = (hi + lo) / 2
        brk = False
        red = False
        x = lo
        plo = 0.0
        if mode < 2 and (not up):
            continue
        for b in range(z, min(n, z + t2 // tf)):
            late = e[b] > z * tf + t1
            if mode == 0:
                if c[b] < mid or c[b] < lo:
                    if late:
                        break
                    continue
                r = h[b] - l[b]
                eng = c[b] > o[b] and c[b - 1] < o[b - 1] and (c[b] >= o[b - 1])
                if late and l[b] <= mid + 0.15 * w and (c[b] < hi) and (eng or (r > 0 and c[b] > o[b] and (min(o[b], c[b]) - l[b] >= wick * r))):
                    out.append((e[b], 1, 0, NAN, 0, NAN, NAN, l[b] - 0.25 * (c[b] - l[b]), hi, NAN, INF, NAN))
                    break
            elif mode == 1:
                if not brk:
                    if c[b] > hi:
                        brk = True
                        red = False
                    continue
                if c[b] < lo:
                    break
                if c[b] < o[b]:
                    plo = l[b] if not red else min(plo, l[b])
                    red = True
                elif red:
                    plo = min(plo, l[b])
                    if c[b] > h[b - 1] and late:
                        out.append((e[b], 1, 0, NAN, 0, NAN, NAN, plo - buf * abs(plo), NAN, NAN, INF, NAN))
                        break
            else:
                x = min(x, l[b])
                if x < lo and c[b] > lo and late and (c[b] < hi):
                    out.append((e[b], 1, 0, NAN, 0, NAN, NAN, x - buf * abs(x), NAN, hi, INF, NAN))
                    break


def dawn(D, p, mode):
    return dict(od=both(D, p, lambda V: V.loop(_dawn, p["tf"], p["a"], p["clr"], p["mn"], 60, p["t2"], mode, 0.5, BUF)))


@rule("A026-1", tf=15, a=150, clr=0.3, mn=0.003, t2=150, f1=0.5, bea=1, rr2=3.0)
def a026_1(D, p):
    """Range 3:00-5:30 am India, skipped below 0.3% or without a clear move; entry 6:30-8:00 am on a hammer or engulfing candle that touches the 50% line and closes above it; stop below the candle plus a quarter; half out at the range's end, stop to entry, rest at 1:3."""
    return dawn(D, p, 0)


@rule("A026-2", tf=15, a=150, clr=0.3, mn=0.003, t2=210, f1=0.5, bea=1, rr1=1.0, rr2=3.0)
def a026_2(D, p):
    """Same range; a close beyond it in its own direction, then a pull-back candle, then a close beyond the candle before, 6:30-9:00 am; stop behind the pull-back; half out at 1:1, stop to entry, rest at 1:3 (stop and targets are not given)."""
    return dawn(D, p, 1)


@rule("A026-3", tf=15, a=150, clr=0.0, mn=0.003, t2=210, f1=0.5, bea=1, rr1=1.0)
def a026_3(D, p):
    """Same range; price goes beyond one edge and a candle closes back inside, 6:30-9:00 am; stop beyond the extreme; half out at 1:1, stop to entry, rest at the other edge (stop and targets are not given)."""
    return dawn(D, p, 2)


def need_minor(x):
    return x < 2


@lists
def _ob(o, h, l, c, e, tf, ph, phi, st, mpl, mpli, need, TE, slz, buf, out):
    """After a break of structure: zone = last red candle before the move; needs a newer minor low above it (to be swept); limit at the zone's top."""
    used = -1
    act = False
    zt = zl = 0.0
    x = 0
    t0 = 0
    sent = False
    for i in range(3, len(c)):
        if act:
            if l[i] <= zt or i - t0 > TE:
                act = False
            elif not sent and mpli[i] > x and (mpl[i] > zt):
                sent = True
                out.append((e[i], 1, 2, zt, e[t0] + TE * tf, zl, NAN, zl - buf * abs(zl), NAN, NAN, INF, NAN))
        if phi[i] >= 0 and phi[i] != used and (c[i] > ph[i]):
            used = phi[i]
            if need and st[i - 1] < 0:
                continue
            x = phi[i]
            for j in range(phi[i], i + 1):
                if l[j] < l[x]:
                    x = j
            z = x
            while z > x - 10 and z > 0 and (c[z] >= o[z]):
                z -= 1
            if c[z] >= o[z]:
                continue
            zt = h[z] if h[z] < c[i] else o[z]
            zl = min(l[x], l[z]) if slz == 0 else l[z]
            if not zt < l[i]:
                continue
            act = True
            sent = not need_minor(need)
            t0 = i
            if sent:
                out.append((e[i], 1, 2, zt, e[i] + TE * tf, zl, NAN, zl - buf * abs(zl), NAN, NAN, INF, NAN))


@rule("A029-1", tf=15, pv=5, mp=2, need=1, te=100, rr1=2.0)
def a029_1(D, p):
    """15-minute chart, swings of 5 candles each side, break by a close; zone = the last opposite candle before the move; a newer minor low (2 candles each side) must lie above the zone, so it is swept on the way in; limit order at the zone, valid 100 candles; stop beyond the zone; target 1:2."""

    def f(V):
        q = V.piv(p["pv"])
        m = V.piv(p["mp"])
        s = V.struct(p["pv"])
        return V.loop(_ob, p["tf"], q[0], q[1], s[0], m[4], m[5], p["need"], p["te"], 0, BUF)

    return dict(od=both(D, p, f))


@lists
def _boxgap(o, h, l, c, e, tf, at, N, bk, kb, TE, slm, frac, out):
    for i in range(N + 20, len(c)):
        j = i - 1
        a = at[j - 1]
        if c[j] - o[j] < kb * a or not l[i] > h[i - 2]:
            continue
        hi = -1e18
        lo = 1e18
        for b in range(j - N, j):
            hi = max(hi, h[b])
            lo = min(lo, l[b])
        if hi - lo > bk * a or c[j] <= hi:
            continue
        g = l[i] - h[i - 2]
        px = l[i] - frac * g
        sl = h[i - 2] - 0.1 * g if slm == 0 else l[j] - 0.0002 * abs(l[j])
        out.append((e[i], 1, 2, px, e[i] + TE * tf, sl, NAN, sl, NAN, NAN, INF, NAN))


@rule("A029-2", tf=15, N=20, bk=4.0, kb=1.5, te=20, slm_=0, frac=0.0, rr1=2.0)
def a029_2(D, p):
    """15-minute chart; range = 20 candles no higher than 4 ATR; breakout candle's body at least 1.5 ATR; limit order at the gap's edge, kept 20 candles; stop just beyond the gap; target 1:2."""
    return dict(od=both(D, p, lambda V: V.loop(_boxgap, p["tf"], V.atr(), p["N"], p["bk"], p["kb"], p["te"], p["slm_"], p["frac"])))


@lists
def _eqzone(o, h, l, c, e, evx, pl, pli, pl2, pl2i, tol, rev, life, tries, buf, out):
    n = len(c)
    for i in range(3, n):
        if evx[i] != 1:
            continue
        x = i
        for j in range(max(0, i - rev), i + 1):
            if l[j] < l[x]:
                x = j
        a = pl[x - 1] if x > 0 else NAN
        b = pl2[x - 1] if x > 0 else NAN
        if not (a == a and b == b) or abs(a - b) > tol * abs(a) or (not l[x] < min(a, b)):
            continue
        zt, zl = (h[x], l[x])
        t = 0
        away = False
        for j in range(i + 1, min(n, i + 1 + life)):
            if c[j] < zl:
                break
            if l[j] > zt:
                away = True
            if away and l[j] <= zt and (c[j] > o[j]) and (c[j] > c[j - 1]):
                s = min(l[j], l[j - 1])
                out.append((e[j], 1, 0, NAN, 0, NAN, NAN, s - buf * abs(s), NAN, NAN, INF, NAN))
                t += 1
                away = False
                if t >= tries:
                    break


@rule("A029-3", tf=60, pv=3, tol=0.0015, rev=10, life=100, tries=2, rr1=3.0)
def a029_3(D, p):
    """1-hour chart; two swing lows within 0.15% are taken out and price breaks the last swing high within 10 candles: the lowest candle is the zone, valid 100 candles; entry on the first rising candle in the zone; stop behind that candle; target 1:3; two tries."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.struct(p["pv"])
        return V.loop(_eqzone, s[1], q[4], q[5], q[6], q[7], p["tol"], p["rev"], p["life"], p["tries"], BUF)

    return dict(od=both(D, p, f))


@rule("A031-1", tf=10080, a=12, b=26, s=9, dirn=1)
def a031_1(D, p):
    """Weekly chart (week from Monday 5:30 am India); buy the second upward MACD cross below zero, sell on the opposite cross."""
    tf, off, k = p["tf"], 5 * DAY, max(p["a"], p["b"]) - 1
    B = D.b(tf, off)
    m, s = ema(B.c, p["a"]) - ema(B.c, p["b"]), np.full(B.n, NAN)
    s[k:] = ema(m[k:], p["s"])
    up, on, crosses = xup(m, s), np.zeros(B.n, bool), 0
    for i in range(B.n):
        if m[i] > 0:
            crosses = 0
        elif up[i]:
            crosses += 1
            on[i] = crosses >= 2
    return dict(od=at_closes(B.e[on]), tf=tf, off=off, xl=xup(s, m), xs=up)


@lists
def _lvl(l, c, e, H, pl, pli, age, tol, out):
    """Per candle: the higher-chart swing low (not yet closed below, younger than `age` minutes) that this candle's low touches; nan if none. Second row: when it was made (bar)."""
    P = [0.0] * 300
    T = [0] * 300
    m = 0
    b0 = -1
    seen = -1
    for i in range(len(c)):
        out[0][i] = NAN
        out[1][i] = NAN
        b = e[i] // H - 1
        best = -1
        w = 0
        for j in range(m):
            if l[i] <= P[j] * (1 + tol) if P[j] > 0 else l[i] <= P[j] * (1 - tol):
                if c[i] >= P[j] and (best < 0 or P[j] < P[best]):
                    best = j
        if best >= 0:
            out[0][i] = P[best]
            out[1][i] = T[best]
        for j in range(m):
            if c[i] >= P[j] and e[i] - (T[j] + 1) * H <= age:
                P[w] = P[j]
                T[w] = T[j]
                w += 1
        m = w
        while b0 < b:
            b0 += 1
            if pli[b0] != seen:
                seen = pli[b0]
                if seen >= 0 and c[i] >= pl[b0]:
                    if m == 300:
                        P[:200] = P[100:300].copy()
                        T[:200] = T[100:300].copy()
                        m = 200
                    P[m] = pl[b0]
                    T[m] = seen
                    m += 1
    return np.array(out)


def levels(V, H, pv, days, tol):

    def f():
        q = V.piv(pv, None, H)
        return _lvl(V.l, V.c, V.e, H, q[4], q[5], int(days * 1440), tol, np.empty((2, V.n)))

    return V.D.kept(("lvl", V.tf, V.sg, H, pv, days, tol), f)


@rule("A032-1", tf=15, ht=60, pv=5, days=10, tol=0.002, wick=0.5, te=4, rr1=2.0)
def a032_1(D, p):
    """Zones = 1-hour swings (5 candles each side) of the last 10 days that no 15-minute candle has closed beyond, 0.2% wide; rejection candle = right colour with a wick of half its length; order at its break, good for 4 candles; stop behind the candle; target 1:2."""

    def f(V):
        lv = levels(V, p["ht"], p["pv"], p["days"], p["tol"])[0]
        L = (lv == lv) & (V.c > V.o) & V.pin(p["wick"])
        return V.orders(L, V.l - BUF * np.abs(V.l), typ=1, px=V.h, bars=p["te"], dead=V.l)

    return dict(od=both(D, p, f))


@lists
def _sunday(o, h, l, c, e, st, w0, tp, sl, pct, hold, out):
    n = len(c)
    for w in range(n // 10080 + 1):
        a = 3 * 1440 + w * 10080
        s = a + 1440 + st
        a = s - w0
        if a < 0:
            continue
        if s > n:
            break
        hi = -1e18
        lo = 1e18
        for m in range(a, s):
            hi = max(hi, h[m])
            lo = min(lo, l[m])
        P = abs(hi) if pct else 1.0
        out.append((s, 1, 1, hi, s + hold, lo, NAN, hi - sl * P, hi + tp * P, NAN, s + hold, NAN))


@rule("A036-2", weeks=2, tf=1, st=990, w0=2430, pt=1000.0, sl=500.0, pct=0, hold=1440)
def a036_2(D, p):
    """Zone = the whole weekend range up to Sunday 10 pm India; order at its break, one side only; target 1,000 points; stop 500 points (not given); closed after 24 hours."""
    d = p.get("dirn", 0)
    r = []
    for sg in (1,) if d == 1 else (-1,) if d == 2 else (1, -1):
        V = Side(D, 1, sg)
        r.append(mirror(V.loop(_sunday, p["st"], p["w0"], p["pt"], p["sl"], p["pct"], p["hold"]), sg))
    return dict(od=merge(r))


def prevday(V, k=1, per=1440, off=0):
    """High and low (in the view) of the k-th last finished day, as known at each candle's close."""

    def f():
        B = V.D.b(per, off)
        hi, lo = (B.h, B.l) if V.sg > 0 else (-B.l, -B.h)
        i = (V.e - 1 - off) // per - k
        g = lambda x: np.where(i >= 0, x[np.clip(i, 0, len(x) - 1)], NAN)
        return (g(hi), g(lo))

    return V.D.kept(("pday", V.tf, V.sg, k, per, off), f)


def strongc(V, body=0.5):
    r = V.h - V.l
    return (r > 0) & (V.c > V.o) & (V.c - V.o >= body * r)


@rule("A041-1", tf=15, ht=60, pv=5, days=5, tol=0.0015, sw=3, rr1=1.0, f1=0.5, bea=1, far=3.0)
def a041_1(D, p):
    """Levels = yesterday's high and low and 1-hour swings (5 candles each side) of 5 days; the last broken swing on 15 minutes and on 1 hour must point the same way; confirmation = a candle of the right colour closing in its better half; stop behind the last 3 candles; half out at 1:1, stop to entry, rest at yesterday's far level or 1:3."""
    tf = p["tf"]

    def f(V):
        lv = levels(V, p["ht"], p["pv"], p["days"], p["tol"])[0]
        ph, pl = prevday(V)
        t = p["tol"] * np.abs(V.c)
        near = (lv == lv) | (V.l <= pl + t) & (V.c > pl) | (V.l <= ph + t) & (V.c > ph)
        s15 = V.struct(5)[0]
        s60 = V.D.seen(tf, V.struct(3, None, p["ht"])[0], p["ht"])
        L = near & (s15 > 0) & (s60 > 0) & strongc(V, 0.3) & (V.c >= (V.h + V.l) / 2) & (V.c > lag(V.c))
        sl = V.lo(p["sw"]) - BUF * np.abs(V.c)
        r = V.c - sl
        t2 = np.where(ph > V.c + 1.5 * r, np.minimum(ph, V.c + p["far"] * r), V.c + p["far"] * r)
        return V.orders(L, sl, tp2=t2)

    return dict(od=both(D, p, f))


@lists
def _sms(o, h, l, c, e, ok, mpl, mpli, bph, bpl, two, qual, pdh, buf, out):
    s = 0
    ext = 0.0
    x = 0
    lev = 0.0
    cnt = 0
    used = -1
    for i in range(5, len(c)):
        if mpli[i] >= 0 and mpli[i] != used and (l[i] < mpl[i]):
            used = mpli[i]
            if bph[i] > bpl[i] and l[i] < (bph[i] + bpl[i]) / 2 and (l[i] > bpl[i] - (bph[i] - bpl[i])):
                s = 1
                ext = l[i]
                x = i
                lev = h[i]
                cnt = 0
                continue
        if s == 1:
            if l[i] < ext:
                ext = l[i]
                x = i
                lev = h[i]
                cnt = 0
                continue
            if i - x > 60:
                s = 0
                continue
            if cnt == 0 and c[i] <= lev:
                if h[i] > lev:
                    lev = h[i]
                continue
            cnt = cnt + 1 if c[i] > lev else 0
            if cnt >= two:
                s = 0
                if ok[i] and c[i] < bph[i]:
                    sl = ext - buf * abs(ext)
                    out.append(
                        (e[i], 1, 0, NAN, 0, NAN, NAN, sl, NAN, pdh[i] if pdh[i] > c[i] + 1.6 * (c[i] - sl) else c[i] + 2.5 * (c[i] - sl), INF, NAN)
                    )


def dayflag(V):
    """True on days that follow a day which broke the low of the day before and closed back above it."""

    def f():
        B = V.on(1440)
        x = np.zeros(B.n)
        x[1:] = (B.l[1:] < B.l[:-1]) & (B.c[1:] > B.l[:-1])
        return seen_or(V.D, V.tf, x, 1440, 0.0) > 0

    return V.D.kept(("dflag", V.tf, V.sg), f)


def kill(V, w):
    return np.ones(V.n, bool) if not w else _hours(V, 420, 600) | _hours(V, 720, 900)


@rule("A042-1", tf=5, mp=2, bp=5, bt=15, two=2, win=1, rr1=1.5, f1=0.5, bea=1, day=1, dirn=1)
def a042_1(D, p):
    """Bullish day = yesterday broke the low of the day before and closed back above it; 15-minute move = last swing low to swing high (5 candles each side); a minor 5-minute low in its lower half is swept, then two 5-minute closes above the first high after it; stop below the sweep; half out at 1:1.5, stop to entry, rest at yesterday's high; London and New York hours; buys only."""

    def f(V):
        m = V.piv(p["mp"])
        q = V.piv(p["bp"], None, p["bt"])
        H = p["bt"]
        ok = kill(V, p["win"]) & (dayflag(V) if p["day"] else True)
        return V.loop(_sms, ok, m[4], m[5], V.seen(q[0], H), V.seen(q[4], H), p["two"], 0, prevday(V)[0], BUF)

    return dict(od=both(D, p, f))


def okfilter(od, V, ok):
    return od if not len(od) else od[ok[od[:, 0].astype(np.int64) // V.tf - 1]]


@rule("A042-2", tf=15, pv=5, q=0.618, slq=1.02, tpq=0.0, te=48, day=1, win=0, dirn=1)
def a042_2(D, p):
    """Golden zone = 0.618 of the newest 15-minute leg (swings of 5 candles each side) on a bullish day; limit order re-placed as the high moves up, valid 12 hours; stop below the leg; target = its high (the previous day's high is often the same); buys only."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.struct(p["pv"])
        od = V.loop(_leg, p["tf"], q[0], q[1], q[4], q[5], s[0], 0, p["q"], p["slq"], p["tpq"], p["te"], 0)
        return okfilter(od, V, kill(V, p["win"]) & (dayflag(V) if p["day"] else True))

    return dict(od=both(D, p, f))


@lists
def _leglev(o, h, l, c, e, tf, ph, phi, m1, half, TE, buf, ok, out):
    """Leg as in _leg; limit at the first level under its middle: a small swing low or the top of a gap."""
    on = False
    lo = hi = 0.0
    used = -1
    t0 = x = 0
    px = -1e18
    for i in range(3, len(c)):
        if on and (l[i] <= px or l[i] <= lo or i - t0 > TE):
            on = False
        if phi[i] >= 0 and phi[i] != used and (c[i] > ph[i]):
            used = phi[i]
            x = phi[i]
            hi = -1e18
            for j in range(phi[i], i + 1):
                if l[j] < l[x]:
                    x = j
                hi = max(hi, h[j])
            lo = l[x]
            on = True
            t0 = i
        elif on:
            hi = max(hi, h[i])
        px = -1e18
        if on:
            mid = hi - half * (hi - lo)
            for j in range(x + 1, i):
                if m1[j] and l[j] < mid and (l[j] > lo):
                    good = True
                    for b in range(j + 1, i + 1):
                        if l[b] < l[j]:
                            good = False
                            break
                    if good and l[j] > px:
                        px = l[j]
                if j >= x + 2 and l[j] > h[j - 2] and (l[j] < mid):
                    good = True
                    for b in range(j + 1, i + 1):
                        if l[b] <= l[j]:
                            good = False
                            break
                    if good and l[j] > px:
                        px = l[j]
            if px > lo and c[i] > px and ok[i]:
                out.append((e[i], 1, 2, px, e[i] + tf, NAN, NAN, lo - buf * abs(lo), hi, NAN, INF, NAN))


@rule("A042-3", tf=15, pv=5, half=0.5, te=48, day=1, win=0, minrr=0.0, dirn=1)
def a042_3(D, p):
    """Same bullish day; limit order at the first level under the middle of the newest 15-minute leg: a small swing low or an open gap; stop below the leg; target = its high; valid 12 hours; buys only."""

    def f(V):
        q = V.piv(p["pv"])
        m1 = np.zeros(V.n, bool)
        m1[1:-1] = (V.l[1:-1] < V.l[:-2]) & (V.l[1:-1] <= V.l[2:])
        return V.loop(_leglev, p["tf"], q[0], q[1], m1, p["half"], p["te"], BUF, kill(V, p["win"]) & (dayflag(V) if p["day"] else True))

    return dict(od=both(D, p, f))


@rule("A042-4", tf=1440, hold=1, up=0, dirn=1)
def a042_4(D, p):
    """Entry at the day's open (5:30 am India); stop below the false-break candle; target = its high; out after 24 hours; buys only."""

    def f(V):
        L = np.zeros(V.n, bool)
        L[1:] = (V.l[1:] < V.l[:-1]) & (V.c[1:] > V.l[:-1])
        if p["up"]:
            L &= V.c > V.o
        return V.orders(L, V.l - BUF * np.abs(V.l), V.h, tx=V.e + p["hold"] * V.tf - 1.0)

    return dict(od=both(D, p, f))


@lists
def _retest(o, h, l, c, e, L, id_, at, ok, maxc, tol, look, sln, sm, buf, pts, tpts, out):
    """First close beyond a level (once per level), then the first right-coloured candle that comes back to it and closes beyond it."""
    used = -1
    n = len(c)
    for i in range(20, n):
        if not L[i] == L[i] or id_[i] == used or (not c[i] > L[i]):
            continue
        if not c[i - 1] <= L[i]:
            if id_[i] != id_[i - 1]:
                used = id_[i]
            continue
        used = id_[i]
        if h[i] - l[i] > maxc * at[i]:
            continue
        v = L[i]
        for j in range(i + 1, min(n, i + 1 + look)):
            if c[j] < v - tol * abs(v):
                break
            if l[j] <= v + tol * abs(v) and c[j] > v and (c[j] > o[j]) and (sm == 0 or c[j] - o[j] >= sm * (h[j] - l[j])):
                if ok[j]:
                    s = 1e18
                    for b in range(j - sln + 1, j + 1):
                        s = min(s, l[b])
                    s -= buf * abs(s)
                    t = NAN
                    if pts > 0:
                        s = c[j] - pts
                        t = c[j] + tpts
                    out.append((e[j], 1, 0, NAN, 0, NAN, NAN, s, t, NAN, INF, NAN))
                break


def lev1h(V, H, pv):
    q = V.piv(pv, None, H)
    D = V.D
    return D.kept(("lh", V.tf, V.sg, H, pv), lambda: (D.seen(V.tf, q[0], H), seen_or(D, V.tf, q[1], H, -1.0)))


def retest(D, p, okf=None, pts=0.0, tpts=0.0):

    def f(V):
        L, i = lev1h(V, p["ht"], p["pv"])
        ok = okf(V) if okf else np.ones(V.n, bool)
        return V.loop(_retest, L, i, V.atr(), ok, p.get("maxc", 1000000000.0), p["tol"], p["look"], p["sln"], p.get("sm", 0.0), BUF, pts, tpts)

    return dict(od=both(D, p, f))


@rule("A045-1", tf=15, ht=60, pv=5, t4=240, tol=0.001, look=48, sln=1, rr1=1.5, f1=0.5, bea=1, rr2=3.0, dirn=2)
def a045_1(D, p):
    """Trend = last broken 4-hour swing (3 candles each side) points down; support = last 1-hour swing low, broken by a 15-minute close; retest within 12 hours by a red candle that touches it; stop above that candle; half out at 1:1.5, stop to entry, rest at 1:3; sells only."""
    return retest(D, p, lambda V: V.D.seen(V.tf, V.struct(3, None, p["t4"])[0], p["t4"]) > 0)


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


@rule("A046-1", tf=5, xt=15, pv=5, q=0.618, xr=70, hh=1)
def a046_1(D, p):
    """Swings of 5 candles each side on the 5-minute chart; EMA 20 / 50 / 200 in order; a candle touches the 0.618 pull-back and closes back above it; stop below the leg; the speaker's exit indicator is hidden, so the exit is the 15-minute RSI 14 above 70 (below 30 for sells)."""
    return stack(D, p, 0)


@rule("A046-2", tf=5, xt=15, pv=5, q=0.618, xr=70, hh=1, near=0.0005)
def a046_2(D, p):
    """As the first setup, but the 0.618 level must lie in an open gap of the leg that no candle has closed half through; stop below the gap; same exit."""
    return stack(D, p, 1)


@rule("A046-3", tf=5, xt=15, pv=5, q=0.618, xr=70, hh=1, near=0.0015, dirn=1)
def a046_3(D, p):
    """As the second setup, and the 200 EMA must be at the same price (within 0.15%); stop below the gap; same exit; buys only."""
    return stack(D, p, 2)


@lists
def _brk_ema(o, h, l, c, e, m, away, look, out):
    below = 0
    t = -1
    lo = 0.0
    for i in range(1, len(c)):
        if not m[i] == m[i]:
            continue
        if c[i] < m[i]:
            below += 1
            t = -1
            continue
        if below >= away:
            t = i
            lo = l[i]
        elif t >= 0:
            lo = min(lo, l[i])
            if i - t > look:
                t = -1
            elif l[i] <= m[i] and c[i] > o[i]:
                out.append((e[i], 1, 0, NAN, 0, NAN, NAN, lo - 0.0002 * abs(c[i]), NAN, NAN, INF, NAN))
                t = -1
        below = 0


@rule("A047-1", tf=15, n=200, away=10, look=20, rr1=2.0, ber=1.0, sun=1)
def a047_1(D, p):
    """Break = first close beyond the 200 EMA after 10 closes on the other side; retest within 20 candles that touches the EMA and closes back; stop behind the lowest price since the break; target 1:2 (none is given); stop to entry at 1:1; no Sunday."""

    def f(V):
        od = V.loop(_brk_ema, V.ema(p["n"]), p["away"], p["look"])
        if p["sun"] and len(od):
            od = od[(od[:, 0] // 1440 + 2) % 7 != 6]
        return od

    return dict(od=both(D, p, f))


@lists
def _dayhi(o, h, l, c, e, tf, old, mind, buf, out):
    nb = 1440 // tf
    hi = 0.0
    x = 0
    red = NAN
    for i in range(1, len(c)):
        if c[i] < o[i]:
            red = c[i]
        q = i % nb
        if q == 0:
            hi = h[i]
            x = i
            continue
        if h[i] >= hi:
            hi = h[i]
            x = i
        if i - x >= old and q * tf >= mind and (q < nb - 1) and (red == red) and (red < hi):
            out.append((e[i], 1, 1, hi, e[i] + tf, NAN, NAN, red - buf * abs(red), NAN, NAN, INF, NAN))


@rule("A049-2", tf=5, old=12, mind=360, rr1=1.0, trk=1.0, trf=0.5, dirn=2)
def a049_2(D, p):
    """Order at the day's low once it is an hour old and the day 6 hours old; stop above the body of the last green 5-minute candle; small target 1:1 with a trailing stop of one risk from half a risk of profit on; sells only."""
    return dict(od=both(D, p, lambda V: V.loop(_dayhi, p["tf"], p["old"], p["mind"], BUF)))


@rule("A050-1", tf=15, ht=60, pv=3, ret=0.38, wick=0.6, rr1=2.0)
def a050_1(D, p):
    """Points 1-4 = the last two 1-hour highs and lows both rising (3 candles each side); 5th point = a pull-back of at least 38%; pin bar = wick at least 60% of a 15-minute candle; stop behind the pin bar; target 1:2; one trade per swing."""

    def f(V):
        H = p["ht"]
        q = V.piv(p["pv"], None, H)
        g = lambda x: V.seen(x, H)
        ph, phi, ph2, pl, pli, pl2 = (g(q[j]) for j in (0, 1, 2, 4, 5, 6))
        L = (ph > ph2) & (pl > pl2) & (phi > pli) & (V.l <= ph - p["ret"] * (ph - pl)) & (V.l > pl) & V.pin(p["wick"]) & (V.c < ph)
        i = np.flatnonzero(L)
        k = phi[i]
        first = np.r_[True, k[1:] != k[:-1]] if len(i) else np.zeros(0, bool)
        M = np.zeros(V.n, bool)
        M[i[first]] = True
        return V.orders(M, V.l - BUF * np.abs(V.l))

    return dict(od=both(D, p, f))


@lists
def _touches(h, l, N, edge, hi, lo, out):
    for i in range(N, len(h)):
        a = b = 0
        w = hi[i - 1] - lo[i - 1]
        ua = ub = False
        for j in range(i - N, i):
            x = h[j] >= hi[i - 1] - edge * w
            y = l[j] <= lo[i - 1] + edge * w
            if x and (not ua):
                a += 1
            if y and (not ub):
                b += 1
            ua, ub = (x, y)
        out[i] = min(a, b)
    return np.array(out)


@rule("A050-2", tf=15, ht=60, pv=3, kb=1.5, body=0.7, N=40, box=6.0, rr1=2.0)
def a050_2(D, p):
    """Power candle = body at least 1.5 ATR and 70% of its range on the 15-minute chart; it must close beyond the last 1-hour swing with the 1-hour trend, or out of a 40-candle box with 3 touches on each side; stop behind the candle; target 1:2 (none is given)."""
    tf = p["tf"]
    N = p["N"]

    def f(V):
        a = V.atr()
        L0, i0 = lev1h(V, max(p["ht"], tf), p["pv"])
        st = V.D.seen(tf, V.struct(p["pv"], None, max(p["ht"], tf))[0], max(p["ht"], tf))
        pw = (V.c - V.o >= p["kb"] * lag(a)) & (V.c - V.o >= p["body"] * (V.h - V.l))
        hi, lo = (V.hi(N), V.lo(N))
        tch = V.D.kept(("tch", tf, V.sg, N), lambda: _touches(V.h, V.l, N, 0.2, hi, lo, np.zeros(V.n)))
        bx = (V.c > lag(hi)) & (lag(hi) - lag(lo) <= p["box"] * lag(a)) & (tch >= 3)
        tr = (st > 0) & (V.c > L0) & (lag(V.c) <= L0)
        return V.orders(pw & (bx | tr), V.lo(p.get("sln", 1)) - BUF * np.abs(V.l))

    return dict(od=both(D, p, f))


@rule("A050-3", tf=15, pv=5, tol=0.003, wick=0.5, edge=0.15, minh=0.004)
def a050_3(D, p):
    """Box = the last two swing highs and the last two swing lows (5 candles each side) each within 0.3%; pin bar (wick half of the candle) at an edge that closes inside; stop behind it; target = the other side of the box."""

    def f(V):
        q = V.piv(p["pv"])
        t = p["tol"] * np.abs(V.c)
        hi, lo = (np.minimum(q[0], q[2]), np.minimum(q[4], q[6]))
        w = hi - lo
        L = (
            (np.abs(q[0] - q[2]) <= t)
            & (np.abs(q[4] - q[6]) <= t)
            & (w >= p["minh"] * np.abs(V.c))
            & (V.l <= lo + p["edge"] * w)
            & (V.c > lo)
            & (V.c < lo + 0.5 * w)
            & V.pin(p["wick"])
        )
        return V.orders(L, V.l - BUF * np.abs(V.l), hi)

    return dict(od=both(D, p, f))


def dayarr(V, pct):
    """Per finished day, in the view: poc, vah, val, high, low, shape (+1 P: bulk at the top after a rise, -1 b, 0 D, 9 neither)."""

    def f():
        D = V.D
        poc, vah, val = _day_profiles(D, pct)
        B = D.b(1440)
        m = min(len(poc), B.n)
        poc, vah, val = (poc[:m], vah[:m], val[:m])
        pos = (poc - B.l[:m]) / np.maximum(B.h[:m] - B.l[:m], 1e-09)
        s = np.where(
            (pos > 2 / 3) & (B.c[:m] > B.o[:m]),
            1.0,
            np.where((pos < 1 / 3) & (B.c[:m] < B.o[:m]), -1.0, np.where((pos >= 1 / 3) & (pos <= 2 / 3), 0.0, 9.0)),
        )
        return (poc, vah, val, B.h[:m], B.l[:m], s) if V.sg > 0 else (-poc, -val, -vah, -B.l[:m], -B.h[:m], np.where(np.abs(s) == 1, -s, s))

    return V.D.kept(("dayarr", V.sg, pct), f)


def dayprof(V, pct):
    """The same for yesterday at each candle, plus: did today open inside yesterday's value area?"""

    def f():
        A = dayarr(V, pct)
        m = len(A[0])
        i = (V.e - 1) // 1440
        j = i - 1
        r = [np.where(j >= 0, x[np.clip(j, 0, m - 1)], NAN) for x in A]
        op = V.sg * V.D.o[np.minimum(i * 1440, V.D.n - 1)]
        return (*r, (op <= r[1]) & (op >= r[2]))

    return V.D.kept(("dprof", V.tf, V.sg, pct), f)


def once_a_day(V, L):
    i = np.flatnonzero(L)
    d = (V.e[i] - 1) // 1440
    M = np.zeros(V.n, bool)
    if len(i):
        M[i[np.r_[True, d[1:] != d[:-1]]]] = True
    return M


@rule("A052-1", tf=15, pct=0.7, sw=3, way=0, ins=1, rr1=2.0, dmax=1)
def a052_1(D, p):
    """Profile of the day from 5:30 am India, 70% value area; P day = busiest price in the top third and a rising day, b day = the reverse; entry on a turn from the busiest price (two candles hold the dip) or after two 15-minute closes beyond the area; stop behind the last 3 candles; target 1:2; one trade a day."""

    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"])
        m = V.lo(3)
        dip = (m <= poc) & (V.l > m) & (lag(V.l) > m) & (V.c > poc) & (V.c > V.o) & (V.c < vah)
        two = (V.c > vah) & (lag(V.c) > vah) & (lag(V.c, 2) <= vah)
        L = (s == 1) & (ins if p["ins"] else True) & (dip if p["way"] == 1 else two if p["way"] == 2 else dip | two)
        return V.orders(once_a_day(V, L), V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


@rule("A052-2", tf=15, pct=0.7, sw=3, vr=1.0, minrr=0.0, dmax=1)
def a052_2(D, p):
    """After a P or b day (as above) two 15-minute closes beyond the value area against yesterday's move, the second with volume above its 20-candle average; stop behind the last 3 candles; target = the start of yesterday's move (its far extreme); one trade a day."""
    vs = D.vsma(p["tf"], 20)

    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"])
        L = (s == -1) & (V.c > vah) & (lag(V.c) > vah) & (lag(V.c, 2) <= vah) & (V.h > lag(V.h)) & (V.v >= p["vr"] * vs) & (V.c < hi)
        return V.orders(once_a_day(V, L), V.lo(p["sw"]) - BUF * np.abs(V.c), hi)

    return dict(od=both(D, p, f))


@rule("A052-3", tf=15, pct=0.7, slh=0.35, tgt=0, conf=0)
def a052_3(D, p):
    """After a D day (busiest price in the middle third) with today's open inside the area: limit orders at both edges for the whole day; stop 35% of the area's height beyond the edge; target = the busiest price."""
    tf = p["tf"]

    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"])
        w = vah - val
        ok = (s == 0) & ins
        tg = vah if p["tgt"] else poc
        if p["conf"]:
            return V.orders(
                once_a_day(V, ok & (V.l <= val) & (V.c > val) & (V.c > V.o)), val - p["slh"] * w, tg, tx=((V.e - 1) // 1440 + 1) * 1440.0 - 1
            )
        A = dayarr(V, p["pct"])
        m = len(A[0])
        d = np.arange(1, min(m, (V.D.n - 1) // 1440) + 1)
        op = V.sg * V.D.o[d * 1440]
        P, H, W0, sh = (A[0][d - 1], A[1][d - 1], A[2][d - 1], A[5][d - 1])
        q = (sh == 0) & (op <= H) & (op >= W0)
        d, P, H, W0 = (d[q], P[q], H[q], W0[q])
        od = np.full((len(d), 12), NAN)
        t = d * 1440.0
        od[:, 0] = t
        od[:, 1] = 1
        od[:, 2] = 2
        od[:, 3] = W0
        od[:, 4] = t + 1440
        od[:, 7] = W0 - p["slh"] * (H - W0)
        od[:, 8] = H if p["tgt"] else P
        od[:, 10] = t + 1439
        return od

    return dict(od=both(D, p, f))


@lists
def _afterfail(o, h, l, c, e, tf, ph, phi, pl, pli, sl5, body, age, need, sweep, buf, tm, out):
    """A failed break of a swing low within `age` minutes, then a strong close above the last swing high."""
    used = -1
    tf_ = -(10**9)
    brk = False
    bl = NAN
    bi = 0
    usedp = -1
    for i in range(1, len(c)):
        if pli[i] >= 0 and l[i] < pl[i] and (pli[i] != usedp):
            usedp = pli[i]
            brk = True
            bl = pl[i]
            bi = i
        if brk and c[i] > bl:
            if i - bi <= 24:
                tf_ = i
            brk = False
        r = h[i] - l[i]
        strong = r > 0 and c[i] - o[i] >= body * r
        if need == 0:
            if phi[i] >= 0 and phi[i] != used and (c[i] > ph[i]):
                used = phi[i]
                if strong and c[i - 1] <= ph[i] and ((i - tf_) * tf <= age):
                    s = sl5[i] if sl5[i] < c[i] else l[i]
                    s -= buf * abs(s)
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, s, c[i] + tm * (c[i] - s), NAN, INF, NAN))


@rule("A054-2", tf=5, pv=12, body=0.6, age=1440, rr1=2.0, dirn=1)
def a054_2(D, p):
    """Level = the last 5-minute swing high (12 candles each side); a support must have been broken and won back in the last 24 hours; entry on a strong close (body 60% of the candle) above the level; stop below the last small swing low (5 candles); target 1:2 as the next level; buys only."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.piv(p.get("sp", 5))
        return V.loop(_afterfail, p["tf"], q[0], q[1], q[4], q[5], s[4], p["body"], p["age"], 0, 0, BUF, 2.0)

    return dict(od=both(D, p, f))


@lists
def _reclaim(o, h, l, c, e, L, within, look, tol, body, buf, out):
    s = 0
    ext = lv = 0.0
    t = 0
    for i in range(1, len(c)):
        if not L[i] == L[i]:
            continue
        if L[i] != lv:
            s = 0
            lv = L[i]
        if s == 0:
            if l[i] < lv and c[i - 1] >= lv:
                s = 1
                ext = l[i]
                t = i
            if s == 1 and c[i] > lv:
                s = 2
                t = i
            continue
        if s == 1:
            ext = min(ext, l[i])
            if c[i] > lv:
                s = 2
                t = i
            elif i - t > within:
                s = 3
        elif s == 2:
            ext = min(ext, l[i])
            if i - t > look:
                s = 3
                continue
            if c[i] < lv:
                s = 1
                t = i
                continue
            if l[i] <= lv + tol * abs(lv) and c[i] > o[i] and (c[i] - o[i] >= body * (h[i] - l[i])):
                out.append((e[i], 1, 0, NAN, 0, NAN, NAN, ext - buf * abs(ext), NAN, NAN, INF, NAN))
                s = 3


@rule("A056-1", tf=5, within=12, look=24, tol=0.001, body=0.6, rr1=3.0)
def a056_1(D, p):
    """5-minute chart; yesterday's low (day from 5:30 am India) is broken and won back by a close within an hour; within 2 hours a strong candle (body 60%) touches the level again and closes above it; stop below the false break; target 1:3; one trade per level and day."""
    per = p.get("per", 1440)
    off = 5 * 1440 if per == 10080 else 0
    return dict(od=both(D, p, lambda V: V.loop(_reclaim, prevday(V, 1, per, off)[1], p["within"], p["look"], p["tol"], p["body"], BUF)))


@lists
def _nygap(o, h, l, c, e, tf, NY, rl, last, mode, TE, frac, slm, av, kb, buf, out):
    n = len(c)
    for d in range(len(NY)):
        a = NY[d] // tf
        z = a + rl // tf
        end = min(n, (NY[d] + last) // tf)
        if z >= n:
            break
        hi = -1e18
        for b in range(a, z):
            hi = max(hi, h[b])
        g = -1
        for i in range(z + 1, end):
            if g < 0:
                if (
                    l[i] > h[i - 2]
                    and h[i - 2] <= hi
                    and (c[i - 1] > hi)
                    and (l[i] > hi - (l[i] - h[i - 2]))
                    and (c[i - 1] - o[i - 1] >= kb * av[i - 2])
                ):
                    g = i
                    if mode == 1:
                        px = l[i] - frac * (l[i] - h[i - 2])
                        s = l[i - 2] if slm == 0 else h[i - 2]
                        s -= buf * abs(s)
                        out.append((e[i], 1, 2, px, min(e[i] + TE * tf, NY[d] + last), NAN, NAN, s, NAN, NAN, INF, NAN))
                        break
                    ext = 1e18
                    ent = -1
                continue
            if c[i] < h[g - 2]:
                break
            if l[i] <= l[g]:
                ext = min(ext, l[i])
                if c[i] < o[i] or ent < 0:
                    ent = i
            if ent >= 0 and i > ent and (c[i] > o[i]) and (c[i] > max(o[ent], c[ent])):
                ext = min(ext, l[i])
                out.append((e[i], 1, 0, NAN, 0, NAN, NAN, ext - buf * abs(ext), NAN, NAN, INF, NAN))
                break


@rule("A059-1", weeks=1, tf=1, rl=5, last=90, kb=0.0, rr1=3.0)
def a059_1(D, p):
    """9:30-9:35 New York range; on the 1-minute chart the first gap that runs through its edge; price comes back into the gap and a candle closes beyond the body of the candle that entered it; stop at the lowest price of that dip; target 1:3; only the first 90 minutes."""
    return dict(
        od=both(
            D,
            p,
            lambda V: V.loop(
                _nygap,
                p["tf"],
                _new_york(D),
                p["rl"] - p["rl"] % p["tf"] if p["rl"] >= p["tf"] else p["tf"],
                p["last"],
                0,
                0,
                0.0,
                0,
                ab(V),
                p["kb"],
                BUF,
            ),
        )
    )


@rule("A059-2", tf=5, rl=15, last=390, kb=0.0, frac=0.0, slm_=0, te=99, rr1=2.0)
def a059_2(D, p):
    """9:30-9:45 New York range; the first 5-minute gap through its edge until 4 pm New York; limit order at the gap's near edge; stop under the first of the three gap candles; target 1:2."""
    return dict(
        od=both(D, p, lambda V: V.loop(_nygap, p["tf"], _new_york(D), p["rl"], p["last"], 1, p["te"], p["frac"], p["slm_"], ab(V), p["kb"], BUF))
    )


@lists
def _fade(o, h, l, c, e, at, N, w, kb, slp, buf, out):
    last = -100
    for i in range(N + 20, len(c)):
        if o[i] - c[i] < kb * at[i - 1] or i - last < N:
            continue
        hi = -1e18
        lo = 1e18
        for b in range(i - N, i):
            hi = max(hi, h[b])
            lo = min(lo, l[b])
        if hi - lo > w * abs(c[i]) or c[i] >= lo:
            continue
        last = i
        out.append((e[i], 1, 0, NAN, 0, NAN, NAN, c[i] - slp * abs(c[i]), lo, hi, INF, NAN))


@rule("A060-1", tf=5, N=36, w=0.008, kb=2.5, slp=0.015, f1=0.5, bea=1, dirn=2)
def a060_1(D, p):
    """Range = 3 hours of 5-minute candles no wider than 0.8%; a green candle with a body of at least 2.5 ATR closes above it: sell; stop 1.5% (about 750 points in the video); half out at the range's top, stop to entry, rest at its bottom; sells only."""
    return dict(od=both(D, p, lambda V: V.loop(_fade, V.atr(), p["N"], p["w"], p["kb"], p["slp"], BUF)))


@lists
def _fast618(o, h, l, c, e, mv, nb, q, back, TE, buf, tpq, out):
    s = 0
    lo = hi = 0.0
    hi_i = 0
    tch = False
    ml = 0.0
    for i in range(nb, len(c)):
        if s == 0:
            x = 1e18
            for b in range(i - nb, i + 1):
                x = min(x, l[b])
            if h[i] - x >= mv * abs(x):
                s = 1
                lo = x
                hi = h[i]
                hi_i = i
                tch = False
            continue
        if h[i] > hi and (not tch):
            hi = h[i]
            hi_i = i
            continue
        w = hi - lo
        if i - hi_i > TE or l[i] <= lo or h[i] > hi:
            s = 0
            continue
        if l[i] <= hi - q * w:
            ml = l[i] if not tch else min(ml, l[i])
            tch = True
        if tch and c[i] > hi - back * w and (c[i] > o[i]):
            sl = min(ml, hi - q * w - 0.0012 * abs(c[i]))
            out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl - buf * abs(sl), hi - tpq * w, NAN, INF, NAN))
            s = 0


@rule("A060-2", tf=15, mv=0.02, nb=8, q=0.618, back=0.5, te=48, tpq=0.0, dirn=1)
def a060_2(D, p):
    """Fast move = at least 2% within two hours; price falls to its 61.8% level, then a green 15-minute candle closes back above the 50% level; stop below the 61.8% line and the dip; target = the high of the move; buys only."""
    return dict(od=both(D, p, lambda V: V.loop(_fast618, p["mv"], p["nb"], p["q"], p["back"], p["te"], BUF, p["tpq"])))


@rule("A060-3", tf=15, ht=60, pv=5, tol=0.001, look=24, sln=1, pt=1000.0, st=500.0)
def a060_3(D, p):
    """Levels = last 1-hour swings (5 candles each side); a 15-minute close beyond, then a retest within 6 hours; stop 500 points, target 1,000 points (middle of the numbers named)."""
    return retest(D, p, None, p["st"], p["pt"])


@lists
def _startc(o, h, l, c, e, tf, ph, phi, TE, buf, minleg, out):
    used = -1
    for i in range(3, len(c)):
        if phi[i] < 0 or phi[i] == used or (not c[i] > ph[i]):
            continue
        used = phi[i]
        x = phi[i]
        for j in range(phi[i], i + 1):
            if l[j] < l[x]:
                x = j
        z = x
        while z < i and c[z] <= o[z]:
            z += 1
        px = h[z]
        if c[i] <= px or c[i] - l[x] < minleg * abs(c[i]):
            continue
        good = True
        for j in range(z + 2, i + 1):
            if l[j] <= px:
                good = False
        if good:
            out.append((e[i], 1, 2, px, e[i] + TE * tf, l[x], NAN, l[x] - buf * abs(l[x]), NAN, NAN, INF, NAN))


@rule("A063-1", tf=5, pv=3, te=60, minleg=0.0, rr1=2.0)
def a063_1(D, p):
    """Swings of 3 candles each side, broken by a close on the 5-minute chart; line = the high of the first green candle of the move (low of the first red one for sells); limit order there, kept 5 hours; stop beyond the swing; target 1:2."""
    return dict(od=both(D, p, lambda V: (lambda q: V.loop(_startc, p["tf"], q[0], q[1], p["te"], BUF, p["minleg"]))(V.piv(p["pv"]))))


@rule("A064-1", tf=5, ht=60, pv=5, n=200, tol=0.001, look=36, sln=1, rr1=2.0, f1=0.5, rr2=3.0)
def a064_1(D, p):
    """Levels = last 1-hour swings (5 candles each side); 5-minute close beyond with price on the right side of the 200 EMA; retest within 3 hours; stop behind the entry candle; half out at 1:2, rest at 1:3."""
    return retest(D, p, lambda V: V.c > V.ema(p["n"]))


@lists
def _afterfail2(o, h, l, c, e, tf, ph, phi, pl, pli, sl5, body, age, sweep, buf, out):
    """Level broken once (wick or close), closed back below, a swing low taken, then a strong close above the level again. Uses only finished candles."""
    used = -1
    R = NAN
    s = 0
    t0 = 0
    dip = False
    lowp = NAN
    for i in range(1, len(c)):
        if s == 0 or (s > 0 and phi[i] != used and (phi[i] >= 0) and (h[i] > ph[i]) and (ph[i] > R)):
            if phi[i] >= 0 and phi[i] != used and (h[i] > ph[i]):
                used = phi[i]
                R = ph[i]
                s = 1
                t0 = i
                dip = False
                lowp = pl[i]
                if c[i] < R:
                    s = 2
                continue
        if s == 1:
            if c[i] < R:
                s = 2
            elif i - t0 > 6:
                s = 0
        elif s == 2:
            if l[i] < lowp or (pli[i] > t0 and l[i] < pl[i]):
                dip = True
            if (i - t0) * tf > age:
                s = 0
                continue
            if c[i] > R:
                r = h[i] - l[i]
                if (dip or not sweep) and r > 0 and (c[i] - o[i] >= body * r):
                    x = sl5[i] if sl5[i] < c[i] else l[i]
                    x -= buf * abs(x)
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, x, NAN, NAN, INF, NAN))
                    s = 0
                elif not dip and sweep:
                    s = 1
                    t0 = i
                else:
                    s = 0


@rule("A065-2", tf=15, pv=5, body=0.5, age=2880, sweep=1, rr1=2.0, dirn=1)
def a065_2(D, p):
    """Resistance = last 15-minute swing high (5 candles each side); first break fails (price closes back below), price falls through a swing low, then a strong 15-minute close above the same resistance within 2 days; stop below the last swing low; target 1:2; buys only."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.piv(p.get("sp", 3))
        return V.loop(_afterfail2, p["tf"], q[0], q[1], q[4], q[5], s[4], p["body"], p["age"], p["sweep"], BUF)

    return dict(od=both(D, p, f))


@lists
def _inside(o, h, l, c, e, tf, dh, dl_, life, tgt, buf, out):
    n = len(c)
    nb = 1440 // tf
    for d in range(2, len(dh) + 1):
        if not (dh[d - 1] < dh[d - 2] and dl_[d - 1] > dl_[d - 2]):
            continue
        H, L, T = (dh[d - 1], dl_[d - 1], dh[d - 2])
        brk = False
        ext = 1e18
        for b in range(d * nb, min(n, (d + life) * nb)):
            if not brk:
                if h[b] > H:
                    break
                if l[b] < L:
                    brk = True
                    ext = l[b]
            else:
                if h[b] >= H:
                    break
                ext = min(ext, l[b])
            if brk:
                out.append((e[b], 1, 1, H, e[b] + tf, NAN, NAN, ext - buf * abs(ext), T if tgt == 0 else NAN, NAN, INF, NAN))


@rule("A067-1", tf=15, life=5, tgt=0)
def a067_1(D, p):
    """Yesterday's range lies inside the day before's; after one side is broken, an order waits at the other side for up to 5 days; stop beyond the extreme of the first break; target = the day before yesterday's high (low for sells)."""
    q = dict(p)

    def f(V):
        B = V.on(1440)
        return V.loop(_inside, p["tf"], B.h, B.l, p["life"], 0, BUF)

    return dict(od=both(D, q, f))


@lists
def _obz(o, h, l, c, ph, phi, zt, zl):
    used = -1
    a = b = NAN
    for i in range(1, len(c)):
        if a == a and c[i] < b:
            a = b = NAN
        if phi[i] >= 0 and phi[i] != used and (c[i] > ph[i]):
            used = phi[i]
            x = phi[i]
            for j in range(phi[i], i + 1):
                if l[j] < l[x]:
                    x = j
            z = x
            while z > x - 10 and z > 0 and (c[z] >= o[z]):
                z -= 1
            if c[z] < o[z]:
                a = h[z]
                b = min(l[x], l[z])
        zt[i] = a
        zl[i] = b
    return (zt, zl)


def obzone(V, H, pv):

    def f():
        W = V.on(H)
        q = W.piv(pv)
        a, b = _obz(W.o, W.h, W.l, W.c, q[0], q[1], np.full(W.n, NAN), np.full(W.n, NAN))
        return (V.D.seen(V.tf, a, H), V.D.seen(V.tf, b, H))

    return V.D.kept(("obz", V.tf, V.sg, H, pv), f)


@rule("A121-2", tf=5, ht=15, pv=5, mp=2, wick=0.5, te=3, rr1=3.0, ber=1.0, dirn=1)
def a121_2(D, p):
    """Order block = the last red 15-minute candle before a move that broke a swing high (5 candles each side); a small 5-minute low is swept inside it; pin bar with half its length as wick, order above its high for 3 candles; stop below it; target 1:3 (none is given); stop to entry at 1:1; buys only."""

    def f(V):
        a, b = obzone(V, p["ht"], p["pv"])
        m = V.piv(p["mp"])[4]
        L = (V.l <= a) & (V.c > b) & (V.l < lag(m)) & (V.c > lag(m)) & (V.c > V.o) & V.pin(p["wick"])
        return V.orders(L, V.l - BUF * np.abs(V.l), typ=1, px=V.h, bars=p["te"], dead=V.l)

    return dict(od=both(D, p, f))


@lists
def _trap(o, h, l, c, e, tf, pl, pli, ph, mn, within, age, hold, minrr, buf, out):
    used = -1
    s = 0
    lv = ext = 0.0
    t0 = 0
    held = 0
    for i in range(1, len(c)):
        if s == 0 and pli[i] >= 0 and (pli[i] != used) and (l[i] < pl[i] - mn * abs(pl[i])):
            used = pli[i]
            if (i - pli[i]) * tf <= age:
                s = 1
                lv = pl[i]
                ext = l[i]
                t0 = i
                held = 0
            else:
                continue
        if s == 1:
            ext = min(ext, l[i])
            if i - t0 > within:
                s = 0
                continue
            if c[i] > lv:
                held += 1
                if held > hold:
                    sl = ext - buf * abs(ext)
                    t = ph[i]
                    s = 0
                    if not (t == t and t - c[i] >= minrr * (c[i] - sl)):
                        t = c[i] + max(minrr, 1.0) * 2 * (c[i] - sl) if minrr > 0 else NAN
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, sl, t, t + (t - c[i]) * 0.8 if t == t else NAN, INF, NAN))
            else:
                held = 0


def a054_1(D, p):
    return dict(
        od=both(
            D, p, lambda V: (lambda q: V.loop(_trap, p["tf"], q[4], q[5], q[0], p["mn"], p["within"], p["age"], p["hold"], 1.0, BUF))(V.piv(p["pv"]))
        )
    )


@rule("A129-2", tf=60, pv=10, mn=0.0, within=2, age=20160, hold=0)
def a129_2(D, p):
    """Level = the last 1-hour swing (10 candles each side); swept and closed back inside within 2 candles: trade at that close; stop beyond the sweep; target = the last opposite swing (2 times the stop if that is closer than 1:1); stop and target are not given."""
    return a054_1(D, p)


@lists
def _lsweep(o, h, l, c, e, L, id_, ok, within, body, slm, sln, buf, tx, out):
    """First poke below a level (once per id), closed back above within `within` candles: buy at that close."""
    used = -1.0
    s = 0
    ext = lv = 0.0
    t = 0
    cur = -1.0
    for i in range(1, len(c)):
        if not L[i] == L[i]:
            continue
        if id_[i] != cur:
            cur = id_[i]
            s = 0
            lv = L[i]
        if s == 0 and cur != used and (l[i] < lv) and (c[i - 1] >= lv):
            s = 1
            ext = l[i]
            t = i
            used = cur
        if s == 1:
            ext = min(ext, l[i])
            if i - t >= within:
                s = 0
                continue
            if c[i] > lv and c[i] > o[i] and (c[i] - o[i] >= body * (h[i] - l[i])):
                s = 0
                if ok[i]:
                    x = ext
                    if slm == 1:
                        x = min(l[i], ext if sln else l[i])
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, x - buf * abs(x), NAN, NAN, tx[i], NAN))


SES2 = ((0, 540), (420, 960), (780, 1320))


def lastsess(V):
    """High and low (in the view) of the last finished session (Asia 0-9, London 7-16, New York 13-22 UTC) and its number."""

    def f():
        D = V.D
        m = D.n // 1440 + 1
        d = np.arange(m, dtype=np.int64) * 1440
        A = np.concatenate([d + a for a, _ in SES2])
        Z = np.concatenate([d + b for _, b in SES2])
        k = np.argsort(Z, kind="stable")
        A, Z = (A[k], Z[k])
        q = Z <= D.n
        A, Z = (A[q], Z[q])
        S = 15
        B = V.on(S)
        hi = np.array([B.h[a // S : z // S].max() for a, z in zip(A, Z)])
        lo = np.array([B.l[a // S : z // S].min() for a, z in zip(A, Z)])
        i = np.searchsorted(Z, V.e, side="right") - 1
        g = lambda x: np.where(i >= 0, x[np.maximum(i, 0)], NAN)
        return (g(hi), g(lo), i)

    return V.D.kept(("lses", V.tf, V.sg), f)


@rule("A129-3", tf=15, within=2, body=0.0, rr1=2.0)
def a129_3(D, p):
    """Sessions in UTC: Asia 0-9, London 7-16, New York 13-22; the first poke beyond the last finished session's high or low that closes back inside within 2 candles; stop beyond the poke; target 1:2 (stop, target and entry are not given)."""

    def f(V):
        hi, lo, i = lastsess(V)
        return V.loop(_lsweep, lo, i, np.ones(V.n, bool), p["within"], p["body"], 0, 0, BUF, np.full(V.n, INF))

    return dict(od=both(D, p, f))


def fl(V):
    d, v = V.D.flow(V.tf)
    return (V.sg * d, v)


@rule("A348-1", tf=15, n=4, x=0.05, sw=4, rr1=2.0)
def a348_1(D, p):
    """Delta = Binance perpetual taker buys minus sells, 15-minute candles; four candles in a row with sellers ahead (together at least 5% of volume), but the close is not lower than before them: buy; stop below those candles; target 1:2 (entry, stop and target are not given)."""

    def f(V):
        d, v = fl(V)
        n = p["n"]
        L = (rsum(d < 0, n) == n) & (rsum(d, n) <= -p["x"] * rsum(v, n)) & (V.c >= lag(V.c, n))
        return V.orders(L, V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


@rule("A348-2", tf=15, x=1.0, sw=4, rr1=2.0)
def a348_2(D, p):
    """Same delta; three candles of shrinking selling (the first at least normal size), then a candle with buyers ahead: buy; stop below the four candles; target 1:2 (not given)."""

    def f(V):
        d, v = fl(V)
        a = V.D.kept(("ad", V.tf), lambda: sma(np.abs(np.nan_to_num(d)), 50))
        L = (lag(d, 3) < lag(d, 2)) & (lag(d, 2) < lag(d)) & (lag(d) < 0) & (d > 0) & (-lag(d, 3) >= p["x"] * lag(a, 4))
        return V.orders(L, V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


@rule("A442-1", tf=5, N=10, ka=2.0, wk_=0.1, te=5, lev=0.5, rr1=1.0, f1=0.5, bea=1, tlm=2)
def a442_1(D, p):
    """5-minute chart; signal candle = bigger than the last 10 or at least 2 ATR, with a closing wick of at most 10%; order at its high for 5 candles; stop just below its middle; half out at 1:1, stop to entry, rest trailed behind each finished candle."""
    B = D.b(p["tf"])

    def f(V):
        r = V.h - V.l
        mx = V.D.kept(("mxr", V.tf, p["N"]), lambda: highest(V.B.h - V.B.l, p["N"]))
        L = (V.c > V.o) & ((r > lag(mx)) | (r >= p["ka"] * lag(V.atr()))) & (V.h - V.c <= p["wk_"] * r) & (r > 0)
        s = V.h - p["lev"] * r
        return V.orders(L, s - BUF * np.abs(s), typ=1, px=V.h, bars=p["te"], dead=s)

    return dict(od=both(D, p, f), tf=p["tf"], tl=B.l, ts=B.h)


@rule("A462-1", tf=5, n1=20, n2=50, w=5, val=3, rr1=1.0)
def a462_1(D, p):
    """The lengths are kept for the speaker's course: 20 and 50 EMA and MACD 12 / 26 / 9 used, 5-minute chart; MACD cross within the last 5 candles; order at the break of the closing candle, good for 3 candles; stop at the far average; target 1:1."""
    tf = p["tf"]
    m, s = D.macd(tf, 12, 26, 9)

    def f(V):
        a, b = (V.ema(p["n1"]), V.ema(p["n2"]))
        hi, lo = (np.maximum(a, b), np.minimum(a, b))
        L = (V.c > hi) & (lag(V.c) <= lag(hi)) & (V.sg * m > V.sg * s) & (rsum(xup(V.sg * m, V.sg * s), p["w"]) > 0)
        return V.orders(L, lo, typ=1, px=V.h, bars=p["val"])

    return dict(od=both(D, p, f))


@lists
def _noon(o, h, l, c, e, tf, s0, ln, end, half, sln, buf, out):
    n = len(c)
    nb = 1440 // tf
    for d in range(n // nb + 1):
        a = d * nb + s0 // tf
        z = a + ln // tf
        if z >= n:
            break
        hi = -1e18
        lo = 1e18
        for b in range(a, z):
            hi = max(hi, h[b])
            lo = min(lo, l[b])
        if c[z - 1] >= o[a]:
            continue
        for b in range(z, min(n, d * nb + end // tf)):
            if c[b] > hi:
                s = 1e18
                for j in range(b - sln + 1, b + 1):
                    s = min(s, l[j])
                out.append((e[b], 1, 0, NAN, 0, NAN, NAN, s - buf * abs(s), NAN, NAN, d * nb * tf + end, NAN))
                break


@rule("A464-1", tf=5, s0=435, ln=30, end=1110, sln=2, rr1=3.0)
def a464_1(D, p):
    """Candle 12:45-1:15 pm India; red candle and a 5-minute close above its high: buy; green candle and a close below its low: sell; stop behind the last two 5-minute candles; target 1:3 (not given); closed at midnight; the speaker's Renko indicator is left out."""

    def f(V):
        od = V.loop(_noon, p["tf"], p["s0"], p["ln"], max(p["end"], p["s0"] + p["ln"] + 60), 0, p["sln"], BUF)
        return od

    return dict(od=both(D, p, f))


@lists
def _zones(o, h, l, c, e, tf, L, R, look, gapk, slk, tgt, out):
    n = len(c)
    nb = 1440 // tf
    for d in range(21, n // nb + 1):
        z = d * nb
        if z >= n + 0 and z > n:
            break
        op = c[z - 1]
        adr = 0.0
        for q in range(d - 20, d):
            hi = -1e18
            lo = 1e18
            for b in range(q * nb, (q + 1) * nb):
                hi = max(hi, h[b])
                lo = min(lo, l[b])
            adr += (hi - lo) / 20
        dem = sup = NAN
        b = z - 1 - R
        while b > max(L, z - look) and (not (dem == dem and sup == sup)):
            if not dem == dem and l[b] < op:
                ok = True
                for j in range(b - L, b + R + 1):
                    if l[j] < l[b]:
                        ok = False
                        break
                if ok:
                    dem = l[b]
            if not sup == sup and h[b] > op:
                ok = True
                for j in range(b - L, b + R + 1):
                    if h[j] > h[b]:
                        ok = False
                        break
                if ok:
                    sup = h[b]
            b -= 1
        if not (dem == dem and sup == sup) or sup - dem < gapk * adr:
            continue
        out.append((e[z - 1], 1, 2, dem, e[z - 1] + 1440, NAN, NAN, dem - slk * adr, op if tgt == 0 else sup, NAN, e[z - 1] + 1439, NAN))


@rule("A482-2", tf=15, pv=10, look=480, gapk=0.5, slk=0.3, tgt=1)
def a482_2(D, p):
    """At 5:30 am India: demand = the last 15-minute swing low (10 candles each side) below the open, supply = the last swing high above it, at least half a normal daily range apart; limit orders at both for the day; stop 0.3 daily ranges beyond; target = the other zone; closed after 24 hours (entry, stop and target are not given)."""
    return dict(od=both(D, p, lambda V: V.loop(_zones, p["tf"], p["pv"], p["pv"], p["look"], p["gapk"], p["slk"], p["tgt"])))


@lists
def _cisdev(o, h, l, c, e, tf, N, st, W, run, life, out):
    """In a downtrend: new low of N candles after a fast fall; a close above the open of that fall confirms; the event starts the search for the gap."""
    x = -1
    line = NAN
    for i in range(N, len(c)):
        new = True
        for j in range(i - N, i):
            if l[j] < l[i]:
                new = False
                break
        if new:
            m = i
            if c[m] >= o[m]:
                m -= 1
            z = m
            while z > 1 and c[z - 1] < o[z - 1]:
                z -= 1
            if c[m] < o[m] and m - z + 1 >= run and (st[i] < 0):
                x = i
                line = o[z]
            else:
                x = -1
            continue
        if x >= 0:
            if i - x > W:
                x = -1
            elif c[i] > line:
                out.append((e[i], e[x] - tf, l[x], NAN, e[i] + life * tf, NAN))
                x = -1


@rule("B019-2", tf=60, N=20, pv=3, run=2, w=24, find=6, kb=1.0, frac=0.0, te=48, rr1=2.0, dirn=1)
def b019_2(D, p):
    """1-hour chart in a downtrend; after a low made by at least 2 falling candles in a row, a close above the start of that fall confirms the turn; limit order at the gap left by the rise, kept 48 candles; stop below the low; target 1:2; buys only."""

    def f(V):
        E = V.events(_cisdev, p["tf"], p["N"], V.struct(p["pv"])[0], p["w"], p["run"], p["find"])
        return V.loop(fvg_ev, p["tf"], ab(V), E, p["kb"], p["frac"], p["te"], BUF)

    return dict(od=both(D, p, f))


@lists
def _invgap(o, h, l, c, e, tf, av, kb, life, W, TE, mode, buf, out):
    """mode 0: a gap down that a close breaks upward becomes support; mode 1: it must also overlap a new gap up (balanced range). CISD line must be passed too."""
    n = len(c)
    G = [0] * 60
    m = 0
    for i in range(22, n):
        w = 0
        for a in range(m):
            g = G[a]
            if i - g > life:
                continue
            top = l[g - 2]
            bot = h[g]
            hit = False
            zt = 0.0
            if mode == 0:
                hit = c[i] > top
                zt = top
            elif l[i] > h[i - 2] and i - 2 >= g - 1:
                lo2 = max(bot, h[i - 2])
                hi2 = min(top, l[i])
                if hi2 > lo2:
                    hit = True
                    zt = hi2
            if not hit:
                G[w] = g
                w += 1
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
            b = i
            while b < min(n, i + W):
                if l[b] < l[x]:
                    break
                if b > i and l[b] <= zt:
                    break
                if c[b] > line and c[b] > zt:
                    out.append((e[b], 1, 2, zt, e[b] + TE * tf, l[x], NAN, l[x] - buf * abs(l[x]), NAN, NAN, INF, NAN))
                    break
                b += 1
        m = w
        if h[i] < l[i - 2] and o[i - 1] - c[i - 1] >= kb * av[i - 2] and (m < 60):
            G[m] = i
            m += 1


def od_sort(od):
    return od[np.argsort(od[:, 0], kind="stable")]


@rule("B019-4", tf=60, kb=1.0, life=60, w=12, te=24, rr1=2.0, dirn=1)
def b019_4(D, p):
    """1-hour chart; a gap down and a later gap up overlap: the shared zone; after a close above the start of the last fall, limit order at the zone's top for 24 candles; stop below the low between them; target 1:2; buys only."""
    return dict(od=both(D, p, lambda V: od_sort(V.loop(_invgap, p["tf"], ab(V), p["kb"], p["life"], p["w"], p["te"], 1, BUF))))


@lists
def _devva(h, l, v, tf, pct, rb, n):
    """Volume profile of the day so far at each candle's close: poc, vah, val (rows of rb x price)."""
    out = np.full((3, n), NAN)
    H = [0.0] * 4000
    for i in range(n):
        a = i * tf
        q = a % 1440
        if q == 0:
            w = rb * (h[a] + l[a]) / 2
            base = (h[a] + l[a]) / 2 - 2000 * w
            H[:] = [0.0] * 4000
            x0 = 3999
            x1 = 0
            tot = 0.0
        for m in range(a, a + tf):
            x = min(max(int((l[m] - base) / w), 0), 3999)
            y = min(max(int((h[m] - base) / w), 0), 3999)
            z = v[m] / (y - x + 1)
            for k in range(x, y + 1):
                H[k] += z
            x0 = min(x0, x)
            x1 = max(x1, y)
            tot += v[m]
        if tot <= 0:
            continue
        p = x0
        for k in range(x0, x1 + 1):
            if H[k] > H[p]:
                p = k
        s = H[p]
        x = y = p
        while s < pct * tot and (x > x0 or y < x1):
            dn = H[x - 1] if x > x0 else -1.0
            up = H[y + 1] if y < x1 else -1.0
            if up >= dn:
                y += 1
                s += up
            else:
                x -= 1
                s += dn
        out[0, i] = base + (p + 0.5) * w
        out[1, i] = base + (y + 1) * w
        out[2, i] = base + x * w
    return np.array(out)


def devva(V, pct):
    q = V.D.kept(("dva", V.tf, pct), lambda: _devva(V.D.h, V.D.l, V.D.v, V.tf, pct, 0.0005, V.n))
    return (q[0], q[1], q[2]) if V.sg > 0 else (-q[0], -q[2], -q[1])


@rule("B037-3", tf=15, pct=0.7, frm=240, x=0.05, ber=1.0)
def b037_3(D, p):
    """Balanced day = busiest price of the day so far in the middle 40% of its value area; heavy selling (5% of volume over two candles, Binance delta) below the lower edge, then a candle with buyers ahead closes back inside: buy; stop below; target = the area's other edge; stop to entry at 1:1."""

    def f(V):
        poc, vah, val = (lag(x) for x in devva(V, p["pct"]))
        d, v = fl(V)
        w = vah - val
        bal = np.abs(poc - (vah + val) / 2) <= 0.2 * w
        d2 = lag(rsum(np.nan_to_num(d), 2))
        v2 = lag(rsum(np.nan_to_num(v), 2))
        L = (
            bal
            & (V.lo(3) < val)
            & (V.c > val)
            & (V.c > V.o)
            & (d > 0)
            & (d2 <= -p["x"] * v2)
            & (lag(V.c) <= val + 0.15 * w)
            & (V.e % 1440 >= p["frm"])
        )
        return V.orders(L, V.lo(3) - BUF * np.abs(V.c), vah)

    return dict(od=both(D, p, f))


@rule("B062-2", tf=5, red=5, kb=1.0, sw=6, rr1=4.0, dirn=1)
def b062_2(D, p):
    """Bitcoin itself; five red 5-minute candles in a row, then a green one with a body of at least 1 ATR: buy; stop below those candles; target 1:4 (50 points for a 12-point stop in the video); buys only."""

    def f(V):
        n = p["red"]
        L = lag(rsum(V.c < V.o, n) == n, 1, False).astype(bool) & (V.c - V.o >= p["kb"] * lag(V.atr()))
        return V.orders(L, V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


@lists
def _grab(o, h, l, c, e, tf, pl, pli, ph, sph, sphi, within, W, TE, frac, slm, buf, out):
    used = -1
    n = len(c)
    s = 0
    x = 0
    lv = 0.0
    t = 0
    for i in range(3, n):
        if s == 0 and pli[i] >= 0 and (pli[i] != used) and (l[i] < pl[i]):
            used = pli[i]
            s = 1
            lv = pl[i]
            x = i
            t = i
        if s == 1:
            if l[i] < l[x]:
                x = i
            if c[i] > lv:
                s = 2
                t = i
            elif i - t > within:
                s = 0
            else:
                continue
        if s == 2:
            if l[i] < l[x]:
                s = 0
                continue
            if i - t > W:
                s = 0
                continue
            if sphi[i] >= 0 and c[i] > sph[i]:
                s = 0
                for g in range(i, x + 1, -1):
                    if l[g] > h[g - 2] and g - 2 >= x - 1:
                        px = l[g] - frac * (l[g] - h[g - 2])
                        bad = False
                        for j in range(g + 1, i + 1):
                            if l[j] <= px:
                                bad = True
                        if bad:
                            continue
                        sl = h[g - 2] - 0.1 * (l[g] - h[g - 2]) if slm == 0 else l[x]
                        sl -= buf * abs(sl)
                        tp = ph[i]
                        if not (tp == tp and tp - px >= px * 0 + (px - sl)):
                            tp = px + 3 * (px - sl)
                        out.append((e[i], 1, 2, px, e[i] + TE * tf, l[x], NAN, sl, tp, NAN, INF, NAN))
                        break


@rule("B067-1", tf=60, pv=5, sp=3, within=5, w=48, te=48, frac=0.5, slm_=0)
def b067_1(D, p):
    """1-hour chart; false break of the last swing low (5 candles each side) closed back within 5 candles, then a close above the last small swing high (3 candles) within 48; limit order at the middle of the gap the rise left, kept 48 candles; stop just below the gap; target = the last swing high (1:3 if that is closer than 1:1)."""

    def f(V):
        q = V.piv(p["pv"])
        s = V.piv(p["sp"])
        return V.loop(_grab, p["tf"], q[4], q[5], q[0], s[0], s[1], p["within"], p["w"], p["te"], p["frac"], p["slm_"], BUF)

    return dict(od=both(D, p, f))


@lists
def _tline(ph, phi, ph2, ph2i, down, out):
    """Value at each candle of the line through the last two swings, only if it slopes the wanted way."""
    for i in range(len(ph)):
        out[i] = NAN
        if ph2i[i] < 0 or (ph[i] >= ph2[i] if down else ph[i] <= ph2[i]):
            continue
        out[i] = ph[i] + (ph[i] - ph2[i]) / (phi[i] - ph2i[i]) * (i - phi[i])
    return np.array(out)


@rule("B088-1", tf=60, pv=5, tlm=1)
def b088_1(D, p):
    """1-hour chart; falling line through the last two lower swing highs (5 candles each side): a close above it is the entry; the rising line through the last two higher swing lows is the stop, moved up with the line candle by candle; no trade when there is no such line below price."""
    tf, pv = (p["tf"], p["pv"])

    def lines(V):
        q = V.piv(pv)
        return V.D.kept(
            ("tl2", tf, V.sg, pv), lambda: (_tline(q[0], q[1], q[2], q[3], True, np.empty(V.n)), _tline(q[4], q[5], q[6], q[7], False, np.empty(V.n)))
        )

    def f(V):
        dn, up = lines(V)
        ref = V.piv(pv)[1]
        L = (V.c > dn) & (lag(V.c) <= lag(dn)) & (up < V.c)
        return V.orders(L, up)

    a = lines(View(D, tf, 1))[1]
    b = -lines(View(D, tf, -1))[1]
    return dict(od=both(D, p, f), tf=tf, tl=a, ts=b)


@rule("B090-2", tf=1440, n=90, tlm=1, tr=0, dirn=1)
def b090_2(D, p):
    """Buy when a day closes above the highest price of the last 90 days; stop below that day's low, then moved under each finished day's low; buys only (no share news for Bitcoin)."""
    tf = p["tf"]
    B = D.b(tf)
    s = D.sma(tf, 20)

    def f(V):
        hi = lag(V.hi(p["n"]))
        L = (V.c > hi) & (lag(V.c) <= lag(hi)) & (np.arange(V.n) > p["n"])
        return V.orders(L, V.l - BUF * np.abs(V.l))

    return dict(od=both(D, p, f), tf=tf, tl=s if p["tr"] else B.l, ts=s if p["tr"] else B.h)


@lists
def _nybox(o, h, l, c, e, tf, NY, first, last, slm, buf, out):
    n = len(c)
    for d in range(len(NY)):
        a = NY[d] // tf
        z = a + first // tf
        end = min(n, (NY[d] + last) // tf)
        if z >= n:
            break
        if not c[z - 1] > o[a]:
            continue
        q = -1
        for b in range(a, z):
            if c[b] < o[b] and (q < 0 or h[b] > h[q]):
                q = b
        if q < 0:
            continue
        T, B = (h[q], l[q])
        brk = False
        for b in range(z, end):
            if c[b] < B:
                break
            if not brk:
                if c[b] > T:
                    brk = True
                continue
            if l[b] <= T and c[b] > o[b] and (c[b] > (T + B) / 2):
                s = l[b] if slm == 0 else min(l[b], B)
                out.append((e[b], 1, 0, NAN, 0, NAN, NAN, s - buf * abs(s), NAN, NAN, INF, NAN))
                break


@rule("B095-1", weeks=1, tf=1, first=5, last=90, slm_=0, rr1=2.0)
def b095_1(D, p):
    """9:30-9:35 New York on the 1-minute chart; rising 5 minutes: box the red candle with the highest high; a close above it, then a pull-back into the box and a green candle: buy; stop below that candle; target 1:2; first 90 minutes only."""
    return dict(
        od=both(D, p, lambda V: V.loop(_nybox, p["tf"], _new_york(D), max(p["first"] - p["first"] % p["tf"], p["tf"]), p["last"], p["slm_"], BUF))
    )


@rule("B101-1", tf=60, pv=5, q=0.618, slq=0.786, tpq=0.0, te=48, need=0)
def b101_1(D, p):
    """1-hour chart, swings of 5 candles each side; limit order at 0.618, stop at 0.786; target = the end of the move (the speaker gives none)."""
    return leg(D, p)


@rule("B104-2", tf=5, within=6, body=0.0, rr1=2.0)
def b104_2(D, p):
    """Line = the busiest price of the day before; 5-minute chart: price breaks it and closes back within 6 candles: trade in that direction, once a day and side; stop beyond the trap; target 1:2 (the speaker names the next low-volume node)."""

    def f(V):
        poc = dayprof(V, 0.7)[0]
        return V.loop(_lsweep, poc, ((V.e - 1) // 1440), np.ones(V.n, bool), p["within"], p["body"], 0, 0, BUF, np.full(V.n, INF))

    return dict(od=both(D, p, f))


@lists
def _nysweep(o, h, l, c, e, tf, NY, bias, w0, w1, xo, both, buf, out):
    n = len(c)
    nb = 1440 // tf
    for d in range(len(NY)):
        z = d * nb
        if z + nb > n + nb - 1:
            break
        A = 1e18
        L = 1e18
        for b in range(z, min(n, z + 360 // tf)):
            A = min(A, l[b])
        for b in range(z + 420 // tf, min(n, z + 660 // tf)):
            L = min(L, l[b])
        swA = swL = False
        for b in range(z + 660 // tf, min(n, (NY[d] + w1) // tf)):
            if l[b] < A:
                swA = True
            if l[b] < L:
                swL = True
            if e[b] <= NY[d] + w0:
                continue
            if bias[b] > 0 and c[b] > o[b] and (swA and c[b] > A or (swL and c[b] > L)):
                out.append((e[b], 1, 0, NAN, 0, NAN, NAN, l[b] - buf * abs(l[b]), NAN, NAN, NY[d] + xo, NAN))
                break


@rule("B105-1", tf=15, pv=3, w0=-150, w1=-90, xo=150, rr1=2.0)
def b105_1(D, p):
    """Bias = last broken 4-hour swing (3 candles each side); between 7 and 8 am New York price has taken the Asia (0-6 UTC) or London (7-11 UTC) low and a green 15-minute candle closes above it: buy; stop below that candle; target 1:2; out at noon New York."""

    def f(V):
        s = V.seen(V.struct(p["pv"], None, 240)[0], 240)
        return V.loop(_nysweep, p["tf"], _new_york(D), np.nan_to_num(s), p["w0"], p["w1"], p["xo"], 1, BUF)

    return dict(od=both(D, p, f))


@lists
def _pdbrk(o, h, l, c, e, tf, H, first, look, tol, wick, buf, out):
    n = len(c)
    day = -1
    s = 0
    t = 0
    for i in range(1, n):
        d = (e[i] - 1) // 1440
        if d != day:
            day = d
            s = 0
        if not H[i] == H[i]:
            continue
        x = e[i] - d * 1440
        if s == 0 and x <= first and (x % 15 == 0) and (c[i] > H[i]):
            s = 1
            t = i
            continue
        if s == 1:
            if c[i] < H[i] - 0.004 * abs(H[i]) or (i - t) * tf > look:
                s = 2
                continue
            if l[i] <= H[i] + tol * abs(H[i]) and c[i] >= H[i]:
                eng = c[i] > o[i] and c[i - 1] < o[i - 1] and (c[i] >= o[i - 1])
                r = h[i] - l[i]
                ham = r > 0 and min(o[i], c[i]) - l[i] >= wick * r
                if eng or ham:
                    s = 2
                    q = min(l[i], l[i - 1]) if eng else l[i]
                    out.append((e[i], 1, 0, NAN, 0, NAN, NAN, q - buf * abs(q), NAN, NAN, INF, NAN))


@rule("B106-1", tf=5, first=150, look=720, tol=0.001, wick=0.6, rr1=2.0, f1=0.5, bea=1, rr2=3.0)
def b106_1(D, p):
    """Bitcoin's day starts at 5:30 am India: a 15-minute close beyond yesterday's high in its first 2.5 hours, then a 5-minute hammer or engulfing candle at that line; stop below the candle (the red one of an engulfing); half out at 1:2, stop to entry, rest at 1:3."""
    return dict(od=both(D, p, lambda V: V.loop(_pdbrk, p["tf"], prevday(V)[0], p["first"], p["look"], p["tol"], p["wick"], BUF)))


@rule("B119-1", tf=5, per=1440, tol=0.0005, wick=0.5, rr1=2.0)
def b119_1(D, p):
    """Yesterday's high and low (day from 5:30 am India) on the 5-minute chart; a pin bar (wick half its length) or engulfing candle that touches the level and closes on the right side of it; stop behind it; target 1:2 (entry, stop and target are not given)."""
    off = 5 * 1440 if p["per"] == 10080 else 0

    def f(V):
        lo = prevday(V, 1, p["per"], off)[1]
        L = (V.l <= lo + p["tol"] * np.abs(lo)) & (V.c > lo) & (V.c > V.o) & (V.pin(p["wick"]) | V.engulfing())
        return V.orders(L, np.minimum(V.l, lag(V.l)) - BUF * np.abs(V.l))

    return dict(od=both(D, p, f))


@rule("B171-2", tf=15, vr=2.0, x=0.1, body=0.3, sw=1, rr1=2.0)
def b171_2(D, p):
    """One 15-minute candle with twice the normal volume and sellers ahead by 10% of it (Binance), but a body below 30% of its range: buy at its close; stop below it; target 1:2 (not given)."""

    def f(V):
        d, v = fl(V)
        a = V.D.kept(("av", V.tf), lambda: sma(np.nan_to_num(v), 50))
        r = V.h - V.l
        L = (v >= p["vr"] * lag(a)) & (d <= -p["x"] * v) & (np.abs(V.c - V.o) <= p["body"] * r)
        return V.orders(L, V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


@rule("B171-3", tf=15, tn=12, mv=2.0, vr=0.6, x=0.05, sw=6, rr1=2.0)
def b171_3(D, p):
    """A fall of at least 2 ATR over 12 candles, then two 15-minute candles with volume below 60% of normal and nearly balanced delta (Binance): buy; stop below the last 6 candles; target 1:2 (not given)."""

    def f(V):
        d, v = fl(V)
        a = V.D.kept(("av", V.tf), lambda: sma(np.nan_to_num(v), 50))
        q = (v < p["vr"] * lag(a)) & (np.abs(d) <= p["x"] * v)
        L = q & lag(q, 1, False).astype(bool) & ~lag(q, 2, False).astype(bool) & (lag(V.c, p["tn"]) - V.c >= p["mv"] * V.atr())
        return V.orders(L, V.lo(p["sw"]) - BUF * np.abs(V.c))

    return dict(od=both(D, p, f))


# -- the ladder --------------------------------------------------------------------------------------------------------------------------------


@rule("A010-2", tf=240, n=10, m=3.0, step=0.01, small=0.1, tp=0.10, re=1)
def a010_2(D, p):
    """Supertrend 10 / 3 on 4 hours with the whole account; at every further 1% in favour an opposite trade of a tenth of the size, closed 1% back and
    opened again; everything closed at 10% or when the Supertrend turns; both on the same Bitcoin perpetual (the video uses two pairs)."""
    return dict(ladder=D.st(p["tf"], p["n"], p["m"])[1])  # no orders: Pass.found looks at the direction itself


def follow_ladder(tape, p, i0, sd, x, d, base):
    """The position opened at minute i0 with its small opposite trades, minute by minute."""
    o, h, l, c, first, n = tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first
    raw, tf, small, tp = x["raw"], p["tf"], p["small"], p["tp"]
    ep, goal, i = raw * (1 + sd * SLIP), raw * (1 + sd * tp), i0 - first
    steps = [(a, a * (1 - sd * p["step"])) for a in (raw * (1 + sd * q * p["step"]) for q in range(1, round(tp / p["step"])))]
    on, got, fees, paid, m, why, px = [False] * len(steps), 0.0, TAKER, 0.0, i, 5, NAN
    while m < n:
        if m > i:
            if (m + first) % B.EIGHT == 0:
                paid += (sd - sd * small * sum(on)) * tape.funding(m + first - 1, m + first)
            if (m + first - base) % tf == 0:
                b = (m + first - base) // tf - 1
                if b < len(d) and d[b] == -sd:
                    px, why = o[m] * (1 - sd * SLIP), 3
                    break
        fav, adv = (h[m], l[m]) if sd > 0 else (l[m], h[m])
        for q, (a, b) in enumerate(steps):
            if on[q]:
                if sd * (b - adv) > 0:
                    got += small * sd * (a - b) / a
                    fees += small * TAKER * b / a
                    on[q] = False
            elif m > i and sd * (fav - a) > 0:
                fees += small * MAKER
                on[q] = True
        if sd * (fav - goal) >= 0:
            px, why = goal, 2
            break
        m += 1
    if why == 5:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    got += sd * (px / ep - 1)
    fees += TAKER * px / ep
    for q, (a, _) in enumerate(steps):
        if on[q]:
            y = px if why == 2 else px * (1 + sd * 2 * SLIP)
            got += small * sd * (a - y) / a
            fees += small * TAKER * y / a
    return {
        "j": m + first,
        "why": why,
        "part": False,
        "entry": ep,
        "gain": got,
        "net": got - fees - paid,
        "stop": NAN,
        "target": goal,
        "unit": 0.01 * raw,
    }


# -- the trades --------------------------------------------------------------------------------------------------------------------------------

LATE_S = 1800
VERSIONS = tuple(B.Version(f"BYT-{s}-V000", s, "V000", RULES[s][1]) for s in NAMES)
BY_ID = {v.id: v for v in VERSIONS}


def opened(p, side, typ, raw, od):
    """btc_youtube's; none either when the target is closer than `minrr` stops."""
    x = B.opened(p, side, typ, raw, od)
    if x and p.get("minrr") and x["risk"] == x["risk"] and side * (x["t1"] - raw) < p["minrr"] * x["risk"]:
        return None
    return x


def follow(tape, p, i0, sd, x, exits):
    """btc_youtube's for these rules; the two that trail in a way of their own are followed here."""
    if p.get("tlm") != 2 and p.get("trf", 1.0) == 1.0:
        return B.follow(tape, p, i0, sd, x, exits)
    o, h, l, c, first, n = tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first
    raw, risk, t1, typ = x["raw"], x["risk"], x["t1"], x["typ"]
    tf, base, line = exits.get("tf"), exits["base"], exits.get("tl" if sd > 0 else "ts") if p.get("tlm") else None
    f1, trk, trf = p.get("f1", 1.0), p.get("trk", NAN), p.get("trf", 1.0)
    ep, stop = raw * (1 + sd * (SLIP if typ == 0 else STOP_SLIP if typ == 1 else 0.0)), raw - sd * risk
    m = i = i0 - first
    left, got, fees, best, hit, moved, why = 1.0, 0.0, 0.0, raw, False, False, 5
    while m < n:
        if m > i and hit and line is not None and (m + first - base) % tf == 0:
            b = (m + first - base) // tf - 1
            if 0 <= b < len(line) and sd * (line[b] - stop) > 0:
                stop, moved = line[b], True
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
                if p.get("bea") and sd * (raw - stop) > 0:
                    stop, moved = raw, True
            if sd * (fav - best) > 0:
                best = fav
            if trk == trk and sd * (best - raw) >= trf * risk and sd * (best - sd * trk * risk - stop) > 0:
                stop, moved = best - sd * trk * risk, True
        m += 1
    if why == 5:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    got += left * sd * (px / ep - 1)
    fees += left * TAKER * px / ep + (MAKER if typ == 2 else TAKER)
    return {
        "j": m + first,
        "why": why,
        "part": hit and left > 0,
        "entry": ep,
        "gain": got,
        "net": got - fees - sd * tape.funding(i0, m + first),
        "stop": stop,
        "target": NAN if hit else t1,
        "unit": risk,
    }


class Pass(B.Pass):
    """btc_youtube's market, and its way through an account's trades, for these rules."""

    def signals(self, v):
        r = super().signals(v)
        r["base"] += r.get("off", 0)  # a weekly chart begins on Monday
        return r

    def _follow(self, v, i0, sd, x, sig):
        tape = self.tape(i0)
        return follow_ladder(tape, v.p, i0, sd, x, sig["ladder"], sig["base"]) if "ladder" in sig else follow(tape, v.p, i0, sd, x, sig)

    def found(self, v, sig, free, losses, days):
        """The trades from minute `free` on, one after another: (minute, side, what was ordered)."""
        p, tape = v.p, self.tape(free - B.WAIT)
        if "ladder" in sig:
            d, tf, base = sig["ladder"], p["tf"], sig["base"]
            i = max(-(-(free - base) // tf) - 1, 1)
            while i < len(d) and base + (i + 1) * tf < self.now:
                m0, sd = base + (i + 1) * tf, int(d[i])
                if sd == 0 or not (p["re"] or d[i] != d[i - 1]):
                    i += 1
                    continue
                x = {"raw": tape.o[m0 - tape.first]}
                yield m0, sd, x
                r = follow_ladder(tape, p, m0, sd, x, d, base)
                if r["why"] == 5:
                    return
                i = max(i + 1, -(-(r["j"] + (r["why"] != 3) - base) // tf) - 1)
            return
        od = sig["od"]
        od = od[np.where(od[:, 2] == 0, od[:, 0], od[:, 4]) >= free].tolist()
        fills = sorted((f[0], k, f[1]) for k, f in ((k, tape.fill(x)) for k, x in enumerate(od)) if f is not None and f[0] >= free)
        for i0, k, raw in fills:
            if i0 < free or (p.get("dmax") and days.count(i0 // DAY) >= p["dmax"]):
                continue
            x = opened(p, int(od[k][1]), int(od[k][2]), raw, od[k])
            if x is None:
                continue
            days.append(i0 // DAY)
            yield i0, int(od[k][1]), x
            r = follow(tape, p, i0, int(od[k][1]), x, sig)
            if r["why"] == 5:
                return
            free = r["j"] if r["why"] in (3, 4) else r["j"] + 1


def widened(desk: B.Pass, weeks) -> dict:
    """The short frames of a btc_youtube pass and those of these rules that it has not, cut out of its longest."""
    shorts = dict(desk.shorts)
    whole = min(shorts.values(), key=lambda D: D.base)
    for w in sorted(set(weeks) - set(shorts)):
        base = B.LONG + (desk.now - B.LONG) // WEEK * WEEK - w * WEEK
        if base < whole.base:
            raise ValueError("no frame of the desk reaches that far back")
        shorts[w] = B.Frame(base, 1, tuple(getattr(whole, x)[base - whole.base :] for x in "ohlcv"), desk.long, desk.long.flow5)
    return shorts


def open_pass(feeds, fund, folder, start_t, note=None) -> Pass | None:
    desk = B.open_pass(feeds, fund, folder, start_t, note)
    return desk and Pass(desk.long, widened(desk, {w for _, _, w in RULES.values()}), desk.minutes, fund, start_t // 60)
