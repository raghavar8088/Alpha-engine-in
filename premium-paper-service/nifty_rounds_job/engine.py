"""Rounds 1000 and 1900 of the 2,000-round NIFTY option search on paper (the owner, 29 Dec 2026: "at 1000 rounds top 20 strategies and 1900 rounds top 20
strategies into paper trading in the premium strategies module"): 40 option BUYERS on NIFTY's nearest weekly expiry, same-day trades, Rs 10,00,000 of paper money
each, the whole account in every trade (three strategies: 75%, one: half of it), whole lots, profit reinvested - exactly as in the backtest. rules.py has the
settings; ten strategies are in both lists, so they make the same trades twice.

NOT PROVEN. They are the highest profits among 3 crore (round 1000) and 5.7 crore (round 1900) versions tried on 24 Dec 2024 - 24 Dec 2026. On the years the search
had not seen, 3 Aug 2020 - 23 Dec 2024, 24 of the 25 that were tried lost nearly the whole account. Only their trades from their start on test them.

THE PROGRAMS are the desk's own: nifty_top10 (T) and nifty_top_grade (TG) have the candles, the prices, most kinds of signal and the walk through a trade; here are
the kinds of signal and the conditions they do not have, and the size of a trade. THE PRICES: bought at the recorded ASK after the signal, sold at the BID; stops
and targets on the option's own price are resting orders, a stop filling lower by the wider of the real and twice the usual gap; at most a tenth of what the option
traded in five minutes. NOTHING IS REWRITTEN: NIFTY's minutes and the conditions are stored once (<folder>/<date>.npz) and never worked out again. Numpy only."""

from __future__ import annotations

import logging
import math
import warnings
from collections import namedtuple
from pathlib import Path

import dw_scalps as DW
import nifty_top10 as T
import nifty_top_grade as TG
import numpy as np
from rules import RULES

log = logging.getLogger("premium.rounds")
SEED_FILE = Path(TG.__file__).resolve().parent / "nifty_top_grade_seed.npz"              # the study's sessions until 24 Dec 2026
CAPITAL, LOT = 1_000_000.0, 65
CHAIN = ("bn15", "bn30", "bnday", "oinet15", "oinet30", "oinetday", "pcr", "dpcr30", "dbasis5", "cshare15", "tshare15", "rvday", "rng30", "squeeze", "vsurge5",
         "vday5", "div60")                                                               # from dw_scalps.signals
FEATS = CHAIN + ("fromopen", "frompc", "dayavg", "r15", "r30", "r60", "pos", "gap", "pdmove", "d20", "d5", "e50", "e200", "rsi5", "rsi15", "pdpos", "adx15",
                 "pdrange", "vixrel", "dvixpd")
V = namedtuple("V", "entry first last most days side inv where strike stop target trail cost hold clock flip share")
BOOKS = {k: V(*r) for k, r in RULES.items()}


# ── the kinds of signal that the two older sets do not have: [(minute, what), ...] of the running session, known at the end of that minute;
#    what: 1 up, -1 down, 2 an up trade is over, -2 a down trade is over ───────────────────────────────────────────────

def st(D, tf, n, k) -> list:
    """The Supertrend turns over."""
    B = D.bars(tf)
    side = TG.supertrend(B, n, k)[1]
    return [(int(B.end[i]), int(side[i])) for i in range(max(B.a, 1), B.n) if side[i] != side[i - 1]]


def macd(D, tf, spans, zero) -> list:
    """MACD crosses its signal line (zero: only on its own side of zero)."""
    B = D.bars(tf)
    m = np.array(T.ema(B.c, spans[0])) - np.array(T.ema(B.c, spans[1]))
    d = m - np.array(T.ema(m.tolist(), spans[2]))
    out = []
    for i in range(max(B.a, 1), B.n):
        if d[i] > 0 >= d[i - 1] and (not zero or m[i] > 0):
            out.append((int(B.end[i]), 1))
        elif d[i] < 0 <= d[i - 1] and (not zero or m[i] < 0):
            out.append((int(B.end[i]), -1))
    return out


