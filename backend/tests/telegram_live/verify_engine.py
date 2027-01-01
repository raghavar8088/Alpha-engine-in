"""Telegram Live Trading Indian Option (REAL MONEY): does it order what the channels say, and above all nothing else?

Run:  python backend/tests/telegram_live/verify_engine.py           everything (a few seconds)
      python backend/tests/telegram_live/verify_engine.py 1/3       the first of three parts, to run them side by side
      python backend/tests/telegram_live/verify_engine.py stop      the scenarios with this word in their name

No Mongo, no Angel, no Telegram, no waiting. Mongo is kept in memory, Angel One is a small exchange that writes down
every order, fills it at the offer or the bid, and keeps its own order, trade and position books; the channels are web
pages built like the real ones and read by the real reader; the contract list is a small one; the test moves the clock.
The exchange also marks what must never happen in any test: selling more than the account holds, a price off the step,
a wrong exchange, an order that was not written down first. Every scenario ends with a look at those marks.
"""

import asyncio
import functools
import html
import importlib.util
import json
import logging
import re
import sys
import traceback
import types
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (Path(__file__).resolve().parents[1] / "instrument_search", ROOT / "broker-clients", ROOT / "shared", ROOT / "backtesting-service", ROOT / "backend"):
    sys.path.insert(0, str(p))
sys.stdout.reconfigure(encoding="utf-8")
logging.disable(logging.CRITICAL)                 # the tests break things on purpose
IST, UTC = timezone(timedelta(hours=5, minutes=30)), timezone.utc


# ── Mongo in memory ───────────────────────────────────────────────────────────────────────────────────────────────


def bson(v):
    """what the real driver would keep and give back: times in UTC to the millisecond; anything it cannot store raises"""
    if isinstance(v, datetime):
        v = (v if v.tzinfo else v.replace(tzinfo=UTC)).astimezone(UTC)
        return v.replace(microsecond=v.microsecond // 1000 * 1000)
    if isinstance(v, dict):
        if any(not isinstance(k, str) for k in v):
            raise TypeError(f"Mongo: a key that is no text: {list(v)[:5]}")
        return {k: bson(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [bson(x) for x in v]
    if v is None or isinstance(v, (str, bool, int, float, bytes)):
        return v
    raise TypeError(f"Mongo cannot store a {type(v).__name__}")


def copy(v):
    """a copy of plain data (many times quicker than deepcopy)"""
    return {k: copy(x) for k, x in v.items()} if isinstance(v, dict) else [copy(x) for x in v] if isinstance(v, list) else v


def found(doc, path):
    """every value at a dotted path (a list is looked into, as Mongo does)"""
    cur = [doc]
    for part in path.split("."):
        nxt = []
        for c in cur:
            if isinstance(c, list):
                if part.isdigit() and int(part) < len(c):
                    nxt.append(c[int(part)])
                nxt += [x[part] for x in c if isinstance(x, dict) and part in x]
            elif isinstance(c, dict) and part in c:
                nxt.append(c[part])
        cur = nxt
    return cur


def _cmp(a, b, op):
    try:
        return {"$gt": a > b, "$gte": a >= b, "$lt": a < b, "$lte": a <= b}[op]
    except TypeError:
        return False


def fits(doc, query):
    for key, want in (query or {}).items():
        if key in ("$or", "$and", "$nor"):
            got = [fits(doc, q) for q in want]
            if not {"$or": any(got), "$and": all(got), "$nor": not any(got)}[key]:
                return False
            continue
        vals = found(doc, key)
        flat = vals + [x for v in vals if isinstance(v, list) for x in v]
        same = lambda w: any(v == w for v in flat) or w is None and not vals      # noqa: E731
        if isinstance(want, dict) and any(k.startswith("$") for k in want):
            for op, w in want.items():
                w = bson(w) if op != "$not" else w
                ok = (same(w) if op == "$eq" else not same(w) if op == "$ne" else any(same(x) for x in w) if op == "$in"
                      else not any(same(x) for x in w) if op == "$nin" else bool(vals) == bool(w) if op == "$exists"
                      else any(_cmp(v, w, op) for v in flat) if op in ("$gt", "$gte", "$lt", "$lte")
                      else any(isinstance(v, str) and re.search(w, v) for v in flat) if op == "$regex" else None)
                if ok is None:
                    raise NotImplementedError(f"the fake Mongo does not know {op}")
                if not ok:
                    return False
        elif not same(bson(want)):
            return False
    return True


def put(doc, path, val):
    *head, last = path.split(".")
    for part in head:
        doc = doc[int(part)] if isinstance(doc, list) else doc.setdefault(part, {})
    if "$" in last:
        raise NotImplementedError(f"the fake Mongo does not know the path {path}")
    if isinstance(doc, list):
        doc[int(last)] = val
    else:
        doc[last] = val


def change(doc, update, new=False):
    """does what `update` says; True when something is different afterwards"""
    other = False
    for op, fields in update.items():
        for k, v in fields.items():
            v = bson(v) if op != "$unset" else v
            was = found(doc, k)
            old = (was or [None])[0]
            if op == "$set" or op == "$setOnInsert" and new:
                put(doc, k, v)
            elif op == "$unset":
                doc.pop(k, None)
            elif op == "$inc":
                put(doc, k, (old or 0) + v)
            elif op in ("$push", "$addToSet"):
                add = v["$each"] if isinstance(v, dict) and "$each" in v else [v]
                put(doc, k, (old or []) + [x for x in add if op == "$push" or x not in (old or [])])
            elif op in ("$max", "$min"):
                put(doc, k, v if old is None else (max if op == "$max" else min)(old, v))
            elif op != "$setOnInsert":
                raise NotImplementedError(f"the fake Mongo does not know {op}")
            other = other or found(doc, k) != was
    return other


def only(doc, want):
    """a projection"""
    doc = copy(doc)
    if not want:
        return doc
    keep = [k for k, v in want.items() if v and k != "_id"]
    if not keep:
        return {k: v for k, v in doc.items() if want.get(k, 1)}
    out = {} if want.get("_id") in (0, False) else {"_id": doc["_id"]}
    for k in keep:
        top = k.split(".")[0]
        if top in doc:
            out[top] = doc[top]
    return out


class Cursor:
    def __init__(self, docs):
        self.d = docs

    def sort(self, key, way=1):
        for k, w in reversed(key if isinstance(key, list) else [(key, way)]):
            self.d.sort(key=lambda x: (lambda v: (v is not None, v))((found(x, k) or [None])[0]), reverse=w < 0)
        return self

    def limit(self, n):
        self.d = self.d[:n] if n else self.d
        return self

    def skip(self, n):
        self.d = self.d[n:]
        return self

    async def to_list(self, length=None):
        await asyncio.sleep(0)
        return self.d[:length] if length else self.d

    async def __aiter__(self):
        await asyncio.sleep(0)
        for d in self.d:
            yield d


class Coll:
    """one collection. Every call gives way once to other tasks, so that two ticks at the same moment really mix."""

    def __init__(self, name):
        self.name, self.docs = name, []

    def find(self, q=None, want=None, **_):
        return Cursor([only(d, want) for d in self.docs if fits(d, q)])

    async def find_one(self, q=None, want=None, sort=None, **_):
        await asyncio.sleep(0)
        c = self.find(q if isinstance(q, dict) or q is None else {"_id": q}, want)
        return next(iter((c.sort(sort) if sort else c).d), None)

    async def insert_one(self, doc):
        await asyncio.sleep(0)
        doc = bson(doc)
        doc.setdefault("_id", f"oid{len(self.docs)}-{self.name}")
        if any(d["_id"] == doc["_id"] for d in self.docs):
            from pymongo.errors import DuplicateKeyError
            raise DuplicateKeyError(f"{self.name}: {doc['_id']} twice")
        self.docs.append(doc)
        return types.SimpleNamespace(inserted_id=doc["_id"])

    async def insert_many(self, docs, **_):
        for d in docs:
            await self.insert_one(d)

    async def _update(self, q, update, upsert=False, many=False):
        await asyncio.sleep(0)
        if not all(k.startswith("$") for k in update):
            raise ValueError("Mongo: an update without $ operators")
        hits = [d for d in self.docs if fits(d, q)]
        changed, up = 0, None
        for d in hits if many else hits[:1]:
            changed += change(d, update)
        if not hits and upsert:
            doc = {k: bson(v) for k, v in q.items() if not k.startswith("$") and not (isinstance(v, dict) and any(x.startswith("$") for x in v))}
            change(doc, update, new=True)
            doc.setdefault("_id", f"oid{len(self.docs)}-{self.name}")
            self.docs.append(doc)
            up = doc["_id"]
        return types.SimpleNamespace(matched_count=len(hits if many else hits[:1]), modified_count=changed, upserted_id=up)

    async def update_one(self, q, update, upsert=False, **_):
        return await self._update(q, update, upsert)

    async def update_many(self, q, update, upsert=False, **_):
        return await self._update(q, update, upsert, many=True)

    async def find_one_and_update(self, q, update, projection=None, upsert=False, return_document=False, **_):
        await asyncio.sleep(0)
        old = next((copy(d) for d in self.docs if fits(d, q)), None)
        r = await self._update({"_id": old["_id"]} if old else q, update, upsert)
        if not return_document:
            return only(old, projection) if old else None
        return next((only(d, projection) for d in self.docs if d["_id"] == (old["_id"] if old else r.upserted_id)), None)

    async def replace_one(self, q, doc, upsert=False):
        await asyncio.sleep(0)
        for i, d in enumerate(self.docs):
            if fits(d, q):
                self.docs[i] = {"_id": d["_id"], **bson(doc)}
                return types.SimpleNamespace(matched_count=1, modified_count=1, upserted_id=None)
        if upsert:
            self.docs.append({**{k: v for k, v in q.items() if not isinstance(v, dict)}, **bson(doc)})
        return types.SimpleNamespace(matched_count=0, modified_count=0, upserted_id=q.get("_id") if upsert else None)

    async def delete_one(self, q):
        await asyncio.sleep(0)
        hit = next((d for d in self.docs if fits(d, q)), None)
        self.docs = [d for d in self.docs if d is not hit]

    async def delete_many(self, q):
        await asyncio.sleep(0)
        self.docs = [d for d in self.docs if not fits(d, q)]

    async def count_documents(self, q, **_):
        await asyncio.sleep(0)
        return sum(fits(d, q) for d in self.docs)

    async def distinct(self, key, q=None):
        await asyncio.sleep(0)
        return sorted({v for d in self.docs if fits(d, q) for v in found(d, key)})

    async def create_index(self, *a, **k):
        return "ok"

    async def create_indexes(self, *a, **k):
        return ["ok"]


class Db:
    def __init__(self):
        self.c = {}

    def __getitem__(self, name):
        return self.c.setdefault(name, Coll(name))

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]


DB = Db()
_ma = types.ModuleType("motor.motor_asyncio")
_ma.AsyncIOMotorClient = type("Client", (), {"__init__": lambda self, *a, **k: None, "__getitem__": lambda self, n: DB})
_ma.AsyncIOMotorCollection = Coll
_ma.AsyncIOMotorDatabase = Db
_motor = types.ModuleType("motor")
_motor.motor_asyncio = _ma
sys.modules.update({"motor": _motor, "motor.motor_asyncio": _ma})
from _stub_infra import stub_infra  # noqa: E402

stub_infra()
for name in ("redis", "redis.asyncio"):
    try:
        __import__(name)
    except ImportError:
        sys.modules[name] = types.ModuleType(name)

import app.services.desk_switches as switches  # noqa: E402
import app.services.telegram_live_engine as TL  # noqa: E402
from app.services.angel_client import AngelAPIError  # noqa: E402

# ── the small contract list (the functions of telegram_live_contracts) ────────────────────────────────────────────

MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
LIST = {"NIFTY": ("NFO", 65, 1801, ["2027-01-05", "2027-01-12", "2027-01-19", "2027-01-25", "2027-02-23"], range(24500, 26001, 50)),
        "BANKNIFTY": ("NFO", 30, 601, ["2027-01-25", "2027-02-23"], range(61000, 65001, 100)),
        "SENSEX": ("BFO", 25, 1000, ["2027-01-07", "2027-01-14", "2027-01-21", "2027-01-28"], range(80000, 85001, 100)),
        "INDIGO": ("NFO", 150, 4501, ["2027-01-25", "2027-02-23"], range(5000, 5701, 50))}
BOOK = {}
for _u, (_x, _lot, _fr, _ex, _ks) in LIST.items():
    for _e in _ex:
        _d = date.fromisoformat(_e)
        for _k in _ks:
            for _o in ("CE", "PE"):
                _s = (f"{_u}{_d:%d}{MON[_d.month - 1]}{_d:%y}{_k}{_o}" if _x == "NFO" else f"{_u}{_d:%y}{_d.month}{_d:%d}{_k}{_o}")
                BOOK[_s] = {"tradingsymbol": _s, "token": str((40000 if _x == "NFO" else 820000) + len(BOOK)), "exchange": _x, "underlying": _u,
                            "expiry": _e, "strike": float(_k), "option_type": _o, "lot_size": _lot, "tick_size": 0.05, "freeze_qty": _fr}


S82, S82b = "SENSEX2710782000CE", "SENSEX2711482000CE"
N252, N252b, N253 = "NIFTY05JAN2725200CE", "NIFTY12JAN2725200CE", "NIFTY05JAN2725300CE"
IND = "INDIGO25JAN275350PE"
BOOK[S82]["token"] = BOOK[N252]["token"]          # a code number can exist in both markets: here the two most used ones share it
CODES = {(c["exchange"], c["token"]): s for s, c in BOOK.items()}
NAMES = {(c["underlying"], c["expiry"], c["strike"], c["option_type"]): c for c in BOOK.values()}


def leg_fee(exchange, px, qty, sell):
    """Angel's charges for one executed order, worked out here on its own from the rate card"""
    t = px * qty
    ex, sebi = t * (0.000325 if exchange == "BFO" else 0.0003503), t * 0.000001
    return 20 + ex + sebi + (t * 0.0015 if sell else t * 0.00003) + 0.18 * (20 + ex + sebi)


class Contracts:
    ready = True

    async def refresh(self, force=False):
        return self.status()

    async def ensure(self):
        return self.ready

    def status(self):
        return {"ok": self.ready, "day": str(CLOCK["t"].date()) if self.ready else None, "loaded_at": TL._now().isoformat() if self.ready else None,
                "count": len(BOOK) if self.ready else 0, "error": None if self.ready else "the list could not be loaded"}

    def known(self, u):
        return self.ready and u in LIST

    def expiries(self, u):
        return list(LIST[u][3]) if self.known(u) else []

    def lookup(self, u, e, k, o):
        return dict(NAMES[u, e, float(k), o]) if self.ready and (u, e, float(k), o) in NAMES else None

    def candidates(self, call, today):
        u, k, o, x = call["underlying"], call["strike"], call["option_type"], call.get("expiry") or {}
        E = [e for e in self.expiries(u) if e >= today]
        if not E:
            return [], "the contract list is not loaded yet" if not self.ready else f"no options of {u} in Angel's list", False
        loose, pick = False, E[:2]
        if x:
            want = x.get("date") or max([e for e in E if e[:7] == x["month"]] or [x["month"] + "-28"])
            loose = want not in E
            pick = [want] if not loose else sorted(E, key=lambda e: abs((date.fromisoformat(e) - max(date.fromisoformat(want), date.fromisoformat(today))).days))[:1]
        out = [c for e in pick if (c := self.lookup(u, e, k, o))]
        return out, None if out else f"no such contract: {u} {k:g} {o}", loose

    def charges(self, exchange, buy_px, sells, qty, buy_orders=1):
        b = leg_fee(exchange, buy_px, qty, False) + (buy_orders - 1) * 23.6
        s = sum(leg_fee(exchange, px, q, True) for px, q in sells)
        return {"total": round(b + s, 2), "breakdown": {"buy": round(b, 2), "sell": round(s, 2)}}


# ── Angel One as a small exchange ─────────────────────────────────────────────────────────────────────────────────


class Crash(BaseException):
    """the server goes down in the middle of an order"""


BAD = []      # what must never happen, over the whole scenario


class Angel:
    """mode of the next order (`next` first, then `mode`): complete | open | one (one lot) | rms_reject | refuse | lost (filled, no reply) |
    lost_open (not filled, no reply) | unreached | crash (before Angel has it) | crash_after (Angel has it and fills it)"""

    def __init__(self):
        self.quotes, self.cash, self.mode, self.next, self.down = {}, 100_000.0, "complete", [], set()
        self.posts, self.orders, self.trades, self.moves, self.bad, self.reads = [], [], [], [], BAD, Counter()
        self.lag = self.order_lag = 0             # seconds its position book and its order book run late
        self.echo_tag, self.segments = True, ["nse_cm", "nse_fo", "bse_cm", "bse_fo"]
        self.one_a_second, self.read_at = False, CLOCK["t"]      # its position book answers once a second

    def configured(self):
        return True

    async def _read(self, what):
        self.reads[what] += 1
        await asyncio.sleep(0)
        if what in self.down:
            raise AngelAPIError(f"Angel returned non-JSON (502) for the {what}")
        if what == "positions" and self.one_a_second:
            last, self.read_at = self.read_at, CLOCK["t"]
            if last and (CLOCK["t"] - last).total_seconds() < 1:
                raise AngelAPIError("Angel returned non-JSON (403)")

    async def funds(self):
        await self._read("funds")
        return {"availablecash": str(self.cash), "net": str(self.cash), "utiliseddebits": "0", "m2mrealized": "0", "m2munrealized": "0"}

    async def profile(self):
        await self._read("profile")
        return {"clientcode": "X1", "exchanges": self.segments}

    async def full_quote(self, req):
        await self._read("quotes")
        out = {}
        for x, toks in req.items():
            for t in toks:
                s = CODES.get((x, str(t)))
                if not s:
                    self.bad.append(f"asked {x} for the price of the code {t}: not its contract")
                elif s in self.quotes:
                    out[str(t)] = dict(self.quotes[s])
        return out

    async def order_book(self):
        await self._read("orders")
        return [{k: v for k, v in o.items() if k != "at"} for o in self.orders if o["at"] <= CLOCK["t"] - timedelta(seconds=self.order_lag)]

    async def trade_book(self):
        await self._read("trades")
        return copy(self.trades)

    def net(self, late=0):
        """what the account holds of each contract; `late`: as it was so many seconds ago"""
        out = {}
        for t, s, q in self.moves:
            if t <= CLOCK["t"] - timedelta(seconds=late):
                out[s] = out.get(s, 0) + q
        return out

    async def broker_positions(self):
        await self._read("positions")
        return [{"tradingsymbol": s, "symboltoken": BOOK[s]["token"], "producttype": "INTRADAY", "exchange": BOOK[s]["exchange"], "netqty": str(q)}
                for s, q in self.net(self.lag).items()]

    def fill(self, row, qty):
        """at the offer or the bid, when the limit allows it; else the order stays open"""
        q = self.quotes.get(row["tradingsymbol"], {})
        buy, limit = row["transactiontype"] == "BUY", float(row["price"])
        px = q.get("ask" if buy else "bid") or q.get("ltp")
        if px is None or (px > limit if buy else px < limit):
            return
        was, done = int(row["filledshares"]), int(row["filledshares"]) + qty
        row.update(averageprice=round((float(row["averageprice"]) * was + px * qty) / done, 2), filledshares=str(done),
                   status="complete" if done == int(row["quantity"]) else "open")
        row["orderstatus"] = row["status"]
        self.moves.append((CLOCK["t"], row["tradingsymbol"], qty if buy else -qty))
        self.trades.append({"orderid": row["orderid"], "tradingsymbol": row["tradingsymbol"], "exchange": row["exchange"], "transactiontype": row["transactiontype"],
                            "fillsize": str(qty), "fillprice": str(px), "producttype": "INTRADAY", "filltime": CLOCK["t"].strftime("%H:%M:%S")})
        if self.net().get(row["tradingsymbol"], 0) < 0:
            self.bad.append(f"sold more {row['tradingsymbol']} than the account holds")

    def examine(self, p):
        """what an order must always be"""
        c = BOOK.get(p.get("tradingsymbol"))
        say = lambda ok, what: ok or self.bad.append(f"{what}: {p}")      # noqa: E731
        say(c is not None, "no such contract")
        if not c:
            return
        px, qty, buy = float(p["price"]), int(p["quantity"]), p["transactiontype"] == "BUY"
        say(p["symboltoken"] == c["token"] and p["exchange"] == c["exchange"], "wrong code or exchange")
        say((p["variety"], p["ordertype"], p["producttype"], p["duration"]) == ("NORMAL", "LIMIT", "INTRADAY", "DAY"), "not a LIMIT INTRADAY DAY order")
        say(re.fullmatch(r"\d+\.\d\d", p["price"]) and px > 0 and abs(px / 0.05 - round(px / 0.05)) < 1e-6, "price off the step")
        say(qty > 0 and qty % c["lot_size"] == 0 and qty <= c["freeze_qty"], "wrong quantity")
        say(str(p.get("ordertag", "")).startswith("TL") and len(p["ordertag"]) <= 20, "no TL tag")
        hm = CLOCK["t"].strftime("%H:%M")
        say("09:15" <= hm < ("15:00" if buy else "15:18"), "an order at the wrong time")
        if buy:
            row = next((d for d in DB["telegram_live_calls"].docs if d.get("status") == "ordered" and c["tradingsymbol"] in json.dumps(d, default=str)), None)
            say(row is not None, "a purchase before its call was written down as ordered")
        else:
            out = sum(int(o["quantity"]) - int(o["filledshares"]) for o in self.orders
                      if o["tradingsymbol"] == c["tradingsymbol"] and o["transactiontype"] == "SELL" and o["status"] == "open")
            say(qty <= self.net().get(c["tradingsymbol"], 0) - out, "an order to sell more than the account holds")

    async def _post(self, path, p):
        self.posts.append((path, dict(p)))
        await asyncio.sleep(0)
        if path.endswith("cancelOrder"):
            o = next((o for o in self.orders if o["orderid"] == p["orderid"] and o["status"] == "open"), None)
            if not o or "cancel" in self.down:
                raise AngelAPIError("Angel error: the order is not open")
            o.update(status="cancelled", orderstatus="cancelled")
            return {"status": True, "data": {"orderid": p["orderid"]}}
        assert path.endswith("placeOrder"), path
        self.examine(p)
        mode = self.next.pop(0) if self.next else self.mode
        if mode == "crash":
            raise Crash()
        if mode == "refuse":
            raise AngelAPIError("Angel error: Invalid symboltoken")
        if mode == "unreached":
            raise TimeoutError("connect timed out")
        row = {"orderid": f"A{len(self.orders) + 1}", "ordertag": p["ordertag"] if self.echo_tag else "", "averageprice": 0, "filledshares": "0", "status": "open",
               "orderstatus": "open", "text": "", "at": CLOCK["t"], **{k: p[k] for k in ("tradingsymbol", "symboltoken", "exchange", "transactiontype", "quantity", "producttype")},
               "price": float(p["price"])}
        self.orders.append(row)
        qty, lot = int(p["quantity"]), BOOK[p["tradingsymbol"]]["lot_size"]
        if mode in ("complete", "lost", "crash_after"):
            self.fill(row, qty)
        elif mode == "one":
            self.fill(row, lot)
        elif mode == "rms_reject":
            row.update(status="rejected", orderstatus="rejected", text="RMS: margin exceeds")
        if mode == "crash_after":
            raise Crash()
        if mode.startswith("lost"):
            raise TimeoutError("read timed out")
        return {"status": True, "data": {"orderid": row["orderid"]}}

    def by_hand(self, s, qty, side, px):
        """the owner trades in the Angel app"""
        self.moves.append((CLOCK["t"], s, qty if side == "BUY" else -qty))
        self.trades.append({"orderid": f"HAND{len(self.trades)}", "tradingsymbol": s, "exchange": BOOK[s]["exchange"], "transactiontype": side,
                            "fillsize": str(qty), "fillprice": str(px), "producttype": "INTRADAY", "filltime": CLOCK["t"].strftime("%H:%M:%S")})


# ── the channels' pages ───────────────────────────────────────────────────────────────────────────────────────────

SML, SMOC, EXPERT, HDFC = "MARKET_STOCK_OPTION", "SMOC_Trading", "Buls7", "OfficialHDFCSKY"


def as_html(text):
    t = html.escape(text, quote=False).replace("\xa0", "&nbsp;")
    t = re.sub("([\U0001F000-\U0001FAFF\u2600-\u27BF]\uFE0F?)", r"""<i class="emoji" style="background-image:url('//telegram.org/img/emoji/40/X.png')"><b>\1</b></i>""", t)
    return t.replace("\n", "<br/>")


class Telegram:
    def __init__(self):
        self.posts = {c: [] for c in (SML, SMOC, EXPERT, HDFC)}
        self.down, self.looks, self.stale, self.old_down, self.done = {}, Counter(), {}, 0, {}

    def page(self, ch, before=None):
        L = [p for p in self.posts[ch] if not before or p["id"] < before][-20:]
        key = (ch, *((p["id"], p["text"], p["edited"]) for p in L))
        if key not in self.done:
            self.done[key] = self.draw(ch, L)
        return self.done[key]

    def draw(self, ch, L):
        out = []
        for p in L:
            old = next((q for q in self.posts[ch] if q["id"] == p["re"]), None)
            re_ = (f'<a class="tgme_widget_message_reply user-color-default" href="https://t.me/{ch}/{p["re"]}" ">\n<div class="tgme_widget_message_author accent_color">\n'
                   f'  <span class="tgme_widget_message_author_name" dir="auto">{ch}</span>\n</div>\n<div class="tgme_widget_message_text js-message_reply_text" dir="auto">'
                   f'{as_html((old or {"text": ""})["text"][:120].replace(chr(10), "  "))}</div>\n</a>') if p["re"] else ""
            out.append(f'<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message text_not_supported_wrap '
                       f'{"service_message " if p["service"] else ""}js-widget_message" data-post="{ch}/{p["id"]}" data-view="x">\n  <div class="tgme_widget_message_bubble">\n'
                       f'<div class="tgme_widget_message_author accent_color"><a class="tgme_widget_message_owner_name" href="https://t.me/{ch}"><span dir="auto">{ch}</span></a></div>\n{re_}\n'
                       + (f'<div class="tgme_widget_message_text js-message_text" dir="auto">{as_html(p["text"])}</div>\n' if p["text"] else "")
                       + f'<div class="tgme_widget_message_footer compact js-message_footer">\n  <div class="tgme_widget_message_info short js-message_info">\n    <span class="tgme_widget_message_views">57</span>'
                       f'<span class="copyonly"> views</span><span class="tgme_widget_message_meta">{"edited &nbsp;" if p["edited"] else ""}<a class="tgme_widget_message_date" href="https://t.me/{ch}/{p["id"]}">'
                       f'<time datetime="{p["t"].astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")}" class="time">04:02</time></a></span>\n  </div>\n</div>\n  </div>\n\n</div></div>')
        return ('<!DOCTYPE html><html><body class="widget_frame_base tgme_webpreview"><main class="tgme_main"><section class="tgme_channel_history js-message_history">'
                + "".join(out) + "</section></main></body></html>")

    async def fetch(self, ch, before=None):
        self.looks[ch] += 1
        await asyncio.sleep(0)
        if isinstance(self.down.get(ch), BaseException):
            raise self.down[ch]
        if before and self.old_down:
            self.old_down -= 1
            raise TimeoutError("timed out")
        if not before and self.stale.get(ch):
            return self.stale.pop(ch)
        return self.down.get(ch) or self.page(ch, before)


def say(ch, text, re=None, ago=5, service=False):
    """a new post of the channel, written `ago` seconds before now; gives its number"""
    L = TG.posts[ch]
    L.append({"id": (L[-1]["id"] if L else 1000) + 1, "t": CLOCK["t"] - timedelta(seconds=ago), "text": text, "re": re, "edited": False, "service": service})
    return L[-1]["id"]


def edit(ch, n, text):
    next(p for p in TG.posts[ch] if p["id"] == n).update(text=text, edited=True)


def sml(strike=82000, opt="CE", above="ABOVE 470", targets="500/550/600+++", name="SENSEX", sl=""):
    return f"BUY {name}\xa0 {strike} {opt}. {above}\nTARGET-{targets}" + (f"\nSL-{sl}" if sl else "")


def smoc(strike=25200, opt="CE", good="GOOD ABOVE @215", sl="FOR SL JOIN #VIP", targets="230/250++", expiry="5TH JANUARY EXPIRY"):
    return f"✳️ BUY NIFTY {strike} {opt}✳️\n\n🟢 {good}\n\n🟤 {sl}\n\n🟣FOR TARGET'S :- {targets}\n\n{expiry} ✅"


def expert(name="INDIGO 5350 PE", above=142, sl=120, t1=163, t2=185):
    return f"📊 Stock Alert –\xa0 {name}\n\n🔹 Entry Above : {above}\n🔹 Stoploss : ₹ {sl}\n🔹 Targets : ₹{t1}\xa0/ ₹{t2}+🎯"


def hdfc(strike=25300, cp="CALL", at=87.8, target=170, sl=40, name="NIFTY", day="05 Jan 2027", word="Buy"):
    return (f"INTRADAY SPECIAL!\n\n{word} {name} • {day} • {strike} • {cp} at ₹{at} \n\n• Target: ₹{target}  • Potential Returns: Upto 93.62% • Stoploss: ₹{sl} \n\n"
            "Trade Now: https://hdfcsky.onelink.me/M0Vy/abcd\n\nHDFC securities Ltd. | INZ000186937\n\nDisclaimer: https://hdfcsky.com/disclaimer")


def hdfc_book(strike=25300, cp="CALL", at=121.6, name="NIFTY", day="05 Jan 2027", word="Buy", on="04-01-2027", was=87.8):
    return (f"F&O Update: Book Profit\n\nBook Profit in {name} • {day} • {strike} • {cp} at ₹{at}\nYielding a return of 38.47%\n\n{word} Call Issued on {on} at ₹{was}\n \n"
            "Disclaimer: http://hdfcsky.com/disclaimer\n\nTake Action: https://hdfcsky.onelink.me/M0Vy/abcd")


# ── the clock, one scenario, and short words for what the tests ask ───────────────────────────────────────────────

CLOCK, DAY = {"t": None}, "2027-01-04"
LOOP = asyncio.new_event_loop()
run = LOOP.run_until_complete
ANGEL, TG, LISTS = Angel(), Telegram(), Contracts()
FAILS, NOTES, COUNT, NOW = [], [], Counter(), {"name": ""}
IDLE = json.loads(json.dumps({"session": TL.SESSION}))


def check(label, ok, detail=""):
    COUNT["all"] += 1
    if not ok:
        FAILS.append(f"{NOW['name']}: {label}")
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)[:600]) if detail != '' and not ok else ''}")


