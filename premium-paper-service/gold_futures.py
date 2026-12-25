"""Ten gold futures strategies from YouTube, 90 versions of them at 10x, paper traded forward on Delta's XAUTUSD (25 Dec 2026).

The owner's ask (25 Dec 2026), on the tables of the study "10 gold futures strategies from YouTube, 500 versions of each"
(D:/intraday_ai_data/gold_fut10): "add this statergies for the paper trading". The 50 best of the last six months at 10x, the ten best of
the last month and the best version of each of the ten; one account a version, the ones named twice once. All of them were picked on the
months the tables show, so those months flatter them: none of the 5,010 passed the study's luck test. Forward paper books, never approved
for real money.
The same day, on three more tables ("create sub tab mention it as the Gold Winners, add this statergies for the paper trading"): the
versions that won every trade of the last six months, three months or month. 22 of the 30 were new (WINNERS); 121 of the 5,010 won every
trade in six months, 48 of them with a single trade, and over 2021 - June 2026 the 30 won 41% to 74% of theirs.

The rules are the study's engine (its code/eng.py) in plain numpy, trade for trade the same on the study's own data. What differs here:
  prices     Delta's XAUTUSD, which trades day and night. The rules still see gold's own trading day (18:00 - 17:00 New York, Monday to
             Friday, COMEX holidays and early closes left out); days before 18 April 2026 are spot gold brought to XAUTUSD's level
             (gold_futures_seed.npz)
  orders     a stop, a target and the liquidation price rest on Delta, so they also count while COMEX (or MCX) is shut; entries and
             exits by rule do not
  silver     the gold / silver ratio is the study's to 23 December 2026, then XAUTUSD over Delta's SILVERUSD at the same minute, the
             close of gold's day (COMEX silver of the desk's own feed if Delta has no price)
  money      Rs 10 lakh, ten times the account behind every trade, results reinvested. When what is left of the margin falls to 0.5% of
             the position (Delta's maintenance margin, about 9.5% against the entry) the account is gone, as in the study's tables
  costs      Delta's fee with GST, half the spread, the slippage the desk's own real orders had, and the funding Delta paid

A pass replays every account from its first gold day on, so nothing is kept between passes but the silver closes (silver.json).
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import cci_versions as CV
from gold_futures_rows import ROWS, SETTINGS, WINNERS

log = logging.getLogger("premium.gold_futures")

MARKET, DAY = "XAUTUSD", 86400
SEED = Path(__file__).resolve().parent / "gold_futures_seed.npz"
LEV, MAINTENANCE = 10.0, 0.005
SILVER, SILVER_BACKUP = "SILVERUSD", "XAGUSD"            # Delta's contract; the desk's COMEX feed


@dataclass(frozen=True)
class Version:
    id: str
    no: int                     # which of the ten
    vid: str                    # "V205"; "V000" is the original
    p: dict


VERSIONS = tuple(Version(i, int(i[2:4]), i.split("-")[1], dict(zip(SETTINGS[int(i[2:4])].split(), map(float, x.split())))) for i, x, _, _ in ROWS + WINNERS)
BY_ID = {v.id: v for v in VERSIONS}


# -- gold's trading day ---------------------------------------------------------------------------------------------------------------

def _nth(y: int, m: int, wd: int, n: int) -> date:
    d = date(y, m, 1)
    return d + timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))


def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    n = h + k - 7 * ((a + 11 * h + 22 * k) // 451) + 114
    return date(y, n // 31, n % 31 + 1)


def _calendar(y: int) -> dict:
    """COMEX gold's short days of a year: {date: minutes after 18:00 New York at which it shuts, 0 = no trading that day}."""
    noon, half, eve, black = 1140, 1230, 1185, 1245                      # 13:00, 14:30, 13:45 and 14:45 New York
    out = {_easter(y) - timedelta(days=2): 0, _nth(y, 1, 0, 3): half, _nth(y, 2, 0, 3): half, _nth(y, 9, 0, 1): half,
           _nth(y, 11, 3, 4): half, _nth(y, 11, 3, 4) + timedelta(days=1): black}
    may = date(y, 5, 31)
    out[may - timedelta(days=may.weekday())] = half                      # Memorial Day
    for d in (date(y, 6, 19), date(y, 7, 4)):                            # on a weekend: the Friday before or the Monday after
        d += timedelta(days={5: -1, 6: 1}.get(d.weekday(), 0))
        out[d] = noon if d.weekday() == 4 else half
    ny, xmas = date(y, 1, 1), date(y, 12, 25)
    if ny.weekday() != 5:
        out[ny + timedelta(days=ny.weekday() == 6)] = 0
    out[date(y, 12, 24)] = eve
    out[xmas + timedelta(days={5: -1, 6: 1}.get(xmas.weekday(), 0))] = 0
    return out


_CAL: dict = {}


def shuts(day: int) -> int:
    """Minutes after 18:00 New York at which gold's trading day `day` (days since 1970) ends; 0 = there is none."""
    d = date(1970, 1, 1) + timedelta(days=int(day))
    if d.weekday() > 4:
        return 0
    if d.year not in _CAL:
        _CAL[d.year] = _calendar(d.year)
    return _CAL[d.year].get(d, 1380)


# -- indicators, as the study works them out ------------------------------------------------------------------------------------------

def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        s = np.r_[0.0, np.cumsum(x)]
        out[n - 1:] = (s[n:] - s[:-n]) / n
    return out


def ema(x: np.ndarray, n: int) -> np.ndarray:
    a, v, out = 2.0 / (n + 1), math.nan, []
    for y in x.tolist():
        if math.isfinite(y):
            v = v + a * (y - v) if math.isfinite(v) else y
        out.append(v)
    return np.array(out)


def rma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        v = float(sum(x[:n].tolist())) / n
        r = [v]
        for y in x[n:].tolist():
            v += (y - v) / n
            r.append(v)
        out[n - 1:] = r
    return out


def true_range(h, l, c) -> np.ndarray:
    pc = c[:-1]
    return np.r_[h[0] - l[0], np.maximum(h[1:], pc) - np.minimum(l[1:], pc)]


