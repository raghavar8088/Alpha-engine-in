"""Indian Market Option Live Trading (REAL MONEY): does it order what it should, and nothing else?

Run:  python backend/tests/option_live/verify_option_live.py

No Mongo, no Angel, no network. The collections are in-memory fakes and Angel One is a small fake exchange that
RECORDS every order and cancel it is sent, fills them by the rule a test sets, and keeps its own order book, trade
book and position book. The most important checks are negative ones: in the situations below, NO real order may go
out (a strategy switched off, a paper trade already copied, a price that ran away, a position Angel no longer holds).
"""

import asyncio
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "instrument_search"))
for p in ("broker-clients", "shared", "backtesting-service"):
    sys.path.insert(0, str(ROOT / p))
from _stub_infra import stub_infra  # noqa: E402

stub_infra()
for name in ("redis", "redis.asyncio"):
    if name not in sys.modules:
        try:
            __import__(name)
        except ImportError:
            sys.modules[name] = types.ModuleType(name)

import app.services.option_live_engine as OL  # noqa: E402
from app.services.angel_client import AngelAPIError  # noqa: E402

FAILURES: list[str] = []
IST = OL.IST


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}\n{'-' * len(title)}")


# ── fakes ───────────────────────────────────────────────────────────────────────────────────────────────────────────


def _get(doc, path):
    cur = doc
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _matches(doc, query):
    for key, want in (query or {}).items():
        got = _get(doc, key)
        if isinstance(want, dict):
            for op, val in want.items():
                if op == "$in" and got not in val:
                    return False
                if op == "$gte" and not (got is not None and got >= val):
                    return False
                if op == "$gt" and not (got is not None and got > val):
                    return False
                if op == "$lt" and not (got is not None and got < val):
                    return False
                if op == "$ne" and got == val:
                    return False
        elif got != want:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, *a, **k):
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __aiter__(self):
        async def gen():
            for d in self._docs:
                yield d
        return gen()


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = [dict(d) for d in (docs or [])]
        self._n = 0

    async def find_one(self, query, projection=None):
        hits = [d for d in self.docs if _matches(d, query)]
        return dict(hits[0]) if hits else None

    def find(self, query=None, projection=None):
        return _Cursor([dict(d) for d in self.docs if _matches(d, query)])

    async def insert_one(self, doc):
        doc = dict(doc)
        if "_id" not in doc:
            self._n += 1
            doc["_id"] = f"oid{self._n}"
        self.docs.append(doc)

    async def update_one(self, query, update, upsert=False):
        for d in self.docs:
            if _matches(d, query):
                d.update(update.get("$set", {}))
                return types.SimpleNamespace(matched_count=1, upserted_id=None)
        if upsert:
            doc = {**{k: v for k, v in query.items() if not isinstance(v, dict)},
                   **update.get("$setOnInsert", {}), **update.get("$set", {})}
            self.docs.append(doc)
            return types.SimpleNamespace(matched_count=0, upserted_id=doc["_id"])
        return types.SimpleNamespace(matched_count=0, upserted_id=None)

    async def count_documents(self, query):
        return sum(1 for d in self.docs if _matches(d, query))

    async def distinct(self, key, query=None):
        return sorted({d.get(key) for d in self.docs if _matches(d, query) and d.get(key) is not None})

    async def create_index(self, *a, **k):
        return "ok"


class FakeAngel:
    """A small exchange: every order and cancel is recorded; `mode` says what the next order does."""

    def __init__(self):
        self.quotes: dict[str, dict] = {}
        self.cash = 100_000.0
        self.margin = 150_000.0
        self.posts: list[tuple[str, dict]] = []
        self.orders: list[dict] = []
        self.trades: list[dict] = []
        self.mode = "complete"      # complete | open | partial | rms_reject | refuse | lost | unreached
        self.fill_px: dict[str, float] = {}
        self.margin_calls: list[list[dict]] = []
        self.hand: dict[str, int] = {}
        self.echo_tag = True
        self.n = 0

    def configured(self):
        return True

    def sent(self, kind="placeOrder"):
        return [p for path, p in self.posts if path.endswith(kind)]

    async def funds(self):
        return {"availablecash": str(self.cash), "net": str(self.cash)}

    async def full_quote(self, req):
        return {t: dict(self.quotes[t]) for toks in req.values() for t in toks if t in self.quotes}

    async def margin_batch(self, positions):
        self.margin_calls.append(positions)
        return self.margin

    def _fill(self, row, qty):
        px = self.fill_px.get(row["tradingsymbol"], row["price"])
        row["filledshares"] = str(qty)
        row["averageprice"] = px
        row["status"] = "complete" if qty == int(row["quantity"]) else "open"
        self.trades.append({"orderid": row["orderid"], "tradingsymbol": row["tradingsymbol"],
                            "transactiontype": row["transactiontype"], "fillsize": str(qty), "fillprice": str(px),
                            "producttype": "INTRADAY", "filltime": CLOCK["t"].strftime("%H:%M:%S")})

    async def _post(self, path, payload):
        self.posts.append((path, dict(payload)))
        if path.endswith("cancelOrder"):
            for o in self.orders:
                if o["orderid"] == payload["orderid"] and o["status"] == "open":
                    o["status"] = "cancelled"
            return {"status": True, "data": {"orderid": payload["orderid"]}}
        mode = self.mode
        if mode == "refuse":
            raise AngelAPIError("Angel error: Invalid symboltoken")
        if mode == "unreached":
            raise TimeoutError("connect timed out")
        self.n += 1
        row = {"orderid": f"A{self.n}", "ordertag": payload.get("ordertag") if self.echo_tag else "",
               "tradingsymbol": payload["tradingsymbol"], "transactiontype": payload["transactiontype"],
               "quantity": payload["quantity"], "price": float(payload["price"]), "producttype": "INTRADAY",
               "status": "open", "filledshares": "0", "averageprice": 0, "text": ""}
        self.orders.append(row)
        qty = int(payload["quantity"])
        if mode in ("complete", "lost"):
            self._fill(row, qty)
        elif mode == "partial":
            self._fill(row, qty // 2)
        elif mode == "rms_reject":
            row.update(status="rejected", text="RMS: margin exceeds")
        if mode == "lost":
            raise TimeoutError("read timed out")
        return {"status": True, "data": {"orderid": row["orderid"]}}

    async def order_book(self):
        return [dict(o) for o in self.orders]

    async def trade_book(self):
        return [dict(t) for t in self.trades]

    async def broker_positions(self):
        net: dict[str, int] = {}
        for o in self.orders:
            q = int(o["filledshares"])
            net[o["tradingsymbol"]] = net.get(o["tradingsymbol"], 0) + (q if o["transactiontype"] == "BUY" else -q)
        for ts, q in self.hand.items():
            net[ts] = net.get(ts, 0) + q
        return [{"tradingsymbol": ts, "producttype": "INTRADAY", "exchange": "NFO", "netqty": str(q)}
                for ts, q in net.items()]

    def hand_close(self, ts, qty, side, px):
        """The owner closes a position by hand in the Angel app."""
        self.hand[ts] = self.hand.get(ts, 0) + (qty if side == "BUY" else -qty)
        self.trades.append({"orderid": f"HAND{len(self.trades)}", "tradingsymbol": ts, "transactiontype": side,
                            "fillsize": str(qty), "fillprice": str(px), "producttype": "INTRADAY",
                            "filltime": CLOCK["t"].strftime("%H:%M:%S")})


CLOCK = {"t": datetime(2026, 12, 14, 10, 0, tzinfo=IST)}
OL._ist = lambda: CLOCK["t"]
OL._now = lambda: CLOCK["t"].astimezone(timezone.utc)
OL._mono = lambda: CLOCK["t"].timestamp()


def at(hhmm, day="2026-12-14", sec=0):
    h, m = map(int, hhmm.split(":"))
    y, mo, d = map(int, day.split("-"))
    CLOCK["t"] = datetime(y, mo, d, h, m, sec, tzinfo=IST)


def advance(seconds):
    CLOCK["t"] += timedelta(seconds=seconds)


def epoch(hhmm, day="2026-12-14", sec=0):
    h, m = map(int, hhmm.split(":"))
    y, mo, d = map(int, day.split("-"))
    return int(datetime(y, mo, d, h, m, sec, tzinfo=IST).timestamp())


PAPER = types.SimpleNamespace(premium_trades=FakeCollection())
OL._paper_db = lambda: PAPER

NIFTY_TOK, BANK_TOK = "99926000", "99926009"


def contracts():
    # tick_size 5.0 as the box's instrument master holds it: PAISE (Rs 0.05), not rupees (13 Dec 2026)
    docs = []
    n = 1000
    for exp in ("2026-12-15", "2026-12-22", "2026-12-29"):
        for k in range(25400, 25901, 50):
            for opt in ("CE", "PE"):
                n += 1
                docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "NIFTY", "expiry": exp,
                             "strike": float(k), "option_type": opt, "lot_size": 65, "tick_size": 5.0,
                             "angel_token": str(n), "angel_exchange": "NFO",
                             "angel_tradingsymbol": OL.angel_symbol("NIFTY", exp, k, opt)})
    for exp in ("2026-12-29", "2027-01-25"):
        for k in range(63000, 64501, 100):
            for opt in ("CE", "PE"):
                n += 1
                docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "BANKNIFTY", "expiry": exp,
                             "strike": float(k), "option_type": opt, "lot_size": 30, "tick_size": 5.0,
                             "angel_token": str(n), "angel_exchange": "NFO",
                             "angel_tradingsymbol": OL.angel_symbol("BANKNIFTY", exp, k, opt)})
    return docs


