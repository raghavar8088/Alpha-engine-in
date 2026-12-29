"""The fast lane's door (30 Dec 2026): the receiving side of the fast lane, inside the backend.

WHY. premium_live copies the paper desk's rows every 20 s, and a row is written one to six minutes after the minute that
made it. The fast lane (a program of its own: no orders, no broker keys) calculates the same strategies at the second a
minute ends and writes what it finds to a Redis stream. This file reads the stream and lets premium_live act at once, by
premium_live's own functions, under its own rules and locks. The 20 s copy stays as it is and does all that is left to it.

SWITCHED OFF. Each desk has a setting `fast` in its own state, changed only by set_fast (POST /live/desk/{desk}/fast):
  off     every desk until the owner says otherwise. With every desk off nothing is read or done, and premium_live is
          exactly what it was (its hooks look at _DOOR, which is None, and at `fast_used`, which no desk has).
  shadow  every check up to the order, then a line in FAST_COLL: what would have been sent, when, at what quote. NOTHING
          is sent and no trade record is written.
  on      real orders. Needs the words REAL MONEY (and the PIN where one is required) and the release key on the server
          (KEY_FILE): without that file "on" is refused, and a desk that is on already only behaves as in shadow.

A MESSAGE is one entry of the stream fast_lane:signals: field "m" the JSON text, field "s" its HMAC-SHA256 with the release
key, in hex (pack() makes both; unsigned messages are taken only while no key exists, so only in shadow):
  {"v":1,"kind":"entry"|"level_entry"|"exit"|"gone","key":"ACCT|MKT","id","entry_t","side":1|-1,"entry","stop","target",
   "exit_t","reason","made_at","price","ttl_s"[,"sid","bar_t"]}         "gone": the lane takes an entry back
Dropped and counted: older than MAX_AGE_S when read, wrongly signed, unknown, or an id that does not fit its own fields.

ONE SIGNAL, ONE ORDER, whichever path comes first:
- a trade of the lane has the paper trade's own id (the lane knows it before the row is written), is written before its
  order goes out, and both paths do that under the product's lock: the second one finds it decided;
- the door's "no" (price, wallet, 100-order limit, desk not ready, anything) decides nothing: the copy decides as ever.
  Only an order that was sent leaves a record;
- a Factory tab row (SF|...) has a random id. The lane's id is made of the strategy and its signal candle (sf_id), so the row
  is known by those two: it takes the lane's trade's id (rows; its own is kept on the trade as fast.alias), and when the
  tab wrote its row first, the door uses the row's id. A Gold Desk H1 position has a random id and no signal candle on
  it: fast H1 signals are refused;
- a paper row of the same strategy and side whose minute differs by up to TWIN_S, while the lane's trade waits for its own
  row, is that trade's row too (_twin); the door in turn leaves a signal alone when the desk holds such a trade.
A row that never comes: the desk's own rule closes the trade ("the fast lane was first and its paper trade never came") after
MISSING_GRACE_S, or twice what that strategy's rows usually take when that is longer (grace), at most GRACE_MAX_S.

SPEED. Quotes come from the door's own connection to Delta's ob_l1 stream (the watcher's is untouched); the wallet is read
every WALLET_EVERY_S, which also keeps a connection to Delta open; the database has connections of its own. The product's
lock is kept, but entries and exits that come together hold it once (up to TOGETHER within JOIN_S): they are different
trades, each touches only its own record and orders. What it costs: a pass or the watcher waits for one such group, about as
long as for one entry today. Every trade carries its times: fast.made_at, received_at, sent_at, answer_at (fast_exit alike).
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import hashlib
import hmac
import json
import logging
import math
import os
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from app.services import premium_live as M

logger = logging.getLogger("fast_door")

STREAM = os.getenv("FAST_LANE_STREAM", "fast_lane:signals")
KEY_FILE = Path(os.getenv("FAST_LANE_KEY_FILE", "/app/backend/.fast_lane_key"))
FAST_COLL = "live_fast_log"        # what the door did or would have done; nothing that trades reads it
LOG_KEEP_S = 14 * 86400
SETTINGS = ("off", "shadow", "on")
KINDS = ("entry", "level_entry", "exit", "gone")
PRODUCTS = ("BTCUSD", "ETHUSD", "XAUTUSD")
MAX_AGE_S = 5.0                    # a message made longer ago than this when it is read is dropped ...
QUEUE_S = 15.0                     # ... and one whose turn at the product's lock comes later than this is left to the copy
ENTRY_SPAN_S = (-5.0, 120.0)       # when an entry is made, seen from its own minute
FAR = 0.02                         # an entry price farther than this from the market is an error in the data
QUOTE_S = 1.0                      # a stream price counts while its connection was heard within this ...
REPEAT_S = 6.0                     # ... and it is itself no older than this (Delta repeats an unchanged price every 5 s)
WALLET_S, WALLET_EVERY_S = 30.0, 4.0
PASS_S = 180.0                     # the desk's own passes manage what the door opens: none for this long, no entry
TOGETHER, JOIN_S = 5, 0.25         # entries and exits that hold a product's lock together, and how long one may still join
SETTLE_S = 15.0                    # after an order of the door the account check does not count that product
JUST_S = 60.0                      # a signal the lane took this long ago on another desk of the account: a pass waits with it
TWIN_S = 300                       # the same signal under another minute: at most this far apart ...
TWIN_WAIT_S = 3600.0               # ... while the lane's trade is younger than this and has no row of its own
GRACE_MAX_S = 3600.0
NO_RECORD_GRACE_S = {"ETHUSD": 1500.0}      # ether books run only in the paper desk's full passes
SLOW_BAR_S, SLOW_GRACE_S = 14400, 4200.0    # the Factory tab may look at a 4h or 1d candle only an hour after its close
SAFETY_S = 5.0                     # "the safety stop has not fired" is good for this long
BLOCK_MS = 5000
BARS_S = (60, 300, 900, 1800, 2700, 3600, 14400, 86400)    # the Factory's time frames
QUIET = ("the desk is not live", "this strategy is switched off")   # only counted


# -- messages ------------------------------------------------------------------------------------------------------------


def sf_id(sid: str, bar_t, symbol: str = "XAUTUSD") -> str:
    """The id of a Factory strategy's signal on the candle that starts at bar_t (the lane makes it the same way)."""
    return M.SF_ID + hashlib.sha1(f"{M.SF_DESK}|{sid}|{symbol}|{int(bar_t)}".encode()).hexdigest()[:12]


