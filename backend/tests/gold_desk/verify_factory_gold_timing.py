"""Verify WHEN the Strategy Factory's gold tab judges a bar (2026-12-30). No Mongo, no network.

Run:  python backend/tests/gold_desk/verify_factory_gold_timing.py

The clock closes a bar before the shared store has re-read it. A pass that looked in between judged the 45m bar with a last
15m bar that held only its first seconds, and sent the 4h and 1d series away for an hour. Now a bar is judged only once the
store was read after its close. Here the real functions (run_tab, _refresh_gold, _manage, _scan, _series_bars, _bars and
gold_delta_feed's refresh_symbol, load_bars, resample) run on a clock of their own, against a venue whose bars grow second
by second (and whose last trades arrive 3 s late) and a store in memory.
"""

import asyncio
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import check, finish, section  # noqa: E402

import app.core.db as appdb  # noqa: E402
from app.services import desk_switches  # noqa: E402
from app.services import factory_desks as fd  # noqa: E402
from app.services import gold_delta_feed as g  # noqa: E402

UTC = timezone.utc
T0 = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp())
DAYS = 6
P = np.round(3600 + np.cumsum(np.random.default_rng(7).normal(0, 0.05, DAYS * 86400)), 2)    # a price for every second
TFS = list(fd.TF_MINUTES)
PAIRS = sorted({(s.timeframe, s.htf or "") for s in fd.FACTORY_CATALOG})
fd.FACTORY_CATALOG = [SimpleNamespace(strategy_id=f"T{i}", timeframe=tf, htf=h or None, min_bars=1) for i, (tf, h) in enumerate(PAIRS)]
NEW_DAY = T0 + 4 * 86400                                  # 00:00 UTC: a bar of every timeframe closes here
LATE = 3                                                  # the venue knows a trade this many seconds after it


class Clock:
    t = 0.0


clock = Clock()
now = lambda: datetime.fromtimestamp(clock.t, UTC)  # noqa: E731


def bar(ts: int, sec: int, upto: float):
    """(o, h, l, c) of the venue's bar [ts, ts + sec) with the trades known at `upto`; None before its first one."""
    a, b = ts - T0, int(min(ts + sec, upto - LATE)) - T0
    p = P[max(a, 0):b]
    return (p[0], p.max(), p.min(), p[-1]) if a >= 0 and len(p) else None


fails: dict[str, list] = {}                               # timeframe -> what its next reads do: "error", "empty", or None = fine
cost = {"read": 0.3, "load": 0.05, "manage": 1.0}         # seconds a pass spends on it