def token_of(ts):
    for d in OL.instruments_collection.docs:
        if d["angel_tradingsymbol"] == ts:
            return d["angel_token"]
    raise KeyError(ts)


def quote(ts, ltp, bid=None, ask=None):
    ANGEL.quotes[token_of(ts)] = {"ltp": ltp, "bid": bid if bid is not None else ltp - 0.5,
                                  "ask": ask if ask is not None else ltp + 0.5}


def index(under, ltp):
    ANGEL.quotes[NIFTY_TOK if under == "NIFTY" else BANK_TOK] = {"ltp": ltp}


ANGEL = FakeAngel()


def fresh():
    global ANGEL
    ANGEL = FakeAngel()
    OL.angel_client = ANGEL
    OL.positions_coll = FakeCollection()
    OL.state_coll = FakeCollection()
    OL.settings_coll = FakeCollection()
    OL.events_coll = FakeCollection()
    OL.instruments_collection = FakeCollection(contracts())
    PAPER.premium_trades = FakeCollection()
    OL.scalp_positions_coll = FakeCollection()          # the NIFTY 50 Option Scalping desk's positions (14 Dec 2026)
    OL.telegram_positions_coll = FakeCollection()       # the Telegram live desk's positions (1 Jan 2027)
    OL._name_warned.clear()
    OL._broker_at = -1e9
    OL._waiting.clear()
    OL._expiry_cache.clear()
    OL._funds_cache.update(at=-1e9, data=None)
    OL._costs_cache.update(at=-1e9, data=None)
    OL._paper_cache.update(at=-1e9, data=None)
    at("10:00")
    return ANGEL


def paper(acct, mkt, sym, side, entry, stop, target, t, open_=True, qty=65.0, reason=None):
    _id = f"{acct}|{mkt}|{sym}|{t}|{side}"
    PAPER.premium_trades.docs.append({"_id": _id, "acct": acct, "mkt": mkt, "book": f"{acct}|{mkt}", "sym": sym,
                                      "side": side, "date": "2026-12-14", "entry_t": t, "entry": entry,
                                      "stop": stop, "target": target, "open": open_, "qty": qty,
                                      "reason": reason, "pnl": 0.0, "setup": "TEST"})
    return _id


def close_paper(_id, reason="target", pnl=500.0):
    for d in PAPER.premium_trades.docs:
        if d["_id"] == _id:
            d.update(open=False, reason=reason, pnl=pnl)


def scalp_pos(sid, name, strike, opt, entry, hhmm, day="2026-12-14", sec=0, expiry="2026-12-15", target=0.35,
              stop=0.20):
    """A NIFTY 50 Option Scalping desk position as nifty_scalp_engine._open writes it (opened_at comes back from Mongo
    as naive UTC)."""
    pid = f"P{len(OL.scalp_positions_coll.docs) + 1:04d}"
    h, m = map(int, hhmm.split(":"))
    y, mo, d = map(int, day.split("-"))
    opened = datetime(y, mo, d, h, m, sec, tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)
    OL.scalp_positions_coll.docs.append({
        "position_id": pid, "strategy_id": sid, "strategy_name": name, "template": name.split(" · ")[0],
        "timeframe": sid.split("_")[1], "symbol": f"NIFTY-Dec2026-{strike}-{opt}", "option_type": opt,
        "strike": float(strike), "expiry": expiry, "angel_token": "x", "angel_exchange": "NFO", "side": "BUY",
        "direction": "BULLISH" if opt == "CE" else "BEARISH", "lots": 10, "lot_size": 65, "qty": 650,
        "entry_premium": entry, "target_premium": round(entry * (1 + target), 2),
        "stop_premium": round(entry * (1 - stop), 2), "status": "OPEN", "exit_reason": None, "realized_pnl": None,
        "opened_at": opened, "opened_on": day, "closed_on": None})
    return pid


def close_scalp(pid, reason="target", pnl=1000.0):
    for d in OL.scalp_positions_coll.docs:
        if d["position_id"] == pid:
            d.update(status="CLOSED", exit_reason=reason, realized_pnl=pnl, closed_on=d["opened_on"])


def run(coro):
    return asyncio.run(coro)


def on(book, lots=1):
    run(OL.set_strategy(book, on=True, lots=lots))


def positions():
    return [dict(d) for d in OL.positions_coll.docs]


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("THE STRATEGIES AND THEIR SWITCHES")

books = {p.book for p in OL.PICKS}
want = {"AX-03|NIFTY", "FP-01|NIFTY", "G39-01|BANKNIFTY", "UP-01|NIFTY", "TS-02|NIFTY"}
check("the owner's five option-buying books of 12 Dec 2026 are the desk's strategies", want <= books, sorted(books))
check("no strategy that sells options (AT2-03 was taken off on 16 Dec 2026)", "AT2-03|NIFTY_OPTS" not in books
      and not any(p.mkt == "NIFTY_OPTS" for p in OL.PICKS) and OL.BUY_ONLY is True)
try:
    run(OL.set_strategy("AT2-03|NIFTY_OPTS", on=True))
    check("AT2-03 cannot be switched on", False)
except OL.OptionLiveError:
    check("AT2-03 cannot be switched on", True)
check("every book's market is one the desk can trade", all(p.mkt in OL.MARKETS for p in OL.PICKS))
check("those five are index books", all(OL.PICKS_BY_BOOK[b].kind == "index" for b in want))

fresh()
s = run(OL.settings_map())
check("every strategy starts OFF at 1 lot", all(v["on"] is False and v["lots"] == 1 for v in s.values()))
r = run(OL.set_strategy("AX-03|NIFTY", lots=3))
check("lots are saved", r["lots"] == 3 and r["on"] is False)
for bad in (0, OL.MAX_LOTS + 1):
    try:
        run(OL.set_strategy("AX-03|NIFTY", lots=bad))
        check(f"lots {bad} refused", False)
    except OL.OptionLiveError:
        check(f"lots {bad} refused", True)
try:
    run(OL.set_strategy("ZZ-99|NIFTY", on=True))
    check("an unknown book is refused", False)
except OL.OptionLiveError:
    check("an unknown book is refused", True)

section("CONTRACT NAMES, STRIKES AND PRICES")

check("Angel's symbol for the 15 Dec 2026 25600 call", OL.angel_symbol("NIFTY", "2026-12-15", 25600, "CE")
      == "NIFTY15DEC2625600CE")
check("the paper's contract name is read", OL.parse_paper_symbol("NIFTY 15DEC26 25600 PE")
      == ("NIFTY", "2026-12-15", 25600.0, "PE"))
check("anything else is not", OL.parse_paper_symbol("NIFTY") is None and OL.parse_paper_symbol("X 1 2 FUT") is None)
check("ATM strikes round to the step", OL.atm_strike(25624.9, 50) == 25600 and OL.atm_strike(25625, 50) == 25650
      and OL.atm_strike(63549, 100) == 63500)
