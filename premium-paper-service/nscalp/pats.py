"""Chart patterns, levels and market reads for the strategies whose video leaves something open (25 Dec 2026): one fixed meaning each, so that the
same gap is always filled the same way. Everything is causal: a function asked about candle i (or minute m) looks at nothing after it.

Candles come as a Hist: the last days' tf-minute candles and today's in one row, so index i - 1 is always the candle before.
    H = hist(D, 5)            5-minute candles of the last 5 sessions and today
    for i in H.today(): ...   today's finished candles; H.m[i] = the minute at whose end candle i is known (the intent's m)
"""
from __future__ import annotations

import math
from bisect import bisect_right

import numpy as np

from nscalp import eng as E

M, NAN = E.M, float("nan")


# ------------------------------------------------------------------------------------------------------ candles over days
class Hist:
    """o h l c: candles of earlier sessions, then today's; off: where today starts; m: minute today's candle is known at (-1 for earlier days);
    t0: the candle's first minute today (-1 earlier); day: sessions back (0 today)"""

    def __init__(self, D, tf, nd):
        B = D.IX.bars_all(tf); a, i0 = D.ix, max(D.ix - nd, 0); parts = {k: [] for k in "ohlc"}; day = []
        for i in range(i0, a):
            ok = np.isfinite(B["c"][i])
            for k in "ohlc": parts[k].append(B[k][i][ok])
            day += [a - i] * int(ok.sum())
        self.off = len(day); T = D.bars(tf); self.n, self.tf, self.D = T.n, tf, D
        for k in "ohlc": setattr(self, k, np.concatenate(parts[k] + [getattr(T, k)]))
        self.day = np.array(day + [0] * T.n); self.m = np.concatenate([np.full(self.off, -1), T.e]).astype(int); self.t0 = np.concatenate([np.full(self.off, -1), T.a]).astype(int)
        self._c = {}

    def today(self, t0="09:15", t1="15:14"):
        """indices of today's finished candles that end within t0 .. t1"""
        a, b = M(t0), M(t1); return [i for i in range(self.off, self.off + self.n) if a <= self.m[i] <= b and np.isfinite(self.c[i])]

    def ind(self, name, *args):
        """an indicator on these candles (the same values as D.ind): ema sma wma rsi atr st macd bb adx stoch ... over the full history"""
        k = (name,) + args
        if k not in self._c:
            D = self.D; r = D.IX.series(name, self.tf, *args); B = D.IX.bars_all(self.tf); i0 = max(D.ix - int(self.day.max() if len(self.day) else 0), 0)
            def row(z):
                old = [z[i][np.isfinite(B["c"][i])] for i in range(i0, D.ix)]; return np.concatenate(old + [D._mask_b(z[D.ix].copy(), B["e"])])
            self._c[k] = tuple(row(z) for z in r) if isinstance(r, tuple) else row(r)
        return self._c[k]

    def atr(self, i, n=14):
        """average candle range of the n candles up to i (true range)"""
        k = ("tr", n)
        if k not in self._c:
            with np.errstate(invalid="ignore"):
                r = self.h - self.l; pc = np.concatenate([[np.nan], self.c[:-1]]); r = np.fmax(r, np.fmax(abs(self.h - pc), abs(self.l - pc)))
            ok = np.isfinite(r); a, b = np.concatenate([[0], np.cumsum(np.where(ok, r, 0))]), np.concatenate([[0], np.cumsum(ok)]); j = np.arange(1, len(r) + 1); q = np.maximum(j - n, 0)
            cnt = b[j] - b[q]; self._c[k] = np.where(cnt > 0, (a[j] - a[q]) / np.maximum(cnt, 1), np.nan)
        return float(self._c[k][i]) if i >= 0 else NAN


def hist(D, tf, nd=5):
    """tf-minute candles of the last nd sessions and today (D: the day, or D.bn for Bank Nifty, D.vx for India VIX)"""
    k = ("hist", tf, nd)
    if k not in D._oc: D._oc[k] = Hist(D, tf, nd)
    return D._oc[k]