def note(text):
    NOTES.append(f"{NOW['name']}: {text}")
    print(f"  note  {text}")


def clock(hm, day=DAY, sec=0):
    CLOCK["t"] = datetime.fromisoformat(f"{day}T{hm}:{sec:02d}+05:30")


read_page = functools.lru_cache(maxsize=500)(TL.reader.parse_page)      # the real reader, once per different page
TL.reader.parse_page = lambda page: [dict(p) for p in read_page(page)]


def wire(engine=TL):
    engine._ist = lambda: CLOCK["t"]
    engine._now = lambda: CLOCK["t"].astimezone(UTC)
    engine._mono = lambda: CLOCK["t"].timestamp()
    engine.angel_client, engine.contracts, engine.fetch_page = ANGEL, LISTS, TG.fetch


def restart():
    """a new process: the module's memory is gone, database, Angel and Telegram are as they were"""
    importlib.reload(TL)
    wire()


def start(*channels, lots=1, follow=True, hm="10:00", day=DAY):
    """an empty desk; the channels named are switched on one minute before `hm`"""
    global ANGEL, TG
    ANGEL, TG = Angel(), Telegram()
    for c in DB.c.values():
        c.docs.clear()
    switches._invalidate()
    LISTS.ready = True
    clock(hm, day)
    CLOCK["t"] -= timedelta(seconds=60)
    restart()
    for ch in (SML, SMOC, EXPERT, HDFC):
        say(ch, "Good morning. Wait for the levels", ago=3600)
    price(S82, 400), price(S82b, 800), price(N252, 180), price(N252b, 330), price(N253, 80), price("NIFTY12JAN2725300CE", 260), price(IND, 100), price("INDIGO23FEB275350PE", 210)
    run(TL.read_channels(force=True))
    for ch in channels:
        run(TL.set_channel(ch, on=True, lots=lots, follow_exits=follow))
    clock(hm, day)


def price(s, ltp, bid=None, ask=None):
    """the live price; without more words the bid and the offer stand 0.50 around it"""
    ANGEL.quotes[s] = {"ltp": ltp, "bid": round(ltp - 0.5, 2) if bid is None else bid, "ask": round(ltp + 0.5, 2) if ask is None else ask}


def go(n=2, sec=3, **kw):
    """`n` times: some seconds pass, the channels are read, the desk works once"""
    out = None
    for _ in range(n):
        CLOCK["t"] += timedelta(seconds=sec)
        run(TL.read_channels(force=True))
        out = run(TL.tick(**kw))
    return out


def orders(side=None, s=None):
    return [p for path, p in ANGEL.posts if path.endswith("placeOrder") and side in (None, p["transactiontype"]) and s in (None, p["tradingsymbol"])]


buys, sells = lambda s=None: orders("BUY", s), lambda s=None: orders("SELL", s)
cancels = lambda: [p for path, p in ANGEL.posts if path.endswith("cancelOrder")]      # noqa: E731
qty = lambda L: [int(p["quantity"]) for p in L]      # noqa: E731
limit = lambda p: float(p["price"])      # noqa: E731
rows = lambda status=None: run(TL.positions(status))      # noqa: E731


def pos(**want):
    return next((p for p in rows() if all(p.get(k) == v for k, v in want.items())), {})


def call(ch, n):
    return next((c for c in run(TL.calls(ch, 100)) if c.get("post_id") == n), {})


def near(a, b, by=0.011):
    return a is not None and abs(a - b) <= by


def bought(ch=SML, text=None, s=S82, at=472, lots=1, **kw):
    """a channel's call, bought and filled: the start of every exit test; gives the post's number"""
    start(ch, lots=lots, **kw)
    n = say(ch, text or sml())
    price(s, at)
    go(3)
    if pos(channel=ch).get("status") != "OPEN":
        raise AssertionError(f"the purchase did not work: call {call(ch, n)}, position {pos(channel=ch)}, orders {orders()}")
    return n


def live(seconds, *plan):
    """the desk's own loop for some seconds. Nothing waits: the event loop jumps to its next timer and the test's clock goes with it.
    plan: (after how many seconds, what happens then)"""
    sel, t = LOOP._selector, [LOOP.time()]
    look = sel.select

    def select(timeout):
        if timeout is None:
            raise RuntimeError("the loop waits for something that never comes")
        t[0] += timeout
        CLOCK["t"] += timedelta(seconds=timeout)
        return look(0)

    async def later(s, f):
        await asyncio.sleep(s)
        f()

    async def both():
        jobs = [asyncio.ensure_future(later(*x)) for x in plan]
        try:
            await asyncio.wait_for(TL.loop(), seconds)
        except asyncio.TimeoutError:
            pass
        await asyncio.gather(*jobs)

    LOOP.time, sel.select = lambda: t[0], select
    try:
        run(both())
    finally:
        del LOOP.time, sel.select


def books():
    """after every scenario: do the desk's books add up, and do they agree with Angel's?"""
    bad, held, busy = [], Counter(), {t["tradingsymbol"] for t in ANGEL.trades if t["orderid"].startswith("HAND")}
    tags = [p["ordertag"] for p in orders()]
    if len(tags) != len(set(tags)):
        bad.append("one tag for two orders")
    for p in DB["telegram_live_positions"].docs:
        s, fills = p["contract"]["tradingsymbol"], p["exit_fills"]
        sold, ok = sum(f["qty"] for f in fills), True
        if p["status"] == "CLOSED":
            gross = sum((f["price"] - p["entry_price"]) * f["qty"] for f in fills)
            ok = (sold == p["qty"] and p["qty_open"] == 0 and abs(gross - p["gross_pnl"]) <= 0.006 * p["qty"] and near(p["gross_pnl"] - p["fees"], p["realized_pnl"])
                  and p["fees"] > 0 and p["exit_reason"] in ("target", "stop", "channel_exit", "manual", "square_off", "broker_squared_off"))
        elif p["status"] == "OPEN":
            ok = 0 < p["qty_open"] == p["qty"] - sold and sum(x["qty"] for x in p["parts"]) == p["qty"] and sum(x["sold_qty"] for x in p["parts"]) == sold
            held[s] += p["qty_open"]
        else:
            ok = not sold and not p["qty_open"]
        if p["status"] == "PENDING" or p["exit_working"]:
            busy.add(s)
        if not ok:
            bad.append({k: p.get(k) for k in ("status", "qty", "qty_open", "parts", "exit_fills", "entry_price", "gross_pnl", "fees", "realized_pnl", "exit_reason")})
    bad += [f"{s}: Angel holds {q}, the desk {held[s]}" for s, q in ANGEL.net().items() if s not in busy and q != held[s]]
    return bad


ALL = []


def scenario(name):
    def add(f):
        ALL.append((name, f))
        return f
    return add


# ══ 1. the channels and their switches ════════════════════════════════════════════════════════════════════════════


@scenario("The four channels, their switches and lots")
def _():
    start()
    keys = [c.key for c in TL.CHANNELS]
    check("the four channels of the owner, nothing else", sorted(keys) == sorted([SML, SMOC, EXPERT, HDFC]), keys)
    ch = {c["channel"]: c for c in run(TL.summary())["channels"]}
    check("every channel starts OFF, at 1 lot, follows the channel's exits", all(c["on"] is False and c["lots"] == 1 and c["follow_exits"] is True for c in ch.values()), ch)
    r = run(TL.set_channel(SML, lots=3))
    check("lots are kept; the switch stays OFF", r["lots"] == 3 and r["on"] is False, r)
    r = run(TL.set_channel(SML, on=True))
    since = r["on_since"]
    check("switched on: the time is written down", r["on"] is True and since, r)
    CLOCK["t"] += timedelta(seconds=60)
    r = run(TL.set_channel(SML, lots=2, follow_exits=False))
    check("new lots or a new exit setting do not touch the switch or its time", r["on"] is True and r["on_since"] == since and r["lots"] == 2 and r["follow_exits"] is False, r)
    restart()
    c = next(c for c in run(TL.summary())["channels"] if c["channel"] == SML)
    check("the settings are there after a restart", (c["on"], c["lots"], c["follow_exits"]) == (True, 2, False), c)
    for bad in (0, 21, 2.5, -1):
        try:
            run(TL.set_channel(SML, lots=bad))
            check(f"{bad} lots refused", False)
        except TL.TelegramLiveError:
            check(f"{bad} lots refused", True)
    try:
        run(TL.set_channel("SomebodyElse", on=True))
        check("an unknown channel is refused", False)
    except TL.TelegramLiveError:
        check("an unknown channel is refused", True)


@scenario("A channel that is OFF")
def _():
    start()
    n = say(SML, sml())
    price(S82, 472)
    go(3)
    c = call(SML, n)
    check("the call is shown as read, status off", c.get("status") == "off" and c.get("entry") == [470.0] and c.get("targets") == [500.0, 550.0, 600.0], c)
    check("no order", orders() == [])
    run(TL.set_channel(SML, on=True))
    go(5)
    check("switched on later: this call is never traded", orders() == [] and call(SML, n).get("status") in ("off", "old"), call(SML, n))
    n2 = say(SML, sml(82100, above="ABOVE 400", targets="430/460/500++"))
    price("SENSEX2710782100CE", 402)
    go(3)
    check("the next call is traded", len(buys()) == 1 and call(SML, n2).get("status") == "ordered", (buys(), call(SML, n2)))


@scenario("A call from before the switch-on, first seen after it")
def _():
    start()
    n = say(SML, sml(), ago=30)
    price(S82, 472)
    run(TL.set_channel(SML, on=True))
    go(4)
    check("no order", orders() == [])
    check("it is shown as not taken", call(SML, n).get("status") in ("off", "old", "refused", "missed"), call(SML, n))


@scenario("Switched OFF while a call waits for its price")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    check("the call waits", call(SML, n).get("status") == "waiting" and orders() == [], call(SML, n))
    run(TL.set_channel(SML, on=False))
    price(S82, 472)
    go(3)
    check("the price comes: no order, the channel is OFF", orders() == [], orders())
    run(TL.set_channel(SML, on=True))
    go(3)
    check("switched on again: the old call is still not traded", orders() == [], orders())


@scenario("Lots changed while a call waits")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 460)
    go(2)
    run(TL.set_channel(SML, lots=2))
    price(S82, 472)
    go(3)
    check("bought once, with the lots set now", qty(buys()) == [50], qty(buys()))


# ══ 2. one call, one order ════════════════════════════════════════════════════════════════════════════════════════


@scenario("The plain way: bought at the call's price, sold at target 1")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    go(1)
    o = (buys() or [{}])[0]
    check("one order: 1 lot of 25, SENSEX on BFO, the nearest expiry", len(orders()) == 1 and (o.get("tradingsymbol"), o.get("exchange"), o.get("quantity")) == (S82, "BFO", "25"), orders())
    check("limit 2% above the offer of 472.50: 481.95", o.get("price") == "481.95", o.get("price"))
    go(2)
    p = pos()
    check("filled at 472.50: open", p.get("status") == "OPEN" and p.get("entry_price") == 472.5 and p.get("qty_open") == 25, p)
    check("its plan: 1 lot at target 1", [(x["target"], x["lots"], x["qty"]) for x in p.get("parts", []) if x["lots"]] == [(500.0, 1, 25)], p.get("parts"))
    check("the call gives no stop loss: 30% under the buying price, 330.75", (p.get("stop"), p.get("stop_source")) == (330.75, "desk"), (p.get("stop"), p.get("stop_source")))
    price(S82, 499.9)
    go(3)
    check("just under the target: nothing is sold", sells() == [])
    price(S82, 490)
    go(1)
    p = pos()
    check("the open gain is shown: 17.50 x 25 = Rs 437.50", near(p.get("unrealized_pnl"), 437.5) and p.get("ltp") == 490, (p.get("unrealized_pnl"), p.get("ltp")))
    price(S82, 501)
    go(3)
    s, p = sells(), pos()
    check("at the target: one sale of 25, limit 3% under the bid of 500.50: 485.45", len(s) == 1 and s[0]["quantity"] == "25" and s[0]["price"] == "485.45" and s[0]["exchange"] == "BFO", s)
    check("closed at 500.50, reason target", (p.get("status"), p.get("exit_price"), p.get("exit_reason"), p.get("qty_open")) == ("CLOSED", 500.5, "target", 0), p)
    check("gross 28 x 25 = Rs 700.00", near(p.get("gross_pnl"), 700.0), p.get("gross_pnl"))
    check("charges at BSE's rate Rs 75.68 (28.50 to buy, 47.18 to sell)", near(p.get("fees"), 75.68, 0.03), p.get("fees"))
    check("net Rs 624.32", near(p.get("realized_pnl"), 624.32, 0.03), p.get("realized_pnl"))
    go(5)
    check("nothing more is ever sent", len(orders()) == 2 and cancels() == [], ANGEL.posts)
    check("the call says ordered and points to its position", call(SML, n).get("status") == "ordered" and call(SML, n).get("position_id") == p.get("id"), call(SML, n))
    s = run(TL.summary())
    c = next(c for c in s["channels"] if c["channel"] == SML)
    check("the channel's record: 1 trade, 1 won, net Rs 624.32, money used Rs 11,812.50, +5.29%", (c["real"]["trades"], c["real"]["wins"]) == (1, 1) and near(c["real"]["net_pnl"], 624.32, 0.03)
          and near(c["real"]["capital"], 11812.5) and near(c["real"]["return_pct"], 5.29, 0.02) and near(c["real"]["today_net"], 624.32, 0.03) and c["real"]["today_trades"] == 1, c["real"])
    check("the totals are the same", (s["totals"]["trades"], s["totals"]["wins"], s["totals"]["open"], s["totals"]["on"]) == (1, 1, 0, 1) and near(s["totals"]["net_pnl"], 624.32, 0.03), s["totals"])
    d = run(TL.daily())
    check("the day's line is the same", len(d) == 1 and d[0]["date"] == DAY and d[0]["trades"] == 1 and near(d[0]["net_pnl"], 624.32, 0.03) and near(d[0]["by_channel"].get(SML), 624.32, 0.03), d)


@scenario("The same page read a hundred times")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    go(100, sec=4)
    check("one order only", len(orders()) == 1, len(orders()))
    check("one call, one position", len(DB["telegram_live_calls"].docs) == 1 and len(rows()) == 1, (DB["telegram_live_calls"].docs, len(rows())))


@scenario("Several passes at the same moment")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    CLOCK["t"] += timedelta(seconds=3)

    async def rush():
        return await asyncio.gather(*[f for _ in range(4) for f in (TL.read_channels(force=True), TL.tick(), TL.tick())], return_exceptions=True)

    bad = [r for r in run(rush()) if isinstance(r, Exception)]
    run(rush())
    check("nothing breaks", bad == [], bad)
    check("one purchase only", len(buys()) == 1, len(buys()))
    go(2)
    price(S82, 501)
    p = pos()

    async def rush_out():
        return await asyncio.gather(TL.tick(), TL.request_close(p["id"]), TL.tick(), TL.close_all(switch_off=False), TL.tick(), return_exceptions=True)

    run(rush_out())
    go(2)
    check("one sale only, also when Close is pressed at the same moment", len(sells()) == 1 and pos().get("status") == "CLOSED", (sells(), pos().get("status")))