check("a buy's limit is above the offer, on the tick", OL.order_limit("BUY", {"ask": 100.0}, 0.05, 0.02) == 102.0
      and OL.order_limit("BUY", {"ask": 100.03}, 0.05, 0.02) == 102.05)
check("a sale's limit is below the bid, on the tick", OL.order_limit("SELL", {"bid": 100.0}, 0.05, 0.03) == 97.0)
check("no price, no limit", OL.order_limit("BUY", {}, 0.05, 0.02) is None)
check("the master's tick is in PAISE: 5.0 is Rs 0.05", OL.tick_rupees(5.0) == 0.05 and OL.tick_rupees("5") == 0.05
      and OL.tick_rupees(10) == 0.1 and OL.tick_rupees(0.05) == 0.05)
check("no usable tick on file: Rs 0.05", OL.tick_rupees(None) == 0.05 and OL.tick_rupees(0) == 0.05
      and OL.tick_rupees("x") == 0.05 and OL.tick_rupees(-5) == 0.05)
c, _why = run(OL.find_contract("NIFTY", "2026-12-15", 25600, "CE"))
check("a contract's tick, read from the master, is Rs 0.05", c is not None and c["tick_size"] == 0.05, c)
check("a sale of an option bid under Rs 5 is still priced below its bid (not on a Rs 5 step)",
      OL.order_limit("SELL", {"bid": 4.0}, c["tick_size"] if c else 5.0, 0.03) == 3.85)
check("a Rs 163 offer is bought at most 2% over it (166.30, not 170)",
      OL.order_limit("BUY", {"ask": 163.0}, c["tick_size"] if c else 5.0, 0.02) == 166.3)

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("AN INDEX BOOK: AX-03 SHORT -> BUY THE ATM PUT")

fresh()
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0, bid=119.5, ask=120.5)
run(OL.tick())
check("switched OFF: no order, no claim", ANGEL.sent() == [] and OL.state_coll.docs == [])

on("AX-03|NIFTY", lots=2)
run(OL.tick())
orders = ANGEL.sent()
check("switched ON: one real order", len(orders) == 1, orders)
o = orders[0] if orders else {}
check("it BUYS the ATM put of the nearest expiry (not today's)", o.get("transactiontype") == "BUY"
      and o.get("tradingsymbol") == "NIFTY15DEC2625650PE", o.get("tradingsymbol"))
check("2 lots = 130, a marketable LIMIT 2% over the offer, INTRADAY, tagged",
      o.get("quantity") == "130" and o.get("ordertype") == "LIMIT" and o.get("price") == "122.95"
      and o.get("producttype") == "INTRADAY" and str(o.get("ordertag", "")).startswith("OL"), o)
claim = OL.state_coll.docs[0] if OL.state_coll.docs else {}
check("the claim was written, and says ordered", claim.get("_id") == f"copy|{pid}" and claim.get("decision") == "ordered")
pos = positions()[0]
check("the position waits for its fill", pos["status"] == "PENDING")

run(OL.tick())
pos = positions()[0]
check("Angel's order book says complete: OPEN at Angel's average fill", pos["status"] == "OPEN"
      and pos["entry_price"] == 122.95 and pos["qty_open"] == 130, (pos["status"], pos.get("entry_price")))
check("the next tick orders nothing more (the claim)", len(ANGEL.sent()) == 1)

section("ITS EXITS")

quote("NIFTY15DEC2625650PE", 140.0, bid=139.5, ask=140.5)
close_paper(pid, "target")
run(OL.tick())
ex = ANGEL.sent()[1:] if len(ANGEL.sent()) > 1 else []
check("the paper trade closed: one SELL of the whole position", len(ex) == 1 and ex[0]["transactiontype"] == "SELL"
      and ex[0]["quantity"] == "130", ex)
check("its limit is 3% under the bid", ex and ex[0]["price"] == "135.30", ex[0]["price"] if ex else None)
run(OL.tick())
pos = positions()[0]
check("filled: CLOSED, booked at Angel's fill, after charges", pos["status"] == "CLOSED"
      and pos["exit_price"] == 135.3 and pos["exit_reason"] == "paper_target"
      and abs(pos["gross_pnl"] - (135.3 - 122.95) * 130) < 0.01 and pos["fees"] > 0
      and abs(pos["realized_pnl"] - (pos["gross_pnl"] - pos["fees"])) < 0.01,
      (pos.get("exit_price"), pos.get("gross_pnl"), pos.get("fees"), pos.get("realized_pnl")))
check("nothing else was sent", len(ANGEL.sent()) == 2 and ANGEL.sent("cancelOrder") == [])

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
index("NIFTY", 25760.0)            # through the paper stop, before the paper desk sees it
run(OL.tick())
check("the live index through the paper stop: exit at once", len(ANGEL.sent()) == 2
      and positions()[0].get("exit_reason") == "stop")

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
at("15:12")
run(OL.tick())
check("the desk's 15:12 square-off", len(ANGEL.sent()) == 2 and positions()[0].get("exit_reason") == "square_off")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
at("15:19")
close_paper(pid)
run(OL.tick())
check("after 15:18 no exit order: Angel's own 15:20 square-off closes it", len(ANGEL.sent()) == 1)

section("BROKER FIRST")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
ANGEL.hand_close("NIFTY15DEC2625650PE", 65, "SELL", 131.0)       # the owner sold it in the Angel app
close_paper(pid)
run(OL.tick())
pos = positions()[0]
check("Angel no longer holds it: NO exit order", len(ANGEL.sent()) == 1, ANGEL.sent()[1:])
check("booked at Angel's own closing fill", pos["status"] == "CLOSED" and pos["exit_reason"] == "broker_squared_off"
      and pos["exit_price"] == 131.0, (pos["status"], pos.get("exit_reason"), pos.get("exit_price")))

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
ANGEL.hand["NIFTY15DEC2625650PE"] = -30      # Angel shows 35 where the desk holds 65
close_paper(pid)
run(OL.tick())
pos = positions()[0]
check("Angel disagrees: marked, and NO exit order", len(ANGEL.sent()) == 1 and pos["reconcile_status"] == "mismatch")

section("THE TELEGRAM DESK HOLDS THE SAME CONTRACT (1 Jan 2027)")

PE = "NIFTY15DEC2625650PE"


def both(their_rows, angel_extra, ago=None, cancelled=None):
    """AX-03 holds 65 of PE; the Telegram desk's records say `their_rows`; Angel shows `angel_extra` more than ours.
    `ago`: the Telegram desk sent a sale of 65 so many seconds before our exit; `cancelled`: and one before that, of which
    this quantity was filled before it was cancelled."""
    fresh()
    on("AX-03|NIFTY")
    p = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
    index("NIFTY", 25660.0)
    quote(PE, 120.0)
    run(OL.tick())
    run(OL.tick())
    ANGEL.hand[PE] = angel_extra
    OL.telegram_positions_coll = FakeCollection(
        [{"_id": f"TL-{n}", "status": "OPEN", "opened_on": "2026-12-14", "exit_working": False, "leg": "BUY",
          "contract": {"tradingsymbol": PE}, "qty_open": 65, **r,
          **({"exit_orders": [*([{"order_id": "T1", "qty": 65, "filled": cancelled, "state": "placed", "status": "cancelled",
                                  "placed_at": OL._now() + timedelta(seconds=31)}] if cancelled is not None else []),
                              {"order_id": "T2", "qty": 65, "state": "placed", "placed_at": OL._now() + timedelta(seconds=40 - ago)}]}
             if ago is not None else {})}
         for n, r in enumerate(their_rows)])
    close_paper(p)
    advance(40)
    run(OL.tick())
    return positions()[0]


pos = both([{}], 65)
check("both hold 65 and Angel shows 130: no mismatch, this desk sells its own 65 and no more",
      pos.get("reconcile_status") != "mismatch" and [(o["transactiontype"], o["quantity"]) for o in ANGEL.sent()[1:]]
      == [("SELL", "65")], (pos.get("reconcile_note"), ANGEL.sent()[1:]))
run(OL.tick())
pos = positions()[0]
check("closed at its own fill, 65 stay with the Telegram desk", pos["status"] == "CLOSED"
      and pos["exit_reason"] == "paper_target" and run(ANGEL.broker_positions())[0]["netqty"] == "65",
      (pos["status"], pos.get("exit_reason")))
