"""Ten versions of J08-04 and J08-03 for the Premium paper desk (the owner's ask of 22 Dec 2026: "add these 10 versions to
paper trading"): the best five of 500 optimised versions of each. The versions were chosen on 1 Jan 2020 - 18 Jun 2026 and
ranked by their result on the six months after, 19 Jun - 18 Dec 2026, which are therefore spent: only days after them are a
fair test, and that is what the paper books are for. The originals (youtube_v2_stocks_2026_12/sj_w1.py, Lemonn's volume
burst) are untouched and keep trading.

The rule, as the originals':
  - the stock's 09:15 five-minute candle trades more shares than x times every five-minute candle of its n sessions before;
  - the best `top` stocks of the day by `rank` trade; everything that decides it is known at 09:20;
  - a stop order 0.05% beyond the candle's high (buy) and one 0.05% beyond its low (sell), the first to fill takes the
    trade; orders are cancelled at 14:45 at the latest; whatever is open is closed at 15:10.
What the versions change is in SPECS (their names in words are the desk's: premium-paper-service/catalog.J8V_STRATEGIES).
All ten want a first candle whose body is at least half its range; a gap is the 09:15 open over the previous session's close,
up or down, and a "gap" of more than 20% is a split or bonus, never traded.

    picks(pool)     {sid: {date: [names, best first]}} from the pool's own rows: the context "jv_picks" of the desk's cycle,
                    which holds each morning's picks for the day (cycle._hold_picks)
    import jv_strategies   # registers the records; yc_run.run(sid, "NSE5", m, cache, {"ctx": {"jv_picks": ...}}) works then
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
for _p in (HERE, R / "youtube_v2_2026_11", R / "youtube_shortlist_2026_11", R / "youtube_intraday4_2026_11",
           R / "youtube_channels20_2026_11", R / "youtube_channels11_2026_11", R / "youtube_top20_2026_11",
           R / "booming_bulls_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401  (sets the shared import paths first)

import numpy as np  # noqa: E402

import yc_strategies as YS  # noqa: E402
from v2_strategies import V2  # noqa: E402
from yc_engine import XEngine, XExits, run_book_x  # noqa: E402
from yt_engine import Limits, Signal  # noqa: E402

SOURCE = "j08_versions"
STUDY = "j08_versions_2026_12"
NEEDS = "jv_picks"
OPEN = 9 * 60 + 15                      # the session's first candle, IST minutes
OUT = ("ist", 15 * 60 + 9)              # out at 15:10, as the originals (the desk's equity cutoff)
BUFFER = 0.0005                         # the orders sit 0.05% beyond the candle
BODY = 0.5                              # |close - open| of the first candle over its range, at least
SPLIT = 0.20                            # a gap wider than this is a split or a bonus, not a gap
LOOKBACKS = (3, 5, 10)
EPS = 1e-9                              # "at least 2%" holds at exactly 2%, whatever the last binary digit says


def candle(hh: int, mm: int) -> int:
    """The number of the five-minute candle that starts at hh:mm (09:15 is 0)."""
    return (hh * 60 + mm - OPEN) // 5


@dataclass(frozen=True)
class Spec:
    parent: str
    version: str
    burst: tuple                        # (sessions, times): volume above `times` x the biggest candle of those sessions
    stop: tuple                         # ("range", x) x candle-ranges from the broken edge; ("pct", x) x of the fill away;
    #                                     ("end", x) the candle's other end, but at most x of the fill away
    rank: str = "vr3"                   # "vr3" / "vr10": volume over the biggest candle of 3 / 10 sessions; "rv20": over the
    #                                     mean first candle of 20 sessions; "gap": the size of the gap
    top: int = 2                        # stocks a day
    gap: float | None = None            # the gap at least
    width: float | None = None          # the first candle's range over the previous close at least
    price: float | None = None          # the previous close at least
    colour: bool = False                # only in the first candle's own direction
    first: int = candle(9, 20)          # the first candle an order may fill in
    last: int = candle(14, 40)          # and the last one
    target: float | None = None         # R
    cost_at: float | None = None        # the stop moves to the entry once price was this many R in favour
    half_at: float | None = None        # half is closed at this many R ...
    half_cost: bool = False             # ... and the stop of the rest moves to the entry
    trail: tuple | None = None          # (start, distance) in R behind the best price


J4 = dict(target=2.0, cost_at=1.0)      # J08-04: stop to cost at 1R, the whole out at 2R. J08-03: held to 15:10.
SPECS = {
    "J08-04-V485": Spec("J08-04", "V485", (10, 1.5), ("end", 0.02), width=0.015, colour=True, **J4),
    "J08-04-V242": Spec("J08-04", "V242", (10, 1.0), ("pct", 0.02), gap=0.02, colour=True, **J4),
    "J08-04-V066": Spec("J08-04", "V066", (3, 1.5), ("end", 0.02), gap=0.02, colour=True, **J4),
    "J08-04-V442": Spec("J08-04", "V442", (10, 1.5), ("end", 0.02), width=0.015, colour=True, last=candle(9, 40), **J4),
    "J08-04-V003": Spec("J08-04", "V003", (5, 1.5), ("pct", 0.02), gap=0.02, last=candle(9, 40), **J4),
    "J08-03-V416": Spec("J08-03", "V416", (3, 1.0), ("end", 0.015), gap=0.02, price=100.0, first=candle(9, 30),
                        last=candle(9, 55), half_at=2.0),
    "J08-03-V402": Spec("J08-03", "V402", (10, 1.5), ("range", 0.5), gap=0.02, colour=True, last=candle(9, 55),
                        half_at=2.0, half_cost=True),
    "J08-03-V070": Spec("J08-03", "V070", (10, 1.5), ("range", 0.67), rank="rv20", gap=0.02, trail=(2.0, 0.5)),
    "J08-03-V259": Spec("J08-03", "V259", (10, 1.5), ("range", 0.67), rank="vr10", top=4, gap=0.02, colour=True,
                        trail=(1.5, 1.0)),
    "J08-03-V233": Spec("J08-03", "V233", (10, 1.5), ("range", 0.75), rank="gap", top=4, gap=0.02, colour=True,
                        trail=(2.0, 0.5)),
}


# ── what is known at 09:20 ─────────────────────────────────────────────────────────────

def snapshot(pool, since: str | None = None) -> dict:
    """{date: {name: row}} for every stock of the pool and every session (from `since` on): its 09:15 candle (o h l c v),
    the previous session's close (pc), the biggest five-minute volume of the 3 / 5 / 10 sessions before (vm3 vm5 vm10) and
    the mean 09:15 volume of the 20 before (fv20). A session needs its 09:15 candle and the session before it, as J08-03
    and J08-04 ask; a look-back the stock's rows do not cover is left out, and the versions that need it pass."""
    out: dict = {}
    for m in pool:
        n = int(m.n_days)
        vol = np.asarray(m.vol, float)
        top, opened = np.full(n, np.nan), np.full(n, np.nan)
        for d in range(n):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z > a:
                top[d] = float(np.max(vol[a:z]))
                if int(m.ist[a]) == OPEN:
                    opened[d] = vol[a]
        for d in range(1, n):
            date = str(m.date[d])
            a, z = int(m.d0[d]), int(m.d1[d])
            if (since is not None and date < since) or z <= a or int(m.ist[a]) != OPEN or not m.prev_ok[d]:
                continue
            pc = float(m.c[int(m.d1[d - 1]) - 1])
            if not pc > 0:
                continue
            row = {"o": float(m.o[a]), "h": float(m.h[a]), "l": float(m.l[a]), "c": float(m.c[a]), "v": float(vol[a]), "pc": pc}
            for k in LOOKBACKS:
                if d >= k and np.all(np.isfinite(top[d - k:d])):
                    row[f"vm{k}"] = float(np.max(top[d - k:d]))
            if d >= 20 and np.all(np.isfinite(opened[d - 20:d])):
                row["fv20"] = float(np.mean(opened[d - 20:d]))
            out.setdefault(date, {})[m.name] = row
    return out