@scenario("Two servers on the same database at the same moment")
def _():
    spec = importlib.util.spec_from_file_location("second_server", TL.__file__)
    two = sys.modules["second_server"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(two)
    start(SML)
    wire(two)

    async def together(*jobs):
        return await asyncio.gather(*jobs)

    say(SML, sml())
    price(S82, 472)
    CLOCK["t"] += timedelta(seconds=3)
    run(together(TL.read_channels(force=True), two.read_channels(force=True)))
    run(together(TL.tick(), two.tick(), TL.tick(), two.tick()))
    check("one purchase only", len(buys()) == 1 and len(rows()) == 1, (len(buys()), len(rows())))
    go(2)
    price(S82, 501)
    CLOCK["t"] += timedelta(seconds=3)
    run(together(TL.tick(), two.tick()))
    check("one sale only", len(sells()) == 1, sells())
    run(together(TL.tick(), two.tick(), two.tick()))
    check("and still one after the next looks", len(sells()) == 1 and pos()["status"] == "CLOSED", (sells(), pos()["status"]))


@scenario("Switched OFF in the middle of a pass")
def _():
    late, sent = [], 0
    for k in range(40):
        start(SML)
        say(SML, sml())
        price(S82, 460)
        go(1)
        price(S82, 472)
        CLOCK["t"] += timedelta(seconds=3)

        async def off():
            for _ in range(k):
                await asyncio.sleep(0)
            await TL.set_channel(SML, on=False)
            return len(orders())

        async def both():
            return (await asyncio.gather(off(), TL.tick()))[0]

        before = run(both())
        go(2)
        sent += before
        if len(orders()) != before:
            late.append(k)
    check("pressed at 40 different moments of the pass: no order goes out after OFF has answered", late == [] and 0 < sent < 40, (late, sent))


@scenario("A restart: after the order, and in the middle of it")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    go(1)
    restart()
    go(5)
    check("restarted right after the order: it is found again, never sent twice", len(orders()) == 1 and pos().get("status") == "OPEN", (len(orders()), pos().get("status")))
    price(S82, 501)
    restart()
    go(3)
    check("and it is sold at the target after another restart", len(sells()) == 1 and pos().get("status") == "CLOSED", pos().get("status"))
    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    ANGEL.next = ["crash"]
    try:
        go(1)
        check("the test's crash happened", False, orders())
    except Crash:
        check("the test's crash happened", True)
    restart()
    go(50, sec=4)
    check("the server died while sending: the call is never ordered again", len(orders()) == 1, len(orders()))
    check("and it does not stand there as waiting", call(SML, n).get("status") != "waiting", call(SML, n))
    start(SML)
    say(SML, sml())
    for p, what, want in ((472, "purchase", (1, 0, "OPEN")), (501, "sale", (1, 1, "CLOSED"))):
        price(S82, p)
        ANGEL.next = ["crash_after"]
        try:
            go(1)
        except Crash:
            pass
        restart()
        go(3)
        check(f"Angel had filled the {what} when the server died: found by its tag, not sent again", (len(buys()), len(sells()), pos().get("status")) == want, (len(buys()), len(sells()), pos()))


@scenario("A restart while the call waits")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 460)
    go(2)
    restart()
    go(1)
    check("still no order below the price", orders() == [])
    price(S82, 471)
    go(3)
    check("the call is still alive and bought once", len(orders()) == 1, orders())


@scenario("The same call posted twice")
def _():
    start(SML)
    n1 = say(SML, sml())
    price(S82, 460)
    go(1)
    n2 = say(SML, sml(targets="505/550/600+++"))
    go(1)
    check("while it waits for its price the newer post counts: the older one gives way to it", (call(SML, n1)["status"], call(SML, n2)["status"]) == ("missed", "waiting")
          and "its newer call counts" in call(SML, n1)["reason"], (call(SML, n1), call(SML, n2)))
    price(S82, 472)
    go(3)
    check("one order, with the newer post's targets", len(orders()) == 1 and pos()["parts"][0]["target"] == 505 and call(SML, n2)["status"] == "ordered", (orders(), pos()))
    n3 = say(SML, sml(above="ABOVE 475"))
    go(3)
    check("a repeat while the position is open is refused", len(orders()) == 1 and call(SML, n3).get("status") == "refused", (orders(), call(SML, n3)))
    price(S82, 506)
    go(3)
    check("sold", pos().get("status") == "CLOSED")
    price(S82, 482)
    n4 = say(SML, sml(above="ABOVE 480", targets="510/560/600++"))
    go(3)
    check("after the first is closed, a new call for the same contract is a new trade", len(buys()) == 2 and call(SML, n4).get("status") == "ordered", (buys(), call(SML, n4)))


@scenario("A service line and a forwarded summary with the call's words")
def _():
    start(SMOC)
    say(SMOC, "SHARE MARKET OPTION CALLS pinned «✳️ BUY NIFTY 25200 CE✳️  🟢 GOOD ABOVE @215  🟤 FOR SL JOIN #VIP  🟣FOR TARGET'S :- 230/250++   5TH JANUARY EXPIRY ✅»", service=True)
    say(SMOC, "👆💜 Friday FREE Paid Demo Call👆\n\n💹 NIFTY 5TH JAN 25200 CE\n\n👉BUY Price @215+++🔥🔥🔥\n\n👉Made a High @280++🚀🚀🚀\n\nAll Targets Done & Dusted 🔥😍")
    price(N252, 216)
    go(3)
    check("no order for the pinned line or the result", orders() == [], orders())


@scenario("Posts that are not clear are never traded")
def _():
    start(SML, SMOC, EXPERT, HDFC)
    for s in BOOK:
        price(s, 100)
    L = [(SML, "BUY NIFTY 79200 PE  ABOVE 400\nTARGET-500/600+++"), (SML, "BUY SENSEX 82000 CE"), (SML, "BUY SENSEX 82000. ABOVE 95\nTARGET-110/120"),
         (SML, "BUY SENSEX 82000 CE ABOVE 95\nTARGET-80/70/60"), (SML, "ADD\xa0WATCHLIST 5TH JAN NIFTY AND 7TH JAN SENSEX\n\n25150 CE AND 25200 CE\n25450 PE AND 25500 PE\n82000 CE AND 82100 CE\n82400 PE AND 82500 PE"),
         (SML, "HERO AND ZERO LOSS MAT KARNA 25200 CE"), (SMOC, "🔸 NIFTY 25200 CE 🔸\n\n💚💚💚 100 💚💚💚"), (SMOC, "Anyone Holding NIFTY 25200 CE?"),
         (EXPERT, "📊 Stock Alert – NOSUCHSHARE 5350 PE\n\n🔹 Entry Above : 95\n🔹 Stoploss : ₹ 80\n🔹 Targets : ₹110 / ₹120+🎯"),
         (EXPERT, expert(above=95, sl=110, t1=120, t2=130)), (HDFC, hdfc(word="Sell", at=99, target=50, sl=130)),
         (HDFC, "Expert F&O idea of the day💡\n\n\n Buy INDIGO • 25 Jan 2027 • FUT at ₹99  • Target: ₹120  • Potential Returns: 5.09%  • Stoploss: ₹80  • Valid upto: 25-01-2027"),
         (HDFC, "MTF SHORT-TERM PICK!\n\nINDIGO LTD\n• Buy at ₹99 • Target: ₹120 • Stoploss: ₹80 • Valid Upto: 30 days"), (HDFC, hdfc_book())]
    ids = [(ch, say(ch, t, ago=3)) for ch, t in L]
    go(5)
    check("no order for any of the thirteen", orders() == [], orders())
    check("the strike that NIFTY does not have: refused, with the reason", call(*ids[0]).get("status") == "refused" and call(*ids[0]).get("reason"), call(*ids[0]))
    check("none of them waits for a price", not [c for c in run(TL.calls()) if c["status"] in ("waiting", "ordered")], run(TL.calls()))


# ══ 3. the entry ══════════════════════════════════════════════════════════════════════════════════════════════════


@scenario("'Above': waits for the breakout, and never pays too much")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 469.95)
    go(10)
    check("below the price: no order, the call waits and says why", orders() == [] and call(SML, n).get("status") == "waiting" and call(SML, n).get("reason"), call(SML, n))
    price(S82, 486)
    go(5)
    check("more than half way to target 1 (485): no order, it waits", orders() == [] and call(SML, n).get("status") == "waiting", (orders(), call(SML, n)))
    price(S82, 484, 483.5, 484.5)
    go(1)
    check("back at 484: bought, the limit stops at 485.00 (2% would be 494.20)", len(buys()) == 1 and buys()[0]["price"] == "485.00", buys())
    start(EXPERT)
    say(EXPERT, expert())
    price(IND, 149.5)
    go(3)
    check("a share option: 5% above 142 is 149.10, so 149.50 waits", orders() == [], orders())
    price(IND, 148, 147.5, 148.5)
    go(1)
    check("at 148: 1 lot of 150 on NFO, limit not above 149.10", len(buys()) == 1 and limit(buys()[0]) <= 149.1 and (buys()[0]["quantity"], buys()[0]["exchange"]) == ("150", "NFO"), buys())


@scenario("The limit is never above the cap, whatever the offer is")
def _():
    worst = 0
    for ltp, ask in ((470, 470.5), (475, 480), (480, 484.95), (484.95, 485.05), (485, 489), (478, 530), (470, 600), (471, 471.05)):
        start(SML)
        say(SML, sml())
        price(S82, ltp, ltp - 1, ask)
        go(25, sec=3)
        worst = max([worst] + [limit(p) for p in buys()])
    check("the highest limit of eight different offers is at most 485.00", 0 < worst <= 485.0, worst)


@scenario("Target 1 comes before the entry")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    price(S82, 500)
    go(1)
    check("missed, with the reason", call(SML, n).get("status") == "missed" and call(SML, n).get("reason"), call(SML, n))
    price(S82, 472)
    go(5)
    check("the price comes back: it stays missed, no order", orders() == [], orders())


@scenario("The hours: 9:15 AM to 3:00 PM")
def _():
    start(SML, hm="09:13")
    say(SML, sml())
    price(S82, 472)
    go(1)
    clock("09:14", sec=50)
    go(1)
    check("before 9:15: no order", orders() == [], orders())
    clock("09:15")
    go(1)
    check("after 9:15: bought", len(buys()) == 1, orders())
    start(SML, hm="14:59")
    say(SML, sml())
    price(S82, 472)
    go(1)
    check("2:59 PM: still bought", len(buys()) == 1, orders())
    start(SML, hm="14:50")
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    clock("14:59", sec=57)
    price(S82, 472)
    go(1, sec=3)
    check("3:00 PM sharp: no order", orders() == [], orders())
    go(3)
    check("and the call is missed", orders() == [] and call(SML, n).get("status") == "missed" and call(SML, n).get("reason"), call(SML, n))
    start(SML, hm="15:05")
    n = say(SML, sml())
    price(S82, 472)
    go(4)
    check("a call posted after 3:00 PM: no order", orders() == [] and call(SML, n).get("status") != "waiting", (orders(), call(SML, n)))


@scenario("A call is good for its own day only")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    clock("10:00", "2027-01-05")
    price(S82, 472)
    go(4)
    check("still waiting in the evening: not bought the next morning", orders() == [] and call(SML, n).get("status") != "waiting", (orders(), call(SML, n)))
    start(SML, hm="09:30", day="2027-01-05")
    TG.posts[SML].append({"id": 5000, "t": datetime.fromisoformat("2027-01-04T15:20:00+05:30"), "text": sml(), "re": None, "edited": False, "service": False})
    price(S82, 472)
    go(4)
    check("yesterday's post, first seen today: no order", orders() == [], orders())


@scenario("'At': now or at a better price")
def _():
    start(HDFC)
    say(HDFC, hdfc())
    price(N253, 92, 91.8, 92.1)
    go(1)
    b = buys()
    check("NIFTY on NFO, 65, limit not above 92.19 (5% over 87.80)", len(b) == 1 and b[0]["tradingsymbol"] == N253 and b[0]["quantity"] == "65" and 92.1 <= limit(b[0]) <= 92.19, b)
    start(HDFC)
    n = say(HDFC, hdfc())
    price(N253, 93)
    go(2)
    check("93 is more than 5% above: it waits", orders() == [] and call(HDFC, n).get("status") == "waiting", (orders(), call(HDFC, n)))
    CLOCK["t"] += timedelta(seconds=130)
    price(N253, 90)
    go(2)
    check("two minutes later 90 is no longer good enough", orders() == [], orders())
    price(N253, 87.5, 87.3, 87.6)
    go(1)
    check("at 87.50 it is bought", len(buys()) == 1 and limit(buys()[0]) <= 92.19, buys())
    for p, hm, sec, want in ((92, "09:15", 0, 1), (93, "09:15", 0, 0), (92, "09:17", 30, 0)):
        start(HDFC, hm="09:05")
        say(HDFC, hdfc())
        price(N253, p, p - 0.2, p + 0.1)
        go(1)
        clock(hm, sec=sec)
        go(1)
        check(f"a call of 9:05 AM, looked at {hm}:{sec + 3:02d} with the price at {p}: {'bought' if want else 'not bought'} (its two minutes start at 9:15)", len(buys()) == want, orders())


@scenario("'At' with the price already under the stop loss")
def _():
    start(HDFC)
    n = say(HDFC, hdfc(at=100, target=170, sl=60))
    price(N253, 58)
    go(3)
    check("missed, no order", orders() == [] and call(HDFC, n).get("status") in ("missed", "refused"), (orders(), call(HDFC, n)))
    price(N253, 95)
    go(3)
    check("also not when the price comes back", orders() == [], orders())


@scenario("The contract must fit the price")
def _():
    for what, ch, text, s, p, ok in (("'above' 470, live 150", SML, sml(), S82, 150, False), ("'above' 470, live 165", SML, sml(), S82, 165, True),
                                     ("'at' 87.80, live 48", HDFC, hdfc(sl=20), N253, 48, False), ("'at' 87.80, live 50", HDFC, hdfc(sl=20), N253, 50, True)):
        start(ch)
        n = say(ch, text)
        price(s, p), price(S82b, 30), price("NIFTY12JAN2725300CE", 20)
        go(2)
        c = call(ch, n)
        check(f"{what}: {'kept' if ok else 'refused, with the reason'}", c.get("status") in ("waiting", "ordered") if ok else c.get("status") == "refused" and c.get("reason") and not orders(), c)


@scenario("A wrong expiry day in the post")
def _():
    start(SMOC)
    n = say(SMOC, smoc(expiry="29TH DECEMBER EXPIRY"))
    price(N252, 150)
    go(2)
    check("a day that is over and a price that does not fit closely (215 against 150): refused", call(SMOC, n).get("status") == "refused" and orders() == [], call(SMOC, n))
    start(SMOC)
    n = say(SMOC, smoc(expiry="29TH DECEMBER EXPIRY"))
    price(N252, 205)
    go(2)
    check("the price fits closely (205): it waits for 215", call(SMOC, n).get("status") == "waiting" and orders() == [], call(SMOC, n))
    price(N252, 216)
    go(1)
    check("then buys the nearest expiry", [b["tradingsymbol"] for b in buys()] == [N252], buys())


@scenario("Which expiry, when the post names none")
def _():
    start(SML)
    say(SML, sml(25200, above="ABOVE 215", targets="230/240/260++", name="NIFTY"))
    price(N252, 90), price(N252b, 216)
    go(2)
    check("the nearest is at 90, the next at 216: the next one is bought", [b["tradingsymbol"] for b in buys()] == [N252b], orders())
    start(SML)
    say(SML, sml(25200, above="ABOVE 215", targets="230/240/260++", name="NIFTY"))
    price(N252, 200), price(N252b, 216)
    go(2)
    check("the nearest at 200 fits well enough: it waits for that one", orders() == [], orders())
    price(N252, 217)
    go(1)
    check("and buys it", [b["tradingsymbol"] for b in buys()] == [N252], orders())
    start(SMOC)
    say(SMOC, smoc(expiry="JANUARY EXPIRY"))
    price("NIFTY25JAN2725200CE", 216)
    go(2)
    check("'January expiry' is the last one of the month", [b["tradingsymbol"] for b in buys()] == ["NIFTY25JAN2725200CE"], orders())


@scenario("The money")
def _():
    start(SML)
    ANGEL.cash = 12_000
    n = say(SML, sml())
    price(S82, 472)
    go(4)
    check("limit 481.95 x 25 = Rs 12,049 and Rs 12,000 free: no order, it waits with the reason", orders() == [] and call(SML, n).get("status") == "waiting" and call(SML, n).get("reason"), (orders(), call(SML, n)))
    ANGEL.cash = 12_100
    go(12)
    check("money comes in: bought", len(buys()) == 1, orders())
    start(SML)
    ANGEL.down = {"funds"}
    say(SML, sml())
    price(S82, 472)
    go(4)
    check("Angel's funds cannot be read: no order", orders() == [], orders())
    start(SML, SMOC)
    ANGEL.cash = 20_000
    say(SML, sml()), say(SMOC, smoc())
    price(S82, 472), price(N252, 216)
    go(1)
    need = sum(limit(b) * int(b["quantity"]) for b in buys())
    check("two calls at the same moment never use more than the free money", len(buys()) == 1 and need <= 20_000, (need, buys()))


@scenario("More lots than the exchange takes in one order")
def _():
    start(SML, lots=3)
    n = say(SML, sml())
    price(S82, 472)
    BOOK[S82]["freeze_qty"] = 50
    try:
        go(3)
    finally:
        BOOK[S82]["freeze_qty"] = 1000
    check("refused, with the reason", orders() == [] and call(SML, n).get("status") == "refused" and call(SML, n).get("reason"), (orders(), call(SML, n)))


@scenario("An entry that is not filled")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    ANGEL.mode = "open"
    go(1)
    go(9, sec=3)
    check("27 seconds: no cancel yet", cancels() == [] and len(buys()) == 1, (cancels(), len(buys())))
    go(2, sec=3)
    check("after 30 seconds: cancelled", len(cancels()) == 1, cancels())
    go(60, sec=3)
    check("three orders at most, one after the other, each cancelled", len(buys()) == 3 and len(cancels()) == 3, (len(buys()), len(cancels())))
    check("then the call is given up, with the reason", call(SML, n).get("status") in ("missed", "refused", "ordered") and call(SML, n).get("reason") is not None, call(SML, n))
    check("nothing is open", rows("open") == [] and not ANGEL.net().get(S82), rows("open"))


@scenario("An entry filled in part")
def _():
    start(SML, lots=3)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next = ["one"]
    go(14, sec=3)
    p = pos()
    check("1 of 3 lots came: the rest is cancelled, the lot is kept, no second purchase", len(buys()) == 1 and len(cancels()) == 1 and (p.get("status"), p.get("qty_open")) == ("OPEN", 25), (len(buys()), len(cancels()), p))
    check("its plan is for what it holds: 1 lot at target 1", [(x["target"], x["qty"]) for x in p.get("parts", []) if x["qty"]] == [(500.0, 25)], p.get("parts"))
    price(S82, 501)
    go(3)
    check("sold at target 1: 25, not 75", qty(sells()) == [25] and pos().get("status") == "CLOSED", (qty(sells()), pos().get("status")))


@scenario("Angel refuses the entry")
def _():
    for mode, word in (("refuse", "symboltoken"), ("rms_reject", "RMS")):
        start(SML)
        n = say(SML, sml())
        price(S82, 472)
        ANGEL.next = [mode]
        go(20)
        p = pos()
        check(f"{mode}: one order, then never again", len(orders()) == 1, len(orders()))
        check(f"{mode}: the reason of Angel is shown", p.get("status") == "VOID" and word in json.dumps([p, call(SML, n)]), (p, call(SML, n)))


# ══ 4. lost replies and unreadable books ══════════════════════════════════════════════════════════════════════════


@scenario("The reply to a purchase is lost")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next = ["lost"]
    go(1)
    check("one order; the position waits", len(buys()) == 1 and pos().get("status") == "PENDING", pos())
    go(3)
    check("found by its tag: open, never sent twice", len(buys()) == 1 and pos().get("status") == "OPEN" and pos().get("entry_order_id") == "A1", pos())
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next, ANGEL.down = ["lost"], {"orders"}
    go(60, sec=3)
    check("the order book cannot be read for 3 minutes: still one order, nothing decided", len(buys()) == 1 and pos().get("status") == "PENDING", (len(buys()), pos().get("status")))
    ANGEL.down = set()
    go(2)
    check("readable again: found, open", pos().get("status") == "OPEN" and len(buys()) == 1, pos())
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next, ANGEL.echo_tag = ["lost"], False
    go(4)
    check("an order book without tags: no second order", len(buys()) == 1, len(buys()))
    check("and it is found by contract, size and price", pos().get("status") == "OPEN", pos())


@scenario("The purchase never reached Angel")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next = ["unreached"]
    go(1)
    go(30, sec=3)
    check("for 90 seconds it is looked for: no second order", len(buys()) == 1, len(buys()))
    go(85, sec=6)
    check("afterwards at most one position, at most three orders", len(buys()) <= 3 and len(rows("open")) <= 1 and ANGEL.net().get(S82, 0) in (0, 25), (len(buys()), rows("open")))


@scenario("The reply to a sale is lost")
def _():
    bought()
    price(S82, 501)
    ANGEL.next = ["lost"]
    go(1)
    check("one sale", len(sells()) == 1, sells())
    go(20, sec=3)
    check("found by its tag: closed, never sold twice", len(sells()) == 1 and pos().get("status") == "CLOSED" and near(pos().get("exit_price"), 500.5), (len(sells()), pos()))
    bought()
    price(S82, 501)
    ANGEL.next, ANGEL.down = ["lost"], {"orders"}
    go(60, sec=3)
    check("with an unreadable order book: still one sale", len(sells()) == 1, len(sells()))
    ANGEL.down = set()
    go(2)
    check("readable again: closed", pos().get("status") == "CLOSED", pos())
    bought()
    price(S82, 501)
    ANGEL.next = ["unreached"]
    go(7, sec=3)
    check("a sale that never reached Angel: looked for by its tag, after 18 seconds not sent again", len(sells()) == 1, len(sells()))
    go(3, sec=3)
    check("after 20 seconds sent again, once, and closed", len(sells()) == 2 and pos().get("status") == "CLOSED", (len(sells()), pos().get("status")))