def opt_chart(D, s, K, e=0, tf=5, nd=1):
    """the same for an option's own premium chart (its last nd sessions and today); has v (volume) too. None if it was not recorded"""
    k = ("ochart", s, K, e, tf, nd)
    if k not in D._oc:
        from nscalp.kit import opt_bars
        o = D.opt(s, K, e); H = None
        if o is not None:
            H = Hist.__new__(Hist); parts = {x: [] for x in "ohlcv"}; day = []
            for q in range(nd, 0, -1):
                p = D.opt_prev(s, K, e, q)
                if p is None: continue
                b = opt_bars(p, tf); ok = np.isfinite(b["c"])
                for x in "ohlcv": parts[x].append(b[x][ok])
                day += [q] * int(ok.sum())
            T = opt_bars(o, tf); H.off, H.n, H.tf, H.D, H._c = len(day), T["n"], tf, D, {}
            for x in "ohlcv": setattr(H, x, np.concatenate(parts[x] + [T[x]]))
            H.day = np.array(day + [0] * T["n"]); H.m = np.concatenate([np.full(H.off, -1), T["e"]]).astype(int); H.t0 = np.concatenate([np.full(H.off, -1), np.arange(T["n"]) * tf]).astype(int)
            fns = {"ema": E.ema, "sma": E.sma, "wma": E.wma, "rsi": E.rsi}
            def ind(name, *a, H=H):
                q = (name,) + a
                if q not in H._c:
                    H._c[q] = (fns[name](H.c, *a) if name in fns else E.atr(H.h, H.l, H.c, *a) if name == "atr" else E.supertrend(H.h, H.l, H.c, *a) if name == "st"
                               else E.macd(H.c, *a) if name == "macd" else E.bollinger(H.c, *a) if name == "bb" else E.adx(H.h, H.l, H.c, *a) if name == "adx"
                               else E.stoch(H.h, H.l, H.c, *a) if name == "stoch" else opt_vwap_bars(H) if name == "vwap" else _no(name))
                return H._c[q]
            H.ind = ind
        D._oc[k] = H
    return D._oc[k]


def _no(name): raise KeyError(name)


def opt_vwap_bars(H):
    """volume-weighted average price of each day at each candle of an option chart"""
    tp = (H.h + H.l + H.c) / 3; v = np.nan_to_num(H.v); tp0 = np.nan_to_num(tp); out = np.full(len(tp), np.nan)
    for d in np.unique(H.day):
        w = H.day == d; a, b = np.cumsum(tp0[w] * v[w]), np.cumsum(v[w]); out[w] = np.where(b > 0, a / np.maximum(b, 1e-9), np.nan)
    out[~np.isfinite(H.c)] = np.nan; return out


# ------------------------------------------------------------------------------------------------------ single candles
def green(H, i): return H.c[i] > H.o[i]
def red(H, i): return H.c[i] < H.o[i]
def rng(H, i): return float(H.h[i] - H.l[i])
def body(H, i): return float(abs(H.c[i] - H.o[i]))


def color(H, i): return 1 if H.c[i] > H.o[i] else -1 if H.c[i] < H.o[i] else 0


def strong(H, i, share=.6, k=1.0):
    """+1 / -1: a big candle (body at least `share` of its range, range at least k x the average of the 14 before), else 0"""
    r = rng(H, i); a = H.atr(i - 1) if i > 1 else NAN
    return color(H, i) if r > 0 and body(H, i) >= share * r and (a != a or r >= k * a) else 0


def pin(H, i, wick=2.0):
    """+1 hammer (lower wick at least `wick` x the body and twice the upper one), -1 shooting star, else 0"""
    r, b = rng(H, i), max(body(H, i), .05 * rng(H, i)); lo, up = min(H.o[i], H.c[i]) - H.l[i], H.h[i] - max(H.o[i], H.c[i])
    if not r > 0: return 0
    return 1 if lo >= wick * b and lo >= 2 * up else -1 if up >= wick * b and up >= 2 * lo else 0


def engulf(H, i):
    """+1 / -1: the candle's body covers the opposite-coloured body before it"""
    if i < 1 or not color(H, i) or color(H, i) != -color(H, i - 1): return 0
    a, b = min(H.o[i], H.c[i]), max(H.o[i], H.c[i]); p, q = min(H.o[i - 1], H.c[i - 1]), max(H.o[i - 1], H.c[i - 1])
    return color(H, i) if a <= p + .02 * (q - p) and b >= q - .02 * (q - p) and b - a > q - p else 0


def doji(H, i, share=.15): return rng(H, i) > 0 and body(H, i) <= share * rng(H, i)


def inside(H, i): return i > 0 and H.h[i] <= H.h[i - 1] and H.l[i] >= H.l[i - 1]


def star(H, i):
    """+1 morning star, -1 evening star at its third candle"""
    if i < 2 or not color(H, i) or color(H, i - 2) != -color(H, i) or body(H, i - 1) > .4 * body(H, i - 2): return 0
    mid = (H.o[i - 2] + H.c[i - 2]) / 2; s = color(H, i); return s if s * (H.c[i] - mid) > 0 and body(H, i) >= .5 * body(H, i - 2) else 0