def score(r: dict, sp: Spec) -> float | None:
    """What a stock is ranked by at 09:20, or None when it does not pass the version's rules."""
    rng = r["h"] - r["l"]
    if not rng > 0:
        return None                                     # a locked candle: no edge to break
    n, times = sp.burst
    vm = r.get(f"vm{n}")
    if not vm or not r["v"] / vm > times:
        return None
    gap = abs(r["o"] / r["pc"] - 1)
    if gap > SPLIT or (sp.gap is not None and gap < sp.gap - EPS):
        return None
    move = abs(r["c"] - r["o"])
    if move / rng < BODY - EPS or (sp.width is not None and rng / r["pc"] < sp.width - EPS):
        return None
    if sp.price is not None and r["pc"] < sp.price:
        return None
    if sp.rank == "gap":
        return gap
    base = r.get({"vr3": "vm3", "vr10": "vm10", "rv20": "fv20"}[sp.rank])
    return r["v"] / base if base else None


def picks(pool, since: str | None = None, keep=None) -> dict:
    """{sid: {date: [names]}}: each version's stocks of each session, best first (ties by name). Every date of the snapshot is
    there, with an empty list when nothing passes. `keep(date, name)`: only those stocks may be picked (the backtest's daily
    list of the 200 most traded shares; the desk's pool is that list already)."""
    snap = snapshot(pool, since)
    out: dict = {sid: {} for sid in SPECS}
    for date, rows in snap.items():
        for sid, sp in SPECS.items():
            got = [(-s, nm) for nm, r in rows.items() if (keep is None or keep(date, nm)) and (s := score(r, sp)) is not None]
            out[sid][date] = [nm for _, nm in sorted(got)[:sp.top]]
    return out


