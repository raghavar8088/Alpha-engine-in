"""Twelve NIFTY weekly-option strategies from YouTube videos on paper (catalog.NV; the owner's ask of 24 Dec 2026, on the table of
their backtest: "add these strategies too for the paper trading in the Premium Strategies module"). One lot (65) an order.

THE RULES are the originals of the study in D:/intraday_ai_data/btc484bt on the owner's PC (strats/sNNN_N.py, version V000): what
each video teaches, with its gaps filled as the study's "choices" say. Nothing is tuned, never tune it. The study ran 75 of them on
the exchange's real 1-minute option prices of 23 Dec 2024 - 17 Dec 2026. These twelve are its best of the last six months, picked
afterwards, so none is proven: only the days from settings.NV_START_T on test them.

ONE PASS, FORWARD. A book works through a session's minutes once, in order, and keeps what it must remember in DATA/nv/<id>.json (open
legs, waiting orders, what it did today). A minute is never looked at twice, so a candle or a quote corrected later cannot move a
trade, and a position held for days needs no replay.

THE PRICES are the app's recorded chain: a snapshot 2-7 seconds after every minute, ATM +-10 strikes, this week's expiry and the next.
Minute m is 09:15 + m. It opens on snapshot m and closes on snapshot m + 1, and what is known at its end is traded on that snapshot:
bought at the ask, sold at the bid (the study: the option's first price after the minute, less half a spread). A stop, a target or
a resting buy order on the option's own price fills at its level in the first minute that reached it. The recorder misses what
happens between two snapshots, so a minute's low and high come from NIFTY's own and the option's delta (REACH, which dw_scalps.py
fitted to the exchange's candles). A held leg whose strike has left the recorded ones is priced from the volatility of those that
are there, and while the recorder is down from its own last volatility ("price estimated"), as in the study. Angel One's option
charges by order. The margin a sold option needs is not modelled.

Numpy only. Nothing here can reach a broker."""

from __future__ import annotations

import json
import logging
import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

log = logging.getLogger("premium.nv")
IST = timezone(timedelta(hours=5, minutes=30))
LOT = 65
WAIT = 5                                         # snapshots an order may wait for a quote
SETTLE_S = 15                                    # a candle is read once its minute has been over for this long
REACH = (1.2, 0.3)
AUCTION = ("2026-08-03", "2026-12-04")           # NIFTY's prints from 15:15 on these days are the closing auction's: not used
FIXED = {(1, 26), (4, 14), (5, 1), (8, 15), (10, 2), (12, 25)}           # shut every year, whatever the published list covers


def mm(hhmm: int) -> int:
    """920 -> minute 5 (09:15 is minute 0)."""
    h, m = divmod(hhmm, 100)
    return h * 60 + m - 555


# ── indicators (the study's lib.py, value for value) ─────────────────────────────────────────────────────────────────

def rma(x, n):
    """Wilder's average, seeded with the mean of the first n values."""
    x = np.asarray(x, float)
    out, f = np.full_like(x, np.nan), np.flatnonzero(np.isfinite(x))
    if len(f) < n:
        return out
    j0, a = int(f[n - 1]), 1.0 / n
    s = float(np.mean(x[f[:n]]))
    out[j0] = s
    for i in range(j0 + 1, len(x)):
        v = x[i]
        if v == v:
            s = s + a * (v - s)
        out[i] = s
    return out


def sma(x, n):
    x = np.asarray(x, float)
    c = np.cumsum(np.insert(x, 0, 0.0))
    out = np.full_like(x, np.nan)
    if len(x) >= n:
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def bollinger(C, n, k):
    m = sma(C, n)
    s = np.sqrt(np.maximum(sma(np.asarray(C, float) ** 2, n) - m * m, 0.0))
    return m + k * s, m - k * s


def rsi(C, n=14):
    d = np.diff(np.asarray(C, float), prepend=np.nan)
    up, dn = rma(np.where(d > 0, d, 0.0), n), rma(np.where(d < 0, -d, 0.0), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(dn == 0, 100.0, 100.0 - 100.0 / (1.0 + up / dn))


def true_range(H, L, C):
    pc = np.roll(C, 1)
    pc[0] = C[0]
    return np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))


def supertrend(H, L, C, n, mult):
    """(the line, +1 while it is below the price and -1 while it is above), bar by bar."""
    a, hl2 = rma(true_range(H, L, C), n), (H + L) / 2.0
    up, dn = hl2 - mult * a, hl2 + mult * a
    N = len(C)
    d, fu, fd = np.ones(N), up.copy(), dn.copy()
    for i in range(1, N):
        if not np.isfinite(a[i]):
            continue
        fu[i] = max(up[i], fu[i - 1]) if (np.isfinite(fu[i - 1]) and C[i - 1] > fu[i - 1]) else up[i]
        fd[i] = min(dn[i], fd[i - 1]) if (np.isfinite(fd[i - 1]) and C[i - 1] < fd[i - 1]) else dn[i]
        d[i] = 1 if d[i - 1] == -1 and C[i] > fd[i - 1] else -1 if d[i - 1] == 1 and C[i] < fu[i - 1] else d[i - 1]
    return np.where(np.isfinite(a), np.where(d == 1, fu, fd), np.nan), d


def adx(H, L, C, n=14):
    upm, dnm = np.diff(H, prepend=np.nan), -np.diff(L, prepend=np.nan)
    pdm, mdm = np.where((upm > dnm) & (upm > 0), upm, 0.0), np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    tr = rma(true_range(H, L, C), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi, mdi = 100 * rma(pdm, n) / tr, 100 * rma(mdm, n) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    return rma(np.nan_to_num(dx), n)


# ── option arithmetic ────────────────────────────────────────────────────────────────────────────────────────────────

def _cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs(S, K, T, v, cp, r=0.0):
    """(price, delta) of a call or put."""
    sq = v * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * v * v) * T) / sq
    d2, df = d1 - sq, math.exp(-r * T)
    if cp == "C":
        return S * _cdf(d1) - K * df * _cdf(d2), _cdf(d1)
    return K * df * _cdf(-d2) - S * _cdf(-d1), _cdf(d1) - 1.0


def iv_delta(S, K, T, px, cp, r=0.0):
    """(implied volatility, delta) at that price; the lowest volatility when the price is under what it allows."""
    lo, hi = 0.01, 3.0
    p, d = bs(S, K, T, lo, cp, r)
    if px <= p:
        return lo, d
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if bs(S, K, T, mid, cp, r)[0] > px:
            hi = mid
        else:
            lo = mid
    v = 0.5 * (lo + hi)
    return v, bs(S, K, T, v, cp, r)[1]


def slip(p: float) -> float:
    return max(.05, .0015 * p)


def fees(bought: float, sold: float) -> float:
    """Angel One's option charges on one buy order and one sell order, in rupees of premium."""
    ex, sebi = (bought + sold) * .0003503, (bought + sold) * 1e-6
    return 40 + sold * .0015 + ex + sebi + bought * 3e-5 + .18 * (40 + ex + sebi)


def trading_days_left(day: str, exp: str, holidays) -> int:
    d, e, n = date.fromisoformat(day), date.fromisoformat(exp), 0
    while d < e:
        d += timedelta(days=1)
        n += d.weekday() < 5 and (d.month, d.day) not in FIXED and d.isoformat() not in holidays
    return n


