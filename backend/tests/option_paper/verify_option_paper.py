"""Option Paper Trades (PAPER MONEY): does every option-BUYING strategy trade its own Rs 50,000 account, 1 lot a trade, by
the live desk's rules - can it ever open by selling - and can it ever touch the live desk?

Run:  python backend/tests/option_paper/verify_option_paper.py

No Mongo, no Angel, no network. The collections are in-memory fakes and Angel One is a fake that answers quotes only:
its order, cancel, order-book and position calls RAISE, so any order this desk tried to send would fail the run. The
live desk's own collections are fakes too, watched for any write.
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

import app.services.option_live_engine as LE  # noqa: E402
import app.services.option_paper_engine as OP  # noqa: E402

FAILURES: list[str] = []
IST = LE.IST


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}\n{'-' * len(title)}")


# ── fakes ───────────────────────────────────────────────────────────────────────────────────────────────────────────


def _matches(doc, query):
    for key, want in (query or {}).items():
        got = doc.get(key)
        if isinstance(want, dict):
            for op, val in want.items():
                if op == "$in" and got not in val:
                    return False
                if op == "$gte" and not (got is not None and got >= val):
                    return False
                if op == "$gt" and not (got is not None and got > val):
                    return False
                if op == "$ne" and got == val:
                    return False
        elif got != want:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, key=None, order=1):
        k = key if isinstance(key, str) else key[0][0]
        self._docs = sorted(self._docs, key=lambda d: str(d.get(k)), reverse=order == -1)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __aiter__(self):
        async def gen():
            for d in self._docs:
                yield d
        return gen()


class DuplicateKeyError(Exception):
    pass


class FakeCollection:
    def __init__(self, docs=None, name=""):
        self.docs = [dict(d) for d in (docs or [])]
        self.writes = 0
        self.name = name

    async def find_one(self, query, projection=None):
        hits = [d for d in self.docs if _matches(d, query)]
        return dict(hits[0]) if hits else None

    def find(self, query=None, projection=None):
        return _Cursor([dict(d) for d in self.docs if _matches(d, query)])

    async def insert_one(self, doc):
        self.writes += 1
        if any(d.get("_id") == doc.get("_id") for d in self.docs):
            raise OP.DuplicateKeyError("duplicate")
        self.docs.append(dict(doc))

    async def update_one(self, query, update, upsert=False):
        self.writes += 1
        for d in self.docs:
            if _matches(d, query):
                d.update(update.get("$set", {}))
                return types.SimpleNamespace(matched_count=1)
        return types.SimpleNamespace(matched_count=0)

    async def distinct(self, key, query=None):
        return sorted({d.get(key) for d in self.docs if _matches(d, query) and d.get(key) is not None})

    async def create_index(self, *a, **k):
        return "ok"


class QuotesOnlyAngel:
    """Answers quotes. Every other call is the failure this test exists to catch."""

    def __init__(self):
        self.quotes: dict[str, dict] = {}
        self.calls = 0
        self.fail = False
        self.forbidden: list[str] = []

    def configured(self):
        return True

    async def full_quote(self, req):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Angel error: quote refused")
        return {t: dict(self.quotes[t]) for toks in req.values() for t in toks if t in self.quotes}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        async def boom(*a, **k):
            self.forbidden.append(name)
            raise AssertionError(f"the paper desk called Angel's {name}")
        return boom


CLOCK = {"t": datetime(2026, 12, 17, 10, 0, tzinfo=IST)}
LE._ist = lambda: CLOCK["t"]
LE._now = lambda: CLOCK["t"].astimezone(timezone.utc)
LE._mono = lambda: CLOCK["t"].timestamp()
LE._today = lambda: CLOCK["t"].date().isoformat()
OP.DuplicateKeyError = DuplicateKeyError

DAY = "2026-12-17"                      # Thursday; the Nifty weekly expiry is Tuesday 22 Dec
NIFTY_TOK, BANK_TOK = "99926000", "99926009"
PAPER = types.SimpleNamespace(premium_trades=FakeCollection(name="premium_trades"))
LE._paper_db = lambda: PAPER


def at(hhmm, day=DAY, sec=0):
    y, mo, d = map(int, day.split("-"))
    h, m = map(int, hhmm.split(":"))
    CLOCK["t"] = datetime(y, mo, d, h, m, sec, tzinfo=IST)


def epoch(hhmm, day=DAY, sec=0):
    y, mo, d = map(int, day.split("-"))
    h, m = map(int, hhmm.split(":"))
    return int(datetime(y, mo, d, h, m, sec, tzinfo=IST).timestamp())


def contracts():
    docs, n = [], 1000
    for exp in ("2026-12-22", "2026-12-29"):
        for k in range(25400, 26001, 50):
            for opt in ("CE", "PE"):
                n += 1
                docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "NIFTY", "expiry": exp, "strike": float(k),
                             "option_type": opt, "lot_size": 65, "tick_size": 5.0, "angel_token": str(n),
                             "angel_exchange": "NFO", "angel_tradingsymbol": LE.angel_symbol("NIFTY", exp, k, opt)})
    for k in range(63800, 64401, 100):
        for opt in ("CE", "PE"):
            n += 1
            docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "BANKNIFTY", "expiry": "2026-12-29",
                         "strike": float(k), "option_type": opt, "lot_size": 30, "tick_size": 5.0, "angel_token": str(n),
                         "angel_exchange": "NFO", "angel_tradingsymbol": LE.angel_symbol("BANKNIFTY", "2026-12-29", k, opt)})
    return docs


ANGEL = QuotesOnlyAngel()


def fresh():
    global ANGEL
    ANGEL = QuotesOnlyAngel()
    LE.angel_client = ANGEL
    for name in ("positions_coll", "state_coll", "settings_coll", "events_coll"):
        setattr(LE, name, FakeCollection(name=f"LIVE {name}"))
    LE.scalp_positions_coll = FakeCollection(name="nifty_scalp_positions")
    LE.instruments_collection = FakeCollection(contracts())
    PAPER.premium_trades = FakeCollection(name="premium_trades")
    OP.positions_coll = FakeCollection(name="option_paper_positions")
    OP.state_coll = FakeCollection(name="option_paper_state")
    OP._decided.clear()
    OP._last.update(at=None, notes=[])
    LE._waiting.clear()
    LE._expiry_cache.clear()
    at("10:00")


def token_of(ts):
    return next(d["angel_token"] for d in LE.instruments_collection.docs if d["angel_tradingsymbol"] == ts)


def quote(ts, ltp, bid=None, ask=None):
    ANGEL.quotes[token_of(ts)] = {"ltp": ltp, "bid": ltp - 0.5 if bid is None else bid, "ask": ltp + 0.5 if ask is None else ask}


def index(under, ltp):
    ANGEL.quotes[NIFTY_TOK if under == "NIFTY" else BANK_TOK] = {"ltp": ltp}


def paper(acct, mkt, sym, side, entry, stop, target, t, day=DAY):
    _id = f"{acct}|{mkt}|{sym}|{t}|{side}"
    PAPER.premium_trades.docs.append({"_id": _id, "acct": acct, "mkt": mkt, "book": f"{acct}|{mkt}", "sym": sym, "side": side,
                                      "date": day, "entry_t": t, "entry": entry, "stop": stop, "target": target,
                                      "open": True, "qty": 65.0, "reason": None, "pnl": 0.0, "setup": "TEST"})
    return _id


def close_paper(_id, reason="target"):
    for d in PAPER.premium_trades.docs:
        if d["_id"] == _id:
            d.update(open=False, reason=reason)


def scalp_pos(sid, name, strike, opt, entry, hhmm, sec=0, expiry="2026-12-22"):
    pid = f"P{len(LE.scalp_positions_coll.docs) + 1:04d}"
    y, mo, d = map(int, DAY.split("-"))
    h, m = map(int, hhmm.split(":"))
    opened = datetime(y, mo, d, h, m, sec, tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)
    LE.scalp_positions_coll.docs.append({
        "position_id": pid, "strategy_id": sid, "strategy_name": name, "template": name.split(" · ")[0],
        "option_type": opt, "strike": float(strike), "expiry": expiry, "entry_premium": entry,
        "target_premium": round(entry * 1.35, 2), "stop_premium": round(entry * 0.8, 2), "status": "OPEN",
        "exit_reason": None, "realized_pnl": None, "opened_at": opened, "opened_on": DAY, "closed_on": None})
    return pid


def run(coro):
    return asyncio.run(coro)


def pos(book=None):
    return [p for p in OP.positions_coll.docs if book is None or p["book"] == book]


def live_writes():
    return sum(getattr(LE, n).writes for n in ("positions_coll", "state_coll", "settings_coll", "events_coll"))


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("THE ACCOUNTS")

fresh()
sm = run(OP.summary())
buying = [p.book for p in LE.PICKS if p.mkt != "NIFTY_OPTS"]
check("every strategy of the live desk that BUYS options has a paper account, and only those",
      [s["book"] for s in sm["strategies"]] == buying and len(buying) >= 7, [s["acct"] for s in sm["strategies"]])
check("AT2-03, the straddle seller, is on neither desk", "AT2-03|NIFTY_OPTS" not in LE.PICKS_BY_BOOK
      and "AT2-03|NIFTY_OPTS" not in OP.PICKS_BY_BOOK)
check("each starts at Rs 50,000, 1 lot a trade, always on (no switch, no lots)", all(
    s["start_cash"] == 50_000 and s["equity"] == 50_000 and s["lots"] == 1 and "on" not in s for s in sm["strategies"]))
check("the whole desk: that many x Rs 50,000", sm["totals"]["start"] == 50_000 * len(buying) and sm["totals"]["trades"] == 0)

section("AN INDEX STRATEGY: AX-03 SHORT -> 1 LOT OF THE ATM PUT AT THE OFFER")

fresh()
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY22DEC2625650PE", 120.0, bid=119.5, ask=120.5)
run(OP.tick())
p = (pos("AX-03|NIFTY") or [{}])[0]
check("one paper position: 1 lot (65) of the ATM put, nearest expiry, bought at the offer",
      len(pos()) == 1 and p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650PE" and p.get("leg") == "BUY"
      and p.get("qty") == 65 and p.get("lots") == 1 and p.get("entry_price") == 120.5, p.get("entry_price"))
check("its account pays the premium", run(OP.account_cash("AX-03|NIFTY")) == round(50_000 - 120.5 * 65, 2))
run(OP.tick())
check("the same paper trade is taken once", len(pos()) == 1)
index("NIFTY", 25755.0)                                                # through the paper stop
quote("NIFTY22DEC2625650PE", 85.0, bid=84.5, ask=85.5)
run(OP.tick())
p = pos("AX-03|NIFTY")[0]
gross = round((84.5 - 120.5) * 65, 2)
check("Nifty at the paper stop: sold at the bid, net after Angel's charges", p["status"] == "CLOSED"
      and p["exit_reason"] == "stop" and p["exit_price"] == 84.5 and p["gross_pnl"] == gross
      and p["realized_pnl"] == round(gross - p["fees"], 2) and p["fees"] > 0, (p["exit_reason"], p["realized_pnl"]))
sm = run(OP.summary())
a = next(s for s in sm["strategies"] if s["book"] == "AX-03|NIFTY")
check("the account: Rs 50,000 + its closed P&L; return on Rs 50,000; the day listed", a["equity"] == round(50_000 + p["realized_pnl"], 2)
      and a["net_pnl"] == p["realized_pnl"] and a["return_pct"] == round(p["realized_pnl"] / 50_000 * 100, 2)
      and a["by_day"] == [{"date": DAY, "pnl": p["realized_pnl"]}] and a["trades"] == 1 and a["wins"] == 0, a["equity"])
check("the desk's totals count it", sm["totals"]["net_pnl"] == p["realized_pnl"] and sm["totals"]["today_net"] == p["realized_pnl"])

section("ITS OTHER EXITS")

for label, act, want in (("the paper trade closing", "paper", "paper_target"), ("the 15:12 square-off", "clock", "square_off")):
    fresh()
    pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("14:50") if act == "clock" else epoch("09:58"))
    if act == "clock":
        at("14:52")
    index("NIFTY", 25660.0)
    quote("NIFTY22DEC2625650PE", 120.0, bid=119.5, ask=120.5)
    run(OP.tick())
    if act == "paper":
        close_paper(pid, "target")
    else:
        at("15:12")
    run(OP.tick())
    p = pos("AX-03|NIFTY")[0]
    check(f"closed by {label}", p["status"] == "CLOSED" and p["exit_reason"] == want, p.get("exit_reason"))

fresh()
at("14:50")
pid = paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("14:49"))
index("NIFTY", 25660.0)
quote("NIFTY22DEC2625650PE", 120.0, bid=119.5, ask=120.5)
run(OP.tick())
del ANGEL.quotes[token_of("NIFTY22DEC2625650PE")]
at("15:13")
run(OP.tick())
check("no price at the square-off: it waits for one", pos()[0]["status"] == "OPEN")
at("15:20")
run(OP.tick())
p = pos()[0]
check("still none by 15:20: booked at the last price seen, marked estimated", p["status"] == "CLOSED"
      and p["exit_estimated"] is True and p["exit_price"] == 120.0 and p["exit_reason"] == "square_off", p["exit_price"])

section("THE COPY RULES ARE THE LIVE DESK'S")

fresh()
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25715.0)                                                # 51 of its 91-point stop distance
quote("NIFTY22DEC2625700PE", 100.0)
quote("NIFTY22DEC2625650PE", 80.0)
run(OP.tick())
check("price ran more than half the stop distance: waits, nothing decided", pos() == [] and OP.state_coll.docs == [])
index("NIFTY", 25665.0)
run(OP.tick())
check("back inside: taken", len(pos()) == 1)

fresh()
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25760.0)                                                # beyond its stop
run(OP.tick())
d = OP.state_coll.docs
check("beyond the paper stop: skipped once, with the reason", pos() == [] and len(d) == 1 and "stop" in d[0]["decision"], d)

fresh()
at("15:01")
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("14:59"))
index("NIFTY", 25660.0)
run(OP.tick())
check("no new entry from 15:00", pos() == [] and OP.state_coll.docs == [])

section("MONEY: RS 50,000 AN ACCOUNT")

fresh()
OP.positions_coll.docs.append({"_id": "op|old", "book": "FP-01|NIFTY", "status": "CLOSED", "leg": "BUY", "entry_price": 1.0,
                               "qty": 65, "realized_pnl": -45_000.0, "closed_on": DAY, "opened_on": DAY})
paper("FP-01", "NIFTY", "NIFTY", 1, 25650.0, 25590.0, 25710.0, epoch("09:58"))
index("NIFTY", 25655.0)
quote("NIFTY22DEC2625650CE", 130.0, ask=130.5)
run(OP.tick())
d = OP.state_coll.docs
check("an account with Rs 5,000 left cannot pay Rs 8,482 of premium: skipped, and it says so", len(pos("FP-01|NIFTY")) == 1
      and len(d) == 1 and "premium" in d[0]["decision"] and "5,000" in d[0]["decision"], d[0]["decision"] if d else None)
check("one account's loss is its own: AX-03 still has Rs 50,000", run(OP.account_cash("AX-03|NIFTY")) == 50_000)

section("OPTION BUYING ONLY: IT NEVER OPENS BY SELLING")

fresh()
t0 = epoch("09:59")
ce = paper("AT2-03", "NIFTY_OPTS", "NIFTY 22DEC26 25650 CE", -1, 130.0, 200.0, None, t0)
pe = paper("AT2-03", "NIFTY_OPTS", "NIFTY 22DEC26 25650 PE", -1, 120.0, 190.0, None, t0)
quote("NIFTY22DEC2625650CE", 131.0, bid=130.5, ask=131.5)
quote("NIFTY22DEC2625650PE", 121.0, bid=120.5, ask=121.5)
run(OP.tick())
check("AT2-03 sold its straddle: nothing traded, nothing decided here", pos() == [] and OP.state_coll.docs == [])

fresh()
seller = LE.Pick("XX-01", "NIFTY_OPT", "a contract strategy whose signal opens by selling")
saved_lists = (dict(LE.PICKS_BY_BOOK), dict(OP.PICKS_BY_BOOK))
LE.PICKS_BY_BOOK[seller.book] = OP.PICKS_BY_BOOK[seller.book] = seller
paper("XX-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", -1, 130.0, 200.0, None, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 131.0, bid=130.5, ask=131.5)
run(OP.tick())
d = OP.state_coll.docs
check("a signal that opens by SELLING is refused whatever its strategy, and says why", pos() == [] and len(d) == 1
      and "SELLING" in d[0]["decision"], d[0]["decision"] if d else None)
for live, was in zip((LE.PICKS_BY_BOOK, OP.PICKS_BY_BOOK), saved_lists):
    live.clear()
    live.update(was)

fresh()
for a, m, s in (("AX-03", "NIFTY", -1), ("FP-01", "NIFTY", 1), ("G39-01", "BANKNIFTY", -1)):
    e = {"NIFTY": 25650.0, "BANKNIFTY": 64100.0}[m]
    paper(a, m, m, s, e, e - s * 60, e + s * 60, epoch("09:59"))
index("NIFTY", 25650.0)
index("BANKNIFTY", 64100.0)
for ts in ("NIFTY22DEC2625650PE", "NIFTY22DEC2625650CE", "BANKNIFTY29DEC2664100PE"):
    quote(ts, 120.0)
run(OP.tick())
got = {p["acct"]: p["contract"]["option_type"] for p in pos()}
check("long and short signals alike BUY: a short buys the put, a long the call", got == {"AX-03": "PE", "FP-01": "CE", "G39-01": "PE"}
      and all(p["leg"] == "BUY" for p in pos()), got)

section("A SCALPING STRATEGY: THE SAME OPTION, UNTIL THAT DESK SELLS")

fresh()
name = LE.PICKS_BY_BOOK["ns_10m_40|NIFTY_SCALP"].name
sp = scalp_pos("ns_10m_40", name, 25650, "CE", 100.0, "09:59", sec=30)
quote("NIFTY22DEC2625650CE", 101.0, bid=100.5, ask=101.5)
run(OP.tick())
p = (pos("ns_10m_40|NIFTY_SCALP") or [{}])[0]
check("bought: the very contract, 1 lot, at the offer", p.get("qty") == 65 and p.get("entry_price") == 101.5
      and p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650CE", p.get("entry_price"))
quote("NIFTY22DEC2625650CE", 160.0, bid=159.5, ask=160.5)
run(OP.tick())
check("above that desk's target: held (it sells when that desk sells)", pos("ns_10m_40|NIFTY_SCALP")[0]["status"] == "OPEN")
for d in LE.scalp_positions_coll.docs:
    if d["position_id"] == sp:
        d.update(status="CLOSED", exit_reason="target")
run(OP.tick())
p = pos("ns_10m_40|NIFTY_SCALP")[0]
check("that desk sold: sold at the bid", p["status"] == "CLOSED" and p["exit_price"] == 159.5
      and p["exit_reason"] == "paper_target", (p["status"], p["exit_price"]))

section("THE LIVE DESK IS NEVER TOUCHED")

fresh()
LE.state_coll.docs.append({"_id": "copy|already copied live"})          # a live claim must not block the paper desk
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY22DEC2625650PE", 120.0)
run(OP.tick())
run(OP.summary())
check("the paper desk trades whatever the live desk did or did not copy", len(pos()) == 1)
check("no write to any of the live desk's records", live_writes() == 0, live_writes())
check("no claim of the live desk's kind: its own are 'paper|...'", all(d["_id"].startswith("paper|") for d in OP.state_coll.docs))
check("no order, cancel or account call to Angel: quotes only", ANGEL.forbidden == [] and ANGEL.calls > 0, ANGEL.forbidden)
src = (Path(OP.__file__)).read_text(encoding="utf-8")
check("the module cannot order: no order path or order call in it", not any(
    w in src for w in ("placeOrder", "cancelOrder", "_send(", "_cancel(", "ORDER_PATH", "_post(", "request_close", "close_all")))

section("RESTARTS, BAD READS, LEFT-OVERS")

fresh()
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
index("NIFTY", 25660.0)
quote("NIFTY22DEC2625650PE", 120.0)
run(OP.tick())
OP._decided.clear()                                                    # a restart forgets the in-memory list
run(OP.tick())
check("after a restart the same paper trade is not taken twice", len(pos()) == 1 and len(OP.state_coll.docs) == 1)

ANGEL.fail = True
index("NIFTY", 25760.0)
run(OP.tick())
check("quotes refused: the pass survives and the position is kept", pos()[0]["status"] == "OPEN")
ANGEL.fail = False

saved = LE._paper_entries
async def boom(*a, **k):
    raise RuntimeError("the paper desk's database is down")
LE._paper_entries = boom
run(OP.tick())
LE._paper_entries = saved
check("the entry reader failing does not stop an exit: the stop still closes it", pos()[0]["status"] == "CLOSED"
      and pos()[0]["exit_reason"] == "stop")

fresh()
at("10:00", day="2026-12-18")
OP.positions_coll.docs.append({"_id": "op|y", "book": "AX-03|NIFTY", "acct": "AX-03", "mkt": "NIFTY", "status": "OPEN",
                               "leg": "BUY", "entry_price": 120.5, "qty": 65, "ltp": 111.0, "opened_on": DAY,
                               "paper_id": "y", "paper": {"side": -1, "stop": 1.0, "target": None}, "basis": "index",
                               "underlying": "NIFTY", "contract": {"token": token_of("NIFTY22DEC2625650PE"), "tradingsymbol": "NIFTY22DEC2625650PE"}})
run(OP.tick())
p = pos()[0]
check("left open from an earlier day: closed at its last price, marked estimated", p["status"] == "CLOSED"
      and p["exit_reason"] == "missed_square_off" and p["exit_price"] == 111.0 and p["exit_estimated"] is True, p["exit_reason"])

section("THE PAGE")

fresh()
paper("AX-03", "NIFTY", "NIFTY", -1, 25663.45, 25754.45, 25638.45, epoch("09:58"))
paper("G39-01", "BANKNIFTY", "BANKNIFTY", 1, 64100.0, 63950.0, 64140.0, epoch("09:59"))
index("NIFTY", 25660.0)
index("BANKNIFTY", 64105.0)
quote("NIFTY22DEC2625650PE", 120.0)
quote("BANKNIFTY29DEC2664100CE", 600.0, bid=598.0, ask=602.0)
run(OP.tick())
sm = run(OP.summary())
check("two strategies trading side by side, a Bank Nifty lot of 30 among them", len(sm["open_positions"]) == 2
      and {p["qty"] for p in sm["open_positions"]} == {65, 30}, [(p["acct"], p["qty"]) for p in sm["open_positions"]])
check("today's decisions are listed", len(sm["decisions"]) == 2 and all(d["decision"] == "taken" for d in sm["decisions"]))
check("the page says paper only, its rules and its last pass", sm["desk"]["paper_only"] is True and sm["desk"]["lots"] == 1
      and sm["desk"]["square_off"] == LE.SQUARE_OFF_HHMM and sm["desk"]["last_tick"])
rows = run(OP.positions("OPEN"))
check("the rows carry what the page draws", all(r["tradingsymbol"] and r["paper"] and r["opened_at"] for r in rows))

section("THE API AND ITS PLACE")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.routes import option_paper as routes  # noqa: E402
from app.services.module_registry import resolve  # noqa: E402

app = FastAPI()
app.include_router(routes.router)
app.dependency_overrides[get_current_user] = lambda: {"id": "t"}
client = TestClient(app)
r = client.get("/api/option-paper/summary")
check("GET /summary answers", r.status_code == 200 and len(r.json()["strategies"]) == len(OP.PICKS))
check("GET /positions filters by account", client.get("/api/option-paper/positions?book=AX-03|NIFTY").status_code == 200
      and client.get("/api/option-paper/positions?book=AT2-03|NIFTY_OPTS").status_code == 404)
methods = {m for r in routes.router.routes for m in getattr(r, "methods", set())}
check("the API is read only: nothing here can switch, size, close or order", methods <= {"GET", "HEAD"}, methods)
check("not the live module's API: Main Control's live switch does not reach it", resolve("/api/option-paper/summary")
      != "option_live", resolve("/api/option-paper/summary"))

print()
if FAILURES:
    print("FAILED:", len(FAILURES))
    for f in FAILURES:
        print("  -", f)
    sys.exit(1)
print("ALL PASSED")