def reversal(H, i):
    """+1 / -1: any reversal candle (pin bar, engulfing, morning / evening star), else 0"""
    return pin(H, i) or engulf(H, i) or star(H, i)


def rejection(H, i, level, s, tol=0.0):
    """candle i reached the level (or came within tol points) and closed back on side s of it, in that direction or with a wick there"""
    if s > 0: return H.l[i] <= level + tol and H.c[i] > level and (H.c[i] > H.o[i] or pin(H, i) > 0)
    return H.h[i] >= level - tol and H.c[i] < level and (H.c[i] < H.o[i] or pin(H, i) < 0)


# ------------------------------------------------------------------------------------------------------ swings, trend, structure
def swings(H, k=2):
    """confirmed turning points: list of (i, price, +1 high / -1 low, known), known = i + k: usable from candle `known` on. A high is above the
    k candles on each side (a tie counts for the earlier one)."""
    key = ("sw", k)
    if key not in H._c:
        out = []; h, l = H.h, H.l
        for i in range(k, len(h) - k):
            if not (np.isfinite(h[i - k:i + k + 1]).all()): continue
            if h[i] > h[i - k:i].max() and h[i] >= h[i + 1:i + k + 1].max(): out.append((i, float(h[i]), 1, i + k))
            if l[i] < l[i - k:i].min() and l[i] <= l[i + 1:i + k + 1].min(): out.append((i, float(l[i]), -1, i + k))
        H._c[key] = out
    return H._c[key]


def last_swings(H, i, side, n=2, k=2, today=False):
    """the last n confirmed swing highs (side 1) or lows (side -1) known at candle i, newest first: [(index, price)]"""
    key = ("sws", k, side)
    if key not in H._c:
        L = [(a, p, known) for a, p, q, known in swings(H, k) if q == side]; H._c[key] = ([x[2] for x in L], [(x[0], x[1]) for x in L])
    known, L = H._c[key]; j = bisect_right(known, i); out = L[max(j - n, 0):j][::-1]
    return [x for x in out if x[0] >= H.off] if today else out


def structure(H, i, k=2):
    """+1: the last two swing highs and lows both rise; -1: both fall; else 0"""
    a, b = last_swings(H, i, 1, 2, k), last_swings(H, i, -1, 2, k)
    if len(a) < 2 or len(b) < 2: return 0
    u, d = a[0][1] - a[1][1], b[0][1] - b[1][1]; return 1 if u > 0 and d > 0 else -1 if u < 0 and d < 0 else 0


def bos(H, i, s, k=2):
    """candle i is the first to close beyond the last confirmed swing high (s 1) / low (s -1): that level, or None"""
    L = last_swings(H, i - 1, s, 1, k)
    if not L: return None
    lv = L[0][1]; return lv if s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0 else None


def trend(D, m, tf=15, n=20):
    """the market's direction at the end of minute m: +1 if the last finished tf-minute candle closed above its average (EMA n) and that average
    rises, -1 the other way round, else 0"""
    H = hist(D, tf, 6); i = at(H, m); e = H.ind("ema", n)
    if i < 1 or not np.isfinite(e[i]): return 0
    return 1 if H.c[i] > e[i] > e[i - 1] else -1 if H.c[i] < e[i] < e[i - 1] else 0


def view(D, m):
    """the trader's "view" when none is given: NIFTY against its 15-minute EMA 20 and yesterday's close; if they disagree, the EMA alone"""
    H = hist(D, 15, 6); i = at(H, m); e = H.ind("ema", 20); a = np.sign(H.c[i] - e[i]) if i >= 0 and np.isfinite(e[i]) else 0; b = np.sign(D.Cf[m] - D.PC)
    return int(a or b)


def day_view(D, n=20):
    """direction for trades held for days, from yesterday's close: above / below its EMA n of daily closes"""
    c = E.daily_all()[max(D.ix - 200, 0): D.ix, 3]
    if len(c) < n: return 0
    e = E.ema(c, n); return 1 if c[-1] > e[-1] else -1


def at(H, m):
    """index of the last candle known at the end of minute m (it may be yesterday's last)"""
    j = int(np.searchsorted(H.m[H.off:], m, side="right")) - 1; return H.off + j


# ------------------------------------------------------------------------------------------------------ levels
def day_levels(D):
    """yesterday's high, low, close and today's open: {name: price}"""
    return {k: v for k, v in (("PDH", D.PH), ("PDL", D.PL), ("PDC", D.PC), ("open", D.open)) if np.isfinite(v)}


def first_range(D, n=15):
    """NIFTY's high and low of the first n minutes (use it after minute n - 1)"""
    h, l = D.H[:n], D.L[:n]; return (float(np.nanmax(h)), float(np.nanmin(l))) if np.isfinite(h).any() else (NAN, NAN)


