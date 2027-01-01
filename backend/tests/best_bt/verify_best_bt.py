"""Best Backtested Strategies (PAPER MONEY): do the 63 option-buying books of the owner's 19 Dec 2026 backtest tables, and
the 15 versions of AX-03 and the 12 YouTube strategies added on 22 Dec, the ten range breakouts of 24 Dec and the swapped one of 25 Dec, each trade
their own Rs 50,000 account, 1 lot a trade, the way their backtests priced them - can one ever open by selling, and can the desk ever write to a desk it
copies or send an order?

Run:  python backend/tests/best_bt/verify_best_bt.py            (and once with BEST_BT_DESK_PRICES=0: this module's own live prices)

No Mongo, no Angel, no network: in-memory collections, a fake Angel One that answers quotes and candles only (any other
call fails the run) and a fake clock. The desks it copies (the Premium paper desk, the NIFTY 50 Option Scalping desk, the
Strategy Factory's Index Option Buying tab) are fakes watched for any write.
"""

import asyncio
import re
import sys
import types
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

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
import app.services.best_bt_engine as BB  # noqa: E402

ON = BB.DESK_PRICES                          # a copy of the Premium desk is the desk's trade (28 Dec 2026, best_bt_desk.py)

FAILURES: list[str] = []
IST = LE.IST


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail != '' else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}\n{'-' * len(title)}")


# ── fakes ───────────────────────────────────────────────────────────────────────────────────────────────────────────


def _matches(doc, query):
    for key, want in (query or {}).items():
        if key == "$or":
            if not any(_matches(doc, q) for q in want):
                return False
            continue
        got = doc.get(key)
        if isinstance(want, dict) and want and all(str(k).startswith("$") for k in want):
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
            raise BB.DuplicateKeyError("duplicate")
        self.docs.append(dict(doc))

    async def update_one(self, query, update, upsert=False):
        self.writes += 1
        for d in self.docs:
            if _matches(d, query):
                d.update(update.get("$set", {}))
                return types.SimpleNamespace(matched_count=1)
        if upsert:
            new = {k: v for k, v in query.items() if not isinstance(v, dict)}
            new.update(update.get("$set", {}))
            self.docs.append(new)
        return types.SimpleNamespace(matched_count=0)

    async def distinct(self, key, query=None):
        return sorted({d.get(key) for d in self.docs if _matches(d, query) and d.get(key) is not None})

    async def create_index(self, *a, **k):
        return "ok"


class FakeAngel:
    """Quotes and candles. Every other call is the failure this test exists to catch."""

    def __init__(self):
        self.quotes: dict[str, dict] = {}
        self.rows: dict[tuple[str, str], dict[str, list]] = {}     # (token, resolution) -> day -> rows
        self.calls = Counter()
        self.fail_quotes = False
        self.fail_candles = False
        self.asked: list[tuple[str, str, str]] = []                # every candle request: token, resolution, its first day
        self.forbidden: list[str] = []

    def configured(self):
        return True

    async def full_quote(self, req):
        self.calls["full_quote"] += 1
        if self.fail_quotes:
            raise RuntimeError("Angel error: quote refused")
        return {t: dict(self.quotes[t]) for toks in req.values() for t in toks if t in self.quotes}

    async def candles(self, exchange, token, resolution, frm, to, **k):
        self.calls["candles"] += 1
        self.asked.append((str(token), resolution, frm[:10]))
        if self.fail_candles:
            raise RuntimeError("Angel error: candles refused")
        lo, hi = datetime.strptime(frm, "%Y-%m-%d %H:%M"), datetime.strptime(to, "%Y-%m-%d %H:%M")
        out = []
        for day in sorted(self.rows.get((str(token), resolution), {})):
            for r in self.rows[(str(token), resolution)][day]:
                ts = datetime.fromisoformat(r[0]).replace(tzinfo=None)
                if lo <= ts <= hi:
                    out.append(list(r))
        return out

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

DAY, PREV = "2026-12-17", "2026-12-16"      # Thursday; the Nifty weekly expiry is Tuesday 22 Dec, Bank Nifty's 29 Dec
NIFTY_TOK, BANK_TOK, VIX_TOK = "99926000", "99926009", "99926017"
NIFTY_EXP = ("2026-12-22", "2026-12-29", "2027-01-05")
BANK_EXP = ("2026-12-29", "2027-01-26")
PAPER = types.SimpleNamespace(premium_trades=FakeCollection(name="premium_trades"))
LE._paper_db = lambda: PAPER
SOURCES: list[FakeCollection] = []           # every source collection handed out, watched for writes
LIVE = ("positions_coll", "state_coll", "settings_coll", "events_coll")
FAC = FakeCollection(name="factory_desk_positions")
BB._factory_coll = lambda: FAC
ANGELS: list[FakeAngel] = []


def contracts():
    docs, n = [], 1000
    for exp in NIFTY_EXP:
        for k in range(25000, 26501, 50):
            for opt in ("CE", "PE"):
                n += 1
                docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "NIFTY", "expiry": exp, "strike": float(k),
                             "option_type": opt, "lot_size": 65, "tick_size": 5.0, "angel_token": str(n),
                             "angel_exchange": "NFO", "angel_tradingsymbol": LE.angel_symbol("NIFTY", exp, k, opt)})
    for exp in BANK_EXP:
        for k in range(63000, 65001, 100):
            for opt in ("CE", "PE"):
                n += 1
                docs.append({"asset_class": "INDEX_OPTION", "underlying_symbol": "BANKNIFTY", "expiry": exp,
                             "strike": float(k), "option_type": opt, "lot_size": 30, "tick_size": 5.0, "angel_token": str(n),
                             "angel_exchange": "NFO", "angel_tradingsymbol": LE.angel_symbol("BANKNIFTY", exp, k, opt)})
    return docs


def at(hhmm, day=None, sec=0):
    day = day or CLOCK["t"].date().isoformat()
    y, mo, d = map(int, day.split("-"))
    h, m = map(int, hhmm.split(":"))
    CLOCK["t"] = datetime(y, mo, d, h, m, sec, tzinfo=IST)


def epoch(hhmm, day=DAY, sec=0):
    y, mo, d = map(int, day.split("-"))
    h, m = map(int, hhmm.split(":"))
    return int(datetime(y, mo, d, h, m, sec, tzinfo=IST).timestamp())


def prev_candles(under, day, pc, hi, lo, spike=0.0):
    """Angel's 1-minute candles of `day`, 09:15-15:29: flat at pc with one high and one low print in the session, and an
    optional spike in the closing-auction minutes (15:15-15:29) that the range must leave out."""
    tok = NIFTY_TOK if under == "NIFTY" else BANK_TOK
    y, mo, d = map(int, day.split("-"))
    t0 = datetime(y, mo, d, 9, 15)
    rows = []
    for i in range(375):
        ts = t0 + timedelta(minutes=i)
        m = ts.hour * 60 + ts.minute
        h = l = c = pc
        if i == 45:
            h = hi
        if i == 300:
            l = lo
        if m >= 915 and spike:
            h = pc + spike
        rows.append([ts.strftime("%Y-%m-%dT%H:%M:00+05:30"), pc, h, l, c, 1000])
    ANGEL.rows.setdefault((tok, "1"), {})[day] = rows


def five_min(day, closes):
    """5-minute NIFTY candles of `day` from 09:15, one per close given."""
    y, mo, d = map(int, day.split("-"))
    t0 = datetime(y, mo, d, 9, 15)
    rows = []
    for i, c in enumerate(closes):
        ts = t0 + timedelta(minutes=5 * i)
        rows.append([ts.strftime("%Y-%m-%dT%H:%M:00+05:30"), c, c + 3, c - 3, c, 1000])
    ANGEL.rows.setdefault((NIFTY_TOK, "5"), {})[day] = rows


def fresh(day=DAY, hhmm="10:00", sec=0):
    global ANGEL, FAC
    ANGEL = FakeAngel()
    ANGELS.append(ANGEL)
    BB.angel_client = ANGEL
    LE.angel_client = ANGEL
    for n in LIVE:
        setattr(LE, n, FakeCollection(name=f"LIVE {n}"))
    LE.scalp_positions_coll = FakeCollection(name="LIVE copy of the scalping desk")
    LE.instruments_collection = FakeCollection(contracts(), name="instruments")
    PAPER.premium_trades = FakeCollection(name="premium_trades")
    BB.scalp_coll = FakeCollection(name="nifty_scalp_positions")
    FAC = FakeCollection(name="factory_desk_positions")
    SOURCES.extend([PAPER.premium_trades, BB.scalp_coll, FAC, LE.scalp_positions_coll] + [getattr(LE, n) for n in LIVE])
    BB.positions_coll = FakeCollection(name="best_bt_positions")
    BB.state_coll = FakeCollection(name="best_bt_state")
    BB.meta_coll = FakeCollection(name="best_bt_meta")
    BB._decided.clear()
    BB._FACTS.clear()
    BB._FACTS_TRY.clear()
    BB._N5.update(at=None, series=None, tried=None)
    BB._NATIVE.update(day=None, last_bar=None, busy=None)
    BB._N1.update(day=None, bars={}, tried=None)
    BB._AXF.update(day=None, closes=None, closes_on=[], closes_try=None, vix={}, vix_try={}, started=None, known=None, pc=None)
    BB._YT.clear()
    BB._YT.update(day=None)
    BB._last.update(at=None, notes=[])
    BB._START["t"] = None
    BB.DESK.last.update(at=None, wide=None, changed=0, held_back=None, seen=None)
    y, mo, d = map(int, day.split("-"))
    BB.meta_coll.docs.append({"_id": "desk", "started_at": datetime(y, mo, d, 9, 0, tzinfo=IST).astimezone(timezone.utc)})
    LE._expiry_cache.clear()
    from app.services import market_calendar
    prev = market_calendar.previous_trading_day(date.fromisoformat(day)).isoformat()
    prev_candles("NIFTY", prev, 25600.0, 25700.0, 25500.0)        # range 0.78%: between the 33% and 67% marks
    prev_candles("BANKNIFTY", prev, 64000.0, 64300.0, 63700.0)    # range 0.94%: between them too
    at(hhmm, day, sec)


ANGEL = FakeAngel()


def token_of(ts):
    return next(d["angel_token"] for d in LE.instruments_collection.docs if d["angel_tradingsymbol"] == ts)


def quote(ts, ltp, bid=None, ask=None):
    ANGEL.quotes[token_of(ts)] = {"ltp": ltp, "bid": ltp - 0.5 if bid is None else bid, "ask": ltp + 0.5 if ask is None else ask}


def index(under, ltp, open_=None):
    ANGEL.quotes[NIFTY_TOK if under == "NIFTY" else BANK_TOK] = {"ltp": ltp, "open": ltp if open_ is None else open_}


def vix(x):
    ANGEL.quotes[VIX_TOK] = {"ltp": x}


def paper(acct, mkt, sym, side, entry, stop, t, day=DAY, unit=None):
    _id = f"{acct}|{mkt}|{sym}|{t}|{side}"
    PAPER.premium_trades.docs.append({"_id": _id, "acct": acct, "mkt": mkt, "book": f"{acct}|{mkt}", "sym": sym, "side": side,
                                      "variant": "V0", "date": day, "entry_t": t, "entry": entry, "stop": stop,
                                      "target": None, "open": True, "qty": 65.0, "reason": "open", "pnl": 0.0,
                                      "setup": "TEST", "unit": unit if unit is not None else abs(entry - stop),
                                      "exit_t": None})
    return _id


def close_paper(_id, reason="exit_signal", exit_=None, t=None):
    for d in PAPER.premium_trades.docs:
        if d["_id"] == _id:
            d.update(open=False, reason=reason, exit=exit_, exit_t=t)


def option_of(_id, sym, entry, t, n=1, **more):
    """The option trade the desk keeps beside an index record (ix_options.py)."""
    d = next(d for d in PAPER.premium_trades.docs if d["_id"] == _id)
    x = f"{_id}_IXO" + (f"#{n}" if n > 1 else "")
    PAPER.premium_trades.docs = [y for y in PAPER.premium_trades.docs if y["_id"] != x]
    PAPER.premium_trades.docs.append({"_id": x, "of": _id, "acct": d["acct"], "mkt": d["mkt"] + "_IXO", "sym": sym, "side": 1,
                                      "variant": "V0", "date": d["date"], "entry_t": t, "entry": entry, "open": True, "qty": 0,
                                      "paper_qty": 65.0, "exit_t": None, "exit": entry, "last": entry, "reason": "open", **more})
    return x


def look_back(hhmm, day=None):
    at(hhmm, day)
    return run(BB.DESK.sync(BB, LE._ist(), wide=True))


def scalp_pos(sid, strike, opt, entry, hhmm, sec=0, expiry="2026-12-22", day=DAY, name=None, spot=25660.0):
    pid = f"P{len(BB.scalp_coll.docs) + 1:04d}"
    y, mo, d = map(int, day.split("-"))
    h, m = map(int, hhmm.split(":"))
    opened = datetime(y, mo, d, h, m, sec, tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)   # naive UTC
    tf = sid.split("_")[1]
    BB.scalp_coll.docs.append({
        "position_id": pid, "strategy_id": sid, "strategy_name": name or BB.NS_NAMES[sid], "timeframe": tf,
        "style": "intraday" if tf == "1h" else "swing", "option_type": opt, "strike": float(strike), "expiry": expiry,
        "direction": "BULLISH" if opt == "CE" else "BEARISH", "side": "BUY", "lots": 3, "lot_size": 65, "qty": 195,
        "entry_premium": entry, "entry_spot": spot, "target_premium": round(entry * 1.5, 2),
        "stop_premium": round(entry * 0.7, 2), "status": "OPEN", "exit_reason": None, "opened_at": opened,
        "opened_on": day, "closed_on": None})
    return pid


def close_scalp(pid, reason="target"):
    for d in BB.scalp_coll.docs:
        if d["position_id"] == pid:
            d.update(status="CLOSED", exit_reason=reason)


def fac_pos(sid, tf, strike, opt, entry, hhmm, sec=0, desk="index-buying", kind="option_buy", expiry="2026-12-22"):
    pid = f"F{len(FAC.docs) + 1:05d}"
    y, mo, d = map(int, DAY.split("-"))
    h, m = map(int, hhmm.split(":"))
    opened = datetime(y, mo, d, h, m, sec, tzinfo=IST).astimezone(timezone.utc).replace(tzinfo=None)
    FAC.docs.append({"position_id": pid, "desk": desk, "strategy_id": sid, "strategy_name": f"{sid} rule · {tf}",
                     "timeframe": tf, "signal_side": "SELL" if opt == "PE" else "BUY", "side": "BUY", "kind": kind,
                     "legs": [{"token": "x", "tradingsymbol": LE.angel_symbol("NIFTY", expiry, strike, opt),
                               "strike": float(strike), "option_type": opt, "expiry": expiry, "side": "BUY", "entry": entry}],
                     "lots": 1, "lot_size": 65, "entry_px": entry, "under_entry": 25640.05, "status": "OPEN",
                     "opened_at": opened, "opened_on": DAY, "closed_at": None, "exit_reason": None})
    return pid


def close_fac(pid, reason="stop"):
    for d in FAC.docs:
        if d["position_id"] == pid:
            d.update(status="CLOSED", exit_reason=reason)


def run(coro):
    return asyncio.run(coro)


YT_IDS = {b.id for b in BB.YT_BOOKS}


def pos(book=None, status=None):
    """One book's positions; without a book, every book's but the video strategies' (they run in every section too, and have
    their own checks)."""
    return [p for p in BB.positions_coll.docs if (p["book"] == book if book else p["book"] not in YT_IDS)
            and (status is None or p["status"] == status)]


def one(book):
    got = pos(book)
    return got[0] if len(got) == 1 else {}


def decision(book):
    got = [d["decision"] for d in BB.state_coll.docs if d["book"] == book]
    return got[-1] if got else None


def net(entry, exit_, qty=65):
    return LE._charges("BUY", entry, exit_, qty)["realized_pnl"]


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("THE BOOKS")

fresh()
ids = [b.id for b in BB.BOOKS]
by_table, by_family = Counter(b.group for b in BB.BOOKS), Counter(b.family for b in BB.BOOKS)
check("106 books or more, each id once", len(ids) >= 106 and len(set(ids)) == len(ids), len(ids))
check("the tables: A 3, B 19, C 6, D 9, F 10, G 9, H 7, I 15, J 12, K 10, L 5, M 1, each at least, and each with its title", all(
    by_table[g] >= n for g, n in {"A": 3, "B": 19, "C": 6, "D": 9, "F": 10, "G": 9, "H": 7, "I": 15, "J": 12, "K": 10, "L": 5, "M": 1}.items())
    and set(by_table) == set(BB.GROUPS), dict(by_table))
check("29 copies, 27 versions of 727 strategies, 6 scalping versions, 44 on their own signals (PNT-01 V14, 15 of AX-03, 11 ranges, 5 of table L, 12 videos)",
      all(by_family[f] >= n for f, n in {"copy": 29, "vrun": 27, "scalp": 6, "native": 44}.items())
      and [b.name for b in BB.AX_BOOKS] == [f"AX-03 V{n}" for n in (
          "218", "328", "043", "038", "295", "035", "148", "401", "367", "228", "438", "394", "209", "372", "199")])
check("the three sellers (AT2-01, QI2-01, AT2-03 V20) are left out",
      not any(b.acct in ("AT2-01", "QI2-01", "AT2-03") for b in BB.BOOKS))
sm = run(BB.summary())
check("each starts at Rs 50,000, 1 lot a trade (table L: 2)", len(sm["books"]) == len(ids) and all(
    r["start_cash"] == 50_000 and r["equity"] == 50_000 and r["lots"] == (2 if r["group"] == "L" else 1) and r["trades"] == 0 for r in sm["books"]))
check("the desk: every book x Rs 50,000, paper only", sm["totals"]["start"] == len(ids) * 50_000 and sm["desk"]["paper_only"] is True)

section("AN OPTION TRADE COPIED, AND ITS VERSIONS (IOA-01)")

fresh()
vix(11.0)
index("NIFTY", 25640.0, 25610.0)
sid = paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 121.0, 120.5, 121.5)
quote("NIFTY22DEC2625550CE", 180.0, 179.5, 180.5)
run(BB.tick())
p = one("ioa01-niftyopt")
paid = 120.0 if ON else 121.5
check("the copy: 1 lot (65) of the very option, at the desk's own price (without it: at the offer)",
      p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650CE"
      and p.get("qty") == 65 and p.get("lots") == 1 and p.get("entry_price") == paid and p.get("leg") == "BUY"
      and p.get("exit_mode") == "source", (p.get("contract", {}).get("tradingsymbol"), p.get("entry_price")))
p = one("ioa01-v3")
check("V3 (strike 2): two strikes in the money, out when the strategy is out",
      p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625550CE" and p.get("entry_price") == 180.5
      and p.get("contract_changed") is True and p.get("exit_mode") == "source", p.get("contract", {}).get("tradingsymbol"))