pos = both([{"qty_open": 65}, {"qty_open": 130}], 195)
check("two of its positions are added up", pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 2)
for extra, what in ((0, "not yet"), (65, "already")):
    pos = both([{"status": "PENDING", "qty_open": 0, "entry": {"order_id": "T1", "qty": 65}}], extra)
    check(f"its purchase is on the way and Angel shows it {what}: nothing is marked, and our exit goes out",
          pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 2, pos.get("reconcile_note"))
pos = both([{"exit_working": True}], 65, ago=5)
check("its sale is on the way and Angel shows 130, enough for both: our exit goes out at once",
      pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 2, pos.get("reconcile_note"))
pos = both([{"exit_working": True}], 0, ago=5)
check("its sale is on the way and Angel shows 65: is that without its sale already? No exit now, and nothing is marked",
      pos["status"] == "OPEN" and pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 1,
      (pos.get("reconcile_note"), ANGEL.sent()[1:]))
advance(10)
run(OL.tick())
check("... ten seconds later it is clear: our exit goes out", [(o["transactiontype"], o["quantity"]) for o in ANGEL.sent()[1:]]
      == [("SELL", "65")], ANGEL.sent()[1:])
pos = both([{"exit_working": True}], 65, ago=1, cancelled=0)
check("its first sale was cancelled unfilled, the second is on the way: only that one counts, our exit goes out at once",
      pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 2, pos.get("reconcile_note"))
pos = both([{"exit_working": True, "qty_open": 130}], 65, ago=1, cancelled=65)
check("its first sale was filled before the cancel came: both count, no exit before the book is clear",
      pos["status"] == "OPEN" and pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 1, (pos.get("reconcile_note"), ANGEL.sent()[1:]))
pos = both([{"exit_working": True}], 0, ago=2)
ANGEL.hand[PE] = -65                              # its sale was filled; the other 65 had been closed by hand
ANGEL.trades += [{"orderid": o, "tradingsymbol": PE, "transactiontype": "SELL", "fillsize": "65", "fillprice": px, "producttype": "INTRADAY"}
                 for o, px in (("T2", "119"), ("HAND", "125"))]
advance(10)
run(OL.tick())
pos = positions()[0]
check("65 of the 130 were closed by hand before its sale: this desk sells nothing that is gone, and is booked at the owner's price",
      len(ANGEL.sent()) == 1 and (pos["status"], pos["exit_price"]) == ("CLOSED", 125.0), (ANGEL.sent()[1:], pos["status"], pos.get("exit_price")))
pos = both([{}], 0)
check("the Telegram desk's 65 were closed by hand, ours are there: as before, our exit goes out",
      pos.get("reconcile_status") != "mismatch" and [(o["transactiontype"], o["quantity"]) for o in ANGEL.sent()[1:]]
      == [("SELL", "65")], (pos.get("reconcile_note"), ANGEL.sent()[1:]))
pos = both([{"qty_open": 130}], 65)
check("one of its two lots was closed by hand: there is enough for ours, our exit goes out",
      pos.get("reconcile_status") != "mismatch" and [(o["transactiontype"], o["quantity"]) for o in ANGEL.sent()[1:]]
      == [("SELL", "65")], (pos.get("reconcile_note"), ANGEL.sent()[1:]))
pos = both([{}], 130)
check("65 more than both desks hold: marked with both quantities, and NO exit order, as before", len(ANGEL.sent()) == 1
      and pos["reconcile_status"] == "mismatch" and "the Telegram desk's +65" in pos["reconcile_note"],
      pos.get("reconcile_note"))
pos = both([{}], -65)
check("Angel is flat: NO exit order (its own closing fills decide, as before)", len(ANGEL.sent()) == 1,
      (pos["status"], pos.get("reconcile_note")))
early = {"entry": {"order_id": "T1", "placed_at": OL._now() - timedelta(hours=2)}}
done = {"status": "CLOSED", "qty_open": 0, **early, "exit_orders": [{"order_id": "T2", "placed_at": OL._now() - timedelta(hours=1)}]}
for known in (True, False):
    fresh()
    on("AX-03|NIFTY")
    ANGEL.trades += [{"orderid": o, "tradingsymbol": PE, "transactiontype": side, "fillsize": "65", "fillprice": px, "producttype": "INTRADAY"}
                     for o, side, px in (("T1", "BUY", "100"), ("T2", "SELL", "110"))]
    OL.telegram_positions_coll = FakeCollection([{"_id": "TL-1", "opened_on": "2026-12-14", "contract": {"tradingsymbol": PE}, **done}] if known else [])
    paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
    index("NIFTY", 25660.0)
    quote(PE, 120.0)
    run(OL.tick())
    ANGEL.hand[PE] = -65                          # Angel's position book does not show our own purchase yet
    run(OL.tick())
    first = positions()[0]["status"]
    ANGEL.hand[PE] = 0
    advance(40)
    run(OL.tick())
    pos = positions()[0]
    if known:
        check("the Telegram desk bought and sold the contract earlier today and Angel's book runs late: its sale is not taken for ours",
              first == pos["status"] == "OPEN" and pos.get("reconcile_status") != "mismatch", (first, pos["status"], pos.get("reconcile_note")))
    else:
        check("... a sale that no desk knows is (this is how a position closed by hand is found)", pos["status"] == "CLOSED", pos["status"])
for ago, ok in ((5, True), (30, False)):
    pos = both([{"status": "CLOSED", "qty_open": 0}], 65, ago=ago)
    check(f"the Telegram desk sold its 65 {ago} s ago and Angel's book still shows them: "
          + ("it may be late, our exit goes out" if ok else "marked, as before"),
          (pos.get("reconcile_status") != "mismatch", len(ANGEL.sent())) == ((True, 2) if ok else (False, 1)), pos.get("reconcile_note"))
for what, row in (("of an earlier day", {"opened_on": "2026-12-11"}), ("closed", {"status": "CLOSED"}),
                  ("never filled", {"status": "VOID", "qty_open": 0}),
                  ("in another contract", {"contract": {"tradingsymbol": "NIFTY15DEC2625700PE"}})):
    pos = both([row], 0)
    check(f"its record {what} does not count", pos.get("reconcile_status") != "mismatch" and len(ANGEL.sent()) == 2,
          pos.get("reconcile_note"))
    pos = both([row], 65)
    check(f"... and 65 more at Angel than ours is a mismatch as before, its record {what}",
          pos["reconcile_status"] == "mismatch" and pos["reconcile_note"] == f"Angel's net +130 vs this desk's +65 in {PE}"
          and len(ANGEL.sent()) == 1, pos.get("reconcile_note"))


class Broken:
    def find(self, *a, **k):
        raise RuntimeError("the database does not answer")


_fc = FakeCollection
FakeCollection = lambda docs=None: Broken() if docs and docs[0].get("_id") == "TL-0" else _fc(docs)  # noqa: E731
pos = both([{}], 0)
check("its records cannot be read: as before, our exit goes out", pos.get("reconcile_status") != "mismatch"
      and len(ANGEL.sent()) == 2, pos.get("reconcile_note"))
pos = both([{}], 65)
check("... and Angel's 130 against our 65 is a mismatch, as before", pos["reconcile_status"] == "mismatch"
      and len(ANGEL.sent()) == 1, pos.get("reconcile_note"))
FakeCollection = _fc

section("THE SAME CONTRACT A SECOND TIME ON ONE DAY (1 Jan 2027)")


def twice(by_hand):
    """AX-03 bought and sold 65 of PE (its own sale at 130, or by hand at 130) and has just bought 65 again."""
    global second
    fresh()
    at("10:00")
    OL.telegram_positions_coll = FakeCollection([])
    on("AX-03|NIFTY")
    first = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
    index("NIFTY", 25660.0)
    quote(PE, 120.0)
    run(OL.tick())
    advance(10)
    run(OL.tick())
    advance(40)
    if by_hand:
        ANGEL.hand_close(PE, 65, "SELL", 130)
        run(OL.tick())
        close_paper(first)
    else:
        quote(PE, 130.0)
        ANGEL.fill_px[PE] = 130.0
        close_paper(first)
        run(OL.tick())
        advance(10)
        run(OL.tick())
        ANGEL.fill_px.clear()
    at("10:05")
    quote(PE, 120.0)
    second = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("10:04"))
    run(OL.tick())
    return sorted(positions(), key=lambda p: p["opened_at"])