def sr(D, m, tf=15, nd=4, k=3, tol=.0006, rounds=True, own=True):
    """"support and resistance" as the traders draw them: yesterday's high / low / close, the confirmed swing highs and lows of the last nd days
    on tf-minute candles, and the round hundreds around the price; levels closer together than tol are one. Sorted, known at minute m.
    own: today's own open and first 15 minutes too (once they are over)."""
    H = hist(D, tf, nd); i = at(H, m); L = [p for a, p, s, known in swings(H, k) if known <= i]; L += [v for n, v in day_levels(D).items() if n != "open" or own]
    if own and m >= 14: L += [x for x in first_range(D, 15) if x == x]
    if rounds: b = round(D.Cf[m] / 100) * 100; L += [b - 200, b - 100, b, b + 100, b + 200]
    L = sorted(x for x in L if x == x); out = []
    for x in L:
        if out and x - out[-1][-1] <= tol * x: out[-1].append(x)
        else: out.append([x])
    return [float(np.mean(g)) for g in out]


def around(levels, px, gap=0.0):
    """(the nearest level above px, the nearest below), each at least gap points away; NaN if there is none"""
    up = [x for x in levels if x > px + gap]; dn = [x for x in levels if x < px - gap]; return (min(up) if up else NAN), (max(dn) if dn else NAN)


def week_ohlc(D, k=1):
    """(open, high, low, close) of the k-th calendar week before this one; NaN if unknown"""
    from datetime import date
    y = lambda d: date.fromisoformat(d).isocalendar()[:2]; dd = E.daily_all(); keys = []
    for i in range(D.ix - 1, max(D.ix - 5 * (k + 3), -1), -1):
        if y(D.IX.dates[i]) != y(D.d): keys.append((y(D.IX.dates[i]), i))
    ws = list(dict.fromkeys(q for q, _ in keys))
    if len(ws) < k: return (NAN,) * 4
    ix = sorted(i for q, i in keys if q == ws[k - 1]); return float(dd[ix[0], 0]), float(np.nanmax(dd[ix, 1])), float(np.nanmin(dd[ix, 2])), float(dd[ix[-1], 3])


def month_ohlc(D, k=1):
    """the same for the k-th calendar month before this one"""
    dd = E.daily_all(); ms = list(dict.fromkeys(D.IX.dates[i][:7] for i in range(D.ix - 1, max(D.ix - 24 * (k + 1), -1), -1) if D.IX.dates[i][:7] != D.d[:7]))
    if len(ms) < k: return (NAN,) * 4
    ix = [i for i in range(max(D.ix - 24 * (k + 2), 0), D.ix) if D.IX.dates[i][:7] == ms[k - 1]]
    return float(dd[ix[0], 0]), float(np.nanmax(dd[ix, 1])), float(np.nanmin(dd[ix, 2])), float(dd[ix[-1], 3])


# ------------------------------------------------------------------------------------------------------ zones
def _alive(H, key, make, i, look, fresh):
    """zones made once for the whole Hist: (low, high, index they are known at, index they were lost at), then only what candle i could see"""
    if key not in H._c: H._c[key] = make()
    return [(lo, hi, q) for lo, hi, q, dead in H._c[key] if i - look <= q <= i and (not fresh or dead > i)][::-1]


def _dead(x, q, lost):
    f = np.flatnonzero(lost(x[q + 1:])); return q + 1 + int(f[0]) if len(f) else 10 ** 9


def gaps(H, i, s, look=60, fresh=True):
    """fair value gaps on side s (1: below the price, to buy from; -1: above) known at candle i, newest first: [(low, high, index of the third
    candle)]. A gap: the third candle's low is above the first one's high. fresh: not yet filled through its far edge by candle i."""
    def make():
        out = []; h, l = H.h, H.l
        with np.errstate(invalid="ignore"):
            for q in np.flatnonzero(l[2:] > h[:-2] if s > 0 else l[:-2] > h[2:]) + 2:
                q = int(q); lo, hi = (float(h[q - 2]), float(l[q])) if s > 0 else (float(h[q]), float(l[q - 2]))
                out.append((lo, hi, q, _dead(l, q, lambda z: z <= lo) if s > 0 else _dead(h, q, lambda z: z >= hi)))
        return out
    return _alive(H, ("gaps", s), make, i, look, fresh)


