"""Options & F&O, paper trading from Monday 28 Dec 2026 (the owner's order of 27 Dec): two sets of accounts beside the desk's own.

  set "o"  the 1,746 strategies of the Backtested Results tab, each on a fresh account from 28 Dec: the original's own trades, as the desk records them
  set "v"  the 10 optimized versions of each, 17,460 accounts: the original's signals, with the version's own filter, strike and way out (fnv_core.py - the
           code that made the two-year test). The settings were fixed on 27 Dec 2026 (book.json) and are never changed.

Every few minutes in the session one short run reads the originals' trades (premium_trades; read only) and the option quotes the app records every minute,
works out every trade of the days that are not finished yet, and writes small files the page reads. Nothing here writes to the desk's records, talks to a
broker or can place an order: the accounts exist only in these files.

A run is a plain recalculation: stopped, late or run twice, it gives the same trades. A day's trades become final in the evening, when all of them are closed;
an account with a trade still open (a strategy that holds on) stays open from that trade's day.

usage: python fnv_live.py            one run (ends at once when there is nothing to do)
       python fnv_live.py final      the evening run: also closes the finished days
       python fnv_live.py status     what the files say now"""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import fnv_core as K

IST = timezone(timedelta(hours=5, minutes=30))
HERE = Path(__file__).resolve().parent
START = os.getenv("FNV_START", "2026-12-28")
OUT = Path(os.getenv("FNV_OUT", "/data/intraday/fno_versions"))
CHAINS = (Path(os.getenv("ZE_OPTCHAIN_DIR") or "/data/intraday/optchain"), Path(os.getenv("IXO_BN_CHAIN_DIR") or "/data/intraday/optchain_bn"))
INDEX = Path(os.getenv("INDEX_1M_DIR") or "/data/intraday/idx1m")          # the two indexes' one-minute bars, which the app writes after each close
FEED = os.getenv("PREMIUM_BACKEND_URL", "http://backend:8080").rstrip("/") + "/api/premium-paper/today-bars?group=index&fresh=1"      # today's, as the desk reads them
NV, MIN, TICK = 10, 376, .05
MON = {m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}
SYM = re.compile(r"^(NIFTY|BANKNIFTY) (\d\d)([A-Z]{3})(\d\d) (\d+) ([CP])E(?: / (\d+) [CP]E sold)?$")
BLOCK = {"NIFTY_OPTS": 20.0}                       # the desk's own rule for a sold option: 20 times its premium stays blocked
COMM, PCT = 20 * 1.18 / 65, .0005 + .0003503 * 1.18 + .000015 + .000001        # the study engine's costs, a unit: of each order, and of a rupee of premium
IN_PARTS = ", part sold at the first target"
FIELDS = ("a", "u", "exp", "strike", "cp", "side", "qty", "en", "ex", "t", "xt", "pnl", "why", "over", "skip", "pos", "opened")
SKIP = (None, "account empty", "no risk unit")
SHARDS = {"o": 24, "v": 96}


def iso_day(t: float) -> str:
    return datetime.fromtimestamp(t, IST).strftime("%Y-%m-%d")


def open_t(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(hour=9, minute=15, tzinfo=IST).timestamp())


def num(day: str) -> int:
    return date.fromisoformat(day).toordinal()


# -- the recorded quotes --------------------------------------------------------------------------------------------------------------------------------

