"""Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying, the trading rules (accounts R4161-01 .. R4161-20; the owner's ask of 30 Dec 2026): the twenty
highest-return versions of round 4,161 of the NIFTY option search, on paper. Option BUYING on NIFTY's nearest weekly expiry, same day, Rs 10,00,000 each,
the whole account in every trade (R4161-10 and R4161-20 75%), whole lots, profit reinvested. The rules, word for word: rules20.py.

NINETEEN OF THE TWENTY ARE THE SAME VERSIONS as in the top twenty of round 4,000 (R4000-..), eighteen of them also in that of round 3,000 (R3000-..) and fifteen in
that of round 2,000 (TGR-..), so they make the same trades. New is R4161-01, the half-way pull-back found in round 4,161: the signals and conditions of R4000-01, but
a stop 75% below the buying price instead of one on NIFTY, and no profit target (the first rule of these sets without one).

NOT PROVEN. They are the best of 124,830,060 versions tried on 24 Dec 2024 - 24 Dec 2026. On the years the search had not seen (3 Aug 2020 - 23 Dec 2024)
fourteen of the fifteen that were tried there lost 97.5% to 99.9% of the account; only R4161-18 ended in profit, and it lost in three of those five years.
The other five were never tried on those years.

THE SIGNALS are sixteen kinds, on NIFTY's 1 to 15-minute candles or on an option's own price, each with three conditions from NIFTY, Bank Nifty, India VIX
and this week's option chain. Most are the desk's own functions for the earlier sets of the same search (nifty_top10.py, nifty_top_grade.py; the chain's
formulas: dw_scalps.signals); the rest are written here after the study's trig.py. Every limit is the study's own number.

THE PRICES are the app's recorded quotes, one snapshot 2-9 seconds after every minute. A signal of the minute that just closed buys at that snapshot's ASK
and sells at the BID. A stop or a target on the option's own price is a resting order: a target fills at its price, a stop lower by the wider of the real
gap and the study's double gap. What a price did between two snapshots comes from NIFTY's own low and high (nifty_top10.reach). At most a tenth of what the
option traded in five minutes. Angel One's charges, by order.

NOTHING IS REWRITTEN: a day's earlier sessions are stored at its first run, its minutes and conditions the first time they are seen. Numpy only."""

from __future__ import annotations

import logging
import math
import warnings
from collections import namedtuple
from pathlib import Path

import numpy as np

import dw_scalps as DW
import nifty_top10 as T
import nifty_top_grade as TG
from rules20 import RULES

log = logging.getLogger("r41")
CAPITAL, LOT, WARM = 1_000_000.0, 65, 70
V = namedtuple("V", "id entry first last most days side inv where strike stop target trail cost hold clock flip share")
BOOKS = tuple(V(**r) for r in RULES)
CHAIN = ("bn30", "bnday", "oinet15", "oinet30", "oinetday", "pcr", "dpcr30", "dbasis5", "cshare15", "tshare15", "rv30", "rvday", "rng30", "squeeze", "vsurge5",
         "vday5", "div60")                                                # from dw_scalps.signals
FEATS = CHAIN + ("fromopen", "frompc", "dayavg", "r30", "r60", "pos", "gap", "d20", "d5", "e50", "e200", "rsi5", "rsi15", "adx15", "pdrange", "vixrel", "dvixpd", "pdmove")
assert {w[0] for v in BOOKS for w in v.where} <= set(FEATS)


# ── the kinds of signal the desk did not have yet: [(minute, 1 up / -1 down), ...] of the running session, known at the end of that minute ─────────────

def flips(D, tf, n, k) -> list:
    """Supertrend turns over."""
    B = D.bars(tf)
    side = TG.supertrend(B, n, k)[1]
    return [(int(B.end[i]), int(side[i])) for i in range(max(B.a, 1), B.n) if side[i] != side[i - 1]]


def macd(D, tf, z, zero) -> list:
    """MACD crosses its signal line (zero: only on its own side of zero)."""
    B = D.bars(tf)
    m = np.array(T.ema(B.c, z[0])) - np.array(T.ema(B.c, z[1]))
    d = m - np.array(T.ema(m.tolist(), z[2]))
    out = []
    for i in range(max(B.a, 1), B.n):
        if d[i] > 0 >= d[i - 1] and (m[i] > 0 or not zero):
            out.append((int(B.end[i]), 1))
        elif d[i] < 0 <= d[i - 1] and (m[i] < 0 or not zero):
            out.append((int(B.end[i]), -1))
    return out


