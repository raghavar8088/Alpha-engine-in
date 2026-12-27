"""One pass of the two hundred bitcoin strategies and the ten optimized versions of each: the desk's bitcoin minutes in, the accounts' trades out
(27 Dec 2026).

The market, the fills, Delta's charges and the way recorded trades are an account's memory are btc_youtube.py's; the rules are s01.py and on. A version
is its strategy's rule with other numbers in it (knobs.py) and other settings (versions.py)."""

from __future__ import annotations

import importlib
import json
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import btc_youtube as B
from btc200 import kit, knobs
from btc200.parts import PARTS
from btc200.rows import ROWS
from btc200.versions import VERSIONS as CHOSEN

for _p in PARTS:
    importlib.import_module(f"btc200.{_p}")

DAY, WEEK, STORE = B.DAY, B.WEEK, "DELTA_BTCUSD"


@dataclass(frozen=True)
class Strategy(B.Version):
    """A paper account: a video's rule as it is, or one of its versions."""
    numbers: dict = field(default_factory=dict)                       # {number of the rule: value}, see knobs.numbers
    weeks: int = 6                                                    # how far back the minutes of a chart under an hour go
    of: str = ""                                                      # a version: its strategy's account


def _all() -> tuple[Strategy, ...]:
    out = []
    for acct, sid, tf, *_ in ROWS:
        _, p, weeks = kit.RULES[sid]
        out.append(Strategy(acct, sid, tf, p, {}, weeks))
        for k, (numbers, changes, w) in enumerate(CHOSEN.get(acct, ()), 1):
            out.append(Strategy(f"{acct}-V{k:02d}", sid, f"V{k:02d}", {**p, **changes}, dict(numbers), w, acct))
    return tuple(out)


STRATEGIES = _all()                                                   # each strategy, then its versions
ORIGINALS = tuple(v for v in STRATEGIES if not v.of)
BY_ID = {v.id: v for v in STRATEGIES}


class Frame(B.Frame):
    """The desk's frame with a memory that forgets the lines asked for longest ago: two thousand accounts draw tens of thousands of them."""
    LIMIT = 60e6

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.memo, self.size, self.held, self.mine = OrderedDict(), {}, 0, {id(x) for x in (self.o, self.h, self.l, self.c, self.v)}

    def weight(self, r) -> int:
        """The bytes a result keeps alive: a view keeps the whole series it was cut from."""
        parts = r if isinstance(r, tuple) else [getattr(r, x) for x in "ohlcve"] if isinstance(r, B.Bars) else (r,)
        whole = (x if x.base is None else x.base for x in parts if isinstance(x, np.ndarray))
        return sum(x.nbytes for x in whole if isinstance(x, np.ndarray) and id(x) not in self.mine)

    def kept(self, key, make):
        if key in self.memo:
            self.memo.move_to_end(key)
            return self.memo[key]
        r = make()
        self.memo[key], self.size[key] = r, self.weight(r)
        self.held += self.size[key]
        while self.held > self.LIMIT and len(self.memo) > 1:
            old, _ = self.memo.popitem(last=False)
            self.held -= self.size.pop(old)
        return r


class Pass(B.Pass):
    """btc_youtube's pass with these rules; its frames without what only btc_youtube's own rules need."""
    whole = None                                                      # the minutes as lists, one copy for all accounts
    given = None                                                      # the signals of the account that run() is called for, when they are known

    def tape(self, since: int) -> B.Tape:
        a = max(self.first, min(since, self.settled() - 4 * WEEK))    # no order waits four weeks
        if self.whole is None or a < self.whole.first:
            self.whole = B.Tape(a, *(x[a - self.first:] for x in self.minutes[1:]), self.fund)
        return self.whole

    def settled(self, v=None) -> int:
        """The rolling charts give the whole history's orders from here on: their last week and the days since."""
        return B.LONG + (self.now - B.LONG) // WEEK * WEEK - WEEK

    def candle(self, v) -> int:
        """The end of the last finished candle of an account's chart, in minutes since 1970."""
        return B.LONG + (self.now - B.LONG) // v.p["tf"] * v.p["tf"]

    def signals(self, v: Strategy) -> dict:
        return self.orders(v) if self.given is None else self.given

    def orders(self, v: Strategy) -> dict:
        """The account's orders (minutes since 1970) and the candles that close a trade by rule."""
        fn = knobs.make(v.sid, v.numbers) if v.numbers else kit.RULES[v.sid][0]
        D = self.long if v.p["tf"] >= 60 else self.shorts[v.weeks]
        with np.errstate(all="ignore"):
            r = {**fn(D, v.p), "base": D.base}
        od = r["od"] = r["od"].copy()
        od[:, [0, 4, 10]] += D.base
        self.waiting = bool((np.where(od[:, 2] == 0, od[:, 0] + 1, od[:, 4]) > self.now).any())      # an order that can still fill
        return r


def frames(first: int, cols: tuple, seed: dict, fund: tuple, start: int, weeks=None) -> Pass:
    """`cols`: every minute (o, h, l, c, v) from `first` on, a Wednesday 00:00 UTC at least a week before B.JOIN; `start`: minute since 1970."""
    k = B.JOIN - first
    hours = tuple(np.r_[seed[x], y] for x, y in zip("OHLCV", B.hourly(tuple(x[k:] for x in cols))))
    long, end, shorts = Frame(B.LONG, 60, hours), first + len(cols[3]), {}
    for w in sorted(weeks or {v.weeks for v in STRATEGIES if v.p["tf"] < 60}):
        base = max(B.LONG + (end - B.LONG) // WEEK * WEEK - w * WEEK, first)
        shorts[w] = Frame(base, 1, tuple(x[base - first:] for x in cols), long)
    return Pass(long, shorts, (first, *cols[:4]), fund, start)


def stored(data: Path) -> tuple[Pass, int]:
    """Delta's BTCUSD minutes and funding as the desk has stored them: (what frames() needs)."""
    first, parts = B.JOIN - WEEK, []
    for f in sorted((data / "min1" / STORE).glob("*.npz")):           # one file a month; ".tmp.npz" is one being written
        if not f.name.endswith(".tmp.npz") and f.stem >= "2026-10":
            with np.load(f) as z:
                parts.append([z[k] for k in "tohlcv"])
    t, *q = (np.concatenate(x) for x in zip(*parts)) if parts else (np.empty(0),) * 6
    if not len(t) or int(t[0]) > first * 60 + 3600:
        raise RuntimeError("the desk's bitcoin minutes do not reach back to the seed")
    p = data / "funding" / "FUNDING_BTCUSD.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return first, B.every_minute(first, t, *q), (np.asarray(d.get("t") or [], np.int64), np.asarray(d.get("o") or [], float))


def open_pass(data: Path, start_t: int) -> Pass:
    """The market up to the desk's last stored minute."""
    with np.load(B.SEED) as z:
        seed = {k: z[k] for k in "OHLCV"}
    first, cols, fund = stored(data)
    return frames(first, cols, seed, fund, start_t // 60)