def _key() -> bytes | None:
    """The release key, or None: then no order leaves this file, whatever the desks' settings say."""
    try:
        k = KEY_FILE.read_bytes().strip()
    except OSError:
        return None
    return k if len(k) >= 16 else None


def _sig(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def pack(msg: dict, key: bytes | None = None) -> dict:
    """A message's fields in the stream, as the lane's sender writes them."""
    m = json.dumps(msg, separators=(",", ":"))
    return {"m": m, "s": _sig(key, m)} if key else {"m": m}


def parse(fields: dict, now: float) -> dict:
    """A message with clean values; ValueError says why it cannot be used."""
    text, key = str(fields.get("m") or ""), _key()
    if key is not None and not hmac.compare_digest(_sig(key, text), str(fields.get("s") or "")):
        raise ValueError("wrong signature")
    x = json.loads(text)
    if not isinstance(x, dict) or x.get("v") != 1:
        raise ValueError("unknown version")
    kind = {"level": "level_entry"}.get(x.get("kind"), x.get("kind"))
    if kind not in KINDS:
        raise ValueError(f"unknown kind {str(kind)[:20]!r}")

    def num(k: str, need: bool = False) -> float | None:
        v = x.get(k)
        if v is None and not need:
            return None
        v = float(v)
        if not math.isfinite(v):
            raise ValueError(f"{k} is not a number")
        return v
    acct, _, mkt = str(x.get("key") or "").partition("|")
    out = {"kind": kind, "acct": acct, "mkt": mkt, "key": f"{acct}|{mkt}", "id": str(x.get("id") or ""),
           "made_at": num("made_at", True), "entry_t": num("entry_t"), "exit_t": num("exit_t"), "bar_t": num("bar_t"),
           "sid": str(x["sid"]) if x.get("sid") else None, "price": num("price"),
           "reason": re.sub(r"[^\w .,%-]", "", str(x.get("reason") or ""))[:40]}
    age, ttl = now - out["made_at"], num("ttl_s")
    if age > (MAX_AGE_S if not ttl or ttl <= 0 else min(MAX_AGE_S, ttl)):
        raise ValueError("old")
    if age < -2:
        raise ValueError("made in the future")
    if not acct or not mkt or not out["id"]:
        raise ValueError("no strategy or id")
    sf = out["id"].startswith(M.SF_ID)
    if sf and not out["bar_t"] and out["entry_t"]:       # the id itself says which candle it is
        out["bar_t"] = next((out["entry_t"] - s for s in BARS_S if sf_id(acct, out["entry_t"] - s) == out["id"]), None)
    if sf:
        out["sid"] = out["sid"] or acct
        if out["sid"] != acct:
            raise ValueError("its strategy and its key differ")
    if kind in ("exit", "gone"):
        return out
    side = x.get("side")
    if side not in (1, -1):
        raise ValueError("no side")
    out.update(side=side, entry=num("entry", True), stop=num("stop") or 0.0, target=num("target") or None)
    if out["entry"] <= 0 or out["stop"] < 0 or (out["target"] or 0) < 0 or not out["entry_t"]:
        raise ValueError("no price or time")
    if not ENTRY_SPAN_S[0] <= out["made_at"] - out["entry_t"] <= ENTRY_SPAN_S[1]:
        raise ValueError("made at another time than its minute")
    if x.get("qty") is not None and not num("qty") > 0:
        raise ValueError("no size on paper")
    if out["id"].startswith(M.H1_ID):
        raise ValueError("H1 ids are random")
    if sf:
        if not out["bar_t"] or out["id"] != sf_id(acct, out["bar_t"]):
            raise ValueError("its id is not its strategy's and candle's")
    else:
        p = out["id"].split("|")
        if len(p) != 5 or p[:2] != [acct, mkt] or p[3] != str(int(out["entry_t"])) or p[4].split("#")[0] != str(side):
            raise ValueError("its id does not fit its fields")
    return out


# -- the lane's trades and their paper rows (premium_live's passes and page call these) ----------------------------------


def _book(t: dict) -> str:
    return f"{t.get('acct')}|{t.get('mkt')}"


class _Lane(dict):
    """Every trade the lane opened on one desk, id -> its marks (key, side, entry_t, at, bar_t, alias, paper_at)."""

    def __init__(self):
        super().__init__()
        self.alias: dict[str, str] = {}            # its paper row's own id -> the trade
        self.bars: dict[tuple, str] = {}           # (strategy, signal candle) -> the trade
        self.waits: set[str] = set()               # trades whose paper row has not been seen

    def put(self, tid: str, f: dict) -> None:
        self[tid] = f
        if f.get("alias"):
            self.alias[f["alias"]] = tid
        if f.get("bar_t"):
            self.bars[f["key"], int(f["bar_t"])] = tid
        (self.waits.discard if f.get("paper_at") else self.waits.add)(tid)

    def drop(self, tid: str) -> None:
        f = self.pop(tid, None)
        self.waits.discard(tid)
        if f and f.get("bar_t") and self.bars.get((f["key"], int(f["bar_t"]))) == tid:
            del self.bars[f["key"], int(f["bar_t"])]

    def owner(self, p: dict) -> str | None:
        """The trade a paper row with another id belongs to."""
        if p["_id"] in self:
            return None
        return self.alias.get(p["_id"]) or (self.bars.get((_book(p), int(p["bar_t"]))) if p.get("bar_t") else None)


_LANE: dict[str, _Lane] = {}     # desk -> its trades of the lane. Read once: only this process opens one, and it is in here
#                                  before it is in the database


async def _lane(db) -> _Lane:
    """The current desk's trades of the lane."""
    k = M._d().key
    if k not in _LANE:
        got = _Lane()
        async for t in M._tc(db).find({"fast.at": {"$gt": 0}}, {"fast": 1, "acct": 1, "mkt": 1, "side": 1,
                                                                "paper_entry_t": 1}):
            f = t["fast"]
            got.put(t["_id"], {"key": _book(t), "side": t.get("side"), "entry_t": float(t.get("paper_entry_t") or 0),
                               **{x: f.get(x) for x in ("at", "bar_t", "alias", "paper_at")}})
        _LANE.setdefault(k, got)
    return _LANE[k]


def _near(f: dict, p: dict) -> bool:
    """The same strategy and side, another minute, close by."""
    return (f["key"] == _book(p) and f["side"] == (1 if int(p.get("side") or 0) > 0 else -1)
            and 0 < abs(float(p.get("entry_t") or 0) - f["entry_t"]) <= TWIN_S)


def _alone(f: dict, now: float) -> bool:
    return not f.get("paper_at") and not f.get("bar_t") and now - float(f["at"]) <= TWIN_WAIT_S


async def rows(db, paper: dict) -> None:
    """A pass has read its paper rows: each one whose signal the lane took under another id takes that trade's id, so every
    rule of the pass (decided, the exit follows the paper, the missing paper trade) sees one trade. The first time a
    trade's row is seen, that and the row's own id and levels go on the trade."""
    lane = await _lane(db)
    if not lane:
        return
    was: dict[str, str] = {}
    for rid in list(paper):
        tid = lane.owner(paper[rid])
        if tid is not None:
            p = paper.pop(rid)
            if tid not in paper:
                paper[tid] = {**p, "_id": tid}
                was[tid] = rid
    now, waits = M._now(), M._WAITING.get(M._d().key) or {}
    for tid in list(lane.waits):
        f = lane.get(tid)
        if f is None:
            continue
        if tid not in paper and _alone(f, now):              # the same signal, written under another minute?
            twins = sorted((abs(p["entry_t"] - f["entry_t"]), i) for i, p in paper.items()
                           if p.get("open") and i not in lane and i not in waits and _near(f, p))
            for _d, rid in twins:
                if await M._tc(db).find_one({"_id": rid}, {"_id": 1}) is None:
                    paper[tid] = {**paper.pop(rid), "_id": tid}
                    was[tid] = rid
                    break
        p = paper.get(tid)
        if p is None:
            continue
        lane.put(tid, {**f, "paper_at": now, "alias": was.get(tid)})
        await M._set_trade(db, tid, setup=p.get("setup"), **{
            "fast.paper_at": now, "fast.alias": was.get(tid),
            "fast.paper": {k: p.get(k) for k in ("entry_t", "entry", "stop", "target")}})


def took(tid: str, p: dict) -> bool:
    """Under the product's lock, right before a pass enters a paper row: has the lane taken this signal meanwhile? On
    another desk of the account too: the pass asked for that before it had the lock; the next one sees what came of it."""
    now, me = M._now(), M._d().key
    for d in M._peers():
        f = (_LANE.get(d.key) or {}).get(tid)
        if f is not None and (d.key == me or now - float(f["at"]) < JUST_S):
            return True
    lane = _LANE.get(me)
    if not lane:
        return False
    return lane.owner(p) is not None or (tid not in (M._WAITING.get(me) or {}) and any(
        _alone(lane[i], now) and _near(lane[i], p) for i in lane.waits))


async def view(db, paper_rows: list) -> None:
    """The page's paper rows, each under the id of the lane's trade it belongs to."""
    lane = await _lane(db)
    for p in paper_rows:
        p["_id"] = lane.owner(p) or p["_id"]


# -- the door ------------------------------------------------------------------------------------------------------------


class _Call:
    """What premium_live._enter asks of the door for one entry: may it go on to the order, and where do its marks go."""

    def __init__(self, door: "Door", real: bool, marks: dict, lane: _Lane, acct: str):
        self.door, self.real, self.marks, self.lane, self.acct = door, real, marks, lane, acct
        self.base: dict = {}
        self.plan: dict | None = None
        self.sent_at: float | None = None

    def go(self, base: dict, plan: dict) -> bool:
        self.base, self.plan = base, plan
        if self.real:
            base["fast"] = self.marks
            self.lane.put(base["_id"], {"key": _book(base), "side": base["side"], "entry_t": float(base["paper_entry_t"]),
                                        "alias": None, "paper_at": None, **{k: self.marks.get(k) for k in ("at", "bar_t")}})
            self.door.moved(base["product"])
        return self.real


class _Group:
    """Entries and exits of one product that hold its lock together."""

    def __init__(self):
        self.inside, self.joined, self.started = 0, 0, None
        self.ready, self.empty = asyncio.Event(), asyncio.Event()


class Door:
    def __init__(self):
        self.sets: dict[str, str] = {k: "off" for k in M.DESKS}
        self.gen = 0                                       # settings changed: a read of them that began before is thrown away
        self.armed_at: float | None = None
        self.wake = asyncio.Event()
        self.jobs: dict[str, asyncio.Task] = {}
        self.tasks: set[asyncio.Task] = set()
        self.chain: dict[tuple, asyncio.Task] = {}
        self.groups: dict[str, _Group] = {}
        self.q: dict[str, tuple] = {}                      # product -> (bid, ask, when)
        self.heard = -1e9
        self.wallets: dict[str, dict] = {}
        self.seq: collections.Counter = collections.Counter()
        self.sent: dict[str, float] = {}
        self.busy: dict[str, set] = {}
        self.safe: dict[str, float] = {}
        self.main_on = True
        self.n: collections.Counter = collections.Counter()
        self.last: collections.deque = collections.deque(maxlen=50)
        self.speed = {k: collections.deque(maxlen=500) for k in ("received", "decided", "answer")}    # seconds after made_at
        self.lags: collections.deque = collections.deque(maxlen=3000)
        self.redis: dict = {"ok_at": None, "error": None}
        self._own = None

    # -- settings

    def arm(self) -> None:
        """premium_live's passes look at the lane from now on; a desk takes signals after its next pass."""
        if M._DOOR is not self:
            M._DOOR, self.armed_at = self, M._now()

    def active(self) -> bool:
        return any(v != "off" for v in self.sets.values())

    def real(self, desk: str) -> bool:
        return self.sets.get(desk) == "on" and _key() is not None

    def db(self):
        """The paper desk's database on connections of the door's own, so that a page reading every trade never keeps an
        order waiting; without its address (tests) the shared one."""
        url = os.getenv("FACTORY_MONGO_URL", "").strip()
        if not url:
            return M._db()
        if self._own is None:
            from motor.motor_asyncio import AsyncIOMotorClient
            self._own = AsyncIOMotorClient(url, serverSelectionTimeoutMS=3000, maxPoolSize=8)[
                os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]
        return self._own

    async def load(self) -> None:
        db, gen, got = M._db(), self.gen, {}
        if db is None:
            return
        for k, d in list(M.DESKS.items()):
            st = await getattr(db, d.state_coll).find_one({"_id": "state"}, {"fast": 1}) or {}
            got[k] = st["fast"] if st.get("fast") in SETTINGS else "off"
        if gen == self.gen:
            self.sets = got

    async def run(self) -> None:
        """Started once beside premium_live's loop. While every desk is off it reads the desks' settings once a minute and
        does nothing else."""
        while True:
            try:
                await self.load()
                self.turn()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - tried again in a minute; the 20 s copy does not need this
                logger.warning("[fast door] its settings could not be read", exc_info=True)
            with contextlib.suppress(asyncio.TimeoutError, TimeoutError):
                await asyncio.wait_for(self.wake.wait(), 60)
            self.wake.clear()

    def turn(self) -> None:
        """Start what a desk that is not off needs (again, when it has ended), or stop it all."""
        if not self.active():
            for t in self.jobs.values():
                t.cancel()
            self.jobs.clear()
            return
        self.arm()
        for name, make in (("reader", self.reader), ("quotes", lambda: M._stream("door", PRODUCTS, self.quote_in)),
                           ("ahead", self.ahead), ("lag", self.lag)):
            if name not in self.jobs or self.jobs[name].done():
                self.jobs[name] = asyncio.create_task(make())

    def spawn(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    # -- what is read ahead

    def quote_in(self, sym: str, bid: float, ask: float) -> None:
        self.heard = time.monotonic()
        self.q[sym] = (bid, ask, self.heard)

    def quote(self, sym: str) -> dict | None:
        q, now = self.q.get(sym), time.monotonic()
        if q is None or now - self.heard > QUOTE_S or now - q[2] > REPEAT_S:
            return None
        return {"bid": q[0], "ask": q[1], "age_s": round(now - q[2], 3), "src": "stream"}

    async def read_wallet(self) -> None:
        """The current desk's account. A reading during which an order went out or came back is thrown away: it may not
        show that order's margin."""
        a, n = M._acc(), self.seq[M._acc()]
        w = dict(await M.D.wallet())
        if n == self.seq[a]:
            self.wallets[a] = {**w, "read": time.monotonic()}

    async def ahead(self) -> None:
        from app.services import desk_switches
        i = 0
        while True:
            for a in {M.DESKS[k].account for k, v in self.sets.items() if v != "off" and k in M.DESKS}:
                with M._use(M._lead(a)):
                    try:
                        if M._keys_ok():
                            await self.read_wallet()
                        if i % 15 == 0 or a not in self.busy:
                            self.busy[a] = await M._legacy_products(self.db())
                    except Exception as exc:  # noqa: BLE001 - it ages; then the entry reads it itself, or is left
                        self.n["ahead_failed"] += 1
                        logger.info("[fast door] reading ahead failed: %s", str(exc)[:160])
            with contextlib.suppress(Exception):
                self.main_on = await desk_switches.is_on(M.MODULE)
            i += 1
            await asyncio.sleep(WALLET_EVERY_S)

    async def lag(self) -> None:
        """How late this process's own event loop runs things (the pages and the other desks share it): part of the delay.
        A line in the log every ten minutes."""
        t_line = time.monotonic()
        while True:
            t = time.monotonic()
            await asyncio.sleep(0.2)
            self.lags.append(time.monotonic() - t - 0.2)
            if t - t_line > 600:
                t_line = t
                coll = getattr(self.db(), FAST_COLL, None)
                with contextlib.suppress(Exception):
                    await coll.insert_one({"kind": "health", "at": M._now(), "loop_lag_ms": self.lag_ms(),
                                           "counts": dict(self.n), "redis": dict(self.redis)})
                    await coll.delete_many({"at": {"$lt": M._now() - LOG_KEEP_S}})

    def lag_ms(self) -> dict:
        x = sorted(self.lags)
        return {n: round(x[min(len(x) - 1, int(len(x) * p))] * 1000, 1)
                for n, p in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99), ("max", 1.0))} if x else {}

    # -- reading

    async def reader(self) -> None:
        """The stream, read by one waiting call. It begins MAX_AGE_S back, so a signal made during a short break is seen;
        what was made before that is old anyway. Connects again for ever, pausing longer each time."""
        last, pause, warned = f"{int((M._now() - MAX_AGE_S) * 1000)}-0", 1.0, 0.0
        while True:
            r = None
            try:
                import redis.asyncio as redis
                from app.core.config import settings
                r = redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=5)
                while True:
                    got = await asyncio.wait_for(r.xread({STREAM: last}, count=200, block=BLOCK_MS), BLOCK_MS / 1000 + 5)
                    self.redis.update(ok_at=M._now(), error=None)
                    pause = 1.0
                    for _name, entries in got or []:
                        for i, fields in entries:
                            last = i
                            self.take(fields)
                    self.redis["lane_beat"] = await r.get(STREAM + ":beat")      # when the lane last said that it lives
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - the 20 s copy does the work meanwhile
                self.redis["error"] = f"{exc.__class__.__name__}: {exc}"[:160]
                if time.monotonic() - warned > 300 or not warned:
                    warned = time.monotonic()
                    logger.warning("[fast door] the stream cannot be read (%s): the 20 s copy goes on alone", exc)
            finally:
                if r is not None:
                    with contextlib.suppress(Exception):
                        await r.aclose()
            await asyncio.sleep(pause)
            pause = min(pause * 2, 30.0)

    def take(self, fields: dict) -> list[asyncio.Task]:
        """One message: a task for every desk it is for. One strategy's messages on one desk run in the order they came.
        Never raises."""
        got = M._now()
        self.n["received"] += 1
        try:
            x = parse(fields, got)
        except (ValueError, TypeError, AttributeError) as exc:
            why = str(exc)[:60] if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else "unreadable"
            self.n[f"dropped: {why}"] += 1
            return []
        self.speed["received"].append(got - x["made_at"])
        out = []
        for desk, d in list(M.DESKS.items()):
            if self.sets.get(desk, "off") == "off" or (x["acct"], x["mkt"]) not in d.pick:
                continue
            c = (desk, x["key"])
            self.chain[c] = t = self.spawn(self.one(desk, x, got, self.chain.get(c)))
            t.add_done_callback(lambda t, c=c: self.chain.pop(c) if self.chain.get(c) is t else None)
            out.append(t)
        return out

    async def one(self, desk: str, x: dict, got: float, before: asyncio.Task | None) -> str:
        if before is not None:
            await asyncio.wait({before})
        with M._use(desk):
            try:
                return await (self.exit(desk, x, got) if x["kind"] in ("exit", "gone") else self.entry(desk, x, got))
            except Exception as exc:  # noqa: BLE001 - this message only; an order already sent is on its record
                self.n["failed"] += 1
                logger.exception("[fast door %s] %s %s", desk, x["kind"], x["id"])
                return f"failed: {exc}"

    async def note(self, desk: str, x: dict, got: float, result: str, **more) -> str:
        """Count it, keep it for the status and write it to the log (a strategy that is off is only counted)."""
        word, _, why = result.partition(": ")
        self.n[f"{desk} {x['kind']} {word}"] += 1
        self.speed["decided"].append(M._now() - x["made_at"])
        if why in QUIET:
            return result
        rec = {"desk": desk, "setting": self.sets.get(desk), "kind": x["kind"], "key": x["key"], "id": x["id"],
               "side": x.get("side"), "entry_t": x["entry_t"], "result": word, "why": why or None, "made_at": x["made_at"],
               "received_at": got, "at": M._now(), **more}
        self.last.append(rec)
        coll = getattr(self.db(), FAST_COLL, None)
        if coll is not None:
            with contextlib.suppress(Exception):
                await coll.insert_one({**rec, "_id": f"{desk}|{x['kind']}|{x['id']}|{x['made_at']:.3f}"})
        return result

    # -- the product's lock

    @contextlib.asynccontextmanager
    async def together(self, sym: str):
        """The product's lock, held once for up to TOGETHER trades that come within JOIN_S of each other."""
        k = M._ak(sym)
        g = self.groups.get(k)
        if g is None or g.empty.is_set() or g.joined >= TOGETHER or (g.started and time.monotonic() - g.started > JOIN_S):
            g = self.groups[k] = _Group()
            self.spawn(self._hold(g, M._plock(sym)))
        g.inside += 1
        g.joined += 1
        try:
            await g.ready.wait()
            yield
        finally:
            g.inside -= 1
            if not g.inside:
                g.empty.set()

    @staticmethod
    async def _hold(g: _Group, lock: asyncio.Lock) -> None:
        async with lock:
            g.started = time.monotonic()
            g.ready.set()
            await g.empty.wait()

    @contextlib.asynccontextmanager
    async def glance(self, sym: str):
        """Shadow: wait for the lock as an order would, but never keep a real trade waiting for it."""
        async with M._plock(sym):
            pass
        yield

    def moved(self, sym: str) -> None:
        self.seq[M._acc()] += 1
        self.sent[M._ak(sym)] = time.monotonic()

    def in_flight(self) -> set[str]:
        """The current desk's products on which an order of the door went out a moment ago (premium_live._check_books)."""
        return {s for s in M._d().products if time.monotonic() - self.sent.get(M._ak(s), -1e9) < SETTLE_S}

    # -- entries

    def closed(self, desk: str, st: dict, pick: M.Pick) -> str | None:
        """Why this desk takes no entry of this strategy by the lane now; None: it does. _enter has the other rules."""
        from app.services import desk_switches
        now = M._now()
        if st.get("mode") != "live":
            return QUIET[0]
        if not M._cfg(st, pick)["on"]:
            return QUIET[1]
        if not self.main_on or not desk_switches.is_on_cached(M.MODULE):
            return "the module is switched off in Main Control"
        if not M._ADDED_LOADED["done"] or desk in M._DELETING:
            return "the desk's list is being read or changed"
        at = float(st.get("last_cycle_at") or 0)
        if self.armed_at is None or at <= max(self.armed_at, float(st.get("fast_at") or 0)):
            return "the desk has had no pass since the start or the switch"
        if now - at > PASS_S:
            return "the desk's own passes have stopped"
        if st.get("mismatch") and not M.STAYS_ON:
            return "the account does not match the trades"
        if not M._is_lev(((st.get("products") or {}).get(pick.product) or {}).get("leverage")):
            return f"{pick.product}'s leverage is not confirmed"
        if pick.src == M.GOLD_H1:
            return "H1 ids are random"
        return None

    @staticmethod
    def product(st: dict, sym: str) -> M.Product | None:
        """The product's specs as the desk's passes keep them (read again by them every six hours)."""
        c = (st.get("products") or {}).get(sym) or {}
        try:
            return M.Product(int(c["id"]), sym, float(c["contract_value"]), float(c["tick"]), float(c["maintenance_pct"]),
                             float(c["taker_rate"]))
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    async def tab_row(x: dict) -> dict | None:
        """The Factory tab's own row of this signal, when it is written already."""
        return await M._sf_coll().find_one({"desk": M.SF_DESK, "strategy_id": x["acct"], "symbol": "XAUTUSD",
                                            "signal_bar_ts": datetime.fromtimestamp(int(x["bar_t"]), timezone.utc)},
                                           {"position_id": 1, "status": 1})

    async def entry(self, desk: str, x: dict, got: float) -> str:
        pick = M._d().pick.get((x["acct"], x["mkt"]))
        if pick is None:
            return "left: not on this desk"
        real, t0 = self.real(desk), time.monotonic()
        async with (self.together if real else self.glance)(pick.product):
            waited = time.monotonic() - t0
            res, call, q = await self.decide(desk, x, got, pick, real, waited)
        more: dict = {"waited_s": round(waited, 3), "quote": q}
        if call is not None and call.plan is not None:
            b = call.base
            more.update(order={"side": M._side(b["side"]), "contracts": call.plan["contracts"], "client_id": M._cid(b["_id"])},
                        plan=call.plan, stop=b["stop"], target=b["target"], trade=b["_id"])
        if call is not None and call.sent_at:
            more.update(sent_at=call.sent_at, answer_at=await self.after(call, x, pick))
            logger.info("[fast door %s] %s %s, %.2f s after the signal", desk, x["key"], res, more["answer_at"] - x["made_at"])
        return await self.note(desk, x, got, res, **more)

    async def decide(self, desk: str, x: dict, got: float, pick: M.Pick, real: bool, waited: float) -> tuple:
        """Under the product's lock: every question of a pass, then premium_live's own _enter. (result, call, quote)"""
        db, tid, sym = self.db(), x["id"], pick.product
        ids = [tid]                                              # what this signal may be decided under
        if M._now() - x["made_at"] > QUEUE_S:
            return "left: its turn came too late", None, None
        if real and not self.real(desk):
            return "left: the fast lane was switched off meanwhile", None, None
        st = await M._state(db)
        why = self.closed(desk, st, pick)
        product = self.product(st, sym)
        if why or product is None:
            return f"left: {why or 'no product specs yet'}", None, None
        if pick.src == M.GOLD_SF:
            if any(d.key != desk and (pick.acct, pick.mkt) in d.pick for d in M._peers()):
                return "left: another desk of this account lists this Factory strategy", None, None
            row = await self.tab_row(x)
            if row is not None:
                tid = M.SF_ID + str(row["position_id"])      # the tab was first: its own id, the one a pass uses
                ids.append(tid)
                if row.get("status") != "OPEN":
                    return "left: closed on the tab already", None, None
        lane = await _lane(db)
        if (any(i in lane for i in ids) or (x["bar_t"] and (x["key"], int(x["bar_t"])) in lane.bars)
                or await M._tc(db).find_one({"_id": {"$in": ids}}, {"_id": 1}) or await M._deleted_decided(db, ids)):
            return "left: already decided here", None, None
        if pick.src != M.GOLD_SF:
            pre, e = "|".join(x["id"].split("|")[:3]), int(x["entry_t"])
            async for t in M._tc(db).find({"_id": {"$gte": f"{pre}|{e - TWIN_S}", "$lt": f"{pre}|{e + TWIN_S + 1}"}},
                                          {"side": 1, "status": 1, "paper_entry_t": 1}):
                if t.get("status") in M.OPEN_STATUSES and t.get("side") == x["side"] and int(t.get("paper_entry_t") or 0) != e:
                    return "left: the desk holds this strategy's trade of a minute close by", None, None
        if M.ONE_TRADE_A_SIGNAL:
            own = await M._shared_owner(db, pick, tid)
            if own is not None:
                return f"left: {M._book_name(own[0])} {own[1]} it", None, None
            if await M._deleted_decided(db, ids, peers=True):
                return "left: already decided on another book", None, None
        q = self.quote(sym)
        if q is None:
            try:
                t = await M.D.ticker(sym)
            except M.DeltaError as exc:
                return f"left: no quote ({exc})", None, None
            q = {"bid": t["bid"], "ask": t["ask"], "age_s": 0.0, "src": "rest"}
        px = q["ask"] if x["side"] > 0 else q["bid"]
        if abs(x["entry"] - px) > FAR * px:
            return f"left: its entry {x['entry']} is far from the market", None, q
        cache: dict = {("quote", sym): q}
        w = self.wallets.get(M._acc())
        if w is not None and time.monotonic() - w["read"] <= WALLET_S:
            cache["wallet"] = w
        elif not real:
            cache["wallet_down"] = True                      # shadow never writes a venue error on the desk
        a = M._acc()
        if a not in self.busy:
            self.busy[a] = await M._legacy_products(db)
        age = await (M._sf_age() if pick.src == M.GOLD_SF else M._desk_age(db))
        pnl = 0.0 if M._d().follow_all else await M._day_pnl(db, "live", None)
        if real and not st.get("fast_used"):                 # before the first order: a pass after a restart must know
            await M._set_state(db, fast_used=M._now())
        marks = {"at": M._now(), "first": True, "kind": x["kind"], "made_at": x["made_at"], "received_at": got,
                 "waited_s": round(waited, 3), "quote_age_s": q["age_s"], "quote_src": q["src"],
                 "sid": x["sid"] if x["bar_t"] else None, "bar_t": x["bar_t"]}
        call = _Call(self, real, marks, lane, a)
        paper = {"_id": tid, "src": pick.src, "acct": pick.acct, "mkt": pick.mkt, "side": x["side"], "entry": x["entry"],
                 "stop": x["stop"], "target": x["target"], "entry_t": x["entry_t"], "open": True, "setup": None}
        try:
            res = await M._enter(db, st, pick, paper, {sym: product}, self.busy[a], pnl, age, cache, door=call)
        except Exception:
            if call.sent_at is None:
                await self.forget(db, tid)
            raise
        if res == "shadow":
            res = "would send"
        return res, call, q

    @staticmethod
    async def forget(db, tid: str) -> None:
        """No order went out: unless its record was written, the signal is the copy's again."""
        lane = _LANE.get(M._d().key)
        if lane is not None and await M._tc(db).find_one({"_id": tid}, {"_id": 1}) is None:
            lane.drop(tid)

    async def after(self, call: _Call, x: dict, pick: M.Pick) -> float:
        """The order has been answered: the times and the patience with its paper row go on the trade."""
        db, tid = self.db(), call.base["_id"]
        self.moved(pick.product)
        t = await M._tc(db).find_one({"_id": tid}) or {}
        at = float(t.get("opened_at") or M._now())
        self.speed["answer"].append(at - x["made_at"])
        await M._set_trade(db, tid, **{"fast.sent_at": call.sent_at, "fast.answer_at": at,
                                       "fast.grace_s": await self.grace(db, pick, x)})
        return at

    @staticmethod
    async def grace(db, pick: M.Pick, x: dict) -> float:
        """How long the trade waits for its paper row before the desk's rule closes it: MISSING_GRACE_S, or twice what the
        strategy's last rows took (some books run only in the paper desk's full passes), at most GRACE_MAX_S."""
        if x["bar_t"] and x["entry_t"] - x["bar_t"] >= SLOW_BAR_S:
            return SLOW_GRACE_S
        late = []
        async for t in M._tc(db).find({"acct": pick.acct, "mkt": pick.mkt, "created_at": {"$gt": M._now() - 30 * 86400}},
                                      {"late_s": 1, "created_at": 1, "paper_entry_t": 1, "fast": 1}):
            f = t.get("fast")
            v = t.get("late_s") if not f else (f["paper_at"] - t["paper_entry_t"] if f.get("paper_at") else None)
            if v is not None:
                late.append((t["created_at"], float(v)))
        if not late:
            return NO_RECORD_GRACE_S.get(pick.product, float(M.MISSING_GRACE_S))
        usual = statistics.median(v for _at, v in sorted(late)[-15:])
        return round(min(GRACE_MAX_S, max(float(M.MISSING_GRACE_S), 2 * usual)), 1)

    # -- exits

    async def find(self, db, x: dict) -> dict | None:
        """The desk's trade an exit is for: by its id, by the row's own id, or a Factory one by strategy and candle."""
        lane = await _lane(db)
        ids = [x["id"], lane.alias.get(x["id"])]
        if x["bar_t"]:
            ids.append(lane.bars.get((x["key"], int(x["bar_t"]))))
        for i in dict.fromkeys(i for i in ids if i):
            t = await M._tc(db).find_one({"_id": i})
            if t is not None:
                return t
        row = await self.tab_row(x) if x["bar_t"] else None
        return await M._tc(db).find_one({"_id": M.SF_ID + str(row["position_id"])}) if row is not None else None

    @staticmethod
    def closable(t: dict | None, x: dict) -> bool:
        return (t is not None and t.get("status") == "open" and t.get("mode") == "live" and M._own(t)
                and (x["kind"] == "exit" or M._lane_first(t) is not None))     # "gone": only while no paper row says otherwise

    async def fired(self, db, sym: str) -> bool:
        """Has the account's safety stop closed everything on the product? Asked as the watcher asks before a close."""
        k = M._ak(sym)
        if sym not in M.APP_STOP_PRODUCTS or time.monotonic() - self.safe.get(k, -1e9) <= SAFETY_S:
            return False
        with M._use(M._lead(M._acc())):
            r = await M._safety(db, sym, maintain=False)
        if r == "ok":
            self.safe[k] = time.monotonic()
        return r == "fired"

    async def exit(self, desk: str, x: dict, got: float) -> str:
        db, real = self.db(), self.real(desk)
        t = await self.find(db, x)
        if not self.closable(t, x) or (x["kind"] == "gone" and await db.premium_trades.find_one({"_id": x["id"]}, {"_id": 1})):
            self.n[f"{desk} {x['kind']} nothing open"] += 1
            return "left: nothing open"
        tid, sym = t["_id"], t["product"]
        why = ("the fast lane took its signal back" if x["kind"] == "gone"
               else f"paper exit: {x['reason'] or 'closed'}, by the fast lane")
        more = {"trade": tid, "quote": self.quote(sym), "reason": why,
                "order": {"side": M._side(-int(t["side"])), "contracts": int(t.get("contracts") or 0)}}
        if not real:
            async with self.glance(sym):
                pass
            return await self.note(desk, x, got, "would send", **more)
        if await self.fired(db, sym):
            return await self.note(desk, x, got, "left: the safety stop has closed everything", **more)
        t0 = time.monotonic()
        async with self.together(sym):
            waited = time.monotonic() - t0
            t = await M._tc(db).find_one({"_id": tid})
            st = await M._state(db)
            product = self.product(st, sym)
            if not self.closable(t, x) or product is None or not self.real(desk):
                return await self.note(desk, x, got, "left: closed or switched off meanwhile", **more)
            sent = M._now()
            await M._set_trade(db, tid, fast_exit={"kind": x["kind"], "reason": x["reason"], "made_at": x["made_at"],
                                                   "received_at": got, "waited_s": round(waited, 3), "sent_at": sent})
            self.moved(sym)
            # its own orders as its record names them: the cancel itself says what became of each, one question less a leg
            legs = t.get("legs") or {}
            resting = {legs[k]: {"filled": 0, "state": "open"} for k in ("stop_id", "target_id") if legs.get(k)}
            done = await M._close_own(db, st, t, product, why, resting)
            self.moved(sym)
            at = M._now()
            await M._set_trade(db, tid, **{"fast_exit.answer_at": at})
        self.speed["answer"].append(at - x["made_at"])
        res = "closed" if done else "closing: every pass tries again"
        logger.info("[fast door %s] %s %s, %.2f s after the signal", desk, x["key"], res, at - x["made_at"])
        return await self.note(desk, x, got, res, sent_at=sent, answer_at=at, waited_s=round(waited, 3), **more)

    # -- the read model

    def status(self) -> dict:
        now = time.monotonic()

        def spread(xs) -> dict:
            v = sorted(xs)
            return {"n": len(v), "median_s": round(v[len(v) // 2], 3), "p95_s": round(v[int(len(v) * 0.95)], 3)} if v else {"n": 0}
        released = _key() is not None
        return {"desks": {k: {"fast": v, "acts_as": "shadow" if v == "on" and not released else v} for k, v in self.sets.items()},
                "released": released, "running": sorted(k for k, t in self.jobs.items() if not t.done()),
                "stream": dict(self.redis), "counts": dict(sorted(self.n.items())),
                "quotes": {s: {"bid": q[0], "ask": q[1], "age_s": round(now - q[2], 2)} for s, q in self.q.items()},
                "after_the_signal": {k: spread(v) for k, v in self.speed.items()}, "loop_lag_ms": self.lag_ms(),
                "last": list(self.last)[::-1]}


DOOR = Door()


async def run() -> None:
    await DOOR.run()


async def set_fast(desk: str, value, pin: str | None = None, confirm: str | None = None) -> dict:
    """One desk's setting: "off" and "shadow" at once (nothing is sent in either); "on" needs the release key on the server,
    the words REAL MONEY and the PIN where one is required, and takes signals from the desk's next pass."""
    value = str(value or "").strip().lower()
    if desk not in M.DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    if value not in SETTINGS:
        return {"ok": False, "why": "the fast lane's setting is off, shadow or on"}
    db = M._db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    with M._use(desk):
        if value == "on":
            if _key() is None:
                return {"ok": False, "why": "real orders by the fast lane are not released on this server: shadow only"}
            if str(confirm or "").strip().upper() != M.CONFIRM:
                return {"ok": False, "why": f"type {M.CONFIRM} to confirm real orders"}
            why = await M._check_pin(db, await M._state(db), pin)
            if why:
                return {"ok": False, "why": why}
        else:
            await M._state(db)                               # a desk never switched on has no state yet
        DOOR.gen += 1
        if value == "off":
            DOOR.sets[desk] = "off"                          # at once, before anything is written
        else:
            DOOR.arm()                                       # before the setting is: every pass from now on looks at the lane
        await M._set_state(db, fast=value, fast_at=M._now())
        DOOR.gen += 1
        DOOR.sets[desk] = value
    DOOR.wake.set()
    logger.warning("[fast door %s] set to %s", desk, value)
    return {"ok": True, "desk": desk, "fast": value}