def brah(D, tf, k, near) -> list:
    """Supertrend (20, k) and MACD (12, 26, 9) have both turned the same way in the last three candles, near the day's average price."""
    B = D.bars(tf)
    c, side = np.array(B.c), TG.supertrend(B, 20, k)[1]
    m = np.array(T.ema(B.c, 12)) - np.array(T.ema(B.c, 26))
    d = m - np.array(T.ema(m.tolist(), 9))
    p, turned = np.r_[np.nan, d[:-1]], np.r_[False, side[1:] != side[:-1]]
    average = np.full(B.n, np.nan)
    average[B.a:] = D.average[B.end[B.a:]]
    three = lambda x: x | np.r_[False, x[:-1]] | np.r_[False, False, x[:-2]]  # noqa: E731
    with np.errstate(invalid="ignore"):
        ok = (np.abs(c - average) <= near / 25000 * c) & three(turned)
        return TG._edge(B, ok & (side > 0) & (d > 0) & three((d > 0) & (p <= 0)), ok & (side < 0) & (d < 0) & three((d < 0) & (p >= 0)), side < 0, side > 0, True)


def donch(D, nn, tf, buf) -> list:
    """A close above the high or below the low of the `nn` minutes before the candle; once until the other side is broken."""
    out, was = [], 0
    for m in range(nn, min(D.done, 371) + 1):
        a, b = max(m - nn - tf + 1, 0), m - tf + 1
        if (m + 1) % tf or not np.isfinite(D.close[m]) or not np.isfinite(D.high[a:b]).any():
            continue
        u, d = float(np.nanmax(D.high[a:b])), float(np.nanmin(D.low[a:b]))
        s = 1 if D.close[m] > u + buf / 1e4 * u else -1 if D.close[m] < d - buf / 1e4 * u else 0
        if s and s != was:
            out.append((m, s))
        was = s or was
    return out


def first(D, tf, least) -> list:
    """The day's first candle has a body of `least` per cent or more."""
    B = D.bars(tf)
    if B.a >= B.n or B.end[B.a] != tf - 1:
        return []
    body = (B.c[B.a] - B.o[B.a]) / B.o[B.a] * 100
    return [(tf - 1, 1 if body > 0 else -1)] if abs(body) >= max(least, 1e-9) else []


def fib(D, tf, part) -> list:
    """A candle closes beyond the day's high (or low) so far and starts a move, counted from the day's other end. NIFTY then gives back `part` of it without
    passing that other end, and a candle closes in the move's direction again, still short of its far end: with the move. Then the next move is waited for."""
    B = D.bars(tf)
    if B.a >= B.n:
        return []
    out, side, begin, end, back = [], 0, 0.0, 0.0, False
    high, low = B.h[B.a], B.l[B.a]                                            # of the day, before the candle that is looked at
    for i in range(B.a + 1, B.n):
        o, h, lo, c, m = B.o[i], B.h[i], B.l[i], B.c[i], int(B.end[i])
        if side:
            end = max(end, h) if side > 0 else min(end, lo)
            if (lo < low) if side > 0 else (h > high):
                side = 0
            else:
                back = back or ((lo <= end - part * (end - begin)) if side > 0 else (h >= end + part * (begin - end)))
                if back and ((o < c < end) if side > 0 else (end < c < o)):
                    if m <= 371:
                        out.append((m, side))
                    side = 0
        if not side:
            if c < low and c < o:
                side, begin, end, back = -1, high, lo, False
            elif c > high and c > o:
                side, begin, end, back = 1, low, h, False
        high, low = max(high, h), min(low, lo)
    return out


def _only(kind, want, fn):
    """A function of an earlier set that knows one setting of a family only: any other setting is refused, never traded as something else."""
    def call(D, *a):
        assert want(a), f"{kind}{a}: not what the desk's function does"
        return fn(D, *a)
    return call


ENTRY = {"st": flips, "macd": macd, "brah": brah, "donch": donch, "first": first, "fib": fib, "orb": T.by_range, "sra": T.by_trend, "msb": TG.msb, "fvg": TG.fvg,
         "twap": TG.twap, "ddn": TG.ddn, "pmom": TG.ENTRY["pmom"], "pull": _only("pull", lambda a: a[2] == 0, lambda D, tf, z, _r: T.by_pullback(D, tf, *z)),
         "sweep": _only("sweep", lambda a: a[0] == 5, lambda D, _k, tf: T.by_hunt(D, tf)),
         "oc": _only("oc", lambda a: a[1] == 0 and a[3] == 1, lambda D, n, _o, tf, _d: T.by_option(D, n, tf))}