# ── NIFTY ────────────────────────────────────────────────────────────────────────────────────────────────────────────

class Index:
    """NIFTY's sessions, [days, 375, open high low close], from a feeds.index_market series. Within a day a missing minute is flat at the
    last close; after the last known minute (`last`) of a running day there is nothing."""

    def __init__(self, m, today: str | None = None):
        self.dates = [str(x) for x in np.asarray(m.date).astype("datetime64[D]")]
        self.pos = {d: i for i, d in enumerate(self.dates)}
        n = len(self.dates)
        day = np.asarray(m.day, np.int64)
        base = np.asarray(m.date).astype("datetime64[D]").astype("datetime64[s]").astype(np.int64) + 9 * 3600 + 15 * 60 - 19800
        r = (np.asarray(m.t, np.int64) - base[day]) // 60
        ok = (r >= 0) & (r < 375)
        X = np.full((n, 375, 4), np.nan)
        for c, k in enumerate("ohlc"):
            X[day[ok], r[ok], c] = np.asarray(getattr(m, k), float)[ok]
        for i, d in enumerate(self.dates):
            if AUCTION[0] <= d <= AUCTION[1]:
                X[i, 360:] = np.nan
        have = np.isfinite(X[..., 3])
        self.last = np.array([int(np.flatnonzero(h)[-1]) if h.any() else -1 for h in have])
        j = np.maximum.accumulate(np.where(have, np.arange(375), -1), 1)
        for c in range(4):
            y = np.take_along_axis(X[..., 3 if c else 3], np.maximum(j, 0), 1)
            X[..., c] = np.where(have, X[..., c], np.where(j >= 0, y, np.nan))
        self.X = X
        for i, d in enumerate(self.dates):
            if d == today:
                X[i, self.last[i] + 1:] = np.nan
        self._memo: dict = {}

    def bars(self, tf: int) -> dict:
        """tf-minute candles from 09:15, session after session. The last ones of a running day are missing until they close."""
        if ("bars", tf) not in self._memo:
            X, a = self.X, np.arange(0, 375, tf)
            z = np.minimum(a + tf, 375) - 1
            with np.errstate(invalid="ignore"):
                H = np.stack([X[:, s:e + 1, 1].max(1) for s, e in zip(a, z)], 1)
                L = np.stack([X[:, s:e + 1, 2].min(1) for s, e in zip(a, z)], 1)
            C = X[:, z, 3]
            keep = np.isfinite(C).ravel()
            if np.any(~keep[:-1] & keep[1:]):                                    # only the end of the last day may be missing
                raise ValueError("NIFTY's minutes have a hole: no indicators")
            real = a[None, :] <= self.last[:, None]                              # False: after the day's last print
            self._memo["bars", tf] = {"O": X[:, a, 0].ravel()[keep], "H": H.ravel()[keep], "L": L.ravel()[keep], "C": C.ravel()[keep],
                                      "real": real.ravel()[keep], "n": len(a)}
        return self._memo["bars", tf]

    def memo(self, key, make: Callable):
        """make(), worked out once for this load of NIFTY's minutes."""
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def line(self, tf: int, what: str, *p):
        key = (what, tf) + p
        if key not in self._memo:
            b = self.bars(tf)
            self._memo[key] = {"st": lambda: supertrend(b["H"], b["L"], b["C"], *p)[1], "rsi": lambda: rsi(b["C"], *p),
                               "bb": lambda: bollinger(b["C"], *p), "adx": lambda: adx(b["H"], b["L"], b["C"], *p)}[what]()
        return self._memo[key]


# ── one session ──────────────────────────────────────────────────────────────────────────────────────────────────────