@scenario("The reply is lost and the order is not filled")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.next = ["lost_open"]
    go(14, sec=3)
    check("purchase: found by its tag, cancelled after 30 seconds, then one new order, filled", (len(buys()), len(cancels()), pos(status="OPEN").get("qty_open")) == (2, 1, 25), (len(buys()), len(cancels()), rows()))
    price(S82, 501)
    ANGEL.next = ["lost_open"]
    go(8, sec=3)
    L = [limit(x) for x in sells()]
    check("sale: found by its tag, cancelled after 8 seconds, then one new order, lower, filled", len(L) == 2 and L[1] < L[0] and len(cancels()) == 2 and not rows("open"), (L, len(cancels()), rows("open")))


@scenario("Angel's order book runs late")
def _():
    start(SML)
    ANGEL.order_lag = 7
    say(SML, sml())
    price(S82, 472)
    go(5)
    check("one purchase, open", len(buys()) == 1 and pos().get("status") == "OPEN", (len(buys()), pos()))
    price(S82, 501)
    go(5)
    check("one sale, closed", len(sells()) == 1 and pos().get("status") == "CLOSED", (len(sells()), pos()))


@scenario("No prices from Angel")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    ANGEL.down = {"quotes"}
    go(5)
    check("prices cannot be read: no order, the call waits", orders() == [] and call(SML, n).get("status") == "waiting", (orders(), call(SML, n)))
    ANGEL.down = set()
    ANGEL.quotes.pop(S82), ANGEL.quotes.pop(S82b)
    go(3)
    check("no price for this contract: no order", orders() == [], orders())
    price(S82, 0, 0, 0)
    go(3)
    check("a price of 0: no order", orders() == [] and call(SML, n).get("status") == "waiting", (orders(), call(SML, n)))
    price(S82, 472)
    go(2)
    check("the price is back: bought", len(buys()) == 1, orders())
    go(2)
    ANGEL.quotes.pop(S82)
    go(3)
    price(S82, 0, 0, 0)
    go(3)
    check("an open position without a price is not sold in panic", sells() == [] and pos().get("status") == "OPEN", sells())


# ══ 5. the exits ══════════════════════════════════════════════════════════════════════════════════════════════════


@scenario("How the lots are spread over the targets")
def _():
    T = [500, 550, 600]
    for lots, targets, want in ((1, 1, [1]), (1, 3, [1]), (2, 1, [2]), (2, 2, [1, 1]), (2, 3, [1, 1]), (3, 1, [3]), (3, 2, [2, 1]), (3, 3, [1, 1, 1]), (5, 1, [5]), (5, 2, [3, 2]), (5, 3, [2, 2, 1])):
        bought(text=sml(targets="/".join(map(str, T[:targets])) + "++"), lots=lots)
        plan = [x["lots"] for x in pos()["parts"] if x["lots"]]
        for t in T[:targets]:
            price(S82, t + 0.5)
            go(3)
        p = pos()
        check(f"{lots} lot(s), {targets} target(s): {want}", plan == want and qty(sells()) == [25 * n for n in want] and p["status"] == "CLOSED" and p["qty_open"] == 0, (plan, qty(sells()), p["status"]))


@scenario("Two targets: the sums")
def _():
    bought(SMOC, smoc(), N252, 216, lots=2)
    price(N252, 231)
    go(2)
    p = pos()
    check("target 1: 65 sold at 230.50, 65 stay", qty(sells()) == [65] and p["qty_open"] == 65 and p["status"] == "OPEN" and [bool(x["sold"]) for x in p["parts"]] == [True, False], p)
    check("at once: 14 x 65 = Rs 910 booked, 14.50 x 65 = Rs 942.50 open", near(p["booked_pnl"], 910) and near(p["unrealized_pnl"], 942.5), (p["booked_pnl"], p["unrealized_pnl"]))
    u = next(c["real"]["unrealized"] for c in run(TL.summary())["channels"] if c["channel"] == SMOC)
    check("the channel's line shows both together: Rs 1,852.50", near(u, 1852.5), u)
    price(N252, 250.5)
    go(3)
    p = pos()
    check("target 2: the other 65 at 250; closed", qty(sells()) == [65, 65] and p["status"] == "CLOSED", (qty(sells()), p["status"]))
    check("gross 14 x 65 + 33.50 x 65 = Rs 3,087.50", near(p["gross_pnl"], 3087.5), p["gross_pnl"])
    check("charges of one purchase and two sales Rs 143.11", near(p["fees"], 143.11, 0.05), p["fees"])
    check("net Rs 2,944.39", near(p["realized_pnl"], 2944.39, 0.05), p["realized_pnl"])
    check("average exit 240.25; both sales listed", near(p["exit_price"], 240.25) and [(e["qty"], e["price"]) for e in p["exits"]] == [(65, 230.5), (65, 250)], (p["exit_price"], p["exits"]))


@scenario("The price jumps over two targets")
def _():
    bought(lots=3)
    price(S82, 560)
    go(4)
    check("the parts of both targets are sold, the third lot stays", sum(qty(sells())) == 50 and pos()["qty_open"] == 25, (qty(sells()), pos()["qty_open"]))
    price(S82, 601)
    go(3)
    check("target 3: closed", sum(qty(sells())) == 75 and pos()["status"] == "CLOSED", (qty(sells()), pos()["status"]))


@scenario("The stop loss of the call")
def _():
    bought(EXPERT, expert(), IND, 143, lots=2)
    check("taken from the post", pos()["stop"] == 120 and pos()["stop_source"] == "call", pos())
    price(IND, 120.05)
    go(3)
    check("120.05: nothing", sells() == [])
    price(IND, 120)
    go(3)
    p = pos()
    check("120: everything is sold", qty(sells()) == [300] and (p["status"], p["exit_reason"]) == ("CLOSED", "stop"), (qty(sells()), p))
    check("the loss: (119.50 - 143.50) x 300 = Rs -7,200 before charges", near(p["gross_pnl"], -7200) and p["realized_pnl"] < -7200, (p["gross_pnl"], p["realized_pnl"]))
    bought(EXPERT, expert(), IND, 143, lots=2)
    price(IND, 164)
    go(3)
    price(IND, 119)
    go(3)
    check("after target 1 the stop sells only the lot that is left", qty(sells()) == [150, 150] and pos()["status"] == "CLOSED", qty(sells()))


@scenario("A call without a stop loss: sold 30% under the buying price (the owner, 1 Jan 2027)")
def _():
    bought()
    p = pos()
    check("bought at 472.50: its stop loss is 330.75, this desk's own", (p["entry_price"], p["stop"], p["stop_source"]) == (472.5, 330.75, "desk"), (p["entry_price"], p["stop"], p["stop_source"]))
    check("it stands in the order log", [e["stop"] for e in DB["telegram_live_events"].docs if e["kind"] == "desk_stop"] == [330.75])
    check("the call itself still says that it gave none", p["call"]["stop"] is None and call(SML, p["post_id"])["stop"] is None, p["call"])
    check("the page is told the percentage", run(TL.summary())["desk"]["desk_stop_pct"] == 30)
    price(S82, 331)
    go(3)
    check("331: nothing", sells() == [])
    price(S82, 330.75)
    go(3)
    check("330.75: all of it is sold, reason stop", qty(sells()) == [25] and (pos()["status"], pos()["exit_reason"]) == ("CLOSED", "stop"), (qty(sells()), pos()["exit_reason"]))
    go(20)
    price(S82, 475)
    go(20)
    check("and it is not bought again, also not when the price comes back", len(orders()) == 2, orders())

    bought(lots=2)
    price(S82, 501)
    go(4)
    check("2 lots: the first is sold at target 1, the stop loss of the other stays", qty(sells()) == [25] and (pos()["qty_open"], pos()["stop"]) == (25, 330.75), (qty(sells()), pos()["stop"]))
    restart()
    price(S82, 300)
    go(4)
    check("after a restart as well: the other lot is sold there", qty(sells()) == [25, 25] and pos()["status"] == "CLOSED", qty(sells()))

    bought(SMOC, smoc(), N252, 216.35)
    p = pos()
    check("rounded up to a price that exists, never more than 30% away", p["entry_price"] * 0.7 <= p["stop"] < p["entry_price"] * 0.7 + 0.05 and near(p["stop"] * 20, round(p["stop"] * 20), 1e-6), (p["entry_price"], p["stop"]))

    for text, ch, s_, at, sl in ((sml(sl="450"), SML, S82, 472, 450), (expert(), EXPERT, IND, 143, 120)):
        bought(ch, text, s_, at)
        check(f"a call with its own stop loss {sl} keeps it", (pos()["stop"], pos()["stop_source"]) == (sl, "call"), (pos()["stop"], pos()["stop_source"]))


@scenario("This desk's own stop loss makes room for the channel's")
def _():
    for sl in ("SL-440", "SL-300"):
        n = bought()
        say(SML, sl, re=n)
        go(2)
        want = float(sl[3:])
        check(f"{sl} as an answer: it counts" + (", although it is lower" if want < 330.75 else ""), (pos()["stop"], pos()["stop_source"]) == (want, "channel"), (pos()["stop"], pos()["stop_source"]))
    price(S82, 320)
    go(3)
    check("320 with the channel's 300: nothing is sold", sells() == [])
    price(S82, 299)
    go(3)
    check("299: sold", qty(sells()) == [25] and pos()["exit_reason"] == "stop", qty(sells()))

    n = bought()
    edit(SML, n, sml(sl="445"))
    go(2)
    check("the channel writes one into its post after the purchase: it counts", (pos()["stop"], pos()["stop_source"]) == (445, "call"), (pos()["stop"], pos()["stop_source"]))

    n = bought()
    say(SML, "SL-20", re=n)
    go(2)
    check("one that cannot be right is not taken: 30% stays", (pos()["stop"], pos()["stop_source"]) == (330.75, "desk") and pos()["stop_note"], pos())

    start(SML)
    n = say(SML, sml())
    price(S82, 472)
    ANGEL.mode = "open"
    go(1)
    check("the purchase is on its way: no stop loss yet", pos()["status"] == "PENDING" and pos()["stop"] is None, pos())
    say(SML, "SL-440", re=n)
    go(1)
    for o in ANGEL.orders:
        if o["status"] == "open":
            ANGEL.fill(o, int(o["quantity"]))
    go(2)
    check("answered meanwhile: the channel's 440 counts from the first moment", (pos()["status"], pos()["stop"], pos()["stop_source"]) == ("OPEN", 440, "channel"), pos())


@scenario("The channel moves the stop loss")
def _():
    n = bought()
    say(SML, "SL-440", re=n)
    go(1)
    p = pos()
    check("'SL-440' under the call: the stop loss is 440 now", p["stop"] == 440 and p["stop_source"] == "channel", (p["stop"], p["stop_source"]))
    price(S82, 441)
    go(2)
    check("441: nothing", sells() == [])
    price(S82, 439)
    go(3)
    check("439: sold", qty(sells()) == [25] and pos()["exit_reason"] == "stop", (qty(sells()), pos()["exit_reason"]))
    n = bought()
    say(SML, "SL-540", re=n)
    go(3)
    check("a stop loss far above the live price is a typing mistake: ignored with a note, nothing is sold", sells() == [] and pos()["stop_source"] == "desk" and pos()["stop_note"], (sells(), pos()["stop"], pos()["stop_note"]))
    say(SML, "SL-475", re=n)
    go(3)
    check("475 with the price at 472: taken, and it sells", qty(sells()) == [25] and pos()["exit_reason"] == "stop", (qty(sells()), pos()["stop"]))
    n = bought()
    other = say(SML, sml(82500, "PE", "ABOVE 300", "330/360/400"))
    say(SML, "SL-471", re=other)
    price("SENSEX2710782500PE", 200), price("SENSEX2711482500PE", 500)
    go(3)
    check("a stop loss for another call does not touch this position", pos(tradingsymbol=S82)["stop_source"] == "desk" and sells() == [], pos(tradingsymbol=S82).get("stop"))


@scenario("A new stop loss before the purchase, and two of them")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(1)
    say(SML, "SL-440", re=n)
    go(1)
    price(S82, 472)
    go(3)
    check("it goes with the position", pos().get("stop") == 440, pos().get("stop"))
    say(SML, "SL-455", re=n)
    go(1)
    say(SML, "SL-460 BAS 12 POINT KA RISK HAI AB", re=n)
    go(1)
    check("the last one counts", pos().get("stop") == 460, pos().get("stop"))
    go(5)
    check("the older ones on the page do not come back", pos().get("stop") == 460, pos().get("stop"))
    restart()
    go(5)
    check("also not after a restart", pos().get("stop") == 460 and sells() == [], pos().get("stop"))


@scenario("The channel says: out")
def _():
    n = bought(SMOC, smoc(), N252, 216, lots=2)
    say(SMOC, "Make average now", re=n)
    say(SMOC, "🔸 NIFTY 25200 CE 🔸\n\n💚💚💚 220 💚💚💚", re=n)
    go(3)
    check("'Make average now' and price brags do nothing", len(orders()) == 1, orders())
    price(N252, 222)
    say(SMOC, "💐💐 BOOK FULL PROFITS 💐💐", re=n)
    go(3)
    p = pos()
    check("'BOOK FULL PROFITS': both lots are sold", qty(sells()) == [130] and (p["status"], p["exit_reason"]) == ("CLOSED", "channel_exit"), (qty(sells()), p))
    n = bought(SMOC, smoc(), N252, 216, follow=False)
    say(SMOC, "💐💐 BOOK FULL PROFITS 💐💐", re=n)
    go(5)
    check("with 'follow exits' off: it stays", sells() == [] and pos()["status"] == "OPEN", (sells(), pos()["status"]))
    price(N252, 231)
    go(3)
    check("and is sold at its target", qty(sells()) == [65] and pos()["exit_reason"] == "target", (qty(sells()), pos()["exit_reason"]))


@scenario("The channel says: out, before the purchase")
def _():
    start(SMOC)
    n = say(SMOC, smoc())
    price(N252, 200)
    go(2)
    say(SMOC, "Anyone Holding EXIT", re=n)
    go(1)
    price(N252, 216)
    go(4)
    check("the call is over: no purchase", orders() == [] and call(SMOC, n).get("status") == "missed", (orders(), call(SMOC, n)))


@scenario("HDFC SKY: 'Book Profit' names the contract")
def _():
    bought(HDFC, hdfc(), N253, 88)
    for t in (hdfc_book(strike=25200), hdfc_book(cp="PUT"), hdfc_book(day="12 Jan 2027"), hdfc_book(name="SENSEX"), hdfc_book(word="Sell"), hdfc_book(on="02-01-2027")):
        say(HDFC, t)
    go(3)
    check("another strike, side, expiry, index, a sold option, an older call: nothing is sold", sells() == [] and pos()["status"] == "OPEN", (sells(), pos()["status"]))
    price(N253, 121.6)
    say(HDFC, hdfc_book())
    go(3)
    check("its own message: sold", qty(sells()) == [65] and pos()["exit_reason"] == "channel_exit", (qty(sells()), pos()["exit_reason"]))
    CLOCK["t"] += timedelta(minutes=20)
    price(N253, 88)
    say(HDFC, hdfc())
    go(6)
    check("a new call for the same contract later: the old message does not sell it", len(buys()) == 2 and len(sells()) == 1 and len(rows("open")) == 1, (len(buys()), len(sells())))
    restart()
    go(6)
    check("also not after a restart", len(sells()) == 1, len(sells()))


@scenario("A sale that is not filled, or is refused")
def _():
    bought()
    price(S82, 501)
    ANGEL.mode = "open"
    go(1)
    go(2, sec=3)
    check("6 seconds: no cancel yet", len(sells()) == 1 and cancels() == [], (len(sells()), cancels()))
    go(1, sec=3)
    check("9 seconds: cancelled", len(sells()) == 1 and len(cancels()) == 1, (len(sells()), cancels()))
    go(12, sec=3)
    L = [limit(s) for s in sells()]
    check("then cancelled and sent again, each time lower", len(L) >= 3 and all(b < a for a, b in zip(L, L[1:])) and len(cancels()) >= len(L) - 1, L)
    check("3%, 5%, 7% under the bid of 500.50", L[:3] == [485.45, 475.45, 465.45], L[:3])
    go(60, sec=4)
    check("never more than 15% under the bid", min(limit(s) for s in sells()) >= 425.4, min(limit(s) for s in sells()))
    ANGEL.mode = "complete"
    go(10, sec=3)
    check("closed in the end, 25 in all", pos()["status"] == "CLOSED" and ANGEL.net()[S82] == 0, (pos()["status"], ANGEL.net()))
    for mode in ("refuse", "rms_reject"):
        bought()
        price(S82, 501)
        ANGEL.next = [mode]
        go(4, sec=3)
        check(f"{mode}: not sent again at once", len(sells()) == 1, len(sells()))
        go(12, sec=3)
        check(f"{mode}: sent again after half a minute, lower, and closed", len(sells()) == 2 and limit(sells()[1]) < limit(sells()[0]) and pos()["status"] == "CLOSED", ([limit(s) for s in sells()], pos()["status"]))
        check(f"{mode}: the error is kept", pos()["last_exit_error"], pos()["last_exit_error"])


@scenario("A sale filled in part")
def _():
    bought(text=sml(targets="500++"), lots=4)
    price(S82, 501)
    ANGEL.next = ["one"]
    go(16, sec=3)
    p = pos()
    check("1 of 4 lots, the order is cancelled, the other 3 are sold after it", qty(sells()) == [100, 75] and len(cancels()) == 1 and p["status"] == "CLOSED", (qty(sells()), len(cancels()), p["status"]))
    check("the sums of both sales", near(p["gross_pnl"], 28 * 100) and sum(e["qty"] for e in p["exits"]) == 100, (p["gross_pnl"], p["exits"]))


@scenario("3:12 PM and 3:18 PM")
def _():
    bought(lots=2)
    clock("15:11", sec=54)
    go(1)
    check("3:11:57 PM: nothing", sells() == [])
    go(3)
    check("3:12 PM: everything is sold", qty(sells()) == [50] and pos()["exit_reason"] == "square_off" and pos()["status"] == "CLOSED", (qty(sells()), pos()))
    bought()
    clock("15:18")
    price(S82, 501)
    go(5)
    check("from 3:18 PM no sale: Angel closes it itself at 3:20 PM", sells() == [], sells())
    ANGEL.by_hand(S82, 25, "SELL", 498)
    clock("15:21")
    go(15, sec=3)
    p = pos()
    check("and it is booked at Angel's price 498", (p["status"], p["exit_reason"], p["exit_price"]) == ("CLOSED", "broker_squared_off", 498) and sells() == [], p)


@scenario("The owner's Close and Close all")
def _():
    bought(lots=2)
    run(TL.request_close(pos()["id"]))
    go(2)
    check("Close: everything sold, reason manual", qty(sells()) == [50] and (pos()["status"], pos()["exit_reason"]) == ("CLOSED", "manual"), pos())
    for what in (pos()["id"], "nothing"):
        try:
            run(TL.request_close(what))
            check("Close on something that is not open is refused", False)
        except TL.TelegramLiveError:
            check("Close on something that is not open is refused", True)
    start(SML, SMOC)
    say(SML, sml()), say(SMOC, smoc())
    price(S82, 472), price(N252, 200)
    go(3)
    run(TL.close_all(switch_off=True))
    price(N252, 216)
    go(4)
    c = run(TL.summary())["channels"]
    check("Close all: the position is sold, every channel is OFF", len(sells()) == 1 and pos()["status"] == "CLOSED" and not any(x["on"] for x in c), (sells(), [x["on"] for x in c]))
    check("and the waiting call is not bought any more", len(buys()) == 1, buys())
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.mode = "open"
    go(1)
    run(TL.request_close(pos()["id"]))
    go(3)
    check("Close on a purchase that is not filled yet: cancelled", len(cancels()) == 1 and not rows("open"), (cancels(), rows("open")))


@scenario("Main Control is OFF")
def _():
    start(SML, SMOC)
    say(SMOC, smoc())
    price(N252, 216)
    go(3)
    check("bought while it was on", pos().get("status") == "OPEN")
    say(SML, sml())
    price(S82, 472)
    go(4, entries=False, note="Main Control is OFF")
    check("tick without entries: no new purchase", len(buys()) == 1, buys())
    price(N252, 231)
    go(3, entries=False)
    check("but the open position is still sold at its target", len(sells()) == 1 and pos(channel=SMOC)["status"] == "CLOSED", (sells(), pos(channel=SMOC).get("status")))


@scenario("Main Control's own switch, with the desk's own loop")
def _():
    off = lambda on=False: run(switches.set_module("telegram_live", on))      # noqa: E731
    n = bought(SMOC, smoc(), N252, 216)
    run(TL.set_channel(SML, on=True))
    price(S82, 472)
    off()
    live(200, (60, lambda: say(SML, sml(), ago=0)), (100, lambda: say(SMOC, "💐💐 BOOK FULL PROFITS 💐💐", re=n, ago=0)))
    check("OFF: a new call is not bought", len(buys()) == 1, buys())
    check("OFF: the channel's exit for the open position still counts", (len(sells()), pos(channel=SMOC)["exit_reason"]) == (1, "channel_exit"), (sells(), pos(channel=SMOC)))
    first = call(SML, TG.posts[SML][-1]["id"])
    live(100, (60, lambda: say(SML, sml(82100, above="ABOVE 400", targets="430/460/500++"), ago=0)))
    price("SENSEX2710782100CE", 402)
    off(True)
    live(150)
    c = [c["status"] for c in run(TL.calls(SML))]
    check("ON again: the two calls of that time are never bought", len(buys()) == 1 and c == ["off", "off"], (buys(), c, first))
    say(SML, sml(82200, above="ABOVE 300", targets="330/360/400++"))
    price("SENSEX2710782200CE", 302)
    live(80)
    check("the next call is", len(buys()) == 2, buys())
    off()
    run(TL.request_close(pos(status="OPEN")["id"]))
    check("OFF: the owner's Close still sells", len(sells()) == 2, sells())
    go(2, entries=False)


# ══ 6. Angel's own books first ════════════════════════════════════════════════════════════════════════════════════


@scenario("Closed by hand in the Angel app")
def _():
    bought()
    ANGEL.by_hand(S82, 25, "SELL", 490)
    price(S82, 501)
    go(15, sec=3)
    p = pos()
    check("no order, although the target is reached", sells() == [], sells())
    check("booked at the owner's price 490", (p["status"], p["exit_reason"], p["exit_price"]) == ("CLOSED", "broker_squared_off", 490), p)
    check("with its charges: 17.50 x 25 = Rs 437.50 gross", near(p["gross_pnl"], 437.5) and 70 < p["fees"] < 80, (p["gross_pnl"], p["fees"]))
    bought(lots=2)
    ANGEL.by_hand(S82, 50, "SELL", 460)
    clock("15:12")
    go(15, sec=3)
    check("the same at 3:12 PM", sells() == [] and pos()["status"] == "CLOSED", (sells(), pos()["status"]))