def brah(D, tf, k, near) -> list:
    """Supertrend and MACD both turned the same way within three candles, close to the day's average price."""
    B = D.bars(tf)
    c, side = np.array(B.c), TG.supertrend(B, 20, k)[1]
    m = np.array(T.ema(B.c, 12)) - np.array(T.ema(B.c, 26))
    d = m - np.array(T.ema(m.tolist(), 9))
    p, avg = np.append(np.nan, d[:-1]), np.full(B.n, np.nan)
    avg[B.a:] = D.average[B.end[B.a:]]
    lately = lambda x: x | np.append(False, x[:-1]) | np.append([False, False], x[:-2])  # noqa: E731
    turned = lately(np.append(False, side[1:] != side[:-1]))
    with np.errstate(invalid="ignore"):
        ok = np.abs(c - avg) <= near / 25000 * c
        return TG._edge(B, ok & (side > 0) & (d > 0) & turned & lately((d > 0) & (p <= 0)), ok & (side < 0) & (d < 0) & turned & lately((d < 0) & (p >= 0)),
                        side < 0, side > 0, True)


def donch(D, back, tf, buf) -> list:
    """A close beyond everything of the `back` minutes before the candle, once until the other side comes."""
    out, was = [], 0
    for m in range(back, min(D.done, 371) + 1):
        a, z = max(m - back - tf + 1, 0), m - tf + 1
        if (m + 1) % tf or not np.isfinite(D.close[m]) or not np.isfinite(D.high[a:z]).any():
            continue
        hi, lo = float(np.nanmax(D.high[a:z])), float(np.nanmin(D.low[a:z]))
        s = 1 if D.close[m] > hi + buf / 1e4 * hi else -1 if D.close[m] < lo - buf / 1e4 * hi else 0
        if s and s != was:
            out.append((m, s))
            was = s
    return out


def first(D, tf, body) -> list:
    """The day's first candle closes at least `body` % away from its open."""
    B = D.bars(tf)
    if B.a >= B.n or B.end[B.a] != tf - 1:
        return []
    x = (B.c[B.a] - B.o[B.a]) / B.o[B.a] * 100
    return [(tf - 1, 1 if x > 0 else -1)] if abs(x) >= max(body, 1e-9) else []


def move(D, minutes, least) -> list:
    """NIFTY has moved `least` % or more in the last minutes: each time that begins."""
    out, was = [], 0
    for m in range(minutes, min(D.done, 371) + 1):
        x = (D.close[m] / D.close[m - minutes] - 1) * 100
        s = 1 if x >= least else -1 if x <= -least else 0
        if s and s != was:
            out.append((m, s))
        was = s
    return out


def level(D, kind, mode, tf, buf) -> list:
    """The day's pivot is touched and the candle closes back on the side it came from. A close on the other side ends a trade."""
    if (kind, mode) != (2, 1):
        raise ValueError("only the touch of the pivot is known here")
    p, out, last = sum(D.yesterday) / 3, [], D.open_px
    for m in range(tf - 1, min(D.done, 371) + 1, tf):
        h, lo, c = D.high[m - tf + 1:m + 1], D.low[m - tf + 1:m + 1], D.close[m]
        if not np.isfinite(c) or not np.isfinite(h).any():
            continue
        if c < p <= last:
            out.append((m, 2))
        if c > p >= last:
            out.append((m, -2))
        if last > p and np.nanmin(lo) <= p + buf / 1e4 * p and c > p:
            out.append((m, 1))
        elif last < p and np.nanmax(h) >= p - buf / 1e4 * p and c < p:
            out.append((m, -1))
        last = c
    return out


def _known(f, **only):
    """A kind of signal of the older sets, which know it with these settings only."""
    def g(D, *a):
        for i, x in only.items():
            if a[int(i[1:])] != x:
                raise ValueError(f"setting {i} is {a[int(i[1:])]}, only {x} is known here")
        return f(D, a)
    return g


ENTRY = {**{k: TG.ENTRY[k] for k in ("orb", "ddn", "msb", "fvg", "twap", "pmom")}, "sra": T.by_trend, "st": st, "macd": macd, "brah": brah, "donch": donch,
         "first": first, "move": move, "level": level,
         "pull": _known(lambda D, a: T.by_pullback(D, a[0], *a[1]), _2=0),                # candles, the two averages, no opening range
         "sweep": _known(lambda D, a: T.by_hunt(D, a[1]), _0=5),                          # the last full hour from 09:15
         "oc": _known(lambda D, a: T.by_option(D, a[0], a[2]), _1=0, _3=1)}               # at the money, under the low of its first minutes