class Recorded:
    """One session of one index: the first snapshot of every minute after 09:15, as the app's recorder wrote it."""

    def __init__(self, path: Path, day: str, u: int, until: float):
        self.day, self.u, self.q, self.exp, self.kept = day, u, {}, [], {}
        self.spot, self.last, t0 = np.full(MIN, np.nan), -1, open_t(day)
        with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:                       # the line being written now
                    continue
                k = int(r["t"] - t0) // 60
                if not r.get("rows") or r["t"] > until or not 0 <= k < MIN or np.isfinite(self.spot[k]):
                    continue
                self.spot[k] = float(r["spot"]) if r.get("spot") else np.nan
                self.last = max(self.last, k)
                for e in r["exp"]:
                    if e not in self.exp:
                        self.exp.append(e)
                for ei, strike, cp, _ltp, bid, _bq, ask, _aq, *_ in r["rows"]:
                    if bid and ask and 0 < bid <= ask:
                        a = self.q.setdefault((num(r["exp"][ei]), int(strike), 1 if cp == "C" else -1), np.full((2, MIN), np.nan))
                        a[0, k], a[1, k] = bid, ask

    def quotes(self, key):
        """(bid, ask) of a contract at every minute. Minutes in which it was not one of the strikes the recorder follows (the index had moved away) are read
        from the nearest strike that was: moved by the points between them when that strike is in the money, by half of them when not."""
        if key not in self.kept:
            self.kept[key] = self._quotes(key)
        return self.kept[key]

    def _quotes(self, key):
        a = self.q.get(key)
        a = np.full((2, MIN), np.nan) if a is None else a.copy()
        hole = np.isnan(a[0]) & np.isfinite(self.spot)
        if not hole.any():
            return a
        e, strike, cp = key
        for k in sorted((k for k in self.q if k[0] == e and k[2] == cp and k[1] != strike), key=lambda k: abs(k[1] - strike)):
            b = self.q[k]
            m = hole & np.isfinite(b[0])
            if m.any():
                deeper = cp * (k[1] - strike)                       # above zero: this contract is deeper in the money than the recorded one
                if deeper > 0:
                    a[:, m] = b[:, m] + deeper * np.where(cp * (self.spot[m] - k[1]) >= 0, 1.0, .5)
                else:
                    a[:, m] = np.maximum(b[:, m] / 2, TICK)
                hole &= ~m
                if not hole.any():
                    break
        return a