def newest():
    return max(positions(), key=lambda p: p["opened_at"])


def sales():
    return [o["quantity"] for o in ANGEL.sent() if o["transactiontype"] == "SELL"]


for hand in (False, True):
    how = "by hand in the Angel app" if hand else "by this desk"
    rows = twice(hand)
    n = len(sales())
    check(f"the first 65 were sold {how}, and the same contract is bought again", len(rows) == 2 and rows[0]["status"] == "CLOSED"
          and rows[0]["exit_price"] == 130.0 and rows[1]["status"] == "PENDING", [(r["status"], r.get("exit_reason")) for r in rows])
    was = ANGEL.hand.get(PE, 0)
    ANGEL.hand[PE] = was - 65                     # Angel's position book still shows the zero from before the second purchase
    advance(40)                                   # so that Angel's position book is asked again in this tick
    run(OL.tick())
    pos = newest()
    check("... Angel's book runs late: the second purchase stays OPEN, it is not closed with the first sale",
          (pos["status"], pos["qty_open"], pos.get("reconcile_status")) == ("OPEN", 65, None),
          (pos["status"], pos.get("exit_reason"), pos.get("exit_price"), pos.get("reconcile_note")))
    close_paper(second)
    advance(10)
    run(OL.tick())
    check("... its exit is due while the book still shows zero: no order yet, and nothing is marked",
          newest()["status"] == "OPEN" and newest().get("reconcile_status") is None and len(sales()) == n, newest().get("reconcile_note"))
    ANGEL.hand[PE] = was
    advance(10)
    run(OL.tick())
    advance(10)
    run(OL.tick())
    check("... the book shows the 65: they are sold, once, and booked at their own price",
          newest()["status"] == "CLOSED" and sales()[n:] == ["65"] and newest()["exit_reason"] == "paper_target"
          and newest()["exit_price"] != 130.0, (newest()["status"], sales(), newest().get("exit_price")))

    twice(hand)
    n = len(sales())
    advance(10)
    run(OL.tick())
    advance(40)
    ANGEL.hand_close(PE, 65, "SELL", 111)
    run(OL.tick())
    pos = newest()
    check("the second 65 are closed by hand too: booked at that price alone, no order",
          (pos["status"], pos.get("exit_price"), pos.get("exit_reason")) == ("CLOSED", 111.0, "broker_squared_off") and len(sales()) == n,
          (pos["status"], pos.get("exit_price"), pos.get("reconcile_note")))

    twice(hand)
    n, was = len(sales()), ANGEL.hand.get(PE, 0)
    advance(10)
    run(OL.tick())
    ANGEL.hand[PE] = was - 65
    close_paper(second)
    advance(40)
    run(OL.tick())
    pos = newest()
    check("Angel still shows zero 40 s after the purchase and no sale explains it: marked, no order, not booked as closed",
          (pos["status"], pos.get("reconcile_status")) == ("OPEN", "mismatch") and len(sales()) == n, (pos["status"], pos.get("reconcile_note")))
    ANGEL.trades.append({"orderid": "H2", "tradingsymbol": PE, "transactiontype": "SELL", "fillsize": "25", "fillprice": "110",
                         "producttype": "INTRADAY", "filltime": CLOCK["t"].strftime("%H:%M:%S")})
    advance(40)
    run(OL.tick())
    pos = newest()
    check("... a sale of 25 does not explain 65 either", pos["status"] == "OPEN" and pos["reconcile_note"].endswith("only 25 of 65 closed")
          and len(sales()) == n, (pos["status"], pos.get("reconcile_note")))
    ANGEL.hand[PE] = was
    ANGEL.trades.pop()
    advance(40)
    run(OL.tick())
    run(OL.tick())
    check("... the book is right again: the mark goes and the exit goes out", sales()[n:] == ["65"], (sales(), newest().get("reconcile_note")))

rows = twice(False)
n = len(sales())
advance(10)
run(OL.tick())
ANGEL.trades = [t for t in ANGEL.trades if t["orderid"] != newest()["entry"]["order_id"]]
ANGEL.trades.append({"orderid": "H1", "tradingsymbol": PE, "transactiontype": "SELL", "fillsize": "65", "fillprice": "110", "producttype": "INTRADAY"})
ANGEL.hand[PE] = -65
advance(40)
run(OL.tick())
check("the trade book does not show our own purchase yet: it is too old to close anything", newest()["status"] == "OPEN"
      and len(sales()) == n, (newest()["status"], newest().get("reconcile_note")))

for theirs_sold in (True, False):
    fresh()
    at("10:00")
    on("AX-03|NIFTY")
    OL.telegram_positions_coll = FakeCollection([{"_id": "TL-1", "opened_on": "2026-12-14", "contract": {"tradingsymbol": PE}, "status": "CLOSED", "qty_open": 0,
                                                  "entry": {"order_id": "T1"}, "exit_orders": [{"order_id": "T2", "placed_at": OL._now() - timedelta(hours=1)}]}])
    ANGEL.trades += [{"orderid": o, "tradingsymbol": PE, "transactiontype": side, "fillsize": "65", "fillprice": px, "producttype": "INTRADAY", "filltime": tm}
                     for o, side, px, tm in (("T1", "BUY", "100", "09:50:00"), ("HAND", "SELL", "112", "09:59:57"))]
    paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
    index("NIFTY", 25660.0)
    quote(PE, 120.0)
    run(OL.tick())
    advance(10)
    run(OL.tick())
    if theirs_sold:                               # the Telegram desk sells the 65 it thinks it holds: those are ours
        ANGEL.trades.append({"orderid": "T2", "tradingsymbol": PE, "transactiontype": "SELL", "fillsize": "65", "fillprice": "118", "producttype": "INTRADAY", "filltime": "10:00:12"})
    ANGEL.hand[PE] = -65
    advance(40)
    run(OL.tick())
    pos = positions()[0]
    if theirs_sold:
        check("the Telegram desk's 65 were sold by hand before our purchase, then that desk sold 65: Angel's trades come to zero, ours is closed",
              (pos["status"], pos.get("exit_price")) == ("CLOSED", 112.0) and not sales(), (pos["status"], pos.get("exit_price"), pos.get("reconcile_note")))
    else:
        check("... Angel's trades do not come to zero: marked, not closed", (pos["status"], pos.get("reconcile_status")) == ("OPEN", "mismatch")
              and not sales(), (pos["status"], pos.get("reconcile_note")))

section("ORDERS THAT DO NOT FILL, AND LOST REPLIES")

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "open"
run(OL.tick())
advance(10)
run(OL.tick())
check("not filled within 30 s: no cancel yet", ANGEL.sent("cancelOrder") == [])
advance(25)
run(OL.tick())
check("after 30 s: cancelled", len(ANGEL.sent("cancelOrder")) == 1)
run(OL.tick())
pos = positions()[0]
check("cancelled with nothing filled: VOID, no exit", pos["status"] == "VOID" and len(ANGEL.sent()) == 1)
check("the claim says why", "not opened" in (OL.state_coll.docs[0].get("decision") or ""))

fresh()
on("AX-03|NIFTY", lots=2)
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "partial"
run(OL.tick())
advance(31)
run(OL.tick())
run(OL.tick())
pos = positions()[0]
check("half filled, then cancelled: OPEN with what filled", pos["status"] == "OPEN" and pos["qty_open"] == 65)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "lost"                 # Angel took the order; the reply never came back
run(OL.tick())
ANGEL.mode = "complete"
check("a lost reply: one order, and the position waits", len(ANGEL.sent()) == 1 and positions()[0]["status"] == "PENDING")
run(OL.tick())
pos = positions()[0]
check("found by its tag in Angel's order book: OPEN, never sent twice", pos["status"] == "OPEN"
      and pos["entry"]["order_id"] == "A1" and len(ANGEL.sent()) == 1)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "lost"