# ── the sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────

BLANK = {"ix": ((375, 4), float), "X": ((375, len(FEATS)), np.float32), "F": ((375,), np.float32), "w": ((375,), np.float32), "lv": ((375,), np.float32),
         "seen": ((375,), float)}                                                        # seen: when this job had the minute (seconds since 1970)


def load_day(path: Path) -> dict | None:
    if path.exists():
        try:
            with np.load(path, allow_pickle=False) as z:
                d = {k: np.array(z[k]) for k in BLANK}
                if all(d[k].shape == BLANK[k][0] for k in BLANK) and tuple(str(x) for x in z["feats"]) == FEATS:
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


class History:
    """What earlier sessions give to a later one: option volume by the minute, India VIX and NIFTY's close. The study's until 24 Dec 2026, this job's own after."""

    def __init__(self, before: str | None = None):
        with np.load(SEED_FILE, allow_pickle=False) as f:
            z = {k: f[k] for k in ("days", "dte", "lv", "vix", "ixdays", "shut")}
        keep = [i for i, x in enumerate(z["days"]) if before is None or str(x) < before]
        self.days, self.dte = [str(z["days"][i]) for i in keep], [int(z["dte"][i]) for i in keep]
        self.lv, self.vix = [z["lv"][i].astype(float) for i in keep], [float(z["vix"][i]) for i in keep]
        self.shut = {str(d): float(c) for d, c in zip(z["ixdays"], z["shut"]) if before is None or str(d) < before}

    def add(self, day: str, d: dict) -> None:
        self.days.append(day)
        self.dte.append(d["dte"])
        self.lv.append(np.where(d["lv"] > 0, d["lv"], np.nan).astype(float))              # no volume at all: a hole in the recording
        self.vix.append(d["vix"])


class Day(TG.Day):
    def __init__(self, S, d: dict, before: np.ndarray, days_before: list):
        super().__init__(S, d, before, np.zeros((0, 6)))
        self.shuts = dict(zip(days_before, (float(x) for x in self.shut)))

    def entries(self, rule: tuple) -> list:
        if rule not in self._entries:
            self._entries[rule] = ENTRY[rule[0]](self, *rule[1:])
        return self._entries[rule]

    def feature(self, name: str, m: int) -> float:
        return float(self.d["X"][m, FEATS.index(name)])


def conditions(D: Day, G: dict, vix, hist: History, yesterday: str) -> np.ndarray:
    """[375, FEATS]: every condition at the end of every minute, in the study's units."""
    F = {k: np.asarray(G[k], float) for k in CHAIN}
    de, c, t = DW.ffill(np.asarray(G["dayem"], float)), D.close, np.arange(375)
    ones, (ph, pl, pc) = np.ones(375), D.yesterday
    hi, lo = np.maximum.accumulate(np.nan_to_num(D.high, nan=-1e9)), np.minimum.accumulate(np.nan_to_num(D.low, nan=1e9))
    F["pos"] = np.where(hi > lo, (c - lo) / (hi - lo) - .5, np.nan)
    F["dayavg"] = (c - D.average) / de
    F["fromopen"], F["frompc"], F["pdpos"] = (c - D.open_px) / de, (c - pc) / de, (c - (ph + pl) / 2) / (ph - pl)
    for k in (15, 30, 60):
        F[f"r{k}"] = (c - DW.lag(c, k)) / de
    B5, B15 = D.bars(5), D.bars(15)
    for n in (50, 200):
        F[f"e{n}"] = (c - B5.by_minute(T.ema(B5.c, n))) / de
    F["rsi5"], F["rsi15"] = B5.by_minute(T.rsi(B5.c, 14)) - 50, B15.by_minute(T.rsi(B15.c, 14)) - 50
    F["adx15"] = B15.by_minute(T.adx(B15.h, B15.l, B15.c, 14))
    shut = [x for _d, x in sorted({**hist.shut, **D.shuts}.items())]                      # NIFTY's daily closes before today
    F["gap"], F["d5"], F["pdmove"] = (D.open_px - pc) / pc * 100 * ones, (pc / shut[-6] - 1) * 100 * ones, (pc / shut[-2] - 1) * 100 * ones
    F["d20"] = (pc / np.mean(shut[-20:]) - 1) * 100 * ones
    span = np.nanmax(D.X[:-1, :, 1], 1) - np.nanmin(D.X[:-1, :, 2], 1)
    F["pdrange"] = span[-1] / span[-11:-1].mean() * ones
    known = bool(hist.days) and hist.days[-1] == yesterday
    F["dvixpd"], F["vixrel"] = vix / (hist.vix[-1] if known else np.nan) - 1, vix / (np.nanmean(hist.vix[-20:]) if known else np.nan) - 1
    F["vday5"] = np.where(np.asarray(G["_lv"], float) > 0, F["vday5"], np.nan)
    X = np.column_stack([np.asarray(F[k], np.float32) for k in FEATS])
    X[~np.isfinite(X) | (t[:, None] > D.done)] = np.nan
    return X