def slots(chain) -> tuple[int, np.ndarray]:
    """(09:15 of the chain's day, where each minute's snapshot is in it or -1)."""
    d = date.fromisoformat(chain.date)
    t0, at = int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp()), np.full(377, -1)
    for i, u in enumerate((np.asarray(chain.t) - t0) // 60):
        if 0 <= u < 377 and at[u] < 0:
            at[u] = i
    return t0, at


def traded(q: dict, at: np.ndarray, exp: str | None) -> np.ndarray:
    """Contracts of one expiry's options traded in each of the 375 minutes, calls and puts (NIFTY itself has no volume)."""
    v = np.zeros(375)
    for key, a in q.items():
        if key[0] == exp:
            c = np.where(at[:376] >= 0, a[np.maximum(at[:376], 0), 4], np.nan)
            c[0] = 0.0                                                  # the day's count starts at the open
            v += np.nan_to_num(np.maximum(np.diff(c), 0.0))
    return v


class Day:
    """One recorded session: `chain` (ze_opt.ChainDay), NIFTY's minutes, and what `session_before` says of the one before it.
    `upto`: the last minute that is over, with its candle and the snapshot after it."""

    def __init__(self, chain, index: Index, before: dict | None = None, holidays=(), now_t: float | None = None, closed: bool = True):
        self.date, self.q, self.before, self.closed = chain.date, chain.q, before, closed
        self.open_t, self.at = slots(chain)
        self.chain_t, self.chain_spot, self.chain_vix = chain.t, chain.spot, chain.vix
        self.exps = sorted(e for e in chain.exp if e >= chain.date)
        self.weekday = date.fromisoformat(chain.date).weekday()
        self.final = 359 if AUCTION[0] <= chain.date <= AUCTION[1] else 374                            # the last minute NIFTY has prints of its own
        self.left = trading_days_left(chain.date, self.exps[0], holidays) if self.exps else None        # 0 on the expiry day
        self.ix, self.i = index, index.pos.get(chain.date)
        have = np.flatnonzero(self.at >= 0)
        seen = int(have[-1]) - 1 if len(have) else -1
        self.known = int(index.last[self.i]) if self.i is not None else -1                             # NIFTY's last known minute
        self.upto = 374 if closed else min(seen, self.known)
        if now_t is not None and not closed:
            self.upto = min(self.upto, int((now_t - SETTLE_S - self.open_t) // 60) - 1)
        self.X = self._candles()
        self._fwd: dict = {}
        self._memo: dict = {}

    def _candles(self):
        """NIFTY's minutes; past its last candle the chain's own NIFTY quotes stand in, for exits only (`known`)."""
        X = self.ix.X[self.i].copy() if self.i is not None else np.full((375, 4), np.nan)
        sp = np.full(377, np.nan)
        ok = self.at >= 0
        sp[ok] = np.asarray(self.chain_spot, float)[self.at[ok]]
        last = float(X[self.known, 3]) if self.known >= 0 else np.nan
        for m in range(self.known + 1, 375):
            a, b = (x if np.isfinite(x) else last for x in (sp[m], sp[m + 1]))
            X[m] = (a, max(a, b), min(a, b), b)
            last = b if np.isfinite(b) else last
        return X

    def t_of(self, u: int) -> int:
        return int(self.chain_t[self.at[u]]) if u < 377 and self.at[u] >= 0 else self.open_t + 60 * u

    def spot(self, m: int) -> float:
        return float(self.X[m, 3])

    def nifty(self, u: int) -> float:
        """NIFTY at snapshot u."""
        return float(self.X[min(u, 375) - 1, 3]) if u > 0 else float(self.X[0, 0])

    @property
    def new_week(self) -> bool:
        """The first session after a weekly expiry."""
        b = self.before
        return bool(b and b["exp"]) and b["exp"] < self.date and (b["seen"] == b["date"] or b["exp"] == b["date"])

    def atm(self, m: int) -> int:
        return int(round(self.spot(m) / 50.0)) * 50

    def years(self, exp: str, u: int) -> float:
        """Time from snapshot u to 15:30 of the expiry day."""
        e = date.fromisoformat(exp)
        end = datetime(e.year, e.month, e.day, 15, 30, tzinfo=IST).timestamp()
        return max(end - self.open_t - 60 * u, 60.0) / (365.0 * 86400)

    # the chain
    def row(self, key, u: int):
        a = self.q.get(key)
        return a[self.at[u]] if a is not None and 0 <= u < 377 and self.at[u] >= 0 else None

    def quote(self, key, u: int):
        """(bid, ask) on snapshot u, or None without a two-sided quote."""
        r = self.row(key, u)
        return (float(r[1]), float(r[2])) if r is not None and 0 < r[1] <= r[2] else None

    def on_grid(self, key, u: int) -> bool:
        """The recorder still asks for this strike (it keeps ATM +-10)."""
        r = self.row(key, u)
        return r is not None and bool(np.isfinite(r[:3]).any())

    def price(self, key, u: int) -> float:
        """The last price on snapshot u, moved inside the quote when it is older than that; NaN without either."""
        r = self.row(key, u)
        if r is None:
            return math.nan
        q, p = self.quote(key, u), float(r[0])
        if q:
            return min(max(p, q[0]), q[1]) if p > 0 else (q[0] + q[1]) / 2
        return p if p > 0 else math.nan

    def memo(self, key, make: Callable):
        """make(), worked out once for this load of the session."""
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def vix(self, k: int) -> float:
        """India VIX at the end of minute k; NaN when unknown."""
        u = self.seen_at(k + 1)
        return float(self.chain_vix[self.at[u]]) if u is not None else math.nan

    def held_for(self, day: str) -> int:
        """Sessions from `day` to this one."""
        return sum(day < d < self.date for d in self.ix.dates[-30:]) + 1 if day < self.date else 0

    def seen_at(self, u: int) -> int | None:
        """The newest snapshot by minute u, at most 3 minutes old."""
        return next((v for v in range(u, max(u - 4, -1), -1) if self.at[v] >= 0), None)

    def by_premium(self, exp, cp, target: float, k: int, band: float | None = None, only: int = 0, steps: int = 8):
        """(strike, price) of the option within 8 strikes of ATM priced nearest `target` at the end of minute k. band: at most this share of
        `target` away; only: +1 not below it, -1 not above it."""
        u, atm, best = self.seen_at(k + 1), self.atm(k), None
        for K in range(atm - 50 * steps, atm + 50 * steps + 1, 50):
            p = self.price((exp, float(K), cp), u) if u is not None else math.nan
            if p == p and only * (p - target) >= 0 and (best is None or abs(p - target) < abs(best[1] - target)):
                best = (K, p)
        return None if best is None or (band is not None and abs(best[1] - target) > target * band) else best

    def by_delta(self, exp, cp, target: float, k: int):
        """The strike, ATM to 8 out of the money, whose delta is nearest `target` at the end of minute k."""
        u, atm, best = self.seen_at(k + 1), self.atm(k), None
        for j in range(9):
            K = atm + 50 * j if cp == "C" else atm - 50 * j
            p = self.price((exp, float(K), cp), u) if u is not None else math.nan
            if p == p:
                d = abs(abs(iv_delta(self.spot(k), K, self.years(exp, k + 1), p, cp, .065)[1]) - target)
                if best is None or d < best[0]:
                    best = (d, K)
        return None if best is None else best[1]

    def oi_change(self, exp, cp, k: int, n: int) -> float:
        """Open interest added since the session before, over ATM and the next n - 1 strikes out of the money; NaN if any is unknown."""
        u, atm, tot = self.seen_at(k + 1), self.atm(k), 0.0
        for j in range(n):
            K = atm + 50 * j if cp == "C" else atm - 50 * j
            a = self.q.get((exp, float(K), cp))
            was = self.before["oi"].get(f"{exp}|{K}|{cp}") if self.before else None
            if a is None or u is None or was is None:
                return math.nan
            now = a[:self.at[u] + 1, 3]
            now = now[np.isfinite(now)]
            if not len(now):
                return math.nan
            tot += float(now[-1]) - float(was)
        return tot

    def volume(self, m: int) -> float:
        """Contracts of this week's options traded in minute m, calls and puts."""
        return float(self.memo("vol", lambda: traded(self.q, self.at, self.exps[0]))[m])

    # prices for legs the recorder no longer has, and for what happened inside a minute
    def forward(self, exp, u: int) -> float:
        """The options' own NIFTY level: strike + call - put, the middle of the 5 strikes around NIFTY."""
        if (exp, u) not in self._fwd:
            s, out = self.nifty(u), []
            if np.isfinite(s):
                atm = int(round(s / 50.0)) * 50
                for K in range(atm - 100, atm + 101, 50):
                    c, p = self.quote((exp, float(K), "C"), u), self.quote((exp, float(K), "P"), u)
                    if c and p:
                        out.append(K + sum(c) / 2 - sum(p) / 2)
            self._fwd[exp, u] = float(np.median(out)) if out else s
        return self._fwd[exp, u]

    def estimate(self, key, u: int) -> float:
        """A price for a strike off the recorded ones: the volatility of the strikes that are there, carried on in a straight line through
        the outermost three (never falling outwards, at most 1.5 times the edge's); in the money by put-call parity."""
        exp, K, cp = key
        F, T = self.forward(exp, u), self.years(exp, u)
        value = max((F - K) if cp == "C" else (K - F), 0.0)
        iv = {}
        for (e, k2, c2), _ in self.q.items():
            if e == exp and c2 == ("C" if k2 >= F else "P") and (q := self.quote((e, k2, c2), u)) and sum(q) >= 1.0:
                iv[k2] = iv_delta(F, k2, T, sum(q) / 2, c2)[0]
        if not iv or not np.isfinite(F):
            return max(value, .05) if np.isfinite(value) else math.nan
        ks = np.array(sorted(iv))
        v = np.array([iv[x] for x in ks])
        cap = math.inf
        out = "C" if K >= F else "P"
        if ks[0] <= K <= ks[-1]:
            w = float(np.interp(K, ks, v))
        else:
            hi = K > ks[-1]
            e = v[::-1][:3] if hi else v[:3]                                    # the edge first
            g = [e[0] - e[1], e[1] - e[2], (e[0] - e[2]) / 2] if len(e) == 3 else [0.0]
            g = max(float(np.median(g)), 0.0)
            fit = float(np.median(e + g * np.arange(len(e))))
            edge = float(ks[-1] if hi else ks[0])
            w = min(fit + g * abs(K - edge) / 50, 1.5 * fit)
            if (out == "C") == hi:                                              # further out never costs more than the edge
                cap = bs(F, edge, T, max(fit, .01), out)[0]
        otm = max(min(bs(F, K, T, max(w, .01), out)[0], cap), 0.0)
        return max(otm if cp == out else otm + value, .05)

    def worth(self, x: dict, u: int) -> tuple[float, bool]:
        """(price, estimated) of a held leg on snapshot u. While the recorder is down: its own last volatility (x["seen"]), NIFTY now."""
        key = key_of(x)
        p = self.price(key, u)
        if p == p:
            return p, False
        if self.at[u] >= 0:
            return (math.nan, False) if self.on_grid(key, u) else (self.estimate(key, u), True)
        if not x.get("seen") or not np.isfinite(self.nifty(u)):
            return math.nan, False
        p0, F0, T0, S0 = x["seen"]
        return max(bs(self.nifty(u) + F0 - S0, x["K"], self.years(x["exp"], u), iv_delta(F0, x["K"], T0, p0, x["cp"])[0], x["cp"])[0], .05), True

    def reach(self, x: dict, m: int):
        """(first, low, high) the contract is taken to have traded at in minute m, or None."""
        key = key_of(x)
        a, b = (self.worth(x, u)[0] for u in (m, m + 1))
        if a != a and b != b:
            return None
        a, b = a if a == a else b, b if b == b else a
        lo, hi = min(a, b), max(a, b)
        o, h, l, c = (float(x) for x in self.X[m])
        F = self.forward(key[0], m if self.at[m] >= 0 else m + 1)
        if np.isfinite((o, h, l, c, F)).all():
            dl = iv_delta(F, key[1], self.years(key[0], m), a, key[2])[1]
            far = [(a + dl * (x - o) + b + dl * (x - c)) / 2 for x in (l, h)]
            lo, hi = lo - REACH[0] * max(lo - min(far), 0) - REACH[1], hi + REACH[0] * max(max(far) - hi, 0) + REACH[1]
        return a, max(lo, .05), hi


def last_candles(chain, exps: list, n: int = 40) -> dict:
    """{contract: the first and the last price of each of the last n minutes in which it traded} for the expiries given."""
    at, out = slots(chain)[1], {}
    for (e, K, cp), a in chain.q.items():
        if e in exps:
            p, v = (np.where(at[:376] >= 0, a[np.maximum(at[:376], 0), c], np.nan) for c in (0, 4))
            with np.errstate(invalid="ignore"):
                m = np.flatnonzero((np.diff(v) > 0) & (p[:-1] > 0) & (p[1:] > 0))[-n:]
            out[f"{e}|{int(K)}|{cp}"] = [[round(float(p[j]), 2), round(float(p[j + 1]), 2)] for j in m]
    return out


def closing(chain) -> dict:
    """What the next session needs from this one: its nearest expiry, every contract's last open interest, the options' volume by minute, and
    the last candles of the two nearest expiries."""
    exps = sorted(e for e in chain.exp if e >= chain.date)
    oi = {}
    for (e, K, cp), a in chain.q.items():
        x = a[:, 3][np.isfinite(a[:, 3])]
        if len(x):
            oi[f"{e}|{int(K)}|{cp}"] = float(x[-1])
    return {"date": chain.date, "seen": chain.date, "exp": exps[0] if exps else None, "oi": oi,
            "vol": traded(chain.q, slots(chain)[1], exps[0] if exps else None).tolist(), "px": last_candles(chain, exps[:2])}


# ── one book ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def leg(cp: str, K: float, exp: str, side: int, stop=None, gain=None, tag: str = "", trail=None) -> dict:
    """stop: % of the fill price against the leg; gain: points for it; either may be ("pct", %), ("pts", points) or ("at", price) instead.
    trail (bought legs): (start, distance), a stop that follows the best price at a minute's end once that is `start` points above the fill;
    the distance in points or ("pct", % of the fill)."""
    return {"cp": cp, "K": float(K), "exp": exp, "side": side, "sl": stop, "tp": gain, "tag": tag, "tr": trail}


def level(spec, unit: str, px: float, way: int) -> float | None:
    """The price of a leg's stop or target for a fill at px, above it (way +1) or below it (-1)."""
    if not spec:
        return None
    kind, v = spec if isinstance(spec, (list, tuple)) else (unit, spec)
    return v if kind == "at" else px * (1 + way * v / 100) if kind == "pct" else px + way * v


def key_of(x: dict) -> tuple:
    return x["exp"], x["K"], x["cp"]


def net_of(x: dict, end: float, lots: int = 1) -> tuple[float, float]:
    """(rupees before charges, charges) of a leg closed at `end`."""
    n, s = LOT * lots, x["side"]
    return s * (end - x["in"]) * n, fees((x["in"] if s > 0 else end) * n, (end if s > 0 else x["in"]) * n)


class Book:
    """One strategy's position, worked forward minute by minute. A position ("group") is one or more legs opened together:
      istop / itgt   out when NIFTY touches the level;       cstop   out on a 1-minute NIFTY close beyond it;
      bstop          (minutes, level): out on the close beyond it of a NIFTY candle of that many minutes from 09:15;
      flip           (minutes, n, multiple): out when that Supertrend turns against `view`;
      x              what the rule's own exit (Rule.out) needs to know;
      xmin, until    the time exit: snapshot xmin of the entry day ("day"), of the session after it ("next"), of the expiry day ("expiry")
                     or of the nth session after it (a number; an expiry before that ends it at 15:29)."""

    def __init__(self, rule: "Rule", state: dict | None = None, start_t: float = 0, cut_t: float = 0):
        self.rule, self.start_t, self.cut_t = rule, start_t, cut_t
        self.s = state or {"day": "", "done": -1, "over": True, "mem": {}, "groups": [], "fate": {}}
        self.s.setdefault("keep", {})

    # what a rule may ask
    @property
    def mem(self) -> dict:
        """What the rule remembers until the session ends."""
        return self.s["mem"]

    @property
    def keep(self) -> dict:
        """What it remembers from session to session."""
        return self.s["keep"]

    @property
    def fills(self) -> int:
        """Positions taken today."""
        return self.mem.get("fills", 0)

    @property
    def busy(self) -> bool:
        return any(not g.get("shut") for g in self.s["groups"])

    def free(self, k: int) -> bool:
        """Flat, and minute k is not older than the last exit."""
        return not self.busy and k >= self.mem.get("free", 0)

    def holds(self, cp: str) -> bool:
        return any(x["cp"] == cp and x.get("in") is not None and x.get("out") is None for g in self.s["groups"] for x in g["legs"])

    def waits(self, cp: str) -> bool:
        """That side is held, or its order is on the way."""
        return any(x["cp"] == cp and x.get("out") is None for g in self.s["groups"] if not g.get("shut") for x in g["legs"])

    def stopped(self, D: Day, k: int, cp: str) -> bool:
        """That side's own stop was hit in minute k."""
        return any(x["cp"] == cp and x.get("out_day") == D.date and x["out_u"] == k + 1 and x["why"].startswith(("stop", "trailing stop"))
                   for g in self.s["groups"] for x in g["legs"])

    def open(self, D: Day, k: int, legs: list, say: str, view: int = 0, xmin: int = 360, until: str | int = "day", **out) -> None:
        """Order a position from what is known at the end of minute k."""
        self.saw(D, k)
        self.s["groups"].append({"day": D.date, "k": k, "legs": legs, "say": say, "view": view, "xmin": xmin, "until": until,
                                 "istop": None, "itgt": None, "cstop": None, "flip": None, **out})

    def rest(self, D: Day, k: int, cp: str, K: float, exp: str, above: float, last: int, xmin: int, say: str, stop=None, gain=None, trail=None,
             one: bool = False) -> None:
        """Leave a buy order at the exchange from the end of minute k through minute `last`: bought when the option trades at `above`, sold by
        snapshot xmin of the day; one: the first of the orders to be filled cancels the others."""
        if D.t_of(k + 1) < self.cut_t:
            return self.saw(D, k, "the desk saw it too late")
        return self.mem.setdefault("rest", []).append({
            "cp": cp, "K": float(K), "exp": exp, "level": round(above, 2), "from": k + 1, "until": last, "sl": stop, "tp": gain, "tr": trail,
            "xmin": xmin, "hold": "day", "one": one, "tag": "", "say": say})

    def saw(self, D: Day, k: int, why: str | None = None) -> None:
        """The rule's setup came at the end of minute k (for the page); why: it was not taken."""
        f = self.s["fate"]
        f.update(n_today=(f.get("n_today") or 0) + 1, last_t=D.t_of(k + 1), today=True, taken=False, why=why or "waiting for a quote")

    # the session
    def work(self, D: Day) -> None:
        """Every minute of the session not worked through yet."""
        s = self.s
        if s["day"] > D.date or (s["day"] == D.date and s["over"]):
            return
        if s["day"] != D.date:
            s.update(day=D.date, done=-1, over=False, mem={}, fate={})
        for m in range(s["done"] + 1, D.upto + 1):
            self._minute(D, m)
            s["done"] = m
        if D.closed:
            for g in s["groups"]:
                if not g.get("shut") and g["legs"][0].get("in") is None:
                    self._drop(g, "no quote to trade at")
                elif g.get("why"):
                    self._close(D, g, 375, last=True)
            s["over"] = True

    def _minute(self, D: Day, m: int) -> None:
        u = m + 1
        held = [g for g in self.s["groups"] if not g.get("shut") and g["legs"][0].get("in") is not None]
        for g in held:
            if not self._gone(D, g):
                self._orders(D, g, m)
                if not g.get("why"):
                    g["why"] = self._reason(D, g, m)
                    g["due"] = u
        for g in held:
            if g.get("why") and not g.get("shut"):
                self._close(D, g, u)
        self._resting(D, m)
        if D.t_of(u) >= self.start_t and m <= D.known:
            self.rule.at(self, D, m)
        for g in self.s["groups"]:
            if not g.get("shut") and g["legs"][0].get("in") is None:
                self._fill(D, g, u)
            for x in g["legs"]:
                if x.get("in") is None or x.get("out") is not None:
                    continue
                if (p := D.price(key_of(x), u)) == p:
                    x["seen"] = [p, D.forward(x["exp"], u), D.years(x["exp"], u), D.nifty(u)]
                self._follow(x, p if p == p or not x.get("tr") else D.worth(x, u)[0])

    def _fill(self, D: Day, g: dict, u: int) -> None:
        """All legs at once on the first snapshot that quotes every one of them."""
        if D.date != g["day"] or u > g["k"] + WAIT or (g["until"] == "day" and u >= g["xmin"]):
            return self._drop(g, "no quote to trade at")
        qs = [D.quote(key_of(x), u) for x in g["legs"]]
        if not all(qs):
            return None
        if D.t_of(u) < self.cut_t:
            return self._drop(g, "the desk saw it too late")
        for x, q in zip(g["legs"], qs):
            self._in(D, x, u, q[1] if x["side"] > 0 else q[0])
        self.mem["fills"] = self.fills + 1
        self.s["fate"].update(taken=True, why=None)

    def _in(self, D: Day, x: dict, u: int, px: float) -> None:
        s = x["side"]
        stop, goal = level(x["sl"], "pct", px, -s), level(x["tp"], "pts", px, s)
        x.update({"in": px, "in_u": u, "in_t": D.t_of(u), "in_day": D.date, "mark": px, "best": px, "risk": abs(stop - px) if stop else None,
                  "stop": round(stop, 2) if stop else None, "tgt": round(goal, 2) if goal else None})
        self._follow(x, px)
        x["moved"] = False

    @staticmethod
    def _follow(x: dict, p: float) -> None:
        """The leg's best price at a minute's end, and the trailing stop behind it."""
        if p == p:
            x["best"] = max(x.get("best", x["in"]), p) if x["side"] > 0 else min(x.get("best", x["in"]), p)
        if x.get("tr"):
            start, far = x["tr"]
            far = x["in"] * far[1] / 100 if isinstance(far, (list, tuple)) else far
            if x["best"] - x["in"] >= start and round(x["best"] - far, 2) > (x["stop"] or 0.0):
                x["stop"], x["moved"] = round(x["best"] - far, 2), True

    def _drop(self, g: dict, why: str) -> None:
        g["shut"] = True
        self.s["fate"].update(taken=False, why=why)

    def _out(self, D: Day, g: dict, x: dict, u: int, px: float, why: str, est: bool = False) -> None:
        x.update({"out": max(px, 0.0), "out_u": u, "out_t": D.t_of(u), "out_day": D.date, "why": why + (" (price estimated)" if est else "")})
        for o in self.mem.get("rest", []):                                    # that side may be bought again from the next minute
            if o["cp"] == x["cp"]:
                o["from"] = max(o["from"], u if why in ("stop", "trailing stop", "target") else u + 1)
        if all(y.get("out") is not None for y in g["legs"]):
            g["shut"] = True
            made = sum(a - b for a, b in (net_of(y, y["out"]) for y in g["legs"]))
            self.mem["lost"] = self.mem.get("lost", 0) + 1 if made <= 0 else 0                                       # losing positions in a row today

    def _orders(self, D: Day, g: dict, m: int) -> None:
        """The legs' own stops and targets, resting at the exchange, against what minute m traded at. The stop counts first."""
        for x in g["legs"]:
            if x.get("out") is not None or not (x["stop"] or x["tgt"]) or (x["in_day"] == D.date and x["in_u"] > m):
                continue
            r = D.reach(x, m)
            if r is None:
                continue
            first, lo, hi = r
            q = D.quote(key_of(x), m) or D.quote(key_of(x), m + 1)
            s, gap = x["side"], max(slip(first), q[1] - q[0] if q else 0.0)
            est = not (D.on_grid(key_of(x), m) or D.on_grid(key_of(x), m + 1))
            if x["stop"] and (lo <= x["stop"] if s > 0 else hi >= x["stop"]):
                at = min(first, x["stop"]) if s > 0 else max(first, x["stop"])
                self._out(D, g, x, m + 1, at - s * gap, "trailing stop" if x.get("moved") else "stop", est)
            elif x["tgt"] and (hi >= x["tgt"] + .05 if s > 0 else lo <= x["tgt"] - .05):
                self._out(D, g, x, m + 1, max(first, x["tgt"]) if s > 0 else min(first, x["tgt"]), "target", est)
            if x.get("out") is not None:
                self.mem.update(free=max(self.mem.get("free", 0), m), ended=x["why"].split(" (")[0])

    def _reason(self, D: Day, g: dict, m: int) -> str | None:
        """Why the position is over at the end of minute m."""
        if g.get("shut"):
            return None
        until, ends = g["until"], D.date == g["legs"][0]["exp"]
        if isinstance(until, int):
            n = D.held_for(g["day"])
            due = g["xmin"] if n == until else 0 if n > until else 374 if ends else None
        else:
            due = g["xmin"] if (until == "day" and D.date == g["day"]) or (until == "next" and D.date > g["day"]) or (until == "expiry" and ends) \
                else 0 if until == "day" else None
        _, h, l, c = (float(x) for x in D.X[m])
        if (g["day"] != D.date or g["legs"][0]["in_u"] <= m) and (due is None or m < due):
            v = g["view"]
            if g["istop"] is not None and (l <= g["istop"] if v > 0 else h >= g["istop"]):
                return "stop"
            if g["itgt"] is not None and (h >= g["itgt"] if v > 0 else l <= g["itgt"]):
                return "target"
            if g["cstop"] is not None and (c < g["cstop"] if v > 0 else c > g["cstop"]):
                return "stop"
            if g.get("bstop") and (m + 1) % g["bstop"][0] == 0 and (c < g["bstop"][1] if v > 0 else c > g["bstop"][1]):
                return "stop"
            if g["flip"] and m <= D.known and (m + 1) % g["flip"][0] == 0 and \
                    D.ix.line(g["flip"][0], "st", *g["flip"][1:])[self.bar(D, g["flip"][0], m)] == -v:
                return "Supertrend turned"
            if self.rule.out and (why := self.rule.out(self, D, g, m)):
                return why
        return "time" if due is not None and m + 1 >= due else None

    @staticmethod
    def bar(D: Day, tf: int, k: int) -> int:
        """The number of the tf-minute candle that ends with minute k."""
        return D.i * D.ix.bars(tf)["n"] + k // tf

    @staticmethod
    def _value(D: Day, x: dict, u: int) -> tuple[float, bool]:
        """(what closing the leg gets on snapshot u, estimated); NaN while nobody quotes it."""
        key, s = key_of(x), x["side"]
        r = D.row(key, u)
        if r is not None and not r[1] > r[2]:
            if (r[1] if s > 0 else r[2]) > 0:
                return float(r[1] if s > 0 else r[2]), False
            if s > 0 and r[2] > 0:                                            # sellers only: nobody bids for it
                return 0.0, False
        if D.at[u] >= 0 and not D.on_grid(key, u):                            # the strike has left the recorded ones
            p = D.estimate(key, u)
            return max(p - s * slip(p), 0.0), True
        return math.nan, False

    def _close(self, D: Day, g: dict, u: int, last: bool = False) -> None:
        """Sell what was bought and buy back what was sold, on snapshot u or the first after it with a quote."""
        for x in g["legs"]:
            if x.get("out") is not None:
                continue
            px, est = self._value(D, x, u)
            if px != px:
                if not (last or u - g["due"] >= WAIT - 1):
                    continue
                p = D.worth(x, u)[0]                                          # no quote for minutes: an estimate, else its last value
                px, est = max(p - x["side"] * slip(p), 0.0) if p == p else x["mark"], True
            self._out(D, g, x, u, px, g["why"], est)
            self.mem.update(free=max(self.mem.get("free", 0), u), ended=g["why"])

    def _gone(self, D: Day, g: dict) -> bool:
        """A leg whose expiry passed while nothing was recorded is worth what NIFTY's last close of that day made it."""
        late = [x for x in g["legs"] if x.get("out") is None and x["exp"] < D.date]
        for x in late:
            i = D.ix.pos.get(x["exp"])
            c = float(D.ix.X[i, D.ix.last[i], 3]) if i is not None else math.nan
            v = max((c - x["K"]) if x["cp"] == "C" else (x["K"] - c), 0.0) if c == c else x["mark"]
            self._out(D, g, x, 0, v, "expired", True)
        return bool(late)

    def _resting(self, D: Day, m: int) -> None:
        """Buy orders resting at the exchange above the price (mem["rest"]), each side once, and not while that side is still held."""
        for o in self.mem.get("rest", []):
            if o.get("done") or m < o["from"] or self.holds(o["cp"]):
                continue
            if m > o["until"]:
                o["done"] = True
                continue
            key = key_of(o)
            r = D.reach(o, m) if D.on_grid(key, m) or D.on_grid(key, m + 1) else None
            if r is None or r[2] < o["level"]:
                continue
            o["done"] = True
            q = D.quote(key, m) or D.quote(key, m + 1)
            gap = max(slip(o["level"]), q[1] - q[0] if q else 0.0)
            x = leg(o["cp"], o["K"], o["exp"], 1, o["sl"], o["tp"], o["tag"], o.get("tr"))
            self._in(D, x, m + 1, round(max(r[0], o["level"]) + gap, 2))
            self.saw(D, m)
            self.s["fate"].update(taken=True, why=None)
            self.mem["fills"] = self.fills + 1
            g = {"day": D.date, "k": m, "legs": [x], "say": o["say"], "view": 1 if o["cp"] == "C" else -1, "xmin": o["xmin"],
                 "until": o.get("hold", "next"), "istop": None, "itgt": None, "cstop": None, "flip": None}
            self.s["groups"].append(g)
            p = D.price(key, m + 1)                                           # bought and already back through its stop within the minute
            if x["stop"] and p <= x["stop"]:
                self._out(D, g, x, m + 1, x["stop"] - gap, "stop")
                self.mem.update(free=max(self.mem.get("free", 0), m), ended="stop")
            if o.get("one"):
                for y in self.mem["rest"]:
                    y["done"] = True

    # the ledger
    def mark(self, D: Day) -> None:
        """Value the open legs at what closing them would get on the newest snapshot worked through."""
        for g in self.s["groups"]:
            for x in g["legs"]:
                if x.get("in") is not None and x.get("out") is None:
                    px = (self._value(D, x, u)[0] for u in range(min(self.s["done"] + 1, 376), -1, -1))
                    x["mark"] = next((round(p, 2) for p in px if p == p), x["mark"])

    def docs(self, market: str, acct: str | None = None, lots: int = 1) -> list[dict]:
        """Ledger documents of an account, one a leg: always `lots` lots, r_net carrying their exact charges."""
        out, acct, n_q = [], acct or self.rule.id, LOT * lots
        for g in self.s["groups"]:
            for n, x in enumerate(g["legs"], 1):
                if x.get("in") is None:
                    continue
                is_open, s = x.get("out") is None, x["side"]
                end = x["mark"] if is_open else x["out"]
                gross, fee = net_of(x, end, lots)
                unit = x["in"] if s > 0 else x.get("risk") or x["in"] * 2.0                          # at risk: the premium, or to the stop
                unit = round(max(unit, .05), 4)                                                  # (no stop: to three times the price)
                sym = f"NIFTY {datetime.strptime(x['exp'], '%Y-%m-%d').strftime('%d%b%y').upper()} {int(x['K'])} {x['cp']}E"
                out.append({
                    "_id": f"{acct}|{market}|{sym}|{x['in_t']}|{s}", "acct": acct, "book": f"{acct}|{market}",
                    "mkt": market, "sym": sym, "variant": "V0", "side": s, "date": x["in_day"], "entry_t": x["in_t"],
                    "setup": g["say"] + (f" · {x['tag']}" if x["tag"] else "") + (f" · leg {n} of {len(g['legs'])}" if len(g["legs"]) > 1 else ""),
                    "exit_t": None if is_open else x["out_t"], "exit_date": self.s["day"] if is_open else x["out_day"],
                    "entry": round(x["in"], 2), "stop": x["stop"], "target": x["tgt"], "exit": round(end, 2),
                    "reason": "open" if is_open else x["why"], "unit": unit, "fixed_qty": n_q,
                    "r_net": (gross - fee) / unit / n_q, "r_gross": gross / unit / n_q, "cost_r": fee / unit / n_q, "open": is_open, "last": round(x["mark"], 2),
                    "rank": None})
        return out

    def signal(self, today: str) -> dict:
        """The book's last setup, for the page (runner.LAST_SIGNALS)."""
        f = self.s["fate"] if self.s["day"] == today else {}
        return {"n_today": f.get("n_today") or 0, "last_t": f.get("last_t"), "today": bool(f), "taken": f.get("taken"), "why": f.get("why")}

    # between cycles
    def next_day(self, first: str) -> str:
        """The first session it has not finished."""
        d = self.s["day"]
        return max(first, (date.fromisoformat(d) + timedelta(days=1)).isoformat() if self.s["over"] else d) if d else first

    def save(self, folder: Path) -> None:
        """Keep its place, without the positions that are over (the ledger has them)."""
        self.s["groups"] = [g for g in self.s["groups"] if not g.get("shut")]
        save_json(folder / f"{self.rule.id}.json", self.s)


# ── the rules ────────────────────────────────────────────────────────────────────────────────────────────────────────
# at(book, day, k): what the rule does with what is known at the end of minute k.

def _side(s: int) -> str:
    return "C" if s > 0 else "P"


def dd_nifty(b: Book, D: Day, k: int) -> None:
    """293-1: the four indicators on 5-minute candles agree."""
    if k % 5 != 4 or k >= mm(1500) or not b.free(k):
        return
    j, C = b.bar(D, 5, k), D.ix.bars(5)["C"]
    (up, lo), r, d = D.ix.line(5, "bb", 20, 2.0), D.ix.line(5, "rsi", 14), D.ix.line(5, "st", 10, 3.0)
    h0, l0, c0 = _day_before(D)
    P = (h0 + l0 + c0) / 3.0
    s = 1 if d[j] == 1 and r[j] > 70 and C[j] > up[j] and C[j] > 2 * P - l0 else \
        -1 if d[j] == -1 and r[j] < 30 and C[j] < lo[j] and C[j] < 2 * P - h0 else 0
    if s and (got := D.by_premium(D.exps[0], _side(s), D.spot(k) / 100.0, k)):
        b.open(D, k, [leg(_side(s), got[0], D.exps[0], 1)], f"Supertrend, RSI, pivot and band all {'up' if s > 0 else 'down'}", s, flip=(5, 10, 3.0))


def _day_before(D: Day) -> tuple:
    """NIFTY's high, low and close of the session before."""
    if D.i == 0:
        return (math.nan,) * 3
    x, n = D.ix.X[D.i - 1], int(D.ix.last[D.i - 1])
    return float(x[:n + 1, 1].max()), float(x[:n + 1, 2].min()), float(x[n, 3])


def new_week(kind: str) -> Callable:
    """196-1, 196-2, 196-3: sold at 09:20 on the first session after an expiry, held to 15:15 on the expiry day, no stop."""
    def at(b: Book, D: Day, k: int) -> None:
        if k != mm(920) - 1 or b.busy or not D.new_week:
            return
        e, atm = D.exps[0], D.atm(k)
        if kind == "straddle":
            return b.open(D, k, [leg("C", atm, e, -1), leg("P", atm, e, -1)], "New week: ATM call and put sold", until="expiry")
        c, p = D.by_delta(e, "C", .30, k), D.by_delta(e, "P", .30, k)
        if c is None or p is None:
            return b.saw(D, k, "no price to choose the strikes by")
        legs = [leg("C", c, e, -1), leg("P", p, e, -1)]
        if kind == "condor":
            wc, wp = max(D.by_delta(e, "C", .10, k), c + 50), min(D.by_delta(e, "P", .10, k), p - 50)
            if wc > atm + 400 or wp < atm - 400:
                return b.saw(D, k, "no strike left for the hedge")
            legs = [leg("C", c, e, -1, tag="sold"), leg("P", p, e, -1, tag="sold"), leg("C", wc, e, 1, tag="hedge"), leg("P", wp, e, 1, tag="hedge")]
        return b.open(D, k, legs, "New week: 0.30-delta call and put sold", until="expiry")
    return at


def oi_shift(b: Book, D: Day, k: int) -> None:
    """452-1: the side that gained more open interest since yesterday is sold at 09:30."""
    if k != mm(930) - 1:
        return
    c, p = D.oi_change(D.exps[0], "C", k, 3), D.oi_change(D.exps[0], "P", k, 3)
    if c != c or p != p or c == p:
        return b.saw(D, k, "yesterday's open interest is not known" if c != c or p != p else "both sides gained the same")
    cp = "C" if c > p else "P"
    b.open(D, k, [leg(cp, D.atm(k), D.exps[0], -1, stop=50)], f"{'Calls' if cp == 'C' else 'Puts'} gained more open interest", 1 if cp == "P" else -1, mm(1500))


def straddle_920(b: Book, D: Day, k: int) -> None:
    """385-1: the ATM call and put sold at 09:20, a 30% stop on each."""
    if k == mm(920) - 1:
        K, e = D.atm(k), D.exps[0]
        b.open(D, k, [leg("C", K, e, -1, stop=30), leg("P", K, e, -1, stop=30)], "9:20 straddle sold", xmin=mm(1520))


def first_hour(b: Book, D: Day, k: int) -> None:
    """265-1: the first 1-minute close beyond the first hour's range, filled before 12:00."""
    if k < 60 or k + 1 >= mm(1200) or b.mem.get("used"):
        return
    hi, lo, c = float(D.X[:60, 1].max()), float(D.X[:60, 2].min()), D.spot(k)
    if not hi > lo or not (hi - lo) / float(D.X[0, 0]) * 100.0 > 0.5:
        return
    s = 1 if c > hi else -1 if c < lo else 0
    if s:
        b.mem["used"] = True
        b.open(D, k, [leg(_side(s), D.atm(k), D.exps[0], 1)], f"First-hour range {lo:,.0f}-{hi:,.0f} broken {'up' if s > 0 else 'down'}", s, mm(1529),
               cstop=lo if s > 0 else hi)


def rule_940(b: Book, D: Day, k: int) -> None:
    """306-1: on the expiry day and the day before (never a Friday), what 09:40 says is sold, with a hedge 400 points out."""
    if k != mm(940) - 1 or D.weekday == 4 or D.left not in (0, 1):
        return
    X, V = D.X, [sum(D.volume(m) for m in range(5 * j, 5 * j + 5)) for j in range(5)]
    tp = [(float(X[5 * j:5 * j + 5, 1].max()) + float(X[5 * j:5 * j + 5, 2].min()) + float(X[5 * j + 4, 3])) / 3.0 for j in range(5)]
    c, p = D.oi_change(D.exps[0], "C", k, 3), D.oi_change(D.exps[0], "P", k, 3)
    if c != c or p != p or not sum(V) > 0:
        return b.saw(D, k, "yesterday's open interest is not known" if sum(V) > 0 else "no option volume yet")
    dv = D.spot(k) - sum(x * v for x, v in zip(tp, V)) / sum(V)
    vb, ob = (dv > 0) - (dv < 0), (p > c) - (c > p)                                # more put interest: up
    K, e, view = D.atm(k), D.exps[0], ob if ob and ob == vb else 0
    if view < 0:
        legs, say = [leg("C", K, e, -1, 70, tag="sold"), leg("C", K + 400, e, 1, tag="hedge")], "9:40: open interest and VWAP both down"
    elif view > 0:
        legs, say = [leg("P", K, e, -1, 70, tag="sold"), leg("P", K - 400, e, 1, tag="hedge")], "9:40: open interest and VWAP both up"
    else:
        legs = [leg("C", K, e, -1, 50, tag="sold"), leg("P", K, e, -1, 50, tag="sold"), leg("C", K + 400, e, 1, tag="hedge"), leg("P", K - 400, e, 1, tag="hedge")]
        say = "9:40: open interest and VWAP disagree"
    b.open(D, k, legs, say, view, mm(1520))


def oversold_put(b: Book, D: Day, k: int) -> None:
    """107-3: a 3-minute close under the lower band, S1 and the Supertrend, RSI under 25, ADX under 30."""
    if k % 3 != 2 or not mm(920) <= k < mm(1500) or not b.free(k) or b.mem.get("n", 0) >= 10:
        return
    j, C = b.bar(D, 3, k), D.ix.bars(3)["C"]
    h0, l0, c0 = _day_before(D)
    if not (D.ix.line(3, "st", 10, 4.0)[j] == -1 and D.ix.line(3, "rsi", 14)[j] < 25 and C[j] < D.ix.line(3, "bb", 20, 3.0)[1][j]
            and C[j] < 2 * (h0 + l0 + c0) / 3.0 - h0 and D.ix.line(3, "adx", 14)[j] < 30):
        return
    if got := D.by_premium(D.exps[0], "P", 250.0, k):
        b.mem["n"] = b.mem.get("n", 0) + 1
        b.open(D, k, [leg("P", got[0], D.exps[0], 1, stop=20)], "Under the lower band, S1 and the Supertrend, RSI under 25", -1, mm(1528), flip=(3, 10, 4.0))


def second_quarter(b: Book, D: Day, k: int) -> None:
    """034-1: the first 5-minute close beyond the 09:30-09:45 range; stop at its middle, target twice that."""
    if k % 5 != 4 or not 34 <= k < mm(1500) or b.mem.get("used"):
        return
    hi, lo, c = float(D.X[15:30, 1].max()), float(D.X[15:30, 2].min()), D.spot(k)
    s = 1 if c > hi else -1 if c < lo else 0
    if not s:
        return
    b.mem["used"] = True
    stop = (hi + lo) / 2.0
    if (c - stop) * s > 0:
        b.open(D, k, [leg(_side(s), D.atm(k), D.exps[0], 1)], f"9:30-9:45 range broken {'up' if s > 0 else 'down'} · NIFTY stop {stop:,.0f}, target {c + 2 * (c - stop):,.0f}",
               s, istop=stop, itgt=c + 2.0 * (c - stop))


def ten_oclock(b: Book, D: Day, k: int) -> None:
    """237-1: a touch beyond the 10:00-10:15 candle; 1:1; after a stop, the break of its other side at 1:1.5."""
    if not 60 <= k <= mm(1315) or not b.free(k) or b.mem.get("trades", 0) >= 2 or (b.mem.get("trades") and b.mem.get("ended") != "stop"):
        return
    hi, lo = float(D.X[45:60, 1].max()), float(D.X[45:60, 2].min())
    _, h, l, c = (float(x) for x in D.X[k])
    only = -b.mem["side"] if b.mem.get("trades") else 0
    up, dn = h > hi and only >= 0, l < lo and only <= 0
    s = (1 if c > hi else -1 if c < lo else 0) if up and dn else 1 if up else -1 if dn else 0
    if not s or not hi > lo:
        return
    ref, stop = (hi, lo - 5.0) if s > 0 else (lo, hi + 5.0)
    tgt = ref + (1.5 if only else 1.0) * (ref - stop)
    b.mem.update(trades=b.mem.get("trades", 0) + 1, side=s)
    b.open(D, k, [leg(_side(s), D.atm(k), D.exps[0], 1)], f"10:00 candle broken {'up' if s > 0 else 'down'}{' after a stop' if only else ''} · NIFTY stop {stop:,.0f}, target {tgt:,.0f}",
           s, min(mm(1515), k + 1 + 120), istop=stop, itgt=tgt)


def tomorrow_buy(price: float, band: float, gain: float | None) -> Callable:
    """287-1, 088-1, 090-1: the call and the put nearest that price at 09:20, each bought if it rises 50%, sold at 09:25 the next day."""
    def at(b: Book, D: Day, k: int) -> None:
        if k != mm(920) - 1:
            return
        e = D.exps[1] if D.left == 0 else D.exps[0]
        late, rest = D.t_of(k + 1) < b.cut_t, []
        for cp in "CP":
            got = D.by_premium(e, cp, price, k, band)
            if got and not late:
                rest.append({"cp": cp, "K": float(got[0]), "exp": e, "level": round(got[1] * 1.5, 2), "from": k + 1, "until": mm(1500), "sl": 50.0, "tp": gain,
                             "xmin": mm(925), "tag": "", "say": f"Up 50% from {got[1]:.1f} at 9:20"})
        b.mem["rest"] = rest
    return at


@dataclass(frozen=True)
class Rule:
    id: str                                      # the account
    sid: str                                     # the study's number: video-strategy
    market: str                                  # NIFTY_OPT: buys only; NIFTY_OPTS: sells (with a hedge or without)
    at: Callable = field(repr=False)
    out: Callable | None = field(default=None, repr=False)               # out(book, day, group, m): its own reason to close at the end of minute m


RULES = (
    Rule("NV-293-1", "293-1", "NIFTY_OPT", dd_nifty),
    Rule("NV-196-1", "196-1", "NIFTY_OPTS", new_week("straddle")),
    Rule("NV-452-1", "452-1", "NIFTY_OPTS", oi_shift),
    Rule("NV-385-1", "385-1", "NIFTY_OPTS", straddle_920),
    Rule("NV-196-2", "196-2", "NIFTY_OPTS", new_week("strangle")),
    Rule("NV-265-1", "265-1", "NIFTY_OPT", first_hour),
    Rule("NV-306-1", "306-1", "NIFTY_OPTS", rule_940),
    Rule("NV-196-3", "196-3", "NIFTY_OPTS", new_week("condor")),
    Rule("NV-107-3", "107-3", "NIFTY_OPT", oversold_put),
    Rule("NV-034-1", "034-1", "NIFTY_OPT", second_quarter),
    Rule("NV-237-1", "237-1", "NIFTY_OPT", ten_oclock),
    Rule("NV-287-1", "287-1", "NIFTY_OPT", tomorrow_buy(62.5, .20, 75.0)),
)
BY_ID = {r.id: r for r in RULES}


# ── files ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def load_state(folder: Path, book: str) -> dict | None:
    try:
        return json.loads((folder / f"{book}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def save_json(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def session_before(day: str, index: Index, files: dict, folder: Path, load) -> dict | None:
    """The session before `day` (`date`): what `closing` says of its recorded chain, worked out once and kept. Not recorded: only the
    nearest expiry the last recorded session (`seen`) knew of, no open interest, no volume and no candles."""
    older = [d for d in index.dates if d < day]
    seen = next((d for d in reversed(older[-5:]) if d in files), None)
    if seen is None:
        return None
    path = folder / "oi" / f"{seen}.json"
    try:
        out = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        ch = load(files[seen])
        if ch is None:
            return None
        out = closing(ch)
        save_json(path, out)
    return {**out, "date": older[-1]} if seen == older[-1] else {**out, "date": older[-1], "oi": {}, "vol": [], "px": {}}