@scenario("A part is closed by hand in the Angel app")
def _():
    bought(lots=2)
    ANGEL.by_hand(S82, 25, "SELL", 480)
    price(S82, 481)
    go(20, sec=3)
    p = pos()
    check("one of two lots sold by hand at 480: the desk goes on with the other one", (p["status"], p["qty_open"], p["reconcile_status"]) == ("OPEN", 25, "ok") and sells() == [], p)
    check("the sale by hand is in its books: 7.50 x 25 = Rs 187.50", [(f["qty"], f["price"], f["reason"]) for f in p["exits"]] == [(25, 480, "broker_squared_off")] and near(p["booked_pnl"], 187.5), (p["exits"], p["booked_pnl"]))
    price(S82, 501)
    go(3)
    p = pos()
    check("the lot that is left is sold at target 1", qty(sells()) == [25] and (p["status"], p["exit_reason"]) == ("CLOSED", "target") and ANGEL.net()[S82] == 0, (qty(sells()), p))
    check("gross 187.50 + 28 x 25 = Rs 887.50", near(p["gross_pnl"], 887.5), p["gross_pnl"])
    bought(lots=2)
    price(S82, 501)
    go(3)
    ANGEL.by_hand(S82, 25, "SELL", 520)
    price(S82, 521)
    go(10, sec=3)
    check("target 1 sold, the rest closed by hand at 520", qty(sells()) == [25] and (pos()["status"], pos()["exit_reason"], pos()["exit_price"]) == ("CLOSED", "broker_squared_off", 510.25), pos())


@scenario("Angel's book disagrees")
def _():
    bought(lots=2)
    ANGEL.moves.append((CLOCK["t"], S82, -25))      # less at Angel, and no sale in its trade book
    price(S82, 501)
    go(20, sec=3)
    p, w = pos(), run(TL.summary())["warnings"]
    check("Angel holds 25, the desk 50: no order", sells() == [], sells())
    check("marked, with a note", p["reconcile_status"] == "mismatch" and p["reconcile_note"], (p["reconcile_status"], p["reconcile_note"]))
    check("and a warning on the page", any(S82 in x or "Angel" in x for x in w), w)
    ANGEL.moves.append((CLOCK["t"], S82, 25))
    go(20, sec=3)
    p = pos()
    check("it fits again: 501 sells the lot of target 1, the other one waits for 550", (qty(sells()), p["qty_open"], p["reconcile_status"]) == ([25], 25, "ok"), (qty(sells()), p))
    price(S82, 551)
    go(3)
    check("and sells it there", qty(sells()) == [25, 25] and pos()["status"] == "CLOSED", (qty(sells()), pos()["status"]))
    bought()
    ANGEL.by_hand(S82, 25, "SELL", 480)
    ANGEL.down = {"trades"}
    price(S82, 501)
    go(10, sec=3)
    check("sold by hand, and the trade book cannot be read: no order, marked", sells() == [] and pos()["reconcile_status"] == "mismatch", pos())
    ANGEL.down = set()
    go(2)
    check("readable again: booked at 480", (pos()["status"], pos()["exit_price"]) == ("CLOSED", 480), pos())


@scenario("The owner holds more of the same contract")
def _():
    for what, p, reason in (("stop loss", 119, "stop"), ("target 1", 164, "target"), ("3:12 PM", 143, "square_off")):
        bought(EXPERT, expert(), IND, 143)
        ANGEL.by_hand(IND, 300, "BUY", 140)
        go(12, sec=3)
        r = pos()
        check(f"{what}: 300 bought by hand are no mismatch, only a note", r["status"] == "OPEN" and r["reconcile_status"] == "ok" and r["reconcile_note"], (r["reconcile_status"], r["reconcile_note"]))
        price(IND, p)
        if reason == "square_off":
            clock("15:12")
        go(3)
        r = pos()
        check(f"{what}: its own 150 are sold, the owner's 300 stay", qty(sells()) == [150] and (r["status"], r["exit_reason"]) == ("CLOSED", reason) and ANGEL.net()[IND] == 300, (qty(sells()), r["status"], ANGEL.net()))
    bought(EXPERT, expert(), IND, 143)
    ANGEL.by_hand(IND, 300, "BUY", 140)
    go(12, sec=3)
    ANGEL.by_hand(IND, 300, "SELL", 141)
    go(12, sec=3)
    check("the owner sells them again: the note goes, nothing else happens", pos()["status"] == "OPEN" and pos()["reconcile_note"] is None and sells() == [], pos())


@scenario("Angel's position book runs late")
def _():
    def until_sold(n, steps=20):
        t = CLOCK["t"]
        while len(sells()) < n and steps:
            go(1)
            steps -= 1
        return (CLOCK["t"] - t).total_seconds() if len(sells()) >= n else None

    for lag in (4, 20):
        bought(EXPERT, expert(), IND, 143, lots=2)
        go(8)
        ANGEL.lag = lag
        price(IND, 164)
        go(2)
        price(IND, 119)
        wait = until_sold(2)
        go(2)
        check(f"{lag} s late after a part was sold, and the stop loss comes at once: sold on the next look", wait == 3 and qty(sells()) == [150, 150] and pos()["exit_reason"] == "stop" and pos()["status"] == "CLOSED", (wait, qty(sells()), pos()))
    for lag, most in ((4, 6), (20, 24)):
        start(SML, SMOC)
        say(SMOC, smoc())
        price(N252, 216)
        go(12)
        say(SML, sml(25200, above="ABOVE 215", targets="245/250/260++", name="NIFTY"))
        ANGEL.lag = lag
        go(1)
        price(N252, 231)
        wait = until_sold(1)
        check(f"{lag} s late after a second purchase of the contract: the exit waits, and goes out by itself when the book is right (within {most} s)", wait is not None and 3 < wait <= most and qty(sells()) == [65], (wait, qty(sells()), rows("open")))
        ANGEL.lag = 0
        go(12)
        check(f"{lag} s: afterwards nothing is marked", [(p["channel"], p["reconcile_status"]) for p in rows("open")] in ([(SML, "ok")], [(SML, None)]), rows("open"))


@scenario("Angel's position book cannot be read")
def _():
    bought(EXPERT, expert(), IND, 143)
    ANGEL.down = {"positions"}
    go(20)
    check("nothing is decided without it", orders("SELL") == [] and pos()["status"] == "OPEN" and pos()["reconcile_status"] != "mismatch", pos())
    price(IND, 119)
    go(2)
    check("the stop loss waits for it: two looks, no order", sells() == [], sells())
    go(2)
    check("6 seconds later it sells without it, once", qty(sells()) == [150] and pos()["status"] == "CLOSED", (qty(sells()), pos()["status"]))


@scenario("The Option Live desk holds the same contract")
def _():
    other = {"_id": "OL-1", "book": "AX-03|NIFTY", "acct": "AX-03", "mkt": "NIFTY", "status": "OPEN", "leg": "BUY", "lots": 2, "qty": 130, "qty_open": 130, "opened_on": DAY,
             "contract": BOOK[N252], "entry": {"order_id": "X9"}, "exit_orders": [], "exit_working": False, "entry_price": 200.0, "underlying": "NIFTY"}
    start(SMOC)
    DB["option_live_positions"].docs.append(bson(other))
    ANGEL.by_hand(N252, 130, "BUY", 200)
    say(SMOC, smoc())
    price(N252, 216)
    go(15, sec=3)
    p = pos()
    check("Angel holds 195 = 65 here + 130 there: no mismatch", p["status"] == "OPEN" and p["reconcile_status"] != "mismatch", (p["status"], p["reconcile_status"], p["reconcile_note"]))
    price(N252, 231)
    go(3)
    check("only its own 65 are sold", qty(sells()) == [65] and pos()["status"] == "CLOSED" and ANGEL.net()[N252] == 130, (qty(sells()), pos()["status"], ANGEL.net()))


@scenario("Two channels hold the same contract")
def _():
    start(SML, SMOC)
    say(SMOC, smoc())
    say(SML, sml(25200, above="ABOVE 215", targets="245/250/260++", name="NIFTY"))
    price(N252, 216)
    go(15, sec=3)
    check("two positions of 65, no mismatch", qty(buys()) == [65, 65] and [p["reconcile_status"] for p in rows("open")].count("mismatch") == 0, (qty(buys()), rows("open")))
    price(N252, 231)
    go(3)
    check("the first channel's target sells its own 65 only", qty(sells()) == [65] and pos(channel=SMOC)["status"] == "CLOSED" and pos(channel=SML)["status"] == "OPEN", qty(sells()))
    price(N252, 246)
    go(12, sec=3)
    check("the second one is sold at its own target", qty(sells()) == [65, 65] and pos(channel=SML)["status"] == "CLOSED", (qty(sells()), pos(channel=SML)["status"]))


@scenario("Positions of an earlier day")
def _():
    bought()
    clock("09:16", "2027-01-05")
    ANGEL.orders, ANGEL.trades, ANGEL.moves = [], [], []
    price(S82, 501)
    go(4)
    p = pos()
    check("no order for yesterday's position: Angel closed it at 3:20 PM", sells() == [], sells())
    check("closed in the books only, marked for the contract note", p["status"] == "CLOSED" and p["reconcile_note"], p)
    start(SML)
    say(SML, sml())
    price(S82, 472)
    ANGEL.mode = "open"
    go(1)
    clock("09:16", "2027-01-05")
    ANGEL.orders = []
    go(4)
    check("yesterday's open purchase: nothing is sent, nothing stays open", len(orders()) == 1 and rows("open") == [], (orders(), rows("open")))


# ══ 7. the channels' pages ════════════════════════════════════════════════════════════════════════════════════════


@scenario("A channel's page cannot be read")
def _():
    start(SML, SMOC)
    say(SMOC, smoc())
    price(N252, 216)
    go(3)
    TG.down[SMOC] = TimeoutError("timed out")
    say(SML, sml())
    price(S82, 472)
    go(3)
    check("the other channel's call is bought", len(buys(S82)) == 1, buys())
    price(N252, 231)
    go(3)
    check("the position of the unreadable channel is still sold at its target", len(sells(N252)) == 1, sells())
    check("the same code number in both markets: each has its own price", (pos(channel=SMOC)["entry_price"], pos(channel=SML)["entry_price"]) == (216.5, 472.5), [p["entry_price"] for p in rows()])
    go(30, sec=4)
    s = run(TL.summary())
    c = {x["channel"]: x["read"] for x in s["channels"]}
    check("the page says which channel cannot be read", c[SMOC]["ok"] is False and c[SMOC]["error"] and c[SML]["ok"] is True, c)
    check("and warns, as the channel is ON", any("SMOC" in w or "SHARE MARKET" in w.upper() for w in s["warnings"]), s["warnings"])
    for what, page in (("an empty answer", " "), ("another page", "<html><body>If you have Telegram, you can contact the channel right away.</body></html>")):
        TG.down[SMOC] = page
        go(1)
        c = next(x for x in run(TL.summary())["channels"] if x["channel"] == SMOC)["read"]
        check(f"{what}: also counted as unreadable", c["ok"] is False, c)
    TG.down.clear()
    go(1)
    check("readable again", next(x for x in run(TL.summary())["channels"] if x["channel"] == SMOC)["read"]["ok"] is True)


@scenario("Thirty posts between two looks")
def _():
    for what in ("the next look", "after a restart", "the older page cannot be read at first"):
        start(SML)
        price(S82, 472)
        CLOCK["t"] += timedelta(seconds=600)
        ids = [say(SML, sml() if i == 4 else f"Good morning number {i}", ago=100 - i) for i in range(30)]
        if what == "after a restart":
            restart()
        TG.old_down = int(what.startswith("the older"))
        TG.looks.clear()
        go(3)
        check(f"{what}: the fifth of the thirty is found and bought once", call(SML, ids[4]).get("status") == "ordered" and len(buys()) == 1, (call(SML, ids[4]), len(buys())))
        check(f"{what}: one older page is asked for, not more", TG.looks[SML] == 4 + int(what.startswith("the older")), TG.looks[SML])


@scenario("An older copy of the page comes after a newer one")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(1)
    old = TG.page(SML)
    edit(SML, n, sml(above="ABOVE 480", targets="510/550/600++"))
    go(1)
    price(S82, 472)
    TG.stale[SML] = old
    go(3)
    check("470 was corrected to 480; the old copy does not bring 470 back: 472 buys nothing", orders() == [], (orders(), call(SML, n)))
    start(SML)
    say(SML, sml())
    price(S82, 472)
    old = TG.page(SML)
    go(3)
    say(SML, "Good morning")
    go(1)
    TG.stale[SML] = old
    go(3)
    check("an old copy without the newest post: no second order", len(orders()) == 1, orders())


@scenario("How often the channels are read")
def _():
    start(SML)
    TG.looks.clear()
    for _ in range(120):
        CLOCK["t"] += timedelta(seconds=1)
        run(TL.read_channels())
    check("ON: every 4 seconds; OFF: every 30 seconds", 24 <= TG.looks[SML] <= 31 and all(4 <= TG.looks[c] <= 5 for c in (SMOC, EXPERT, HDFC)), dict(TG.looks))


@scenario("Edited posts")
def _():
    start(SML)
    n = say(SML, "BUY SENSEX 82000 CE ABOVE\nTARGET-500/550/600++")
    price(S82, 472)
    go(2)
    check("without a price: no order", orders() == [] and call(SML, n).get("status") in (None, "refused"), (orders(), call(SML, n)))
    edit(SML, n, sml())
    go(2)
    check("the channel puts the price in: bought once", len(buys()) == 1 and call(SML, n).get("status") == "ordered", (buys(), call(SML, n)))
    for t in (sml(above="ABOVE 475"), sml(82100), sml() + "\nALL TARGETS DONE"):
        edit(SML, n, t)
        go(3)
    check("edited three times after the purchase: no second purchase", len(buys()) == 1, buys())
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    edit(SML, n, sml(above="ABOVE 480", targets="510/550/600++"))
    go(1)
    price(S82, 472)
    go(3)
    check("edited while it waits, 470 to 480: 472 is not enough now", orders() == [], orders())
    price(S82, 481)
    go(3)
    check("481 is; its targets are the new ones", len(buys()) == 1 and [x["target"] for x in pos()["parts"] if x["lots"]] == [510], (buys(), pos().get("parts")))
    n = bought()
    edit(SML, n, sml(targets="490/550/600++", sl=440))
    go(2)
    p = pos()
    check("target and stop loss corrected after the purchase (500 to 490, 440): the position follows", (p["parts"][0]["target"], p["stop"], p["stop_source"]) == (490, 440, "call"), (p["parts"], p["stop"], p["stop_source"]))
    edit(SML, n, "gone")
    price(S82, 490.5)
    go(3)
    check("the post is emptied after the purchase: the position still has its exit", len(sells()) == 1 and len(buys()) == 1, orders())


@scenario("A call that the channel deletes before its price comes")
def _():
    start(SML)
    n = say(SML, sml())
    say(SML, "Wait for the levels")
    price(S82, 460)
    go(2)
    TG.posts[SML] = [p for p in TG.posts[SML] if p["id"] != n]
    go(2)
    price(S82, 472)
    go(3)
    check("no order; the page says why", orders() == [] and call(SML, n)["status"] == "missed" and "deleted" in call(SML, n)["reason"], (orders(), call(SML, n)))
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    gone = TG.posts[SML].pop()
    go(2)
    TG.posts[SML].append(gone)
    go(1)
    price(S82, 472)
    go(2)
    check("the post is missing on two looks only (an older copy of the page): the call lives on", len(buys()) == 1, call(SML, n))
    bought()
    TG.posts[SML].pop()
    go(5)
    price(S82, 501)
    go(3)
    check("deleted after the purchase: the position keeps its exits", len(sells()) == 1 and pos()["exit_reason"] == "target", pos())


@scenario("An older post that is changed into a call")
def _():
    start(SML)
    n = say(SML, "SENSEX UPDATE SOON")
    price(S82, 472)
    go(2)
    CLOCK["t"] += timedelta(seconds=TL.EDIT_MAX_AGE_S + 60)
    edit(SML, n, sml())
    go(4)
    check("more than half an hour later: refused, no order", orders() == [] and call(SML, n)["status"] == "refused", (orders(), call(SML, n)))
    start(SML)
    n = say(SML, "SENSEX UPDATE SOON")
    price(S82, 472)
    go(2)
    edit(SML, n, sml())
    go(4)
    check("within half an hour: a call", len(buys()) == 1, call(SML, n))
    start(SML)
    CLOCK["t"] += timedelta(seconds=7200)
    n = say(SML, sml(), ago=3600)
    price(S82, 472)
    go(3)
    check("a call that is first seen an hour late (Telegram was down) is no changed post", len(buys()) == 1, call(SML, n))
    start(HDFC)
    price(N253, 91.5)
    CLOCK["t"] += timedelta(seconds=7200)
    n = say(HDFC, hdfc(), ago=1800)
    go(3)
    check("'at 87.80' first seen half an hour late: not at the market's 91.50 any more", orders() == [] and call(HDFC, n)["status"] == "waiting", (orders(), call(HDFC, n)))
    price(N253, 87)
    go(2)
    check("but at 87.80 or cheaper", len(buys()) == 1, orders())


@scenario("The same strike of two expiry days")
def _():
    start(HDFC)
    a, b = say(HDFC, hdfc()), say(HDFC, hdfc(at=262, target=340, sl=200, day="12 Jan 2027"))
    price(N253, 88), price("NIFTY12JAN2725300CE", 262)
    go(4)
    check("two calls, two purchases", [call(HDFC, x)["status"] for x in (a, b)] == ["ordered"] * 2 and len(buys(N253)) == len(buys("NIFTY12JAN2725300CE")) == 1, [call(HDFC, x) for x in (a, b)])
    c = say(HDFC, hdfc())
    go(3)
    check("the first one again while it is held: refused as a repeat", call(HDFC, c)["status"] == "refused" and len(buys()) == 2, call(HDFC, c))


@scenario("Stop all at every moment of a purchase")
def _():
    left = []
    for k in range(40):
        start(SML)
        say(SML, sml())
        price(S82, 460)
        go(1)
        price(S82, 472)
        CLOCK["t"] += timedelta(seconds=3)

        async def stop():
            for _ in range(k):
                await asyncio.sleep(0)
            await TL.close_all(switch_off=True)

        async def both():
            await asyncio.gather(TL.tick(), stop())

        run(both())
        go(5)
        if ANGEL.net().get(S82, 0) or rows("open") or len(buys()) > 1:
            left.append((k, ANGEL.net(), [p["status"] for p in rows()]))
    check("pressed at 40 different moments: nothing stays open, nothing is bought after it", left == [], left)


@scenario("Angel closes what is left after 3:30 PM")
def _():
    bought()
    clock("15:13")
    ANGEL.mode = "refuse"
    go(3)
    clock("15:31")
    ANGEL.by_hand(S82, 25, "SELL", 455)
    for _ in range(25):
        go(1)
    p = pos()
    check("booked at Angel's own price, without an order after 3:18 PM", p["status"] == "CLOSED" and p["exit_price"] == 455 and p["exit_reason"] == "broker_squared_off", p)


@scenario("A page that fails is read again sooner once, then slower")
def _():
    start(SML)
    TG.down[SML] = TimeoutError("timed out")
    at, t0 = [], CLOCK["t"]
    for _ in range(60):
        CLOCK["t"] += timedelta(seconds=1)
        n = TG.looks[SML]
        run(TL.read_channels())
        if TG.looks[SML] > n:
            at.append(round((CLOCK["t"] - t0).total_seconds()))
    gaps = [b - a for a, b in zip(at, at[1:])]
    check("after 1, 4, 8 and then every 15 seconds", gaps[:5] == [1, 4, 8, 15, 15], gaps)
    TG.down.clear()
    CLOCK["t"] += timedelta(seconds=15)
    run(TL.read_channels())
    n = TG.looks[SML]
    for _ in range(12):
        CLOCK["t"] += timedelta(seconds=1)
        run(TL.read_channels())
    check("readable again: every 4 seconds", TG.looks[SML] - n == 3, TG.looks[SML] - n)


# ══ what the two reviews of 1 Jan 2027 found ══════════════════════════════════════════════════════════════════════


@scenario("Sold by hand, and the next look at the position book fails")
def _():
    for what in ("cannot be read", "comes back empty", "answers once a second"):
        bought()
        ANGEL.by_hand(S82, 25, "SELL", 490)
        price(S82, 501)
        if what == "answers once a second":
            ANGEL.one_a_second = True
        go(1)
        real = ANGEL.broker_positions

        async def empty():
            return []
        if what == "cannot be read":
            ANGEL.down = {"positions"}
        elif what == "comes back empty":
            ANGEL.broker_positions = empty
        go(6)
        ANGEL.down, ANGEL.broker_positions = set(), real
        go(4)
        check(f"it {what}: no sale, booked at the owner's 490", sells() == [] and (pos()["status"], pos()["exit_price"]) == ("CLOSED", 490), (sells(), pos()))
    bought()
    ANGEL.by_hand(S82, 25, "SELL", 490)
    ANGEL.down = {"positions"}
    price(S82, 501)
    go(2)
    ANGEL.down = set()
    go(4)
    check("not readable from the first exit on, for two looks: no sale either", sells() == [] and pos()["exit_price"] == 490, (sells(), pos()))
    bought()
    ANGEL.by_hand(S82, 25, "SELL", 490)
    ANGEL.one_a_second = True
    price(S82, 489)
    run(TL.request_close(pos()["id"]))
    go(4)
    check("Close on the page after a sale by hand: no second sale", sells() == [] and pos()["status"] == "CLOSED", (sells(), pos()))


@scenario("Angel answers the sale after 30 seconds of silence")
def _():
    bought()
    price(S82, 501)
    post, held = ANGEL._post, []

    async def slow(path, p):
        if path.endswith("placeOrder") and p["transactiontype"] == "SELL" and not held:
            held.append(dict(p))
            CLOCK["t"] += timedelta(seconds=30)
            raise TimeoutError("read timed out")
        return await post(path, p)
    ANGEL._post = slow
    go(2)
    check("given up after 30 s, not in the order book: no second sale yet", len(held) == 1 and sells() == [], sells())
    CLOCK["t"] += timedelta(seconds=5)
    run(post("x/placeOrder", held[0]))             # only now the exchange works it off
    go(4)
    check("found by its tag: one sale, flat, closed", len(sells()) == 1 and ANGEL.net()[S82] == 0 and (pos()["status"], pos()["exit_reason"]) == ("CLOSED", "target"), (sells(), pos()))