async def fetch_candles(symbol, resolution, start, end):
    known = clock.t                                       # the answer is as of the question
    clock.t += cost["read"]
    what = fails.get(resolution, [])
    what = what.pop(0) if what else None
    if what == "error":
        raise RuntimeError("venue timeout")
    if what == "empty":
        return []
    sec = g.tf_seconds(resolution)
    out = []
    for ts in range(max(-(-int(start) // sec) * sec, T0), int(end) + 1, sec):
        x = bar(ts, sec, known)
        if x:
            out.append(g.Bar(datetime.fromtimestamp(ts, UTC), *x, 1.0))
    return out


class Store:
    """gold_bars: one dict a timeframe."""

    def __init__(self):
        self.d = {}

    async def find_one(self, q, proj=None, sort=None):
        rows = self.d.get(q["timeframe"], {})
        return rows[max(rows) if sort[0][1] < 0 else min(rows)] if rows else None

    def find(self, q):
        rows = self.d.get(q["timeframe"], {})
        clock.t += cost["load"]

        class C:
            def sort(self, *_):
                return self

            def limit(self, n):
                self.n = n
                return self

            async def __aiter__(self):
                for k in sorted(rows, reverse=True)[:self.n]:
                    yield rows[k]
        return C()

    async def bulk_write(self, ops, ordered=False):
        for op in ops:
            f, u = op._filter, op._doc
            self.d.setdefault(f["timeframe"], {})[f["ts"]] = {"ts": f["ts"], **u["$set"]}


class Quiet:
    """A collection whose content does not matter here."""

    def __init__(self, rows=()):
        self.rows = list(rows)

    def find(self, *a, **k):
        async def gen():
            for r in self.rows:
                yield r
        return gen()

    async def find_one(self, *a, **k):
        return None

    async def update_one(self, *a, **k):
        clock.t += 0.01

    bulk_write = insert_many = insert_one = update_one


judged: list[dict] = []
closed: list[tuple] = []


def record(jobs, exchange):
    for strat, bars, _symbol, htf in jobs:
        judged.append({"at": clock.t, "tf": strat.timeframe, "bar": bars[-1], "htf": (strat.htf, htf[-1]) if htf else None})
    return []


async def note_close(tab, p, reason, prices):
    closed.append((clock.t, p["position_id"], reason, prices))


async def empty_book(tab):
    clock.t += cost["manage"]
    return {}


async def true(*a, **k):
    return True


async def nothing(*a, **k):
    return None


def fresh(rows=()):
    """The module as after a start of the program; the store keeps what it has."""
    for d in (fd._due_at, fd._newest_seen, fd._series, fd._last_eval, fd._gold_read):
        d.clear()
    fd.POSITIONS = Quiet(rows)


def begin(rows=()):
    store = Store()
    g.gold_bars_collection = appdb.gold_bars_collection = store
    g.gold_state_collection = Quiet()
    g.fetch_candles, g._now = fetch_candles, now
    g.time = SimpleNamespace(time=lambda: clock.t, monotonic=lambda: clock.t)
    g.fill_price = nothing
    fd._now, fd._ist, fd.STATE = now, (lambda: now().astimezone(fd.IST)), Quiet()
    fd._evaluate_batch, fd._close, fd._book, fd._snapshot = record, note_close, empty_book, nothing
    desk_switches.is_on = true
    judged.clear()
    closed.clear()
    fails.clear()
    cost.update(read=0.3, load=0.05, manage=1.0)
    fresh(rows)


async def one_pass(at: float):
    clock.t = float(at)
    await fd.run_tab("gold")


def sec(tf):
    return fd.TF_MINUTES[tf] * 60


def right(j) -> bool:
    """Was the bar it judged (and the higher one beside it) the complete one?"""
    def full(b, tf):
        x = bar(int(b.ts.timestamp()), sec(tf), 1e12)
        return x is not None and np.allclose(x, (b.open, b.high, b.low, b.close))
    return full(j["bar"], j["tf"]) and (j["htf"] is None or full(j["htf"][1], j["htf"][0]))


def seen(tf, close):
    """When (seconds after it) the `tf` bar that closed at `close` was judged, once for each pass."""
    return sorted({round(j["at"] - close, 1) for j in judged if j["tf"] == tf and j["bar"].ts.timestamp() + sec(tf) == close})


async def up_to(c: int, x: float, rows=(), n: int = 48):
    """Passes every 63 s, one of them exactly x seconds after c; the module and the store are warm by then."""
    begin(rows)
    for k in range(n, 0, -1):
        await one_pass(c + x - 63 * k)
    judged.clear()
    closed.clear()


async def main():
    c = NEW_DAY
    section("1. A pass 8, 11, 14, 16 or 25 s after a close of every timeframe")
    for x in (8, 11, 14, 16, 25):
        await up_to(c, x)
        for k in range(3):
            await one_pass(c + x + 63 * k)
        at = {tf: seen(tf, c) for tf in TFS if tf != "1m"}
        lo, hi = (x, x + 8) if x >= 15 else (x + 63, x + 71)
        check(f"+{x} s: every bar judged once, {'in that pass' if x >= 15 else 'in the next pass'}",
              all(len(v) == 1 and lo <= v[0] <= hi for v in at.values()), at)
        check(f"+{x} s: every bar judged was complete (its higher timeframe's too)",
              all(right(j) for j in judged if j["tf"] != "1m"), [(j["tf"], j["at"] - c) for j in judged if not right(j)][:3])

    section("2. A slow pass: it begins before the store can be read again and scans later")
    for x, slow in ((8, 6.0), (13, 4.0), (14, 30.0), (-2, 14.0)):
        await up_to(c, x)
        cost["manage"] = slow
        await one_pass(c + x)
        cost["manage"] = 1.0
        early = [j["tf"] for j in judged if j["bar"].ts.timestamp() + sec(j["tf"]) == c and j["tf"] != "1m"]
        for k in range(1, 3):
            await one_pass(c + x + 63 * k + slow)
        check(f"begun at {x:+d} s, scanning {slow:.0f} s later: nothing judged early, all judged by the next passes",
              not early and all(len(seen(tf, c)) == 1 for tf in TFS if tf != "1m") and all(right(j) for j in judged if j["tf"] != "1m"),
              (early, {tf: seen(tf, c) for tf in TFS}))

    section("3. A read that fails (or comes back empty) once")
    for what in ("error", "empty"):
        for tf in ("15m", "4h", "1d"):
            await up_to(c, 20)
            fails[tf] = [what]
            await one_pass(c + 20)
            waits = [t for t in TFS if g.DERIVED_FROM.get(t, t) == tf]
            first = {t: seen(t, c) for t in TFS if t != "1m"}
            await one_pass(c + 83)
            check(f"{tf} {what}: {' and '.join(waits)} wait one pass, the others do not",
                  all(not first[t] and len(seen(t, c)) == 1 and 83 <= seen(t, c)[0] <= 90 for t in waits)
                  and all(len(first[t]) == 1 for t in first if t not in waits), (first, {t: seen(t, c) for t in waits}))
            check(f"{tf} {what}: every bar judged was complete, also as the higher timeframe of another",
                  all(right(j) for j in judged if j["tf"] != "1m"), [(j["tf"], j["at"] - c) for j in judged if not right(j)][:3])
    await up_to(c, 20)
    for tf in g.NATIVE_TIMEFRAMES:
        fails[tf] = ["error"] * 4
    for k in range(5):
        await one_pass(c + 20 + 63 * k)
    check("the venue down for four passes: all judged once when it is back, on complete bars",
          all(len(seen(tf, c)) == 1 and seen(tf, c)[0] > 252 for tf in ("15m", "30m", "45m", "1h", "4h", "1d")) and all(right(j) for j in judged),
          {tf: seen(tf, c) for tf in TFS})

    section("4. A restart in the middle")
    for x in (-1, 1, 5, 12, 20):
        await up_to(c, 40)                                # the store is warm; then the program starts anew
        fresh()
        await one_pass(c + 2700 + x)
        for k in (1, 2):
            await one_pass(c + 2700 + x + 63 * k)
        d = c + 2700
        check(f"first pass {x:+d} s from a 45m close: the bar is judged once, complete",
              len(seen("45m", d)) == 1 and seen("45m", d)[0] >= 10 and all(right(j) for j in judged if j["tf"] != "1m"),
              ({tf: seen(tf, d) for tf in ("15m", "45m")}, [(j["tf"], round(j["at"] - d, 1)) for j in judged if not right(j)][:3]))

    section("5. An open 45m position is closed on the complete bar")
    d = c + 2700
    o, h, lo, cl = bar(c, 2700, 1e12)
    last = P[d - T0 - 880:d - T0]                         # the last 15m bar without its first seconds
    before = P[c - T0:d - T0 - 880]
    side, level = ("BUY", last.min() + 0.01) if last.min() < before.min() else ("SELL", last.max() - 0.01)
    if side == "BUY" or last.max() > before.max():
        far = level + (500 if side == "BUY" else -500)
        pos = {"position_id": "x", "symbol": "XAUTUSD", "timeframe": "45m", "signal_side": side, "entry_px": o, "stop": level, "target": far,
               "signal_bar_ts": datetime.fromtimestamp(c - 2700, UTC), "max_hold_bars": 64, "_id": 1, "capital_deployed": 1111.0, "desk": "gold"}
        for x in (11, 14, 20):
            await up_to(d, x, [pos])
            await one_pass(d + x)
            now_ = [round(t - d, 1) for t, *_r in closed]
            fd.POSITIONS.rows = [] if closed else [pos]
            await one_pass(d + x + 63)
            check(f"+{x} s: its stop, touched in the last minutes, closes it {'at once' if x >= 15 else 'in the next pass'}",
                  len(closed) == 1 and closed[0][2] == "stoploss" and bool(now_) == (x >= 15), closed)
    else:
        check("the made-up prices give no such case", False)

    section("6. More than a day of passes, with failed reads and slow passes")
    r = random.Random(3)
    begin()
    t = float(T0 + 3 * 86400 - 3600 + 7)
    end, n = T0 + 4 * 86400 + 4000, 0
    while t < end:
        cost["manage"] = r.choice((0.5, 1, 2, 4, 9))
        if r.random() < 0.03:
            fails[r.choice(list(g.NATIVE_TIMEFRAMES))] = [r.choice(("error", "empty"))]
        await one_pass(t)
        t = clock.t + 60
        n += 1
    wrong = [(j["tf"], round(j["at"] - j["bar"].ts.timestamp() - sec(j["tf"]), 1)) for j in judged if not right(j) and j["tf"] != "1m"]
    check(f"{n} passes: no unfinished bar judged", not wrong, wrong[:5])
    lo_, hi_ = T0 + 3 * 86400, end - 600
    for tf in ("5m", "15m", "30m", "45m", "1h", "4h", "1d"):
        due = [x for x in range(-(-lo_ // sec(tf)) * sec(tf), int(hi_), sec(tf))]
        got = [seen(tf, x) for x in due]
        check(f"{tf}: every one of its {len(due)} bars judged once, the slowest {max((v[0] for v in got if v), default=0):.0f} s after its close",
              all(len(v) == 1 and v[0] < 240 for v in got), [(x, v) for x, v in zip(due, got) if len(v) != 1][:3])

    section("7. The NSE tabs are untouched")
    begin()
    fd._gold_final = lambda *a: (_ for _ in ()).throw(AssertionError("asked for an NSE tab"))
    clock.t = c + 5 * 3600 + 11.0                         # 10:30:11 IST
    start = clock.t - 11 - 900
    bars = [SimpleNamespace(ts=datetime.fromtimestamp(start - 900 * k, UTC)) for k in range(5, -1, -1)]

    async def some_bars(tab, symbol, tf, limit=600):
        return bars

    async def newest(tab, symbol, tf):
        return bars[-1].ts
    keep = fd._bars, fd._newest_ts
    fd._bars, fd._newest_ts = some_bars, newest
    for key in ("index-buying", "index-selling"):
        tab = fd.TABS[key]
        got = await fd._series_bars(tab, "NIFTY", "15m", {})
        due = fd._due_at[(key, "NIFTY", "15m")]
        check(f"{key}: a series is read at once and due again 10 s after its next close",
              got is bars and due == bars[-1].ts + timedelta(minutes=30, seconds=10), due)
    fd._bars, fd._newest_ts = keep


asyncio.run(main())
finish()