def save_day(path: Path, d: dict) -> None:
    T.save_day(path, {**d, "feats": np.array(FEATS)})


def day_of(S, hist: History, before: np.ndarray, days_before: list, ix, bn, dte: int, folder: Path, over: bool, now: float) -> Day | None:
    """The session, brought forward to the newest minute the chain and both indices know. A minute already stored stays as it is (nifty_top_grade's way)."""
    path = folder / f"{S.date}.npz"
    d = load_day(path)
    if d is None:
        d = {k: np.full(shape, np.nan, kind) for k, (shape, kind) in BLANK.items()}
        d.update(done=-1, dte=dte, final=False, vix=np.nan)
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
            d["ix"][new], d["seen"][new] = ix[new], now
            d["done"] = known
            D = Day(S, d, before, days_before)
            if np.isfinite(D.open_px):
                with warnings.catch_warnings(), np.errstate(all="ignore"):
                    warnings.simplefilter("ignore")
                    vix, (ph, pl, pc) = S.vix(), D.yesterday
                    past = {"lv": [x for x, k in zip(hist.lv, hist.dte) if k == d["dte"]][-5:]}
                    G = DW.signals(np.asarray(S.bars(), np.float32).astype(float), S.k0, d["ix"], bn[:, 3], vix, (pc, ph, pl), d["dte"], past)
                    X = conditions(D, G, vix, hist, days_before[-1])
                d["X"][new] = X[new]
                for k in ("F", "w", "lv"):
                    d[k][new] = np.asarray(G[f"_{k}"], np.float32)[new]
                d["vix"] = float(vix[known])
        d["final"] = bool(over)
        if d["done"] >= 0:
            save_day(path, d)
    return Day(S, d, before, days_before) if d["done"] >= 0 else None


# ── one account, one session ─────────────────────────────────────────────────────────────────────────────────────────