@scenario("The prices of one exchange are missing")
def _():
    start(SML, EXPERT)
    say(EXPERT, expert())
    price(IND, 143)
    go(3)
    say(SML, sml())
    price(S82, 460)
    go(2)
    real = ANGEL.full_quote

    async def half(req):
        if "BFO" in req:
            raise AngelAPIError("Angel returned non-JSON (502)")
        return await real(req)
    ANGEL.full_quote = half
    price(IND, 119)
    go(3)
    check("BSE does not answer: the NSE position is sold at its stop loss all the same", qty(sells(IND)) == [150] and pos(channel=EXPERT)["exit_reason"] == "stop", (orders(), pos(channel=EXPERT)))
    bought()
    clock("15:11")
    go(1)
    ANGEL.down = {"quotes"}
    clock("15:12")
    go(3)
    check("no prices at all at 3:12 PM: sold a little under the last one it saw", len(sells()) == 1 and pos()["status"] == "CLOSED" and limit(sells()[0]) == 434.2, (sells(), pos()))


@scenario("The first seconds of the day: no buyer or no seller yet")
def _():
    start(SMOC, EXPERT, hm="09:05")
    a = say(SMOC, smoc(good="GOOD ABOVE @150", targets="170/190++"))
    b = say(EXPERT, expert())
    ANGEL.quotes[N252] = {"ltp": 152.0, "bid": None, "ask": None}
    ANGEL.quotes[IND] = {"ltp": 145.0, "bid": None, "ask": 105.0}
    go(1)
    clock("09:15", sec=1)
    go(3)
    check("yesterday's last price, an empty or one-sided book: nothing is bought", orders() == [], orders())
    price(N252, 100), price(IND, 105)
    go(2)
    check("the market opens lower: both calls wait", [call(SMOC, a)["status"], call(EXPERT, b)["status"]] == ["waiting"] * 2 and orders() == [], (call(SMOC, a), call(EXPERT, b)))
    price(IND, 143)
    go(2)
    check("their price comes: bought", len(buys(IND)) == 1, orders())
    start(EXPERT, hm="09:05")
    n = say(EXPERT, expert())
    ANGEL.quotes[IND] = {"ltp": 40.0, "bid": None, "ask": None}
    clock("09:15", sec=1)
    go(2)
    check("an old last price far off: the call is not given up, and not moved to the next month", call(EXPERT, n)["status"] == "waiting", call(EXPERT, n))
    price(IND, 143)
    go(2)
    check("bought in this month when its price is there", len(buys(IND)) == 1, orders())
    start(SML, hm="09:13")
    say(SML, sml())
    ANGEL.quotes[S82] = {"ltp": 475.0, "bid": 200.0, "ask": 480.0, "trade_time": "01-Jan-2027 15:29:59"}
    clock("09:15", sec=1)
    go(2)
    check("buyers at 200, sellers at 480, the last trade is of 1 Jan: not 'above 470'", orders() == [], orders())
    ANGEL.quotes[S82] = {"ltp": 475.0, "bid": 474.5, "ask": 475.5, "trade_time": "04-Jan-2027 09:15:20"}
    go(2)
    check("a trade of today: bought", len(buys()) == 1, orders())


@scenario("The channel corrects its call while the order is on its way")
def _():
    other = "SENSEX2710782100CE"
    wrong, unstopped = [], []
    for k in range(0, 60, 2):
        for new in (dict(strike=82100), dict(sl=450)):
            start(SML)
            n = say(SML, sml())
            price(S82, 460), price(other, 472), price("SENSEX2711482100CE", 800)
            go(1)
            price(S82, 472)
            edit(SML, n, sml(**new))
            CLOCK["t"] += timedelta(seconds=3)

            async def read():
                for _ in range(k):
                    await asyncio.sleep(0)
                await TL.read_channels(force=True)

            async def both():
                await asyncio.gather(TL.tick(), read())
            run(both())
            go(3)
            c, held = call(SML, n), [p for p in rows("open")]
            if "strike" in new and not (len(held) == 1 and (held[0]["tradingsymbol"] == other or held[0]["desk_note"])):
                wrong.append((k, c["strike"], [(p["tradingsymbol"], p["status"]) for p in rows()]))
            if "sl" in new and not (len(held) == 1 and held[0]["stop"] == 450):
                unstopped.append((k, c["stop"], [(p["status"], p["stop"]) for p in rows()]))
    check("another strike, at 30 moments of a purchase: the new one is bought, or the page warns", wrong == [], wrong)
    check("a stop loss added at 30 moments of a purchase: the position always has it", unstopped == [], unstopped)
    n = bought()
    edit(SML, n, sml(82100))
    go(2)
    w = run(TL.summary())["warnings"]
    check("another strike after the purchase: the position stays, with a warning", pos()["status"] == "OPEN" and len(orders()) == 1 and any("82100" in x for x in w), (pos(), w))


@scenario("The channel changes its call while the purchase is not filled")
def _():
    other = "SENSEX2710782100CE"

    def unfilled():
        start(SML)
        n = say(SML, sml())
        price(S82, 472), price(other, 471), price("SENSEX2711482100CE", 800)
        ANGEL.next = ["open"]
        go(2)
        return n
    n = unfilled()
    edit(SML, n, sml(82100))
    go(4)
    check("another strike: the old order is cancelled at once, the new contract is bought", len(cancels()) == 1 and [p["tradingsymbol"] for p in buys()] == [S82, other] and pos(status="OPEN")["tradingsymbol"] == other, (orders(), rows()))
    n = unfilled()
    edit(SML, n, "IGNORE THIS CALL")
    go(14)
    check("taken back: cancelled, nothing else is bought", len(cancels()) == 1 and len(buys()) == 1 and rows("open") == [] and call(SML, n)["status"] == "missed", (orders(), call(SML, n)))
    n = unfilled()
    say(SML, "SL-440", re=n)
    go(16)
    p = pos(status="OPEN")
    check("a new stop loss of 440: cancelled after 30 s, bought again, with that stop loss", len(buys()) == 2 and p.get("stop") == 440, (orders(), rows()))
    n = unfilled()
    say(SML, "SL-480", re=n)
    go(14)
    check("a new stop loss above the entry price: cancelled, the call is over", len(buys()) == 1 and rows("open") == [] and call(SML, n)["status"] == "missed", (orders(), call(SML, n)))
    for k in range(0, 24):
        n = unfilled()
        go(9)
        pid = pos()["id"]
        CLOCK["t"] += timedelta(seconds=3)

        async def press():
            for _ in range(k):
                await asyncio.sleep(0)
            try:
                await TL.request_close(pid)
            except TL.TelegramLiveError:
                pass

        async def both():
            await asyncio.gather(TL.tick(), press())
        run(both())
        go(3)
        if len(buys()) != 1 or rows("open"):
            check(f"Close at moment {k} of the cancel: not bought again", False, (orders(), rows(), call(SML, n)))
            break
    else:
        check("Close at 24 moments of the cancel: never bought again", True)
    n = unfilled()
    run(TL.set_channel(SML, on=False))
    CLOCK["t"] += timedelta(seconds=5)
    run(TL.set_channel(SML, on=True))
    go(14)
    check("switched OFF and ON meanwhile: a call older than the switch-on is not bought again", len(buys()) == 1 and call(SML, n)["status"] == "off", (orders(), call(SML, n)))


@scenario("A new stop loss that does not fit, while the call waits")
def _():
    for sl, status in (("SL-540", "missed"), ("SL-470", "missed"), ("SL-44", "waiting")):
        start(SML)
        n = say(SML, sml())
        price(S82, 460)
        go(1)
        say(SML, sl, re=n)
        go(1)
        c = call(SML, n)
        check(f"{sl} for 'above 470': {status}, no order", c["status"] == status and c["stop"] is None and orders() == [], c)
    price(S82, 472)
    go(2)
    check("the one that is far too low is not taken over", len(buys()) == 1 and pos()["stop_source"] == "desk", pos())


@scenario("The owner traded the same contract earlier in the day")
def _():
    start(SML)
    ANGEL.by_hand(S82, 25, "BUY", 300)
    ANGEL.by_hand(S82, 25, "SELL", 310)
    CLOCK["t"] += timedelta(seconds=1200)
    say(SML, sml())
    price(S82, 472)
    go(3)
    ANGEL.by_hand(S82, 25, "SELL", 490)
    price(S82, 490)
    go(15)
    check("the desk's lot closed by hand at 490: booked at 490, not at the average with 310", (pos()["status"], pos()["exit_price"]) == ("CLOSED", 490), pos())
    start(SML)
    ANGEL.by_hand(S82, 25, "BUY", 300)
    ANGEL.by_hand(S82, 25, "SELL", 310)
    CLOCK["t"] += timedelta(seconds=1200)
    ANGEL.lag = 15
    say(SML, sml())
    price(S82, 472)
    go(6)
    ANGEL.lag = 0
    price(S82, 501)
    go(4)
    check("the book runs 15 s late after the purchase: the morning's sale is not taken for ours, the target sells", len(sells()) == 1 and (pos()["status"], pos()["exit_price"]) == ("CLOSED", 500.5), (sells(), pos()))


@scenario("Two channels in one contract, and the owner closes one lot by hand")
def _():
    start(SML, SMOC)
    say(SMOC, smoc())
    say(SML, sml(25200, above="ABOVE 215", targets="245/250/260++", name="NIFTY", sl=205))
    price(N252, 216)
    go(5)
    ANGEL.next = ["open"]
    price(N252, 231)
    go(1)
    ANGEL.by_hand(N252, 65, "SELL", 231)
    price(N252, 204)
    go(12)
    check("one sale was still open at that moment: never more sold than the account holds", ANGEL.net()[N252] == 0 and rows("open") == [], (orders(), ANGEL.net(), rows()))


@scenario("The Option Live desk's lot, or ours, is closed by hand")
def _():
    def both_hold(lots=1):
        start(SMOC, lots=lots)
        DB["option_live_positions"].docs.append(bson({"_id": "OL-1", "status": "OPEN", "leg": "BUY", "qty": 130, "qty_open": 130, "opened_on": DAY, "contract": BOOK[N252],
                                                      "entry": {"order_id": "X9"}, "exit_orders": [], "exit_working": False}))
        ANGEL.by_hand(N252, 130, "BUY", 200)
        say(SMOC, smoc())
        price(N252, 216)
        go(4)
    for wait in (4, 30):
        both_hold()
        ANGEL.by_hand(N252, 130, "SELL", 214)
        go(wait)
        check(f"its 130 are gone for {wait * 3} s: our 65 stay as they are", (pos()["status"], pos()["reconcile_status"] != "mismatch", sells()) == ("OPEN", True, []), pos())
        price(N252, 231)
        go(3)
        check("and are sold at their target, nothing else", qty(sells()) == [65] and pos()["exit_reason"] == "target" and ANGEL.net()[N252] == 0, (orders(), pos()))
    both_hold()
    ANGEL.by_hand(N252, 65, "SELL", 214)
    go(8)
    check("65 are gone: not booked in the first seconds, it may be a sale of that desk whose reply is not there yet", pos()["status"] == "OPEN" and sells() == [], pos())
    go(20)
    check("then they were ours: booked at the owner's price, the other desk's 130 stay", sells() == [] and (pos()["status"], pos()["exit_price"]) == ("CLOSED", 214) and ANGEL.net()[N252] == 130, (orders(), pos()))
    both_hold(lots=2)
    ANGEL.by_hand(N252, 65, "SELL", 214)
    go(28)
    check("one of our two lots: booked, the other one goes on", (pos()["status"], pos()["qty_open"], len(pos()["exits"])) == ("OPEN", 65, 1), pos())
    price(N252, 231)
    go(3)
    check("and is sold at its target", qty(sells()) == [65] and ANGEL.net()[N252] == 130, (orders(), pos()))
    both_hold(lots=2)
    ANGEL.by_hand(N252, 195, "SELL", 214)
    go(28)
    check("its 130 and one of ours: this desk keeps the 65 that are left, so that somebody sells them", (pos()["status"], pos()["qty_open"]) == ("OPEN", 65), pos())
    price(N252, 231)
    go(3)
    check("and nothing is left over", qty(sells()) == [65] and ANGEL.net()[N252] == 0, (orders(), pos()))
    both_hold()
    ANGEL.moves.append((CLOCK["t"], N252, -65))
    go(30)
    check("65 less, and no sale of them in Angel's trade book: nothing is marked, there is enough for this desk", pos()["status"] == "OPEN" and pos()["reconcile_status"] != "mismatch", pos())
    looks = ANGEL.reads["trades"]
    go(20)
    check("and it is not asked for at every look", ANGEL.reads["trades"] - looks <= 3, ANGEL.reads["trades"] - looks)


@scenario("3:00 PM passes, Main Control pauses, 'Book profit' is not followed")
def _():
    start(SML, hm="14:59")
    say(SML, sml())
    price(S82, 460)
    go(1)
    price(S82, 472)
    clock("14:59", sec=52)
    funds = ANGEL.funds

    async def slow():
        CLOCK["t"] += timedelta(seconds=12)
        return await funds()
    ANGEL.funds = slow
    go(2)
    check("Angel is slow at 2:59:55 PM: no purchase after 3:00 PM", orders() == [], orders())
    start(SML)
    run(switches.set_module(TL.DESK, False))
    live(120)
    n = say(SML, sml(), ago=20)                    # the desk is down when it is posted
    live(70)
    restart()
    run(switches.set_module(TL.DESK, True))
    price(S82, 472)
    live(90)
    check("posted while Main Control had the module off, then a restart: no order", orders() == [], (orders(), call(SML, n)))
    n = bought(SMOC, smoc(), N252, 216, follow=False)
    say(SMOC, "BOOK FULL PROFITS", re=n)
    go(2)
    run(TL.set_channel(SMOC, follow_exits=True))
    go(2)
    restart()
    go(3)
    check("'Book profit' came while the switch for it was off; switched on later, then a restart: the old message does not sell", sells() == [] and pos()["status"] == "OPEN", (sells(), pos()))
    say(SMOC, "BOOK FULL PROFITS", re=n)
    go(3)
    check("a new one does", len(sells()) == 1 and pos()["exit_reason"] == "channel_exit", (sells(), pos()))


@scenario("HDFC SKY: 'Book Profit' of another call for the same contract")
def _():
    start(HDFC)
    say(HDFC, hdfc(at=99, target=170, sl=60))
    price(N253, 99)
    go(3)
    say(HDFC, hdfc_book(at=101.0, was=87.8))
    go(3)
    check("issued at 87.80, ours was at 99: not ours", sells() == [] and pos()["status"] == "OPEN", (sells(), pos()))
    say(HDFC, hdfc_book(at=103.0, was=99))
    go(3)
    check("issued at 99: sold", len(sells()) == 1 and pos()["exit_reason"] == "channel_exit", (sells(), pos()))
    start(HDFC)
    price("NIFTY25JAN2725300CE", 88)
    say(HDFC, hdfc(day="26 Jan 2027"))
    go(3)
    say(HDFC, hdfc_book(day="26 Jan 2027"))
    go(3)
    check("both name 26 January, a holiday; Angel's contract ends on the 25th: followed", len(sells()) == 1 and pos()["exit_reason"] == "channel_exit", (orders(), pos()))


@scenario("Corrections of calls that were refused, and into a repeat")
def _():
    start(SML)
    n = say(SML, sml(84000))
    price("SENSEX2710784000CE", 20), price("SENSEX2711484000CE", 60)
    go(2)
    check("84000 costs 20, the call says 470: refused", call(SML, n)["status"] == "refused" and orders() == [], call(SML, n))
    edit(SML, n, sml())
    price(S82, 472)
    go(2)
    check("corrected to 82000: bought", len(buys(S82)) == 1, (orders(), call(SML, n)))
    m = say(SML, sml(82100, above="ABOVE 400", targets="430/460"))
    go(1)
    edit(SML, m, sml())
    go(3)
    check("another call, changed into the one that is already held: no second position", len(buys()) == 1 and call(SML, m)["status"] == "refused", (orders(), call(SML, m)))


@scenario("Angel answers vaguely")
def _():
    start(SML)
    say(SML, sml())
    price(S82, 472)
    post, first = ANGEL._post, []

    async def vague(path, p):
        r = await post(path, p)
        if path.endswith("placeOrder") and not first:
            first.append(1)
            raise AngelAPIError("Angel error: Something Went Wrong, Please Try After Sometime")
        return r
    ANGEL._post = vague
    go(3)
    check("'Something went wrong', but the order exists: it is found and managed", len(buys()) == 1 and pos()["status"] == "OPEN", (orders(), pos()))
    for late in (1, 9):
        start(SML)
        say(SML, sml())
        price(S82, 472)
        book, looks = ANGEL.order_book, []

        async def no_average():
            looks.append(1)
            return [{**o, "averageprice": "0.00"} if len(looks) <= late else o for o in await book()]
        ANGEL.order_book = no_average
        go(6)
        want = 472.5 if late == 1 else 481.95
        check(f"no average price on the first {late} looks: " + ("the right one a moment later" if late == 1 else "after 6 s the order's limit"), pos()["status"] == "OPEN" and pos()["entry_price"] == want, pos())


@scenario("One damaged record does not stop the others")
def _():
    bought(EXPERT, expert(), IND, 143)
    DB["telegram_live_positions"].docs.append({"_id": "TL-broken", "status": "OPEN", "qty_open": 65, "opened_on": DAY, "channel": SML})
    price(IND, 119)
    go(4)
    check("the other position is sold at its stop loss", qty(sells()) == [150] and next(p for p in rows() if p["channel"] == EXPERT)["status"] == "CLOSED", orders())
    s, d = run(TL.summary()), run(TL.daily())
    check("the page still works", len(s["open_positions"]) == 1 and len(d) == 1, (s["open_positions"], d))
    DB["telegram_live_positions"].docs[:] = [d for d in DB["telegram_live_positions"].docs if d["_id"] != "TL-broken"]