def adx(h, l, c, n: int) -> np.ndarray:
    u, d = np.diff(h), -np.diff(l)
    p, q = np.r_[0.0, np.where((u > d) & (u > 0), u, 0.0)], np.r_[0.0, np.where((d > u) & (d > 0), d, 0.0)]
    p, q = np.nan_to_num(rma(p, n)), np.nan_to_num(rma(q, n))
    s = p + q
    with np.errstate(invalid="ignore", divide="ignore"):
        dx = np.where(s > 0, 100 * np.abs(p - q) / s, 0.0)
    out = np.full(len(h), np.nan)
    if len(h) > 2 * n:
        out[n - 1:] = rma(dx[n - 1:], n)
    return out


def extreme(x: np.ndarray, n: int, fn) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = fn(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def chop(h, l, c, n: int) -> np.ndarray:
    s = sma(true_range(h, l, c), n) * n
    hh, ll = extreme(h, n, np.max), extreme(l, n, np.min)
    out = np.full(len(c), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[n:] = np.where(hh[n:] > ll[n:], 100 * np.log10(s[n:] / (hh[n:] - ll[n:])) / np.log10(n), 100.0)
    return out


def supertrend(h, l, c, n: int, k: float) -> list:
    """The side after every bar: 1, -1, or 0 while there are too few bars."""
    at, out, up, dn, s = rma(true_range(h, l, c), n).tolist(), [], 0.0, 0.0, 1
    H, L, C = h.tolist(), l.tolist(), c.tolist()
    for i, a in enumerate(at):
        if a != a:
            out.append(0)
            continue
        mid = (H[i] + L[i]) / 2
        x, z = mid + k * a, mid - k * a
        if i == 0 or out[i - 1] == 0:
            up, dn = x, z
        else:
            up = x if x < up or C[i - 1] > up else up
            dn = z if z > dn or C[i - 1] < dn else dn
        s = 1 if s < 0 and C[i] > up else -1 if s > 0 and C[i] < dn else s
        out.append(s)
    return out


# -- the market -----------------------------------------------------------------------------------------------------------------------

class Market:
    """Every stored minute (day and night), and gold's trading days cut out of them. Days of the seed have no minutes (ds = de = 0)."""

    def __init__(self, t, o, h, l, c, seed: dict, silver: dict | None = None, holidays: bool = True, rest: bool = True):
        self.t, self.o, self.h, self.l, self.c, self.rest = t, o, h, l, c, rest
        ny = pd.DatetimeIndex(t.astype("datetime64[s]")).tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
        loc = ny.values.astype("datetime64[s]").astype(np.int64) + 6 * 3600
        s, self.mod = loc // DAY, loc % DAY // 60
        self.summer = loc - 6 * 3600 - t == -4 * 3600                     # New York on summer time, minute by minute
        a = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])
        b = np.r_[a[1:], len(t)]
        old = np.asarray(seed["D"], np.int64)
        D, ds, de, over = [], [], [], []
        self.seen = np.zeros(len(t), bool)                                # inside gold's trading day
        for x, i, j in zip(s[a].tolist(), a.tolist(), b.tolist()):
            m = shuts(x) if holidays else (1380 if (x + 3) % 7 < 5 else 0)
            if not m or (len(old) and x <= old[-1]):
                continue
            j = i + int(np.searchsorted(self.mod[i:j], m))
            if j == i:
                continue
            D.append(x), ds.append(i), de.append(j)
            over.append(bool(t[-1] + 60 >= t[i] - self.mod[i] * 60 + m * 60))
            self.seen[i:j] = True
        self.W, self.D = len(old), np.r_[old, np.array(D, np.int64)]
        z = [0] * self.W
        self.ds, self.de, self.over, self.wd = z + ds, z + de, [True] * self.W + over, ((self.D + 3) % 7).tolist()
        self.n = len(self.D)
        cut = lambda k, f: np.r_[np.asarray(seed[k], float), [f(i, j) for i, j in zip(ds, de)]]        # noqa: E731
        self.dO, self.dC = cut("O", lambda i, j: o[i]), cut("C", lambda i, j: c[j - 1])
        self.dH, self.dL = cut("H", lambda i, j: h[i:j].max()), cut("L", lambda i, j: l[i:j].min())
        tr = true_range(self.dH, self.dL, self.dC)
        self.atr, self._vol = sma(tr, 14), sma(tr, 5) / sma(tr, 50)
        self.seed, self.silver, self.memo = seed, silver or {}, {}

    # days
    def kept(self, key, fn):
        if key not in self.memo:
            self.memo[key] = fn()
        return self.memo[key]

    def avg(self, n: int) -> np.ndarray:
        return self.kept(("avg", n), lambda: sma(self.dC, n))

    def adx(self, n: int) -> np.ndarray:
        return self.kept(("adx", n), lambda: adx(self.dH, self.dL, self.dC, n))

    def chop(self, n: int) -> np.ndarray:
        return self.kept(("chop", n), lambda: chop(self.dH, self.dL, self.dC, n))

    def week_open(self, d: int) -> float:
        """The first price of day d's trading week."""
        k, monday = d, int(self.D[d]) - self.wd[d]
        while k and int(self.D[k - 1]) - self.wd[k - 1] == monday:
            k -= 1
        return float(self.dO[k])

    def ratio(self) -> np.ndarray:
        """Gold / silver at every close; the day before's where silver has no price, as in the study."""
        def make():
            out, old = [], dict(zip(self.seed["ratio_D"].tolist(), self.seed["ratio"].tolist()))
            for d, c in zip(self.D.tolist(), self.dC.tolist()):
                x = old.get(d)
                if x is None and self.silver.get(d):
                    x = float(self.seed["ratio_k"]) * c / self.silver[d]
                out.append(x if x is not None and math.isfinite(x) else out[-1] if out else math.nan)
            return np.array(out)
        return self.kept("ratio", make)

    def ratio_avg(self, n: int, plain: bool) -> np.ndarray:
        return self.kept(("ratio", n, plain), lambda: (sma if plain else ema)(self.ratio(), n))

    def trend(self, tf: float, side: int, d: int) -> bool:
        """tf = +N: with the N-day average (longs above it, shorts under it); -N: against it; 0: no filter. d = the last closed day."""
        if not tf:
            return True
        s = self.avg(abs(int(tf)))[d]
        return bool(math.isfinite(s) and (self.dC[d] > s) == ((side > 0) == (tf > 0)))

    def calm(self, vf: float, d: int) -> bool:
        """The 5-day range against the 50-day range: 1 under 0.9 (quiet), 2 under 1.1, 3 over 0.9, 4 over 1.1 (busy), 5 over 1, 6 under 1."""
        r = self._vol[d]
        return not vf or bool({1: r < .9, 2: r < 1.1, 3: r > .9, 4: r > 1.1, 5: r > 1.0, 6: r < 1.0}[int(vf)])

    # minutes
    def at(self, d: int, mm: float) -> int:
        """The first minute of day d at or after `mm` minutes past 18:00 New York; -1 when there is none (yet)."""
        a, b, mm = self.ds[d], self.de[d], int(mm)
        i = a + mm if a + mm < b and self.mod[a + mm] == mm else a + int(np.searchsorted(self.mod[a:b], mm))
        return i if i < b else -1

    def day_of(self, i: int) -> int:
        return self.W + int(np.searchsorted(self.ds[self.W:], i, side="right")) - 1

    def gap(self, d: int) -> tuple[int, int]:
        """The minutes between day d's close and the next day's first: Delta trades on."""
        return (self.de[d], self.ds[d + 1] if d + 1 < self.n else len(self.t)) if self.rest else (0, 0)

    def bars(self, minutes: int, mcx: bool):
        """(first minute, end, high, low, close, day) of bars counted from 18:00 New York, or from 9:00 India time inside MCX hours."""
        return self.kept(("bars", minutes, mcx), lambda: self._bars(minutes, mcx))

    def _bars(self, T: int, mcx: bool):
        if not mcx and T == 1440:
            return np.array(self.ds), np.array(self.de), self.dH, self.dL, self.dC, np.arange(self.n)
        use, t = self.seen, self.t
        if mcx:                          # MCX shuts at 23:30 India time while New York is on summer time, at 23:55 otherwise
            ist = t + 19800
            sod = ist % DAY // 60
            use = use & (sod >= 540) & (sod < np.where(self.summer, 1410, 1435)) & ((ist // DAY + 3) % 7 < 5)
            key = ist // DAY * 2000 + (sod - 540) // T
        else:
            key = (t - self.mod * 60) // 60 * 2000 + self.mod // T
        ix = np.flatnonzero(use)
        key = key[ix]
        st = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        a, b = ix[st], ix[np.r_[st[1:], len(ix)] - 1] + 1
        H, L = np.maximum.reduceat(self.h[ix], st), np.minimum.reduceat(self.l[ix], st)
        day = self.W + np.searchsorted(self.ds[self.W:], a, side="right") - 1
        C = self.c[b - 1]
        old = self.seed.get(f"bars{T}") if not mcx else None
        if old is not None:                                               # the seed's bars: only the channel and the ADX read them
            z = np.zeros(len(old), np.int64)
            return np.r_[z, a], np.r_[z, b], np.r_[old[:, 0], H], np.r_[old[:, 1], L], np.r_[old[:, 2], C], np.r_[z, day]
        return a, b, H, L, C, day


# -- fills: a stop comes before a target inside one minute -----------------------------------------------------------------------------

STOP, TARGET, TIME, REVERSE, LIQUIDATED = "stop", "target", "time", "reverse", "liquidated"


def _first(mask: np.ndarray, none: int) -> int:
    i = int(mask.argmax()) if len(mask) else 0
    return i if len(mask) and mask[i] else none


def walk(m: Market, a: int, b: int, side: int, ep: float, stop: float, tgt: float, be: float = 0.0):
    """The first exit in minutes a..b-1: (minute, price, why, stop); minute -1 = none. stop / tgt are prices, 0 = none; `be` = dollars of
    profit that move the stop to the entry."""
    if a >= b or not (stop > 0 or tgt > 0 or be > 0):
        return -1, 0.0, None, stop
    H, L, n = m.h[a:b], m.l[a:b], b - a
    hit = lambda s, z: z + _first(L[z:] <= s if side > 0 else H[z:] >= s, n) if s > 0 and z < n else 2 * n       # noqa: E731
    ht = _first(H >= tgt if side > 0 else L <= tgt, 2 * n) if tgt > 0 else 2 * n
    hs = hit(stop, 0)
    if be > 0 and (stop < ep if side > 0 else stop == 0 or stop > ep):
        hb = _first(H >= ep + be if side > 0 else L <= ep - be, 2 * n)
        if hb < min(hs, ht) and hb < n:
            stop, hs = ep, hit(ep, hb + 1)
    j = min(hs, ht)
    if j >= n:
        return -1, 0.0, None, stop
    if hs <= ht:
        o = float(m.o[a + j])
        return a + j, min(o, stop) if side > 0 else max(o, stop), STOP, stop
    return a + j, tgt, TARGET, stop


def stop_entry(m: Market, a: int, b: int, up: float, dn: float):
    """The first minute that trades through `up` (buy) or `dn` (sell), 0 = no order: (minute, side, fill); side 0 = none."""
    if a >= b or not (up > 0 or dn > 0):
        return -1, 0, 0.0
    n = b - a
    iu = _first(m.h[a:b] >= up, n) if up > 0 else n
    iv = _first(m.l[a:b] <= dn, n) if dn > 0 else n
    i = min(iu, iv)
    if i >= n:
        return -1, 0, 0.0
    o = float(m.o[a + i])
    if iu < iv or (iu == iv and abs(o - up) <= abs(o - dn)):
        return a + i, 1, max(o, up)
    return a + i, -1, min(o, dn)


def same_minute(m: Market, i: int, side: int, st: float) -> bool:
    """Entered on an order inside minute i: does that minute also reach the stop? Counted as a loss."""
    return st > 0 and bool(m.l[i] <= st if side > 0 else m.h[i] >= st)


def levels(side: int, ep: float, atr: float, sl: float, tp: float) -> tuple[float, float]:
    return (ep - side * sl * atr if sl > 0 else 0.0), (ep + side * tp * atr if tp > 0 else 0.0)


class Book:
    """One version's trades. A trade: the minutes and prices of its entry and exit, `why` it ended (None = open), its stop at the entry
    and now, its target, the day range it was made on, and how it was entered and left (at an order's price or at a minute's open)."""

    def __init__(self, m: Market):
        self.m, self.out = m, []

    def put(self, i, side, ep, st, tg, atr, order: bool, j=-1, xp=0.0, why=None, now=None, close=False):
        """`close`: left at the close of minute j, not at its open."""
        self.out.append({"i": int(i), "side": int(side), "ep": float(ep), "st": float(st), "now": float(st if now is None else now), "tg": float(tg),
                         "atr": float(atr), "order": order, "j": int(j), "xp": float(xp), "why": why, "close": close})
        return why is not None

    def day_trade(self, d, i, a, side, ep, st, tg, atr, order, mm, be=0.0):
        """A trade that is out the same day at minute `mm` at the latest, watched from minute a on. Returns its last minute, or None while it
        is open."""
        m = self.m
        x = m.at(d, mm)
        j, p, why, now = walk(m, a, x if x >= 0 else m.de[d], side, ep, st, tg, be)
        close = False
        if not why:
            if x >= 0:
                j, p, why = x, float(m.o[x]), TIME
            elif m.over[d]:                                               # the day ended early
                j, p, why, close = m.de[d] - 1, float(m.c[m.de[d] - 1]), TIME, True
        return j if self.put(i, side, ep, st, tg, atr, order, j, p, why, now, close) else None

    def held_trade(self, d, i, a, side, ep, st, tg, atr, order, days):
        """A trade that may be held `days` more days, out at the last one's close. Returns (its last minute, held to the end), or None."""
        m = self.m
        last = d + int(days)
        done = last < m.n and m.over[last]
        j, p, why, now = self.watch(d, a, m.de[last] if last < m.n else len(m.t), side, ep, st, tg)
        close = not why and done
        if close:
            j, p, why = m.de[last] - 1, float(m.c[m.de[last] - 1]), TIME
        return (j, close) if self.put(i, side, ep, st, tg, atr, order, j, p, why, now, close) else None

    def watch(self, d, a, b, side, ep, st, tg):
        """walk() over several days: day and night, or (rest = False) inside gold's own days only."""
        m = self.m
        if m.rest:
            return walk(m, a, b, side, ep, st, tg)
        while a < b:
            r = walk(m, a, min(b, m.de[d]), side, ep, st, tg)
            if r[2]:
                return r
            d += 1
            a = m.ds[d] if d < m.n else b
        return -1, 0.0, None, st


# -- the ten strategies: every one starts flat at day d0. The study's settings that none of the 90 uses (they are 0 in every row, or
#    always the same) are not carried out: test_gold_futures.py checks that it stays so --------------------------------------------------

def s1(m: Market, p: dict, d0: int) -> list:
    """Weekend hold: buy on Friday at em, sell in Monday's session at xm (at 18:05 of the next day when Monday is shut). wk 1: only
    while gold is up for the week."""
    b = Book(m)
    for d in range(d0, m.n):
        if m.wd[d] != 4 or not m.trend(p["tf"], 1, d - 1) or not m.calm(p["vf"], d - 1):
            continue
        i = m.at(d, p["em"])
        if i < 0 or (p["wk"] and not m.o[i] > m.week_open(d)):
            continue
        ep, a = float(m.o[i]), m.atr[d - 1]
        st, tg = levels(1, ep, a, p["sl"], p["tp"])
        e = d + 1
        x = m.at(e, p["xm"] if m.wd[e] == 0 else 5) if e < m.n else -1
        end = x if x >= 0 else m.de[e] if e < m.n else len(m.t)
        j, q, why, _ = b.watch(d, i, end, 1, ep, st, tg)
        close = False
        if not why and x >= 0:
            j, q, why = x, float(m.o[x]), TIME
        elif not why and e < m.n and m.over[e]:
            j, q, why, close = m.de[e] - 1, float(m.c[m.de[e] - 1]), TIME, True
        b.put(i, 1, ep, st, tg, a, False, j, q, why, close=close)
    return b.out


def _daily(m: Market, d0: int, enter, leave, width) -> list:
    """The two strategies that decide at gold's daily close and trade at the next open. enter(d) = the side wanted by a flat book, leave(d,
    side, held) = (out?, the side wanted next); width(d, price) = the stop's distance, 0 = no stop."""
    b, pos, want, out, ep, i, st, held = Book(m), 0, 0, False, 0.0, 0, 0.0, 0
    first = a = 0.0

    def close(j, q, why):
        nonlocal pos
        b.put(i, pos, ep, first, 0.0, a, False, j, q, why, now=st)
        pos = 0

    for d in range(d0 - 1, m.n):
        if d >= d0:
            k = m.ds[d]
            if out:
                close(k, float(m.o[k]), TIME)
                out = False
            if want and not pos:
                pos, ep, i, held, a = want, float(m.o[k]), k, 0, m.atr[d - 1]
                w = width(d - 1, ep)
                st = first = ep - pos * w if w > 0 else 0.0
            want = 0
            if pos:
                j, q, why, st = walk(m, k, m.de[d], pos, ep, st, 0.0)
                if why:
                    close(j, q, why)
        if not m.over[d]:                                                 # its close is still to come
            break
        if pos:
            held += 1
            out, want = leave(d, pos, held)
            j, q, why, st = walk(m, *m.gap(d), pos, ep, st, 0.0)          # the stop rests while gold's day is shut
            if why:
                close(j, q, why)
                out = False
        else:
            want = enter(d)
    if pos:
        b.put(i, pos, ep, first, 0.0, a, False, now=st)
    return b.out


def s2(m: Market, p: dict, d0: int) -> list:
    """120-day trend: with the close above (under) the close L days ago, after a calm spell; out by a rule read at the close."""
    L, ch, ex, mh, C, H, Lo = int(p["L"]), m.chop(int(p["cn"])), int(p["ex"]), int(p["mh"]), m.dC, m.dH, m.dL

    def enter(d):
        if not (math.isfinite(ch[d]) and ch[d] < p["th"] and m.calm(p["vf"], d)):
            return 0
        s = 1 if C[d] > C[d - L] else -1
        return s if (s > 0 or not p["sd"]) and (not p["pb"] or s * (C[d] - C[d - 1]) < 0) else 0          # pb 1: after a day against it

    def done(d, s):
        if ex == 1:
            return s * (C[d] - C[d - 1]) > 0
        if ex in (2, 3):                                                   # a close above (under) the last 2 or 3 highs (lows)
            return all(s * (C[d] - (H if s > 0 else Lo)[d - k]) > 0 for k in range(1, ex + 1))
        return s * (C[d] - m.avg(20)[d]) < 0                               # 7: the wrong side of the 20-day average

    def width(d, price):
        return {0: 0.0, 2: p["sv"] * m.atr[d], 3: p["sv"] / 100 * price}[int(p["sk"])]

    return _daily(m, d0, enter, lambda d, s, held: (bool(done(d, s) or (mh > 0 and held >= mh)), 0), width)


def s4(m: Market, p: dict, d0: int) -> list:
    """Gold / silver ratio: gold is bought while the fast average of the ratio is under the slow one, sold short while it is over it."""
    x, y = m.ratio_avg(int(p["a"]), bool(p["mt"])), m.ratio_avg(int(p["bb"]), bool(p["mt"]))
    side = lambda d: -1 if x[d] > y[d] else 1                              # noqa: E731
    fine = lambda d: bool(np.isfinite(x[d] + y[d] + x[d - 1] + y[d - 1]))   # noqa: E731

    def want(d, s):
        return s if (side(d) != side(d - 1) or p["re"]) and m.trend(p["tf"], s, d) and m.calm(p["vf"], d) else 0

    def leave(d, pos, held):
        s = side(d)
        out = bool((p["xo"] and s != pos) or (p["nb"] > 0 and held >= p["nb"]))
        return out, want(d, s) if out and s != pos else 0

    return _daily(m, d0, lambda d: want(d, side(d)) if fine(d) else 0, leave, lambda d, price: p["sl"] * m.atr[d])


def s3(m: Market, p: dict, d0: int) -> list:
    """First-hour range: after the first break of the range w0 .. w0 + ln, trade the pullback to a level inside it. A break is a touch, or
    with bc the close of a bar of bc minutes outside the range."""
    b = Book(m)
    for d in range(d0, m.n):
        if p["wf"] and m.wd[d] == p["wf"] - 1:
            continue
        a, e = m.at(d, p["w0"]), m.at(d, min(p["w0"] + p["ln"], 1380))
        if a < 0 or e < 0 or e - a < p["ln"] // 2:
            continue
        hi, lo = float(m.h[a:e].max()), float(m.l[a:e].min())
        R = hi - lo
        if R <= 0 or not p["mn"] <= 100 * R / m.c[e - 1] <= p["mx"]:
            continue
        x = m.at(d, p["xm"])
        end = x if x >= 0 else m.de[d]
        u, v = m.h[e:end] > hi, m.l[e:end] < lo
        if p["bc"]:
            z = m.mod[e:m.de[d]] // int(p["bc"])
            shut = np.r_[z[1:] != z[:-1], True][:end - e]                 # a bar's last minute (the newest one is not traded on yet)
            u, v = shut & (m.c[e:end] > hi), shut & (m.c[e:end] < lo)
        k = _first(u | v, -1)
        if k < 0:
            continue
        side = (1 if m.c[e + k] >= m.o[e + k] else -1) if u[k] and v[k] else 1 if u[k] else -1
        if (p["sd"] and side != p["sd"]) or not m.trend(p["tf"], side, d - 1):
            continue
        edge = hi if side > 0 else lo
        lvl, st = edge - side * p["en"] / 100 * R, edge - side * p["sl"] / 100 * R
        tg = edge + side * p["tp"] / 100 * R if p["tp"] > 0 else 0.0
        k += e + 1
        i = _first(m.l[k:end] <= lvl if side > 0 else m.h[k:end] >= lvl, -1)
        if i < 0:
            continue
        i += k
        if same_minute(m, i, side, st):
            b.put(i, side, lvl, st, tg, m.atr[d - 1], True, i, st, STOP)
            continue
        b.day_trade(d, i, i + 1, side, lvl, st, tg, m.atr[d - 1], True, p["xm"])
    return b.out


def s5(m: Market, p: dict, d0: int) -> list:
    """A day down (up) with a strong enough ADX, then a break of that day's high (low) the next day. sl -1: the stop is that day's other
    end."""
    b, ax, C, free = Book(m), m.adx(int(p["al"])), m.dC, d0
    for d in range(d0, m.n):
        if d < free or not m.calm(p["vf"], d - 1):
            continue
        a, bu, se = m.atr[d - 1], 0.0, 0.0
        if C[d - 1] < C[d - 2] and ax[d - 1] > p["tl"] and m.trend(p["tf"], 1, d - 1):
            bu = m.dH[d - 1] + p["off"] * a
        if C[d - 1] > C[d - 2] and ax[d - 1] > p["ts"] and m.trend(p["tf"], -1, d - 1):
            se = m.dL[d - 1] - p["off"] * a
        i0, i1 = m.at(d, p["w0"]), m.at(d, p["w1"])
        if i0 < 0:
            continue
        i, side, ep = stop_entry(m, i0, i1 if i1 >= 0 else m.de[d], bu, se)
        if not side:
            continue
        st, tg = levels(side, ep, a, p["sl"], p["tp"])
        if p["sl"] < 0:
            st = float(m.dL[d - 1] if side > 0 else m.dH[d - 1])
        free = d + 1
        if same_minute(m, i, side, st):
            b.put(i, side, ep, st, tg, a, True, i, st, STOP)
        elif not p["hk"]:
            b.day_trade(d, i, i + 1, side, ep, st, tg, a, True, 1375)
        else:
            r = b.held_trade(d, i, i + 1, side, ep, st, tg, a, True, p["hk"])
            if r is None:
                break
            free = m.day_of(r[0]) + 1
    return b.out


def s6(m: Market, p: dict, d0: int) -> list:
    """Monday short: sell in Monday's session at em, buy back at xm. fr 1: only after a day (Friday) that closed higher."""
    b = Book(m)
    for d in range(d0, m.n):
        i = m.at(d, p["em"]) if m.wd[d] == 0 else -1
        if i < 0 or (p["fr"] and not m.dC[d - 1] > m.dC[d - 2]):
            continue
        ep, a = float(m.o[i]), m.atr[d - 1]
        st, tg = levels(-1, ep, a, p["sl"], p["tp"])
        b.day_trade(d, i, i, -1, ep, st, tg, a, False, p["xm"])
    return b.out


def s7(m: Market, p: dict, d0: int) -> list:
    """Channel breakout on bars of T minutes, stop and reverse, entered only while the ADX is under a ceiling."""
    bs, be, H, L, C, day = m.bars(int(p["T"]), False)
    n = int(p["ln"])
    hh, ll, ax = extreme(H, n, np.max), extreme(L, n, np.min), adx(H, L, C, int(p["al"]))
    b, pos, ep, i, st, first, tg, bed, last, a0 = Book(m), 0, 0.0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0

    def close(j, q, why):
        nonlocal pos
        b.put(i, pos, ep, first, tg, a0, True, j, q, why, now=st)
        pos = 0

    for q in range(int(np.searchsorted(bs, m.ds[d0] if d0 < m.n else len(m.t))), len(bs)):
        d, u, v = int(day[q]), hh[q - 1], ll[q - 1]
        if pos and m.rest:                                                 # between the bars: the orders rest
            j, x, why, st = walk(m, last, int(bs[q]), pos, ep, st, tg, bed)
            if why:
                close(j, x, why)
        last = int(be[q])
        if not (np.isfinite(u) and np.isfinite(ax[q - 1])):
            continue
        a, ok = m.atr[d - 1], ax[q - 1] < p["th"]
        cl, cs = ok and p["sd"] >= 0 and m.trend(p["tf"], 1, d - 1), ok and p["sd"] <= 0 and m.trend(p["tf"], -1, d - 1)
        k, e = int(bs[q]), int(be[q])
        while k < e:
            new = 0
            if not pos:
                j, new, fill = stop_entry(m, k, e, u if cl else 0.0, v if cs else 0.0)
                if not new:
                    break
            else:
                rv = (v if cs else 0.0) if pos > 0 else (u if cl else 0.0)       # the other side's level turns the position round
                g = max(st, rv) if pos > 0 else min(st or 1e18, rv or 1e18)
                g = g if 0 < g < 1e17 else 0.0
                j, x, why, _ = walk(m, k, e, pos, ep, g, tg)
                if bed > 0 and (st < ep if pos > 0 else st == 0 or st > ep):
                    z = _first(m.h[k:e] >= ep + bed if pos > 0 else m.l[k:e] <= ep - bed, -1)
                    if z >= 0 and (j < 0 or k + z < j):
                        st, k = ep, k + z + 1
                        continue
                if not why:
                    break
                turn = why == STOP and g != st
                side = pos
                close(j, x, REVERSE if turn else why)
                if turn:
                    new, fill = -side, x
            k = j + 1
            if new:
                pos, ep, i, a0 = new, float(fill), j, a
                cl, cs = cl and new < 0, cs and new > 0
                st = first = ep - pos * p["sv"] * a                        # sk = tk = 2: shares of the day range
                tg = ep + pos * p["tv"] * a
                bed = p["bv"] if p["bk"] == 1 else p["bv"] * a
                if same_minute(m, i, pos, st):
                    close(i, st, STOP)
    if pos:
        if m.rest:                                                         # after the last bar
            j, x, why, st = walk(m, last, len(m.t), pos, ep, st, tg, bed)
            if why:
                close(j, x, why)
                return b.out
        b.put(i, pos, ep, first, tg, a0, True, now=st)
    return b.out


def s8(m: Market, p: dict, d0: int) -> list:
    """Break of the highest high (lowest low) of the last N sessions, out the same day; one trade a side a day."""
    b, N = Book(m), int(p["N"])
    for d in range(d0, m.n):
        if (p["wf"] and m.wd[d] == p["wf"] - 1) or not m.calm(p["vf"], d - 1):
            continue
        a = m.atr[d - 1]
        u, v = m.dH[d - N:d].max() + p["buf"] * a, m.dL[d - N:d].min() - p["buf"] * a
        bu = u if p["sd"] >= 0 and m.trend(p["tf"], 1, d - 1) else 0.0
        se = v if p["sd"] <= 0 and m.trend(p["tf"], -1, d - 1) else 0.0
        i, i1, x = m.at(d, p["w0"]), m.at(d, p["w1"]), m.at(d, p["xm"])
        i1 = min(i1 if i1 >= 0 else m.de[d], x if x >= 0 else m.de[d])
        while 0 <= i < i1 and (bu or se):
            k, side, ep = stop_entry(m, i, i1, bu, se)
            if not side:
                break
            bu, se = (0.0, se) if side > 0 else (bu, 0.0)
            st, tg = levels(side, ep, a, p["sl"], p["tp"])
            if same_minute(m, k, side, st):
                b.put(k, side, ep, st, tg, a, True, k, st, STOP)
                j = k
            else:
                j = b.day_trade(d, k, k + 1, side, ep, st, tg, a, True, p["xm"], p["be"] * a)
            if j is None:
                break
            i = j + 1
    return b.out


def s9(m: Market, p: dict, d0: int) -> list:
    """False break: a bar closes beyond the last N sessions' high (low), the next one back inside; the return is traded at the bar after."""
    b, T, N, busy = Book(m), int(p["T"]), int(p["N"]), -1
    for d in range(d0, m.n):
        if (p["wf"] and m.wd[d] == p["wf"] - 1) or not m.calm(p["vf"], d - 1):
            continue
        a = m.atr[d - 1]
        w = p["of"] if p["of"] >= 0 else -p["of"] * a                     # dollars, or a share of the day range
        u, v = m.dH[d - N:d].max() + w, m.dL[d - N:d].min() - w
        if m.dH[d] < u and m.dL[d] > v:
            continue
        cs, cl = p["sd"] <= 0 and m.trend(p["tf"], -1, d - 1), p["sd"] >= 0 and m.trend(p["tf"], 1, d - 1)
        bar = m.mod[m.ds[d]:m.de[d]] // T
        at = m.ds[d] + np.flatnonzero(np.r_[True, bar[1:] != bar[:-1]])    # each bar's first minute; the last bar may still be open
        c = m.c[at[1:] - 1]                                                # the closes of the finished bars
        x = m.at(d, p["xm"])
        end = x if x >= 0 else m.de[d]
        for y in (np.flatnonzero(((c[:-1] > u) & (c[1:] < u)) | ((c[:-1] < v) & (c[1:] > v))) + 1).tolist():
            i = int(at[y + 1])
            if not p["w0"] <= m.mod[i] < p["w1"] or i <= busy or i >= end:
                continue
            side = -1 if cs and c[y - 1] > u > c[y] else 1 if cl and c[y - 1] < v < c[y] else 0
            if not side:
                continue
            cs, cl = cs and side > 0, cl and side < 0
            ep = float(m.o[i])
            st, tg = levels(side, ep, a, p["sl"], p["tp"])
            if p["hk"]:
                r = b.held_trade(d, i, i, side, ep, st, tg, a, False, p["hk"])
                busy = len(m.t) if r is None else r[0]
            else:
                r = b.day_trade(d, i, i, side, ep, st, tg, a, False, p["xm"])
                busy = len(m.t) if r is None else r
    return b.out


def s10(m: Market, p: dict, d0: int) -> list:
    """Supertrend on bars of MCX hours: a flip is traded at the break of the flip bar (br) or at the next bar's open, stop and reverse."""
    bs, be, H, L, C, day = m.bars(int(p["T"]), True)
    z = m.kept(("st", p["T"], p["al"], p["mu"]), lambda: supertrend(H, L, C, int(p["al"]), p["mu"]))
    b, br = Book(m), bool(p["br"])
    pos, pend, lvl, ep, i, st, first, tg, last, a0 = 0, 0, 0.0, 0.0, 0, 0.0, 0.0, 0.0, 0, 0.0

    def close(j, q, why):
        nonlocal pos
        b.put(i, pos, ep, first, tg, a0, br, j, q, why, now=st)
        pos = 0

    q0 = int(np.searchsorted(bs, m.ds[d0] if d0 < m.n else len(m.t)))
    for q in range(max(q0, 2), len(bs)):
        k, e, d = int(bs[q]), int(be[q]), int(day[q])
        if pos and m.rest:                                                 # MCX is shut, Delta is not
            j, x, why, _ = walk(m, last, k, pos, ep, st, tg)
            if why:
                close(j, x, why)
        last = e
        if z[q - 1] != z[q - 2] and z[q - 2]:
            if z[q - 1] == pos:
                pend = 0
            else:
                pend, lvl = z[q - 1], float(H[q - 1] if z[q - 1] > 0 else L[q - 1])
        while k < e:
            hit, fill = -1, 0.0                                            # the reversal (or entry) of this bar
            if pend:
                if br:
                    hit, _, fill = stop_entry(m, k, e, lvl if pend > 0 else 0.0, lvl if pend < 0 else 0.0)
                else:
                    hit, fill = k, float(m.o[k])
            if pos:
                j, x, why, _ = walk(m, k, hit + 1 if hit >= 0 else e, pos, ep, st, tg)
                if why == STOP and j == hit and pend == -pos and (fill - st) * pos >= 0:
                    j, why = -1, None                                      # the reversal price comes first
                if why:
                    close(j, x, why)
                    if j != hit:
                        k = j + 1
                        continue
                elif hit < 0:
                    break
                else:
                    close(hit, fill, REVERSE)
            elif hit < 0:
                break
            s, pend, k = pend, 0, hit + 1
            if (not p["sd"] or s == p["sd"]) and m.trend(p["tf"], s, d - 1) and m.calm(p["vf"], d - 1):
                pos, ep, i, a0 = s, float(fill), hit, m.atr[d - 1]
                st, tg = levels(pos, ep, a0, p["sl"], p["tp"])
                first = st
                if br and same_minute(m, i, pos, st):
                    close(i, st, STOP)
    if pos:
        if m.rest:
            j, x, why, _ = walk(m, last, len(m.t), pos, ep, st, tg)
            if why:
                close(j, x, why)
                return b.out
        b.put(i, pos, ep, first, tg, a0, br, now=st)
    return b.out


RULES = {1: s1, 2: s2, 3: s3, 4: s4, 5: s5, 6: s6, 7: s7, 8: s8, 9: s9, 10: s10}


# -- a trade on Delta -------------------------------------------------------------------------------------------------------------------

def funding(m: Market, fund: tuple, side: int, t_in: int, t_out: int) -> tuple[np.ndarray, np.ndarray]:
    """(times, dollars an ounce received (+) or paid (-)) of every 4-hour exchange after t_in up to t_out, as CV.funding_paid."""
    times = np.arange((int(t_in) // CV.FUND_STEP_S + 1) * CV.FUND_STEP_S, int(t_out) + 1, CV.FUND_STEP_S, dtype=np.int64)
    rate = np.full(len(times), CV.FUND_RATE)
    if len(times) and fund is not None and len(fund[0]):
        j = np.searchsorted(fund[0], times, side="right") - 1
        ok = (j >= 0) & (times - np.asarray(fund[0], np.int64)[np.maximum(j, 0)] < CV.FUND_STEP_S)
        rate = np.where(ok, np.asarray(fund[1], float)[np.maximum(j, 0)], rate)
    px = m.o[np.clip(np.searchsorted(m.t, times), 0, len(m.t) - 1)]
    return times, -side * px * rate / 100.0


def priced(m: Market, x: dict, fund: tuple, lev: float = LEV) -> dict:
    """What a trade of the rules was worth on Delta, per ounce, and whether it was liquidated at `lev` times the account."""
    s, i, j, done = x["side"], x["i"], x["j"], x["why"] is not None
    slip = lambda q, order: CV.HALF + q * (CV.SLIP_STOP if order else CV.SLIP_MARKET)         # noqa: E731
    px = x["ep"] + s * slip(x["ep"], x["order"])
    t_in = int(m.t[i])
    end, why = (j, x["why"]) if done else (len(m.t) - 1, "open")
    stays = not done or x["close"]                                         # left (or marked) at the minute's close
    t_out = int(m.t[end]) + (60 if stays else 0)
    out = x["xp"] - s * slip(x["xp"], why == STOP or (why == REVERSE and x["order"])) if done else float(m.c[-1])
    times, paid = funding(m, fund, s, t_in, t_out)
    if lev > 1:                                                            # the worst price of every minute it was open
        b = end + 1 if stays or why == TARGET else end
        worst = m.l[i:b] if s > 0 else m.h[i:b]
        got = np.r_[0.0, np.cumsum(paid)][np.searchsorted(times, m.t[i:b], side="right")]
        gone = 1 + lev * ((s * (worst - px) + got) / px - CV.FEE) <= lev * MAINTENANCE * worst / px
        if gone.any():
            k = int(gone.argmax())
            q = px * (s + CV.FEE - got[k] / px - 1 / lev) / (s - MAINTENANCE)
            t = int(m.t[i + k])
            return {"t_in": t_in, "entry": px, "t_out": t, "mark_t": t, "exit": q, "why": LIQUIDATED, "gross": s * (q - px),
                    "net": -px / lev * (1 + 5e-6), "open": False}           # the whole margin (a hair more: nothing is left to trade with)
    gross = s * (out - px)
    net = gross - CV.FEE * (px + (out if done else 0.0)) + float(paid.sum())
    return {"t_in": t_in, "entry": px, "t_out": t_out if done else None, "mark_t": min(t_out, int(m.t[-1])), "exit": out, "why": why, "gross": gross,
            "net": net, "open": not done}


# -- the silver closes ---------------------------------------------------------------------------------------------------------------------

def _delta_silver(feeds, end: int) -> float | None:
    """The last price of Delta's SILVERUSD in the three hours before `end`."""
    import urllib.parse
    import urllib.request
    q = urllib.parse.urlencode({"resolution": "1m", "symbol": SILVER, "start": end - 3 * 3600, "end": end - 60})
    with urllib.request.urlopen(urllib.request.Request(f"{feeds.DELTA_API}/v2/history/candles?{q}", headers={"User-Agent": feeds.UA}), timeout=20) as r:
        rows = [(int(x["time"]), float(x["close"])) for x in json.load(r).get("result") or [] if float(x.get("volume") or 0) > 0]
    rows = [x for x in rows if end - 3 * 3600 <= x[0] < end]
    return max(rows)[1] if rows else None


def silver_closes(m: Market, feeds, path: Path) -> dict:
    """{trading day: silver at the close of gold's day} since the study's last day. Asked once when a day has closed, then kept: a stored
    price never changes. Without one from Delta, the day before's moved by COMEX silver."""
    have = {int(k): float(v) for k, v in json.loads(path.read_text()).items()} if path.exists() else {}
    new, prev = {}, None
    for d in range(m.W, m.n):
        day, end = int(m.D[d]), int(m.t[m.de[d] - 1]) + 60
        if day < int(m.seed["ratio_D"][-1]) or not m.over[d]:
            continue
        if day not in have:
            x = None
            try:
                x = _delta_silver(feeds, end)
            except Exception as exc:  # noqa: BLE001 - the other feed, or the next pass
                log.warning("silver %s: %s", day, exc)
            if x is None and prev is not None:
                t, c = feeds._read_cols(SILVER_BACKUP, feeds._ym(prev[1] - 6 * DAY), ("t", "c"))
                k = np.searchsorted(t, [prev[1], end]) - 1
                if k[0] >= 0 and t[k[1]] >= end - 3 * 3600:
                    x = have[prev[0]] * float(c[k[1]] / c[k[0]])
            if x is None:
                continue
            have[day] = new[day] = round(float(x), 6)
        prev = (day, end)
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({str(k): have[k] for k in sorted(have)}))
        tmp.replace(path)
    return have


# -- one pass ------------------------------------------------------------------------------------------------------------------------------

def seed() -> dict:
    with np.load(SEED) as z:
        return {k: z[k] for k in z.files}


class Pass:
    """The market once, then one account after another. The rules start flat on the first gold day that opens at `start_t` or later."""

    def __init__(self, m: Market, fund: tuple, start_t: int):
        self.m, self.fund, self.start_t = m, fund, start_t
        opens = [int(m.t[m.ds[d]]) - int(m.mod[m.ds[d]]) * 60 for d in range(m.W, m.n)]
        self.d0 = next((m.W + k for k, t in enumerate(opens) if t >= start_t), m.n)

    def run(self, v: Version, have: dict, late: float) -> tuple[list[dict], dict]:
        """(ledger documents, the last trade for the page). `have`: {the account's recorded trades: sealed?}. A sealed trade is left as it is;
        one the desk has not recorded yet is taken only on fresh minutes (entered at `late` or after)."""
        m, out, xs = self.m, [], RULES[v.no](self.m, v.p, self.d0)
        for x in xs:
            t = int(m.t[x["i"]])
            _id = f"{v.id}|{MARKET}|{MARKET}|{t}|{x['side']}"
            if have.get(_id) or (_id not in have and t < late):
                continue
            out.append(self.doc(v, _id, x))
        if not xs:
            return out, {}
        day, today = [int(m.t[x["i"]]) // DAY for x in xs], int(m.t[-1]) // DAY
        return out, {"last_t": int(m.t[xs[-1]["i"]]), "taken": True, "why": None, "today": day[-1] == today, "n_today": sum(d == today for d in day)}

    def doc(self, v: Version, _id: str, x: dict) -> dict:
        c = priced(self.m, x, self.fund)
        num = lambda q: None if q is None or not math.isfinite(q) else round(float(q), 6)       # noqa: E731
        day = lambda t: datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()         # noqa: E731
        unit = abs(c["entry"] - x["st"]) if x["st"] > 0 else x["atr"]                            # without a stop: the day range
        return {"_id": _id, "acct": v.id, "book": f"{v.id}|{MARKET}", "mkt": MARKET, "sym": MARKET, "variant": v.vid,
                "setup": "buy" if x["side"] > 0 else "sell", "side": x["side"], "date": day(c["t_in"]), "entry_t": c["t_in"], "exit_t": c["t_out"],
                "exit_date": day(c["mark_t"]), "entry": num(c["entry"]), "stop": num(x["now"]) if x["now"] > 0 else None,
                "target": num(x["tg"]) if x["tg"] > 0 else None, "exit": num(c["exit"]), "reason": c["why"], "unit": num(unit),
                "r_net": num(c["net"] / unit), "r_gross": num(c["gross"] / unit), "cost_r": num((c["gross"] - c["net"]) / unit), "open": c["open"],
                "last": num(self.m.c[-1]), "rank": None}


def open_pass(feeds, fund: tuple, path: Path, start_t: int) -> Pass | None:
    """The market up to the last stored minute, ready to run the accounts. `feeds`: the desk's feeds module, `path`: where silver.json is."""
    z = seed()
    t, o, h, l, c = feeds._read_cols(feeds.DELTA_STORES[MARKET], str(z["since"]), ("t", "o", "h", "l", "c"))
    if not len(t):
        return None
    m = Market(np.asarray(t, np.int64), *(np.asarray(x, float) for x in (o, h, l, c)), z)
    m.silver = silver_closes(m, feeds, path)
    return Pass(m, fund, start_t)