def zones(H, i, s, look=150, base=4, k=1.5, fresh=True):
    """demand (s 1) / supply (s -1) zones known at candle i, newest first: [(low, high, index of the leaving candle)]. A zone: 1 to `base` small
    candles (range under the average), left by a strong candle (range at least k x the average, body 60%) in direction s. Its borders are the
    base's own low and high. fresh: the price has not closed through it since."""
    def make():
        out = []
        for q in range(16, len(H.c)):
            w = H.atr(q - 1)
            if not np.isfinite(H.c[q]) or not w == w or strong(H, q, .6, k) != s: continue
            j = q - 1
            while j > max(q - 1 - base, 0) and rng(H, j) < w: j -= 1
            if j == q - 1: j = q - 2                                          # no base: the candle before the move
            lo, hi = float(np.nanmin(H.l[j + 1:q])), float(np.nanmax(H.h[j + 1:q]))
            with np.errstate(invalid="ignore"): out.append((lo, hi, q, _dead(H.c, q, (lambda z: z < lo) if s > 0 else (lambda z: z > hi))))
        return out
    return _alive(H, ("zones", s, base, k), make, i, look, fresh)


def order_block(H, i, s, look=40, k=2):
    """the last opposite candle before the move that broke the structure in direction s, newest first: [(low, high, index of the break)]; still
    unbroken at candle i"""
    def make():
        out = []
        for q in range(3, len(H.c)):
            if not np.isfinite(H.c[q]) or bos(H, q, s, k) is None: continue
            j = next((x for x in range(q - 1, max(q - 12, 0), -1) if color(H, x) == -s), None)
            if j is None: continue
            lo, hi = float(H.l[j]), float(H.h[j])
            with np.errstate(invalid="ignore"): out.append((lo, hi, q, _dead(H.c, q, (lambda z: z < lo) if s > 0 else (lambda z: z > hi))))
        return out
    return _alive(H, ("ob", s, k), make, i, look, True)


def sweep(H, i, s, k=2, today=False, level=None):
    """a liquidity sweep: candle i trades beyond the last confirmed swing low (s 1: stops taken below) and closes back above it (s -1: mirror).
    -> the swept level or None. level: sweep of this price instead."""
    if level is None:
        L = last_swings(H, i - 1, -s, 1, k, today); level = L[0][1] if L else NAN
    if level != level: return None
    return level if (s > 0 and H.l[i] < level < H.c[i]) or (s < 0 and H.h[i] > level > H.c[i]) else None


def leg(H, i, k=3):
    """the last completed swing leg known at candle i -> (start price, end price, s, index of its end), s = +1 up; None if there is none"""
    L = [x for x in swings(H, k) if x[3] <= i]
    if len(L) < 2: return None
    b = L[-1]; a = next((x for x in reversed(L[:-1]) if x[2] == -b[2]), None)
    return None if a is None else (a[1], b[1], b[2], b[0])


def fib(a, b, x):
    """the price that gives back the share x of the move from a to b (x .618: the 61.8% pullback)"""
    return b - x * (b - a)


# ------------------------------------------------------------------------------------------------------ lines and shapes
def trendline(H, i, side, k=3, rise=None):
    """the line through the last two confirmed swing highs (side 1) or lows (side -1), read at candle i -> (price, slope per candle) or None.
    rise False: only a falling line, True: only a rising one"""
    L = last_swings(H, i, side, 2, k)
    if len(L) < 2: return None
    (x2, y2), (x1, y1) = L; g = (y2 - y1) / (x2 - x1)
    if rise is not None and (g > 0) != rise: return None
    return y2 + g * (i - x2), g


def line_break(H, i, s, k=3):
    """candle i closes through the falling line of the swing highs (s 1) / the rising line of the swing lows (s -1), the candle before had not"""
    a, b = trendline(H, i, s, k, rise=s < 0), trendline(H, i - 1, s, k, rise=s < 0)
    return a is not None and b is not None and s * (H.c[i] - a[0]) > 0 and s * (H.c[i - 1] - b[0]) <= 0


def box(H, i, n=6, k=2.5, pct=None):
    """a sideways range: (high, low) of the n candles before i when it is no wider than k x the average candle (or pct % of the price), else None"""
    if i - n < 1: return None
    hi, lo = float(np.nanmax(H.h[i - n:i])), float(np.nanmin(H.l[i - n:i])); w = H.atr(i - n) if i - n > 5 else H.atr(i - 1)
    return (hi, lo) if (hi - lo <= pct / 100 * hi if pct else hi - lo <= k * w) else None