# ── the sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────

BLANK = {"ix": ((375, 4), float), "X": ((375, len(FEATS)), np.float32), "F": ((375,), np.float32), "w": ((375,), np.float32), "lv": ((375,), np.float32),
         "seen": ((375,), float)}


def load_day(path: Path) -> dict | None:
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as z:                          # a file that cannot be read is an error, never a fresh start
        d = {k: np.array(z[k]) for k in BLANK}
        assert all(d[k].shape == BLANK[k][0] for k in BLANK), f"{path}: not this program's"
        return {**d, "done": int(z["done"]), "dte": int(z["dte"]), "final": bool(z["final"]), "vix": float(z["vix"])}


class Day(TG.Day):
    def __init__(self, S, d: dict, before: np.ndarray):
        super().__init__(S, d, before, np.zeros((0, 6)))

    def entries(self, rule: tuple) -> list:
        if rule not in self._entries:
            self._entries[rule] = ENTRY[rule[0]](self, *rule[1:])
        return self._entries[rule]

    def feature(self, name: str, m: int) -> float:
        return float(self.d["X"][m, FEATS.index(name)])


class History:
    """What earlier sessions give to a later one: their option volume by minute and last India VIX, NIFTY's daily closes. The study's own until 24 Dec 2026
    (the desk's nifty_top_grade_seed.npz), this job's after that."""

    def __init__(self, before: str | None = None, seed: Path | None = None):
        with np.load(seed or TG.SEED_FILE, allow_pickle=False) as z:
            keep = [i for i, x in enumerate(z["days"]) if before is None or str(x) < before]
            self.days, self.dte = [str(z["days"][i]) for i in keep], [int(z["dte"][i]) for i in keep]
            self.lv, self.vix = [z["lv"][i].astype(float) for i in keep], [float(z["vix"][i]) for i in keep]
            self.shut = {str(d): float(c) for d, c in zip(z["ixdays"], z["shut"]) if before is None or str(d) < before}

    def add(self, day: str, d: dict) -> None:
        self.days.append(day)
        self.dte.append(d["dte"])
        self.lv.append(np.where(d["lv"] > 0, d["lv"], np.nan).astype(float))              # no volume at all: a hole in the recording
        self.vix.append(d["vix"])


def conditions(D: Day, G: dict, vix, hist: History, shuts: dict, yesterday: str) -> np.ndarray:
    """[375, FEATS]: every condition at the end of every minute, in the study's units. shuts: {session: NIFTY's close} before today."""
    F = {k: np.asarray(G[k], float) for k in CHAIN}
    de, c, t, ones = DW.ffill(np.asarray(G["dayem"], float)), D.close, np.arange(375), np.ones(375)
    pc = D.yesterday[2]
    hi, lo = np.maximum.accumulate(np.nan_to_num(D.high, nan=-1e9)), np.minimum.accumulate(np.nan_to_num(D.low, nan=1e9))
    F["pos"] = np.where(hi > lo, (c - lo) / (hi - lo) - .5, np.nan)
    F["fromopen"], F["frompc"], F["dayavg"] = (c - D.open_px) / de, (c - pc) / de, (c - D.average) / de
    for k in (30, 60):
        F[f"r{k}"] = (c - DW.lag(c, k)) / de
    B5, B15 = D.bars(5), D.bars(15)
    for n in (50, 200):
        F[f"e{n}"] = (c - B5.by_minute(T.ema(B5.c, n))) / de
    F["rsi5"], F["rsi15"] = B5.by_minute(T.rsi(B5.c, 14)) - 50, B15.by_minute(T.rsi(B15.c, 14)) - 50
    F["adx15"] = B15.by_minute(T.adx(B15.h, B15.l, B15.c, 14))
    shut = [x for _d, x in sorted({**hist.shut, **shuts}.items())]
    F["gap"], F["d5"] = (D.open_px - pc) / pc * 100 * ones, (pc / shut[-6] - 1) * 100 * ones
    F["d20"], F["pdmove"] = (pc / np.mean(shut[-20:]) - 1) * 100 * ones, (pc / shut[-2] - 1) * 100 * ones
    span = np.nanmax(D.X[:-1, :, 1], 1) - np.nanmin(D.X[:-1, :, 2], 1)
    F["pdrange"] = span[-1] / span[-11:-1].mean() * ones
    known = bool(hist.days) and hist.days[-1] == yesterday
    F["dvixpd"], F["vixrel"] = vix / (hist.vix[-1] if known else np.nan) - 1, vix / (np.nanmean(hist.vix[-20:]) if known else np.nan) - 1
    F["vday5"] = np.where(np.asarray(G["_lv"], float) > 0, F["vday5"], np.nan)
    X = np.column_stack([np.asarray(F[k], np.float32) for k in FEATS])
    X[~np.isfinite(X) | (t[:, None] > D.done)] = np.nan
    return X