@scenario("Telegram asks for a pause")
def _():
    start(SML)
    spec = importlib.util.spec_from_file_location("fetching", TL.__file__)
    two = sys.modules["fetching"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(two)
    two._mono = TL._mono
    asked = []

    class Web:
        is_closed, status, head = False, 429, {"retry-after": "45"}

        async def get(self, url, params=None):
            asked.append((url, params))
            return types.SimpleNamespace(status_code=self.status, headers=self.head, text="x")
    two._http = Web()
    try:
        run(two.fetch_page(SML))
        check("429 is an error", False)
    except two.TelegramLiveError as exc:
        check("429 is an error", "pause" in str(exc), exc)
    due = []
    for k in range(60):
        CLOCK["t"] += timedelta(seconds=1)
        due.append(two._read_due(SML, True))
    check("no channel is asked for the 45 seconds Telegram names, then again", due.index(True) == 44 and "before" in asked[0][1], (due.index(True) if True in due else None, asked))


@scenario("Angel's list of contracts is not there")
def _():
    start(SML)
    LISTS.ready = False
    n = say(SML, sml())
    price(S82, 472)
    go(3)
    s = run(TL.summary())
    check("no order", orders() == [], orders())
    check("the page shows it, with a warning", s["contracts"]["ok"] is False and s["warnings"], (s["contracts"], s["warnings"]))
    LISTS.ready = True
    go(3)
    check("the list comes: the waiting call is bought", len(buys()) == 1, call(SML, n))


# ══ 8. what the page gets ═════════════════════════════════════════════════════════════════════════════════════════

KEYS = {
    "summary": "desk account segments contracts channels open_positions calls totals warnings",
    "desk": "main_control_on now_ist session in_session trading_day entry_cutoff square_off exit_last order_type product max_lots max_above_pct tick_s read_on_s read_off_s angel_configured last_tick last_notes held",
    "account": "ok available net utilised m2m_realized m2m_unrealized at", "segments": "nse_fo bse_fo checked_at error", "contracts": "ok day loaded_at count error",
    "channel": "channel title url about stop_note on lots max_lots follow_exits on_since setting_updated_at read real paper", "read": "ok at error last_post_at posts_today calls_today",
    "real": "trades wins win_rate net_pnl fees capital return_pct days today_net today_trades open unrealized", "totals": "net_pnl today_net trades wins open unrealized on",
    "position": "id channel channel_title post_id post_url status leg tradingsymbol exchange underlying expiry strike option_type lots lot_size qty qty_open call stop stop_source parts entry_price entry_limit "
                "entry_order_id entry_state entry_status exit_price exit_reason exit_working exit_attempts last_exit_error exits ltp ltp_at unrealized_pnl booked_pnl gross_pnl fees realized_pnl premium money_check "
                "void_reason reconcile_status reconcile_note close_requested stop_note posted_at seen_at opened_at filled_at closed_at opened_on closed_on",
    "position.call": "ek entry targets stop text", "part": "target lots qty sold price", "exit": "at qty price reason", "day": "date trades wins net_pnl fees by_channel",
    "call": "id channel channel_title post_id post_url posted_at seen_at text status reason underlying strike option_type expiry tradingsymbol ek entry targets stop notes last_price position_id",
    "setting": "channel on lots follow_exits on_since updated_at"}


@scenario("The channel changes its post and changes it back")
def _():
    other = "SENSEX2710782100CE"
    start(SML)
    n = say(SML, sml())
    price(S82, 460), price(other, 390), price("SENSEX2711482100CE", 800)
    go(1)
    edit(SML, n, sml(82100, above="ABOVE 400", targets="430/460"))
    go(1)
    edit(SML, n, sml())
    price(other, 402)
    go(2)
    check("82000, then 82100, then 82000 again: while the page shows the earlier text, 82100 is not bought", orders() == [], orders())
    go(3)
    price(S82, 472)
    go(3)
    check("after three looks it counts: 82000 is bought, once", [p["tradingsymbol"] for p in orders()] == [S82], orders())
    for cancel in (True, False):
        start(SML)
        n = say(SML, sml())
        price(S82, 472), price(other, 402), price("SENSEX2711482100CE", 800)
        ANGEL.mode, ANGEL.down = "open", set() if cancel else {"cancel"}
        go(2)
        edit(SML, n, sml(82100, above="ABOVE 400", targets="430/460"))
        go(1)
        edit(SML, n, sml(targets="505/550/600/700"))
        go(1)
        ANGEL.mode, ANGEL.down = "complete", set()
        go(14)
        p = pos(status="OPEN")
        check(f"the same while the order is open ({'it is cancelled at once' if cancel else 'its cancel fails at first'}): one position, in 82000, with the new targets",
              len(rows("open")) == 1 and p["tradingsymbol"] == S82 and p["parts"][0]["target"] == 505 and p["desk_note"] is None, (orders(), rows()))


@scenario("A stop loss given as an answer, then the call is corrected")
def _():
    other = "SENSEX2710782100CE"

    def answered(**new):
        start(SML)
        n = say(SML, sml())
        price(S82, 460), price(other, 390), price("SENSEX2711482100CE", 800)
        go(1)
        say(SML, "SL-440", re=n)
        go(1)
        edit(SML, n, sml(**new))
        go(1)
        price(S82, 472), price(other, 402)
        go(3)
        return pos()
    p = answered(strike=82100, above="ABOVE 400", targets="430/460")
    check("to another strike: the stop loss of the first contract is not taken over", p["tradingsymbol"] == other and p["stop_source"] == "desk", p)
    p = answered(targets="505/550")
    check("only the targets: it stays", (p["tradingsymbol"], p["stop"], p["parts"][0]["target"]) == (S82, 440, 505), p)
    p = answered(above="ABOVE 430", targets="475/500")
    check("to an entry price below it: it does not fit any more", p == {} or p["stop_source"] == "desk", p)
    start(SML)
    n = say(SML, sml())
    price(S82, 472), price(other, 402), price("SENSEX2711482100CE", 800)
    ANGEL.mode = "open"
    go(2)
    edit(SML, n, sml(82100, above="ABOVE 400", targets="430/460"))
    run(TL.read_channels(force=True))
    say(SML, "SL-380", re=n)
    run(TL.read_channels(force=True))
    ANGEL.mode = "complete"
    go(5)
    check("a stop loss for the corrected call, while the first order waits for its cancel: the new position has it", (pos(status="OPEN").get("tradingsymbol"), pos(status="OPEN").get("stop")) == (other, 380), rows())


@scenario("The channel corrects the post with its stop loss")
def _():
    n = bought(SMOC, smoc(), N252, 216)
    m = say(SMOC, "SL-100", re=n)
    go(2)
    check("SL-100 is taken", pos()["stop"] == 100, pos())
    edit(SMOC, m, "SL-200")
    go(2)
    check("the same post says 200 now: it counts", pos()["stop"] == 200, pos())
    price(N252, 199)
    go(3)
    check("and sells", len(sells()) == 1 and pos()["exit_reason"] == "stop", pos())


@scenario("A stop loss above the price of an order that is not filled")
def _():
    start(SML)
    n = say(SML, sml(targets="600/700"))
    price(S82, 472)
    ANGEL.mode = "open"
    go(2)
    price(S82, 560)
    go(1)
    say(SML, "SL-540", re=n)
    go(1)
    price(S82, 475)
    ANGEL.mode = "complete"
    go(14)
    check("the price ran away to 560, the channel says SL-540: cancelled, and not bought again at 475", len(buys()) == 1 and len(cancels()) == 1 and call(SML, n)["status"] == "missed", (orders(), call(SML, n)))


@scenario("What a correction brings back, and what it does not")
def _():
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    edit(SML, n, "BUY SENSEX 82000 CE. ABOVE")
    go(1)
    check("half a post: the call is over", call(SML, n)["status"] == "missed", call(SML, n))
    edit(SML, n, sml(targets="500/550/620+++"))
    go(1)
    price(S82, 472)
    go(2)
    check("whole again: bought, once", len(buys()) == 1, (orders(), call(SML, n)))

    def late(then):
        start(SML)
        n = say(SML, sml())
        price(S82, 503)
        go(2)
        over = call(SML, n)["status"]
        CLOCK["t"] += timedelta(minutes=10)
        price(S82, 475)
        edit(SML, n, then)
        go(3)
        return over, len(buys())
    check("target 1 came first; ten minutes later only target 3 is corrected: not bought", late(sml(targets="500/550/620+++")) == ("missed", 0), orders())
    check("... target 1 is corrected to 520, which was not reached: bought", late(sml(targets="520/550/620+++")) == ("missed", 1), orders())
    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(1)
    say(SML, "BOOK FULL PROFITS", re=n)
    go(1)
    edit(SML, n, sml(targets="500/550/620+++"))
    price(S82, 472)
    go(3)
    check("closed by the channel, then edited: not bought", orders() == [] and call(SML, n)["status"] == "missed", (orders(), call(SML, n)))


@scenario("The channel deletes its call and posts it again")
def _():
    def delete(n):
        """the post is gone, its number stays missing"""
        last = TG.posts[SMOC][-1]["id"]
        TG.posts[SMOC] = [p for p in TG.posts[SMOC] if p["id"] != n]
        return last

    def again(last):
        m = say(SMOC, smoc(targets="232/250++"), ago=1)
        TG.posts[SMOC][-1]["id"] = last + 1
        return last + 1 if m else None
    for wait in (0, 1, 20):
        start(SMOC)
        n = say(SMOC, smoc())
        price(N252, 200)
        go(2)
        last = delete(n)
        if wait:
            go(wait)
        m = again(last)
        go(2)
        price(N252, 216)
        go(3)
        check(f"posted again {wait * 3} s later: the new post is bought, once", len(buys()) == 1 and call(SMOC, m)["status"] == "ordered" and call(SMOC, n)["status"] == "missed", (orders(), call(SMOC, n), call(SMOC, m)))
    start(SMOC)
    old = TG.page(SMOC)
    n = say(SMOC, smoc())
    price(N252, 200)
    go(2)
    TG.down[SMOC] = old
    price(N252, 216)
    go(2)
    check("an older page without the post: nothing is bought while it is missing", orders() == [], orders())
    price(N252, 200)
    go(2)
    check("four looks: taken as deleted", call(SMOC, n)["status"] == "missed", call(SMOC, n))
    TG.down.clear()
    go(1)
    price(N252, 216)
    go(2)
    check("the post is there again: the call is, too", len(buys()) == 1 and call(SMOC, n)["status"] == "ordered", (orders(), call(SMOC, n)))
    start(SMOC)
    n = say(SMOC, smoc())
    price(N252, 200)
    go(2)
    post = next(p for p in TG.posts[SMOC] if p["id"] == n)
    last = delete(n)
    m = again(last)
    go(5)
    TG.posts[SMOC].insert(-1, post)
    price(N252, 216)
    go(5)
    check("both posts on the page in the end: one purchase, the newer one", len(buys()) == 1 and call(SMOC, m)["status"] == "ordered", (orders(), call(SMOC, n), call(SMOC, m)))


S821 = "SENSEX2710782100CE"
OTHER = {"strike": 82100, "above": "ABOVE 430", "targets": "460/500/550++"}


def delete(ch, n):
    """the channel deletes a post; its number is never used again"""
    TG.posts[ch] = [p for p in TG.posts[ch] if p["id"] != n]


def reposted(ch, text, number):
    say(ch, text, ago=1)
    TG.posts[ch][-1]["id"] = number
    return number


def twice(second=None):
    """a call that waits at 460, and the channel's second post of it"""
    start(SML)
    a = say(SML, sml())
    price(S82, 460), price(S821, 420)
    go(2)
    b = say(SML, second or sml())
    go(1)
    return a, b


@scenario("Posted twice by mistake: one of the two is deleted or corrected")
def _():
    st = lambda *n: [call(SML, x).get("status") for x in n]      # noqa: E731
    a, b = twice()
    delete(SML, b)
    go(4)
    check("the second one is deleted: the first one waits again", st(a, b) == ["waiting", "missed"], (call(SML, a), call(SML, b)))
    price(S82, 472)
    go(3)
    check("and is bought, once", (len(buys()), pos().get("post_id")) == (1, a), (orders(), pos()))
    reposted(SML, sml(), b)
    go(3)
    check("the deleted one is there again after that: nothing more is bought", len(buys()) == 1, orders())

    a, b = twice()
    delete(SML, a), delete(SML, b)
    price(S82, 472)
    go(6)
    check("both are deleted at once: nothing is bought, whatever the price is", orders() == [] and st(a, b) == ["missed", "missed"], (orders(), st(a, b)))

    a, b = twice()
    edit(SML, b, sml(**OTHER))
    go(3)
    check("the second one is corrected to another strike: both calls wait", st(a, b) == ["waiting", "waiting"] and call(SML, b)["strike"] == 82100, (call(SML, a), call(SML, b)))
    price(S82, 472), price(S821, 432)
    go(4)
    check("both are bought, each once", sorted(p["tradingsymbol"] for p in buys()) == [S82, S821], orders())

    a, b = twice()
    edit(SML, a, sml(**OTHER))
    go(3)
    check("the first one is corrected to another strike: both calls wait", st(a, b) == ["waiting", "waiting"] and call(SML, a)["strike"] == 82100, (call(SML, a), call(SML, b)))

    a, b = twice()
    edit(SML, a, sml(targets="505/550/600+++"))
    go(3)
    check("only the first one's targets are corrected: the second one still counts", st(a, b) == ["missed", "waiting"], (call(SML, a), call(SML, b)))

    a, b = twice()
    edit(SML, b, "Call cancelled. Do not trade this one")
    price(S82, 472)
    go(5)
    check("the second one is changed into 'cancelled': nothing is bought", orders() == [], orders())

    a, b = twice()
    price(S82, 501)
    go(2)
    delete(SML, b)
    price(S82, 475)
    go(6)
    check("target 1 came while the second one waited, then it is deleted: the first one does not come back", orders() == [], (orders(), call(SML, a), call(SML, b)))


@scenario("A post that was gone comes back with other words")
def _():
    def gone(text, price_then=472):
        start(SML)
        price(S82, 460), price(S821, 420)
        old = TG.page(SML)
        n = say(SML, sml())
        go(2)
        TG.down[SML] = old
        go(3)
        check("gone for three looks: given up", call(SML, n)["status"] == "missed", call(SML, n))
        edit(SML, n, text)
        TG.down.clear()
        go(2)
        price(S82, price_then)
        go(4)
        return n
    n = gone(sml(**OTHER))
    check("with another strike: only that one counts now", orders() == [] and (call(SML, n)["status"], call(SML, n)["strike"]) == ("waiting", 82100), (orders(), call(SML, n)))
    for words in ("Call cancelled. Do not trade this one", "BUY SENSEX 82000 CE"):
        n = gone(words)
        check(f"as '{words}': nothing is bought", orders() == [] and call(SML, n)["status"] == "missed", (orders(), call(SML, n)))
        old = TG.page(SML)
        edit(SML, n, sml())
        TG.down[SML] = TG.page(SML)
        go(1)
        TG.down[SML] = old
        go(3)
        check("one look at an older page with the call: still nothing", orders() == [], (orders(), call(SML, n)))
    n = gone(sml())
    check("with the same words: bought", len(buys()) == 1, (orders(), call(SML, n)))

    a, b = twice()
    delete(SML, b), delete(SML, a)
    go(5)
    c = reposted(SML, sml(targets="500/550/620+++"), b + 1)
    price(S82, 472)
    go(3)
    price(S82, 501)
    go(3)
    check("both deleted, posted again, bought and sold at its target", (len(buys()), pos().get("post_id"), pos().get("status")) == (1, c, "CLOSED"), (orders(), pos()))
    price(S82, 475)
    was = TG.posts[SML]
    TG.posts[SML] = []
    say(SML, sml(), ago=60)
    TG.posts[SML] = [*was[:-1], {**TG.posts[SML][0], "id": a}, was[-1]]
    go(4)
    check("the first post shows up again after that: it is not bought a second time", len(buys()) == 1, (orders(), call(SML, a)))


@scenario("A waiting call's post turns into something else")
def _():
    for name, ch, text, s, at, words in (
            ("'book profit' of HDFC SKY", HDFC, hdfc(), N253, 87.5, hdfc_book()),
            ("a contract without a price", SML, sml(), S82, 472, "BUY SENSEX 82000 CE"),
            ("talk", SML, sml(), S82, 472, "SL HIT"),
            ("an answer", SML, sml(), S82, 472, "SL-440")):
        start(ch)
        price(s, at + 30)
        m = say(ch, "Good morning")
        n = say(ch, text)
        go(1)
        price(s, 60 if ch == HDFC else 460)
        go(1)
        if call(ch, n)["status"] != "waiting":
            start(ch)
            m = say(ch, "Good morning")
            price(s, 200 if ch == HDFC else 460, 100, 300)
            n = say(ch, text)
            go(1)
        edit(ch, n, words)
        if name == "an answer":
            TG.posts[ch][-1]["re"] = m
        price(s, at)
        go(4)
        check(f"into {name}: not bought", orders() == [] and call(ch, n).get("status") in ("missed", "refused"), (orders(), call(ch, n)))
    n = bought(HDFC, hdfc(), N253, 87.5)
    edit(HDFC, n, hdfc_book())
    price(N253, 95)
    go(4)
    check("HDFC SKY writes 'Book Profit' over its own call: what was bought is sold", pos().get("exit_reason") == "channel_exit" and pos().get("status") == "CLOSED", pos())


@scenario("After a restart: first the channel's page, then the orders")
def _():
    start(SML)
    price(S82, 460), price(S821, 420)
    n = say(SML, sml())
    go(1)
    old = TG.page(SML)
    edit(SML, n, sml(**OTHER))
    go(2)
    restart()
    TG.down[SML] = old
    price(S82, 472)
    go(2)
    check("the first pages after it still show the earlier words: 82000 is not bought", orders() == [], orders())
    TG.down.clear()
    go(2)
    check("the fresh page: 82100 waits", (call(SML, n)["status"], call(SML, n)["strike"]) == ("waiting", 82100) and orders() == [], (call(SML, n), orders()))

    start(SML)
    n = say(SML, sml())
    price(S82, 460)
    go(2)
    restart()
    TG.down[SML] = TL.TelegramLiveError("Telegram answered 502")
    price(S82, 472)
    go(5)
    check("Telegram does not answer after it: nothing is bought on yesterday's memory", orders() == [] and "not read yet" in (call(SML, n)["reason"] or ""), (orders(), call(SML, n)))
    edit(SML, n, sml(**OTHER))
    TG.down.clear()
    go(3)
    check("it answers, and the call was changed in between: 82000 is never bought", orders() == [] and call(SML, n)["strike"] == 82100, (orders(), call(SML, n)))


@scenario("A stop loss given as an answer is never lost")
def _():
    start(SMOC, hm="08:50")
    full = smoc()
    n = say(SMOC, full.split("\n\n5TH")[0])
    go(1)
    say(SMOC, "SL-190", re=n)
    go(1)
    edit(SMOC, n, full)
    go(1)
    price(N252, 216)
    clock("09:15", sec=20)
    go(4)
    check("before 9:15, then the expiry day is added to the call: bought with the stop loss", near(pos().get("stop"), 190), (pos(), call(SMOC, n)))
    price(N252, 180)
    go(3)
    check("and sold at it", pos().get("exit_reason") == "stop", pos())

    start(SML)
    price(S82, 460)
    n = say(SML, sml())
    go(1)
    m = say(SML, "SL-540", re=n)
    go(1)
    check("SL-540 for a call at 470 ends it", call(SML, n)["status"] == "missed", call(SML, n))
    edit(SML, m, "SL-440")
    go(2)
    price(S82, 472)
    go(3)
    check("corrected to SL-440 in the same answer: bought, with that stop loss", len(buys()) == 1 and near(pos().get("stop"), 440), (orders(), pos(), call(SML, n)))

    start(SML)
    price(S82, 460)
    n = say(SML, sml(above="ABOVE 47", targets="50/55/60+++"))
    go(2)
    check("a typing mistake: refused", call(SML, n)["status"] == "refused", call(SML, n))
    say(SML, "SL-440", re=n)
    go(1)
    edit(SML, n, sml())
    go(1)
    price(S82, 472)
    go(3)
    check("answered with SL-440, then corrected: bought with that stop loss", near(pos().get("stop"), 440), (pos(), call(SML, n)))

    n = bought()
    b = say(SML, sml())
    go(2)
    check("the call is posted again while it is held: a repeat", call(SML, b)["status"] == "refused" and len(buys()) == 1, call(SML, b))
    say(SML, "SL-440", re=b)
    go(1)
    check("the channel answers the repeat with SL-440: it counts for what is held", near(pos().get("stop"), 440), pos())
    say(SML, "BOOK FULL PROFITS", re=b)
    go(3)
    check("so does 'book full profits'", pos().get("exit_reason") == "channel_exit", pos())

    a, b = twice()
    say(SML, "SL-440", re=a)
    go(1)
    price(S82, 472)
    go(3)
    check("an answer to the older of two posts: the newer call, which counts, gets the stop loss", pos().get("post_id") == b and near(pos().get("stop"), 440), pos())

    n = bought()
    price(S82, 501)
    go(3)
    price(S82, 460)
    b = say(SML, sml())
    go(1)
    say(SML, "BOOK FULL PROFITS", re=n)
    go(1)
    check("an answer to a call that is sold already says nothing about the next one", call(SML, b)["status"] == "waiting", call(SML, b))


@scenario("The same call posted again, or posted again with a mistake")
def _():
    start(SML)
    price(S82, 460)
    a = say(SML, sml())
    go(1)
    say(SML, "SL-440", re=a)
    go(1)
    b = say(SML, sml(targets="505/550/600+++"))
    go(1)
    check("the stop loss answered to the first post goes on for the second", (call(SML, b)["status"], call(SML, b)["stop"]) == ("waiting", 440), call(SML, b))
    edit(SML, b, sml(targets="510/550/600+++"))
    go(1)
    price(S82, 472)
    go(3)
    check("also after a correction of its targets: bought with it", near(pos().get("stop"), 440) and pos()["parts"][0]["target"] == 510, pos())
    price(S82, 430)
    go(3)
    check("and sold at it", pos().get("exit_reason") == "stop", pos())

    start(SML)
    price(S82, 460)
    a = say(SML, sml())
    go(1)
    say(SML, "SL-440", re=a)
    go(1)
    b = say(SML, sml(sl=450))
    go(1)
    c = say(SML, sml(above="ABOVE 480"))
    go(1)
    check("a second post with a stop loss of its own keeps that one; a third with another entry price takes none over", call(SML, c)["stop"] is None and call(SML, c)["status"] == "waiting", (call(SML, b), call(SML, c)))

    a, b = twice()
    say(SML, "SL-440", re=b)
    go(1)
    delete(SML, b)
    go(4)
    price(S82, 472)
    go(3)
    check("the stop loss is answered to the second post, which is then deleted: the first one is bought with it", pos().get("post_id") == a and near(pos().get("stop"), 440), pos())

    for ch, good, text, s, low, hit in ((SML, sml(), sml(above="ABOVE 47", targets="500/550/600+++"), S82, 460, 472),
                                        (SMOC, smoc(), smoc(good="GOOD ABOVE @2150", targets="2300/2500++", expiry="6TH JANUARY EXPIRY"), N252, 200, 216)):
        start(ch)
        price(s, low)
        a = say(ch, good)
        go(2)
        b = say(ch, text)
        go(3)
        check("posted again with a typing mistake in the price: that one is refused, the first one waits again", (call(ch, a)["status"], call(ch, b)["status"]) == ("waiting", "refused"), (call(ch, a), call(ch, b)))
        price(s, hit)
        go(3)
        check("and is bought, once", len(buys()) == 1 and pos().get("post_id") == a, (orders(), pos()))

    for first in (True, False):
        days = ("5TH JANUARY EXPIRY", "6TH JANUARY EXPIRY")[:: 1 if first else -1]
        for hm, ready in (("10:00", True), ("08:50", False)):
            start(SMOC, hm=hm)
            LISTS.ready = ready
            price(N252, 205)
            a = say(SMOC, smoc(expiry=days[0]))
            go(2)
            b = say(SMOC, smoc(expiry=days[1]))
            go(2)
            LISTS.ready = True
            if not ready:
                clock("09:15", sec=20)
            go(2)
            price(N252, 216)
            go(8)
            check(f"the same contract with {days[0][:3]} and then {days[1][:3]} January as its day, seen at {hm}{'' if ready else ' without the contract list'}: bought once",
                  len(buys()) == 1 and sorted(x["status"] for x in (call(SMOC, a), call(SMOC, b))) in (["missed", "ordered"], ["ordered", "refused"]), (orders(), call(SMOC, a), call(SMOC, b)))
    start(SMOC)
    price(N252, 205), price(N252b, 205)
    say(SMOC, smoc())
    go(1)
    say(SMOC, smoc(expiry="12TH JANUARY EXPIRY"))
    go(1)
    price(N252, 216), price(N252b, 216)
    go(4)
    check("the same strike of two real expiry days is two calls: both are bought", len({b["tradingsymbol"] for b in buys()}) == len(buys()) == 2, orders())

    n = bought()
    b = say(SML, sml())
    go(2)
    price(S82, 501)
    go(3)
    price(S82, 475)
    edit(SML, b, sml(targets="500/560/620+++"))
    go(4)
    check("a repeat was refused, the trade is over, then the repeat's targets are edited: no second purchase", len(buys()) == 1 and call(SML, b)["status"] == "refused", (orders(), call(SML, b)))


@scenario("A stop loss answered while the call was given up, or before only the strike was corrected")
def _():
    start(SML)
    price(S82, 460)
    old = TG.page(SML)
    n = say(SML, sml())
    go(2)
    TG.down[SML] = old
    go(4)
    check("the post is gone for some looks: given up", call(SML, n)["status"] == "missed", call(SML, n))
    say(SML, "SL-440", re=n)
    TG.down.clear()
    go(2)
    check("it is there again, together with SL-440: the call waits with it", (call(SML, n)["status"], call(SML, n)["stop"]) == ("waiting", 440), call(SML, n))
    price(S82, 472)
    go(3)
    price(S82, 430)
    go(3)
    check("bought, and sold at it", pos().get("exit_reason") == "stop", pos())

    for late in (False, True):
        start(SML)
        price(S82, 472 if late else 460), price(S821, 460)
        ANGEL.mode = "open"
        n = say(SML, sml())
        go(1)
        say(SML, "SL-440", re=n)
        go(1)
        edit(SML, n, sml(82100))
        go(2)
        ANGEL.mode = "complete"
        for o in ANGEL.orders:
            if o["status"] == "open":
                o.update(status="cancelled", orderstatus="cancelled")
        go(2)
        price(S821, 472)
        go(4)
        p = pos(tradingsymbol=S821)
        check(f"only the strike is corrected{' while the order is open' if late else ''}: 82100 at the same price keeps the answered stop loss", p.get("status") == "OPEN" and near(p.get("stop"), 440), (rows(), call(SML, n)))
    start(SML)
    price(S82, 460), price(S821, 460)
    n = say(SML, sml())
    go(1)
    say(SML, "SL-440", re=n)
    go(1)
    edit(SML, n, sml(82100, sl=455))
    go(2)
    check("the corrected post names one itself: that one counts", call(SML, n)["stop"] == 455, call(SML, n))

    start(SMOC, hm="08:50")
    LISTS.ready = False
    a = say(SMOC, smoc())
    go(1)
    say(SMOC, "SL-190", re=a)
    go(1)
    say(SMOC, smoc(expiry="6TH JANUARY EXPIRY"))
    go(1)
    LISTS.ready = True
    price(N252, 216)
    clock("09:15", sec=20)
    go(5)
    check("posted twice before the contract list was there, the first answered with SL-190: one purchase, with that stop loss", len(buys()) == 1 and near(pos(status="OPEN").get("stop"), 190), (orders(), rows()))


@scenario("A restart reads the day's old answers again")
def _():
    start(SML)
    price(S82, 460), price(S821, 420)
    a = say(SML, sml())
    go(1)
    say(SML, "SL-440", re=a)
    go(1)
    edit(SML, a, sml(**OTHER))
    go(2)
    check("SL-440 for 82000 does not count for 82100", (call(SML, a)["status"], call(SML, a)["stop"]) == ("waiting", None), call(SML, a))
    restart()
    go(3)
    check("also not after a restart", (call(SML, a)["status"], call(SML, a)["stop"]) == ("waiting", None), call(SML, a))

    a, b = twice()
    say(SML, "SL-460", re=a)
    go(1)
    price(S82, 472)
    go(3)
    price(S82, 501)
    go(3)
    price(S82, 455)
    c = say(SML, sml(above="ABOVE 458", targets="500/550/600+++"))
    go(1)
    restart()
    go(2)
    check("an old answer never counts for a call that was posted after it", (call(SML, c)["status"], call(SML, c)["stop"]) == ("waiting", None), call(SML, c))
    price(S82, 459)
    go(3)
    check("which is bought and held", pos(post_id=c).get("status") == "OPEN" and pos(post_id=c).get("stop_source") == "desk", pos(post_id=c))


@scenario("The newer call comes while an order runs out unfilled")
def _():
    start(SML)
    a = say(SML, sml())
    price(S82, 472)
    ANGEL.mode = "open"
    go(1)
    price(S82, 480)
    real, did = TL._save, []

    async def save(p, **f):
        await real(p, **f)
        if f.get("status") == "VOID" and not did:
            did.append(say(SML, sml(targets="500/550/620+++"), ago=1))
            await TL.read_channels(force=True)
    TL._save = save
    go(13)
    TL._save = real
    check("only the newer one waits or is ordered", did and call(SML, a)["status"] == "refused" and call(SML, did[0])["status"] in ("waiting", "ordered"), (call(SML, a), did and call(SML, did[0])))
    ANGEL.mode = "complete"
    price(S82, 472)
    go(14)
    check("the account holds one lot, not two", sum(ANGEL.net().values()) == 25 and len([p for p in rows() if p["status"] == "OPEN"]) == 1, (ANGEL.net(), rows()))


@scenario("No trade yet today and a wide order book")
def _():
    for what, text, ch, s, bid, ask, last, then in (("120 and 215 for 'above 142'", expert(), EXPERT, IND, 120, 215, 139, 143), ("0.05 and 92 for 'at 87.80'", hdfc(), HDFC, N253, 0.05, 92, 85, 87.8),
                                                    ("20 and 95 for 'at 87.80' with a stop loss of 60", hdfc(sl=60), HDFC, N253, 20, 95, 85, 87.8)):
        start(ch, hm="09:14")
        clock("09:15", sec=3)
        n = say(ch, text, ago=1)
        ANGEL.quotes[s] = {"ltp": last, "bid": bid, "ask": ask, "trade_time": "01-Jan-2027 15:29:10"}
        go(2)
        check(f"buyer and seller at {what}: no order, and the call is not given up", orders() == [] and call(ch, n)["status"] == "waiting", (orders(), call(ch, n)))
        ANGEL.quotes[s] = {"ltp": last, "bid": then - 0.5, "ask": then + 0.5, "trade_time": "01-Jan-2027 15:29:10"}
        go(2)
        check("they come close together at its price: bought, also before the first trade", len(buys(s)) == 1, (orders(), call(ch, n)))


@scenario("The expiry day is added after the purchase")
def _():
    plain = smoc().split("\n\n5TH")[0]
    n = bought(SMOC, plain, N252, 216)
    edit(SMOC, n, smoc(sl="SL 200", targets="225/250++"))
    go(2)
    p = pos()
    check("the one of the contract that was bought: its stop loss and target count", (p["stop"], p["parts"][0]["target"], p["desk_note"]) == (200, 225, None), p)
    n = bought(SMOC, plain, N252, 216)
    edit(SMOC, n, smoc(sl="SL 200", targets="225/250++", expiry="12TH JANUARY EXPIRY"))
    go(2)
    p = pos()
    check("another one: the position stays as it is, with a warning", p["status"] == "OPEN" and (p["stop_source"], p["parts"][0]["target"]) == ("desk", 230) and p["desk_note"], p)


@scenario("The targets are corrected while a part is being sold")
def _():
    n = bought(lots=3)
    price(S82, 502)
    ANGEL.mode = "open"
    go(1)
    check("the sale is open", pos()["exit_working"])
    edit(SML, n, sml(targets="500/530/560+++"))
    go(1)
    ANGEL.mode = "complete"
    go(6)
    price(S82, 535)
    go(4)
    p = pos()
    check("500, then 530 and 560 instead of 550 and 600: two lots sold at 535", [(x["target"], x["sold"]) for x in p["parts"]] == [(500, True), (530, True), (560, False)] and p["qty_open"] == 25, p)


@scenario("Angel's order book does not answer after a purchase, or leaves an order out")
def _():
    start(EXPERT)
    say(EXPERT, expert())
    price(IND, 143)
    ANGEL.down = {"orders"}
    go(3)
    check("the trade book shows the purchase: the position is there, with its stop loss", pos()["status"] == "OPEN" and pos()["entry_price"] == 143.5, pos())
    price(IND, 119)
    go(4)
    check("sold at the stop loss, and booked, without the order book", len(sells()) == 1 and pos()["status"] == "CLOSED", (sells(), pos()))
    start(EXPERT)
    say(EXPERT, expert())
    price(IND, 143)
    ANGEL.down = {"orders", "trades"}
    go(20)
    check("neither book answers for a minute: it waits, nothing is sent twice", len(orders()) == 1 and pos()["status"] == "PENDING", (orders(), pos()))
    ANGEL.down = set()
    go(1)
    check("they answer again: open", pos()["status"] == "OPEN", pos())
    bought()
    book = ANGEL.order_book

    async def without():
        return [o for o in await book() if o["transactiontype"] != "SELL"]
    ANGEL.order_book = without
    price(S82, 501)
    go(4)
    check("the sale is not in the order book, but in the trade book: booked", len(sells()) == 1 and (pos()["status"], pos()["exit_price"]) == ("CLOSED", 500.5), pos())


@scenario("The Option Live desk sells the same contract at the same moment")
def _():
    def both(order, filled):
        start(SML)
        say(SML, sml(25200, above="ABOVE 215", targets="280/300", name="NIFTY", sl=200))
        price(N252, 216)
        go(4)
        ANGEL.by_hand(N252, 65, "BUY", 200)
        ANGEL.orders.append({"orderid": "X10", "ordertag": "OL1", "tradingsymbol": N252, "symboltoken": BOOK[N252]["token"], "exchange": "NFO", "transactiontype": "SELL", "quantity": "65",
                             "producttype": "INTRADAY", "price": 190.0, "status": order, "orderstatus": order, "text": "", "filledshares": "65" if filled else "0", "averageprice": 198, "at": CLOCK["t"]})
        if filled:
            ANGEL.moves.append((CLOCK["t"], N252, -65))
        DB["option_live_positions"].docs.append(bson({"_id": "OL-1", "status": "OPEN", "leg": "BUY", "qty": 65, "qty_open": 65, "opened_on": DAY, "contract": BOOK[N252], "entry": {"order_id": "X9"},
                                                      "exit_orders": [{"order_id": "X10"}], "exit_working": True}))
        price(N252, 198)
        t = CLOCK["t"]
        for _ in range(8):
            go(1)
            if sells():
                return (CLOCK["t"] - t).total_seconds()
        return None
    wait = both("complete", True)
    check("its sale is filled and only not in its books yet: our stop loss goes out on the second look, not when that desk works again", wait is not None and wait <= 6, wait)
    DB["option_live_positions"].docs.clear()
    go(3)
    wait = both("open", False)
    check("its sale is still open, and Angel holds 130: enough for both, ours goes out at once", wait == 3, wait)
    DB["option_live_positions"].docs.clear()
    ANGEL.orders = [o for o in ANGEL.orders if o["orderid"] != "X10"]
    ANGEL.moves.append((CLOCK["t"], N252, -65))
    go(3)
    start(SML)
    say(SML, sml(25200, above="ABOVE 215", targets="280/300", name="NIFTY", sl=200))
    price(N252, 216)
    go(4)
    DB["option_live_positions"].docs.append(bson({"_id": "OL-1", "status": "OPEN", "leg": "BUY", "qty": 65, "qty_open": 65, "opened_on": DAY, "contract": BOOK[N252], "entry": {"order_id": "X9"},
                                                  "exit_orders": [{"order_id": "X10"}], "exit_working": True}))
    ANGEL.orders.append({"orderid": "X10", "ordertag": "OL1", "tradingsymbol": N252, "symboltoken": BOOK[N252]["token"], "exchange": "NFO", "transactiontype": "SELL", "quantity": "65",
                         "producttype": "INTRADAY", "price": 190.0, "status": "open", "orderstatus": "open", "text": "", "filledshares": "0", "averageprice": 0, "at": CLOCK["t"]})
    price(N252, 198)
    go(8)
    check("its sale is still open, and Angel holds only 65 (65 were closed by hand): no second sale", sells() == [], sells())
    ANGEL.orders[-1].update(status="cancelled", orderstatus="cancelled")
    DB["option_live_positions"].docs.clear()
    go(4)
    check("that order is gone: now ours goes out", qty(sells()) == [65] and pos()["status"] == "CLOSED", (sells(), pos()))


@scenario("Closed by hand in pieces")
def _():
    for one_order in (True, False):
        bought(lots=4, text=sml(sl=440))
        ANGEL.by_hand(S82, 25, "SELL", 480)
        first = ANGEL.trades[-1]["orderid"]
        go(14)
        check("25 of 100 sold by hand: booked, 75 left", (pos()["status"], pos()["qty_open"]) == ("OPEN", 75), pos())
        ANGEL.by_hand(S82, 75, "SELL", 476)
        if one_order:
            ANGEL.trades[-1]["orderid"] = first
        go(14)
        check(f"the other 75 a minute later, {'the same order' if one_order else 'another order'}: closed at 480 and 476, 477 on average", sells() == [] and (pos()["status"], pos()["exit_price"]) == ("CLOSED", 477), pos())


@scenario("The Option Live desk sold, and then Angel's position book fails")
def _():
    def both(theirs, filled, down, other=()):
        """both desks hold N252; that desk sends a sale of all of its lots, a second later our stop loss is hit: seconds until ours goes out"""
        start(SML)
        say(SML, sml(25200, above="ABOVE 215", targets="280/300", name="NIFTY", sl=200))
        price(N252, 216)
        go(4)
        ANGEL.by_hand(N252, theirs, "BUY", 200)
        state = "complete" if filled == theirs else "open"
        ANGEL.orders.append({"orderid": "X10", "ordertag": "OL1", "tradingsymbol": N252, "symboltoken": BOOK[N252]["token"], "exchange": "NFO", "transactiontype": "SELL", "quantity": str(theirs),
                             "producttype": "INTRADAY", "price": 190.0, "status": state, "orderstatus": state, "text": "", "filledshares": str(filled), "averageprice": 198, "at": CLOCK["t"]})
        ANGEL.moves.append((CLOCK["t"], N252, -filled))
        DB["option_live_positions"].docs.append(bson({"_id": "OL-1", "status": "OPEN", "leg": "BUY", "qty": theirs, "qty_open": theirs, "opened_on": DAY, "contract": BOOK[N252], "entry": {"order_id": "X9"},
                                                      "exit_orders": [{"order_id": "X10"}], "exit_working": True}))
        price(N252, 198)
        t = CLOCK["t"]
        for k in range(60):
            ANGEL.down = {*other, *(("positions",) if k and down else ())}
            go(1)
            if sells():
                break
        took = (CLOCK["t"] - t).total_seconds() if sells() else None
        ANGEL.down = set()
        left = theirs - filled
        if left:                                  # the rest of that desk's sale is filled as well
            ANGEL.moves.append((CLOCK["t"], N252, -left))
        for o in ANGEL.orders:
            if o["orderid"] == "X10":
                o.update(status="complete", orderstatus="complete", filledshares=str(theirs))
        DB["option_live_positions"].docs.clear()
        go(3)
        return took, qty(sells()), ANGEL.net().get(N252, 0), pos().get("status")
    got = both(65, 65, True)
    check("the book showed our lot once, then it fails for minutes: our stop loss goes out within 12 seconds all the same", got[0] is not None and got[0] <= 12 and got[1:] == ([65], 0, "CLOSED"), got)
    got = both(130, 65, False)
    check("its sale of 130 is filled for 65, the rest is still open: ours does not wait for that", got[0] is not None and got[0] <= 9 and got[1:] == ([65], 0, "CLOSED"), got)
    got = both(130, 65, False, ("orders",))
    check("the same, and Angel's order book does not answer either: the position book alone counts", got[0] is not None and got[0] <= 12 and got[1:] == ([65], 0, "CLOSED"), got)


@scenario("The position book fails after a look that showed nothing")
def _():
    for looks in (1, 3):
        start(SMOC, SML)
        say(SMOC, smoc())
        price(N252, 216)
        go(3)
        ANGEL.by_hand(N252, 65, "SELL", 214)
        ANGEL.mode = "open"
        say(SML, sml(25200, name="NIFTY", above="ABOVE 215", targets="280/300", sl=150))
        go(1)
        pid = pos(channel=SMOC)["id"]
        CLOCK["t"] += timedelta(seconds=1)
        run(TL.request_close(pid))
        go(looks)
        ANGEL.down, ANGEL.mode = {"positions"}, "complete"
        go(5)
        check(f"Angel showed 0 at {looks + 1} looks, then its book fails for 15 s: no blind sale", sells() == [], sells())
        ANGEL.down = set()
        go(12)
        check("it answers again: booked as closed by hand at 214", (pos(channel=SMOC)["status"], pos(channel=SMOC)["exit_price"]) == ("CLOSED", 214), pos(channel=SMOC))


@scenario("Angel does not answer for half a minute")
def _():
    for what in ("broker_positions", "order_book", "funds"):
        start(SML, EXPERT)
        say(EXPERT, expert())
        price(IND, 143)
        late = []

        async def silent(what=what):
            late.append(what)
            await asyncio.sleep(30)
            raise TimeoutError("read timed out")

        def break_():
            setattr(ANGEL, what, silent)
            if what == "funds":                   # another call wants to be bought in the same seconds
                say(SML, sml())
                price(S82, 472)
            elif what == "order_book":            # and its order waits for an answer
                ANGEL.next = ["open"]
                say(SML, sml())
                price(S82, 472)
        live(140, (70, break_), (78, lambda: price(IND, 119)))
        t = [(o["at"] - datetime.fromisoformat(f"{DAY}T10:00:00+05:30")).total_seconds() - 78 for o in ANGEL.orders if o["transactiontype"] == "SELL" and o["tradingsymbol"] == IND]
        check(f"{what}: the stop loss of another position is sold within 20 seconds", len(t) == 1 and late and t[0] <= 20, (t, len(late)))
        note(f"{what}: stop loss to sale {t[0]:.0f} s" if t else f"{what}: no sale")


def keys(what, got):
    want, got = set(KEYS[what].split()), set(got)
    check(f"{what}: every key of the interface", want <= got, f"missing {sorted(want - got)}")
    if got - want - {"error"}:
        note(f"{what}: more keys than the interface: {sorted(got - want)}")


@scenario("The keys of every answer")
def _():
    n = bought(SMOC, smoc(), N252, 216, lots=2)
    price(N252, 231)
    go(3)
    say(SML, sml())
    go(1)
    s = run(TL.summary())
    keys("summary", s), keys("desk", s["desk"]), keys("account", s["account"]), keys("segments", s["segments"]), keys("contracts", s["contracts"]), keys("totals", s["totals"])
    keys("channel", s["channels"][0]), keys("read", s["channels"][0]["read"]), keys("real", s["channels"][0]["real"])
    p = s["open_positions"][0]
    keys("position", p), keys("position.call", p["call"]), keys("part", p["parts"][0]), keys("exit", p["exits"][0])
    check("the page's position list has the same rows", set(rows()[0]) == set(p), set(rows()[0]) ^ set(p))
    keys("call", s["calls"][0])
    check("the newest call first", [c["channel"] for c in s["calls"]] == [SML, SMOC], [c["id"] for c in s["calls"]])
    check("numbers and links of the post", p["post_id"] == n and p["post_url"] == f"https://t.me/{SMOC}/{n}" and call(SMOC, n)["id"] == f"{SMOC}:{n}", (p["post_id"], p["post_url"], call(SMOC, n).get("id")))
    check("the channel's own words are shown", "GOOD ABOVE" in p["call"]["text"] and "25200" in call(SMOC, n)["text"], p["call"]["text"])
    price(N252, 251)
    go(3)
    keys("day", run(TL.daily())[0])
    keys("setting", run(TL.set_channel(SML, lots=1)))
    check("open, closed and void lists", (len(rows("open")), len(rows("closed")), len(rows("void"))) == (0, 1, 0), (len(rows("open")), len(rows("closed")), len(rows("void"))))
    try:
        json.dumps([run(TL.summary()), rows(), run(TL.daily()), run(TL.calls()), run(TL.order_log())])
        check("every answer is plain text and numbers", True)
    except TypeError as e:
        check("every answer is plain text and numbers", False, e)
    log = run(TL.order_log())
    check("the order log has the purchase and both sales", len([e for e in log if e.get("kind") == "order" or e.get("side")]) >= 3 and log[0]["at"] >= log[-1]["at"], [(e.get("kind"), e.get("side")) for e in log])
    check("open_count: 0", run(TL.open_count()) == 0)
    run(TL.ensure_indexes())


@scenario("The money and the segments on the page")
def _():
    start(SML)
    s = run(TL.summary())
    check("Rs 1,00,000 free is shown", s["account"]["ok"] is True and s["account"]["available"] == 100_000, s["account"])
    ANGEL.down = {"funds", "profile", "quotes", "orders", "positions", "trades"}
    CLOCK["t"] += timedelta(seconds=300)
    s = run(TL.summary())
    check("Angel cannot be reached: the page still answers and says so", s["account"]["ok"] is False and s["account"].get("error"), s["account"])
    start(SML)
    ANGEL.segments = ["nse_cm", "nse_fo", "bse_cm"]
    say(SML, sml())
    price(S82, 400)
    for _ in range(5):
        CLOCK["t"] += timedelta(seconds=61)
        go(1)
        s = run(TL.summary())
    check("no BSE F&O at Angel: shown, with a warning", s["segments"]["nse_fo"] is True and s["segments"]["bse_fo"] is False and any("BSE" in w or "SENSEX" in w for w in s["warnings"]), (s["segments"], s["warnings"]))


# ══ 9. the loop itself ════════════════════════════════════════════════════════════════════════════════════════════


@scenario("The loop: works in the session, rests outside it, survives errors")
def _():
    start(SML)
    price(S82, 472)
    TG.looks.clear()
    live(300)
    check("after the 45 seconds of the start: the channel that is ON every 4 to 5 seconds, the others every 30", 50 <= TG.looks[SML] <= 65 and all(8 <= TG.looks[c] <= 10 for c in (SMOC, EXPERT, HDFC)), dict(TG.looks))

    t = []
    for s in (80.2, 81.3, 82.4, 83.5, 84.6):
        start(SML)
        price(S82, 472)
        live(130, (s, lambda: say(SML, sml(), ago=0)), (s + 25, lambda: price(S82, 501)))
        check(f"a post after {s} s: bought once and sold once", (len(buys()), len(sells()), pos().get("status")) == (1, 1, "CLOSED"), (len(buys()), len(sells()), pos()))
        t.append([(o["at"] - datetime.fromisoformat(f"{DAY}T10:00:00+05:30")).total_seconds() - x for o, x in zip(ANGEL.orders, (s, s + 25))])
    buy, sell = [x[0] for x in t], [x[1] for x in t]
    check("the purchase goes out within 6 seconds after the post, the sale within 4 after the price", 0 < min(buy + sell) and max(buy) <= 6 and max(sell) <= 4, t)
    note(f"post to order {min(buy):.1f} to {max(buy):.1f} s, target to sale {min(sell):.1f} to {max(sell):.1f} s (without the time Telegram and Angel need to answer)")

    start(SML)
    price(S82, 472)
    say(SML, sml())
    read, tick, n = TL.read_channels, TL.tick, Counter()

    async def bad_read(*a, **k):
        n["read"] += 1
        if n["read"] % 2:
            raise RuntimeError("a page broke the reader")
        return await read(*a, **k)

    async def bad_tick(*a, **k):
        n["tick"] += 1
        if n["tick"] % 2:
            raise RuntimeError("a tick broke")
        return await tick(*a, **k)

    TL.read_channels, TL.tick = bad_read, bad_tick
    live(300, (150, lambda: price(S82, 501)))
    check("every second pass breaks: the loop goes on, one purchase, one sale", n["read"] > 5 and n["tick"] > 5 and (len(buys()), len(sells()), pos().get("status")) == (1, 1, "CLOSED"), (dict(n), len(buys()), len(sells()), pos().get("status")))

    for what, hm, day, looks in (("on a Sunday", "10:00", "2027-01-03", 0), ("in the evening", "18:00", DAY, 0), ("at 8:50 AM", "08:50", DAY, 1)):
        start(SML, hm=hm, day=day)
        price(S82, 472)
        say(SML, sml())
        TG.looks.clear()
        live(300)
        check(f"{what}: no order, {'the channels are read' if looks else 'no page is read'}", orders() == [] and bool(TG.looks[SML]) == bool(looks), (orders(), dict(TG.looks)))
    live(1500)
    check("and the call of 8:50 AM is bought after 9:15, once", len(buys()) == 1 and ANGEL.orders[0]["at"].strftime("%H:%M") == "09:15", [o["at"] for o in ANGEL.orders])


# ══ run ═══════════════════════════════════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    t0 = datetime.now()
    pick = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    m = re.fullmatch(r"([1-9]\d*)/([1-9]\d*)", pick)
    part = ALL[int(m[1]) - 1::int(m[2])] if m else [x for x in ALL if pick in x[0].lower()]
    for name, f in part:
        NOW["name"] = name
        BAD.clear()
        print(f"\n{name}")
        try:
            f()
        except Exception as e:  # noqa: BLE001 - one broken scenario must not hide the others
            last = [x for x in traceback.extract_tb(e.__traceback__)][-3:]
            check("runs to its end", False, f"{type(e).__name__}: {e} at " + " < ".join(f"{Path(x.filename).name}:{x.lineno}" for x in reversed(last)))
        check("the exchange saw nothing forbidden", not BAD, BAD[:3])
        check("the books add up and agree with Angel's", not books(), books()[:3])
    print(f"\n{len(part)} of {len(ALL)} scenarios, {COUNT['all']} checks, {len(FAILS)} failed, {(datetime.now() - t0).total_seconds():.1f} s")
    for x in FAILS:
        print("  FAILED", x)
    for x in NOTES:
        print("  note  ", x)
    sys.exit(1 if FAILS or not part else 0)