ANGEL.echo_tag = False              # an order book that does not echo the tag
run(OL.tick())
run(OL.tick())
check("without the tag: found by its shape", positions()[0]["status"] == "OPEN" and len(ANGEL.sent()) == 1)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "unreached"            # the request never got there
run(OL.tick())
ANGEL.mode = "complete"
advance(60)
run(OL.tick())
check("not in the order book after 60 s: still waiting", positions()[0]["status"] == "PENDING")
advance(61)
run(OL.tick())
check("not in the order book after 2 minutes: VOID, never re-sent", positions()[0]["status"] == "VOID"
      and len(ANGEL.sent()) == 1)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "refuse"
run(OL.tick())
run(OL.tick())
check("Angel refuses the request: VOID at once, the claim says so, never retried",
      positions()[0]["status"] == "VOID" and len(ANGEL.sent()) == 1
      and "refused" in OL.state_coll.docs[0]["decision"])

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
ANGEL.mode = "rms_reject"
run(OL.tick())
run(OL.tick())
check("Angel's RMS rejects the order: VOID with its text", positions()[0]["status"] == "VOID"
      and "RMS" in positions()[0]["void_reason"])

section("EXITS THAT DO NOT FILL, OR ARE REJECTED")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0, bid=119.5)
run(OL.tick())
run(OL.tick())
ANGEL.mode = "open"
close_paper(pid)
run(OL.tick())
advance(21)
run(OL.tick())
check("an exit not filled in 20 s is cancelled", len(ANGEL.sent("cancelOrder")) == 1)
ANGEL.mode = "complete"
run(OL.tick())
run(OL.tick())
ex = [o for o in ANGEL.sent() if o["transactiontype"] == "SELL"]
check("then sent again, 2 points lower", len(ex) == 2 and float(ex[1]["price"]) < float(ex[0]["price"]),
      [o["price"] for o in ex])
check("and the position closes on that fill", positions()[0]["status"] == "CLOSED")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
ANGEL.mode = "refuse"
close_paper(pid)
run(OL.tick())
run(OL.tick())
check("an exit Angel refuses is not re-sent at once", len([o for o in ANGEL.sent() if o["transactiontype"] == "SELL"]) == 1)
advance(31)
ANGEL.mode = "complete"
run(OL.tick())
check("it is re-sent 30 s later", len([o for o in ANGEL.sent() if o["transactiontype"] == "SELL"]) == 2)

section("THE COPY RULES")

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:35"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
check("a paper entry 25 minutes old: never copied", ANGEL.sent() == [])

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25710.0)             # 47 points against it: past half the 91-point stop distance
quote("NIFTY15DEC2625700PE", 100.0)
run(OL.tick())
check("the price ran more than half the stop distance: waits, no claim", ANGEL.sent() == []
      and OL.state_coll.docs == [])
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
check("back within it: copied", len(ANGEL.sent()) == 1)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25638.0)
run(OL.tick())
check("already at the paper target: never copied", ANGEL.sent() == [] and len(OL.state_coll.docs) == 1)

fresh()
on("AX-03|NIFTY")
ANGEL.cash = 5_000.0
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
check("not enough cash for the premium: no order, and the claim says so", ANGEL.sent() == []
      and "needs about Rs" in OL.state_coll.docs[0]["decision"])

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
for d in OL.instruments_collection.docs:
    if d["angel_tradingsymbol"] == "NIFTY15DEC2625650PE":
        d["angel_tradingsymbol"] = "NIFTY15DEC2625700PE"
run(OL.tick())
check("a contract record that names another contract: no order", ANGEL.sent() == []
      and "disagrees" in OL.state_coll.docs[0]["decision"])

fresh()
on("AX-03|NIFTY")
at("10:00", day="2026-12-15")
PAPER.premium_trades.docs.clear()
_id = paper("AX-03", "NIFTY", "NIFTY", 1, 25663.45, 25600.0, 25688.45, epoch("09:58", day="2026-12-15"))
PAPER.premium_trades.docs[-1]["date"] = "2026-12-15"
index("NIFTY", 25660.0)
quote("NIFTY22DEC2625650CE", 150.0)
run(OL.tick())
o = ANGEL.sent()[0] if ANGEL.sent() else {}
check("on an expiry day: the next expiry's ATM call for a long", o.get("tradingsymbol") == "NIFTY22DEC2625650CE",
      o.get("tradingsymbol"))

fresh()
on("G39-01|BANKNIFTY", lots=2)
paper("G39-01", "BANKNIFTY", "BANKNIFTY", 1, 64228.45, 64070.4, 64268.45, epoch("09:59"), qty=60.0)
index("BANKNIFTY", 64230.0)
quote("BANKNIFTY29DEC2664200CE", 400.0)
run(OL.tick())
o = ANGEL.sent()[0] if ANGEL.sent() else {}
check("Bank Nifty: the monthly ATM call, 100-point strikes, 2 lots of 30",
      o.get("tradingsymbol") == "BANKNIFTY29DEC2664200CE" and o.get("quantity") == "60", o)

section("BUYING ONLY; AND THE SELLING PATH, KEPT TESTED FOR IF IT IS EVER TURNED BACK ON")

SELLER = OL.Pick("AT2-03", "NIFTY_OPTS", "VWAP straddle", "AlgoTest")       # on the desk only inside this section
PICKS_AS_SHIPPED = OL.PICKS
OL.PICKS = PICKS_AS_SHIPPED + (SELLER,)
OL.PICKS_BY_BOOK[SELLER.book] = SELLER
t0 = epoch("09:59", sec=2)
fresh()
on("AT2-03|NIFTY_OPTS")
paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 CE", -1, 225.25, 332.96, None, t0)
paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 PE", -1, 100.40, 156.68, None, t0, qty=130.0)
quote("NIFTY15DEC2625600CE", 226.0)
quote("NIFTY15DEC2625600PE", 100.0)
ANGEL.cash = 900_000.0
run(OL.tick())
check("even with the money and the switch ON, a signal that opens by SELLING is refused, and says why",
      ANGEL.sent() == [] and ANGEL.margin_calls == [] and len(OL.state_coll.docs) == 2
      and all("SELLING" in d["decision"] for d in OL.state_coll.docs), [d["decision"] for d in OL.state_coll.docs])

OL.BUY_ONLY = False
fresh()
on("AT2-03|NIFTY_OPTS")
ce = paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 CE", -1, 225.25, 332.96, None, t0)
pe = paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 PE", -1, 100.40, 156.68, None, t0, qty=130.0)
quote("NIFTY15DEC2625600CE", 226.0, bid=225.5, ask=226.5)
quote("NIFTY15DEC2625600PE", 100.0, bid=99.5, ask=100.5)
ANGEL.margin = 250_000.0
run(OL.tick())
check("margin above the cash: neither leg is sold", ANGEL.sent() == [] and len(ANGEL.margin_calls) == 1
      and len(ANGEL.margin_calls[0]) == 2, ANGEL.margin_calls)
check("both claims say why", all("margin" in d["decision"] for d in OL.state_coll.docs) and len(OL.state_coll.docs) == 2)

fresh()
on("AT2-03|NIFTY_OPTS")
ce = paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 CE", -1, 225.25, 332.96, None, t0)
pe = paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 PE", -1, 100.40, 156.68, None, t0, qty=130.0)
quote("NIFTY15DEC2625600CE", 226.0, bid=225.5, ask=226.5)
quote("NIFTY15DEC2625600PE", 100.0, bid=99.5, ask=100.5)
ANGEL.cash = 300_000.0
ANGEL.margin = 180_000.0
run(OL.tick())
sells = ANGEL.sent()
check("enough margin: both legs SOLD, 1 lot each, limits under the bids",
      len(sells) == 2 and all(o["transactiontype"] == "SELL" and o["quantity"] == "65" for o in sells)
      and sells[0]["price"] == "220.95" and sells[1]["price"] == "97.50", [(o["tradingsymbol"], o["price"]) for o in sells])
check("the margin was asked once, for both legs together", len(ANGEL.margin_calls) == 1
      and {p["tradeType"] for p in ANGEL.margin_calls[0]} == {"SELL"})
run(OL.tick())
check("both legs OPEN", [p["status"] for p in positions()] == ["OPEN", "OPEN"])
quote("NIFTY15DEC2625600CE", 340.0, bid=339.5, ask=340.5)       # the call through its paper stop
run(OL.tick())
buys = [o for o in ANGEL.sent() if o["transactiontype"] == "BUY"]
check("the call's live price through its premium stop: bought back (3% over the offer)", len(buys) == 1
      and buys[0]["tradingsymbol"] == "NIFTY15DEC2625600CE" and buys[0]["price"] == "350.75", buys)