def before_of(folder: Path, day: str, nifty: dict) -> tuple[list, np.ndarray] | None:
    """NIFTY's last 70 sessions before the day, kept from the day's first run on: a later correction of an old candle cannot move a signal of today."""
    p = folder / f"{day}.before.npz"
    if p.exists():
        with np.load(p, allow_pickle=False) as z:
            return [str(x) for x in z["days"]], z["X"].astype(float)
    use = [x for x in sorted(nifty) if x < day and np.isfinite(nifty[x][:, 3]).sum() >= 200][-WARM:]
    if len(use) < 25:
        return None
    X = np.stack([nifty[x] for x in use])
    folder.mkdir(parents=True, exist_ok=True)
    T.save_day(p, {"days": np.array(use), "X": X})
    return use, X


def day_of(S, hist: History, nifty: dict, bank: dict, dte: int, folder: Path, over: bool, now: float) -> Day | None:
    """The session, brought forward to the newest minute the chain and both indices know. A minute already stored stays as it is; `now` is when the new
    ones were seen."""
    path, kept = folder / f"{S.date}.npz", before_of(folder, S.date, nifty)
    if kept is None:
        return None
    days, before = kept
    d = load_day(path)
    if d is None:
        d = {k: np.full(shape, np.nan, kind) for k, (shape, kind) in BLANK.items()}
        d.update(done=-1, dte=dte, final=False, vix=np.nan)
    if not d["final"]:
        ix, bn = (np.full((375, 4), np.nan) if x.get(S.date) is None else np.array(x[S.date], float) for x in (nifty, bank))
        last = lambda x: int(np.flatnonzero(np.isfinite(x))[-1]) if np.isfinite(x).any() else -1  # noqa: E731
        upto = min(S.upto, 374)
        known = min(upto, last(ix[:, 3]), last(bn[:, 3]))
        if over or upto - max(known, d["done"]) > T.LAG:           # an index feed that stopped (one failed answer is waited for): the option prices
            known = upto                           # go on, and NIFTY's last price is in every snapshot, so open trades still reach their exits
        if known > d["done"]:
            new = np.arange(d["done"] + 1, known + 1)
            spot = np.append(np.asarray(S.chain.spot, float), np.nan)[S.at]
            for m in new[~np.isfinite(ix[new, 3])]:
                if m > last(ix[:, 3]) and np.isfinite(spot[m + 1]):
                    a = spot[m] if np.isfinite(spot[m]) else spot[m + 1]
                    ix[m] = a, max(a, spot[m + 1]), min(a, spot[m + 1]), spot[m + 1]
            d["ix"][new], d["seen"][new], d["done"] = ix[new], now, known
            D = Day(S, d, before)
            if np.isfinite(D.open_px):
                with warnings.catch_warnings(), np.errstate(all="ignore"):
                    warnings.simplefilter("ignore")
                    vix, (ph, pl, pc) = S.vix(), D.yesterday
                    past = {"lv": [x for x, k in zip(hist.lv, hist.dte) if k == d["dte"]][-5:]}
                    G = DW.signals(np.asarray(S.bars(), np.float32).astype(float), S.k0, d["ix"], bn[:, 3], vix, (pc, ph, pl), d["dte"], past)
                    X = conditions(D, G, vix, hist, dict(zip(days, (float(x) for x in D.shut))), days[-1])
                d["X"][new] = X[new]
                for k in ("F", "w", "lv"):
                    d[k][new] = np.asarray(G[f"_{k}"], np.float32)[new]
                d["vix"] = float(vix[known])
        d["final"] = bool(over)
        if d["done"] >= 0:
            T.save_day(path, d)
    return Day(S, d, before) if d["done"] >= 0 else None