def double(H, i, s, k=2, tol=.0008, look=60):
    """double bottom (s 1) / double top (s -1) completed at candle i: two confirmed turning points within tol of each other and a close beyond the
    highest point between them -> (neckline, extreme) or None"""
    L = [x for x in last_swings(H, i, -s, 2, k) if i - x[0] <= look]
    if len(L) < 2 or abs(L[0][1] - L[1][1]) > tol * L[0][1]: return None
    a, b = L[1][0], L[0][0]; neck = float(np.nanmax(H.h[a:b + 1]) if s > 0 else np.nanmin(H.l[a:b + 1])); ext = min(L[0][1], L[1][1]) if s > 0 else max(L[0][1], L[1][1])
    return (neck, ext) if s * (H.c[i] - neck) > 0 and s * (H.c[i - 1] - neck) <= 0 and s * (np.nanmax(H.c[b:i]) - neck if s > 0 else np.nanmin(H.c[b:i]) - neck) <= 0 else None


def shoulders(H, i, s, k=2, look=90):
    """head and shoulders top (s -1) / inverse (s 1) completed at candle i: three turning points, the middle one the farthest, a close through the
    line of the two points between them -> (neckline, right shoulder) or None"""
    L = [x for x in last_swings(H, i, -s, 3, k) if i - x[0] <= look]
    if len(L) < 3: return None
    (c, pc), (b, pb), (a, pa) = L
    if not (-s * (pb - pa) > 0 and -s * (pb - pc) > 0) or abs(pa - pc) > .5 * abs(pb - (pa + pc) / 2): return None
    f = (lambda x, y: float(np.nanmax(H.h[x:y + 1]))) if s > 0 else (lambda x, y: float(np.nanmin(H.l[x:y + 1]))); n1, n2 = f(a, b), f(b, c); neck = max(n1, n2) if s < 0 else min(n1, n2)
    return (neck, pc) if s * (H.c[i] - neck) > 0 and s * (H.c[i - 1] - neck) <= 0 else None


def squeeze_lines(H, i, k=2):
    """a triangle or wedge: the lines of the last swing highs and lows closing in on each other -> (upper, lower) at candle i or None"""
    a, b = trendline(H, i, 1, k), trendline(H, i, -1, k)
    if a is None or b is None or not a[0] > b[0] or a[1] >= b[1]: return None
    return a[0], b[0]


def divergence(H, i, osc, s, k=2, look=40):
    """regular divergence known at candle i: the price made a lower low and the indicator a higher low (s 1), or a higher high and a lower high
    (s -1), at the last two confirmed turning points"""
    L = [x for x in last_swings(H, i, -s, 2, k) if i - x[0] <= look]
    if len(L) < 2: return False
    (b, pb), (a, pa) = L; return s * (pb - pa) < 0 and s * (osc[b] - osc[a]) > 0


def pullback(H, i, line, s, tol=.0004):
    """candle i touched a line from the trend's side (its low came within tol of a rising average, or went through it) and closed back on side s of
    it, in direction s"""
    v = line[i]
    if not np.isfinite(v): return False
    return (H.l[i] <= v * (1 + tol) and H.c[i] > v and H.c[i] > H.o[i]) if s > 0 else (H.h[i] >= v * (1 - tol) and H.c[i] < v and H.c[i] < H.o[i])


def cross(a, b, i):
    """+1 / -1: a crosses above / below b at candle i"""
    if not (np.isfinite(a[i]) and np.isfinite(b[i]) and np.isfinite(a[i - 1]) and np.isfinite(b[i - 1])): return 0
    return 1 if a[i] > b[i] and a[i - 1] <= b[i - 1] else -1 if a[i] < b[i] and a[i - 1] >= b[i - 1] else 0


# ------------------------------------------------------------------------------------------------------ what happens at a level today
def break_at(H, level, s, idx, buf=0.0):
    """the first candle of idx that closes beyond the level in direction s (the one before had not) -> index or None"""
    for i in idx:
        if s * (H.c[i] - level) > buf and s * (H.c[i - 1] - level) <= buf: return i
    return None


def retest_at(H, level, s, i0, last=24, tol=.0005):
    """after the break at candle i0: the first candle that comes back to within tol of the level and closes in direction s on its right side -> index;
    None if it closes back through the level first, or after `last` candles"""
    for i in range(i0 + 1, min(i0 + 1 + last, len(H.c))):
        if not np.isfinite(H.c[i]): return None
        if s * (H.c[i] - level) < -tol * level: return None
        if (H.l[i] <= level * (1 + tol) if s > 0 else H.h[i] >= level * (1 - tol)) and s * (H.c[i] - level) > 0 and s * (H.c[i] - H.o[i]) > 0: return i
    return None


