"""High Grade Gold: ten gold swing trading accounts, each sharing its money between 12 to 15 versions of simple chart rules and of this desk's earlier gold
strategies, paper traded forward on Delta's XAUTUSD (27 Dec 2026). Rs 10 lakh each, no leverage, results reinvested.

The owner's ask (26 Dec 2026): "add these 10 strategies for the paper trading in the Premium Strategies module, name this set of strategies as the High Grade
Gold Strategies". They are the ten best accounts of round 1,480 of a search on 26 December 2024 - 24 December 2026, chosen on those two years (+1,245% to
+1,838% there). On 2024, which the search had not seen, all ten lost money (-0.8% to -14.6%, gold +27.2%). Nothing here is proven; only the trades from
settings.HGG_START_T on test them. Never re-tune them.

How it works (as in the search, trade for trade):
  bars      15 minutes, only in gold's own trading day (18:00 - 17:00 New York, no COMEX holidays); days before the desk's own minutes: high_grade_gold_seed.npz
  version   one signal (a chart rule of this file, or the paper trades of an earlier strategy, worked out by gold_tuned's own code) with its filters, entry
            order, stop, target and longest hold. It runs on its own, one trade after another
  account   takes the trade of one of its versions whenever it is flat: never two at once, never more than its money
  inside    a bar that reaches both the stop and the target counts as the stop. In the bar that is still forming only entries and stops are acted on; a
            target counts when its bar is over, so a recorded trade never changes
  charges   0.02% a side, 0.03% at a stop or stop order (as in the search; Delta's fee, spread and slippage are about 0.015%), and Delta's real funding
A pass goes on from the state the last one kept (premium_meta). Nothing here can reach an exchange."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import logging
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import cci_versions as CV
import gold_futures as GF
from high_grade_gold_rows import ACCOUNTS, MEMBERS, SIGNALS

log = logging.getLogger("premium.high_grade_gold")
MARKET, STATE_ID, DAY = "XAUTUSD", "high_grade_gold", 86400
SEED = Path(__file__).resolve().parent / "high_grade_gold_seed.npz"
SIDE, STOPX = .0002, .0001
KEPT_DAYS = 4
IDS = tuple(a for a, _ in ACCOUNTS)
ROWS = hashlib.md5(repr((MEMBERS, ACCOUNTS, SIGNALS)).encode()).hexdigest()
OPEN, STOP, TARGET, TIME, OPPOSITE, RULE, FRIDAY = range(7)
WHY = {STOP: "stop", TARGET: "target", TIME: "longest hold", OPPOSITE: "opposite signal", RULE: "exit rule at the daily close", FRIDAY: "Friday's close"}
HOME = {1: "Breakout of the last candles", 4: "RSI dip", 5: "Bollinger squeeze break", 7: "MACD", 10: "Momentum", 11: "Weekday and hour",
        18: "DI cross with ADX", 19: "Parabolic SAR turn", 32: "Straight-line trend"}

# -- small helpers ------------------------------------------------------------------------------------------------------------------------------


def wilder(s: pd.Series, n: int) -> pd.Series:
    v = s.fillna(0).to_numpy(float)
    o = np.cumsum(v[:n]) / np.arange(1, min(n, len(v)) + 1)
    out, a = o.tolist(), float(o[-1])
    for x in v[n:].tolist():
        a = (a * (n - 1) + x) / n
        out.append(a)
    return pd.Series(out, index=s.index)


def true_range(x) -> pd.Series:
    return pd.concat([x.H, x.C.shift()], axis=1).max(axis=1) - pd.concat([x.L, x.C.shift()], axis=1).min(axis=1)


ema = lambda s, n: s.ewm(span=n, adjust=False).mean()                                                                         # noqa: E731
sma = lambda s, n: s.rolling(n).mean()                                                                                        # noqa: E731
state = lambda up, dn: pd.Series(np.where(up, 1, np.where(dn, -1, 0)))                                                        # noqa: E731
starts = lambda st: st.where((st != 0) & (st != st.shift().fillna(0)), 0)                                                     # noqa: E731
_prev = lambda b: b.shift() if isinstance(b, pd.Series) else b                                                                # noqa: E731
up_through = lambda a, b: (a > b) & (a.shift() <= _prev(b))                                                                   # noqa: E731
down_through = lambda a, b: (a < b) & (a.shift() >= _prev(b))                                                                 # noqa: E731


def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff().fillna(0)
    g, l = wilder(d.clip(lower=0), n), wilder((-d).clip(lower=0), n)
    return pd.Series(np.where(l <= 0, 100, 100 - 100 / (1 + g / l.where(l > 0))))


side_of = lambda c, n, s: pd.Series(True, index=c.index) if n < 2 else (c > sma(c, n) if s > 0 else c < sma(c, n))            # noqa: E731

# -- the market ---------------------------------------------------------------------------------------------------------------------------------

TFM = {0: 30, 1: 60, 2: 120, 3: 240, 4: 480}
HOURS = [None, (18, 2), (2, 8), (8, 12), (12, 17), (2, 12), (8, 17), (18, 8), (12, 2), (3, 11)]
WEEK = ["", 0, 1, 2, 3, 4, (0, 1, 2), (2, 3, 4), (1, 2, 3), (0, 4), (0, 1), (3, 4)]          # a number: not on that weekday


def in_hours(k: int, minute: int) -> bool:
    if k == 0:
        return True
    a, b = HOURS[k]
    h = (18 + minute / 60) % 24
    return a <= h < b if a < b else (h >= a or h < b)


class Market:
    """Gold's 15-minute bars and days: the seed's, then those of the desk's minutes (t in seconds, UTC). `macro`: {day: (dollar index, 10-year yield, silver)}."""

    def __init__(self, t, o, h, l, c, seed: dict, macro: dict, calendar: bool = True):
        t = np.asarray(t, np.int64)
        ny = pd.DatetimeIndex(t.astype("datetime64[s]")).tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
        loc = ny.values.astype("datetime64[s]").astype(np.int64) + 6 * 3600
        s, mod = loc // DAY, loc % DAY // 60
        end = {int(x): GF.shuts(int(x)) if calendar else (1380 if (x + 3) % 7 < 5 else 0) for x in np.unique(s)}
        keep = (s > int(seed["D"][-1])) & (mod < np.array([end[x] for x in s.tolist()], np.int64))
        self.last_t = int(t[-1])
        t, o, h, l, c, s, mod = (np.asarray(x)[keep] for x in (t, o, h, l, c, s, mod))
        self.t, self.o, self.h, self.l, self.c = t, *(np.asarray(x, float) for x in (o, h, l, c))
        k = s * 92 + mod // 15
        a = np.flatnonzero(np.r_[True, k[1:] != k[:-1]]) if len(k) else np.empty(0, np.int64)
        b = np.r_[a[1:], len(k)].astype(np.int64)
        q = seed["bar_k"].astype(np.int64)
        self.n0 = len(q)                                                                     # bars of the seed
        self.a, self.b = a, b
        cut = lambda name, x: np.r_[seed[name].astype(float), x if len(a) else []]           # noqa: E731
        self.bO, self.bC = cut("bar_o", self.o[a]), cut("bar_c", self.c[b - 1])
        self.bH, self.bL = cut("bar_h", np.maximum.reduceat(self.h, a) if len(a) else []), cut("bar_l", np.minimum.reduceat(self.l, a) if len(a) else [])
        self.K = np.r_[q, k[a]]                                                              # day since 1970 * 92 + quarter hour of the gold day
        self.T = np.r_[seed["bar_t"].astype(np.int64), t[a] - mod[a] % 15 * 60]              # when the bar begins, UTC
        days, slot = self.K // 92, self.K % 92
        new = np.unique(s)
        self.D = np.r_[seed["D"].astype(np.int64), new]
        self.bD, self.bM = np.searchsorted(self.D, days), slot * 15
        self.n = len(self.K)
        self.WD = (self.D + 3) % 7
        self.end = [1380] * len(seed["D"]) + [end[int(x)] for x in new]
        self.last_bar = np.array([self.bM[i] + 15 >= self.end[self.bD[i]] for i in range(self.n)])
        self.last_bar[:self.n0] = np.r_[self.bD[1:self.n0] != self.bD[:self.n0 - 1], True]
        self.BAR = pd.DataFrame({"O": self.bO, "H": self.bH, "L": self.bL, "C": self.bC, "day": self.bD, "m": self.bM})
        i0 = np.searchsorted(s, new)
        i1 = np.r_[i0[1:], len(s)].astype(np.int64)
        d = lambda name, x: np.r_[seed[name].astype(float), x if len(new) else []]           # noqa: E731
        self.DAY = pd.DataFrame({"O": d("dO", self.o[i0]), "H": d("dH", np.maximum.reduceat(self.h, i0) if len(new) else []),
                                 "L": d("dL", np.minimum.reduceat(self.l, i0) if len(new) else []), "C": d("dC", self.c[i1 - 1])})
        old = {int(x): v for x, v in zip(seed["D"], seed["mac"])}
        rows, prev = [], None
        for x in self.D.tolist():
            prev = macro.get(x) or (tuple(old[x]) if x in old else prev)
            rows.append(prev)
        self.mac = pd.DataFrame(np.array(rows, float), columns=["usd", "tnx", "si"])
        self.memo: dict = {}
        self.fund = lambda side, a, b, px: 0.0                                               # what a trade gets (+) or pays (-) for being held, as a share
        self._daily()

    def complete(self, i: int) -> bool:
        """Nothing more can come into bar i."""
        return i < self.n - 1 or self.last_t >= int(self.T[i]) + 14 * 60

    def _daily(self) -> None:
        D, c = self.DAY, self.DAY.C
        tr = true_range(D)
        A = sma(tr, 14)
        A.iloc[13] = tr.iloc[:14].mean()
        self.atr, self.dC = A.to_numpy(), c.to_numpy()
        self.E = {n: ema(c, n).to_numpy() for n in (5, 10, 20)}
        sg = lambda q: pd.Series(np.sign(q)).fillna(0).to_numpy()                            # noqa: E731
        m, r = {n: sma(c, n) for n in (20, 50, 100, 200)}, {n: c / c.shift(n) - 1 for n in (5, 20, 60, 120, 250)}
        both = np.where((c > m[50]) & (c > m[200]), 1, np.where((c < m[50]) & (c < m[200]), -1, 0))
        self.TREND = [None, *(sg(c - m[n]) for n in (20, 50, 100, 200)), *(sg(r[n]) for n in (5, 20, 60, 120)), both, sg(m[20] - c), sg(-r[5]), sg(-r[20]),
                      sg(m[20] - m[50]), sg(m[50] - m[50].shift(10)), sg(r[250])]
        q, g = sma(tr, 5) / sma(tr, 50), D.H - D.L
        p = (A / c).rolling(250, min_periods=100).rank(pct=True)
        self.VOLA = [None, *(np.asarray(x) for x in (q <= .9, q <= 1, q <= 1.1, q >= .9, q >= 1, q >= 1.1, q >= 1.25, g <= .75 * A, g <= A, g >= A, g >= 1.25 * A,
                                                    p >= .5, p <= .5))]
        u, t, s = self.mac.usd, self.mac.tnx, self.mac.si
        gs = c / s
        self.OUT = [None, sg(sma(u, 20) - u), sg(sma(u, 50) - u), sg(s - sma(s, 20)), sg(s - sma(s, 50)), sg(sma(t, 20) - t), sg(sma(t, 50) - t),
                    sg(sma(gs, 20) - gs), sg(gs - sma(gs, 20))]

    def candles(self, tf: int) -> pd.DataFrame:
        """Candles of 30 minutes to 8 hours or a day; next: the bar that follows them (past the end while it has not come)."""
        if tf not in self.memo:
            if tf == 5:
                x = self.DAY.copy()
                x["next"] = np.searchsorted(self.bD, np.arange(len(x)) + 1)
            else:
                n = TFM[tf]
                k = self.BAR.day * 10000 + self.BAR.m // n * n
                x = self.BAR.groupby(k.to_numpy(), sort=True).agg(O=("O", "first"), H=("H", "max"), L=("L", "min"), C=("C", "last"))
                key = (self.BAR.day * 10000 + self.BAR.m).to_numpy()
                x["next"] = np.searchsorted(key, x.index.to_numpy() // 10000 * 10000 + np.minimum(x.index.to_numpy() % 10000 + n, 9999))
                x = x.reset_index(drop=True)
            self.memo[tf] = x
        return self.memo[tf]

    # -- the chart rules: (bar where the order can go in, side, distance to the far end of the signal candle) --------------------------------

    def rule(self, key: tuple) -> list:
        if ("rule", key) not in self.memo:
            self.memo["rule", key] = self._rule(*key)
        return self.memo["rule", key]

    def _rule(self, f: int, tf: int, a: float, b: float, c: float, d: float) -> list:
        A, B, C_, d4 = int(a), int(b), int(c), int(d)
        if f == 11:                                                                          # weekday and hour
            days, out = [(A + j * (2 if C_ < 3 else 1)) % 5 for j in range(C_)], []
            key = self.bD * 10000 + self.bM
            for x in range(max(len(self.D) - 400, 0), len(self.D)):
                if self.WD[x] in days:
                    p = int(np.searchsorted(key, x * 10000 + min(int(b * 4), 91) * 15))
                    if p < self.n and self.bD[p] == x:
                        out.append((p, 1 if d4 == 0 else -1, .01))
            return out
        x = self.candles(tf)
        O, H, L, C = x.O, x.H, x.L, x.C
        T, n = wilder(true_range(x), 14), len(x)
        if f == 1:                                                                           # breakout of the last candles
            s = starts(state(C > H.rolling(A).max().shift() + b * T.shift(), C < L.rolling(A).min().shift() - b * T.shift()))
        elif f == 4:                                                                         # RSI dip
            r = rsi(C, A)
            up, dn = (down_through(r, b), up_through(r, 100 - b)) if d4 == 0 else (up_through(r, b), down_through(r, 100 - b))
            s = state(up & side_of(C, C_, 1), dn & side_of(C, C_, -1))
        elif f == 5:                                                                         # Bollinger squeeze break
            m, sd = sma(C, A), C.rolling(A).std(ddof=0)
            s, w = starts(state(C > m + b * sd, C < m - b * sd)), sd / m
            if C_ > 0:
                s = s.where((w < sma(w, C_)).shift(fill_value=False), 0)
        elif f == 7:                                                                         # MACD
            u = ema(C, A) - ema(C, B)
            v = ema(u, C_)
            if d4 == 1:
                s = state(up_through(u, 0), down_through(u, 0))
            elif d4 == 0:
                s = state(up_through(u, v), down_through(u, v))
            else:
                s = state(up_through(u, v) & (u < 0), down_through(u, v) & (u > 0))
        elif f == 10:                                                                        # momentum
            u, q = C - C.shift(A), b * np.sqrt(A) * T
            s = state(u > q, u < -q)
            s = starts(s) if C_ == 1 else s
        elif f == 18:                                                                        # DI cross with ADX
            u, v = H.diff(), -L.diff()
            p, q = wilder(u.where((u > v) & (u > 0), 0), A), wilder(v.where((v > u) & (v > 0), 0), A)
            ax = wilder((100 * (p - q).abs() / (p + q)).where(p + q > 0, 0), A)
            ok = ax >= b if C_ == 0 else ax < b
            s = state(ok & up_through(p, q), ok & down_through(p, q))
        elif f == 19:                                                                        # Parabolic SAR
            h, l, out = H.tolist(), L.tolist(), [0] * n
            up, sar, ep, af = True, l[0], h[0], a
            for i in range(1, n):
                sar += af * (ep - sar)
                if up:
                    sar = min(sar, l[i - 1], l[max(i - 2, 0)])
                    if l[i] < sar:
                        up, sar, ep, af, out[i] = False, ep, l[i], a, -1
                    elif h[i] > ep:
                        ep, af = h[i], min(af + a, b)
                else:
                    sar = max(sar, h[i - 1], h[max(i - 2, 0)])
                    if h[i] > sar:
                        up, sar, ep, af, out[i] = True, ep, h[i], a, 1
                    elif l[i] < ep:
                        ep, af = l[i], min(af + a, b)
            s = pd.Series(out)
        elif f == 32:                                                                        # straight-line trend
            w = np.lib.stride_tricks.sliding_window_view(C.to_numpy(), A)
            q = np.arange(A) - (A - 1) / 2
            y = w - w.mean(axis=1, keepdims=True)
            r = np.clip((y @ q) / np.sqrt((q ** 2).sum() * (y ** 2).sum(axis=1)), -.999999, .999999)
            t = pd.Series(np.r_[np.full(A - 1, np.nan), r * np.sqrt((A - 2) / (1 - r * r))])
            s = starts(state(t > b, t < -b))
        else:
            raise ValueError(f)
        far, nx, sv = np.where(s > 0, (C - L) / C, (H - C) / C), x["next"].to_numpy(), s.to_numpy()
        return [(int(nx[i]), int(sv[i]), float(far[i])) for i in np.flatnonzero(sv) if nx[i] < self.n]

    def placed(self, trades: list) -> list:
        """An earlier strategy's own trades (minute, side, entry, stop) as signals: at the first bar that begins at or after its entry."""
        got = {}
        for te, sd, ep, st in sorted(trades):
            if ep and ep > 0:
                i = int(np.searchsorted(self.T, te))
                if i < self.n and self.trading(te):
                    got[i] = (i, int(sd), abs(ep - st) / ep if st is not None and math.isfinite(st) else 0.0)
        return [got[i] for i in sorted(got)]

    def trading(self, te: float) -> bool:
        """te lies in gold's trading day (Delta also trades at weekends and on COMEX holidays, where the search had no signals)."""
        j = int(np.searchsorted(self.T, te, side="right")) - 1
        return j < self.n0 or te - int(self.T[j]) < 3600 or bool(self.complete(j) and te <= int(self.T[j]) + 900)

    def allowed(self, P: tuple, sigs: list, since: int) -> dict:
        """{bar: [(side, distance, may it enter)]} from bar `since` on: the version's side, hours, weekdays, volatility, trend and outside markets."""
        f, tf, way, tr, vo, hr, wk, out = int(P[0]), P[1], int(P[6]), int(P[7]), int(P[8]), int(P[9]), WEEK[int(P[10])], int(P[11])
        by: dict = {}
        for e, s, far in sigs:
            if way == 3:
                s = -s
            d = int(self.bD[e])
            if tf == 5 and f < 100 and f != 11 and not in_hours(hr, self.bM[e]):             # a daily signal waits for its first hour
                y = e
                while y < self.n and self.bD[y] == d and not in_hours(hr, self.bM[y]):
                    y += 1
                if y < self.n and self.bD[y] == d:
                    e = y
                elif y >= self.n and any(in_hours(hr, q) for q in range(int(self.bM[-1]) + 15, self.end[d], 15)):
                    continue                                                                 # still to come
            if e < since:
                continue
            ok = not (way == 1 and s < 0 or way == 2 and s > 0) and in_hours(hr, self.bM[e])
            if isinstance(wk, tuple):
                ok &= int(self.WD[d]) in wk
            elif wk != "":
                ok &= int(self.WD[d]) != wk
            if vo:
                ok &= bool(self.VOLA[vo][d - 1])
            if tr:
                ok &= self.TREND[tr][d - 1] == s
            if out:
                ok &= self.OUT[out][d - 1] == s
            by.setdefault(e, []).append((s, far, bool(ok)))
        return by


# -- one version: flat, an order waiting, or in a trade -----------------------------------------------------------------------------------------

def step(M: Market, P: tuple, mem: dict, sg: list, i: int, forming: bool) -> list:
    """Takes a version through bar i. mem: {"nb": first day it may enter again, "od": its order, "t": its trade}. Returns what happened, in order:
    ("in", trade) and ("out", trade, inside the bar?). A forming bar: no target, no exit at its close, no moved stop."""
    off, own, sk, tg, trail, be, hold, xr, cool, size = P[12], P[13] == 1, P[14], P[15], P[16], P[17], max(int(P[18]), 1), int(P[19]), P[20], P[21]
    d, bo, bh, bl, bc, did = int(M.bD[i]), float(M.bO[i]), float(M.bH[i]), float(M.bL[i]), float(M.bC[i]), []
    friday = xr in (5, 6) and bool(M.last_bar[i]) and int(M.WD[d]) == 4

    def close(px, why, costx, inside):
        p = mem["t"]
        p.update(j=i, px=px, why=why, x=costx, gain=p["s"] * (px / p["p"] - 1))
        r = p["gain"] - p["c"] - (SIDE + costx) * px / p["p"] + M.fund(p["s"], int(M.T[p["i"]]), int(M.T[i]), p["p"])
        mem["nb"] = d + (int(cool) if cool > 0 else int(-cool) if cool < 0 and r < 0 else 0)
        mem["t"] = None
        did.append(("out", p, bool(inside)))

    p = mem["t"]
    if p:
        s = p["s"]
        if d > p["d"] + hold or (d == p["d"] + hold and M.bM[i] >= p["m"]):
            close(bo, TIME, 0, 0)
        elif xr in (1, 6, 9) and any(x[0] == -s for x in sg):
            close(bo, OPPOSITE, 0, 0)
        elif d != int(M.bD[i - 1]) and xr in (2, 3, 4, 7, 8, 9, 10):
            y, c = int(M.bD[i - 1]), M.dC
            q = c[y]
            prof = s * (q / p["p"] - 1) > p["c"] + SIDE
            if {2: s * (q - M.E[5][y]) < 0, 3: s * (q - M.E[10][y]) < 0, 9: s * (q - M.E[10][y]) < 0, 4: s * (q - M.E[20][y]) < 0, 7: prof,
                    8: d >= p["d"] + 3 and prof, 10: d >= p["d"] + 2 and s * (q - c[y - 1]) < 0 and s * (c[y - 1] - c[y - 2]) < 0}[xr]:
                close(bo, RULE, 0, 0)
        if mem["t"] and s * (bo - p["st"]) <= 0:
            close(bo, STOP, STOPX, 0)
    if not mem["t"]:
        for s, far, ok in sg:
            if ok and d >= mem["nb"]:
                mem["od"] = {"e": i, "s": s, "far": far, "ref": bo, "A": float(M.atr[d - 1])}
        if mem["od"] and (i >= mem["od"]["e"] + 92 or d < mem["nb"]):
            mem["od"] = None
    od, p = mem["od"], mem["t"]
    if od and not p and math.isfinite(od["A"]):
        s, lv, px, ins = od["s"], od["ref"] + od["s"] * off * od["A"], None, False
        if off == 0:
            px = bo
        elif off < 0:
            if s * (bo - lv) <= 0:
                px = bo
            elif bl < lv if s > 0 else bh > lv:
                px, ins = lv, True
        elif s * (bo - lv) >= 0:
            px = bo
        elif bh >= lv if s > 0 else bl <= lv:
            px, ins = lv, True
        if px is None:
            return did
        mem["od"] = None
        if friday:
            return did
        at = od["A"] / od["ref"]
        dist = min(max(max(sk * od["far"], .15 * at) if own else sk * at, .0025), .10)
        f = min(size if size > 0 else min(1.0, -size / 100 / at), 1.0)
        f = f / (1 + 2 * dist) if s < 0 else f
        p = mem["t"] = {"i": i, "d": d, "m": int(M.bM[i]), "s": s, "p": px, "st": px * (1 - s * dist), "st0": px * (1 - s * dist),
                        "tp": px * (1 + s * tg * dist) if tg > 0 else None, "f": f, "c": SIDE + (STOPX if off > 0 else 0), "A": od["A"], "k": dist, "best": px,
                        "ins": ins}
        did.append(("in", p))
        if bl <= p["st"] if s > 0 else bh >= p["st"]:
            close(p["st"], STOP, STOPX, 1)
        elif not forming:
            if p["tp"] and not (ins and off < 0) and (bh > p["tp"] if s > 0 else bl < p["tp"]):
                close(p["tp"], TARGET, 0, 1)
            else:
                p["best"] = (bc if s * (bc - px) > 0 else px) if ins else (max(px, bh) if s > 0 else min(px, bl))
                _raise(p, be, trail)
    elif p:
        s = p["s"]
        if bl <= p["st"] if s > 0 else bh >= p["st"]:
            close(p["st"], STOP, STOPX, 1)
        elif not forming:
            if p["tp"] and (bh > p["tp"] if s > 0 else bl < p["tp"]):
                close(p["tp"], TARGET, 0, 1)
            elif friday:
                close(bc, FRIDAY, 0, 1)
            else:
                p["best"] = max(p["best"], bh) if s > 0 else min(p["best"], bl)
                _raise(p, be, trail)
        if not mem["t"]:
            mem["od"] = None
    return did


def _raise(p: dict, be: float, trail: float) -> None:
    s, q = p["s"], [p["st"]]
    if be > 0 and s * (p["best"] - p["p"]) >= be * p["k"] * p["p"]:
        q.append(p["p"])
    if trail > 0:
        q.append(p["best"] - s * trail * p["A"])
    p["st"] = max(q) if s > 0 else min(q)


# -- the accounts -------------------------------------------------------------------------------------------------------------------------------

def new_state(start_t: int) -> dict:
    return {"rows": ROWS, "start": int(start_t), "at": None, "m": [{"nb": 0, "od": None, "t": None} for _ in MEMBERS],
            "a": {i: {"C": 1.0, "pos": None, "done": [], "n": 0, "skipped": 0, "sig": {}, "seen": []} for i in IDS}}


def _minute(M: Market, i: int, hit) -> int:
    """The first minute of bar i for which hit(high, low) holds (its first one if none)."""
    if i < M.n0:
        return int(M.T[i])
    a, b = int(M.a[i - M.n0]), int(M.b[i - M.n0])
    for k in range(a, b):
        if hit(M.h[k], M.l[k]):
            return int(M.t[k])
    return int(M.t[a])


def _bar(M: Market, st: dict, by: list, i: int, late: float, forming: bool) -> None:
    """Every version and then every account through bar i."""
    did = [step(M, P, mem, by[k].get(i, ()), i, forming) for k, (P, mem) in enumerate(zip(MEMBERS, st["m"]))]
    key = int(M.K[i])
    for acct, team in ACCOUNTS:
        a = st["a"][acct]
        x = a["pos"]
        blocked = False
        if x:
            for ev in did[team[x["n"]]]:
                if ev[0] == "out" and ev[1]["i"] == x["i"] and ev[1]["j"] == i:
                    _settle(M, a, ev[1], i, ev[2])
                    blocked = ev[2]                                                          # out inside the bar: free from the next one
                    break
            else:
                x.update(st=_now(st["m"][team[x["n"]]], x))
        new = [(n, ev[1]) for n, k in enumerate(team) for ev in did[k] if ev[0] == "in"]
        new.sort(key=lambda q: (f"{key}|{q[0]}" not in a["seen"], q[0]))                     # what a forming bar has shown stays
        for n, p in new:
            tag = f"{key}|{n}"
            tm = _minute(M, i, lambda h, l, p=p, od=MEMBERS[team[n]][12]: not p["ins"] or (h >= p["p"] if (p["s"] > 0) == (od > 0) else l <= p["p"]))
            why = "the account was already in a trade" if a["pos"] or blocked else "seen too late: the desk was not running" if (
                tag not in a["seen"] and tm < late) else None
            a["sig"] = {"last_t": tm, "taken": why is None, "why": why}
            if why:
                a["skipped"] += not forming
                continue
            if tag not in a["seen"]:
                a["seen"] = a["seen"][-30:] + [tag]
            a["n"] += 1
            a["pos"] = {"n": n, "i": i, "key": key, "t": tm, "s": p["s"], "p": p["p"], "f": p["f"] * a["C"], "c": p["c"], "k": p["k"], "st0": p["st0"], "st": p["st"], "tp": p["tp"]}
            out = next((ev for ev in did[team[n]] if ev[0] == "out" and ev[1]["i"] == i), None)
            if out:
                _settle(M, a, out[1], i, True)
                blocked = True


def _now(mem: dict, x: dict) -> float:
    return mem["t"]["st"] if mem["t"] and mem["t"]["i"] == x["i"] else x["st"]


def _settle(M: Market, a: dict, p: dict, i: int, inside: bool) -> None:
    x, s, px = a["pos"], p["s"], p["px"]
    t = _minute(M, i, lambda h, l: (h >= px if (s > 0) == (p["why"] == TARGET) else l <= px)) if inside and p["why"] != FRIDAY else int(M.T[i]) + (
        14 * 60 if p["why"] == FRIDAY else 0)
    t = max(t, x["t"])
    net = p["gain"] - p["c"] - (SIDE + p["x"]) * px / p["p"] + M.fund(s, x["t"], t, p["p"])
    a["C"] += x["f"] * net
    a["done"].append({**x, "st": p["st"], "j": t, "px": px, "why": p["why"], "gain": p["gain"], "net": net})
    a["pos"] = None


def advance(st: dict, M: Market, signals, late: float = 0.0) -> dict | None:
    """Brings the state up to the last finished bar and returns the view that also holds the forming one; None before the start. signals(sid): that
    signal's bars, sides and distances."""
    if st["rows"] != ROWS:
        raise RuntimeError("the kept state belongs to other rows")
    first = int(np.searchsorted(M.T, st["start"]))
    if first >= M.n:
        return None
    if st["at"] is None:
        i = first
    else:
        i = int(np.searchsorted(M.K, st["at"][0]))
        if i >= M.n or int(M.K[i]) != st["at"][0]:
            raise RuntimeError("the last pass's bar is gone from the desk's minutes")
        move = i - st["at"][1]
        if move:                                                                             # bars were filled in since: every place moves with them
            for x in (*(m["od"] for m in st["m"]), *(m["t"] for m in st["m"]), *(a["pos"] for a in st["a"].values())):
                if x:
                    x["e" if "e" in x else "i"] += move
        i += 1
    began = min(i, M.n - 1)
    have: dict = {}
    by = []
    for P in MEMBERS:
        k = P[23] if P[0] >= 100 else tuple(P[:6])
        if k not in have:
            have[k] = signals(k) if P[0] >= 100 else M.rule((int(P[0]), int(P[1]), *P[2:6]))
        by.append(M.allowed(P, have[k], i))
    while i < M.n and M.complete(i):
        _bar(M, st, by, i, late, False)
        st["at"] = [int(M.K[i]), i]
        i += 1
    if i >= M.n:
        view = st
    else:
        view = copy.deepcopy(st)
        _bar(M, view, by, i, late, True)
        for acct in IDS:                                                                     # taken now: the finished bar keeps it
            st["a"][acct]["seen"] = view["a"][acct]["seen"]
    old = int(M.T[began]) - KEPT_DAYS * DAY                                                  # from the pass's first bar: after a long gap nothing is lost
    for a in st["a"].values():
        a["done"] = [x for x in a["done"] if x["j"] >= old]
    return view


# -- what the desk writes down ------------------------------------------------------------------------------------------------------------------

def rule_name(P: tuple) -> str:
    return SIGNALS[P[23]][3] if P[0] >= 100 else HOME[int(P[0])]


def documents(view: dict, M: Market, acct: str, capital: float, dollar) -> list[dict]:
    """The account's trades for the ledger: quantity x r_net x unit x rupees a dollar is then the trade's result here."""
    a, team, last, out = view["a"][acct], dict(ACCOUNTS)[acct], float(M.c[-1]) if len(M.c) else float(M.bC[-1]), []
    day = lambda t: datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()          # noqa: E731
    for x in (*a["done"], *([a["pos"]] if a["pos"] else [])):
        s, ep, is_open, P = x["s"], x["p"], "j" not in x, MEMBERS[team[x["n"]]]
        gain = s * (last / ep - 1) if is_open else x["gain"]
        net = gain - x["c"] - SIDE * last / ep + M.fund(s, x["t"], int(M.last_t), ep) if is_open else x["net"]
        unit, r = x["k"] * ep, 1 / x["k"]
        moved = abs(x["st"] - x["st0"]) > 1e-9
        why = "open" if is_open else "moved stop" if x["why"] == STOP and moved else WHY[x["why"]]
        out.append({"_id": f"{acct}|{MARKET}|{MARKET}|{x['key']}|{s}|{x['n'] + 1}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": MARKET,
                    "variant": "1x", "setup": f"{rule_name(P)}: {'buy' if s > 0 else 'sell'}", "side": s, "date": day(x["t"]), "entry_t": int(x["t"]),
                    "exit_t": None if is_open else int(x["j"]), "exit_date": day(M.last_t if is_open else x["j"]), "entry": ep, "stop": x["st"],
                    "target": x["tp"], "exit": last if is_open else x["px"], "reason": why, "unit": unit, "r_net": net * r, "r_gross": gain * r,
                    "cost_r": (gain - net) * r, "open": is_open, "last": last, "rank": x["n"],
                    "fixed_qty": round(x["f"] * capital / (ep * dollar(day(x["t"]))), 6)})
    return out


def signal(view: dict, M: Market, acct: str) -> dict:
    a, today, s = view["a"][acct], M.last_t // DAY, view["a"][acct]["sig"]
    n = sum(x["t"] // DAY == today for x in (*a["done"], *([a["pos"]] if a["pos"] else [])))
    return {"n_today": n, "last_t": s.get("last_t"), "today": bool(s) and s["last_t"] // DAY == today, "taken": s.get("taken"), "why": s.get("why")}


# -- the earlier strategies' own trades ---------------------------------------------------------------------------------------------------------

def tuned():
    """A second, separate copy of gold_tuned.py that works on this file's signals: its own module, so the 450 books of the first never see them."""
    name = "high_grade_gold_tuned"
    if name in sys.modules:
        return sys.modules[name]
    import gold_tuned as GT
    spec = importlib.util.spec_from_file_location(name, GT.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules[name] = X
    spec.loader.exec_module(X)
    mine = {s: v for s, v in SIGNALS.items() if not s.startswith("SC")}
    X.SIGNALS = {s: (v[0], 0.0, v[2]) for s, v in mine.items()}
    X.FROM, X.HORIZON = {s: X._u(v[2]) for s, v in mine.items()}, {s: 0.0 for s in mine}
    X.SF_SIGS, X.CCI_SIGS = tuple(s for s in mine if s.startswith("SF")), ()
    X.PREM_SIGS = tuple(s for s in mine if not s.startswith("SF"))
    X.YC_FN, X.BASE_TF = dict(X.YC_FN), dict(X.BASE_TF)
    for s, v in mine.items():
        sid = s.split("~")[0]
        if sid not in X.YC_FN and sid not in X.CP_FN and not sid.startswith("SF"):           # as they are: no number changed
            X.YC_FN[sid], X.BASE_TF[sid] = X.proxy(v[1]), v[1]
    return X


def earlier(feeds, folder: Path, risk_pct: float) -> tuple[dict, dict]:
    """({signal: [(entry minute, side, entry, stop)]}, {signal: its error})."""
    import research as RS
    X = tuned()
    m = CV.market(feeds._read_cols, feeds.DELTA_STORES[MARKET])
    sig = X.Signals(folder / "signals.json")
    sig.factory(m)
    gold = feeds.gold_market(X.first_day(sig))
    sig.premium(gold, RS.YM._as_mkt(gold, "XAUUSD", "XAUUSD", feeds.yt_cost("XAUUSD")), feeds.global_final_day("XAUUSD"), risk_pct)
    sig.save()
    out = {s: [(p["entry_t"], p["side"], p["entry"], p["stop"]) for p in sig.trades(s)] for s in X.SIGNALS}
    return out, dict(sig.errors)


# -- four rules of the scalping list (gold_scalp10, Go), as they are ----------------------------------------------------------------------------

BUF = 0.000025


class Scalps:
    """Two-candle setup, New York range, London range, fair value gap on the desk's minutes (weekends out). One trade at a time each, stop first."""

    def __init__(self, t, o, h, l, c, seed: dict):
        self.t = np.asarray(t, np.int64) // 60
        self.o, self.h, self.l, self.c, self.n = *(np.asarray(x, float) for x in (o, h, l, c)), len(t)
        z = pd.DatetimeIndex((self.t * 60).astype("datetime64[s]")).tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
        self.ny = z.values.astype("datetime64[s]").astype(np.int64) // 60
        self.seed, self.memo = seed, {}

    def bars(self, key: np.ndarray):
        a = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        b = np.r_[a[1:], self.n]
        return key[a], a, b, self.o[a], np.maximum.reduceat(self.h, a), np.minimum.reduceat(self.l, a), self.c[b - 1]

    def tf(self, m: int):
        if m not in self.memo:
            self.memo[m] = self.bars(self.t // m)
        return self.memo[m]

    def row(self, t: int) -> int:
        return int(np.searchsorted(self.t, t))

    def daily(self, calendar: bool):
        """The keys and closes of gold's days (17:00 New York) or of New York's calendar days, the seed's first."""
        k, _, _, _, _, _, c = self.bars((self.ny + (0 if calendar else 420)) // 1440)
        sk, sc = (self.seed["cal_k"], self.seed["cal_c"]) if calendar else (self.seed["day_k"], self.seed["day_c"])
        keep = sk < k[0] + 1                                                                 # the desk's first day may be cut: the seed's counts
        return np.r_[sk[keep], k[k > sk[keep][-1]]], pd.Series(np.r_[sc[keep], c[k > sk[keep][-1]]])

    def days(self, zone: str):
        """(weekday's day, UTC minute of its local midnight)."""
        Z = ZoneInfo(zone)
        for k in range(int(self.t[0]) // 1440, int(self.t[-1]) // 1440 + 2):
            if (k + 3) % 7 <= 4:
                d = date(1970, 1, 1) + timedelta(days=k)
                yield k * 1440 - int(datetime(d.year, d.month, d.day, 12, tzinfo=Z).utcoffset().total_seconds() // 60)

    def span(self, t0: int, t1: int):
        a, b = self.row(t0), self.row(t1)
        return a, b, a < self.n and self.t[a] - t0 <= 2 and b - a >= .8 * (t1 - t0) and self.t[-1] >= t1 - 1

    def two_candles(self):
        kb, i0, i1, o, h, l, c = self.tf(30)
        kq, q0, q1, _, _, _, qc = self.tf(5)
        at = sma(pd.Series(np.maximum(h - l, np.maximum(np.abs(h - np.r_[c[0], c[:-1]]), np.abs(l - np.r_[c[0], c[:-1]])))), 14).to_numpy()
        dk, dc = self.daily(False)
        e20, e50, out = ema(dc, 20).to_numpy(), ema(dc, 50).to_numpy(), []
        for y in range(20, len(c) - 1):
            x = y - 1
            s = int(np.sign(c[x] - o[x]))
            if not s or not abs(c[x] - o[x]) >= at[x] or int(np.sign(c[y] - o[y])) != s:
                continue
            for p in range(int(np.searchsorted(q0, i1[y])), len(qc)):
                if q0[p] >= i1[y + 1]:
                    break
                if qc[p] > h[y] if s > 0 else qc[p] < l[y]:
                    i = int(q1[p])
                    if i < self.n and self.t[i] - (kq[p] * 5 + 5) <= 3:
                        px = self.o[i]
                        k = int(np.searchsorted(dk, (self.ny[i] + 420) // 1440)) - 1
                        if np.sign(e20[k] - e50[k]) == s:
                            stop = l[y] - BUF * px if s > 0 else h[y] + BUF * px
                            out.append((i, s, px, stop, px + 2 * (px - stop), 0))
                    break
        return out

    def ny_range(self):
        dk, dc = self.daily(True)
        e50, out = ema(dc, 50).to_numpy(), []
        for z in self.days("America/New_York"):
            t0 = z + 570
            a, b, ok = self.span(t0, t0 + 30)
            if not ok:
                continue
            hi, lo = self.h[a:b].max(), self.l[a:b].min()
            if hi <= lo:
                continue
            for te in range(t0 + 35, min(t0 + 275, z + 960), 5):
                e = self.row(te)
                if e >= self.n:
                    break
                cl = self.c[e - 1]
                s = 1 if cl > hi else -1 if cl < lo else 0
                if not s:
                    continue
                if self.t[e] - te <= 3:
                    px = self.o[e]
                    k = int(np.searchsorted(dk, self.ny[e] // 1440)) - 1
                    if (1 if dc[k] > e50[k] else -1) == s:
                        stop = lo - BUF * px if s > 0 else hi + BUF * px
                        out.append((e, s, px, stop, px + 2 * (px - stop), z + 960))
                break
        return out

    def london_range(self):
        out = []
        for z in self.days("Europe/London"):
            a, b, ok = self.span(z + 480, z + 510)
            if not ok:
                continue
            up, dn = self.h[a:b].max(), self.l[a:b].min()
            if up <= dn:
                continue
            e = self.row(z + 990)
            hit = np.flatnonzero((self.h[b:e] >= up) | (self.l[b:e] <= dn))
            if len(hit):
                m = b + int(hit[0])
                u, v, o = self.h[m] >= up, self.l[m] <= dn, self.o[m]
                s = (1 if abs(o - up) <= abs(o - dn) else -1) if u and v else 1 if u else -1
                px = max(o, up) if s > 0 else min(o, dn)
                out.append((m, s, px, dn - BUF * px if s > 0 else up + BUF * px, 0.0, z + 990))
        return out

    def gap(self):
        kb, i0, i1, o, h, l, c = self.tf(15)
        kh, _, _, _, _, _, hc = self.tf(60)
        e, out = ema(pd.Series(hc), 50).to_numpy(), []
        for y in range(2, len(c) - 1):
            for s in (1, -1):
                bot, top = (h[y - 2], l[y]) if s > 0 else (l[y - 2], h[y])
                if s * (top - bot) <= 0 or s * (c[y - 1] - o[y - 1]) < .0015 * c[y]:
                    continue
                tapped = False
                for k in range(y + 1, len(c) - 1):
                    if kb[k] * 15 >= kb[y] * 15 + 375 or s * (c[k] - bot) < 0:
                        break
                    tapped |= bool(l[k] <= top if s > 0 else h[k] >= top)
                    if tapped and s * (c[k] - o[k]) > 0:
                        i = int(i1[k])
                        if i < self.n and self.t[i] - (kb[k] * 15 + 15) <= 3 and 6 <= self.t[i] % 1440 // 60 < 18:
                            q = int(np.searchsorted(kh, self.t[i] // 60)) - 1
                            if q >= 60 and s * (hc[q] - e[q]) > 0 and s * (e[q] - e[q - 3]) > 0:
                                px = self.o[i]
                                stop = bot - s * 3 * BUF * px
                                if s * (px - stop) < .0005 * px:
                                    stop = px - s * .0005 * px
                                out.append((i, s, px, stop, px + 3 * (px - stop), int(self.t[i]) + 1440))
                        break
        return out

    def trades(self, sid: str, since_t: int) -> list:
        """[(entry minute in seconds, side, entry, stop, exit minute or None)] from since_t on, flat before it."""
        fn, one = {"SC02": (self.two_candles, False), "SC05": (self.ny_range, True), "SC06": (self.london_range, True), "SC08": (self.gap, False)}[sid]
        out, busy, day = [], -1, None
        for i, s, px, stop, tgt, end in sorted(fn(), key=lambda x: x[0]):
            if self.t[i] * 60 < since_t or i <= busy or not s * (px - stop) > 1e-9 or (end and self.t[i] >= end):
                continue
            d = int(self.ny[i] + 420) // 1440
            if one and d == day:
                continue
            z = self.row(end) if end else self.n
            hit = (self.l[i:z] <= stop) if s > 0 else (self.h[i:z] >= stop)
            if tgt > 0:
                hit = hit | ((self.h[i:z] >= tgt) if s > 0 else (self.l[i:z] <= tgt))
            j = i + int(hit.argmax()) if hit.any() else z
            busy, day = j, d
            out.append((int(self.t[i]) * 60, s, float(px), float(stop), int(self.t[j]) * 60 if j < self.n else None))
        return out


def scalps(gold, seed: dict, path: Path | None) -> dict:
    """The four rules' trades; path: where each one's quiet moment is kept, from which its replay goes on."""
    S, out = Scalps(gold.t, gold.o, gold.h, gold.l, gold.c, seed), {}
    kept = json.loads(path.read_text()) if path is not None and path.exists() else {}
    new = dict(kept)
    for s, v in SIGNALS.items():
        if s.startswith("SC"):
            got = S.trades(s[:4], kept.get(s, _u(v[2])))
            old = [x for x in got if x[4] is not None and x[4] < int(gold.t[-1]) - 20 * DAY]
            if old:
                new[s] = max(x[4] for x in old) + 60
            out[s] = [x[:4] for x in got]
    if path is not None and new != kept:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(new))
        tmp.replace(path)
    return out


_u = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())       # noqa: E731

# -- the dollar index, the 10-year yield, silver ------------------------------------------------------------------------------------------------

YAHOO = (("DX-Y.NYB", 50.0), ("^TNX", 0.2), ("SI=F", 3.0))


def macro(folder: Path, seed: dict, fetch, now: float) -> dict:
    """{gold day: (dollar index, 10-year yield, silver)} after the seed's days. A day's numbers are read once, after its close, and never change."""
    path = folder / "macro.json"
    kept = {int(k): tuple(v) for k, v in json.loads(path.read_text()).items()} if path.exists() else {}
    known = {int(k): tuple(v) for k, v in zip(seed["mac_D"], seed["mac_V"])}
    ny = datetime.fromtimestamp(now, ZoneInfo("America/New_York"))
    last = (ny.date() - date(1970, 1, 1)).days - (0 if (ny.hour, ny.minute) >= (17, 5) else 1)
    need = [d for d in range(max([*known, *kept]) + 1, last + 1) if GF.shuts(d)]
    if need:
        rows = [[(d, v) for d, v in fetch(sym) if v is not None and v > lo] for sym, lo in YAHOO]
        for d in need:
            v = [[x for q, x in r if q <= d] for r in rows]
            if not all(v):
                raise RuntimeError("Yahoo has no daily dollar index, yield or silver")
            kept[d] = tuple(float(x[-1]) for x in v)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({str(k): v for k, v in kept.items()}))
        tmp.replace(path)
    return {**known, **kept}


def yahoo_days(symbol: str) -> list:
    """[(day since 1970, New York; close)] of the last month."""
    import urllib.parse
    import urllib.request
    req = urllib.request.Request(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol, safe='')}?range=1mo&interval=1d",
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read())["chart"]["result"][0]
    Z = ZoneInfo("America/New_York")
    return [((datetime.fromtimestamp(t, Z).date() - date(1970, 1, 1)).days, c) for t, c in zip(j["timestamp"], j["indicators"]["quote"][0]["close"])]


# -- one pass -----------------------------------------------------------------------------------------------------------------------------------

def load_seed() -> dict:
    with np.load(SEED) as z:
        return {k: z[k] for k in z.files}


class Pass:
    """The market, every signal and Delta's funding of one pass."""

    def __init__(self, feeds, folder: Path, fund: tuple, risk_pct: float, now: float, fetch=yahoo_days):
        seed, self.errors = load_seed(), {}
        try:
            mac = macro(folder, seed, fetch, now)
        except Exception as exc:  # noqa: BLE001 - the last known numbers stand in until Yahoo answers
            log.warning("high grade gold, outside markets: %s", exc)
            self.errors["high_grade_gold macro"] = str(exc)[:200]
            mac = {int(k): tuple(v) for k, v in zip(seed["mac_D"], seed["mac_V"])}
            if (folder / "macro.json").exists():
                mac.update({int(k): tuple(v) for k, v in json.loads((folder / "macro.json").read_text()).items()})
        t, o, h, l, c = feeds._read_cols(feeds.DELTA_STORES[MARKET], str(seed["join_ym"]), ("t", "o", "h", "l", "c"))
        self.M = Market(t, o, h, l, c, seed, mac)
        self.raw = CV.market(feeds._read_cols, feeds.DELTA_STORES[MARKET])
        self.fund_rates = fund
        self.M.fund = self.fund
        self.sig, bad = earlier(feeds, folder, risk_pct)
        self.errors.update(bad)
        gold = feeds.gold_market(datetime.fromtimestamp(now, timezone.utc).date() - timedelta(days=110))
        self.sig.update(scalps(gold, seed, folder / "scalps.json"))

    def signals(self, sid: str) -> list:
        return self.M.placed(self.sig[sid])

    def fund(self, side: int, a: int, b: int, px: float) -> float:
        return CV.funding_paid(self.raw, self.fund_rates, side, a, b) / px