# ── the trades ─────────────────────────────────────────────────────────────────────

class CapEngine(XEngine):
    """The desk's engine, plus sig.info["stop_cap"]: the stop stays where the signal put it, but never further than that
    share of the fill away from the fill."""

    def trade(self, sig, ex, k_end, strategy, variant):
        cap = sig.info.get("stop_cap")
        if cap is not None:
            got, why = self._enter(sig, k_end)
            if got is None:
                return None, why
            far = got[1] * (1 - sig.side * float(cap))
            sig = replace(sig, stop=float(max(sig.stop, far) if sig.side > 0 else min(sig.stop, far)))
        return super().trade(sig, ex, k_end, strategy, variant)


def orders(m, d: int, sid: str) -> list:
    """The resting orders of a stock picked on session d (none until its 09:15 candle is there)."""
    sp = SPECS[sid]
    a, z = int(m.d0[d]), int(m.d1[d])
    if z <= a or int(m.ist[a]) != OPEN:
        return []
    num = (np.asarray(m.ist[a:z], int) - OPEN) // 5     # the number of each candle of the day so far
    hi, lo, op, cl = float(m.h[a]), float(m.l[a]), float(m.o[a]), float(m.c[a])
    if not hi > lo:
        return []
    k = a + int(np.flatnonzero(num < sp.first)[-1])     # the orders rest from the end of this row
    k_exp = a + int(np.flatnonzero(num <= sp.last)[-1])
    out = []
    for side in (1, -1):
        if sp.colour and (cl - op) * side <= 0:
            continue
        edge, other = (hi, lo) if side > 0 else (lo, hi)
        kind, x = sp.stop
        info = {"group": (sid, int(d))}                 # one trade a stock and day: the first order to fill
        stop = other
        if kind == "range":
            stop = edge - side * x * (hi - lo)
        elif kind == "pct":
            info["stop_frac"] = x
        else:
            info["stop_cap"] = x
        out.append(Signal(int(d), k, side, float(stop), f"{sid}_{'LONG' if side > 0 else 'SHORT'}", info,
                          entry_stop=edge * (1 + side * BUFFER), expire_k=k_exp))
    return out


def exits(sid: str) -> XExits:
    sp = SPECS[sid]
    return XExits(target_r=sp.target, be_at_r=sp.cost_at, partial_at_r=sp.half_at, partial_be=sp.half_cost,
                  trail=None if sp.trail is None else ("dist_r", sp.trail[0], sp.trail[1]))


def trades(m, B, p, cache, eng, k_end_of_day, sid) -> list:
    """yc_run's kind "trades": the version's trades on one stock, on the sessions it was picked."""
    by_day = ((p.get("ctx") or {}).get(NEEDS) or {}).get(sid) or {}
    if not by_day:
        return []
    sigs = []
    for d in range(m.n_days):
        if m.name in (by_day.get(str(m.date[d])) or ()):
            sigs += orders(m, d, sid)
    if not sigs:
        return []
    tr, _ = run_book_x(CapEngine(m), sigs, exits(sid), Limits(1), k_end_of_day, sid, SPECS[sid].version)
    return tr


# ── the desk's registry ─────────────────────────────────────────────────────────────

NEW = list(SPECS)
for _sid, _sp in SPECS.items():
    if _sid in YS.STRATEGIES:
        raise RuntimeError(f"{_sid} is already registered by another study")
    YS.STRATEGIES[_sid] = V2(_sid, f"Version {_sp.version} of {_sp.parent}", trades, None, ("NSE5",), (5,), Limits(1), kind="trades", clock=OUT,
                             needs=(NEEDS,), version=_sp.version, readiness="ready", chan="Lemonn", video="U8XwObhnJf4",
                             module="intraday-stocks")