# ── one strategy, one session ────────────────────────────────────────────────────────────────────────────────────────

def trades_of(v: V, D: Day, cash: float, over: bool, late: float | None = None) -> tuple[list[dict], dict]:
    """The account's trades of the session so far, and what became of its signals. `cash`: its money at the start of the day. late: a signal this program
    saw more than so many seconds after its minute is not traded (nothing is back-filled); None: a test on past days."""
    fate = {"n": 0, "last": None, "taken": None, "why": None}
    out: list[dict] = []
    if D.expiry_in not in v.days:
        return out, fate
    S, free, events = D.S, -1, D.entries(v.entry)
    for i, (m, what) in enumerate(events):
        side = -what if v.inv else what
        if abs(what) == 2 or not v.first <= m <= v.last or (v.side and side != v.side) or not np.isfinite(D.close[m]) or not T.agrees(v, D, m, side):
            continue
        fate.update(n=fate["n"] + 1, last=m, taken=False)
        if out and (out[-1]["open"] or m < free):
            fate["why"] = "a trade was already open"
            continue
        if len(out) >= v.most:
            fate["why"] = "the day's trades are used up"
            continue
        if late is not None and D.d["seen"][m] - S.t_of(m + 1) > late:
            fate["why"] = "it was seen too late"
            continue
        cp = 0 if side > 0 else 1
        j = T.choose(v, D, cp, m)
        if j < 0:
            fate["why"] = "no option at the wanted price or strike"
            continue
        e = next((u for u in range(m + 1, m + 4) if u <= 374 and S.quote(cp, j, u)), None)
        end = v.clock if e is None or not v.hold else min(v.clock, e + v.hold)
        if e is None or e >= end:
            fate["why"] = "waiting for the next quote" if e is None and not over and D.done < m + 3 else "no quote to buy at"
            continue
        buy = S.quote(cp, j, e)[1]
        lots = int(min(cash * min(v.share, .995) / (buy * LOT), D.volume(cp, j, m) // 250 * 25.0 / LOT))
        if lots < 1:
            fate["why"] = "not enough money left for one lot" if cash * min(v.share, .995) < buy * LOT else "the option trades too little"
            continue
        x = run_trade(v, D, cp, j, m, side, what, e, end, buy, [y for y in events[i + 1:] if y[0] > m] if v.flip else (), over)
        Q = lots * LOT
        x.update(lots=lots, net=round(Q * (x["px"] - buy) - T.fees(Q * buy, Q * x["px"], 2 * math.ceil(Q / 1800)), 2), before=cash)
        out.append(x)
        fate.update(taken=True, why=None)
        cash = max(cash + (0.0 if x["open"] else x["net"]), 0.0)
        free = x["free"]
    return out, fate


def run_trade(v: V, D: Day, cp: int, j: int, m0: int, side: int, what: int, e: int, end: int, buy: float, later, over: bool) -> dict:
    """One trade from its entry on snapshot e to its exit, or to the newest minute known. The order inside a minute is the study's: the stop, the target,
    the best price and the moved stop, NIFTY's own stop and target, an opposite signal."""
    S, done, spot = D.S, D.done, float(D.close[m0])
    kind, x = v.stop
    stop = buy * (1 - x / 100) if kind == "pct" and x < 100 else buy - x * D.scale if kind == "pts" and x * D.scale < buy else None
    against = x / 100 * spot if kind == "nifty" else None                     # NIFTY points
    risk, (kind, x) = buy - stop if stop is not None else None, v.target or ("none", 0)          # R4161-01 has no target
    goal = buy * (1 + x / 100) if kind == "pct" else buy + x * D.scale if kind == "pts" else buy + x * risk if kind == "stop" and risk else None
    with_us = x / 100 * spot if kind == "nifty" else x * against if kind == "stop" and against else None
    first_stop, first_goal, top, best = stop, goal, buy, 0.0
    trail, arm, behind = (v.trail + (0, 0))[:3] if v.trail else (None, 0, 0)
    far = risk or buy + 1                                                     # "same" without a stop on the option's price: the study's own distance
    sell = why = at = None
    est, free, out, m = False, None, None, e

    def at_bid(a: int):
        """(snapshot, bid) of the first two-sided quote from snapshot a on; the last price less a double spread when WAIT minutes have none."""
        for u in range(a, min(a + T.WAIT, 376) + 1):
            if u > done + 1:
                break
            q = D.bid(cp, j, u)
            if q:
                return u, q[0], q[2]
        if not over and done + 1 < a + T.WAIT:
            return None, None, False
        p = DW.ffill(S.ltp[cp, j, :min(a, 377) + 1])[-1]
        return a, max(float(p) - 2 * T.usual_gap(p, a), 0.0) if np.isfinite(p) else 0.0, True
    while True:
        if out or m >= end or (over and m > done):
            at, sell, est = at_bid(m)
            if sell is not None:
                why, free = out or "time", at - 1
            break
        if m > done:
            break
        lo, hi = D.reach(cp, j, m)
        if stop is not None and lo <= stop:
            op, q = D.last(cp, j, m), D.bid(cp, j, m)
            p = min(stop, float(op)) if np.isfinite(op) else stop
            sell = max(p - max(2 * T.usual_gap(p, m), (q[1] - q[0]) if q else 0.0), 0.0)
            sell, why, at, free = math.floor(round(sell / .05, 6)) * .05, "stop", m + 1, m
            break
        if goal is not None and m > e and hi >= goal + .05 - 1e-9:
            sell, why, at, free = goal, "target", m + 1, m
            break
        if np.isfinite(hi):
            top = max(top, hi)
        if trail == "same":
            stop = max(stop, top - far) if stop is not None else None
        elif trail == "pct" and top >= buy * (1 + arm / 100):
            stop = max(stop or 0.0, top * (1 - behind / 100))
        elif trail == "pts" and top >= buy + arm * D.scale:
            stop = max(stop or 0.0, top - behind * D.scale)
        if v.cost and top >= buy * (1 + v.cost / 100):
            stop = max(stop or 0.0, buy)
        gain = side * (D.close[m] - spot)
        if np.isfinite(gain):
            best = max(best, gain)
            if against is not None and gain <= (best if trail == "same" else 0.0) - against:
                out = "stop"
            elif with_us is not None and gain >= with_us:
                out = "target"
        if not out and any(t <= m and s in (-what, 2 * what) for t, s in later):
            out = "signal"
        m += 1
    bid = next((D.bid(cp, j, u)[0] for u in range(min(done + 1, 376), e - 1, -1) if D.bid(cp, j, u)), buy)
    return {"K": S.k0 + 50.0 * j, "cp": "P" if cp else "C", "side": side, "t": m0, "e": e, "buy": buy, "sell": sell, "px": bid if sell is None else sell,
            "at": at, "why": why, "open": sell is None, "est": est, "last": bid, "free": free, "moved": stop is not None and stop != first_stop,
            "stop": stop if stop else None, "target": first_goal}


def docs(acct: str, market: str, D: Day, trades: list[dict]) -> list[dict]:
    """The desk's ledger lines. `fixed_qty`: the strategy's own size. One unit risks the whole premium paid; r_net carries the trade's exact charges."""
    out, S = [], D.S
    for x in trades:
        Q, t, buy = LOT * x["lots"], S.t_of(x["e"]), x["buy"]
        sym, gross = DW.symbol(S.exp, x["K"], x["cp"]), Q * (x["px"] - buy)
        why = "open" if x["open"] else ("moved stop" if x["why"] == "stop" and x["moved"] else T.WHY[x["why"]]) + (" (price estimated)" if x["est"] else "")
        out.append({"_id": f"{acct}|{market}|{sym}|{t}|1", "acct": acct, "sym": sym, "side": 1, "date": S.date, "entry_t": t, "exit_t": None if x["open"] else S.t_of(x["at"]),
                    "exit_date": S.date, "entry": round(buy, 2), "stop": round(x["stop"], 2) if x["stop"] else None, "target": round(x["target"], 2) if x["target"] else None,
                    "exit": round(x["px"], 2), "reason": why, "unit": buy, "fixed_qty": Q, "r_net": x["net"] / (Q * buy), "r_gross": gross / (Q * buy),
                    "setup": f"{'Call' if x['cp'] == 'C' else 'Put'}, {x['lots']} lot{'s' if x['lots'] > 1 else ''}, signal at {T.clock(x['t'])}",
                    "cost_r": (gross - x["net"]) / (Q * buy), "open": x["open"], "last": round(x["last"], 2), "margin_inr": round(Q * buy, 2), "net": x["net"]})
    return out