run(OL.tick())
cpos = next(p for p in positions() if p["contract"]["option_type"] == "CE")
check("a sold leg's P&L is entry minus exit, after charges", cpos["status"] == "CLOSED"
      and abs(cpos["gross_pnl"] - (220.95 - 350.75) * 65) < 0.01 and cpos["realized_pnl"] < cpos["gross_pnl"])
ppos = next(p for p in positions() if p["contract"]["option_type"] == "PE")
check("the other leg stays open on its own paper trade", ppos["status"] == "OPEN")

fresh()
on("AT2-03|NIFTY_OPTS")
paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 CE", -1, 225.25, 332.96, None, t0)
paper("AT2-03", "NIFTY_OPTS", "NIFTY 15DEC26 25600 PE", -1, 100.40, 156.68, None, t0, qty=130.0)
quote("NIFTY15DEC2625600CE", 226.0)
quote("NIFTY15DEC2625600PE", 100.0)
ANGEL.cash = 300_000.0
ANGEL.margin = 180_000.0
ANGEL.mode = "refuse"
run(OL.tick())
check("Angel refuses the first leg: the second is not sent", len(ANGEL.sent()) == 1
      and any("another leg" in d["decision"] for d in OL.state_coll.docs))
OL.BUY_ONLY = True
OL.PICKS = PICKS_AS_SHIPPED
del OL.PICKS_BY_BOOK[SELLER.book]

section("THE OWNER'S CONTROLS")

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
pid_ = positions()[0]["_id"]
run(OL.request_close(pid_))
check("Close: one SELL at once", len(ANGEL.sent()) == 2 and positions()[0]["exit_reason"] == "manual")
try:
    run(OL.request_close("OL-nope"))
    check("Close on an unknown id is refused", False)
except OL.OptionLiveError:
    check("Close on an unknown id is refused", True)

fresh()
on("AX-03|NIFTY")
on("UP-01|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
res = run(OL.close_all())
s = run(OL.settings_map())
check("Close all: every strategy OFF and every position sent its exit", not any(v["on"] for v in s.values())
      and len(ANGEL.sent()) == 2 and res["positions"] == 1)

fresh()
on("AX-03|NIFTY")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick(entries=False))
check("a tick without entries (Main Control OFF) orders nothing new", ANGEL.sent() == [])
at("15:01")
run(OL.tick())
check("past the 15:00 entry cutoff: nothing new", ANGEL.sent() == [])

section("A POSITION LEFT FROM AN EARLIER DAY")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
run(OL.tick())
run(OL.tick())
check("set-up: one position open", positions()[0]["status"] == "OPEN" and len(ANGEL.sent()) == 1)
close_paper(pid)
at("09:20", day="2026-12-15")            # the next session; Angel squared it off at 15:20 yesterday
run(OL.tick())
pos = positions()[0]
check("the next day: NO order for it (a sale would open a fresh short)", len(ANGEL.sent()) == 1, ANGEL.sent()[1:])
check("closed in the ledger at the last price seen, marked for the contract note", pos["status"] == "CLOSED"
      and pos["exit_reason"] == "broker_squared_off" and pos["reconcile_status"] == "needs_contract_note"
      and pos["exit_price"] == 120.0, (pos["status"], pos.get("exit_reason"), pos.get("exit_price")))

section("THE NIFTY 50 OPTION SCALPING BOOKS (14 Dec 2026)")

import app.services.nifty_scalp_strategies as NSS  # noqa: E402

SC_MES, SC_RN = "ns_10m_40|NIFTY_SCALP", "ns_1m_46|NIFTY_SCALP"
check("the owner's two scalping strategies are on the desk", {SC_MES, SC_RN} <= set(OL.PICKS_BY_BOOK))
MES, RN = OL.PICKS_BY_BOOK[SC_MES].name, OL.PICKS_BY_BOOK[SC_RN].name
check("their names are the scalping desk's own names for these ids", NSS.CATALOG_BY_ID["ns_10m_40"].name == MES
      and NSS.CATALOG_BY_ID["ns_1m_46"].name == RN, (MES, RN))
check("contract books of the scalping desk, with no stop or target of this desk's own",
      all(OL.PICKS_BY_BOOK[b].kind == "contract" and OL.PICKS_BY_BOOK[b].scalp for b in (SC_MES, SC_RN))
      and OL.MARKETS["NIFTY_SCALP"]["exit_levels"] is False
      and not any(OL.PICKS_BY_BOOK[b].scalp for b in want))
fresh()
s = run(OL.settings_map())
check("both start OFF at 1 lot", s[SC_MES] == {"on": False, "lots": 1, "updated_at": None}
      and s[SC_RN]["on"] is False and s[SC_RN]["lots"] == 1)
check("the contract as a paper symbol", OL.scalp_symbol({"expiry": "2026-12-15", "strike": 25600.0, "option_type": "CE"})
      == "NIFTY 15DEC26 25600 CE" and OL.scalp_symbol({"expiry": "x", "strike": 1, "option_type": "CE"}) is None)

pid = scalp_pos("ns_10m_40", MES, 25600, "CE", 100.0, "09:59", sec=50)
index("NIFTY", 25610.0)
quote("NIFTY15DEC2625600CE", 101.0, bid=100.5, ask=101.5)
run(OL.tick())
check("switched OFF: the scalping desk's position is not copied", ANGEL.sent() == [] and OL.state_coll.docs == [])

on(SC_MES, lots=2)
run(OL.tick())
orders = ANGEL.sent()
o = orders[0] if orders else {}
check("switched ON: one real BUY of the very contract the scalping desk bought", len(orders) == 1
      and o.get("tradingsymbol") == "NIFTY15DEC2625600CE" and o.get("transactiontype") == "BUY", orders)
check("2 lots = 130 at a marketable LIMIT 2% over the offer, INTRADAY", o.get("quantity") == "130"
      and o.get("price") == "103.55" and o.get("ordertype") == "LIMIT" and o.get("producttype") == "INTRADAY", o)
claim = OL.state_coll.docs[0] if OL.state_coll.docs else {}
check("its claim is the scalping desk's position", claim.get("_id") == f"copy|ns:{pid}"
      and claim.get("decision") == "ordered", claim)
run(OL.tick())
pos = positions()[0]
check("filled: OPEN, 130", pos["status"] == "OPEN" and pos["qty_open"] == 130 and pos["mkt"] == "NIFTY_SCALP",
      pos["status"])
run(OL.tick())
check("the next tick orders nothing more", len(ANGEL.sent()) == 1)
quote("NIFTY15DEC2625600CE", 160.0, bid=159.5, ask=160.5)           # far above its 135 target
run(OL.tick())
check("above the paper target: no sale of its own (it sells when the scalping desk sells)", len(ANGEL.sent()) == 1)
quote("NIFTY15DEC2625600CE", 60.0, bid=59.5, ask=60.5)              # far below its 80 stop
run(OL.tick())
check("below the paper stop: still no sale of its own", len(ANGEL.sent()) == 1)
quote("NIFTY15DEC2625600CE", 150.0, bid=149.5, ask=150.5)
close_scalp(pid, "target", 50000.0)
run(OL.tick())
sells = [x for x in ANGEL.sent() if x["transactiontype"] == "SELL"]
check("the scalping desk closed it: SOLD at once, all 130", len(sells) == 1 and sells[0]["quantity"] == "130"
      and sells[0]["tradingsymbol"] == "NIFTY15DEC2625600CE", sells)
run(OL.tick())
pos = positions()[0]
check("booked closed, with the scalping desk's reason", pos["status"] == "CLOSED"
      and pos.get("exit_reason") == "paper_target" and pos.get("realized_pnl", 0) > 0,
      (pos["status"], pos.get("exit_reason"), pos.get("realized_pnl")))
sm = run(OL.summary())
row = next(r for r in sm["strategies"] if r["book"] == SC_MES)
check("the page: its real trade, and whose paper record it shows", row["real"]["trades"] == 1
      and "Scalping" in (row.get("paper_source") or "") and row["mkt"] == "NIFTY_SCALP"
      and next(r for r in sm["strategies"] if r["book"] == "AX-03|NIFTY")["paper_source"] == "Premium Strategies paper account",
      row.get("paper_source"))