def bounce_at(H, lo, hi, s, idx):
    """the first candle of idx that enters the zone lo .. hi and closes back out of it in direction s -> index or None (None too once a candle has
    closed through the zone)"""
    for i in idx:
        if s > 0:
            if H.c[i] < lo: return None
            if H.l[i] <= hi and H.c[i] > hi and H.c[i] > H.o[i]: return i
        else:
            if H.c[i] > hi: return None
            if H.h[i] >= lo and H.c[i] < lo and H.c[i] < H.o[i]: return i
    return None


def stop_by(D, s, m, level, least=10.0, most=40.0):
    """a NIFTY stop just beyond `level` (1 point), but at least `least` and at most `most` points from NIFTY's price at minute m"""
    c = float(D.Cf[m]); d = s * (c - level) + 1.0
    return c - s * min(max(d if d == d else least, least), most)


# ------------------------------------------------------------------------------------------------------ the kind of day
def gap_kind(D, flat=.15):
    """+1 gap up, -1 gap down, 0 flat open (today's open against yesterday's close, in %)"""
    return 0 if not D.gap == D.gap or abs(D.gap) <= flat else 1 if D.gap > 0 else -1


def open_where(D):
    """'above' yesterday's high, 'below' its low, or 'inside'"""
    return "above" if D.open > D.PH else "below" if D.open < D.PL else "inside"


def day_kind(D, k=1):
    """how the k-th day before went: +1 / -1 a trending day (body at least half its range), 0 a sideways one"""
    o, h, l, c = D.daily(k); return 0 if not h > l or abs(c - o) < .5 * (h - l) else 1 if c > o else -1


def narrow(D, n=7):
    """yesterday's range was the smallest of the last n days (NR7)"""
    d = D.daily_series(n); r = d[:, 1] - d[:, 2]; return len(r) == n and r[-1] <= r.min()


def adr(D, n=10):
    """the average day's range of the last n days, in points"""
    d = D.daily_series(n); return float(np.nanmean(d[:, 1] - d[:, 2])) if len(d) else NAN


def so_far(D, m):
    """(high, low) of the day up to minute m"""
    return float(np.nanmax(D.H[:m + 1])), float(np.nanmin(D.L[:m + 1]))


def new_week(D):
    """True on the first session after a weekly expiry (the start of a new weekly option cycle)"""
    P_ = D.prev(1)
    if P_ is not None: return P_.is_exp
    from datetime import date, timedelta
    e = date.fromisoformat(D.near); e += timedelta(days=(1 - e.weekday()) % 7 - 7)                 # last week's Tuesday, or the session before a holiday
    while not E.trading_day(e): e -= timedelta(days=1)
    return E.sessions_to(e.isoformat(), D.d) == 1


def new_month(D):
    """True on the first session of a calendar month"""
    return D.ix > 0 and D.IX.dates[D.ix - 1][:7] != D.d[:7]


# ------------------------------------------------------------------------------------------------------ option chain
def strike(D, s, m, pts=0.0, e=0, px=None):
    """the strike nearest to NIFTY's price at minute m (or px) plus s x pts (out of the money for side s when pts > 0) that has a price then: the
    farthest recorded one when it lies beyond them (about 500 points each way); None without any"""
    c = float(D.Cf[m] if px is None else px) + s * pts; ks = [K for K in D.strikes() if D.quoted(s, K, m, e)]
    return min(ks, key=lambda K: (abs(K - c), s * K)) if ks else None


def oi_at(D, s, K, m, e=0):
    o = D.opt(s, K, e); return E.last_val(o["oi"], m) if o is not None else NAN


def walls(D, m, e=0, width=10):
    """the strikes with the most open call and put contracts at minute m -> (call strike, put strike); None where unknown"""
    a = D.atm(m); out = []
    for s in (1, -1):
        v = [(oi_at(D, s, K, m, e), K) for K in range(a - 50 * width, a + 50 * width + 1, 50)]; v = [x for x in v if x[0] == x[0]]; out.append(max(v)[1] if v else None)
    return tuple(out)


def pcr(D, m, e=0, width=10):
    """open puts per open call over ATM +- width strikes at minute m"""
    from nscalp.kit import oi_sum
    c, p = oi_sum(D, m, D.atm(m), width, e); return p / c if c > 0 else NAN


def oi_flow(D, m, back=None, width=3, e=0):
    """change in open calls and puts over ATM +- width strikes in the last `back` minutes (None: since the open) -> (calls, puts); more puts written
    than calls is read as support (bullish)"""
    a, dc, dp = D.atm(m), 0.0, 0.0
    for K in range(a - 50 * width, a + 50 * width + 1, 50):
        for s in (1, -1):
            o = D.opt(s, K, e)
            if o is None: continue
            x = E.last_val(o["oi"], m); f = np.flatnonzero(np.isfinite(o["oi"][:m + 1])); y = (float(o["oi"][f[0]]) if len(f) else NAN) if back is None else E.last_val(o["oi"], max(m - back, 0))
            if x == x and y == y:
                if s > 0: dc += x - y
                else: dp += x - y
    return dc, dp


