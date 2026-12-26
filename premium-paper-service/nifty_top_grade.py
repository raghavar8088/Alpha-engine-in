"""Top Grade NIFTY Options Strategies on paper (catalog.TGN; the owner's ask of 26 Dec 2026): twenty-one option BUYERS on NIFTY's nearest weekly
expiry, same-day trades, Rs 10,00,000 of paper money each. TGN-01..20: 20 lots a trade (one lot for every Rs 50,000, as in their backtest),
never more. TGN-21: 5% of the account a trade.
The study: D:/intraday_ai_data/nifty_opt500/goal90 on the owner's PC; the rules, word for word, in nifty_top_grade_rules.py.

NOT PROVEN. They were searched on 24 Dec 2024 - 24 Dec 2026 for +50% a month and 90% winning trades, and show both there. On the years the
search had not seen, 3 Aug 2020 - 23 Dec 2024, the first ten (TGN-01..10, round 330) all lost money: about 84% of the trades won, and one loss
took back more than six wins. The second ten (TGN-11..20, round 500) are later finds of the same search and have not been tried on those years.

TGN-21, the open-interest rule ("Lean: open interest"), is one plain rule that no search chose: +Rs 4,30,952 with one lot from August 2020 to
December 2026, in profit in every year, but the gain a trade has shrunk and 27 of its 77 months lost. It has no stop; its trade is at most a
tenth of what the option traded in five minutes.

A STRATEGY has 5 to 8 entry rules and one account: one position at a time, the first signal is taken, at the same minute the rule that stands
first. Every rule runs its own book, whether the account follows it or not (its trades a day, and no second trade while its own is open), and
the account copies its trade when it is free: exactly the study's way.

THE SIGNALS are eleven kinds, on NIFTY's 1 to 30-minute candles or on the option's own price, with up to three conditions from NIFTY, Bank Nifty,
India VIX and this week's option chain (dw_scalps.signals). THE PRICES are nifty_top10's: buy at the recorded ASK after the signal, sell at the
BID; stops and targets on the option's price are resting orders, a stop filling lower by the wider of the real and twice the usual gap. An
option must have traded 13,000 units in five minutes. NOTHING IS REWRITTEN: minutes and conditions are stored once (DATA/tgn/<date>.npz)."""

from __future__ import annotations

import logging
import math
import warnings
from collections import namedtuple
from pathlib import Path

import numpy as np

import dw_scalps as DW
import nifty_top10 as T
from nifty_top_grade_rules import RULES

log = logging.getLogger("premium.tgn")
SEED_FILE = Path(__file__).resolve().parent / "nifty_top_grade_seed.npz"
CAPITAL, PER_LOT, LOTS, LOT, LIQUID = 1_000_000.0, 50_000.0, 20, 65, 13_000.0
LEAN = {"leanoi": ({"pcr": 1, "oinet15": .5, "oinet30": .5}, 1.403195551207648),                      # the study's weights and fixed scale
        "leanprem": ({"pcr": 1, "oinet15": .5, "oinet30": .5, "dbasis5": 1}, 1.74107291939242),
        "leanall": ({"pcr": 1, "oinet15": .5, "oinet30": .5, "dbasis5": 1, "d20": -1, "fromopen": .5, "r60": .5}, 2.5951744778498553)}
PARTS = ("pcr", "oinet15", "oinet30", "dbasis5")                                                     # each against its last 20 days
CHAIN = ("bn15", "bn30", "bnday", "oinet15", "oinetday", "pcr", "dbasis5", "cshare15", "tshare15", "tshareday", "dvix30", "res15", "rvday", "rng30", "squeeze", "vday5")
FEATS = CHAIN + ("fromopen", "frompc", "dayavg", "r5", "r15", "pos", "range", "gap", "pdmove", "d20", "d5", "e50", "e200", "st15", "st60", "rsi5", "rsi15",
                 "pdpos", "adx15", "pdrange", "vixrel", "dvixpd", "leanoi", "leanprem", "leanall")
V = namedtuple("V", "entry first last most days side inv where strike stop target trail cost hold clock flip")
BOOKS = {k: tuple(V(*r) for r in v) for k, v in RULES.items()}
BOOKS["TGN-21"] = (V(("lean", 1.5, 0.0), 10, 330, 3, (0, 1, 2, 3, 4, 5), 0, False, (), ("itm", 2), (), (), (), 0, 0, 360, True),)      # Lean: open interest
SHARE = {"TGN-21": .05}                                                 # the part of the account in one trade; the others: LOTS


# ── candles ──────────────────────────────────────────────────────────────────────────────────────────────────────────