fresh()
on(SC_MES)
scalp_pos("ns_10m_40", "Doji Reversal · 10 minutes", 25600, "CE", 100.0, "09:59", sec=50)
quote("NIFTY15DEC2625600CE", 101.0, bid=100.5, ask=101.5)
run(OL.tick())
check("a position its id now gives ANOTHER rule's name is never copied", ANGEL.sent() == [] and OL.state_coll.docs == [])

fresh()
on(SC_RN)
p_closed = scalp_pos("ns_1m_46", RN, 25600, "PE", 100.0, "09:59", sec=40, target=0.25, stop=0.15)
close_scalp(p_closed, "stoploss", -500.0)
scalp_pos("ns_1m_46", RN, 25600, "PE", 100.0, "09:30", target=0.25, stop=0.15)       # 30 minutes old
quote("NIFTY15DEC2625600PE", 100.0, bid=99.5, ask=100.5)
run(OL.tick())
check("not copied: one the scalping desk already closed, or one more than 20 minutes old", ANGEL.sent() == [])

fresh()
on(SC_RN)
scalp_pos("ns_1m_46", RN, 25600, "PE", 100.0, "09:59", sec=50, target=0.25, stop=0.15)
quote("NIFTY15DEC2625600PE", 109.0, bid=108.5, ask=109.5)           # 9 over: more than half its 15-rupee stop distance
run(OL.tick())
check("the option ran more than half its stop distance: it waits, no order, no claim", ANGEL.sent() == []
      and OL.state_coll.docs == [])
quote("NIFTY15DEC2625600PE", 102.0, bid=101.5, ask=102.5)
run(OL.tick())
check("back within half the stop distance: bought", len(ANGEL.sent()) == 1
      and ANGEL.sent()[0]["tradingsymbol"] == "NIFTY15DEC2625600PE")

fresh()
on(SC_MES)
saved_db = OL._paper_db
OL._paper_db = lambda: None
scalp_pos("ns_10m_40", MES, 25600, "CE", 100.0, "09:59", sec=50)
quote("NIFTY15DEC2625600CE", 101.0, bid=100.5, ask=101.5)
run(OL.tick())
check("the scalping books do not need the Premium paper desk's database", len(ANGEL.sent()) == 1)
OL._paper_db = saved_db

fresh()
at("10:00", day="2026-12-15")                                       # a Nifty expiry day
on(SC_MES)
scalp_pos("ns_10m_40", MES, 25600, "CE", 40.0, "09:59", day="2026-12-15", sec=50, expiry="2026-12-15")
quote("NIFTY15DEC2625600CE", 40.5, bid=40.0, ask=41.0)
run(OL.tick())
check("on an expiry day it buys the same expiring contract (no next-expiry swap, unlike the index books)",
      len(ANGEL.sent()) == 1 and ANGEL.sent()[0]["tradingsymbol"] == "NIFTY15DEC2625600CE", ANGEL.sent())
index("NIFTY", 25610.0)
for ts in ("NIFTY15DEC2625600CE", "NIFTY15DEC2625600PE", "NIFTY22DEC2625600CE", "NIFTY22DEC2625600PE"):
    quote(ts, 50.0)
lc = run(OL.lot_costs(force=True))
check("its lot cost reads today's expiry, the index books' the next one", (lc["books"].get(SC_MES) or {}).get("expiry")
      == "2026-12-15" and (lc["books"].get("AX-03|NIFTY") or {}).get("expiry") == "2026-12-22",
      {b: (v or {}).get("expiry") for b, v in lc["books"].items()})

fresh()
a = scalp_pos("ns_10m_40", MES, 25600, "CE", 100.0, "09:20")
close_scalp(a, "target", 5000.0)
b = scalp_pos("ns_10m_40", MES, 25600, "PE", 100.0, "11:20")
close_scalp(b, "stoploss", -2000.0)
c = scalp_pos("ns_10m_40", "Doji Reversal · 10 minutes", 25600, "PE", 100.0, "12:20")
close_scalp(c, "target", 99999.0)
scalp_pos("ns_10m_40", MES, 25600, "CE", 100.0, "13:20")              # still open: not a closed trade
ps = run(OL.paper_stats(force=True))
r = ps.get(SC_MES) or {}
check("its paper record: the scalping desk's own closed positions of that strategy (another name not counted)",
      r.get("trades") == 2 and r.get("wins") == 1 and r.get("net_pnl") == 3000.0 and r.get("days") == 1, r)

section("THE PAGE")

fresh()
on("AX-03|NIFTY")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY15DEC2625650PE", 120.0)
quote("NIFTY15DEC2625650CE", 130.0)
run(OL.tick())
run(OL.tick())
quote("NIFTY15DEC2625650PE", 140.0)
close_paper(pid)
run(OL.tick())
run(OL.tick())
sm = run(OL.summary())
row = next(s for s in sm["strategies"] if s["book"] == "AX-03|NIFTY")
check("the summary lists every strategy with its switch and lots", len(sm["strategies"]) == len(OL.PICKS)
      and row["on"] is True and row["lots"] == 1)
check("its real record: 1 trade, a win, net after charges", row["real"]["trades"] == 1 and row["real"]["wins"] == 1
      and row["real"]["net_pnl"] > 0 and row["real"]["days"] == 1, row["real"])
check("the cost of a lot is shown", (row.get("cost") or {}).get("lot_size") == 65
      and (row.get("cost") or {}).get("premium_per_lot"), row.get("cost"))
check("today's decision is listed", any(d["decision"] == "ordered" for d in sm["decisions"]))
dd = run(OL.daily())
check("the day's net P&L", len(dd) == 1 and dd[0]["date"] == "2026-12-14" and dd[0]["trades"] == 1)
log = run(OL.order_log())
check("the order log has every order", sum(1 for e in log if e["kind"] == "order") == 2)

section("THE API")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.routes import option_live as routes  # noqa: E402

fresh()
api = FastAPI()
api.include_router(routes.router)
api.dependency_overrides[get_current_user] = lambda: {"email": "test"}
client = TestClient(api)
r = client.post("/api/option-live/strategy", json={"book": "AX-03|NIFTY", "on": True})
check("switching ON without the confirmation is refused", r.status_code == 400
      and not run(OL.settings_map())["AX-03|NIFTY"]["on"], r.text[:120])
r = client.post("/api/option-live/strategy", json={"book": "AX-03|NIFTY", "on": True, "confirm": "REAL MONEY"})
check("with it, the strategy is ON", r.status_code == 200 and r.json()["on"] is True, r.text[:120])
r = client.post("/api/option-live/strategy", json={"book": "AX-03|NIFTY", "on": False})
check("switching OFF needs no confirmation", r.status_code == 200 and r.json()["on"] is False)
r = client.post("/api/option-live/strategy", json={"book": "AX-03|NIFTY", "lots": OL.MAX_LOTS + 1})
check("lots above the top are refused", r.status_code == 422)
r = client.post("/api/option-live/close-all", json={})
check("Close all without the confirmation is refused", r.status_code == 400)
r = client.post("/api/option-live/positions/OL-none/close")
check("Close on an unknown position is a 404", r.status_code == 404)
r = client.get("/api/option-live/positions?status=open")
check("positions read", r.status_code == 200 and r.json() == {"positions": []})

section("MAIN CONTROL")

from app.services import desk_switches as sw  # noqa: E402
from app.services.module_registry import REGISTRY, is_exit, resolve  # noqa: E402

check("the module is registered, drains, and is REAL MONEY", "option_live" in REGISTRY
      and REGISTRY["option_live"].drains and "option_live" in sw.REAL_MONEY)
check("its API resolves to it", resolve("/api/option-live/summary") == "option_live")
check("Close and Close all pass while it is OFF", is_exit("POST", "/api/option-live/positions/OL-1/close")
      and is_exit("POST", "/api/option-live/close-all"))
check("switching a strategy on does not", not is_exit("POST", "/api/option-live/strategy"))

print(f"\n{'ALL PASSED' if not FAILURES else f'{len(FAILURES)} FAILED: ' + '; '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