p = one("ioa01-v4")
check("V4 (next expiry on an expiry day): not an expiry day, so the same option",
      p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650CE" and p.get("contract_changed") is False)
check("V10 (India VIX above 11.58): VIX 11.00, skipped with the reason", pos("ioa01-v10") == []
      and "India VIX 11.00 is not above 11.58" in (decision("ioa01-v10") or ""), decision("ioa01-v10"))
check("the account pays the premium", run(BB.account_cash("ioa01-niftyopt")) == round(50_000 - paid * 65, 2))
run(BB.tick())
check("the same trade is taken once", len(pos()) == 3)
at("10:40")
close_paper(sid, "exit_signal", 138.25, epoch("10:36"))
quote("NIFTY22DEC2625650CE", 140.0, 139.5, 140.5)
quote("NIFTY22DEC2625550CE", 200.0, 199.5, 200.5)
run(BB.tick())
got = {p["book"]: (p["status"], p["exit_reason"], p["exit_price"]) for p in pos()}
sold = 138.25 if ON else 139.5
check("the strategy out: sold at the desk's price; V3, in another option, at the bid", got == {
    "ioa01-niftyopt": ("CLOSED", "source_exit_signal", sold), "ioa01-v3": ("CLOSED", "source_exit_signal", 199.5),
    "ioa01-v4": ("CLOSED", "source_exit_signal", sold)}, got)
p = one("ioa01-niftyopt")
check("net after Angel's charges", p.get("gross_pnl") == round((sold - paid) * 65, 2) and p.get("realized_pnl") == net(paid, sold)
      and p.get("fees") > 0, (p.get("gross_pnl"), p.get("realized_pnl")))
check("the account: Rs 50,000 + its net", run(BB.account_cash("ioa01-niftyopt")) == round(50_000 + net(paid, sold), 2))

section("INDEX SIGNALS: THE AT-THE-MONEY OPTION")

fresh()
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
index("BANKNIFTY", 64130.0, 64000.0)
paper("SS-05", "NIFTY", "NIFTY", 1, 25655.0, 25500.0, epoch("09:59"))
paper("TH-02", "NIFTY", "NIFTY", -1, 25655.0, 25800.0, epoch("09:59"))
paper("IT-01", "BANKNIFTY", "BANKNIFTY", 1, 64120.0, 63900.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 120.0)
quote("NIFTY22DEC2625650PE", 110.0)
quote("BANKNIFTY29DEC2664100CE", 600.0, 598.0, 602.0)
run(BB.tick())
got = {p["book"]: (p["contract"]["tradingsymbol"], p["qty"], p["basis"]) for p in pos()}
check("a long buys the ATM call, a short the ATM put, nearest expiry; Bank Nifty's monthly, lot 30", got == {
    "ss05-nifty": ("NIFTY22DEC2625650CE", 65, "index"), "th02-nifty": ("NIFTY22DEC2625650PE", 65, "index"),
    "it01-banknifty": ("BANKNIFTY29DEC2664100CE", 30, "index")}, got)
check("every one of them BUYS", all(p["leg"] == "BUY" for p in pos()))

fresh(day="2026-12-22")
index("NIFTY", 25660.0, 25640.0)
paper("TH-02", "NIFTY", "NIFTY", -1, 25655.0, 25800.0, epoch("09:59", "2026-12-22"), day="2026-12-22")
quote("NIFTY29DEC2625650PE", 150.0)
run(BB.tick())
check("on the expiry day an index signal buys the next expiry", one("th02-nifty").get("contract", {}).get("tradingsymbol")
      == "NIFTY29DEC2625650PE", one("th02-nifty").get("contract", {}).get("tradingsymbol"))

section("HELD INTO ITS EXPIRY DAY: THE ROLL AT 15:10")

fresh(day="2026-12-21")
index("NIFTY", 25660.0, 25640.0)
sid = paper("SS-05", "NIFTY", "NIFTY", 1, 25655.0, 25500.0, epoch("09:59", "2026-12-21"), day="2026-12-21")
quote("NIFTY22DEC2625650CE", 120.0)
run(BB.tick())
first = one("ss05-nifty")
check("bought on 21 Dec: the 22 Dec call", first.get("contract", {}).get("expiry") == "2026-12-22")
at("15:09", "2026-12-22")
index("NIFTY", 25710.0, 25700.0)
quote("NIFTY22DEC2625650CE", 62.0, 61.5, 62.5)
quote("NIFTY29DEC2625700CE", 150.0, 149.5, 150.5)
run(BB.tick())
check("15:09 on its expiry day: still held", len(pos("ss05-nifty", "OPEN")) == 1 and len(pos("ss05-nifty")) == 1)
at("15:10", "2026-12-22")
run(BB.tick())
old = next(p for p in pos("ss05-nifty") if p["_id"] == first["_id"])
new = next((p for p in pos("ss05-nifty") if p["_id"] != first["_id"]), {})
check("15:10: sold at the bid, the next expiry's ATM call bought at the offer", old["status"] == "CLOSED"
      and old["exit_reason"] == "roll" and old["exit_price"] == 61.5 and new.get("status") == "OPEN"
      and new.get("contract", {}).get("tradingsymbol") == "NIFTY29DEC2625700CE" and new.get("entry_price") == 150.5
      and new.get("_id") == first["_id"] + "|r1" and new.get("rolls") == 1, (old["exit_reason"], new.get("_id")))
at("15:12", "2026-12-22")
close_paper(sid, "stop")
quote("NIFTY29DEC2625700CE", 140.0, 139.5, 140.5)
run(BB.tick())
new = next(p for p in pos("ss05-nifty") if p["_id"] != first["_id"])
check("the strategy out: the rolled option sold", new["status"] == "CLOSED" and new["exit_reason"] == "source_stop"
      and new["exit_price"] == 139.5, (new["status"], new["exit_reason"]))
a = next(r for r in run(BB.summary())["books"] if r["book"] == "ss05-nifty")
check("one trade counted (the roll is part of it), both legs' money in the account", a["trades"] == 1
      and a["net_pnl"] == round(net(120.5, 61.5) + net(150.5, 139.5), 2), (a["trades"], a["net_pnl"]))

section("THE VERSIONS' FILTERS")

fresh()
prev_candles("NIFTY", PREV, 25600.0, 25800.0, 25500.0)                     # a 1.17% range: wider than 0.89%
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("AWC-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 100.0)
quote("NIFTY22DEC2625550CE", 150.0)
run(BB.tick())
awc = ("awc01-v20", "awc01-v9", "awc01-v20-v25", "awc01-v9-v49")
check("yesterday's range wider than the 67% mark: the four AWC-01 versions skip, and say so", all(
    pos(b) == [] and "yesterday's range 1.17% (over 0.89%)" in (decision(b) or "") for b in awc), [decision(b) for b in awc])
fresh()
prev_candles("NIFTY", PREV, 25600.0, 25700.0, 25500.0, spike=300.0)        # a spike in the closing auction only
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("AWC-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 100.0)
quote("NIFTY22DEC2625550CE", 150.0)
run(BB.tick())
check("the range is 09:15-15:14 (the closing auction's prints left out): 0.78%, all four trade", all(len(pos(b)) == 1 for b in awc)
      and one("awc01-v20-v25").get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625550CE", [decision(b) for b in awc])
f = next((m for m in BB.meta_coll.docs if m.get("under") == "NIFTY"), {})
check("the day's facts are recorded for the page", round(f.get("rng", 0), 6) == round(200 / 25600, 6) and f.get("pc") == 25600.0
      and f.get("open") == 25610.0 and f.get("exp0") is False and f.get("exp1") is False, f)

fresh(day="2026-12-21")                                                     # Monday; 22 Dec is an expiry
vix(11.5)
index("NIFTY", 25640.0, 25610.0)
paper("BJJ-05", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59", "2026-12-21"), day="2026-12-21")
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
check("BJJ-05 V20: no trades the day before an expiry", pos("bjj05-v20") == []
      and "no trades the day before an expiry" in (decision("bjj05-v20") or ""), decision("bjj05-v20"))
for x, want in ((11.5, 1), (12.5, 0)):
    fresh()
    vix(x)
    index("NIFTY", 25640.0, 25610.0)
    paper("BJJ-05", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
    quote("NIFTY22DEC2625650CE", 100.0)
    run(BB.tick())
    check(f"BJJ-05 V20 (India VIX below 12.01): VIX {x} -> {'taken' if want else 'skipped'}", len(pos("bjj05-v20")) == want,
          decision("bjj05-v20"))

for spot, open_, want, why in ((25580.0, 25610.0, 0, "yesterday's close"), (25650.0, 25610.0, 1, None),
                               (25720.0, 25700.0, 0, "opening gap 0.39% (over 0.32%)")):
    fresh()
    vix(13.0)
    index("NIFTY", spot, open_)
    paper("ATN-02", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
    quote("NIFTY22DEC2625650CE", 100.0)
    run(BB.tick())
    check(f"ATN-02 V20 (with yesterday's close, VIX over 12.71, no gap over 0.32%): NIFTY {spot:g}, open {open_:g} -> "
          f"{'taken' if want else 'skipped'}", len(pos("atn02-v20")) == want and (why is None or why in (decision("atn02-v20") or "")),
          decision("atn02-v20"))

fresh()
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
s1 = paper("ADC-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
at("10:30")
close_paper(s1)
run(BB.tick())
at("10:45")
s2 = paper("ADC-01", "NIFTY_OPT", "NIFTY 22DEC26 25700 CE", 1, 80.0, 40.0, epoch("10:44"))
quote("NIFTY22DEC2625700CE", 80.0)
run(BB.tick())
check("ADC-01 V7 (one trade a day): the first taken, the second skipped", len(pos("adc01-v7")) == 1
      and "already 1 trade today" in (decision("adc01-v7") or ""), decision("adc01-v7"))

fresh()
vix(13.0)
index("NIFTY", 25660.0, 25640.0)
paper("G98-05", "NIFTY", "NIFTY", 1, 25655.0, 25500.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 120.0)
run(BB.tick())
check("G98-05 V50 (bearish only): a long signal skipped; the copy takes it", pos("g9805-v50") == []
      and "bearish trades only" in (decision("g9805-v50") or "") and len(pos("g9805-nifty")) == 1, decision("g9805-v50"))
at("11:00")
paper("G98-05", "NIFTY", "NIFTY", -1, 25655.0, 25800.0, epoch("10:59"))
quote("NIFTY22DEC2625650PE", 110.0)
run(BB.tick())
check("a short signal with VIX 13 (under 14.09): G98-05 V50 buys the put",
      one("g9805-v50").get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650PE")

fresh()
ANGEL.fail_candles = True
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("AWC-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 100.0)
quote("NIFTY22DEC2625550CE", 150.0)
out = run(BB.tick())
check("yesterday's candles unreadable: the range versions wait - nothing decided", pos() == [] and BB.state_coll.docs == []
      and any(n.startswith("Waiting") for n in out["notes"]), out["notes"][:2])
ANGEL.fail_candles = False
at("10:01")
run(BB.tick())
check("asked again only after 2 minutes", pos() == [])
at("10:02")
run(BB.tick())
check("then read: taken", len(pos("awc01-v9")) == 1)

section("THE VERSIONS' EXITS")

fresh()
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
s1 = paper("DHN-08", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
at("10:30")
close_paper(s1)
quote("NIFTY22DEC2625650CE", 90.0)
run(BB.tick())
p = one("dhn08-v49")
check("DHN-08 V49 (hold): the strategy's exit is ignored", p.get("status") == "OPEN" and p.get("src_closed") is True)
at("10:45")
paper("DHN-08", "NIFTY_OPT", "NIFTY 22DEC26 25700 CE", 1, 80.0, 40.0, epoch("10:44"))
quote("NIFTY22DEC2625700CE", 80.0)
run(BB.tick())
check("held past its strategy's exit: the next trade is skipped (the backtest's rule)", len(pos("dhn08-v49")) == 1
      and "still holding" in (decision("dhn08-v49") or ""), decision("dhn08-v49"))
at("11:00")
quote("NIFTY22DEC2625650CE", 70.0, 69.5, 70.5)                              # 70 <= 100.5 x 0.7
run(BB.tick())
p = one("dhn08-v49")
check("the premium 30% under its entry: sold at the bid", p.get("status") == "CLOSED" and p.get("exit_reason") == "premium_stop"
      and p.get("exit_price") == 69.5, (p.get("exit_reason"), p.get("exit_price")))

fresh(hhmm="14:00")
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
s1 = paper("TCM-02", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 50.0, epoch("13:59"))
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
at("14:20")
close_paper(s1)
run(BB.tick())
at("15:13")
run(BB.tick())
held = one("tcm02-v19").get("status")
at("15:14")
run(BB.tick())
p = one("tcm02-v19")
check("TCM-02 V19 (hold): held to 15:14, then sold", held == "OPEN" and p.get("status") == "CLOSED"
      and p.get("exit_reason") == "hold_end", (held, p.get("exit_reason")))

fresh(hhmm="10:00", sec=15)
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
index("BANKNIFTY", 64130.0, 64000.0)
sid = paper("YT-19", "BANKNIFTY", "BANKNIFTY", 1, 64120.0, 63900.0, epoch("10:00"))
quote("BANKNIFTY29DEC2664100CE", 600.0)
quote("BANKNIFTY29DEC2663900CE", 720.0)
quote("BANKNIFTY26JAN2764100CE", 900.0)
run(BB.tick())
got = {p["book"]: p["contract"]["tradingsymbol"] for p in pos()}
check("YT-19's four books: the copy, V18 and the same option, V25 two strikes in, V50 the next expiry", got == {
    "yt19-banknifty": "BANKNIFTY29DEC2664100CE", "yt19-v18": "BANKNIFTY29DEC2664100CE",
    "yt19-v18-v25": "BANKNIFTY29DEC2663900CE", "yt19-v50": "BANKNIFTY26JAN2764100CE"}, got)
at("10:59", sec=45)
run(BB.tick())
check("59 minutes in: all held", len(pos(status="OPEN")) == 4)
at("11:00")
run(BB.tick())
check("60 minutes after the strategy's entry: V18 and V25 out (max hold)", one("yt19-v18").get("exit_reason") == "max_hold"
      and one("yt19-v18-v25").get("exit_reason") == "max_hold" and one("yt19-banknifty").get("status") == "OPEN")
at("13:29")
run(BB.tick())
v50 = one("yt19-v50").get("status")
at("13:30")
run(BB.tick())
check("V50: out at 13:30 (its time exit)", v50 == "OPEN" and one("yt19-v50").get("exit_reason") == "time_exit")
check("the copy: still in, the strategy is", one("yt19-banknifty").get("status") == "OPEN")

fresh(hhmm="10:00", sec=15)
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
sid = paper("PNT-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 70.0, epoch("10:00"), unit=30.0)
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
got = sorted(p["book"] for p in pos())
check("PNT-01's paper trade: the copy, V8, V15, V44 (V14 trades its own signals)",
      got == ["pnt01-niftyopt", "pnt01-v15", "pnt01-v15-v44", "pnt01-v8"], got)
it = one("pnt01-v8").get("itrail") or {}
check("V8's index trail: one risk under NIFTY (no candles: twice the paper risk unit)", it.get("risk") == 60.0
      and it.get("basis") == "paper risk unit x2" and it.get("level") == 25580.0, it)
at("10:05")
index("NIFTY", 25700.0, 25610.0)
quote("NIFTY22DEC2625650CE", 150.0)
run(BB.tick())
at("10:06")
index("NIFTY", 25690.0, 25610.0)
quote("NIFTY22DEC2625650CE", 127.0, 126.5, 127.5)                          # 127 <= 150 x 0.85
run(BB.tick())
check("V15 and V44: 15% under the best price, out (trailing stop)", one("pnt01-v15").get("exit_reason") == "trailing_stop"
      and one("pnt01-v15-v44").get("exit_reason") == "trailing_stop" and one("pnt01-v15").get("exit_price") == 126.5)
check("V8: NIFTY 25,690 above its trail (25,640): held", one("pnt01-v8").get("status") == "OPEN"
      and (one("pnt01-v8").get("itrail") or {}).get("level") == 25640.0, one("pnt01-v8").get("itrail"))
at("10:10")
index("NIFTY", 25635.0, 25610.0)
run(BB.tick())
check("V8: NIFTY back to one risk under its best: out", one("pnt01-v8").get("exit_reason") == "index_trail")
check("the copy is out only when PNT-01 is", one("pnt01-niftyopt").get("status") == "OPEN")

fresh(hhmm="10:00", sec=15)
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("PNT-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 70.0, epoch("10:00"), unit=30.0)
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
at("14:29")
run(BB.tick())
at("14:30")
run(BB.tick())
check("V44: out at 14:30 (its time exit); V15 held", one("pnt01-v15-v44").get("exit_reason") == "time_exit"
      and one("pnt01-v15").get("status") == "OPEN")

section("THE NIFTY 50 OPTION SCALPING DESK")

fresh(hhmm="10:00", sec=20)
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
pid = scalp_pos("ns_4h_37", 25650, "CE", 100.0, "10:00", sec=5)
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
c, v5 = one("ns4h37"), one("ns4h37-v5")
check("the desk's fire: the copy and V5 buy its very option", c.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650CE"
      and v5.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650CE" and c.get("exit_mode") == "source"
      and v5.get("exit_mode") == "scalp")
check("V5: no target, the desk's 4-hour stop (32%) on its own price", v5.get("tgt") is None and v5.get("stp") == 68.0
      and v5.get("style") == "swing" and v5.get("intraday") is False, (v5.get("tgt"), v5.get("stp")))
at("10:05")
quote("NIFTY22DEC2625650CE", 170.0)
run(BB.tick())
close_scalp(pid, "target")
at("10:10", sec=5)
run(BB.tick())
check("the desk sold at its target: the copy sold; V5 holds (no target)", one("ns4h37").get("exit_reason") == "source_target"
      and one("ns4h37").get("exit_price") == 169.5 and one("ns4h37-v5").get("status") == "OPEN")
at("10:12")
quote("NIFTY22DEC2625650CE", 60.0)
run(BB.tick())
held = one("ns4h37-v5").get("status")
at("10:20", sec=3)
run(BB.tick())
check("V5's stop is checked on the desk's 10-minute cycle: held at 10:12, out at 10:20", held == "OPEN"
      and one("ns4h37-v5").get("exit_reason") == "stoploss" and one("ns4h37-v5").get("exit_price") == 59.5)

fresh(hhmm="10:00", sec=20)
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
pid = scalp_pos("ns_4h_48", 25650, "CE", 100.0, "10:00", sec=5)
quote("NIFTY22DEC2625650CE", 100.0)
quote("NIFTY22DEC2625600CE", 130.0)
run(BB.tick())
v = one("ns4h48-v50")
check("ns_4h_48 V50: one strike in the money; target +60%, its own stop -40%", v.get("contract", {}).get("tradingsymbol")
      == "NIFTY22DEC2625600CE" and v.get("tgt") == 208.0 and v.get("stp") == 78.0 and v.get("exit_mode") == "scalp",
      (v.get("contract", {}).get("tradingsymbol"), v.get("tgt"), v.get("stp")))
at("11:00")
close_scalp(pid, "stoploss")
run(BB.tick())
at("12:30", sec=20)
scalp_pos("ns_4h_48", 25700, "CE", 90.0, "12:30", sec=5)
quote("NIFTY22DEC2625700CE", 90.0)
run(BB.tick())
check("a desk fire from 12:30: V50 skips it, the copy takes it", len(pos("ns4h48-v50")) == 1
      and "no new trade from 12:30" in (decision("ns4h48-v50") or "") and len(pos("ns4h48")) == 2, decision("ns4h48-v50"))

fresh(day="2026-12-22", hhmm="10:00", sec=20)
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
pid = scalp_pos("ns_1h_12", 25650, "PE", 50.0, "10:00", sec=5, expiry="2026-12-22", day="2026-12-22")
quote("NIFTY22DEC2625650PE", 50.0)
quote("NIFTY29DEC2625650PE", 120.0)
run(BB.tick())
v2, v8 = one("ns1h12-v2"), one("ns1h12-v8")
check("#14 V2 on an expiry day: the next expiry's option, managed by the desk's own rules",
      v2.get("contract", {}).get("tradingsymbol") == "NIFTY29DEC2625650PE" and v2.get("exit_mode") == "scalp"
      and v2.get("intraday") is True, v2.get("contract", {}).get("tradingsymbol"))
check("#14 V8 (fades only): a put while NIFTY is over its open is a fade - taken, the desk's option",
      v8.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650PE" and v8.get("exit_mode") == "source")
at("15:10", sec=5)
run(BB.tick())
held = one("ns1h12-v2").get("status")
at("15:20", sec=3)
run(BB.tick())
check("1-hour books end the day on the desk's 15:20 cycle; the desk's own option out on its expiry",
      held == "OPEN" and one("ns1h12-v2").get("exit_reason") == "eod" and one("ns1h12-v8").get("exit_reason") == "expiry",
      (held, one("ns1h12-v2").get("exit_reason"), one("ns1h12-v8").get("exit_reason")))

for opt, want in (("CE", 1), ("PE", 0)):
    fresh(hhmm="10:00", sec=20)
    vix(12.5)
    index("NIFTY", 25660.0, 25640.0)
    scalp_pos("ns_1h_40", 25650, opt, 100.0, "10:00", sec=5, spot=25660.0)
    quote(f"NIFTY22DEC2625650{opt}", 100.0)
    run(BB.tick())
    check(f"#10 V8 (with the day): a {opt} with NIFTY over its open -> {'taken' if want else 'skipped'}",
          len(pos("ns1h40-v8")) == want and (want or "against the day" in (decision("ns1h40-v8") or "")), decision("ns1h40-v8"))

fresh(hhmm="10:00", sec=20)
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
scalp_pos("ns_1h_12", 25650, "CE", 100.0, "10:00", sec=5)
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
check("#14 V8: a call with NIFTY over its open goes with the day - skipped", pos("ns1h12-v8") == []
      and "fades" in (decision("ns1h12-v8") or ""), decision("ns1h12-v8"))

fresh(hhmm="10:00", sec=20)
prev_candles("NIFTY", PREV, 25600.0, 25620.0, 25580.0)                     # a 0.16% range: under the 33% mark
vix(12.5)
index("NIFTY", 25660.0, 25640.0)
scalp_pos("ns_1d_47", 25650, "CE", 100.0, "10:00", sec=5)
scalp_pos("ns_4h_37", 25650, "CE", 100.0, "10:00", sec=5, name="Some Other Rule · 4 hours")
quote("NIFTY22DEC2625650CE", 100.0)
run(BB.tick())
check("ns_1d_47 V46 (no narrow days): skipped after a 0.16% day; the copy takes it", pos("ns1d47-v46") == []
      and "under 0.59%" in (decision("ns1d47-v46") or "") and len(pos("ns1d47")) == 1, decision("ns1d47-v46"))
check("a desk position under another rule's name is never copied", pos("ns4h37") == [] and pos("ns4h37-v5") == []
      and decision("ns4h37") is None)

section("THE STRATEGY FACTORY'S INDEX OPTION BUYING TAB")

fresh(hhmm="10:00", sec=20)
index("NIFTY", 25640.0, 25610.0)
fp = fac_pos("SF0430", "1d", 25650, "PE", 134.0, "10:00", sec=5)
fac_pos("SF0430", "1d", 25650, "PE", 134.0, "10:00", sec=5, desk="index-selling")
fac_pos("SF0430", "4h", 25650, "PE", 134.0, "10:00", sec=5)
fac_pos("SF0270", "4h", 25650, "CE", 120.0, "10:00", sec=5, kind="option_sell")
quote("NIFTY22DEC2625650PE", 134.0)
quote("NIFTY22DEC2625650CE", 120.0)
run(BB.tick())
check("SF0430@1d's put copied; another desk, another timeframe, a sold option: not", [p["book"] for p in pos()] == ["sf0430-1d"]
      and one("sf0430-1d").get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625650PE", [p["book"] for p in pos()])
at("11:00")
close_fac(fp, "target")
run(BB.tick())
check("the tab sold: the copy sold", one("sf0430-1d").get("exit_reason") == "source_target")

section("PNT-01 V14: THE DESK'S PNT-01 RULES WITH RSI 65 / 35")

PLAN: dict[str, tuple[int, int]] = {}
LEVELS: list[float] = []
real_signals = BB.pnt_signals


def planned(s, level):
    LEVELS.append(level)
    n = len(s["c"])
    side, dirn = np.zeros(n, int), np.ones(n, int)
    d = 1
    for j, t in enumerate(s["t"]):
        sd, d = PLAN.get(t.strftime("%H:%M") if s["off"][j] == 0 else "", (0, d))
        side[j], dirn[j] = sd, d
    return {"side": side, "dir": dirn, "st": np.full(n, 25600.0), "R1": 25700.0, "S1": 25500.0}


def native_market(day=DAY):
    five_min(PREV, [25650.0] * 75)
    five_min(day, [25650.0] * 75)
    for k in range(25050, 26251, 50):                                       # premium ~ intrinsic + 60
        quote(LE.angel_symbol("NIFTY", "2026-12-22", k, "CE"), max(25650 - k, 0) + 60.0)
        quote(LE.angel_symbol("NIFTY", "2026-12-22", k, "PE"), max(k - 25650, 0) + 60.0)


BB.pnt_signals = planned
fresh(hhmm="10:05", sec=15)
index("NIFTY", 25650.0, 25640.0)
native_market()
PLAN.update({"10:00": (1, 1), "10:05": (1, 1), "10:10": (-1, -1), "10:15": (-1, -1), "10:20": (0, 1), "10:25": (1, 1)})
run(BB.tick())
p = one("pnt01-v14")
check("a call signal on the 10:00 bar: the call priced nearest 1% of NIFTY (25450 CE at 260), RSI level 65",
      p.get("contract", {}).get("tradingsymbol") == "NIFTY22DEC2625450CE" and p.get("entry_price") == 260.5
      and LEVELS and LEVELS[-1] == 65.0, (p.get("contract", {}).get("tradingsymbol"), LEVELS[-1:]))
at("10:08")
quote("NIFTY22DEC2625450CE", 125.0)
run(BB.tick())
check("the premium halved: out (50% premium stop)", one("pnt01-v14").get("exit_reason") == "premium_stop")
at("10:10", sec=15)
run(BB.tick())
check("another call signal while its Supertrend still points up: no trade (busy until it flips)", len(pos("pnt01-v14")) == 1)
at("10:15", sec=15)
run(BB.tick())
check("the flip bar: no new trade on it", len(pos("pnt01-v14")) == 1)
at("10:20", sec=15)
run(BB.tick())
put = [p for p in pos("pnt01-v14") if p["status"] == "OPEN"]
check("a put signal on the next bar: the put nearest 1% of NIFTY (25850 PE)", len(put) == 1
      and put[0]["contract"]["tradingsymbol"] == "NIFTY22DEC2625850PE", [p["contract"]["tradingsymbol"] for p in put])
at("10:25", sec=15)
run(BB.tick())
check("the Supertrend flips up: the put sold", put and next(p for p in pos("pnt01-v14") if p["_id"] == put[0]["_id"])
      ["exit_reason"] == "supertrend_flip")
check("and no new call on that flip bar", len(pos("pnt01-v14", "OPEN")) == 0)
at("10:30", sec=15)
run(BB.tick())
check("a call signal on the next bar: bought", len(pos("pnt01-v14", "OPEN")) == 1 and len(pos("pnt01-v14")) == 3)
BB._NATIVE.update(day=None, last_bar=None, busy=None)                         # a restart forgets
BB._decided.clear()
at("10:30", sec=40)
run(BB.tick())
check("after a restart the same bar is not traded twice", len(pos("pnt01-v14")) == 3, len(pos("pnt01-v14")))
at("15:14")
run(BB.tick())
check("15:14: out (session end)", len(pos("pnt01-v14", "OPEN")) == 0 and pos("pnt01-v14")[-1]["exit_reason"] == "session_end")

fresh(hhmm="15:05", sec=15)
index("NIFTY", 25650.0, 25640.0)
native_market()
PLAN.clear()
PLAN.update({"15:00": (1, 1)})
run(BB.tick())
check("no entry on a bar that closes after 15:00", pos("pnt01-v14") == [])
fresh(hhmm="15:00", sec=15)
index("NIFTY", 25650.0, 25640.0)
native_market()
PLAN.clear()
PLAN.update({"14:55": (1, 1)})
run(BB.tick())
check("the 14:55 bar (closes 15:00) still trades", len(pos("pnt01-v14")) == 1)
BB.pnt_signals = real_signals
PLAN.clear()

fresh(hhmm="10:05", sec=15)
n = 75 + 10
rng = np.random.default_rng(3)
closes = list(25600 + np.cumsum(rng.normal(0, 8, n)))
five_min(PREV, closes[:75])
five_min(DAY, closes[75:])
s = run(BB.nifty_5m(LE._ist(), DAY))
check("the 5-minute series: yesterday's 75 bars and today's closed ones (the forming bar left out)", s is not None
      and int((s["off"] < 0).sum()) == 75 and int((s["off"] == 0).sum()) == 10, None if s is None else len(s["c"]))
v = {"entry_t": epoch("10:05"), "view": 1, "unit": 30.0}
index("NIFTY", float(closes[-1]), 25600.0)
it = run(BB._itrail_start(v, ANGEL.quotes))
st, _ = BB.supertrend(s["h"], s["l"], s["c"], 10, 3.0)
check("PNT-01 V8's risk from the candles: |close - Supertrend| of the signal bar", it["basis"] == "supertrend"
      and it["risk"] == round(abs(float(s["c"][-1]) - float(st[-1])), 2), it)
sig = BB.pnt_signals(s, 65.0)
check("the signal function runs on the real series (call, put or none per bar)", set(np.unique(sig["side"])) <= {-1, 0, 1}
      and len(sig["side"]) == len(s["c"]))

section("THE BOOKS START AT DEPLOY")

fresh(hhmm="10:00", sec=20)
BB.meta_coll.docs.clear()                                                    # the desk's first run: now
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:59"))
paper("DDN-08", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("10:00", sec=25))
quote("NIFTY22DEC2625650CE", 121.0)
quote("NIFTY22DEC2625550CE", 180.0)
run(BB.tick())
check("first run at 10:00:20: a trade its source opened at 09:59 is not copied", pos("ioa01-niftyopt") == []
      and decision("ioa01-niftyopt") is None)
at("10:00", sec=35)
run(BB.tick())
check("one opened after the start is", len(pos("ddn08-niftyopt")) == 1 and len(pos("ddn08-v10")) == 1)
sm = run(BB.summary())
check("the page shows when the books started", (sm["desk"].get("started_at") or "").startswith("2026-12-17T04:30:20"),
      sm["desk"].get("started_at"))

section("IT ONLY EVER BUYS; MONEY; RESTARTS; BAD READS")

fresh()
index("NIFTY", 25640.0, 25610.0)
paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", -1, 120.0, 180.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 121.0)
run(BB.tick())
check("a trade that opens by SELLING an option is refused, and says why", pos() == []
      and "SELLING" in (decision("ioa01-niftyopt") or ""), decision("ioa01-niftyopt"))

fresh()
BB.positions_coll.docs.append({"_id": "bb|old", "book": "ioa01-niftyopt", "status": "CLOSED", "entry_price": 1.0, "qty": 65,
                               "realized_pnl": -45_000.0, "closed_on": DAY, "opened_on": DAY, "exit_reason": "x"})
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 130.0, 129.5, 130.5)
quote("NIFTY22DEC2625550CE", 180.0)
run(BB.tick())
check("an account with Rs 5,000 left cannot pay Rs 8,482 of premium: skipped, and it says so",
      len(pos("ioa01-niftyopt")) == 1 and "5,000" in (decision("ioa01-niftyopt") or ""), decision("ioa01-niftyopt"))
check("one account's loss is its own: IOA-01 V4 still trades", len(pos("ioa01-v4")) == 1)

fresh()
index("NIFTY", 25640.0, 25610.0)
paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:35"))
quote("NIFTY22DEC2625650CE", 121.0)
run(BB.tick())
if ON:
    p = one("ioa01-niftyopt")
    check("a source trade older than the copy window: no version takes it; the plain copy holds it, at the desk's price and time",
          len(pos()) == 1 and p.get("entry_price") == 120.0 and LE._aware(p["opened_at"]).timestamp() == epoch("09:35"), len(pos()))
else:
    check("a source trade older than the copy window: not copied", pos() == [] and (
        "more than 20 minutes old" in (decision("ioa01-niftyopt") or "") or decision("ioa01-niftyopt") is None))

fresh()
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
sid = paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 121.0)
quote("NIFTY22DEC2625550CE", 180.0)
run(BB.tick())
n0 = len(pos())
BB._decided.clear()
run(BB.tick())
check("after a restart the same trade is not taken twice (the copy, V3, V4, V10)", len(pos()) == n0 == 4, len(pos()))
ANGEL.fail_quotes = True
at("10:05")
run(BB.tick())
check("quotes refused: the pass survives, positions kept", len(pos(status="OPEN")) == 4)
ANGEL.fail_quotes = False
PAPER.premium_trades.docs.clear()                                            # the trade vanishes from its desk
real_db = LE._paper_db
LE._paper_db = lambda: None
at("10:06")
run(BB.tick())
check("its desk unreadable: never taken as gone", len(pos(status="OPEN")) == 4)
LE._paper_db = real_db
at("10:07")
run(BB.tick())
check("readable, the trade missing: a grace period first", len(pos(status="OPEN")) == 4)
at("10:12")
run(BB.tick())
mine = [p for p in pos() if not p.get("follows")]
check("missing for 5 minutes: closed as gone (what follows the desk waits for the look back)", len(pos()) == 4
      and len(mine) == (2 if ON else 4) and all(p["exit_reason"] == "source_gone" for p in mine), len(mine))

fresh(day="2026-12-18")
BB.positions_coll.docs.append({
    "_id": "bb|dhn08-v49|y", "book": "dhn08-v49", "status": "OPEN", "leg": "BUY", "entry_price": 100.5, "qty": 65, "ltp": 91.0,
    "opened_on": DAY, "src_id": "y", "src_closed": True, "exit_mode": "own", "spec": {"hold": 0.3}, "intraday": True,
    "underlying": "NIFTY", "view": 1, "src_entry_t": epoch("09:59"), "opened_at": LE._now(),
    "contract": {"token": token_of("NIFTY22DEC2625650CE"), "tradingsymbol": "NIFTY22DEC2625650CE", "expiry": "2026-12-22"}})
run(BB.tick())
p = pos()[0]
check("an intraday version left open from an earlier day: closed at its last price, marked estimated",
      p["status"] == "CLOSED" and p["exit_reason"] == "missed_exit" and p["exit_price"] == 91.0 and p["exit_estimated"] is True)

if ON:
    section("A COPY OF THE PREMIUM DESK IS THE DESK'S TRADE (28 Dec 2026)")

    C1, C2 = "NIFTY22DEC2625650CE", "NIFTY22DEC2625700CE"
    when = lambda x: LE._aware(x).timestamp()                                       # noqa: E731
    fresh(hhmm="11:48", sec=43)
    index("NIFTY", 25660.0, 25640.0)
    spi = paper("SPI-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 147.10, 70.0, epoch("11:46", sec=2))
    quote(C1, 139.4, 139.2, 139.4)
    run(BB.tick())
    p = one("spi01-niftyopt")
    check("SPI-01, 23 Dec 2026: seen 3 minutes late, held at the desk's 147.10 from 11:46:02, not at its own 139.40",
          p.get("entry_price") == 147.10 and when(p["opened_at"]) == epoch("11:46", sec=2) and p.get("premium") == round(147.10 * 65, 2)
          and (p.get("own") or {}).get("entry_price") == 139.4, (p.get("entry_price"), p.get("own")))
    at("12:21", sec=45)
    close_paper(spi, "exit_signal", 130.50, epoch("12:13", sec=5))
    quote(C1, 144.0, 143.7, 144.2)
    run(BB.tick())
    p = one("spi01-niftyopt")
    check("sold when the desk sold (12:13:05 at 130.50): a loss here too; its own later quote (143.70) is kept beside it",
          p.get("status") == "CLOSED" and p.get("exit_price") == 130.5 and when(p["closed_at"]) == epoch("12:13", sec=5)
          and p.get("realized_pnl") == net(147.10, 130.50) < 0 and p["own"]["exit_price"] == 143.7 and p["exit_reason"] == "source_exit_signal",
          (p.get("exit_price"), p.get("realized_pnl")))
    b = next(r for r in run(BB.summary())["books"] if r["book"] == "spi01-niftyopt")
    check("the account and its day say the same", (b["trades"], b["wins"], b["net_pnl"]) == (1, 0, net(147.10, 130.50))
          and b["by_day"] == [{"date": DAY, "pnl": net(147.10, 130.50)}], b["by_day"])

    fresh(hhmm="10:24")
    index("NIFTY", 25660.0, 25640.0)
    for a in ("HBH-01", "IOA-01", "ADC-01"):
        close_paper(paper(a, "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 117.45, 60.0, epoch("10:16")), "exit_signal", 187.9, epoch("10:21"))
    vix(12.5)
    run(BB.tick())
    p = one("hbh01-niftyopt")
    check("a trade that opened and closed between two rounds of the desk: held too, though no live price was there",
          p.get("status") == "CLOSED" and (p.get("entry_price"), p.get("exit_price")) == (117.45, 187.9)
          and p.get("realized_pnl") == net(117.45, 187.9) and decision("hbh01-niftyopt") == "taken", p.get("status"))
    quote(C1, 185.0)
    quote("NIFTY22DEC2625550CE", 250.0)
    run(BB.tick())
    check("a version that only leaves trades out: the same trade", (one("adc01-v7").get("entry_price"), one("adc01-v7").get("exit_price"),
          one("ioa01-v10").get("exit_price")) == (117.45, 187.9, 187.9), (one("adc01-v7").get("status"), decision("adc01-v7")))
    check("a version in another option (V3): skipped, the desk was out already", pos("ioa01-v3") == []
          and "out again" in (decision("ioa01-v3") or ""), decision("ioa01-v3"))
    n0 = len(pos())
    run(BB.tick())
    look_back("10:30")
    check("nothing is taken twice", len(pos()) == n0, (n0, len(pos())))

    fresh()
    index("NIFTY", 25660.0, 25640.0)
    quote(C1, 120.0)
    quote(C2, 95.0)
    ss = paper("SS-05", "NIFTY", "NIFTY", 1, 25655.0, 25500.0, epoch("09:59"))
    run(BB.tick())
    p = one("ss05-nifty")
    check("an index signal the desk has no option price for yet: this module's own option and price, as before",
          p["contract"]["tradingsymbol"] == C1 and p["entry_price"] == 120.5 and not p.get("follows"), p["entry_price"])
    option_of(ss, "NIFTY 22DEC26 25700 CE", 92.35, epoch("10:00"))
    at("10:01")
    run(BB.tick())
    p = one("ss05-nifty")
    check("the desk's option trade is there: its strike, price and minute", p["contract"]["tradingsymbol"] == C2 and p["entry_price"] == 92.35
          and when(p["opened_at"]) == epoch("10:00") and p["qty"] == 65 and p["own"]["tradingsymbol"] == C1, p["contract"]["tradingsymbol"])
    seen = BB.DESK.last["at"]
    at("10:02")
    PAPER.premium_trades.docs[-1].update(exit=97.0, last=97.0)
    run(BB.tick())
    check("only the running price moved: no pass over the app's database", BB.DESK.last["at"] == seen)
    at("15:12", "2026-12-22")
    option_of(ss, "NIFTY 22DEC26 25700 CE", 92.35, epoch("10:00"), open=False, exit=64.1, exit_t=epoch("15:10", "2026-12-22"), reason="expiry")
    option_of(ss, "NIFTY 29DEC26 25750 CE", 141.2, epoch("15:10", "2026-12-22"), n=2)
    run(BB.tick())
    got = sorted((p["_id"].split("|")[-1], p["status"], p["contract"]["tradingsymbol"], p["entry_price"], p["exit_price"], p["exit_reason"])
                 for p in pos("ss05-nifty"))
    check("held past its expiry: both options, as at the desk", got == [
        ("1", "CLOSED", C2, 92.35, 64.1, "roll"), ("r1", "OPEN", "NIFTY29DEC2625750CE", 141.2, None, None)], got)
    b = next(r for r in run(BB.summary())["books"] if r["book"] == "ss05-nifty")
    check("the change of option counts its money, not a trade", (b["trades"], b["open"], b["net_pnl"]) == (0, 1, net(92.35, 64.1)), b["net_pnl"])

    fresh()
    index("NIFTY", 25660.0, 25640.0)
    quote(C1, 90.0, 89.0, 91.0)
    ctr = paper("CTR-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56"))
    pnt = paper("PNT-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56"))
    run(BB.tick())
    check("versions with exits of their own: bought at the desk's price", {p["book"]: p["entry_price"] for p in pos()} == {
        "ctr01-v49": 100.0, "pnt01-niftyopt": 100.0, "pnt01-v8": 100.0, "pnt01-v15": 100.0, "pnt01-v15-v44": 100.0},
        {p["book"]: p["entry_price"] for p in pos()})
    at("10:20")
    close_paper(pnt, "exit_signal", 104.0, epoch("10:12"))
    quote(C1, 95.0, 94.5, 95.5)
    run(BB.tick())
    p = one("pnt01-v15")
    check("the desk's exit ended it: the desk's price and time", (p["exit_price"], when(p["closed_at"]), p["realized_pnl"]) == (
        104.0, epoch("10:12"), net(100.0, 104.0)), p["exit_price"])
    at("10:40")
    quote(C1, 69.0, 68.5, 69.5)
    run(BB.tick())
    p = one("ctr01-v49")
    check("its own stop, 30% under the desk's price: at the live price", (p["exit_reason"], p["exit_price"], p["realized_pnl"]) == (
        "premium_stop", 68.5, net(100.0, 68.5)), (p["exit_reason"], p["exit_price"]))
    close_paper(ctr, "exit_signal", 60.0, epoch("10:50"))
    look_back("10:55")
    check("and it stays its own", one("ctr01-v49")["exit_price"] == 68.5)

    fresh()
    index("NIFTY", 25660.0, 25640.0)
    quote(C1, 100.0)
    ids_ = {a: paper(a, "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56")) for a in ("SPI-01", "KRA-01", "DDN-08")}
    run(BB.tick())
    for a in ids_:
        close_paper(ids_[a], "exit_signal", 110.0, epoch("10:05"))
    at("10:07")
    run(BB.tick())
    cash = run(BB.account_cash("spi01-niftyopt"))
    keep = [d for d in PAPER.premium_trades.docs]
    PAPER.premium_trades.docs = [d for d in keep if d["_id"] != ids_["SPI-01"]]          # the desk's evening pass takes it back
    look_back("17:42")
    check("a trade the desk took back: five minutes first", one("spi01-niftyopt")["status"] == "CLOSED")
    look_back("17:47")
    b = next(r for r in run(BB.summary())["books"] if r["book"] == "spi01-niftyopt")
    check("then taken back here: on file, in no sum and no list", one("spi01-niftyopt")["status"] == "REMOVED" and b["trades"] == 0
          and b["net_pnl"] == 0 and b["open"] == 0 and run(BB.positions(book="spi01-niftyopt")) == []
          and cash != 50_000 and run(BB.account_cash("spi01-niftyopt")) == 50_000, (b["trades"], b["net_pnl"]))
    PAPER.premium_trades.docs = keep
    look_back("17:52")
    check("the desk has it again: so has this module", one("spi01-niftyopt")["status"] == "CLOSED"
          and run(BB.account_cash("spi01-niftyopt")) == cash)
    close_paper(ids_["KRA-01"], "target", 121.0, epoch("10:09"))
    look_back("17:57")
    check("the evening pass changed an exit: changed here", one("kra01-niftyopt")["exit_price"] == 121.0
          and one("kra01-niftyopt")["realized_pnl"] == net(100.0, 121.0))
    PAPER.premium_trades.docs = []
    look_back("18:02")
    look_back("18:08")
    check("every record gone at once is a desk in trouble: nothing is taken back", {p["status"] for p in pos()} == {"CLOSED"}
          and BB.DESK.last["held_back"], BB.DESK.last["held_back"])
    PAPER.premium_trades.docs = keep

    fresh()
    index("NIFTY", 25660.0, 25640.0)
    quote(C1, 100.0, 99.0, 101.0)
    spi = paper("SPI-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56"))
    run(BB.tick())
    close_paper(spi, "exit_signal")
    at("10:03")
    run(BB.tick())
    at("10:04")
    run(BB.tick())
    p = one("spi01-niftyopt")
    check("closed at the desk without a price: sold at the live bid", (p["status"], p["exit_price"]) == ("CLOSED", 99.0), (p["status"], p["exit_price"]))
    fresh(day="2026-12-23")
    old = paper("SPI-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56", "2026-12-22"), day="2026-12-22")
    BB._START["t"] = epoch("09:00", "2026-12-22")
    BB.positions_coll.docs.append({"_id": f"bb|spi01-niftyopt|{old}", "book": "spi01-niftyopt", "name": "SPI-01", "status": "OPEN", "src": "premium",
                                   "src_id": old, "src_entry_t": epoch("09:56", "2026-12-22"), "entry_price": 100.0, "qty": 65, "ltp": 4.0, "follows": True,
                                   "desk": True, "exit_mode": "source", "spec": {}, "underlying": "NIFTY", "view": 1, "opened_on": "2026-12-22",
                                   "opened_at": LE._now(), "contract": {"token": token_of(C1), "tradingsymbol": C1, "underlying": "NIFTY",
                                                                        "expiry": "2026-12-22", "strike": 25650.0, "option_type": "CE"}})
    run(BB.tick())
    look_back("10:06")
    run(BB.tick())
    check("its option has expired and the desk never ended it: closed once, and it stays closed",
          (one("spi01-niftyopt")["status"], one("spi01-niftyopt")["exit_reason"]) == ("CLOSED", "expired"), one("spi01-niftyopt")["status"])

    fresh()
    index("NIFTY", 25660.0, 25640.0)
    quote(C1, 100.0)
    BB.positions_coll.docs.append({"_id": "x", "book": "spi01-niftyopt", "status": "CLOSED", "realized_pnl": -45_000.0})
    paper("SPI-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 100.0, 60.0, epoch("09:56"))
    run(BB.tick())
    look_back("10:06")
    check("an account that cannot pay: not held, and it says so", len(pos("spi01-niftyopt")) == 1 and "5,000" in (decision("spi01-niftyopt") or ""),
          decision("spi01-niftyopt"))

section("AX-03'S VERSIONS: THEIR OWN SIGNALS ON NIFTY'S CLOSED 1-MINUTE CANDLES")

AXD = "2026-12-18"                                      # a Friday; yesterday's close 25,600; the option: Tuesday 22 Dec's
ATM, ITM = "NIFTY22DEC2625650CE", "NIFTY22DEC2625600CE"


def minutes(day=AXD, base=25625.0, **marks):
    """1-minute NIFTY candles 09:15-15:29: flat at `base`, the 9:30-10:00 range 25,600-25,650 (0.195%), then the marks:
    m1005=(open, high, low, close)."""
    y, mo, d = map(int, day.split("-"))
    rows = []
    for i in range(375):
        ts = datetime(y, mo, d, 9, 15) + timedelta(minutes=i)
        o = h = l = c = base
        if ts.strftime("%H:%M") == "09:40":
            h = 25650.0
        if ts.strftime("%H:%M") == "09:50":
            l = 25600.0
        o, h, l, c = marks.get(ts.strftime("m%H%M"), (o, h, l, c))
        rows.append([ts.strftime("%Y-%m-%dT%H:%M:00+05:30"), o, h, l, c, 0])
    ANGEL.rows.setdefault((NIFTY_TOK, "1"), {})[day] = rows


def fifteens(day=AXD, close=25500.0, n=24):
    """The 15-minute candles of the n sessions before `day`, every one closing at `close`."""
    from app.services import market_calendar
    d = date.fromisoformat(day)
    for _ in range(n):
        d = market_calendar.previous_trading_day(d)
        ANGEL.rows.setdefault((NIFTY_TOK, "15"), {})[d.isoformat()] = [
            [f"{d}T{(555 + 15 * i) // 60:02d}:{(555 + 15 * i) % 60:02d}:00+05:30", close, close, close, close, 0] for i in range(25)]


def ax_day(hhmm="10:00", sec=6, x=15.0, **marks):
    fresh(day=AXD, hhmm=hhmm, sec=sec)
    minutes(**marks)
    fifteens()
    vix(x)
    index("NIFTY", 25625.0, 25625.0)
    quote(ATM, 110.0, 109.5, 110.5)
    quote(ITM, 140.0, 139.5, 140.5)


def step(hhmm, sec=6):
    at(hhmm, AXD, sec)
    run(BB.tick())


def ax_open():
    return sorted(p["name"][6:] for p in pos(status="OPEN"))


BREAK = {"m1005": (25640.0, 25655.0, 25638.0, 25652.0)}
ax_day(**BREAK)
step("10:00")
check("the range ends at 10:00: V148 and V394 skip at once, with the reason", decision("ax03-v148")
      == "skipped: the range is 0.195% of NIFTY (under 0.25%)" and decision("ax03-v394")
      == "skipped: the range is 0.195% of NIFTY (under 0.2%)" and pos() == [], decision("ax03-v394"))
check("V367 takes no trades on a Friday", decision("ax03-v367") == "skipped: no trades on a Friday", decision("ax03-v367"))
step("10:05", 50)
check("NIFTY above the range inside the 10:05 minute: nothing is bought before that minute has closed", pos() == [])
step("10:06", 2)
check("two seconds after its end: Angel's candle gets five seconds first", pos() == [])
step("10:06", 6)
check("the minute closed: bought at the offer by every version whose rule says so", ax_open()
      == ["V035", "V038", "V043", "V199", "V295", "V372", "V401"], ax_open())
check("the at-the-money call of the next expiry, 1 lot, one trade", {p["contract"]["tradingsymbol"] for p in pos()} == {ATM}
      and all(p["entry_price"] == 110.5 and p["qty"] == 65 and p["leg"] == "BUY" and p["exit_mode"] == "ax03" for p in pos()))
lv = {p["name"][6:]: (p["ax"]["stop"], p["ax"]["tgt"]) for p in pos()}
check("their levels: entry 25,651 (1 point worse); the range's low or 75% back; targets by points, range or stop distance",
      lv["V035"] == (25600.0, 25751.0) and lv["V043"] == (25600.0, 25689.25) and lv["V038"] == (25600.0, 25688.5)
      and lv["V372"] == (25612.5, 25681.0) and lv["V401"] == (25600.0, 25676.5), lv)
check("V438 buys puts only; V218's range ends at 10:15; V328, V228 and V209 wait for a candle to close outside",
      not any(decision(f"ax03-v{n}") for n in ("438", "218", "328", "228")), {n: decision(f"ax03-v{n}") for n in ("438", "218", "328", "228")})
step("10:06", 21)
step("10:07")
check("the next passes buy nothing twice", len(pos()) == 7)
BB._decided.clear()
BB._AXF.update(known=None, started=None)
BB._N1.update(day=None, bars={}, tried=None)
step("10:08")
check("nor does a restart", len(pos()) == 7)

section("AX-03'S VERSIONS: THE EXITS")

ax_day(hhmm="10:05", **BREAK, m1020=(25655.0, 25680.0, 25650.0, 25678.0), m1030=(25670.0, 25760.0, 25590.0, 25600.0))
step("10:06")
n7 = len(pos(status="OPEN"))
quote(ATM, 128.0, 127.5, 128.5)
step("10:20", 50)
early = len(pos(status="OPEN"))
step("10:21")
check("NIFTY at 25,676.50 in the 10:20 minute: V401 out at its target once that minute has closed, at the bid", n7 == 7 and early == 7
      and one("ax03-v401").get("exit_reason") == "index_target" and one("ax03-v401").get("exit_price") == 127.5
      and one("ax03-v401").get("realized_pnl") == net(110.5, 127.5), ax_open())
check("V372's target (25,681) was not reached: held", one("ax03-v372").get("status") == "OPEN")
step("10:31")
check("one minute touches both the stop and the target: the stop counts, as in the backtest", ax_open() == [] and {
      p["exit_reason"] for p in pos() if p["book"] != "ax03-v401"} == {"index_stop"}, ax_open())

ax_day(hhmm="10:05", **BREAK)
step("10:06")
step("12:59", 50)
at1 = one("ax03-v199").get("status")
step("14:30")
check("V199 sells by 14:30, the others by 15:12", at1 == "OPEN" and one("ax03-v199").get("exit_reason") == "time_exit"
      and one("ax03-v035").get("status") == "OPEN")
step("15:12")
check("15:12: all out (time exit)", ax_open() == [] and one("ax03-v035").get("exit_reason") == "time_exit")
check("14:30 passed without its break: V438 says so", (decision("ax03-v438") or "").startswith("no break of 25,600.00-25,650.00 by 14:30"),
      decision("ax03-v438"))

ax_day(hhmm="10:05", **BREAK)
step("10:06")
ANGEL.quotes.pop(token_of(ATM))
minutes(**BREAK, m1010=(25620.0, 25620.0, 25590.0, 25595.0))
step("10:11")
due = {p["exit_due"] for p in pos() if p["status"] == "OPEN"}
quote(ATM, 80.0, 79.5, 80.5)
step("10:11", 21)
check("at the stop without an option price: sold on the first pass that has one", due == {"index_stop"} and ax_open() == []
      and all(p["exit_price"] == 79.5 and p["exit_reason"] == "index_stop" for p in pos()))

ax_day(hhmm="10:05", **BREAK)
step("10:06")
ANGEL.fail_candles = True
index("NIFTY", 25599.0, 25625.0)
quote(ATM, 85.0, 84.5, 85.5)
step("10:08")
held = len(pos(status="OPEN"))
step("10:12")
check("Angel's candles stop coming: NIFTY's live price stands in, and the stop still works", held == 7 and ax_open() == []
      and {p["exit_reason"] for p in pos()} == {"index_stop"}, (held, ax_open()))

section("AX-03'S VERSIONS: THE OTHER RULES")

ax_day(hhmm="10:05", **BREAK, **{f"m10{m}": (25655.0, 25660.0, 25651.0, 25655.0) for m in range(10, 60)})
for t in ("10:10", "10:15", "10:16", "10:20"):
    step(t)
got = {p["name"][6:]: (_h := p["ax"]["em"], p["contract"]["tradingsymbol"]) for p in pos()}
check("V228 (above the 20-day average) on the 10:10-10:15 candle that closed outside; V328 one strike in the money, on the 10:10-10:20 one",
      got.get("V228") == (614, ATM) and got.get("V328") == (619, ITM), got)
check("V209 on the same 10-minute candle (2 trading days before the expiry), out by 13:00", got.get("V209") == (619, ATM)
      and one("ax03-v209")["ax"]["off"] == 780)
check("V218: VIX 15 at 10:15; its own 9:30-10:15 range is 25,600-25,660, touched by the 10:15 minute", got.get("V218") == (615, ATM)
      and one("ax03-v218")["ax"]["tgt"] == 25741.0, got.get("V218"))
quote(ATM, 166.0, 165.5, 166.5)
step("10:22")
check("V228: the option up 50%: sold", one("ax03-v228").get("exit_reason") == "premium_target" and one("ax03-v228").get("exit_price") == 165.5)

ax_day(x=13.5, m0935=(25625.0, 25675.0, 25625.0, 25625.0), **BREAK, m1007=(25660.0, 25676.0, 25655.0, 25670.0))
step("10:08")
check("a wider day (75 points, 0.29%): V394 and V148 trade too, each with its own target", {"V394", "V148"} <= set(ax_open())
      and one("ax03-v394")["ax"]["tgt"] == 25751.0 and one("ax03-v148")["ax"]["tgt"] == 25788.5 and one("ax03-v148")["ax"]["hold"] == 45, ax_open())
step("10:15")
check("V218: India VIX 13.50 at 10:15 is under 14: skipped", decision("ax03-v218") == "skipped: India VIX 13.50 is under 14", decision("ax03-v218"))

ax_day(hhmm="10:05", m1005=(25610.0, 25612.0, 25595.0, 25598.0))
quote("NIFTY22DEC2625600PE", 100.0, 99.5, 100.5)
step("10:06")
check("a break of the low buys the at-the-money put; V372 (calls only), V401 (over yesterday's close at 10:00) do not",
      {p["contract"]["tradingsymbol"] for p in pos()} == {"NIFTY22DEC2625600PE"} and "V438" in ax_open()
      and not {"V372", "V401"} & set(ax_open()), ax_open())
check("a put's stop is the range's high, its target below", one("ax03-v035")["ax"]["stop"] == 25650.0 and one("ax03-v035")["ax"]["tgt"] == 25499.0)

fresh(day="2026-12-17", hhmm="10:05", sec=6)            # a Thursday
minutes(day="2026-12-17", **BREAK)
fifteens(day="2026-12-17")
vix(15.0)
index("NIFTY", 25625.0, 25625.0)
quote(ATM, 110.0, 109.5, 110.5)
quote(ITM, 140.0, 139.5, 140.5)
at("10:06", "2026-12-17", 6)
run(BB.tick())
check("a Thursday: V199 stays out; V367 buys one strike in the money", decision("ax03-v199") == "skipped: no trades on a Thursday"
      and one("ax03-v367").get("contract", {}).get("tradingsymbol") == ITM, decision("ax03-v199"))
check("V209: three trading days to the expiry is one too many", "3 trading days" in (decision("ax03-v209") or ""), decision("ax03-v209"))
quote(ITM, 98.0, 97.5, 98.5)
at("10:20", "2026-12-17", 6)
run(BB.tick())
check("V367: the option down 30%: sold", one("ax03-v367").get("exit_reason") == "premium_stop")
fresh(day="2026-12-17", hhmm="10:05", sec=6)
minutes(day="2026-12-17", **BREAK)
index("NIFTY", 25625.0, 25625.0)
quote(ITM, 140.0, 139.5, 140.5)
for t in ("10:06", "10:50", "10:51"):
    at(t, "2026-12-17", 6)
    run(BB.tick())
    if t == "10:50":
        held = one("ax03-v367").get("status")
check("V367: held 45 minutes, not longer", held == "OPEN" and one("ax03-v367").get("exit_reason") == "max_hold")

section("AX-03'S VERSIONS: LATE, MISSING AND POOR")

ax_day(hhmm="10:30", **BREAK)
step("10:30")
check("the break seen 24 minutes late (a restart): not taken, and says so", pos() == [] and "seen 24 minutes late" in (decision("ax03-v035") or ""),
      decision("ax03-v035"))
ax_day(hhmm="10:05", **BREAK)
step("10:09")
check("three minutes late: still taken", len(pos()) == 7)
ax_day(hhmm="10:05", **BREAK)
BB._FACTS_TRY[(AXD, "NIFTY")] = LE._mono()              # yesterday's candles could not be read a moment ago
step("10:06")
check("yesterday's close not in yet: V401 and V394 wait, the rest trade", "V035" in ax_open() and not {"V401", "V394"} & set(ax_open())
      and decision("ax03-v401") is None)
step("10:08")
check("it comes two minutes later, inside the five: V401 trades, V394 skips by its range", "V401" in ax_open()
      and "under 0.2%" in (decision("ax03-v394") or ""), (ax_open(), decision("ax03-v394")))
ax_day(hhmm="10:05", **BREAK)
BB.positions_coll.docs.append({"_id": "bb|ax03-v035|old", "book": "ax03-v035", "status": "CLOSED", "entry_price": 1.0, "qty": 65,
                               "realized_pnl": -45_000.0, "opened_on": "2026-12-16", "closed_on": "2026-12-16", "exit_reason": "time_exit"})
step("10:06")
check("an account that cannot pay: skipped, and says so", "V035" not in ax_open() and "needs Rs 7,182" in (decision("ax03-v035") or "")
      and "V043" in ax_open(), decision("ax03-v035"))
rows = {r["book"]: r for r in run(BB.summary())["books"]}
check("the 15 books start on their own day, not with the first 63", rows["ax03-v035"]["started_at"].startswith("2026-12-18T04:36")
      and rows["ioa01-niftyopt"]["started_at"].startswith("2026-12-18T03:30"), rows["ax03-v035"]["started_at"])
ax_day(hhmm="10:05", **BREAK)
step("10:06")
at("10:00", "2026-12-21", 6)
run(BB.tick())
check("left open from an earlier day: closed at its price, marked estimated", all(p["exit_reason"] == "missed_exit" and p["exit_estimated"]
                                                                                 for p in pos() if p["opened_on"] == AXD))

section("THE TEN RANGES: THE ENTRY")

# NIFTY flat at 25,625: a high of 25,650 and a low of 25,600 inside nine of the ten ranges (0.195% of NIFTY), one point more
# on each side inside 9:25-11:00, so that nothing touches that one before the break
FLAT = {"m0940": (25625.0, 25651.0, 25625.0, 25625.0), "m0950": (25625.0, 25625.0, 25599.0, 25625.0),
        "m1105": (25625.0, 25650.0, 25625.0, 25625.0), "m1110": (25625.0, 25625.0, 25600.0, 25625.0)}
UP = {"m1155": (25640.0, 25655.0, 25638.0, 25652.0)}
CE2, PE2 = "NIFTY22DEC2625550CE", "NIFTY22DEC2625700PE"
RB = {i[3:]: i for i, _n, _s in BB.AX.RANGES}


def rb_day(hhmm="11:50", sec=6, close=25500.0, **marks):
    """A Friday: yesterday closed at 25,600 (the sessions before at `close`), today opened at 25,625."""
    fresh(day=AXD, hhmm=hhmm, sec=sec)
    minutes(**{**FLAT, **marks})
    fifteens(close=close)
    vix(15.0)
    index("NIFTY", 25625.0, 25625.0)
    quote(CE2, 180.0, 179.5, 180.5)
    quote(PE2, 170.0, 169.5, 170.5)


def rb_open():
    return sorted(p["book"][3:] for p in pos(status="OPEN") if p["group"] == "K")


def rb(book):
    return one(RB[book])


def why_not(book):
    return decision(RB[book]) or ""


check("ten books on their own signals, by the rules file AX-03's versions use", len(RB) == 10 and all(
    b.family == "native" and b.strategy == "RB" and b.spec["strike"] == 2 and BB._exit_mode(b, False) == "ax03"
    for b in BB.BOOKS if b.group == "K"))
rb_day(hhmm="11:00")
step("11:00")
check("the 9:25-11:00 range ends first; no other of the ten is asked before its own range is over", why_not("0925-1100") == ""
      and not any(d["book"].startswith("rb-") for d in BB.state_coll.docs))
rb_day(**UP)
step("11:50")
check("ranges of 0.195%: the two that want a wider one skip, with the reason", why_not("1055-1140")
      == "skipped: the range is 0.195% of NIFTY (under 0.25%)" and why_not("1045-1135")
      == "skipped: the range is 0.195% of NIFTY (under 0.35%)", (why_not("1055-1140"), why_not("1045-1135")))
check("NIFTY opened 0.10% away from yesterday's close: 10:50-11:40 wants 0.3%", why_not("1050-1140")
      == "skipped: NIFTY opened with a 0.10% gap (under 0.3%)", why_not("1050-1140"))
step("11:55", 50)
check("NIFTY over the ranges inside the 11:55 minute: nothing is bought before it has closed", rb_open() == [])
step("11:56")
six = ["0925-1100", "1005-1125", "1010-1125", "1030-1130", "1045-1150", "1100-1145"]
check("the minute closed: six ranges broken upward, six buys", rb_open() == six, rb_open())
check("the call two strikes in the money of the next expiry, 1 lot, at the offer", {
    (p["contract"]["tradingsymbol"], p["entry_price"], p["qty"], p["leg"]) for p in pos(status="OPEN") if p["group"] == "K"}
      == {(CE2, 180.5, 65, "BUY")})
lv = {k: (rb(k)["ax"]["px"], rb(k)["ax"]["stop"], rb(k)["ax"]["tgt"], rb(k)["ax"]["hold"]) for k in six}
LEVELS = {k: (25651.0, 25600.0, 25906.0 if k == "1100-1145" else 25804.0, None) for k in six[1:]}
LEVELS["0925-1100"] = (25652.0, 25599.0, 25917.0, 120)
check("entry one point past the range, stop at its low, targets 3 and 5 times the 51 points at risk (53 for 9:25-11:00, which has "
      "120 minutes at most)", lv == LEVELS, lv)
step("12:00")
check("10:15-11:15 waited for a 5-minute candle to close outside: 11:55-12:00 did not", rb_open() == six and why_not("1015-1115") == "")
rb_day(**UP, m1159=(25650.0, 25660.0, 25650.0, 25658.0))
step("12:00")
check("and here it did: bought on that close, the target 3 times its own 59 points", rb("1015-1115")["ax"]["em"] == 719
      and rb("1015-1115")["ax"]["px"] == 25659.0 and rb("1015-1115")["ax"]["tgt"] == 25836.0, rb("1015-1115").get("ax"))
rb_day()
step("12:00")
check("10:30-11:30 trades only a break in the 30 minutes after its range", why_not("1030-1130").startswith(
    "no break of 25,600.00-25,650.00 by 12:00"), why_not("1030-1130"))

section("THE TEN RANGES: THE DAY'S DIRECTION AND THE WIDE DAY")

DOWN = {"m1155": (25610.0, 25612.0, 25595.0, 25598.0)}
rb_day(**DOWN)
step("11:56")
check("a break downward buys the put; the three that follow the day's direction (up) do not", rb_open()
      == ["1005-1125", "1010-1125", "1030-1130"] and {p["contract"]["tradingsymbol"] for p in pos(status="OPEN") if p["group"] == "K"}
      == {PE2}, rb_open())
rb_day(close=25700.0, **DOWN)
step("11:56")
check("yesterday closed below the day before and below its 20-day average: 9:25-11:00 and 10:45-11:50 take the put", set(rb_open())
      == {"0925-1100", "1005-1125", "1010-1125", "1030-1130", "1045-1150"}, rb_open())
check("a put's levels: stop at the range's high, target below", rb("1045-1150")["ax"]["stop"] == 25650.0
      and rb("1045-1150")["ax"]["tgt"] == 25446.0, rb("1045-1150").get("ax"))
WIDE = {"m0915": (25690.0, 25690.0, 25620.0, 25625.0), "m0940": (25625.0, 25701.0, 25625.0, 25625.0),
        "m1105": (25625.0, 25700.0, 25625.0, 25625.0), "m1155": (25690.0, 25705.0, 25688.0, 25702.0)}
rb_day(**WIDE)
quote("NIFTY22DEC2625600CE", 150.0, 149.5, 150.5)
step("11:56")
check("a range of 0.39% and an opening gap of 0.35%: the three that wanted them trade, the three that want a small range skip",
      {"1055-1140", "1045-1135", "1050-1140"} <= set(rb_open())
      and all("not under" in why_not(k) for k in ("1015-1115", "1010-1125", "1005-1125")), (rb_open(), why_not("1005-1125")))
check("10:45-11:35: the stop half-way back into the range, the target twice that distance", rb("1045-1135")["ax"]["stop"] == 25650.0
      and rb("1045-1135")["ax"]["tgt"] == 25803.0, rb("1045-1135").get("ax"))

section("THE TEN RANGES: A STOP THAT MOVES")

RUN = {"m1205": (25660.0, 25706.0, 25645.0, 25690.0)}         # 55 points in profit (the risk is 51), and back under the entry
rb_day(**UP, **RUN)
step("11:56")
step("12:06")
check("the minute that brings the profit does not use the moved stop: six still open", rb_open() == six, rb_open())
check("NIFTY's best level is saved with the position", rb("1045-1150")["ax"]["best"] == 25706.0 and rb("1045-1150")["ax"]["seen"] == 725)
BB._decided.clear()
BB._AXF.update(known=None, started=None)
BB._N1.update(day=None, bars={}, tried=None)
minutes(**FLAT, **UP, **RUN, m1206=(25690.0, 25692.0, 25652.5, 25660.0))
quote(CE2, 190.0, 189.5, 190.5)
step("12:07")
check("a restart later, 25,652.50: the four trailing stops (25,655 and 25,653) are hit, the two at the entry (25,651) not", rb_open()
      == ["1045-1150", "1100-1145"] and {rb(k)["exit_reason"] for k in ("0925-1100", "1005-1125", "1010-1125", "1030-1130")}
      == {"index_trail"} and rb("1030-1130")["exit_price"] == 189.5, rb_open())
minutes(**FLAT, **UP, **RUN, m1206=(25690.0, 25692.0, 25652.5, 25660.0), m1210=(25660.0, 25661.0, 25650.0, 25655.0))
step("12:11")
check("back at the entry: those two sell too, and say the stop had moved there", rb_open() == [] and {
    rb(k)["exit_reason"] for k in ("1045-1150", "1100-1145")} == {"index_entry"})
rb_day(**UP, m1204=(25652.0, 25701.0, 25652.0, 25690.0), m1206=(25690.0, 25692.0, 25640.0, 25645.0), m1210=(25640.0, 25645.0, 25599.0, 25610.0))
step("11:56")
step("12:09")
half = rb_open()
step("12:11")
check("50 points in profit are one short of the risk: the stop stays at the range's low", half == six and rb_open() == []
      and {rb(k)["exit_reason"] for k in six} == {"index_stop"}, half)
rb_day(**UP, **RUN)
step("11:56")
step("12:06")
ANGEL.fail_candles = True
index("NIFTY", 25651.0, 25625.0)
step("12:10")
check("candles stop coming: NIFTY's live price is held against the moved stops", rb_open() == [] and {
    rb(k)["exit_reason"] for k in six} == {"index_trail", "index_entry"}, rb_open())
rb_day(**UP, m1203=(25655.0, 25810.0, 25650.0, 25800.0))
step("11:56")
step("12:04")
check("25,804 reached: the four with a target of 3 risks sell; those of 5 risks hold", rb_open() == ["0925-1100", "1100-1145"]
      and rb("1045-1150")["exit_reason"] == "index_target", rb_open())
rb_day(**UP)
step("11:56")
step("13:55")
held = rb("0925-1100")["status"]
step("13:56")
check("9:25-11:00 is out after 120 minutes, the others at 15:12", held == "OPEN" and rb("0925-1100")["exit_reason"] == "max_hold"
      and len(rb_open()) == 5)
step("15:12")
check("15:12: all out", rb_open() == [] and rb("1100-1145")["exit_reason"] == "time_exit")
rows = {r["book"]: r for r in run(BB.summary())["books"]}
check("the ten start on their own day too, kept through a restart", rows["rb-1100-1145"]["started_at"] is not None
      and rows["rb-1100-1145"]["started_at"] == rows["ax03-v035"]["started_at"] and any(
          d["_id"] == "wave|rb10" and d["books"] == 10 for d in BB.meta_coll.docs))
rb_day(**UP)
BB.positions_coll.docs.append({"_id": "bb|rb-1100-1145|old", "book": "rb-1100-1145", "status": "CLOSED", "entry_price": 1.0, "qty": 65,
                               "realized_pnl": -40_000.0, "opened_on": "2026-12-16", "closed_on": "2026-12-16", "exit_reason": "time_exit"})
step("11:56")
check("an account that cannot pay for two strikes in the money: skipped, and says so", "1100-1145" not in rb_open()
      and "needs Rs 11,732" in why_not("1100-1145"), why_not("1100-1145"))

section("TABLE M: 9:15-9:30 WITH THE STOP AND THE TARGET SWAPPED")

SW = BB.AX.SWAPPED[0][0]
# NIFTY flat at 25,645, opened there (yesterday closed at 25,600: up); the 9:15-9:30 range is 25,610-25,650: the stop is 20 points
# from the entry
SPAN = {"m0918": (25645.0, 25650.0, 25645.0, 25645.0), "m0922": (25645.0, 25645.0, 25610.0, 25645.0), "m0940": (25645.0,) * 4,
        "m0950": (25645.0,) * 4}
OUT_UP = {"m0934": (25646.0, 25662.0, 25646.0, 25660.0)}
OUT_DOWN = {"m0934": (25620.0, 25621.0, 25598.0, 25600.0)}
SCE, SPE, YDAY = "NIFTY22DEC2625550CE", "NIFTY22DEC2625700PE", "2026-12-17"


def stored(px):
    """Yesterday's last price in the app's own 5-minute candles; None: they are not there and Angel is asked."""
    BB.TEN._stored = lambda now: {(YDAY, 925): (px,) * 4} if px else {}


def sw_minutes(base=25645.0, **marks):
    minutes(base=base, **{**SPAN, **marks})


def sw_day(px=None, angel=True, **marks):
    stored(px)
    fresh(day=AXD, hhmm="09:15", sec=6)
    sw_minutes(**marks)
    fifteens()
    vix(15.0)
    index("NIFTY", 25645.0, 25645.0)
    quote(SCE, 180.0, 179.5, 180.5)
    quote(SPE, 170.0, 169.5, 170.5)
    if not angel:
        ANGEL.rows[(NIFTY_TOK, "1")].pop(YDAY)


def sw():
    return one(SW)


STORED = BB.TEN._stored
check("one book on its own signal, by the rules file the ranges use", [b.id for b in BB.BOOKS if b.group == "M"] == [SW]
      and BB.BOOKS_BY_ID[SW].strategy == "SW" and BB._exit_mode(BB.BOOKS_BY_ID[SW], False) == "ax03" and SW not in RB.values())
UP2 = {**OUT_UP, "m0936": (25660.0, 25680.5, 25645.0, 25660.0)}
sw_day(m0932=(25646.0, 25670.0, 25646.0, 25648.0), **UP2)
step("09:29")
step("09:33")
check("NIFTY over the range inside the first 5-minute candle: nothing is bought before that candle has closed", pos() == []
      and decision(SW) is None)
step("09:35", 2)
check("two seconds after its end: Angel's candle gets five seconds first", pos() == [])
step("09:35")
check("the 9:30-9:35 candle closed over the range: bought six seconds later", sw().get("status") == "OPEN" and sw()["ax"]["em"] == 574, sw().get("ax"))
check("the call two strikes in the money of the next expiry, 1 lot, at the offer", (sw()["contract"]["tradingsymbol"], sw()["entry_price"],
      sw()["qty"], sw()["leg"]) == (SCE, 180.5, 65, "BUY"))
check("entry 25,661, the stop half the range's height (20 points) under it, no target", (sw()["ax"]["px"], sw()["ax"]["stop"], sw()["ax"]["tgt"])
      == (25661.0, 25641.0, None), sw()["ax"])
check("the books of tables I and K have decided nothing yet", {d["book"] for d in BB.state_coll.docs if d.get("src_key") != "YT"} == {SW}, {d["book"] for d in BB.state_coll.docs})
step("09:38")
check("19.5 points in profit are short of the 20 at risk: the stop stays", sw()["status"] == "OPEN" and sw()["ax"]["best"] == 25680.5)
sw_minutes(**UP2, m0938=(25665.0, 25681.0, 25645.0, 25665.0), m0939=(25665.0, 25666.0, 25661.0, 25662.0), m0944=(25690.0, 25701.0, 25690.0, 25700.0))
step("09:39")
check("20 points in profit: the minute that brings them does not use the moved stop yet", sw()["status"] == "OPEN" and sw()["ax"]["best"] == 25681.0)
quote(SCE, 184.0, 183.5, 184.5)
step("09:40")
check("back at the entry a minute later: sold at the bid, and says the stop had moved there", (sw()["status"], sw()["exit_reason"], sw()["exit_price"])
      == ("CLOSED", "index_entry", 183.5), sw().get("exit_reason"))
step("09:46")
check("one trade a day: the next candle that closes outside is not taken", len(pos()) == 1)
sw_day(**OUT_UP, m0937=(25650.0, 25651.0, 25641.0, 25645.0))
step("09:35")
step("09:38")
check("20 points against it: out at the stop", sw()["exit_reason"] == "index_stop", sw().get("exit_reason"))
FAR = {**OUT_UP, "m1030": (25700.0, 26110.0, 25690.0, 26100.0)}
sw_day(**FAR)
step("09:35")
step("10:31")
sw_minutes(base=26000.0, **FAR)
step("15:11")
held = sw()["status"], sw()["ax"]["best"]
step("15:12")
check("449 points in profit: there is no target, it runs on until 15:12", held == ("OPEN", 26110.0) and sw()["exit_reason"] == "time_exit",
      (held, sw().get("exit_reason")))
sw_day(**OUT_DOWN)
step("09:35")
check("NIFTY opened up: a candle that closes under the range is not taken", pos() == [] and decision(SW) is None)
sw_day(25680.0, **OUT_DOWN)
step("09:35")
check("yesterday closed at 25,680, so it opened down: the same candle buys the put two strikes in the money, the stop 20 points over the entry",
      sw()["contract"]["tradingsymbol"] == SPE and (sw()["ax"]["px"], sw()["ax"]["stop"]) == (25599.0, 25619.0), sw().get("ax"))
sw_day(25680.0, **OUT_UP)
step("09:35")
check("and one that closes over the range is not taken", pos() == [] and decision(SW) is None)
sw_day(25590.0, angel=False, **OUT_UP)
step("09:35")
check("Angel has nothing for yesterday: its close comes from the app's own candles, and the trade is on time", sw().get("status") == "OPEN"
      and BB._AXF["pc"] == 25590.0 and (AXD, "NIFTY") not in BB._FACTS)
sw_day(angel=False, **OUT_UP)
step("09:35")
waits = pos() == [] and decision(SW) is None
stored(25600.0)
step("09:38")
check("yesterday's close is nowhere: it waits; there three minutes later: still taken", waits and sw().get("status") == "OPEN")
sw_day(angel=False, **OUT_UP)
step("09:35")
stored(25600.0)
step("09:40")
check("there five minutes later: too late, missed, and says so", pos() == []
      and (decision(SW) or "").startswith("missed: NIFTY broke the range at 09:34, seen 5 minutes late"), decision(SW))
sw_day(m1429=(25646.0, 25662.0, 25646.0, 25660.0))
step("14:25")
waits = decision(SW) is None
step("14:30")
check("the 14:25-14:30 candle is the last that can buy", waits and sw().get("status") == "OPEN" and sw()["ax"]["em"] == 869)
sw_day(m1430=(25646.0, 25662.0, 25646.0, 25660.0))
step("14:35")
check("a day without one ends with the reason", pos() == [] and decision(SW) == "no break of 25,610.00-25,650.00 by 14:30", decision(SW))
at_pnt, keep_step = [], BB.native_step


async def slow(*a, **k):
    at_pnt.append(sw().get("status"))
    raise RuntimeError("Angel's candle queue")


sw_day(**OUT_UP)
BB.native_step = slow
step("09:35")
BB.native_step = keep_step
check("these books come first in a pass: bought before PNT-01's step, which can wait on Angel for half a minute", at_pnt == ["OPEN"], at_pnt)
rows = {r["book"]: r for r in run(BB.summary())["books"]}
check("it starts on its own day, 1 lot on Rs 50,000", rows[SW]["started_at"] is not None and rows[SW]["lots"] == 1 and rows[SW]["group"] == "M"
      and any(d["_id"] == "wave|sw1" and d["books"] == 1 for d in BB.meta_coll.docs))
sw_day(25600.0, **OUT_UP)
step("09:20")
check("from 09:20 the facts of the other tables are still asked for", (AXD, "NIFTY") in BB._FACTS and BB._AXF["closes"] is not None)
BB.TEN._stored = STORED

section("NIFTY'S MINUTES FROM THE APP'S OWN PRICE STREAM")

import app.services.angel_stream as AS  # noqa: E402

NONE_YET = AS.stream
TODAY_1M = (NIFTY_TOK, "1", AXD)


def streaming(joined="09:05", upto=None, silent=0.0, **marks):
    """The stream as it would stand now, fed four ticks a minute with the candles of `marks`."""
    now = CLOCK["t"]
    s_, st = AS.Stream(), AS.TokenState("NIFTY", NIFTY_TOK)
    s_.states["NIFTY"], s_.connected, s_._down_since, AS.stream = st, True, None, s_
    keep = dict(ANGEL.rows.get((NIFTY_TOK, "1"), {}))
    minutes(**marks)
    rows, ANGEL.rows[(NIFTY_TOK, "1")] = ANGEL.rows[(NIFTY_TOK, "1")][AXD], keep
    dh, dl = 0.0, 1e9
    for r in rows:
        t0 = int(datetime.fromisoformat(r[0]).timestamp())
        for s0, x in zip((0, 20, 40, 59), (r[1], r[2], r[3], r[4])):
            t = t0 + s0
            dh, dl = max(dh, x), min(dl, x)
            if epoch(joined, AXD) <= t <= now.timestamp() - silent and (upto is None or t < epoch(upto, AXD)):
                st.on_tick({"exch_ms": t * 1000, "ltp": x, "open": rows[0][1], "high": dh, "low": dl, "prev_close": 25600.0, "cum_vol": 0})
    st.last_tick = now.timestamp() - silent
    return s_


def feed(hhmm, sec=6, **how):
    at(hhmm, AXD, sec)
    streaming(**{**FLAT, **UP, **how})
    ANGEL.asked.clear()
    run(BB.tick())


rb_day(**{**FLAT})
ANGEL.rows[(NIFTY_TOK, "1")].pop(AXD)                          # Angel has nothing for today: only the stream has seen the break
feed("11:56")
check("the break is bought from the stream's minutes, six seconds after the minute ended, without a candle request",
      rb_open() == six and TODAY_1M not in ANGEL.asked, (rb_open(), ANGEL.asked))
check("the same levels as from Angel's candles", {k: (rb(k)["ax"]["px"], rb(k)["ax"]["stop"], rb(k)["ax"]["tgt"], rb(k)["ax"]["hold"])
                                                 for k in six} == LEVELS)
feed("12:06", **RUN)
feed("12:07", **RUN, m1206=(25690.0, 25692.0, 25652.5, 25660.0))
check("and sold from them", rb_open() == ["1045-1150", "1100-1145"], rb_open())
rb_day(**UP)
feed("11:56", silent=20.0)
check("the stream's last price is 20 seconds old: Angel is asked, and the trades are the same", rb_open() == six and TODAY_1M in ANGEL.asked)
rb_day(**UP)
feed("11:56", joined="11:20")
got = BB._N1["bars"]
check("after a restart at 11:20 the morning comes from Angel, once", rb_open() == six and min(got) == 555 and max(got) == 715
      and ANGEL.asked.count(TODAY_1M) == 1)
feed("11:58", joined="11:20")
check("and the minutes after it from the stream", max(BB._N1["bars"]) == 717 and TODAY_1M not in ANGEL.asked)
rb_day(**UP)
ANGEL.fail_candles = True
at("11:56", AXD, 6)
s_ = streaming(**FLAT, **UP)
s_.outages.append((epoch("11:30", AXD, 40), epoch("11:32", AXD, 5)))
run(BB.tick())
check("a hole the stream was down for is never jumped: without Angel the desk waits there", max(BB._N1["bars"], default=0) == 688
      and rb_open() == [], max(BB._N1["bars"], default=0))
ANGEL.fail_candles = False
for t in ("11:57", "11:59"):
    at(t, AXD, 6)
    s_ = streaming(**FLAT, **UP)
    s_.outages.append((epoch("11:30", AXD, 40), epoch("11:32", AXD, 5)))
    run(BB.tick())
    if t == "11:57":
        early = rb_open()
check("Angel answers a minute later: the hole is filled and the break taken by the three that need no other fact; the three that "
      "wait for the earlier closes follow two minutes later", early == ["1005-1125", "1010-1125", "1030-1130"] and rb_open() == six
      and max(BB._N1["bars"]) == 718, (early, rb_open()))
AS.stream = types.SimpleNamespace(states=None, connected=True)
rb_day(**UP)
step("11:56")
check("a broken stream never stops the desk: Angel's candles serve", rb_open() == six)
AS.stream = NONE_YET
rb_day(hhmm="09:20", **UP)
step("09:20")
check("the earlier sessions' closes are asked for from 09:20, not only when the first range ends", BB._AXF["closes"] is not None
      and (NIFTY_TOK, "15", "2026-11-03") in ANGEL.asked and (AXD, "NIFTY") in BB._FACTS, ANGEL.asked)


section("THE VIDEOS: 12 STRATEGIES OF TEN YOUTUBE VIDEOS, ON CLOSED 1-MINUTE CANDLES")

YTD, YTM, YTX = "2026-12-18", "2026-12-21", "2026-12-22"        # a Friday; the Monday before an expiry; the expiry day
OI: dict[str, list] = {}                                        # token -> [(from this time, open interest), ...]


def series(day, base, marks=None):
    """1-minute candles 09:15-15:29: flat at `base`, then the marks {"10:03": (open, high, low, close)}; a close holds on."""
    y, mo, d = map(int, day.split("-"))
    rows, px = [], base
    for i in range(375):
        ts = datetime(y, mo, d, 9, 15) + timedelta(minutes=i)
        o, h, l, c = (marks or {}).get(ts.strftime("%H:%M"), (px,) * 4)
        px = c
        rows.append([ts.strftime("%Y-%m-%dT%H:%M:00+05:30"), o, h, l, c, 0])
    return rows


def spot1(base, marks=None, day=YTD):
    ANGEL.rows.setdefault((NIFTY_TOK, "1"), {})[day] = series(day, base, marks)


def opt1(k, cp, base, marks=None, day=YTD, exp="2026-12-22", oi=None):
    tok = token_of(LE.angel_symbol("NIFTY", exp, k, cp))
    ANGEL.rows.setdefault((tok, "1"), {})[day] = series(day, base, marks)
    OI[tok] = oi or OI.get(tok) or [("09:15", 0)]


def yt_day(day=YTD, hhmm="09:15"):
    fresh(day=day, hhmm=hhmm, sec=6)
    OI.clear()


def yt_at(hhmm, day=None, sec=6):
    """One pass; every quote is the close of its last closed minute, 0.50 between the last price and the bid or the offer."""
    day = day or CLOCK["t"].date().isoformat()
    at(hhmm, day, sec)
    for (tok, res), days in ANGEL.rows.items():
        done = [r for r in days.get(day, []) if r[0][11:16] < hhmm] if res == "1" and tok != BANK_TOK else []
        if done:
            px = done[-1][4]
            ANGEL.quotes[tok] = {"ltp": px, "open": days[day][0][1], "bid": px - 0.5, "ask": px + 0.5,
                                 "oi": ([v for t, v in OI.get(tok, []) if t <= hhmm] or [0])[-1],
                                 "high": max(r[2] for r in done), "low": min(r[3] for r in done)}
    run(BB.tick())


def yt_run(frm, to, day=None):
    a, b = (int(x[:2]) * 60 + int(x[3:]) for x in (frm, to))
    for m in range(a, b + 1):
        yt_at(f"{m // 60:02d}:{m % 60:02d}", day)


def tr(book):
    """(option, bought at, status, why sold, sold at) of a book's trades, in order."""
    return [(p["contract"]["tradingsymbol"][12:], p["entry_price"], p["status"], p["exit_reason"], p["exit_price"])
            for p in sorted(pos(book), key=lambda p: p["opened_at"])]


def restart():
    BB._decided.clear()
    BB._FACTS.clear()
    BB._FACTS_TRY.clear()
    BB._AXF.update(day=None, closes=None, closes_try=None, vix={}, vix_try={}, started=None, known=None)
    BB._N1.update(day=None, bars={}, tried=None)
    BB._YT.clear()
    BB._YT.update(day=None)


check("12 books of ten videos, each with its rule; only video 109 may hold overnight", len(BB.YT_BOOKS) == 12
      and [b.id for b in BB.YT_BOOKS if BB._intraday(b, b.spec, None) is False] == ["yt109-btst"]
      and [b.id for b in BB.YT_BOOKS if BB.YT.RULES[b.id] is None] == ["yt19-3pm"])

# 46: the 10:00-10:15 candle is 25,610-25,640
TEN = {"10:03": (25625, 25640, 25625, 25630), "10:08": (25630, 25630, 25610, 25625), "10:20": (25630, 25645, 25628, 25642),
       "10:40": (25620, 25622, 25604, 25606), "11:00": (25560, 25562, 25540, 25548)}


def ten_am():
    yt_day()
    spot1(25625.0, TEN)
    opt1(25650, "CE", 110.0, {"10:20": (111, 121, 111, 120), "10:40": (99, 99, 97, 98)})
    opt1(25600, "PE", 90.0, {"10:40": (95, 101, 95, 100), "11:00": (125, 131, 125, 130)})


ten_am()
yt_at("10:15")
yt_at("10:20", sec=50)
check("46: NIFTY above the 10:00-10:15 candle inside the 10:20 minute: nothing before that minute has closed", tr("yt46-10am") == [])
yt_at("10:21")
check("46: closed: the at-the-money call at the offer, 1 lot", tr("yt46-10am") == [("25650CE", 120.5, "OPEN", None, None)]
      and pos("yt46-10am")[0]["qty"] == 65 and pos("yt46-10am")[0]["leg"] == "BUY", tr("yt46-10am"))
restart()
yt_at("10:22")
check("46: a restart buys nothing twice", len(pos("yt46-10am")) == 1)
yt_at("10:40", sec=50)
check("46: 25,604 is under its stop (5 points below the candle), but the minute is not over", tr("yt46-10am")[0][2] == "OPEN")
yt_at("10:41")
check("46: out at the bid, and the reverse trade bought in the same pass", tr("yt46-10am") == [
    ("25650CE", 120.5, "CLOSED", "index_stop", 97.5), ("25600PE", 100.5, "OPEN", None, None)], tr("yt46-10am"))
yt_at("10:59")
yt_at("11:01")
check("46: the reverse trade's target is 1.5 times its risk (25,545)", tr("yt46-10am")[1] == ("25600PE", 100.5, "CLOSED", "index_target", 129.5),
      tr("yt46-10am")[1])
check("46: net after Angel's charges", pos("yt46-10am")[0]["realized_pnl"] == net(120.5, 97.5))
yt_run("11:02", "11:20")
check("46: two trades a day at most", len(pos("yt46-10am")) == 2)

ten_am()
yt_at("10:15")
yt_at("10:30")
check("46: a break seen 9 minutes late is not taken, and says so", tr("yt46-10am") == []
      and decision("yt46-10am") == "missed: the 10:20 signal was seen 9 minutes late", decision("yt46-10am"))

ten_am()
yt_at("10:21")
ANGEL.fail_candles = True
ANGEL.quotes[NIFTY_TOK]["ltp"] = 25603.0
at("10:23", sec=6)
run(BB.tick())
early = tr("yt46-10am")[0][2]
at("10:24", sec=6)
run(BB.tick())
check("46: NIFTY's candles stop coming: its live price stands in after two minutes, and the stop still works", early == "OPEN"
      and tr("yt46-10am")[0][2:4] == ("CLOSED", "index_stop"), (early, tr("yt46-10am")))
ten_am()
yt_at("10:21")
ANGEL.fail_candles = True
ANGEL.quotes.pop(NIFTY_TOK)
at("12:22", sec=6)
run(BB.tick())
early = tr("yt46-10am")[0][2]
at("12:23", sec=6)
run(BB.tick())
check("46: neither candles nor NIFTY's price: the clock still ends it two hours after its entry", early == "OPEN"
      and tr("yt46-10am")[0][3] == "time_exit", (early, tr("yt46-10am")))

section("THE VIDEOS: THE 9:16 MANTRA (111, 16) AND ITS REVERSAL")


def mantra():
    """9:17 is the first red minute: the Rs 39 call (its candle 38-42) and the Rs 44 put (41-45)."""
    yt_day()
    spot1(25625.0, {"09:17": (25625, 25626, 25615, 25618)})
    opt1(26000, "CE", 40.0, {"09:17": (40, 42, 38, 39), "09:20": (41, 43, 40.5, 42.5), "09:24": (46, 51, 45, 50.5)})
    opt1(25950, "CE", 55.0)
    opt1(25250, "PE", 42.0, {"09:17": (42, 45, 41, 44), "09:22": (44, 45.5, 43.5, 44), "09:26": (43, 43, 40, 40.5),
                             "09:30": (42, 44, 41.5, 43.8), "09:31": (43.9, 44.6, 43.5, 44.5)})
    opt1(25300, "PE", 52.0)


mantra()
yt_run("09:16", "09:20")
check("111, 16: nothing until an option trades above its own high of the red minute", tr("yt111-mantra") == tr("yt16-mantra") == []
      and next(d for d in BB.meta_coll.docs if d["_id"] == f"yt|{YTD}").get("picks") == {"r": 2, "C": 26000, "P": 25250})
yt_at("09:21")
check("111, 16: the resting buy-stop at 42 filled there (0.12 worse), not at the market", tr("yt111-mantra") == tr("yt16-mantra")
      == [("26000CE", 42.12, "OPEN", None, None)] and pos("yt16-mantra")[0]["fill"] == "level", tr("yt16-mantra"))
restart()
yt_run("09:22", "09:24")
check("111, 16: the put too, on its own level, after a restart in between", [x[:3] for x in tr("yt111-mantra")] == [
    ("26000CE", 42.12, "OPEN"), ("25250PE", 45.12, "OPEN")], tr("yt111-mantra"))
yt_at("09:25")
check("111, 16: the call out at its target, 1:2 on its own candle (50)", tr("yt111-mantra")[0] == tr("yt16-mantra")[0]
      == ("26000CE", 42.12, "CLOSED", "option_target", 50.0), tr("yt111-mantra")[0])
yt_run("09:26", "09:27")
check("111, 16: the put out at its stop (41, 0.12 worse)", tr("yt111-mantra")[1] == tr("yt16-mantra")[1]
      == ("25250PE", 45.12, "CLOSED", "option_stop", 40.88), tr("yt111-mantra")[1])
yt_run("09:28", "09:31")
check("the reversal: the call broke out, the put lost its low and closed green above its middle: a buy-stop at 44, not yet hit",
      tr("yt111-reversal") == [])
yt_at("09:32")
check("the reversal: bought at 44.12", tr("yt111-reversal") == [("25250PE", 44.12, "OPEN", None, None)], tr("yt111-reversal"))
yt_run("09:33", "09:46")
check("the reversal: 15 minutes at most, then the bid", tr("yt111-reversal") == [("25250PE", 44.12, "CLOSED", "time_exit", 44.0)],
      tr("yt111-reversal"))
check("111, 16: one call and one put a day", len(pos("yt111-mantra")) == len(pos("yt16-mantra")) == 2)

yt_day(YTM)
spot1(25625.0, {"09:17": (25625, 25626, 25615, 25618)}, YTM)
for k, px in ((25600, 70.0), (25650, 52.0), (25700, 38.0)):
    opt1(k, "CE", px, day=YTM)
yt_run("09:16", "09:18")
check("111, 16: the day before an expiry: the strike nearest the money that costs Rs 60 or less, not the Rs 40 one",
      (next((d for d in BB.meta_coll.docs if d["_id"] == f"yt|{YTM}"), {}).get("picks") or {}).get("C") == 25650)

section("THE VIDEOS: THE FIRST MINUTES (25, 127, 106)")


def first_minute(trend="down"):
    """9:15 opened at 25,640, went to 25,650 and closed at 25,625."""
    yt_day()
    spot1(25640.0, {"09:15": (25640, 25650, 25620, 25625)})
    opt1(25650, "PE", 110.0, {"09:15": (110, 118, 105, 115), "09:16": (116, 119, 114, 118), "09:20": (125, 130, 124, 129),
                              "09:24": (130, 136, 129, 135.5)})
    if trend:                                           # NIFTY's 30-minute candles: two falling (or rising) swing highs and lows
        up, d, i = -1 if trend == "down" else 1, date.fromisoformat(YTD), 0
        days = []
        from app.services import market_calendar
        for _ in range(6):
            d = market_calendar.previous_trading_day(d)
            days.append(d.isoformat())
        for day in reversed(days):
            rows = []
            for j in range(12):
                px = 26000 + up * 5 * i + 10 * (12 - abs(i % 24 - 12))
                rows.append([f"{day}T{(555 + 30 * j) // 60:02d}:{(555 + 30 * j) % 60:02d}:00+05:30", px, px + 1, px - 1, px, 0])
                i += 1
            ANGEL.rows.setdefault((NIFTY_TOK, "30"), {})[day] = rows


first_minute()
yt_at("09:15")
yt_at("09:16")
check("127: up, then back under the open: the at-the-money put at 9:16, at the offer", tr("yt127-915")
      == [("25650PE", 115.5, "OPEN", None, None)], tr("yt127-915"))
check("106: the 30-minute chart falls and the first minute closed under the average: the put as well", tr("yt106-vwap")
      == [("25650PE", 115.5, "OPEN", None, None)], tr("yt106-vwap"))
yt_at("09:17")
check("25: a red first candle: the put above its own first high (118)", tr("yt25-first") == [("25650PE", 118.12, "OPEN", None, None)],
      tr("yt25-first"))
yt_run("09:18", "09:21")
check("25: +10% (129.80)", tr("yt25-first") == [("25650PE", 118.12, "CLOSED", "option_target", 129.8)], tr("yt25-first"))
check("106: sold after five minutes, at the bid", tr("yt106-vwap") == [("25650PE", 115.5, "CLOSED", "time_exit", 128.5)], tr("yt106-vwap"))
yt_run("09:22", "09:25")
check("127: 20 points on the option (135)", tr("yt127-915") == [("25650PE", 115.5, "CLOSED", "option_target", 135.0)], tr("yt127-915"))
first_minute("up")
yt_run("09:15", "09:17")
check("106: no trade while the 30-minute chart is not falling, and it says so", tr("yt106-vwap") == []
      and "not in a downtrend" in (decision("yt106-vwap") or ""), decision("yt106-vwap"))
first_minute(None)
yt_run("09:15", "09:17")
check("106: the 30-minute candles not in: it waits, nothing decided", tr("yt106-vwap") == [] and decision("yt106-vwap") is None)
first_minute()
prev_candles("NIFTY", "2026-12-17", 25600.0, 25700.0, 25500.0, spike=60.0)       # yesterday's last 15 minutes: 25,600-25,660
yt_run("09:15", "09:17")
check("127: NIFTY opened inside yesterday's last 15-minute candle: no trade", tr("yt127-915") == []
      and "inside yesterday's last 15-minute candle" in (decision("yt127-915") or ""), decision("yt127-915"))
first_minute()
opt1(25650, "PE", 110.0, {"09:15": (110, 118, 105, 115), "09:16": (113, 114, 104, 104.5)})
yt_run("09:15", "09:18")
check("127: its first minute's low (105) is the stop, 0.12 worse", tr("yt127-915") == [("25650PE", 115.5, "CLOSED", "option_stop", 104.88)],
      tr("yt127-915"))
yt_run("09:19", "09:20")
check("25: 118 was not reached during 9:16: no trade", tr("yt25-first") == [] and "did not break" in (decision("yt25-first") or ""),
      decision("yt25-first"))

section("THE VIDEOS: 3 PM ON THE EXPIRY DAY (19)")


def three_pm(pe=6.0):
    yt_day(YTX, "15:00")
    spot1(25625.0, {"15:05": (25640, 25656, 25638, 25652)}, YTX)
    opt1(25650, "CE", 7.0, day=YTX)
    opt1(25650, "PE", pe, day=YTX)


three_pm()
yt_run("15:01", "15:05", YTX)
check("19: NIFTY has not stood on a strike yet", tr("yt19-3pm") == [])
yt_at("15:06")
check("19: it stood on 25,650: the call and the put, both at Rs 5-10", sorted(tr("yt19-3pm")) == [
    ("25650CE", 7.5, "OPEN", None, None), ("25650PE", 6.5, "OPEN", None, None)], tr("yt19-3pm"))
restart()
yt_run("15:07", "15:20", YTX)
check("19: held past 15:20 on its expiry day, bought once", len(pos("yt19-3pm", "OPEN")) == 2)
yt_at("15:21")
check("19: out after 15 minutes", {x[2:4] for x in tr("yt19-3pm")} == {("CLOSED", "time_exit")}, tr("yt19-3pm"))
three_pm(pe=14.0)
yt_run("15:01", "15:06", YTX)
check("19: a put at Rs 14 is not bought", [x[0] for x in tr("yt19-3pm")] == ["25650CE"], tr("yt19-3pm"))
yt_day()
spot1(25625.0, {"15:05": (25640, 25656, 25638, 25652)})
opt1(25650, "CE", 7.0)
yt_run("15:05", "15:06")
check("19: not on any other day", tr("yt19-3pm") == [] and "not an expiry day" in (decision("yt19-3pm") or ""), decision("yt19-3pm"))

section("THE VIDEOS: OPEN INTEREST AT THE ROUND STRIKES (151)")


def round_strikes(lean=2_000_000, start=1_800_000):
    """NIFTY falls from 25,650 to 25,610, near 25,600; then 25,685, near 25,700 where more calls are written."""
    yt_day()
    spot1(25625.0, {"09:40": (25625, 25650, 25625, 25625), "10:04": (25625, 25625, 25608, 25610), "10:30": (25650, 25685, 25650, 25684)})
    opt1(25600, "CE", 100.0, {"10:30": (120, 141, 120, 140)}, oi=[("09:15", 1_000_000), ("09:20", 1_100_000)])
    opt1(25600, "PE", 80.0, oi=[("09:15", start), ("09:20", lean)])
    opt1(25700, "CE", 60.0, oi=[("09:15", 3_000_000)])
    opt1(25700, "PE", 130.0, oi=[("09:15", 1_000_000)])


round_strikes()
yt_run("09:16", "10:04")
check("151: NIFTY is not at a round strike yet", tr("yt151-strikes") == tr("yt151-open") == [])
yt_at("10:05")
check("151: at 25,600 with twice the puts written: that strike's call; the opening side (more puts added) agrees",
      tr("yt151-strikes") == tr("yt151-open") == [("25600CE", 100.5, "OPEN", None, None)], (tr("yt151-strikes"), tr("yt151-open")))
restart()
yt_run("10:06", "10:30")
check("151: held; a restart keeps the open interest it needs", len(pos("yt151-strikes")) == len(pos("yt151-open")) == 1
      and pos("yt151-open")[0]["status"] == "OPEN", (tr("yt151-strikes"), decision("yt151-open")))
yt_at("10:31")
check("151: within 20 points of 25,700, where more calls are written: out", tr("yt151-strikes") == tr("yt151-open")
      == [("25600CE", 100.5, "CLOSED", "oi_target", 139.5)], tr("yt151-strikes"))
round_strikes(lean=1_100_000, start=1_100_000)
yt_run("09:16", "10:06")
check("151: as many puts as calls at the strike: no trade", tr("yt151-strikes") == [] and tr("yt151-open") == [])
check("151: the puts did not grow, the calls did: the opening side is down, no call that day", decision("yt151-open") is None)
round_strikes(lean=1_900_000, start=1_800_000)
yt_run("09:16", "09:22")
check("151: both sides grew alike: no opening side, and it says so", "neither side" in (decision("yt151-open") or ""), decision("yt151-open"))

section("THE VIDEOS: MARKED AT 9:20, BOUGHT AT +50%, SOLD THE NEXT MORNING (109)")


def btst(marks=None, day=YTD, exp="2026-12-22", tomorrow=None):
    yt_day(day)
    spot1(25625.0, day=day)
    for k, px in ((25900, 60.0), (25950, 52.0)):
        opt1(k, "CE", px, marks if k == 25900 else None, day, exp)
    for k, px in ((25350, 65.0), (25300, 55.0)):
        opt1(k, "PE", px, None, day, exp)
    nxt = "2026-12-21" if day == YTD else "2026-12-23"
    spot1(25700.0, day=nxt)
    opt1(25900, "CE", 95.0, tomorrow, nxt, exp)


UP = {"11:00": (88, 92, 87, 91)}
btst(UP)
yt_run("09:16", "09:21")
check("109: the call and the put nearest Rs 62.50 at 9:20", next(d for d in BB.meta_coll.docs if d["_id"] == f"yt|{YTD}").get("marks")
      == {"C": [25900, 60.0], "P": [25350, 65.0]}, next(d for d in BB.meta_coll.docs if d["_id"] == f"yt|{YTD}").get("marks"))
yt_at("10:59")
yt_at("11:01")
check("109: up 50% (90): bought at that level", tr("yt109-btst") == [("25900CE", 90.12, "OPEN", None, None)], tr("yt109-btst"))
for t in ("14:00", "15:14", "15:21", "15:29"):
    yt_at(t)
check("109: held past the close; the day's other videos hold nothing", len(pos("yt109-btst", "OPEN")) == 1
      and not [p for b in YT_IDS - {"yt109-btst"} for p in pos(b, "OPEN")])
restart()
yt_run("09:15", "09:24", YTM)
check("109: the next trading day before 9:25: still held", len(pos("yt109-btst", "OPEN")) == 1, tr("yt109-btst"))
yt_at("09:25")
check("109: sold at 9:25, at the bid", tr("yt109-btst") == [("25900CE", 90.12, "CLOSED", "next_morning", 94.5)]
      and pos("yt109-btst")[0]["closed_on"] == YTM, tr("yt109-btst"))
btst({"11:00": (88, 92, 87, 91), "12:00": (91, 91, 44, 46)})
yt_at("09:20")
calls = []
real_candles = ANGEL.candles


async def logged(exchange, token, resolution, frm, to, **k):
    if exchange == "NFO":
        calls.append((CLOCK["t"].strftime("%H:%M"), token))
    return await real_candles(exchange, token, resolution, frm, to, **k)


ANGEL.candles = logged
tok = token_of("NIFTY22DEC2625900CE")
for t in ("09:25", "09:30", "09:40", "10:00", "10:30", "10:59", "11:01"):
    yt_at(t)
    if t == "10:59":
        before = [c[0] for c in calls if c[1] == tok]
check("109: while the option's day high is under its level, its candles are not asked for; at the level they are", before == []
      and [c[0] for c in calls if c[1] == tok] == ["11:01"] and tr("yt109-btst") == [("25900CE", 90.12, "OPEN", None, None)],
      (before, [c[0] for c in calls if c[1] == tok], tr("yt109-btst")))
for t in ("11:10", "11:30", "11:59"):
    yt_at(t)
quiet_hold = [c[0] for c in calls if c[1] == tok]
yt_at("12:01")
check("109: held, its day low over its stop: not asked for; under it: asked, and out at 45 (0.12 worse)", quiet_hold == ["11:01"]
      and tr("yt109-btst") == [("25900CE", 90.12, "CLOSED", "option_stop", 44.88)], (quiet_hold, tr("yt109-btst")))
ANGEL.candles = real_candles
btst({**UP, "14:00": (50, 50, 44, 46)})
for t in ("09:20", "11:01", "14:01"):
    yt_at(t)
check("109: half its price gone the same day: the stop (45, 0.12 worse)", tr("yt109-btst") == [
    ("25900CE", 90.12, "CLOSED", "option_stop", 44.88)], tr("yt109-btst"))
btst(UP, tomorrow={"09:15": (40, 42, 38, 41)})
for t in ("09:20", "11:01"):
    yt_at(t)
yt_at("09:16", YTM)
check("109: the next morning opens under its stop: filled at that open", tr("yt109-btst") == [
    ("25900CE", 90.12, "CLOSED", "option_stop", 39.88)], tr("yt109-btst"))
btst(UP)
for t in ("09:20", "11:01"):
    yt_at(t)
ANGEL.fail_candles = True
yt_at("09:20", YTM)
held = len(pos("yt109-btst", "OPEN"))
yt_at("09:25")
check("109: no candles the next morning: sold at 9:25 all the same", held == 1 and tr("yt109-btst")[0][2:4] == ("CLOSED", "next_morning"),
      tr("yt109-btst"))
btst({"15:20": (88, 92, 87, 91)})
ANGEL.rows[(NIFTY_TOK, "1")][YTD] = ANGEL.rows[(NIFTY_TOK, "1")][YTD][:360]
yt_run("09:19", "09:21")
yt_run("15:10", "15:30")
check("109: NIFTY without candles after 15:14 (a closing auction): its option is still followed to 15:30", tr("yt109-btst") == [
    ("25900CE", 90.12, "OPEN", None, None)], (tr("yt109-btst"), decision("yt109-btst")))
btst(UP, YTX, "2026-12-29")
yt_run("09:19", "09:20")
yt_at("11:01")
check("109: on an expiry day next week's option", [p["contract"]["tradingsymbol"] for p in pos("yt109-btst")] == ["NIFTY29DEC2625900CE"],
      [p["contract"]["tradingsymbol"] for p in pos("yt109-btst")])
yt_day()
spot1(25625.0)
opt1(25900, "CE", 60.0)
yt_run("09:19", "09:21")
check("109: both options are needed at Rs 50-75: no put, no trade", "no call and put" in (decision("yt109-btst") or ""), decision("yt109-btst"))

section("THE VIDEOS: ZERO TO HERO (04)")


def zero_hero(**marks):
    """Above yesterday's high (25,700): a red 15-minute candle at 10:15, and 10:30's closes back over its open."""
    yt_day()
    spot1(25690.0, {"10:00": (25690, 25740, 25690, 25740), "10:15": (25740, 25740, 25725, 25725), "10:30": (25725, 25745, 25725, 25745),
                    "11:00": (25745, 25775, 25745, 25770), **{k[1:3] + ":" + k[3:]: v for k, v in marks.items()}})
    opt1(25750, "CE", 100.0, {"11:00": (110, 125, 110, 120), "13:00": (150, 150, 150, 150)})


zero_hero()
yt_at("10:44")
yt_at("10:45")
check("04: the counter candle taken back: the at-the-money call", tr("yt04-zerohero") == [("25750CE", 100.5, "OPEN", None, None)], tr("yt04-zerohero"))
yt_at("11:01")
p = one("yt04-zerohero")
check("04: 1:1 reached (25,772.70): half booked at the bid, the rest held; its open profit counts both halves", p["status"] == "OPEN"
      and p["part_price"] == 119.5 and BB.unrealised(p, {"ltp": 120, "bid": 119.5}) == round(19 * 65, 2)
      and BB.unrealised(p, {"ltp": 150, "bid": 149.5}) == round(34 * 65, 2), p.get("part_price"))
yt_at("13:01")
yt_at("15:14")
restart()
yt_at("15:15")
check("04: the rest at 15:15: its price is the average of the two halves", tr("yt04-zerohero") == [("25750CE", 100.5, "CLOSED", "time_exit", 134.5)]
      and one("yt04-zerohero")["realized_pnl"] == net(100.5, 134.5), tr("yt04-zerohero"))
zero_hero(m1200=(25760, 25760, 25710, 25712))
for t in ("10:45", "11:01", "12:01"):
    yt_at(t)
check("04: the stop after the half: the average again", tr("yt04-zerohero") == [("25750CE", 100.5, "CLOSED", "index_stop", 119.5)], tr("yt04-zerohero"))
zero_hero()
for t in ("10:45", "11:01"):
    yt_at(t)
ANGEL.fail_candles = True
at("15:17", sec=6)
run(BB.tick())
check("04: sold by the clock, no candles: the half still counts", tr("yt04-zerohero")[0][3:] == ("time_exit", 119.5), tr("yt04-zerohero"))

section("THE VIDEOS: MONEY, MISSING DATA, THE PAGE")

mantra()
BB.positions_coll.docs.append({"_id": "bb|yt16-mantra|old", "book": "yt16-mantra", "status": "CLOSED", "entry_price": 1.0, "qty": 65,
                               "realized_pnl": -47_500.0, "opened_on": "2026-12-16", "closed_on": "2026-12-16", "exit_reason": "time_exit",
                               "opened_at": CLOCK["t"], "contract": {"tradingsymbol": "NIFTY22DEC2625000CE"}})
yt_run("09:16", "09:21")
check("an account that cannot pay: skipped, and says so; the other book trades", len(pos("yt16-mantra")) == 1
      and "needs Rs 2,738" in (decision("yt16-mantra") or "") and len(pos("yt111-mantra")) == 1, decision("yt16-mantra"))
mantra()
yt_run("09:16", "09:21")
restart()
ANGEL.fail_candles = True
yt_run("09:25", "09:26")
V = BB._YT["V"]
check("a restart while Angel's candles fail: the live price stands in for the open trades, the 9:15 candle is unknown, and no book"
      " gives a reason yet", V.n == 11 and not np.isfinite(V.O[0]) and not any(BB.YT.quiet(b, V) for b in YT_IDS)
      and all(BB.YT.RULES[b.id](V) is not None for b in BB.YT_BOOKS if BB.YT.RULES[b.id]), (V.n, float(V.O[0])))
ANGEL.fail_candles = False
yt_at("09:27")
check("the candles are back: the call's target of 9:24 is booked at its price", tr("yt111-mantra")[0]
      == ("26000CE", 42.12, "CLOSED", "option_target", 50.0) and len(pos("yt111-mantra")) == 2, tr("yt111-mantra"))
mantra()
yt_run("09:16", "09:20")
ANGEL.fail_candles = True
yt_run("09:21", "09:22")
ANGEL.fail_candles = False
held = len(pos("yt111-mantra"))
yt_at("09:23")
check("two minutes without candles: the level still fills at its own price, seen 2 minutes late", held == 0
      and [x[:2] for x in tr("yt111-mantra")] == [("26000CE", 42.12), ("25250PE", 45.12)], tr("yt111-mantra"))
mantra()
yt_run("09:16", "09:20")
ANGEL.fail_candles = True
yt_run("09:21", "09:27")
ANGEL.fail_candles = False
yt_at("09:28")
check("seven minutes without them: too late, and it says so", tr("yt111-mantra") == [("25250PE", 45.12, "CLOSED", "option_stop", 40.88)] or (
    "seen" in (decision("yt111-mantra") or "") and tr("yt111-mantra") == []), (tr("yt111-mantra"), decision("yt111-mantra")))
first_minute("up")
spot1(25625.0)
yt_run("09:15", "09:32")
for t in ("11:16", "15:00", "15:01", "15:02", "15:29"):
    yt_at(t)
said = {b: decision(b) for b in YT_IDS}
check("a flat day: no trade in any of the 12, and each says why", not [p for b in YT_IDS for p in pos(b)]
      and all((x or "").startswith("no trade: ") for x in said.values()), {b: x for b, x in said.items() if not (x or "").startswith("no trade")})
rows = {r["book"]: r for r in run(BB.summary())["books"]}
check("the 12 start on their own day, Rs 50,000 each", rows["yt46-10am"]["started_at"].startswith("2026-12-18T03:45")
      and rows["yt46-10am"]["equity"] == 50_000 and rows["yt46-10am"]["group"] == "J", rows["yt46-10am"]["started_at"])
check("their positions carry what the page draws", all(r["tradingsymbol"] and r["name"].startswith("Video") for r in [BB._row(p) for p in (
    ten_am(), yt_at("10:21"), pos("yt46-10am"))[2]]))

section("NOTHING ELSE IS EVER TOUCHED")

check("no write to any desk it copies (premium, scalping, factory) or to the live desk", sum(c.writes for c in SOURCES) == 0,
      [(c.name, c.writes) for c in SOURCES if c.writes])
check("Angel: quotes and candles only - never an order, a cancel or an account call",
      all(a.forbidden == [] for a in ANGELS) and sum(a.calls["full_quote"] for a in ANGELS) > 0,
      [a.forbidden for a in ANGELS if a.forbidden])
src = Path(BB.__file__).read_text(encoding="utf-8")
check("the module cannot order: no order path or order call in it", not any(
    w in src for w in ("placeOrder", "cancelOrder", "_send(", "_cancel(", "ORDER_PATH", "_post(", "request_close", "close_all",
                       "set_strategy")))

section("TABLE L: THE FIRST 10 POINTS, 2 LOTS")

TEN = BB.TEN
TDAYS = ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16"]
_REAL_STORED = TEN._stored
CDL = {"b": {}}
TEN._stored = lambda now: {k: v for k, v in CDL["b"].items() if k[0] < now.date().isoformat()
                           or k[1] + 5 <= now.hour * 60 + now.minute}


def ten_day(today=None, hhmm="10:00", sec=6, calm=10.0):
    """Six calm sessions near 25,600 (each candle `calm` points high to low), then today's candles: {start minute: (o, h, l, c)}."""
    fresh(hhmm=hhmm, sec=sec)
    TEN._S.update(day=None, done=0)
    TEN._S.pop("started", None)
    flat = (25600.0, 25600.0 + calm / 2, 25600.0 - calm / 2, 25600.0)
    CDL["b"] = {(d, m): flat for d in TDAYS for m in range(555, 930, 5)}
    CDL["b"].update({(DAY, m): flat for m in range(555, 930, 5)})
    CDL["b"].update({(DAY, m): c for m, c in (today or {}).items()})


def ten_q(ts, ltp, bid=None, ask=None, high=None, low=None):
    quote(ts, ltp, bid, ask)
    ANGEL.quotes[token_of(ts)].update(high=high, low=low)


def ten_at(hhmm, sec=6):
    at(hhmm, DAY, sec)
    return run(TEN.step(BB))


def ten_open():
    return sorted(p["book"] for p in pos(status="OPEN"))


UP = (25600.0, 25641.0, 25599.0, 25640.0)                  # body 40 on calm candles of 10, closing at its high
CE = "NIFTY22DEC2625650CE"
ten_day({595: UP})
ten_q(CE, 150.0, 149.8, 150.2, 170.0, 120.0)
ten_at("10:00")
p = one("tp-big")
check("the big candle's close buys 2 lots (130) of the at-the-money call, nearest expiry, at the offer", p.get("qty") == 130
      and p.get("lots") == 2 and p["contract"]["tradingsymbol"] == CE and p["entry_price"] == 150.2 and p["exit_mode"] == "ten")
check("the original, V46 and V312 buy (above yesterday's high too); the Supertrend and the first candle do not",
      ten_open() == ["tp-big", "tp-big-v312", "tp-big-v46"], ten_open())
check("stops 40, 40 and 30 points under the buy", [one(b)["ten"]["stop"] for b in ("tp-big", "tp-big-v46", "tp-big-v312")] == [110.2, 110.2, 120.2])
before = len(BB.positions_coll.docs)
ten_at("10:00", 12)
check("one look later the same candle buys nothing more", len(BB.positions_coll.docs) == before)
TEN._S.update(day=None)
BB._decided.clear()
ten_at("10:00", 20)
check("nor after a restart", len(BB.positions_coll.docs) == before)
ten_q(CE, 158.0, 157.8, 158.2, 170.0, 120.0)
ten_at("10:03")
check("+8: nothing is sold; the day's old high does not count as +10", len(pos(status="OPEN")) == 3 and not one("tp-big").get("part"))
ten_q(CE, 159.0, 158.8, 159.2, 172.0, 120.0)
ten_at("10:04")
p = one("tp-big")
check("a new high of the day over +10: one lot sold at exactly +10, the other's stop at the high less 20 or the buy + 1.5",
      p["part"]["price"] == 160.2 and p["part"]["qty"] == 65 and p["ten"]["half"] and p["ten"]["stop"] == 152.0 and p["status"] == "OPEN", p["ten"])
check("the open P&L counts the lot already sold", abs(p["unrealized_pnl"] - ((160.2 - 150.2) * 65 + (158.8 - 150.2) * 65)) < 0.02, p["unrealized_pnl"])
run(BB.tick())
check("the desk's own 15-second pass leaves table L's trades to their rules", one("tp-big")["status"] == "OPEN"
      and one("tp-big")["ten"]["stop"] == 152.0 and abs(one("tp-big")["unrealized_pnl"] - p["unrealized_pnl"]) < 0.02)
ten_q(CE, 190.0, 189.5, 190.5, 190.0, 120.0)
ten_at("10:20")
check("the second lot's stop follows 20 (V46: 35) under the best price", one("tp-big")["ten"]["stop"] == 170.0 and one("tp-big-v46")["ten"]["stop"] == 155.0)
ten_q(CE, 168.0, 167.5, 168.5, 190.0, 120.0)
ten_at("10:21")
p = one("tp-big")
want = round(((160.2 - 150.2) + (167.5 - 150.2)) * 65 - LE._charges("BUY", 150.2, (160.2 + 167.5) / 2, 130)["fees"] - 23.6, 2)
check("through its stop: sold at the bid, both lots' money and three orders' charges in the net", p["status"] == "CLOSED"
      and p["exit_reason"] == "ten_floor" and p["exit_price"] == 167.5 and abs(p["realized_pnl"] - want) < 0.03, (p["realized_pnl"], want))
row = next(r for r in run(BB.positions("CLOSED")) if r["book"] == "tp-big")
check("the page is told of the first lot's sale", row["part_price"] == 160.2 and row["part_qty"] == 65 and row["lots"] == 2)
sm = run(BB.summary())
acc = next(b for b in sm["books"] if b["book"] == "tp-big")
check("the account: 2 lots a trade, one trade won, started on table L's own first look", acc["lots"] == 2 and acc["trades"] == 1 and acc["wins"] == 1
      and acc["started_at"] and acc["started_at"] != sm["desk"]["started_at"], acc["started_at"])

ten_day({595: UP, 605: (25640.0, 25701.0, 25639.0, 25700.0)})
ten_q(CE, 150.0, 149.8, 150.2, 170.0, 120.0)
ten_at("10:00")
ten_at("10:10")
check("a new signal while the book is in a trade is not taken", len(pos("tp-big")) == 1 and "still in its last trade" in (decision("tp-big") or ""))
ten_q(CE, 109.0, 108.5, 109.5, 170.0, 108.0)
ten_at("10:12")
check("the stop before +10 sells both lots", one("tp-big")["exit_reason"] == "premium_stop" and one("tp-big")["exit_price"] == 108.5
      and not one("tp-big").get("part") and abs(one("tp-big")["realized_pnl"] - net(150.2, 108.5, 130)) < 0.02)

ten_day({595: UP})
ten_q(CE, 150.0, 149.8, 150.2, 150.0, 149.0)
ten_at("10:00")
ten_q(CE, 150.0, 149.8, 150.2, 161.0, 109.0)
ten_at("10:01")
check("stop and +10 both touched between two looks: counted as the stop", one("tp-big")["exit_reason"] == "premium_stop"
      and one("tp-big")["exit_price"] == 110.2)

ten_day({595: UP})
ten_q(CE, 150.0, 149.8, 150.2, 170.0, 120.0)
ten_at("10:00")
ten_at("11:59")
still = ten_open()
ten_at("12:00")
check("no +10 in 120 minutes: sold (V46 waits)", len(still) == 3 and ten_open() == ["tp-big-v46"] and one("tp-big")["exit_reason"] == "time_exit")
ten_at("15:12")
still = ten_open()
ten_at("15:13")
check("everything is out by 15:13", still == ["tp-big-v46"] and ten_open() == [])

ten_day({595: UP}, hhmm="10:03", sec=0)
ten_q(CE, 150.0, 149.8, 150.2)
ten_at("10:03", 0)
check("a signal first seen three minutes late is not taken, and says so", pos("tp-big") == [] and (decision("tp-big") or "").startswith("missed"), decision("tp-big"))
ten_day({595: UP})
del CDL["b"][(DAY, 595)]
ten_q(CE, 150.0, 149.8, 150.2)
r0, calls = ten_at("10:00"), ANGEL.calls["candles"]
r1 = ten_at("10:00", 20)
check("the stream's candle is not there: waited for, then Angel's candles are asked, nothing guessed", r0 == [] and calls == 0
      and ANGEL.calls["candles"] >= 1 and BB.positions_coll.docs == [] and TEN._S["done"] == 0)
_t = lambda m: datetime(2026, 12, 17, m // 60, m % 60, tzinfo=IST)
ten_day({595: UP})
for m in (565, 570):
    del CDL["b"][(DAY, m)]
ten_q(CE, 150.0, 149.8, 150.2)
ten_at("10:00")
check("two earlier candles missing (the stream was cut off): bought at once, without a request", len(ten_open()) == 3 and ANGEL.calls["candles"] == 0)
ten_day({595: UP})
for m in (560, 565, 570):
    del CDL["b"][(DAY, m)]
ten_q(CE, 150.0, 149.8, 150.2)
ten_at("10:00")
r0, calls = ten_open(), ANGEL.calls["candles"]
_flat = (25600.0, 25605.0, 25595.0, 25600.0)
BB._N5.update(at=(DAY, 599), series={"t": [_t(560)], **{k: [v] for k, v in zip("ohlc", _flat)}})
ten_at("10:00", 8)
check("three missing: waited for; filled from the candles the desk's other books have read, still without a request", r0 == [] and calls == 0
      and len(ten_open()) == 3 and ANGEL.calls["candles"] == 0)
ten_day({595: UP})
del CDL["b"][(DAY, 595)]
ten_q(CE, 150.0, 149.8, 150.2)
BB._N1.update(day=DAY, bars={595: (25600.0, 25610.0, 25599.0, 25608.0), 596: (25608.0, 25620.0, 25607.0, 25618.0), 597: (25618.0, 25630.0, 25617.0, 25629.0),
                             598: (25629.0, 25636.0, 25628.0, 25635.0), 599: (25635.0, 25641.0, 25634.0, 25640.0)})
ten_at("10:00")
check("the closed candle made of the desk's own closed minutes", len(ten_open()) == 3 and ANGEL.calls["candles"] == 0
      and one("tp-big")["index_at_entry"] == 25640.0)
ten_day({595: UP})
del CDL["b"][(DAY, 595)]
ten_q(CE, 150.0, 149.8, 150.2)
BB._N1.update(day=DAY, bars={m: (25600.0, 25641.0, 25599.0, 25640.0) for m in (595, 596, 598, 599)})
ten_at("10:00")
check("a closed candle with a minute missing is not made up", ten_open() == [] and TEN._S["done"] == 0)
note = ten_at("10:02", 5)
check("still missing after two minutes: given up with a note", note and note[0].startswith("Missed") and TEN._S["done"] == 600, note)

ten_day({595: UP})
ten_at("10:00")
r0 = ten_open()
ten_q(CE, 150.0, 149.8, 150.2)
ten_at("10:00", 40)
check("no price yet: bought on the look that has one", r0 == [] and len(ten_open()) == 3)
ten_day({595: UP})
ten_q(CE, 400.0, 399.0, 401.0)
ten_at("10:00")
check("2 lots that cost more than Rs 50,000 are not bought", pos() == [] and "needs Rs 52,130" in (decision("tp-big") or ""), decision("tp-big"))
ten_day({595: UP})
ten_q(CE, 150.0, 149.8, 150.2, 170.0, 120.0)
ten_at("10:00")
ANGEL.fail_quotes = True
ten_at("10:02")
check("Angel refuses the quotes: the trades stay, looked at again", len(ten_open()) == 3)

ten_day({555: (25600.0, 25651.0, 25599.0, 25650.0)}, hhmm="09:20")
ten_q(CE, 150.0, 149.8, 150.2, 152.0, 140.0)
ten_at("09:20")
p = one("tp-first-v287")
check("the 9:15 candle (0.2% of NIFTY) buys Strong first candle V287 at 09:20", p.get("entry_price") == 150.2 and p["ten"]["second"] == 25)
ten_q(CE, 162.0, 161.8, 162.2, 162.0, 140.0)
ten_at("09:25")
mid = dict(one("tp-first-v287")["ten"])
ten_q(CE, 176.0, 175.8, 176.2, 176.0, 140.0)
ten_at("09:30")
p = one("tp-first-v287")
check("its second lot does not trail: stop at the buy + 1.5, sold at +25", mid["stop"] == 151.7 and p["exit_reason"] == "ten_second" and p["exit_price"] == 175.2)

seq = [("d", 555 + 15 * i, 100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i) for i in range(20)] + [("e", 555, 90.0, 91.0, 70.0, 71.0)]
st = TEN.supertrend(seq, 14, 3.0)
check("the Supertrend turns on the fall", st[-2:] == [1, -1], st[-2:])
five = [("a", 555 + 5 * i, 100.0, 101.0, 99.0, 100.0 + (i % 3)) for i in range(6)]
check("three 5-minute candles make a 15-minute one", TEN.fifteen(five) == [("a", 555, 100.0, 101.0, 99.0, 102.0), ("a", 570, 100.0, 101.0, 99.0, 102.0)])

from app.services import intraday_store  # noqa: E402

TEN._stored = _REAL_STORED
at("10:00", DAY, 6)
_keep, e0 = intraday_store.store5.get("NIFTY"), int(datetime(2026, 12, 17, 9, 15, tzinfo=IST).timestamp())
_bars = intraday_store.store5._data["NIFTY"] if hasattr(intraday_store.store5, "_data") else _keep
for i in range(10):
    for f, x in zip(("t", "o", "h", "l", "c", "v", "src"), (e0 + 300 * i, 1.0, 3.0, 0.5, 2.0, 0, 1)):
        getattr(_bars, f).append(x)
got = TEN._stored(CLOCK["t"])
check("the stream's store is read by day and minute, closed candles only", sorted(got) == [(DAY, 555 + 5 * i) for i in range(9)]
      and got[(DAY, 555)] == (1.0, 3.0, 0.5, 2.0), sorted(got)[-1:])
import inspect  # noqa: E402

check("the desk's loop starts table L's own loop", "TEN.loop(sys.modules[__name__])" in inspect.getsource(BB.loop) and "best_bt_ten" in TEN.__name__)

section("THE PAGE AND THE API")

fresh()
vix(12.5)
index("NIFTY", 25640.0, 25610.0)
index("BANKNIFTY", 64130.0, 64000.0)
paper("IOA-01", "NIFTY_OPT", "NIFTY 22DEC26 25650 CE", 1, 120.0, 60.0, epoch("09:59"))
paper("IT-01", "BANKNIFTY", "BANKNIFTY", 1, 64120.0, 63900.0, epoch("09:59"))
quote("NIFTY22DEC2625650CE", 121.0)
quote("NIFTY22DEC2625550CE", 180.0)
quote("BANKNIFTY29DEC2664100CE", 600.0, 598.0, 602.0)
run(BB.tick())
sm = run(BB.summary())
check("the open positions, a Bank Nifty lot of 30 among them", len(sm["open_positions"]) == 5
      and {p["qty"] for p in sm["open_positions"]} == {65, 30}, [(p["book"], p["qty"]) for p in sm["open_positions"]])
check("today's decisions are listed", {d["book"] for d in sm["decisions"]} >= {"ioa01-niftyopt", "ioa01-v10", "it01-banknifty"})
check("the page says paper only and its last pass", sm["desk"]["paper_only"] is True and sm["desk"]["last_tick"]
      and sm["desk"]["books"] == len(ids))
check("the day's facts for both indexes", {f["under"] for f in sm["facts"]} == {"NIFTY", "BANKNIFTY"}, sm["facts"])
rows = run(BB.positions("OPEN"))
check("the rows carry what the page draws", all(r["tradingsymbol"] and r["opened_at"] and r["name"] for r in rows))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.routes import best_bt as routes  # noqa: E402
from app.services.module_registry import resolve  # noqa: E402

api = FastAPI()
api.include_router(routes.router)
api.dependency_overrides[get_current_user] = lambda: {"id": "t"}
client = TestClient(api)
r = client.get("/api/best-bt/summary")
check("GET /summary answers", r.status_code == 200 and len(r.json()["books"]) == len(ids))
check("GET /positions filters by book", client.get("/api/best-bt/positions?book=ioa01-niftyopt").status_code == 200
      and client.get("/api/best-bt/positions?book=at203-v20").status_code == 404)
methods = {m for r in routes.router.routes for m in getattr(r, "methods", set())}
check("the API is read only", methods <= {"GET", "HEAD"}, methods)
check("not the live module's API: Main Control's live switch does not reach it", resolve("/api/best-bt/summary")
      != "option_live", resolve("/api/best-bt/summary"))

section("THE PAGE'S BACKTEST DATA IS FOR THESE BOOKS")

data = ROOT / "frontend" / "lib" / "bestBtData.ts"
if not (ROOT / "frontend").exists():
    print("  SKIP  no frontend here (the box's backend container): checked where the repo is whole")
elif data.exists():
    txt = data.read_text(encoding="utf-8")
    fe = re.findall(r'"id":\s*"([^"]+)"', txt)
    check("every book on the page is a book of the desk, and every book of the desk is on the page",
          sorted(fe) == sorted(ids), sorted(set(fe) ^ set(ids)))
else:
    check("frontend/lib/bestBtData.ts exists", False, str(data))

print()
if FAILURES:
    print("FAILED:", len(FAILURES))
    for f in FAILURES:
        print("  -", f)
    sys.exit(1)
print("ALL PASSED")