def index_bars(day: str, until: float) -> dict:
    """{index: {minute: (open, close)}}, the finished one-minute bars of a session: today's from the feed the desk trades on, a past day's from the store."""
    out, t0 = {0: {}, 1: {}}, open_t(day)
    rows = {}
    if day == iso_day(time.time()):
        try:
            with urllib.request.urlopen(FEED, timeout=20) as fh:
                got = json.load(fh)                                 # once: it holds both indexes
            rows = {u: [(int(r[0]), float(r[1]), float(r[4])) for r in got.get(n) or []] for u, n in ((0, "NIFTY"), (1, "BANKNIFTY"))}
        except Exception as exc:  # noqa: BLE001 - the recorder's own readings stand in
            print("index bars:", str(exc)[:120])
    for u, n in ((0, "NIFTY"), (1, "BANKNIFTY")):
        p = INDEX / n / f"{day}.csv.gz"
        if not rows.get(u) and p.exists():
            with gzip.open(p, "rt") as fh:
                rows[u] = [(int(float(x[0])), float(x[1]), float(x[4])) for x in (line.split(",") for line in fh) if x[0][:1].isdigit()]
        for t, o, c in rows.get(u) or []:
            if 0 <= (t - t0) // 60 < MIN - 1 and t + 60 <= until and o > 0 and c > 0:
                out[u][(t - t0) // 60] = (o, c)
    return out


def index_path(day: str, until: float, recorded) -> np.ndarray:
    """[index, minute]: both indexes at the start of every minute (minute 0: the day's first print), made as the two-year test made it, from the one-minute bars;
    a minute without a bar takes the recorder's reading. What a run has written down is never changed, so a later run decides as the first one did."""
    p, now = OUT / f"index_{day}.json", min(int(until - open_t(day)) // 60, MIN - 1)
    kept = json.loads(p.read_text()) if p.exists() else {"0": {}, "1": {}}
    a = np.full((2, MIN), np.nan)
    for u in (0, 1):
        for k, v in kept[str(u)].items():
            a[u, int(k)] = v
    if now >= 0 and not np.isfinite(a[:, :now + 1]).all():
        bars, new = index_bars(day, until), False
        for u in (0, 1):
            for k in np.flatnonzero(~np.isfinite(a[u, :now + 1])).tolist():
                b = bars[u].get(max(k - 1, 0))
                v = b[k > 0] if b else float(recorded[u].spot[k]) if recorded[u] else math.nan
                if math.isfinite(v):
                    a[u, k] = v
                    if b or k <= now - 10:                          # a late bar may still come: a stand-in is only written down after ten minutes
                        kept[str(u)][str(k)] = v
                        new = True
        if new:
            put(p.name, json.dumps(kept).encode())
    return a


class Book:
    """The recorded sessions since the start, read when needed."""

    def __init__(self, until: float):
        self.until, self.kept, self.path = until, {}, {}
        self.files = ({}, {})
        for u in (0, 1):
            for p in sorted(CHAINS[u].glob("*.jsonl*")) if CHAINS[u].exists() else []:
                d = p.name[:10]
                if START <= d <= iso_day(until) and (d not in self.files[u] or p.suffix != ".gz"):
                    self.files[u][d] = p
        self.days = sorted(set(self.files[0]) | set(self.files[1]))
        while self.days and self.length(self.days[-1]) < 0:         # today's file before its first minute
            self.days.pop()

    def get(self, day: str, u: int):
        if (day, u) not in self.kept:
            p = self.files[u].get(day)
            self.kept[day, u] = Recorded(p, day, u, self.until) if p else None
        return self.kept[day, u]

    def index(self, day: str) -> np.ndarray:
        if day not in self.path:
            self.path[day] = index_path(day, self.until, [self.get(day, u) for u in (0, 1)])
        return self.path[day]

    def length(self, day: str) -> int:
        return max((r.last for r in (self.get(day, 0), self.get(day, 1)) if r), default=-1)


# -- the originals' trades ------------------------------------------------------------------------------------------------------------------------------

def read_desk(db, ids, since: str) -> dict:
    """Their records from `since` on, read twice: the desk replaces an account's open records in one stroke, and a read could fall into that moment."""
    want = {k: 1 for k in ("acct", "mkt", "sym", "side", "entry_t", "exit_t", "entry", "exit", "last", "open", "unit", "r_net", "r_gross", "fixed_qty", "reason", "date", "exit_date", "no_quote", "rank", "sealed")}
    q = {"acct": {"$in": ids}, "entry_t": {"$gte": open_t(since)}, "mkt": {"$in": ["NIFTY_OPT", "NIFTY_OPTS", "NIFTY_IXO", "NIFTY_D_IXO", "BANKNIFTY_IXO"]}}
    docs = {}
    for n in (0, 1):
        time.sleep(1.5 * n)
        docs.update((d["_id"], d) for d in db.premium_trades.find(q, want))
    return docs


def as_of(docs: dict, until: float) -> dict:
    """The records as they stood at `until` (the tests replay a recorded day with this)."""
    out = {}
    for i, d in docs.items():
        if d["entry_t"] <= until:
            out[i] = {**d, "exit_t": None, "open": True} if d.get("exit_t") and d["exit_t"] > until else d
    return out


def in_parts(d: dict):
    """The average price of a trade that was sold in parts, None for every other one. The strategies of the YouTube studies that sell a part at the first target
    keep the price of the LAST sale in `exit`; the part sold before is only in the profit (r_net, which is after the study engine's costs). The books that
    choose their own size, and ND-186, write their average price themselves: there the profit before costs is exactly exit less entry."""
    en, ex, sd, u = d["entry"], d.get("exit"), d["side"], d.get("unit") or 0.
    if d["mkt"] not in ("NIFTY_OPT", "NIFTY_OPTS") or d.get("fixed_qty") or u <= 0 or ex is None or d.get("r_net") is None or d.get("r_gross") is None:
        return None
    last = sd * (ex - en)
    if abs(d["r_gross"] * u - last) < .02:
        return None
    made = d["r_net"] * u + 2 * COMM + PCT * (en + ex)
    return max(en + sd * made, 0.) if abs(made - last) > 1e-4 else None


class Legs:
    """One entry day's records as arrays: a line for every option bought or sold (a spread record gives two)."""

    def __init__(self, docs, rows, day: str, book: Book, days):
        self.day, self.bad = day, {}
        t0, line = open_t(day), []
        at = {d: g for g, d in enumerate(days)}
        for d in sorted(docs, key=lambda d: (rows[d["acct"], d["mkt"].removesuffix("_IXO")], d["entry_t"], d.get("rank") if d.get("rank") is not None else 1e9, d["_id"])):
            m = SYM.match(d["sym"] or "")
            if not m or d.get("no_quote") or not d.get("entry") or d["entry"] <= 0:
                self.bad["no price" if m else str(d["sym"])[:24]] = self.bad.get("no price" if m else str(d["sym"])[:24], 0) + 1
                continue
            u = int(m[1] == "BANKNIFTY")
            exp, cp = date(2000 + int(m[4]), MON[m[3]], int(m[2])).toordinal(), 1 if m[6] == "C" else -1
            shut = not d.get("open") and d.get("exit_t") is not None
            g = at.get(iso_day(d["exit_t"]), len(days) - 1) if shut else len(days) - 1
            k0 = min(max(int(d["entry_t"] - t0) // 60, 0), K.LAST)
            k1 = min(max(int(d["exit_t"] - open_t(days[g])) // 60, 0), K.LAST) if shut else 0
            rec0, rec1, side = book.get(day, u), book.get(days[g], u), int(d["side"])
            ks = [(int(m[5]), side)] + ([(int(m[7]), -side)] if m[7] else [])

            def net(rec, k, buy):
                """what the record's contracts cost (or bring) together at minute k"""
                if rec is None or k > K.LAST:
                    return math.nan
                v = 0.
                for strike, sd in ks:
                    b, a = rec.quotes((exp, strike, cp))[:, k]
                    v += sd * side * ((a + TICK) if (sd > 0) == buy else max(b - TICK, 0.))
                return v

            def nearer(rec, k, px, buy):
                a, b = abs(net(rec, k, buy) - px), abs(net(rec, k + 1, buy) - px)
                return k + 1 if b < (a if a == a else 1e9) - .02 else k
            k0 = nearer(rec0, k0, d["entry"], True)
            if shut:
                k1 = nearer(rec1, k1, d["exit"], False)
                k1 = min(k0 + 1, K.LAST) if g == 0 and k1 <= k0 else k1
            parts = in_parts(d)
            for strike, sd in ks:
                en, ex = d["entry"], parts if parts is not None else d["exit"] if shut else d.get("exit") or d.get("last") or d["entry"]
                if len(ks) > 1 or not shut and parts is None:       # still open: what closing it brings now; a spread is recorded at its net price: each leg at its own
                    q = rec1.quotes((exp, strike, cp)) if rec1 else np.full((2, MIN), np.nan)
                    f = np.flatnonzero(np.isfinite(q[0]))
                    kk = k1 if shut else int(f[-1]) if len(f) else 0
                    mark = max(q[0, kk] - TICK, 0.) if sd > 0 else q[1, kk] + TICK
                    ex = float(mark) if math.isfinite(mark) else ex
                if len(ks) > 1:
                    b, a = rec0.quotes((exp, strike, cp))[:, k0] if rec0 else (math.nan, math.nan)
                    en = a + TICK if sd > 0 else max(b - TICK, TICK)
                    if not (math.isfinite(en) and math.isfinite(mark)):
                        en, ex = (d["entry"], d["exit"] or d["entry"]) if sd == side else (0., 0.)
                line.append((rows[d["acct"], d["mkt"].removesuffix("_IXO")], int(d["entry_t"]), int(d["exit_t"]) if shut else 0, u, exp, strike, cp, sd, k0, k1, g if shut else 0, shut,
                             float(en), float(ex), float(d.get("unit") or 0), int(d.get("fixed_qty") or 0), (d.get("reason") or "") + (IN_PARTS if parts is not None else ""), len(line) if sd == side else -1,
                             float(d["entry"]) * BLOCK.get(d["mkt"], 1.) if sd == side else 0.))
        z = list(zip(*line)) if line else [[] for _ in range(19)]
        for i, (n, ty) in enumerate((("o", "i4"), ("t", "i8"), ("xt", "i8"), ("u", "i4"), ("exp", "i4"), ("strike", "i4"), ("cp", "i4"), ("side", "i4"), ("k0", "i4"), ("k1", "i4"), ("dx", "i4"), ("closed", "?"),
                                     ("ent", "f8"), ("ex", "f8"), ("unit", "f8"), ("q", "i4"), ("reason", "O"), ("first", "i4"), ("block", "f8"))):
            setattr(self, n, np.array(z[i], ty))
        self.n = len(line)


def sessions(legs: Legs, book: Book, days, now: int):
    """The quotes of the entry day and the sessions after it, holding the contracts these legs need at all five strikes, and each leg's row in them."""
    row, Q = np.full((legs.n, 5, len(days)), -1, "i4"), []
    held = np.where(legs.closed, legs.dx, len(days) - 1)
    for g, d in enumerate(days):
        ix, sell, buy = {}, [], []
        for n in np.flatnonzero(held >= g):
            rec = book.get(d, int(legs.u[n]))
            if rec is None:
                continue
            for j, s in enumerate(K.SHIFTS):
                key = (int(legs.exp[n]), int(legs.strike[n] + legs.cp[n] * s * K.STEP[legs.u[n]]), int(legs.cp[n]))
                if (legs.u[n], key) not in ix:
                    b, a = rec.quotes(key)
                    ix[legs.u[n], key] = len(sell)
                    sell.append(np.maximum(b - TICK, 0.))
                    buy.append(a + TICK)
                row[n, j, g] = ix[legs.u[n], key]
        if not len(sell):
            sell, buy = [np.full(MIN, np.nan)], [np.full(MIN, np.nan)]
        Q.append(K.Quotes(np.array(sell), np.array(buy), book.index(d), now if g == len(days) - 1 else K.LAST))
    return row, Q


# -- one entry day's trades of both sets ----------------------------------------------------------------------------------------------------------------

def originals(L: Legs) -> dict:
    """Set "o": the desk's records as they are."""
    return dict(a=L.o, leg=np.arange(L.n), strike=L.strike, en=L.ent, ex=L.ex, xt=np.where(L.closed, L.xt, 0), why=L.reason, unit=L.unit, own=L.q, blocks=L.block, pos=np.maximum.accumulate(L.first) if L.n else L.first)


def versions(L: Legs, V: dict, row, Q, days) -> dict:
    """Set "v": the ten versions' trades on these signals."""
    today = L.exp == num(L.day)
    R = K.day_versions(dict(o=L.o, t=L.t, k0=L.k0, k1=L.k1, dx=L.dx, side=L.side, cp=L.cp, u=L.u, ent=L.ent, ex=L.ex, q=L.q, today=today, closed=L.closed, row=row), V, Q)
    v, g = R["v"], R["leg"]
    strike = L.strike[g] + L.cp[g] * (V["j"][v] - 2) * np.array(K.STEP)[L.u[g]]
    s = K.EXITS[V["e"][v], 0]
    t0 = np.array([open_t(d) for d in days])
    live = R["why"] == K.OPEN
    why = np.array(K.WHY, "O")[R["why"]]
    own = R["why"] == K.OWN
    why[own] = L.reason[g][own]
    other = own & (V["j"][v] != 2)                                 # at another strike it sells its own contract, all of it at once
    why[other] = [w.removesuffix(IN_PARTS) for w in why[other]]
    blocks = np.zeros(len(v))
    if len(v):
        pos = np.flatnonzero(np.r_[True, (R["pos"][1:] != R["pos"][:-1]) | (v[1:] != v[:-1])])
        size = np.diff(np.r_[pos, len(v)])
        one = size == 1
        sd, k, e = L.side[g], strike, R["en"]
        part = np.where(sd > 0, e, np.where(np.repeat(one, size), np.maximum(20 * e, .09 * k), .03 * k))
        blocks[pos] = np.add.reduceat(part, pos)
    return dict(a=v, leg=g, strike=strike, en=R["en"], ex=R["out"], xt=np.where(live, 0, t0[np.minimum(R["xd"], len(days) - 1)] + 60 * R["x"]), why=why,
                unit=np.where(s < K.NONE, s, .5) * R["b"], own=L.q[g], blocks=blocks, pos=R["pos"])


def table(picks) -> dict:
    n = len(picks)
    return dict(first=np.arange(n) * NV, count=np.full(n, NV), f=np.array([x[0] for p in picks for x in p]), j=np.array([x[1] for p in picks for x in p]), e=np.array([x[2] for p in picks for x in p]))


# -- the accounts ---------------------------------------------------------------------------------------------------------------------------------------

def money(T: dict, cash: np.ndarray):
    """Every account's trades (sorted by account, time, position) through the desk's own money rules. Fills qty, pnl, over, skip; returns the cash after."""
    n, after = len(T["a"]), cash.copy()
    qty, pnl, over, skip = np.zeros(n, "i8"), np.zeros(n, "i8"), np.zeros(n, bool), np.zeros(n, "i1")
    C = {k: T[k].tolist() for k in ("a", "pos", "day", "t", "xt", "unit", "own", "u", "blocks", "en", "ex", "side")}
    orders = [3 if w.endswith(IN_PARTS) else 2 for w in T["why"].tolist()]
    i = 0
    while i < n:
        a, tr, at = C["a"][i], [], []
        while i < n and C["a"][i] == a:
            j = i + 1
            while j < n and C["a"][j] == a and C["pos"][j] == C["pos"][i] and C["day"][j] == C["day"][i]:
                j += 1
            xt = [C["xt"][x] for x in range(i, j)]
            tr.append((C["t"][i], None if 0 in xt else max(xt), C["unit"][i], C["own"][i], C["u"][i], C["blocks"][i], [(C["en"][x], C["ex"][x], C["side"][x], orders[x]) for x in range(i, j)]))
            at.append(i)
            i = j
        after[a], res, _ = K.walk(float(cash[a]), tr)
        for x, (q, p, o, w) in zip(at, res):
            for y, r in enumerate(p):
                qty[x + y], pnl[x + y], over[x + y], skip[x + y] = q, r, o, SKIP.index(w)
    T.update(qty=qty, pnl=pnl, over=over, skip=skip)
    return after


def put(name: str, body: bytes):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / (name + ".tmp")
    p.write_bytes(body)
    os.replace(p, OUT / name)


def pack(obj) -> bytes:
    return gzip.compress(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode(), 6)


def sym(u, exp, strike, cp) -> str:
    d = date.fromordinal(int(exp))
    return f"{('NIFTY', 'BANKNIFTY')[u]} {d.day:02d}{list(MON)[d.month - 1]}{d.year % 100:02d} {strike} {'CE' if cp > 0 else 'PE'}"


def columns(T: dict, m) -> dict:
    """Trades as the page reads them: contract and reason by number, prices in paise, times from the first entry on."""
    ix = np.flatnonzero(m)
    S, W = {}, {}
    s = [S.setdefault(sym(*x), len(S)) for x in zip(T["u"][ix].tolist(), T["exp"][ix].tolist(), T["strike"][ix].tolist(), T["cp"][ix].tolist())]
    w = [W.setdefault(x, len(W)) for x in T["why"][ix].tolist()]
    t = T["t"][ix]
    t0 = int(t.min()) if len(t) else 0
    return dict(sym=list(S), why=list(W), t0=t0, a=T["a"][ix].tolist(), s=s, sd=T["side"][ix].tolist(), q=T["qty"][ix].tolist(), en=np.rint(100 * T["en"][ix]).astype("i8").tolist(), ex=np.rint(100 * T["ex"][ix]).astype("i8").tolist(),
                t=(t - t0).tolist(), h=np.where(T["xt"][ix] > 0, T["xt"][ix] - t, -1).tolist(), p=T["pnl"][ix].tolist(), w=w, over=T["over"][ix].astype(int).tolist(), skip=T["skip"][ix].tolist())


def history(T: dict, n: int) -> dict:
    """The finished trades of every account, added up: totals, and one line a day with a trade."""
    ok = T["skip"] == 0
    a, p = T["a"], T["pnl"]
    add = lambda w: np.bincount(a[ok], w[ok].astype("f8"), n).astype("i8").tolist()
    day = epoch_day(T["t"])
    days = np.unique(day)
    at = np.searchsorted(days, day)
    key = a[ok].astype("i8") * (len(days) + 1) + at[ok]
    u, inv = np.unique(key, return_inverse=True)
    sums = [np.bincount(inv, w, len(u)).astype("i8") for w in (p[ok].astype("f8"), np.ones(ok.sum()), (p[ok] > 0).astype("f8"))]
    acc, dd = u // (len(days) + 1), u % (len(days) + 1)
    return dict(days=[date.fromordinal(int(d)).isoformat() for d in days], trades=add(np.ones(len(a))), wins=add(p > 0), pnl=add(p), won=add(np.maximum(p, 0)), lost=add(np.maximum(-p, 0)), over=add(T["over"]),
                skipped=np.bincount(a[~ok], minlength=n).tolist(), dy=dict(a=acc.tolist(), d=dd.tolist(), p=sums[0].tolist(), n=sums[1].tolist(), w=sums[2].tolist()))


def epoch_day(t):
    return (np.asarray(t, "i8") + 19800) // 86400 + 719163            # date.toordinal of a moment, in India


class Set:
    """One set's accounts: what is final (kept in state_<set>.npz) and what this run works out."""

    def __init__(self, name: str, caps: np.ndarray):
        self.name, self.caps, self.n = name, caps, len(caps)
        self.path = OUT / f"state_{name}.npz"
        if self.path.exists():
            z = np.load(self.path)
            self.day, self.cash, self.kept, self._T = z["seal_day"], z["seal_cash"], z["kept"].tolist(), None
        else:
            self.day, self.cash, self.kept = np.zeros(self.n, "i8"), caps.astype("f8"), [0, 0]
            self._T = {k: np.zeros(0, "O" if k == "why" else "f8" if k in ("en", "ex") else "i8") for k in FIELDS}

    @property
    def T(self):
        """The finished trades (read only when an evening run or a first run needs them)."""
        if self._T is None:
            z = np.load(self.path)
            self._T = {k: z["T_" + k] for k in FIELDS}
            self._T["why"] = z["words"].astype("O")[self._T["why"]]
        return self._T

    @T.setter
    def T(self, v):
        self._T, self.kept = v, [len(v["a"]), len(np.unique(v["a"]))]

    def save(self):
        p = self.path.with_suffix(".tmp.npz")
        words, code = np.unique(self.T["why"].astype("U"), return_inverse=True) if len(self.T["a"]) else (np.array(["open"]), np.zeros(0, "i8"))
        np.savez_compressed(p, seal_day=self.day, seal_cash=self.cash, kept=np.array(self.kept), words=words, **{"T_" + k: code.astype("i4") if k == "why" else v for k, v in self.T.items()})
        os.replace(p, self.path)

    def seal(self, N: dict, after: np.ndarray, day: str):
        """The evening: an account's trades are final through `day`, or up to the day before its first trade that is still open."""
        d = N["day"]
        first = np.full(self.n, 10 ** 9)
        np.minimum.at(first, N["a"][N["xt"] == 0], d[N["xt"] == 0])
        upto = np.minimum(first - 1, num(day))
        go = d <= upto[N["a"]]
        kept = {k: np.r_[self.T[k], N[{"opened": "day"}.get(k, k)][go]] for k in FIELDS}
        o = np.lexsort((kept["pos"], kept["t"], kept["a"]))
        self.T = {k: v[o] for k, v in kept.items()}
        whole = upto == num(day)
        part = np.flatnonzero(~whole)
        self.cash[whole] = after[whole]
        for a in part.tolist():                                    # still holding: the cash after what is final (all of it closed)
            self.cash[a] = self.caps[a] + self.T["pnl"][self.T["a"] == a].sum()
        self.day = np.maximum(self.day, upto)


def one_run(docs: dict, book: Book, conf: dict, until: float, final: bool):
    rows = {(r[0], r[1]): n for n, r in enumerate(conf["rows"])}
    caps = np.array([r[2] for r in conf["rows"]], "f8")
    S = {"o": Set("o", caps), "v": Set("v", np.repeat(caps, NV))}
    V, new, bad = table(conf["picks"]), {"o": [], "v": []}, {}
    if not book.days:
        return S, None, bad
    now, last = book.length(book.days[-1]), book.days[-1]
    if last < iso_day(until) or datetime.fromtimestamp(until, IST).hour * 60 + datetime.fromtimestamp(until, IST).minute >= 15 * 60 + 32:
        now = K.LAST
    by = {}
    for d in docs.values():
        if (d["acct"], d["mkt"].removesuffix("_IXO")) in rows:
            by.setdefault(iso_day(d["entry_t"]), []).append(d)
    for g, day in enumerate(book.days):
        x = num(day)
        need = {s: S[s].day < x for s in S}
        if not (need["o"].any() or need["v"].any()) or day not in by:
            continue
        owner = need["o"] | need["v"].reshape(-1, NV).any(1)
        docs_ = [d for d in by[day] if owner[rows[d["acct"], d["mkt"].removesuffix("_IXO")]]]
        days = book.days[g:]
        L = Legs(docs_, rows, day, book, days)
        for k, n in L.bad.items():
            bad[k] = bad.get(k, 0) + n
        if not L.n:
            continue
        row, Q = sessions(L, book, days, now)
        for s, R in (("o", originals(L)), ("v", versions(L, V, row, Q, days))):
            m = need[s][R["a"]] & (np.isfinite(R["en"]) & np.isfinite(R["ex"].astype("f8")))
            q = R["leg"][m]
            new[s].append(dict(a=R["a"][m].astype("i8"), day=np.full(m.sum(), x), t=L.t[q], u=L.u[q], exp=L.exp[q], cp=L.cp[q], side=L.side[q], strike=R["strike"][m], en=np.round(R["en"][m], 2), ex=np.round(R["ex"][m].astype("f8"), 2), xt=R["xt"][m].astype("i8"),
                               why=R["why"][m], unit=R["unit"][m], own=R["own"][m], blocks=R["blocks"][m], pos=R["pos"][m].astype("i8")))
    made = {}
    for s, st in S.items():
        if new[s]:
            N = {k: np.concatenate([x[k] for x in new[s]]) for k in new[s][0]}
        else:
            N = {k: np.zeros(0, "O" if k == "why" else "f8" if k in ("en", "ex", "unit", "blocks") else "i8") for k in ("a", "day", "t", "u", "exp", "cp", "side", "strike", "en", "ex", "xt", "why", "unit", "own", "blocks", "pos")}
        o = np.lexsort((np.arange(len(N["a"])), N["pos"], N["t"], N["a"]))
        N = {k: v[o] for k, v in N.items()}
        after = money(N, st.cash)
        made[s] = N
        if final:
            st.seal(N, after, last)
    return S, made, bad


def publish(S, made, book, bad, until, t_run, final):
    """The files the page reads: <set>_now (what is not final yet), <set>_hist (what is, added up) and <set>_t<n> (its trades), and status."""
    OUT.mkdir(parents=True, exist_ok=True)
    seal = {}
    for s, st in S.items():
        N = made[s]
        rest = N["day"] > st.day[N["a"]]
        put(f"{s}_now.bin", pack(dict(asof=int(until), trades=columns(N, rest))))
        seal[s] = f"{st.kept[0]}-{int(st.day.max())}"
        if final or not (OUT / f"{s}_hist.bin").exists():
            newest = np.zeros(len(st.T["a"]), bool)
            newest[np.argsort(np.where(st.T["skip"] == 0, -st.T["xt"], 0), kind="stable")[:300]] = True
            put(f"{s}_hist.bin", pack(dict(seal=seal[s], recent=columns(st.T, newest), **history(st.T, st.n))))
            shard = st.T["a"] * SHARDS[s] // st.n
            for k in range(SHARDS[s]):
                put(f"{s}_t{k}.bin", pack(columns(st.T, shard == k)))
            st.save()
    busy = {s: dict(accounts=int(S[s].n), final=S[s].kept[0], now=int((made[s]["day"] > S[s].day[made[s]["a"]]).sum()), open=int((made[s]["xt"] == 0).sum())) for s in S}
    put("status.bin", pack(dict(asof=int(until), start=START, days=book.days, seal=seal, sets=busy, not_priced=bad, seconds=round(t_run, 1), shards=SHARDS, final=book.days[-1] if final else None)))
    return busy


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "status":
        print(gzip.decompress((OUT / "status.bin").read_bytes()).decode() if (OUT / "status.bin").exists() else "no run yet")
        return
    t0, until = time.time(), time.time()
    if iso_day(until) < START:
        print("starts on", START)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    conf = json.loads((HERE / "book.json").read_text(encoding="utf-8"))
    book = Book(until)
    st = json.loads(gzip.decompress((OUT / "status.bin").read_bytes())) if (OUT / "status.bin").exists() else None
    last = book.days[-1] if book.days else None
    hm = datetime.fromtimestamp(until, IST).strftime("%H:%M")
    if st and what != "final" and (last != iso_day(until) or hm > "15:50") and st["asof"] > open_t(last or START) + 6 * 3600 + 35 * 60:
        return                                                      # no session now, and the last one is in the files
    if st and what == "final" and st.get("final") == last:
        return
    final = what == "final" and bool(last) and (last < iso_day(until) or hm >= "16:30")
    from pymongo import MongoClient
    db = MongoClient(os.environ["FACTORY_MONGO_URL"].strip(), tz_aware=True)[os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]
    since = START
    p = OUT / "state_o.npz"
    if p.exists():                                                  # nothing before the oldest day an account still has open
        low = min(int(np.load(OUT / f"state_{s}.npz")["seal_day"].min()) for s in ("o", "v") if (OUT / f"state_{s}.npz").exists())
        since = max(START, date.fromordinal(low + 1).isoformat()) if low else START
    docs = read_desk(db, sorted({r[0] for r in conf["rows"]}), since)
    if final:                                                       # only a day the desk has finished: after 17:30 it works the day out once more and marks what it keeps as sealed
        final = str((db.premium_meta.find_one({"_id": "sig_index"}) or {}).get("sig") or "").rsplit("|", 1)[-1] >= last
        final = final and not any(not d.get("open") and d.get("sealed") is False and d["entry_t"] > until - 4 * 86400 for d in docs.values())
    S, made, bad = one_run(docs, book, conf, until, final)
    if made is None:
        put("status.bin", pack(dict(asof=int(until), start=START, days=[], seal={"o": "0-0", "v": "0-0"}, sets={}, not_priced={}, seconds=0, shards=SHARDS)))
        print("no recorded session yet")
        return
    busy = publish(S, made, book, bad, until, time.time() - t0, final)
    print(datetime.now(IST).strftime("%d %b %H:%M:%S"), "final" if final else "run", "records", len(docs), json.dumps(busy), "not priced", bad, f"{time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