def oi_since_yesterday(D, m, width=3, e=0):
    """the same against each contract's last open interest of yesterday; NaN if yesterday was not recorded"""
    a, r = D.atm(m), [0.0, 0.0]
    for K in range(a - 50 * width, a + 50 * width + 1, 50):
        for j, s in enumerate((1, -1)):
            p = D.opt_prev(s, K, e); x = oi_at(D, s, K, m, e)
            if p is None or x != x: return NAN, NAN
            y = E.last_val(p["oi"], 374)
            if y == y: r[j] += x - y
    return tuple(r)


def max_pain(D, m, e=0):
    """the strike at which option buyers together would get the least"""
    ch = [(K, co, po) for K, _, _, co, po, _, _ in D.chain(m, e) if co == co and po == po]
    if not ch: return None
    return min((sum(co * max(X - K, 0) + po * max(K - X, 0) for K, co, po in ch), X) for X, _, _ in ch)[1]


def prem(D, s, K, m, e=0):
    """an option's price at the end of minute m (NaN if unknown)"""
    o = D.opt(s, K, e); return float(o["cf"][m]) if o is not None else NAN


def straddle(D, K, e=0):
    """call + put of strike K, minute by minute -> dict c [375], vwap [375] (weighted with the volume of both); None if one is missing"""
    a, b = D.opt(1, K, e), D.opt(-1, K, e)
    if a is None or b is None: return None
    c = np.asarray(a["cf"] + b["cf"], float); v = np.nan_to_num(a["v"]) + np.nan_to_num(b["v"]); w = np.where(np.isfinite(c), v, 0.0)
    if D.cut is not None: c[D.cut + 1:] = np.nan
    cv = np.cumsum(w)
    with np.errstate(invalid="ignore", divide="ignore"): vw = np.where(cv > 0, np.cumsum(np.nan_to_num(c) * w) / np.maximum(cv, 1e-9), np.nan)
    return {"c": c, "vwap": vw}


def volume(D):
    """contracts of this week's options at the opening ATM +-2 strikes traded in each minute [375]: stands in for NIFTY's missing volume"""
    if "volp" not in D._oc:
        v = np.zeros(375); K0 = D.atm(0) if np.isfinite(D.Cf[0]) else D.atm(0, D.PC)
        for K in range(K0 - 100, K0 + 101, 50):
            for s in (1, -1):
                o = D.opt(s, K, 0)
                if o is not None: v += np.nan_to_num(o["v"])
        D._oc["volp"] = v
    return D._oc["volp"]


def vol_bars(D, tf):
    """that volume by tf-minute candle of today"""
    v = volume(D); nb = -(-375 // tf); return np.array([v[j * tf:(j + 1) * tf].sum() for j in range(nb)])


# ------------------------------------------------------------------------------------------------------ other charts
def renko(D, size, nd=3):
    """Renko bricks of `size` points from 1-minute closes of the last nd sessions and today -> (dir [375], run [375], turn [375]): at the end of
    each minute the last brick's direction, how many bricks in a row it has made, and whether it turned in this minute"""
    k = ("renko", size, nd)
    if k not in D._oc:
        H = hist(D, 1, nd); d, r, t = np.zeros(375, int), np.zeros(375, int), np.zeros(375, bool); s = n = 0; top = bot = None
        for i in np.flatnonzero(np.isfinite(H.c)):
            x = float(H.c[i]); turned = False
            if top is None: top = bot = math.floor(x / size) * size
            while True:                                                       # the last brick is bot .. top; the next needs a full size beyond it
                if x >= top + size: bot, top = top, top + size; z = 1
                elif x <= bot - size: bot, top = bot - size, bot; z = -1
                else: break
                turned, n = (True, 1) if s == -z else (turned, n + 1); s = z
            if i >= H.off: q = i - H.off; d[q], r[q], t[q] = s, n, turned
        f = np.flatnonzero(np.isfinite(H.c[H.off:]))
        for q in range(1, (int(f[-1]) if len(f) else -1) + 1):
            if not np.isfinite(H.c[H.off + q]): d[q], r[q] = d[q - 1], r[q - 1]
        D._oc[k] = (d, r, t)
    return D._oc[k]


def both(D, m, f):
    """f(day) for NIFTY and Bank Nifty: True when both agree (f returns True / False)"""
    return bool(f(D)) and (D.bn is None or bool(f(D.bn)))