class Bars(T.Bars):
    """nifty_top10.Bars for any length: the day's last candle may be shorter (30 and 60 minutes from 09:15)."""

    def __init__(self, X, tf: int, done: int):  # noqa: super().__init__ is not called on purpose
        n = -(-375 // tf)
        Z = np.concatenate([X, np.full((len(X), n * tf - 375, 4), np.nan)], 1).reshape(len(X), n, tf, 4)
        ok = np.isfinite(Z[..., 3])
        first, last = ok.argmax(-1)[..., None], (tf - 1 - ok[..., ::-1].argmax(-1))[..., None]
        o, c = np.take_along_axis(Z[..., 0], first, -1)[..., 0], np.take_along_axis(Z[..., 3], last, -1)[..., 0]
        h, lo = np.where(ok, Z[..., 1], -np.inf).max(-1), np.where(ok, Z[..., 2], np.inf).min(-1)
        end, there = np.minimum((np.arange(n) + 1) * tf, 375) - 1, ok.any(-1)
        there[-1, end > done] = False
        d, b = np.nonzero(there)
        self.o, self.h, self.l, self.c = (x[d, b].tolist() for x in (o, h, lo, c))
        self.day, self.end, self.today = d, end[b], len(X) - 1
        now = np.flatnonzero(d == self.today)
        self.a, self.n = int(now[0]) if len(now) else len(d), len(d)


def sma(x, n):
    x = np.asarray(x, float)
    y = np.full(len(x), np.nan)
    if len(x) >= n:
        y[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).mean(-1)
    return y


def std(x, n):
    x = np.asarray(x, float)
    y = np.full(len(x), np.nan)
    if len(x) >= n:
        y[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).std(-1)
    return y


def supertrend(B, n: int, k: float):
    """(line, 1 up / -1 down)"""
    a, h, lo, c = T.rma(T.true_range(B.h, B.l, B.c), n), B.h, B.l, B.c
    up, dn, side = (h[0] + lo[0]) / 2 + k * a[0], (h[0] + lo[0]) / 2 - k * a[0], [1]
    line = [dn]
    for i in range(1, len(c)):
        u, w = (h[i] + lo[i]) / 2 + k * a[i], (h[i] + lo[i]) / 2 - k * a[i]
        up = u if u < up or c[i - 1] > up else up
        dn = w if w > dn or c[i - 1] < dn else dn
        side.append((1 if c[i] > up else -1) if side[-1] < 0 else (-1 if c[i] < dn else 1))
        line.append(dn if side[-1] > 0 else up)
    return np.array(line), np.array(side)


# ── the kinds of signal: [(minute, what), ...] of the running session, known at the end of that minute; what: 1 up, -1 down, 2 an up trade
#    is over, -2 a down trade is over. The names are the study's. ────────────────────────────────────────────────────────

def _edge(B, up, dn, xu, xd, fresh: bool) -> list:
    """Each time a state begins; `fresh`: every day starts without one."""
    out, was = [], (False,) * 4
    for i in range(B.a if fresh else max(B.a - 1, 0), B.n):
        now = (bool(up[i]), bool(dn[i]), bool(xu[i]), bool(xd[i]))
        if i >= B.a:
            t = int(B.end[i])
            if now[2] and not was[2]:
                out.append((t, 2))
            if now[3] and not was[3]:
                out.append((t, -2))
            if now[0] and not was[0]:
                out.append((t, 1))
            elif now[1] and not was[1]:
                out.append((t, -1))
        was = now
    return out


def ddn(D, tf, k, level, pivot, band) -> list:
    B = D.bars(tf)
    c, (line, side), r = np.array(B.c), supertrend(B, 10, k), np.array(T.rsi(B.c, 14))
    up, dn = (side > 0) & (r > level), (side < 0) & (r < 100 - level)
    if pivot:
        h, lo, z = D.yesterday
        p = (h + lo + z) / 3
        up, dn = up & (c > 2 * p - lo), dn & (c < 2 * p - h)
    if band:
        m, s = sma(c, 20), std(c, 20)
        with np.errstate(invalid="ignore"):
            up, dn = up & (c > m + band * s), dn & (c < m - band * s)
    return _edge(B, up, dn, c < line, c > line, True)


def hach(D, tf, n1, n2) -> list:
    B = D.bars(tf)
    o, h, lo, c = (np.array(x) for x in (B.o, B.h, B.l, B.c))
    hc = (o + h + lo + c) / 4
    ho = [(o[0] + c[0]) / 2]
    for i in range(1, len(c)):
        ho.append((ho[-1] + hc[i - 1]) / 2)
    ho = np.array(ho)
    u, d = sma(np.maximum(h, np.maximum(ho, hc)), n1), sma(np.minimum(lo, np.minimum(ho, hc)), n1)
    m = sma(hc, n2) if n2 else hc
    with np.errstate(invalid="ignore"):
        return _edge(B, (hc > u) & (hc >= m), (hc < d) & (hc <= m), hc < d, hc > u, False)


def stv(D, tf, k) -> list:
    """Beyond the Supertrend, the day's average price and the average of 20 candles."""
    B = D.bars(tf)
    c, side, m = np.array(B.c), supertrend(B, 10, k)[1], sma(B.c, 20)
    avg = np.full(B.n, np.nan)
    avg[B.a:] = D.average[B.end[B.a:]]
    with np.errstate(invalid="ignore"):
        return _edge(B, (side > 0) & (c > avg) & (c > m), (side < 0) & (c < avg) & (c < m), side < 0, side > 0, True)


def twap(D, tf, buf) -> list:
    """NIFTY closes on the other side of the day's average price, by `buf` ten-thousandths."""
    out, was = [], 0
    for m in range(tf - 1, min(D.done, 371) + 1, tf):
        c, a = D.close[m], D.average[m]
        if not np.isfinite(c):
            continue
        s = 1 if c > a + buf * c / 1e4 else -1 if c < a - buf * c / 1e4 else 0
        if s and s != was:
            if was or m >= 15:
                out.append((m, s))
            was = s
    return out


def msb(D, tf, k, back) -> list:
    """A close beyond the last swing high or low; back: the return to the candle where that move began."""
    if back:
        return T.by_swing(D, tf, k)
    B = D.bars(tf)
    h, lo, c, out, top, bot = B.h, B.l, B.c, [], None, None
    for i in range(max(2 * k, int(np.searchsorted(B.day, B.today - 10))), B.n):
        q, near = i - k, [z for z in range(i - 2 * k, i + 1) if z != i - k]
        if all(h[z] < h[q] for z in near):
            top = h[q]
        if all(lo[z] > lo[q] for z in near):
            bot = lo[q]
        now, t = i >= B.a and B.end[i] <= 371, int(B.end[i])
        if top is not None and c[i] > top:
            top = None
            if now:
                out.append((t, 1))
        if bot is not None and c[i] < bot:
            bot = None
            if now:
                out.append((t, -1))
    return out


def fvg(D, tf, first, mid) -> list:
    """Price comes back to a gap that three candles left open (first: only gaps beyond the range of the first minutes)."""
    B = D.bars(tf)
    hi = lo = None
    if first:
        if D.done < first - 1 or not np.isfinite(D.high[:first]).any():
            return []
        hi, lo = float(np.nanmax(D.high[:first])), float(np.nanmin(D.low[:first]))
    out, up, dn = [], None, None                                          # (near edge, far edge)
    for i in range(B.a, B.n):
        if B.end[i] > 371:
            break
        t = int(B.end[i])
        if up:
            if B.c[i] < up[1]:
                up = None
            elif B.l[i] <= ((up[0] + up[1]) / 2 if mid else up[0]):
                out.append((t, 1))
                up = None
        if dn:
            if B.c[i] > dn[1]:
                dn = None
            elif B.h[i] >= ((dn[0] + dn[1]) / 2 if mid else dn[0]):
                out.append((t, -1))
                dn = None
        if i - 2 >= B.a:
            far = not first or B.end[i - 1] >= first
            if B.l[i] > B.h[i - 2] and far and (not first or B.c[i - 1] > hi):
                up = (B.l[i], B.h[i - 2])
            if B.h[i] < B.l[i - 2] and far and (not first or B.c[i - 1] < lo):
                dn = (B.h[i], B.l[i - 2])
    return out


def _row(D, cp: int, spot: float, itm: int) -> int:
    j = int(round((math.floor(spot / 50 + .5) * 50 + (50 if cp else -50) * itm - D.S.k0) / 50))
    return j if 0 <= j < D.S.nK else -1


def _premium(D, t0: int, pick: float, rise: float, level: float) -> list:
    """A call and a put are picked at minute t0; each time one closes at the wanted price or above, its side is signalled."""
    if D.done < t0 or not np.isfinite(D.close[t0]):
        return []
    S, row, goal = D.S, [-1, -1], [0.0, 0.0]
    for cp in (0, 1):
        want = (level or pick) * D.scale
        j = T.choose(namedtuple("P", "strike")(("price", level or pick)), D, cp, t0) if want else _row(D, cp, float(D.close[t0]), 0)
        if j < 0 or not D.traded(cp, j, t0, 6) or not S.ltp[cp, j, t0 + 1] > 0:
            continue
        row[cp], goal[cp] = j, want if level else float(S.ltp[cp, j, t0 + 1]) * (1 + rise)
    out, was = [], [False, False]
    for m in range(t0 + 1, min(D.done, 369) + 1):
        for cp in (0, 1):
            if row[cp] < 0 or not D.traded(cp, row[cp], m, 1) or not S.ltp[cp, row[cp], m + 1] > 0:
                continue
            u = bool(S.ltp[cp, row[cp], m + 1] >= goal[cp])
            if u and not was[cp]:
                out.append((m, 1 - 2 * cp))
            was[cp] = u
    return out


def ovw(D, off, cpr) -> list:
    """A call and a put on their own 5-minute candles: a close above the option's average price of the day (and its CPR of yesterday)."""
    S, row, top = D.S, [-1, -1], [0.0, 0.0]
    if not np.isfinite(D.open_px):
        return []
    for cp in (0, 1):
        j = _row(D, cp, D.open_px, off)
        if j >= 0 and cpr:
            y = D.option_yesterday(cp, S.k0 + 50.0 * j)
            if y is None:
                continue
            b = (y[0] + y[1]) / 2
            top[cp] = max(b, 2 * (y[0] + y[1] + y[2]) / 3 - b)
        row[cp] = j
    out, pv, vv, was, over = [], [0.0, 0.0], [0.0, 0.0], [False, False], [False, False]
    for m in range(4, min(D.done, 369) + 1, 5):
        for cp in (0, 1):
            j = row[cp]
            if j < 0 or not D.traded(cp, j, m, 5) or not S.ltp[cp, j, m + 1] > 0:
                continue
            p, v = float(S.ltp[cp, j, m + 1]), D.volume(cp, j, m) // 250 + .5
            pv[cp] += p * v
            vv[cp] += v
            w = pv[cp] / vv[cp]
            if p < w and over[cp]:
                out.append((m, 2 - 4 * cp))
            u = p > w and p > top[cp] and m >= 9
            if u and not was[cp]:
                out.append((m, 1 - 2 * cp))
            was[cp], over[cp] = u, p >= w
    return out


def lean(D, a, b) -> list:
    """The open interest leans to one side by `a` or more: -1.5 and below is a signal down. The trade is over when it is back at `b`."""
    out, was, on = [], (False, False), 0
    for m in range(9, min(D.done, 371) + 1):
        v = D.feature("leanoi", m)
        up, dn = v >= a, v <= -a
        if on and on * v <= b:
            out.append((m, 2 * on))
            on = 0
        if up and not was[0]:
            out.append((m, 1))
            on = 1
        elif dn and not was[1]:
            out.append((m, -1))
            on = -1
        was = up, dn
    return out


ENTRY = {"lean": lean, "orb": T.by_range, "ddn": ddn, "hach": hach, "msb": msb, "fvg": fvg, "ovw": ovw, "stv": stv, "twap": twap,
         "pmom": lambda D, t0, pick, rise: _premium(D, t0, pick, rise / 100, 0.0), "plvl": lambda D, t0, level: _premium(D, t0, 0.0, 0.0, level)}


# ── the sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────

BLANK = {"ix": ((375, 4), float), "X": ((375, len(FEATS)), np.float32), "Z": ((375, len(PARTS)), np.float32), "F": ((375,), np.float32),
         "w": ((375,), np.float32), "lv": ((375,), np.float32)}


def load_day(path: Path) -> dict | None:
    if path.exists():
        try:
            with np.load(path, allow_pickle=False) as z:
                d = {k: np.array(z[k]) for k in (*BLANK, "opt")}
                if all(d[k].shape == BLANK[k][0] for k in BLANK):
                    return {**d, "done": int(z["done"]), "dte": int(z["dte"]), "final": bool(z["final"]), "vix": float(z["vix"])}
        except Exception:  # noqa: BLE001 - an unreadable file is worked out again
            log.warning("unreadable %s", path)
    return None


def stored_days(folder: Path, final_only: bool = False) -> list[str]:
    days = sorted(f.name[:10] for f in Path(folder).glob("????-??-??.npz"))
    return [x for x in days if not final_only or (load_day(Path(folder) / f"{x}.npz") or {}).get("final")]


def seed_end() -> str:
    with np.load(SEED_FILE, allow_pickle=False) as z:
        return str(z["days"][-1])


def day_stats(Z: np.ndarray) -> np.ndarray:
    """[parts, 2]: mean and spread of each part of the chain's lean over the day, minutes 20 to 330."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        x = np.asarray(Z[20:331], float)
        return np.column_stack([np.nanmean(x, 0), np.nanvar(x, 0)])


def option_table(S) -> np.ndarray:
    """[contracts, 6]: expiry (days since 1970), strike, call 0 / put 1, the day's high, low and last price: what tomorrow's CPR needs."""
    out = []
    for (exp, K, c), q in S.chain.q.items():
        x = np.asarray(q, float)[:, 0]
        v = np.asarray(q, float)[:, 4]
        x = x[np.isfinite(x) & (x > 0)]
        if len(x) and np.nanmax(v, initial=0) > 0:
            out.append((float(np.datetime64(exp, "D").astype(int)), K, 0.0 if c == "C" else 1.0, x.max(), x.min(), x[-1]))
    return np.array(out, float).reshape(-1, 6)


class History:
    """What earlier sessions give to a later one. The study's until 24 Dec 2026 (nifty_top_grade_seed.npz), this desk's own after that."""

    def __init__(self, before: str | None = None):
        with np.load(SEED_FILE, allow_pickle=False) as z:
            keep = [i for i, x in enumerate(z["days"]) if before is None or str(x) < before]
            self.days, self.dte = [str(z["days"][i]) for i in keep], [int(z["dte"][i]) for i in keep]
            self.lv, self.vix = [z["lv"][i].astype(float) for i in keep], [float(z["vix"][i]) for i in keep]
            self.stats = [z["stats"][i].astype(float) for i in keep]
            self.shut = {str(d): float(c) for d, c in zip(z["ixdays"], z["shut"]) if before is None or str(d) < before}
            self.opt = z["opt"].astype(float) if keep and self.days[-1] == str(z["days"][-1]) else np.zeros((0, 6))

    def add(self, day: str, d: dict) -> None:
        self.days.append(day)
        self.dte.append(d["dte"])
        self.lv.append(np.where(d["lv"] > 0, d["lv"], np.nan).astype(float))              # no volume at all: a hole in the recording
        self.vix.append(d["vix"])
        self.stats.append(day_stats(d["Z"]))
        self.opt = d["opt"]


class Day(T.Day):
    def __init__(self, S, d: dict, before: np.ndarray, opt: np.ndarray):
        super().__init__(S, d, before)
        self._opt, self._reach, self._beyond = opt, {}, {}
        y = before[-1]
        c = self.close
        self.average = np.cumsum(np.nan_to_num(c)) / np.maximum(np.cumsum(np.isfinite(c)), 1)        # the day's average close
        self.yesterday = float(np.nanmax(y[:, 1])), float(np.nanmin(y[:, 2])), float(self.shut[-1])

    def bars(self, tf: int) -> Bars:
        if tf not in self._bars:
            self._bars[tf] = Bars(self.X, tf, self.done)
        return self._bars[tf]

    def entries(self, rule: tuple) -> list:
        if rule not in self._entries:
            self._entries[rule] = ENTRY[rule[0]](self, *rule[1:])
        return self._entries[rule]

    def feature(self, name: str, m: int) -> float:
        return float(self.d["X"][m, FEATS.index(name)])

    def volume(self, cp: int, j: int, m: int) -> float:
        """Units traded in the five minutes that end with minute m."""
        v = self.S.cum[cp, j, max(m - 4, 0):m + 2]
        v = v[np.isfinite(v)]                                     # a strike the recorder has only just begun to show: what it saw, no more
        return float(v[-1] - (v[0] if m > 4 or len(v) > 5 else 0.0)) if len(v) and np.isfinite(self.S.cum[cp, j, m + 1]) else 0.0

    def beyond(self, cp: int, j: int, u: int) -> float | None:
        """The worth of a contract on snapshot u when NIFTY has moved so far that the recorder, which keeps the strikes around it, no longer
        shows this one: what it is in the money by, on the chain's own NIFTY future. None: the strike is, or should be, in the recording."""
        S, k = self.S, (cp, j, u)
        if k not in self._beyond:
            v, seen = None, np.flatnonzero((S.ltp[0, :, u] > 0) & (S.ltp[1, :, u] > 0))
            if len(seen) >= 6 and not S.ltp[cp, j, u] > 0 and not seen[0] <= j <= seen[-1]:
                K, gap = S.k0 + 50.0 * seen, S.ltp[0, seen, u] - S.ltp[1, seen, u]
                near = np.argsort(np.abs(gap))[:3]                                          # put-call parity at the three strikes nearest the money
                f = float(np.median(K[near] + gap[near]))
                v = max((f - (S.k0 + 50.0 * j)) * (-1 if cp else 1), .05)
            self._beyond[k] = v
        return self._beyond[k]

    def last(self, cp: int, j: int, u: int) -> float:
        v = self.beyond(cp, j, u)
        return float(self.S.ltp[cp, j, u]) if v is None else v

    def bid(self, cp: int, j: int, u: int):
        """(bid, ask, estimated?) on snapshot u, or None."""
        q, v = self.S.quote(cp, j, u), self.beyond(cp, j, u)
        return (*q, False) if q else None if v is None else (max(v - 2 * T.usual_gap(v, u), 0.0), v + 2 * T.usual_gap(v, u), True)

    def option_yesterday(self, cp: int, K: float):
        if len(self._opt):
            w = (self._opt[:, 0] == float(np.datetime64(self.S.exp, "D").astype(int))) & (self._opt[:, 1] == K) & (self._opt[:, 2] == cp)
            if w.any():
                return self._opt[w][0, 3:]
        return None

    def reach(self, cp: int, j: int, m: int):
        k = (cp, j, m)
        if k not in self._reach:
            x = [v for v in (self.beyond(cp, j, m), self.beyond(cp, j, m + 1)) if v is not None]
            lo, hi = T.reach(self.S, self.d, cp, j, m, self.S.k0 + 50.0 * j)
            self._reach[k] = (float(np.nanmin([lo, *x])), float(np.nanmax([hi, *x]))) if x else (lo, hi)
        return self._reach[k]


def conditions(D: Day, G: dict, vix, hist: History, yesterday: str) -> np.ndarray:
    """[375, FEATS]: every condition at the end of every minute, in the study's units."""
    F = {k: np.asarray(G[k], float) for k in CHAIN}
    de, c, t = DW.ffill(np.asarray(G["dayem"], float)), D.close, np.arange(375)
    ones, (ph, pl, pc) = np.ones(375), D.yesterday
    hi, lo = np.maximum.accumulate(np.nan_to_num(D.high, nan=-1e9)), np.minimum.accumulate(np.nan_to_num(D.low, nan=1e9))
    F["pos"] = np.where(hi > lo, (c - lo) / (hi - lo) - .5, np.nan)
    F["range"] = (hi - lo) / de
    F["dayavg"] = (c - D.average) / de
    F["fromopen"], F["frompc"], F["pdpos"] = (c - D.open_px) / de, (c - pc) / de, (c - (ph + pl) / 2) / (ph - pl)
    for k in (5, 15):
        F[f"r{k}"] = (c - DW.lag(c, k)) / de
    B5, B15, B60 = D.bars(5), D.bars(15), D.bars(60)
    for n in (50, 200):
        F[f"e{n}"] = (c - B5.by_minute(T.ema(B5.c, n))) / de
    F["rsi5"], F["rsi15"] = B5.by_minute(T.rsi(B5.c, 14)) - 50, B15.by_minute(T.rsi(B15.c, 14)) - 50
    F["adx15"] = B15.by_minute(T.adx(B15.h, B15.l, B15.c, 14))
    F["st15"], F["st60"] = (B.by_minute(supertrend(B, 10, 3.0)[1]) for B in (B15, B60))
    shut = [x for _d, x in sorted({**hist.shut, **D.shuts}.items())]                          # NIFTY's daily closes before today
    F["gap"], F["d5"], F["pdmove"] = (D.open_px - pc) / pc * 100 * ones, (pc / shut[-6] - 1) * 100 * ones, (pc / shut[-2] - 1) * 100 * ones
    F["d20"] = (pc / np.mean(shut[-20:]) - 1) * 100 * ones
    span = np.nanmax(D.X[:-1, :, 1], 1) - np.nanmin(D.X[:-1, :, 2], 1)
    F["pdrange"] = span[-1] / span[-11:-1].mean() * ones
    known = bool(hist.days) and hist.days[-1] == yesterday
    F["dvixpd"], F["vixrel"] = vix / (hist.vix[-1] if known else np.nan) - 1, vix / (np.nanmean(hist.vix[-20:]) if known else np.nan) - 1
    F["vday5"] = np.where(np.asarray(G["_lv"], float) > 0, F["vday5"], np.nan)
    # the lean of the option chain: its parts against their own last 20 days
    z, st = {}, np.stack(hist.stats[-20:])
    for i, k in enumerate(PARTS):
        z[k] = (np.asarray(G[k], float) - np.nanmean(st[:, i, 0])) / np.sqrt(np.nanmean(st[:, i, 1]) + np.nanvar(st[:, i, 0]))
    v = np.array([shut[k - 1] / np.mean(shut[k - 20:k]) - 1 for k in range(20, len(shut) + 1)])
    z["d20"] = v[-1] / np.sqrt(np.mean(v[-61:-1] ** 2)) * ones
    z["fromopen"], z["r60"] = F["fromopen"] / .73, (c - DW.lag(c, 60)) / de / .33
    for name, (parts, scale) in LEAN.items():
        F[name] = sum(w * np.clip(np.nan_to_num(z[k]), -2.5, 2.5) for k, w in parts.items()) / scale
    X = np.column_stack([np.asarray(F[k], np.float32) for k in FEATS])
    X[~np.isfinite(X) | (t[:, None] > D.done)] = np.nan
    return X


def day_of(S, hist: History, before: np.ndarray, days_before: list, ix, bn, dte: int, folder: Path, over: bool) -> Day | None:
    """The session, brought forward to the newest minute the chain and both indices know. A minute already stored stays as it is."""
    path, yesterday, opt = folder / f"{S.date}.npz", days_before[-1], hist.opt
    if not hist.days or hist.days[-1] != yesterday:
        opt = np.zeros((0, 6))
    d = load_day(path)
    if d is None:
        d = {k: np.full(shape, np.nan, kind) for k, (shape, kind) in BLANK.items()}
        d.update(done=-1, dte=dte, final=False, vix=np.nan, opt=np.zeros((0, 6)))

    def day():
        D = Day(S, d, before, opt)
        D.shuts = dict(zip(days_before, (float(x) for x in D.shut)))
        return D
    if not d["final"]:
        ix, bn = (np.full((375, 4), np.nan) if x is None else np.array(x, float) for x in (ix, bn))
        last = lambda x: int(np.flatnonzero(np.isfinite(x))[-1]) if np.isfinite(x).any() else -1  # noqa: E731
        upto = min(S.upto, 374)
        known = min(upto, last(ix[:, 3]), last(bn[:, 3]))
        if over or upto - known > T.LAG:           # an index feed that stopped: the option prices go on, and NIFTY's last price is in
            known = upto                           # every snapshot, so open trades still reach their exits
        if known > d["done"]:
            new = np.arange(d["done"] + 1, known + 1)
            spot = np.append(np.asarray(S.chain.spot, float), np.nan)[S.at]
            for m in new[~np.isfinite(ix[new, 3])]:
                if m > last(ix[:, 3]) and np.isfinite(spot[m + 1]):
                    a = spot[m] if np.isfinite(spot[m]) else spot[m + 1]
                    ix[m] = a, max(a, spot[m + 1]), min(a, spot[m + 1]), spot[m + 1]
            d["ix"][new] = ix[new]
            d["done"] = known
            D = day()
            if np.isfinite(D.open_px):
                with warnings.catch_warnings(), np.errstate(all="ignore"):
                    warnings.simplefilter("ignore")
                    vix, (ph, pl, pc) = S.vix(), D.yesterday
                    past = {"lv": [x for x, k in zip(hist.lv, hist.dte) if k == d["dte"]][-5:]}
                    G = DW.signals(np.asarray(S.bars(), np.float32).astype(float), S.k0, d["ix"], bn[:, 3], vix, (pc, ph, pl), d["dte"], past)
                    X = conditions(D, G, vix, hist, yesterday)
                d["X"][new] = X[new]
                d["Z"][new] = np.column_stack([np.asarray(G[k], np.float32) for k in PARTS])[new]
                for k in ("F", "w", "lv"):
                    d[k][new] = np.asarray(G[f"_{k}"], np.float32)[new]
                d["vix"] = float(vix[known])
        d["final"] = bool(over)
        if d["final"]:
            d["opt"] = option_table(S)
        if d["done"] >= 0:
            T.save_day(path, d)
    return day() if d["done"] >= 0 else None


# ── one entry rule, one session ──────────────────────────────────────────────────────────────────────────────────────

def rule_trades(v: V, D: Day, over: bool, money: float = 0.0) -> tuple[list[dict], list[tuple]]:
    """The rule's own trades of the session so far, and its signals that no trade came from: [(minute, why)].
    money: for a strategy sized by its account (SHARE), what it may put into one trade."""
    out, left, free = [], [], -1
    if D.expiry_in not in v.days:
        return out, left
    S, events = D.S, D.entries(v.entry)
    for i, (m, what) in enumerate(events):
        side = -what if v.inv else what
        if abs(what) == 2 or not v.first <= m <= v.last or (v.side and side != v.side) or not T.agrees(v, D, m, side) or not np.isfinite(D.close[m]):
            continue
        if out and (out[-1]["open"] or m < free):
            left.append((m, "a trade was already open"))
            continue
        if len(out) >= v.most:
            left.append((m, "the day's trades are used up"))
            continue
        cp = 0 if side > 0 else 1
        j = T.choose(v, D, cp, m)
        if j < 0:
            left.append((m, "no option at the wanted price or strike"))
            continue
        e = next((u for u in range(m + 1, m + 4) if u <= 374 and S.quote(cp, j, u)), None)
        end = v.clock if e is None or not v.hold else min(v.clock, e + v.hold)
        if e is None or e >= end:
            left.append((m, "waiting for the next quote" if e is None and not over and D.done < m + 3 else "no quote to buy at"))
            continue
        buy = S.quote(cp, j, e)[1]
        room = D.volume(cp, j, m) // 250 * 25.0 / LOT                          # lots: a tenth of five minutes' volume
        if buy * LOT > (money or PER_LOT) or (room < 1 if money else D.volume(cp, j, m) < LIQUID):
            left.append((m, "one lot costs more than a trade may" if buy * LOT > (money or PER_LOT) else "the option trades too little"))
            continue
        x = run_trade(v, D, cp, j, m, side, what, e, end, buy, events[i + 1:] if v.flip else (), over)
        x["room"] = int(room)
        out.append(x)
        free = x["free"]
    return out, left


def run_trade(v: V, D: Day, cp: int, j: int, m0: int, side: int, what: int, e: int, end: int, buy: float, later, over: bool) -> dict:
    """One trade from its entry on snapshot e to its exit, or to the newest minute known (nifty_top10's way, with these rules' stops)."""
    S, done, spot = D.S, D.done, float(D.close[m0])
    kind, x = v.stop or (None, 0)
    stop = buy * (1 - x / 100) if kind == "pct" and x < 100 else buy - x * D.scale if kind == "pts" and x * D.scale < buy else None
    against = x / 100 * spot if kind == "nifty" else None                     # NIFTY points
    risk, (kind, x) = buy - stop if stop is not None else None, v.target or (None, 0)
    goal = buy * (1 + x / 100) if kind == "pct" else buy + x * D.scale if kind == "pts" else buy + x * risk if kind == "stop" and risk else None
    with_us = x / 100 * spot if kind == "nifty" else x * against if kind == "stop" and against else None
    first_stop, first_goal, top, best = stop, goal, buy, 0.0
    trail, arm, behind = (v.trail + (0, 0))[:3] if v.trail else (None, 0, 0)
    later = [y for y in later if y[0] > m0]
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
                why, free = out or "time", m - 1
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
            stop = max(stop, top - risk) if stop is not None else None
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


# ── one strategy: its rules share the account ────────────────────────────────────────────────────────────────────────

def trades_of(book: tuple, D: Day, cash: float, over: bool, start_t: int = 0, may=None, share: float = 0.0) -> tuple[list[dict], dict]:
    """The account's trades of the session so far, and its latest signal's fate. `cash`: its money at the start of the day.
    may(strike, call/put, snapshot time): False skips an entry this desk can no longer take (it was not recorded in time)."""
    S, asks, left = D.S, [], []
    for n, v in enumerate(book):
        got, no = rule_trades(v, D, over, max(cash * share, 1.0) if share else 0.0)
        asks += [(x["t"], n, x) for x in got]
        left += [(m, n, why) for m, why in no]
    out, free = [], -1
    for m, n, x in sorted(asks, key=lambda q: q[:2]):
        if S.t_of(x["e"]) < start_t:
            continue
        if out and (out[-1]["open"] or m < free):
            left.append((m, n, "a trade was already open"))
            continue
        lots = min(x["room"], int(cash * share // (x["buy"] * LOT))) if share else min(LOTS, int(min(cash, CAPITAL) // (x["buy"] * LOT)))
        if lots < 1:
            left.append((m, n, "not enough money left for one lot"))
            continue
        if may is not None and not may(x["K"], x["cp"], S.t_of(x["e"])):
            left.append((m, n, "the desk saw it too late"))
            continue
        Q = lots * LOT
        net = Q * (x["px"] - x["buy"]) - T.fees(Q * x["buy"], Q * x["px"], 2 * math.ceil(Q / 1800))
        out.append({**x, "lots": lots, "net": net, "rule": n + 1})
        cash += 0.0 if x["open"] else net
        free = x["free"]
    every = sorted([(x["t"], x["rule"] - 1, None) for x in out] + [q for q in left if S.t_of(q[0] + 1) >= start_t], key=lambda q: q[:2])
    fate = {"n_today": len(every), "last_t": S.t_of(every[-1][0] + 1) if every else None, "today": bool(every),
            "taken": every[-1][2] is None if every else None, "why": every[-1][2] if every else None}
    return out, fate


def trade_id(acct: str, market: str, exp: str, K: float, cp: str, entry_t: int) -> str:
    return f"{acct}|{market}|{DW.symbol(exp, K, cp)}|{entry_t}|1"


def docs(acct: str, market: str, D: Day, trades: list[dict]) -> list[dict]:
    """Ledger documents, as nifty_top10.docs: `fixed_qty` is the strategy's own size, r_net carries the trade's exact charges."""
    out, S = [], D.S
    for x in trades:
        Q, entry_t = LOT * x["lots"], S.t_of(x["e"])
        gross = Q * (x["px"] - x["buy"])
        why = "open" if x["open"] else ("moved stop" if x["why"] == "stop" and x["moved"] else T.WHY[x["why"]]) + (" (price estimated)" if x["est"] else "")
        out.append({
            "_id": trade_id(acct, market, S.exp, x["K"], x["cp"], entry_t), "acct": acct, "book": f"{acct}|{market}", "mkt": market,
            "sym": DW.symbol(S.exp, x["K"], x["cp"]), "variant": acct.split("-", 1)[1],
            "setup": f"{'Call' if x['cp'] == 'C' else 'Put'}, {x['lots']} lot{'s' if x['lots'] > 1 else ''}, rule {x['rule']}, signal at {T.clock(x['t'])}",
            "side": 1, "date": S.date, "entry_t": entry_t, "exit_t": None if x["open"] else S.t_of(x["at"]), "exit_date": S.date,
            "entry": round(x["buy"], 2), "stop": round(x["stop"], 2) if x["stop"] else None,
            "target": round(x["target"], 2) if x["target"] else None, "exit": round(x["px"], 2), "reason": why,
            "unit": round(x["buy"], 2), "fixed_qty": Q, "r_net": x["net"] / (Q * x["buy"]), "r_gross": gross / (Q * x["buy"]),
            "cost_r": (gross - x["net"]) / (Q * x["buy"]), "open": x["open"], "last": round(x["last"], 2), "rank": None})
    return out


class Pass:
    """The sessions from `first` on. `chains`: the recorded sessions to trade or to bring up to date; every other finished session since
    the seed comes from the store, as history."""

    def __init__(self, chains: list, markets: dict, first: str, folder: Path, holidays, today: str, closed: bool = False):
        self.sessions = []
        by_day = {c.date: c for c in chains}
        H = History(min(by_day) if by_day else None)
        after = H.days[-1] if H.days else ""
        nifty, bank = T.index_days(markets["NIFTY"]), T.index_days(markets["BANKNIFTY"])
        for day in sorted(set(by_day) | {x for x in stored_days(folder) if after < x < today}):
            kept = load_day(folder / f"{day}.npz")
            if day not in by_day:
                if kept is not None and kept["done"] >= 0:
                    H.add(day, kept)
                    nifty.setdefault(day, kept["ix"])
                continue
            S = DW.Session(by_day[day])
            older = [x for x in sorted(nifty) if x < day and np.isfinite(nifty[x][:, 3]).sum() >= 200]
            if S.exp is None or S.empty or S.upto < 0 or len(older) < 25 or len(H.stats) < 10:
                continue
            over = day < today or closed
            D = day_of(S, H, np.stack([nifty[x] for x in older[-70:]]), older[-70:], nifty.get(day), bank.get(day),
                       DW.trading_days_left(day, S.exp, holidays), folder, over)
            if D is None:
                continue
            if day >= first:
                self.sessions.append((D, over))
            H.add(day, D.d)

    def run(self, acct: str, market: str, start_t: int, since: str = "", cash: float = CAPITAL, may=None) -> tuple[list[dict], dict]:
        """The strategy's ledger documents from `since` on; `cash`: its money before that day. may(trade id, entry time)."""
        out, fate = [], {}
        for D, over in self.sessions:
            if D.date < since:
                continue
            ask = None if may is None else (lambda K, cp, u, D=D: may(trade_id(acct, market, D.S.exp, K, cp, u), u))
            tr, fate = trades_of(BOOKS[acct], D, cash, over, start_t, ask, SHARE.get(acct, 0.0))
            fate["today"] = fate["today"] and not over
            cash += sum(x["net"] for x in tr if not x["open"])
            out += docs(acct, market, D, tr)
        return out, fate