def trades_of(v: V, D: Day, cash: float, over: bool, late: float = math.inf) -> tuple[list[dict], dict]:
    """The account's trades of the session so far, and what became of its latest signal. `cash`: its money at the start of the day. An entry is decided once
    its minute is stored, and left out when this job had that minute more than `late` seconds after it: the same answer at every later run."""
    fate = {"signals": 0, "at": None, "why": None}
    out: list[dict] = []
    if D.expiry_in not in v.days:
        return out, {**fate, "why": "it does not trade on this day of the week's expiry"}
    S, free, events = D.S, -1, D.entries(v.entry)
    for i, (m, what) in enumerate(events):
        side = -what if v.inv else what
        if abs(what) == 2 or not v.first <= m <= v.last or (v.side and side != v.side) or not np.isfinite(D.close[m]) or not T.agrees(v, D, m, side):
            continue
        fate.update(signals=fate["signals"] + 1, at=m, why=None)
        if out and (out[-1]["open"] or m < free):
            fate["why"] = "a trade was already open"
            continue
        if len(out) >= v.most:
            fate["why"] = "the day's trades are used up"
            continue
        cp = 0 if side > 0 else 1
        j = T.choose(v, D, cp, m)
        if j < 0:
            fate["why"] = "no option at the wanted price or strike"
            continue
        e = next((u for u in range(m + 1, min(m + 3, D.done + 1, 374) + 1) if S.quote(cp, j, u)), None)
        end = v.clock if e is None or not v.hold else min(v.clock, e + v.hold)
        if e is None or e >= end:
            fate["why"] = "waiting for the next quote" if e is None and not over and D.done < m + 2 else "no quote to buy at"
            continue
        buy = S.quote(cp, j, e)[1]
        lots = int(min(cash * min(v.share, .995) / (buy * LOT), D.volume(cp, j, m) // 250 * 25.0 / LOT))            # at most a tenth of 5 minutes' volume
        if lots < 1:
            fate["why"] = "not enough money left for one lot" if cash * min(v.share, .995) < buy * LOT else "the option trades too little"
            continue
        if D.d["seen"][e - 1] - S.t_of(e) > late:
            fate["why"] = "its job saw it too late"
            continue
        x = TG.run_trade(v, D, cp, j, m, side, what, e, end, buy, events[i + 1:] if v.flip else (), over)
        Q = lots * LOT
        net = Q * (x["px"] - buy) - T.fees(Q * buy, Q * x["px"], 2 * math.ceil(Q / 1800))
        out.append({**x, "lots": lots, "net": net})
        cash = max(cash + (0.0 if x["open"] else net), 0.0)
        free = x["free"]
    return out, fate


def trade_id(acct: str, market: str, exp: str, K: float, cp: str, entry_t: int) -> str:
    return f"{acct}|{market}|{DW.symbol(exp, K, cp)}|{entry_t}|1"


def docs(acct: str, market: str, D: Day, trades: list[dict]) -> list[dict]:
    """Ledger lines, as nifty_top10.docs: `fixed_qty` is the strategy's own size, r_net carries the trade's exact charges, one unit risks the whole premium."""
    out, S = [], D.S
    for x in trades:
        Q, entry_t = LOT * x["lots"], S.t_of(x["e"])
        gross = Q * (x["px"] - x["buy"])
        why = "open" if x["open"] else ("moved stop" if x["why"] == "stop" and x["moved"] else T.WHY[x["why"]]) + (" (price estimated)" if x["est"] else "")
        out.append({"_id": trade_id(acct, market, S.exp, x["K"], x["cp"], entry_t), "acct": acct, "sym": DW.symbol(S.exp, x["K"], x["cp"]), "side": 1, "date": S.date,
                    "entry_t": entry_t, "exit_t": None if x["open"] else S.t_of(x["at"]), "exit_date": S.date, "entry": round(x["buy"], 2),
                    "stop": round(x["stop"], 2) if x["stop"] else None, "target": round(x["target"], 2) if x["target"] else None, "exit": round(x["px"], 2),
                    "reason": why, "setup": f"{'Call' if x['cp'] == 'C' else 'Put'}, {x['lots']} lot{'s' if x['lots'] > 1 else ''}, signal at {T.clock(x['t'])}",
                    "unit": round(x["buy"], 2), "fixed_qty": Q, "r_net": x["net"] / (Q * x["buy"]), "r_gross": gross / (Q * x["buy"]),
                    "cost_r": (gross - x["net"]) / (Q * x["buy"]), "open": x["open"], "last": round(x["last"], 2), "margin_inr": round(Q * x["buy"], 2)})
    return out


def sessions(chains: list, markets: dict, first: str, folder: Path, holidays, today: str, closed: bool = False, now: float = math.nan) -> list:
    """[(Day, is it over?), ...] from `first` on. `chains`: the recorded sessions to trade or to bring up to date; every other finished session since the seed
    comes from the store, as history."""
    out, by_day = [], {c.date: c for c in chains}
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
        if S.exp is None or S.empty or S.upto < 0 or len(older) < 25:
            continue
        over = day < today or closed
        D = day_of(S, H, np.stack([nifty[x] for x in older[-70:]]), older[-70:], nifty.get(day), bank.get(day), DW.trading_days_left(day, S.exp, holidays),
                   folder, over, now)
        if D is None:
            continue
        if day >= first:
            out.append((D, over))
        H.add(day, D.d)
    return out
