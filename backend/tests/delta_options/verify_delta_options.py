"""13 Dec 2026, the owner: "Delta Exchange Live Trading: create one more sub module, Delta Options Trading ... two desks,
gold and crypto ... the same account as the main desk ... these strategies ... 1 lot, add or decrease the lots ...
leverage 10x ... and add strategies to it from Premium Strategies".

delta_options_live copies the picked Delta-options paper books (premium_trades, qty > 0) into REAL option orders, leg by
leg, on the Main Desk's Delta account. This pins, on a fake exchange and an in-memory database (no network, no Mongo):

 1. both desks start OFF; nothing is sent while off; status reads; going live needs the words REAL MONEY and keys
 2. ON: an open paper strangle is copied at 1 lot: leverage set to 10x on each contract first, one IOC limit order a leg
 3. the lots: raising needs the words, lowering never; a copy keeps the lots it opened with; lots scale every leg
 4. a calendar (bought + sold leg): the leg that buys goes first
 5. a partial fill: the rest goes next pass; never more than the paper's size
 6. the account not matching the copies on a contract: nothing sent on it, the page says so, the desk stays ON
 7. a paper leg stopped: only that leg is bought back; the paper trade closed: everything out, the copy's P&L booked
 8. settlement: a leg held past its contract's settlement is booked at its settlement value, with NO order
 9. too near settlement: no leg is opened
10. Main Control OFF / the desk OFF / a strategy OFF: no new copy, no new contracts; open copies still closed with their
    paper
11. the paper desk silent: no new copy (stale); every copy closed (dead)
12. leverage not confirmed: no opening order
13. a refused order: waits RETRY_S; errors counted; the desk stays ON (never switched off by code)
14. an order whose answer was lost: found by its client id, its fill booked once; a paper trade briefly missing:
    nothing sent until MISSING_GRACE_S
15. Close now: needs the words; closes every leg; the copy is never copied again
16. add / remove from the Premium Strategies page: markets, words, accounts, open copies
17. the page's payload: per strategy, the paper record, 1-lot capital, results by day

Run:  python backend/tests/delta_options/verify_delta_options.py
"""

import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ["MONGO_URL"] = "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"   # never the real one

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gold_desk"))
from _harness import Coll, check, finish, section  # noqa: E402

from app.services import delta_rest as DR  # noqa: E402
from app.services import delta_options_live as O  # noqa: E402
from app.services.delta_rest import DeltaError  # noqa: E402


# ── the clock, the database ──────────────────────────────────────────────────────────────────────────────────────────

T0 = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc).timestamp()      # Mon 14 Dec 2026 11:30 IST
CLOCK = {"t": T0}
O._now = lambda: CLOCK["t"]


def tick(s: float) -> None:
    CLOCK["t"] += s


class C(Coll):
    async def replace_one(self, q, doc, upsert=False):
        for i, d in enumerate(self.docs):
            if d.get("_id") == q.get("_id"):
                self.docs[i] = dict(doc)
                self.writes += 1
                return
        if upsert:
            self.docs.append(dict(doc))
            self.writes += 1


class DB:
    def __init__(self):
        for n in ("premium_trades", "premium_books", "premium_accounts", O.STATE, O.TRADES):
            setattr(self, n, C(n))


DBH = {"db": DB()}
O._db = lambda: DBH["db"]
GATE = {"on": True}


async def _gate():
    return GATE["on"]


O._gate_on = _gate
KEYS = {"on": True}
DR.configured = lambda *a, **k: KEYS["on"]


# ── the fake exchange ────────────────────────────────────────────────────────────────────────────────────────────────

def sym(typ, und, k, day):          # day: 14 = Mon 14 Dec 2026
    return f"{typ}-{und}-{k}-{day:02d}1226"


class Fake:
    def __init__(self):
        self.products: dict[str, dict] = {}
        self.tickers: dict[str, dict] = {}
        self.pos: dict[int, int] = {}
        self.lev: dict[int, float] = {}
        self.lev_sticky: set[int] = set()            # products whose leverage never changes (12)
        self.orders: list[dict] = []
        self.by_cid: dict[str, dict] = {}
        self.fill_cap: dict[str, int] = {}           # symbol -> most contracts one order fills
        self.refuse: dict[str, str] = {}             # symbol -> refusal message (the next order)
        self.lose: set[str] = set()                  # symbol -> the next order is carried out, its answer lost
        self.next_id = 100
        self.calls: list[str] = []
        for und, spot in (("BTC", 90000.0), ("XAUT", 4300.0)):
            self.tickers[O.SPOT_SYMBOL[und]] = {"mark_price": spot, "spot_price": spot, "quotes": {}}

    def add(self, s, bid, ask, status="operational"):
        pid = self.products.get(s, {}).get("id") or (1000 + len(self.products))
        p = O.parse(s)
        self.products[s] = {"id": pid, "symbol": s, "contract_type": "call_options" if s[0] == "C" else "put_options",
                            "contract_value": "0.001", "tick_size": "0.1" if "BTC" in s else "0.01",
                            "trading_status": status, "state": "live",
                            "settlement_time": datetime.fromtimestamp(p[3], timezone.utc).isoformat().replace("+00:00", "Z")}
        spot = 90000.0 if "BTC" in s else 4300.0
        self.tickers[s] = {"quotes": {"best_bid": str(bid), "best_ask": str(ask)}, "mark_price": str((bid + ask) / 2),
                           "spot_price": str(spot), "price_band": {"lower_limit": "0.1", "upper_limit": str(ask * 3)}}
        self.lev.setdefault(pid, 100.0)
        return pid

    def pid(self, s):
        return self.products[s]["id"]

    def sym_of(self, pid):
        return next(s for s, p in self.products.items() if p["id"] == pid)

    async def request(self, method, path, body=None, signed=True):
        self.calls.append(f"{method} {path}")
        if method == "GET" and path.startswith("/v2/products/"):
            s = path.split("/")[3]
            if s not in self.products:
                raise DeltaError(f"GET /v2/products: HTTP 404 {s}")
            return dict(self.products[s])
        if method == "GET" and path.startswith("/v2/tickers/"):
            s = path.split("/")[3]
            if s not in self.tickers:
                raise DeltaError(f"GET /v2/tickers: HTTP 404 {s}")
            return dict(self.tickers[s])
        if method == "POST" and path == "/v2/orders":
            return self._order(body)
        raise AssertionError(f"unexpected {method} {path}")

    def _order(self, b):
        s = self.sym_of(b["product_id"])
        assert b["order_type"] == "limit_order" and b["time_in_force"] == "ioc", b
        assert str(b["client_order_id"]).startswith("o5") and len(b["client_order_id"]) <= 32, b
        if s in self.refuse:
            raise DeltaError(f"POST /v2/orders: HTTP 400 {self.refuse.pop(s)}")
        q = self.tickers[s]["quotes"]
        lim = float(b["limit_price"])
        cross = lim >= float(q["best_ask"]) if b["side"] == "buy" else lim <= float(q["best_bid"])
        size = int(b["size"])
        f = min(size, self.fill_cap.get(s, size)) if cross else 0
        px = float(q["best_ask"]) if b["side"] == "buy" else float(q["best_bid"])
        self.next_id += 1
        o = {"id": self.next_id, "size": size, "unfilled_size": size - f, "average_fill_price": str(px) if f else None,
             "paid_commission": str(round(0.0005 * f, 6)), "state": "closed" if f == size else "cancelled",
             "side": b["side"], "client_order_id": b["client_order_id"]}
        self.orders.append({"sym": s, "side": b["side"], "size": size, "filled": f, "limit": lim, "px": px,
                            "cid": b["client_order_id"]})
        if f:
            self.pos[b["product_id"]] = self.pos.get(b["product_id"], 0) + (f if b["side"] == "buy" else -f)
        self.by_cid[b["client_order_id"]] = o
        if s in self.lose:
            self.lose.discard(s)
            raise DeltaError("POST /v2/orders: no answer (ReadTimeout)", ambiguous=True)
        return o

    async def positions(self):
        return {pid: {"size": n, "symbol": self.sym_of(pid), "entry": 0.0, "mark": 0.0, "unrealised": 0.0, "margin": 0.0}
                for pid, n in self.pos.items() if n}

    async def leverage(self, pid):
        return self.lev.get(pid, 100.0)

    async def set_leverage(self, pid, lev):
        self.calls.append(f"leverage {pid} {lev}")
        if pid not in self.lev_sticky:
            self.lev[pid] = float(lev)
        return float(lev)

    async def order_by_client_id(self, cid):
        if cid not in self.by_cid:
            raise DeltaError("GET order: HTTP 404")
        return DR._order(self.by_cid[cid])

    async def cancel_order(self, pid, oid):
        raise AssertionError("an IOC order never rests in the fake")

    async def order(self, oid):
        raise AssertionError("not expected")

    async def wallet(self):
        return {"asset": "USD", "balance": 500.0, "available": 400.0, "blocked": 100.0}


F = {"x": Fake()}


def fresh():
    DBH["db"] = DB()
    F["x"] = Fake()
    O._CLIENT = F["x"]
    O._PRODUCTS.clear()
    O._LEV.clear()
    O._NEXT_TRY.clear()
    O._CACHE.clear()
    for k in O._WAITING:
        O._WAITING[k] = {}
    GATE["on"] = True
    KEYS["on"] = True
    CLOCK["t"] = T0


async def seed_accounts(db):
    for d in O.DESKS.values():
        for p in d.picks:
            await db.premium_accounts.insert_one({"_id": p.acct, "name": f"{p.acct} paper"})
    await db.premium_accounts.insert_one({"_id": "DXB-50", "name": "DXB-50 paper"})
    await db.premium_accounts.insert_one({"_id": "DXG-07", "name": "DXG-07 paper"})


async def signal(db, *keys):
    for k in keys:
        await db.premium_books.update_one({"_id": k}, {"$set": {"signal_at": datetime.fromtimestamp(CLOCK["t"], timezone.utc)}},
                                          upsert=True)


def leg(s, side, entry, ratio=1, t=None, exit_=None, exit_t=None):
    return {"sym": s, "side": side, "ratio": ratio, "entry": entry, "entry_t": int(t or CLOCK["t"]), "exit": exit_,
            "exit_t": exit_t, "why": None}


async def paper(db, acct, mkt, legs, qty=1, t=None, open_=True, reason="open"):
    t = int(t or CLOCK["t"] - 60)
    doc = {"_id": f"{acct}|{mkt}|{t}", "acct": acct, "book": f"{acct}|{mkt}", "mkt": mkt, "open": open_, "qty": qty,
           "legs": legs, "entry_t": t, "exit_t": None if open_ else int(CLOCK["t"]), "reason": reason, "entry": 10.0,
           "net_usd_unit": 0.0, "setup": "test", "sym": "test"}
    old = await db.premium_trades.find_one({"_id": doc["_id"]})
    if old:
        await db.premium_trades.delete_many({"_id": doc["_id"]})
    await db.premium_trades.insert_one(doc)
    return doc


async def go_live(desk):
    return await O.set_mode(desk, "live", "REAL MONEY")


async def copy(desk, paper_id):
    return await DBH["db"].live_opt_trades.find_one({"_id": f"{desk}|{paper_id}"})


# ── the checks ───────────────────────────────────────────────────────────────────────────────────────────────────────

async def main():
    fresh()
    db = DBH["db"]
    await seed_accounts(db)
    X = F["x"]

    section("1. Both desks start OFF; going live needs the words and keys")
    call = sym("C", "BTC", 95000, 15)
    put = sym("P", "BTC", 85000, 15)
    X.add(call, 400.0, 420.0)
    X.add(put, 380.0, 400.0)
    await signal(db, "DXB-16|BTC_OPT")
    p16 = await paper(db, "DXB-16", "BTC_OPT", [leg(call, -1, 410.0), leg(put, -1, 390.0)])
    await O.cycle()
    st = await O.status("opt_crypto")
    check("the crypto desk starts off", st["mode"] == "off", st["mode"])
    check("the gold desk starts off", (await O.status("opt_gold"))["mode"] == "off")
    check("nothing sent while off", not X.orders, X.orders)
    check("every listed strategy ON at 1 lot by default", all(p["cfg"] == {"lots": 1, "on": True, "at": None}
                                                              for p in st["picks"]), [p["cfg"] for p in st["picks"]])
    check("the crypto desk lists the six picks", [p["acct"] for p in st["picks"]] ==
          ["DXB-04", "DXB-16", "DXB-17", "DXB-07", "DXB-06", "DXB-73"])
    check("the gold desk lists the two picks", [p["acct"] for p in (await O.status("opt_gold"))["picks"]] ==
          ["DXG-01", "DXG-04"])
    check("leverage shown is 10x", st["limits"]["leverage"] == 10)
    r = await O.set_mode("opt_crypto", "live", "real")
    check("live without the words: refused", not r["ok"] and "REAL MONEY" in r["why"], r)
    KEYS["on"] = False
    r = await go_live("opt_crypto")
    check("live without keys: refused", not r["ok"] and "keys" in r["why"], r)
    KEYS["on"] = True
    check("an unknown desk refused", not (await O.set_mode("nope", "live", "REAL MONEY"))["ok"])

    section("2. ON: the open paper strangle copied at 1 lot, leverage 10x first, one IOC order a leg")
    r = await go_live("opt_crypto")
    check("live with the words", r["ok"] and r["mode"] == "live", r)
    await O.cycle()
    c = await copy("opt_crypto", p16["_id"])
    check("a copy opened", c is not None and c["status"] == "open", c and c["status"])
    check("two sell orders of 1 contract", [(o["side"], o["size"], o["filled"]) for o in X.orders] ==
          [("sell", 1, 1), ("sell", 1, 1)], X.orders)
    check("leverage 10x set on both contracts before", X.lev[X.pid(call)] == 10 and X.lev[X.pid(put)] == 10)
    li = [i for i, x in enumerate(X.calls) if x.startswith("leverage")]
    oi = [i for i, x in enumerate(X.calls) if x == "POST /v2/orders"]
    check("leverage set before the first order", li and oi and li[0] < oi[0], X.calls)
    check("sells limited below the bid (IOC)", all(o["limit"] < 400.0 for o in X.orders if o["side"] == "sell"),
          [o["limit"] for o in X.orders])
    check("each leg holds -1", [x["held"] for x in c["legs"]] == [-1, -1])
    check("Delta's account holds -1 each", X.pos[X.pid(call)] == -1 and X.pos[X.pid(put)] == -1)
    n = len(X.orders)
    await O.cycle()
    check("nothing more sent when in step", len(X.orders) == n, X.orders[n:])

    section("3. Lots: raising needs the words, a copy keeps its lots, lots scale every leg")
    r = await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=3)
    check("raising the lots without the words: refused", not r["ok"], r)
    r = await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=3, confirm="REAL MONEY")
    check("raised to 3 with the words", r["ok"] and r["lots"] == 3, r)
    r = await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=2)
    check("lowering needs no words", r["ok"] and r["lots"] == 2, r)
    check("lots over the cap refused", not (await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=O.LOTS_MAX + 1,
                                                             confirm="REAL MONEY"))["ok"])
    check("lots 0 refused", not (await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=0))["ok"])
    check("a book not on the desk refused", not (await O.set_pick("opt_crypto", "DXB-99|BTC_OPT", lots=1))["ok"])
    c7a, c7b = sym("C", "BTC", 100000, 18), sym("P", "BTC", 80000, 18)
    X.add(c7a, 200.0, 210.0)
    X.add(c7b, 190.0, 200.0)
    await signal(db, "DXB-07|BTC_OPT")
    p7 = await paper(db, "DXB-07", "BTC_OPT", [leg(c7a, -1, 205.0, ratio=2), leg(c7b, -1, 195.0, ratio=2)])
    n = len(X.orders)
    await O.cycle()
    c7 = await copy("opt_crypto", p7["_id"])
    check("ratio 2 x 2 lots = 4 contracts a leg", [(o["side"], o["size"]) for o in X.orders[n:]] ==
          [("sell", 4), ("sell", 4)], X.orders[n:])
    check("the copy keeps 2 lots", c7["lots"] == 2 and [x["held"] for x in c7["legs"]] == [-4, -4])
    await O.set_pick("opt_crypto", "DXB-07|BTC_OPT", lots=1)
    n = len(X.orders)
    await O.cycle()
    check("lowering the lots later leaves an open copy as it is", len(X.orders) == n, X.orders[n:])

    section("4. A calendar: the leg that buys goes first")
    await go_live("opt_gold")
    g1, g2 = sym("C", "XAUT", 4300, 14), sym("C", "XAUT", 4300, 15)
    X.add(g1, 9.0, 9.5)
    X.add(g2, 14.0, 14.6)
    await signal(db, "DXG-01|XAUT_OPT")
    pg = await paper(db, "DXG-01", "XAUT_OPT", [leg(g1, -1, 9.2), leg(g2, +1, 14.3)])
    n = len(X.orders)
    await O.cycle()
    check("buy first, then sell", [(o["sym"], o["side"]) for o in X.orders[n:]] == [(g2, "buy"), (g1, "sell")],
          X.orders[n:])
    check("buys limited above the ask", X.orders[n]["limit"] > 14.6, X.orders[n]["limit"])

    section("5. A partial fill: the rest next pass, never more than the paper's size")
    c4a, c4b = sym("C", "BTC", 93000, 15), sym("P", "BTC", 87000, 15)
    X.add(c4a, 500.0, 520.0)
    X.add(c4b, 450.0, 470.0)
    X.fill_cap[c4a] = 1
    await O.set_pick("opt_crypto", "DXB-04|BTC_OPT", lots=3, confirm="REAL MONEY")
    await signal(db, "DXB-04|BTC_OPT")
    p4 = await paper(db, "DXB-04", "BTC_OPT", [leg(c4a, -1, 510.0), leg(c4b, -1, 460.0)])
    await O.cycle()
    c4 = await copy("opt_crypto", p4["_id"])
    check("1 of 3 filled on the call", [x["held"] for x in c4["legs"]] == [-1, -3], [x["held"] for x in c4["legs"]])
    check("the page says the rest comes next pass", "1 of 3" in (c4["legs"][0]["note"] or ""), c4["legs"][0]["note"])
    await O.cycle()
    await O.cycle()
    c4 = await copy("opt_crypto", p4["_id"])
    check("filled to 3 over the next passes", [x["held"] for x in c4["legs"]] == [-3, -3])
    n = len(X.orders)
    await O.cycle()
    check("then nothing more", len(X.orders) == n)
    X.fill_cap.pop(c4a)

    section("6. The account not matching the copies on a contract: nothing sent on it; the desk stays ON")
    X.pos[X.pid(call)] = -2                     # a hand trade on the same contract
    await db.premium_trades.update_one({"_id": p16["_id"]}, {"$set": {"legs": [
        leg(call, -1, 410.0, t=p16["entry_t"], exit_=300.0, exit_t=int(CLOCK["t"])), leg(put, -1, 390.0, t=p16["entry_t"])]}})
    n = len(X.orders)
    await O.cycle()
    st = await O.status("opt_crypto")
    check("no order on the mismatched contract", not any(o["sym"] == call for o in X.orders[n:]), X.orders[n:])
    check("the page lists the mismatch", any(m["symbol"] == call and m["account"] == -2 and m["copies"] == -1
                                             for m in st["mismatch"]), st["mismatch"])
    check("the waiting reason names the numbers", any("Delta holds -2" in str(v) for v in st["waiting"].values()),
          st["waiting"])
    check("the desk stays live", st["mode"] == "live")
    X.pos[X.pid(call)] = -1                     # the owner closed the hand trade

    section("7. A paper leg stopped: only that leg bought back; the paper trade closed: all out, P&L booked")
    n = len(X.orders)
    await O.cycle()
    check("the stopped call bought back, the put kept", [(o["sym"], o["side"], o["size"]) for o in X.orders[n:]] ==
          [(call, "buy", 1)], X.orders[n:])
    c = await copy("opt_crypto", p16["_id"])
    check("the copy stays open with its put", c["status"] == "open" and [x["held"] for x in c["legs"]] == [0, -1])
    await db.premium_trades.update_one({"_id": p16["_id"]}, {"$set": {"open": False, "reason": "target", "legs": [
        leg(call, -1, 410.0, t=p16["entry_t"], exit_=300.0, exit_t=int(CLOCK["t"])),
        leg(put, -1, 390.0, t=p16["entry_t"], exit_=200.0, exit_t=int(CLOCK["t"]))]}})
    X.tickers[put]["quotes"] = {"best_bid": "190.0", "best_ask": "200.0"}
    n = len(X.orders)
    await O.cycle()
    c = await copy("opt_crypto", p16["_id"])
    check("the put bought back", [(o["sym"], o["side"]) for o in X.orders[n:]] == [(put, "buy")], X.orders[n:])
    check("the copy closed", c["status"] == "closed" and "paper trade closed" in c["close_reason"], c["close_reason"])
    want = ((400.0 - 420.0) + (380.0 - 200.0)) * 0.001 - 4 * 0.0005
    check("its P&L = fills x contract value - fees", abs(c["pnl_usd"] - want) < 1e-9, (c["pnl_usd"], want))
    check("the account is flat on both", X.pos.get(X.pid(call), 0) == 0 and X.pos.get(X.pid(put), 0) == 0)

    section("8. Settlement: a leg held past its contract's settlement booked at its value, with no order")
    # the gold calendar: today's sold call settles 16:00 UTC; the paper books it at 2.0 (intrinsic)
    CLOCK["t"] = datetime(2026, 12, 14, 16, 5, tzinfo=timezone.utc).timestamp()
    await signal(db, "DXG-01|XAUT_OPT", "DXB-04|BTC_OPT", "DXB-07|BTC_OPT")
    await db.premium_trades.update_one({"_id": pg["_id"]}, {"$set": {"legs": [
        leg(g1, -1, 9.2, t=pg["entry_t"], exit_=2.0, exit_t=int(CLOCK["t"]) - 300), leg(g2, +1, 14.3, t=pg["entry_t"])]}})
    n = len(X.orders)
    await O.cycle()
    cg = await copy("opt_gold", pg["_id"])
    check("no order on the settled contract", not any(o["sym"] == g1 for o in X.orders[n:]), X.orders[n:])
    check("booked settled at the paper's settlement", cg["legs"][0]["settled"] and cg["legs"][0]["settle_px"] == 2.0
          and cg["legs"][0]["held"] == 0, cg["legs"][0])
    check("the bought leg still held", cg["legs"][1]["held"] == 1 and cg["status"] == "open")
    X.pos.pop(X.pid(g1), None)                  # Delta settled it

    section("9. Too near settlement: no leg opened")
    g3, g4 = sym("C", "XAUT", 4350, 14), sym("P", "XAUT", 4250, 14)
    CLOCK["t"] = datetime(2026, 12, 14, 15, 50, tzinfo=timezone.utc).timestamp()   # 10 minutes before 16:00 UTC
    X.add(g3, 3.0, 3.2)
    X.add(g4, 3.0, 3.2)
    await signal(db, "DXG-04|XAUT_OPT")
    p44 = await paper(db, "DXG-04", "XAUT_OPT", [leg(g3, -1, 3.1), leg(g4, -1, 3.1)])
    n = len(X.orders)
    await O.cycle()
    check("nothing opened 10 minutes before settlement", not any(o["sym"] in (g3, g4) for o in X.orders[n:]),
          X.orders[n:])
    c44 = await copy("opt_gold", p44["_id"])
    check("the copy notes why", c44 and "too near its settlement" in (c44["legs"][0]["note"] or ""),
          c44 and c44["legs"][0]["note"])
    await db.premium_trades.update_one({"_id": p44["_id"]}, {"$set": {"open": False, "reason": "time"}})
    CLOCK["t"] = datetime(2026, 12, 14, 16, 10, tzinfo=timezone.utc).timestamp()
    await signal(db, "DXG-04|XAUT_OPT", "DXG-01|XAUT_OPT", "DXB-04|BTC_OPT", "DXB-07|BTC_OPT")
    await O.cycle()
    c44 = await copy("opt_gold", p44["_id"])
    check("closed with no fill: not counted as a trade", c44["status"] == "closed" and not c44["filled"])
    st = await O.status("opt_gold")
    check("the unfilled copy is not in the results", st["results"]["trades"] == 0, st["results"])

    section("10. Main Control OFF / the desk OFF / a strategy OFF: no new copy; open ones still managed")
    GATE["on"] = False
    c73a, c73b = sym("C", "BTC", 92000, 15), sym("P", "BTC", 88000, 15)
    X.add(c73a, 100.0, 105.0)
    X.add(c73b, 100.0, 105.0)
    await signal(db, "DXB-73|BTC_OPT")
    p73 = await paper(db, "DXB-73", "BTC_OPT", [leg(c73a, -1, 102.0), leg(c73b, -1, 102.0)])
    n = len(X.orders)
    await O.cycle()
    check("Main Control OFF: no new copy", await copy("opt_crypto", p73["_id"]) is None and len(X.orders) == n)
    await db.premium_trades.update_one({"_id": p7["_id"]}, {"$set": {"open": False, "reason": "target"}})
    await O.cycle()
    c7 = await copy("opt_crypto", p7["_id"])
    check("Main Control OFF: an open copy still closed with its paper", c7["status"] == "closed", c7["status"])
    GATE["on"] = True
    r = await O.set_pick("opt_crypto", "DXB-73|BTC_OPT", on=False)
    check("a strategy OFF needs no words", r["ok"] and r["on"] is False, r)
    await O.cycle()
    check("a strategy OFF: no new copy", await copy("opt_crypto", p73["_id"]) is None)
    r = await O.set_pick("opt_crypto", "DXB-73|BTC_OPT", on=True)
    check("a strategy ON without the words: refused", not r["ok"], r)
    await O.set_pick("opt_crypto", "DXB-73|BTC_OPT", on=True, confirm="REAL MONEY")
    await O.cycle()
    c73 = await copy("opt_crypto", p73["_id"])
    check("back ON: the open paper position copied (follow-all)", c73 and [x["held"] for x in c73["legs"]] == [-1, -1])
    r = await O.set_mode("opt_crypto", "off")
    check("the desk OFF needs no words", r["ok"], r)
    c73c = sym("C", "BTC", 93500, 15)
    X.add(c73c, 60.0, 64.0)
    await db.premium_trades.update_one({"_id": p73["_id"]}, {"$set": {"legs": [
        leg(c73a, -1, 102.0, t=p73["entry_t"], exit_=150.0, exit_t=int(CLOCK["t"])), leg(c73b, -1, 102.0, t=p73["entry_t"]),
        leg(c73c, -1, 62.0)]}})                 # a re-entry: the call stopped, a new call sold
    n = len(X.orders)
    await O.cycle()
    c73 = await copy("opt_crypto", p73["_id"])
    check("the desk OFF: the stopped call bought back, the re-entry call NOT sold (no new contracts)",
          [(o["sym"], o["side"]) for o in X.orders[n:]] == [(c73a, "buy")] and c73["legs"][2]["held"] == 0
          and "switched OFF" in (c73["legs"][2]["note"] or ""), (X.orders[n:], c73["legs"][2]))
    await db.premium_trades.update_one({"_id": p73["_id"]}, {"$set": {"open": False, "reason": "stop"}})
    await O.cycle()
    check("the desk OFF: the open copy still closed with its paper",
          (await copy("opt_crypto", p73["_id"]))["status"] == "closed")
    await go_live("opt_crypto")

    section("11. The paper desk silent: no new copy (stale); every copy closed (dead)")
    c17a, c17b = sym("C", "BTC", 96000, 16), sym("P", "BTC", 84000, 16)
    X.add(c17a, 150.0, 160.0)
    X.add(c17b, 150.0, 160.0)
    p17 = await paper(db, "DXB-17", "BTC_OPT", [leg(c17a, -1, 155.0), leg(c17b, -1, 155.0)])
    tick(O.PAPER_STALE_S + 60)                 # no signal written since: every crypto book silent
    await O.cycle()
    st = await O.status("opt_crypto")
    check("stale paper: no new copy", await copy("opt_crypto", p17["_id"]) is None)
    check("the page says why", "paper" in st["waiting"] and "silent" in st["waiting"]["paper"], st["waiting"])
    tick(O.PAPER_DEAD_S)
    n = len(X.orders)
    await O.cycle()
    c4 = await copy("opt_crypto", p4["_id"])
    check("dead paper: the open DXB-04 copy closed", c4["status"] == "closed" and "silent" in c4["close_reason"],
          c4["close_reason"])
    check("bought back 3 + 3", sorted((o["sym"], o["side"], o["size"]) for o in X.orders[n:] if "BTC" in o["sym"]) ==
          sorted([(c4a, "buy", 3), (c4b, "buy", 3)]), X.orders[n:])
    cg = await copy("opt_gold", pg["_id"])
    check("the gold paper silent too: the calendar's bought leg sold, the copy closed",
          cg["status"] == "closed" and [(o["sym"], o["side"]) for o in X.orders[n:] if "XAUT" in o["sym"]] == [(g2, "sell")],
          cg["status"])
    check("the desk stays live", (await O.status("opt_crypto"))["mode"] == "live")

    section("12. Leverage not confirmed: no opening order")
    await signal(db, "DXB-17|BTC_OPT", "DXB-06|BTC_OPT")
    c6a, c6b = sym("C", "BTC", 110000, 25), sym("P", "BTC", 70000, 25)
    X.add(c6a, 1000.0, 1010.0)
    X.add(c6b, 990.0, 1000.0)
    X.lev_sticky.add(X.pid(c6a))
    p6 = await paper(db, "DXB-06", "BTC_OPT", [leg(c6a, -1, 1005.0), leg(c6b, -1, 995.0)])
    n = len(X.orders)
    await O.cycle()
    c6 = await copy("opt_crypto", p6["_id"])
    check("the call (leverage stuck at 100x) not sent", not any(o["sym"] == c6a for o in X.orders[n:]), X.orders[n:])
    check("its note names the leverage", "100x" in (c6["legs"][0]["note"] or ""), c6["legs"][0]["note"])
    check("the put (10x confirmed) sent", c6["legs"][1]["held"] == -1)
    X.lev_sticky.discard(X.pid(c6a))
    O._LEV.pop(X.pid(c6a), None)
    await O.cycle()
    c6 = await copy("opt_crypto", p6["_id"])
    check("once confirmed, the call goes", c6["legs"][0]["held"] == -1)
    c17 = await copy("opt_crypto", p17["_id"])
    check("the paper desk back: DXB-17 copied", c17 and [x["held"] for x in c17["legs"]] == [-1, -1])

    section("13. A refused order: waits RETRY_S, errors counted, the desk stays ON")
    await db.premium_trades.update_one({"_id": p6["_id"]}, {"$set": {"open": False, "reason": "stop"}})
    X.refuse[c6a] = "insufficient_margin"
    n = len(X.orders)
    await O.cycle()
    c6 = await copy("opt_crypto", p6["_id"])
    st = await O.status("opt_crypto")
    check("the call's buy refused, the put's went", c6["legs"][0]["held"] == -1 and c6["legs"][1]["held"] == 0)
    check("the refusal shown", "insufficient_margin" in (c6["legs"][0]["note"] or ""), c6["legs"][0]["note"])
    check("errors counted", st["errors_in_row"] >= 1 and st["mode"] == "live", (st["errors_in_row"], st["mode"]))
    n = len(X.orders)
    await O.cycle()
    check("no retry before RETRY_S", not any(o["sym"] == c6a for o in X.orders[n:]))
    tick(O.RETRY_S + 1)
    await signal(db, "DXB-06|BTC_OPT")
    await O.cycle()
    c6 = await copy("opt_crypto", p6["_id"])
    check("tried again after RETRY_S and closed", c6["status"] == "closed", c6["status"])
    check("still live after errors (never switched off by code)", (await O.status("opt_crypto"))["mode"] == "live")

    section("14. An order whose answer was lost: found by its client id, booked once")
    await signal(db, "DXB-16|BTC_OPT")
    c16a, c16b = sym("C", "BTC", 91000, 15), sym("P", "BTC", 89000, 15)
    X.add(c16a, 700.0, 720.0)
    X.add(c16b, 650.0, 670.0)
    X.lose.add(c16a)
    p16b = await paper(db, "DXB-16", "BTC_OPT", [leg(c16a, -1, 710.0), leg(c16b, -1, 660.0)])
    n = len(X.orders)
    await O.cycle()
    c = await copy("opt_crypto", p16b["_id"])
    check("the lost answer's fill booked", c["legs"][0]["held"] == -1 and len(c["legs"][0]["fills"]) == 1,
          c["legs"][0])
    check("one order a leg, no double", [(o["sym"]) for o in X.orders[n:]] == [c16a, c16b], X.orders[n:])
    await O.cycle()
    check("nothing more after", len(X.orders) == n + 2)

    section("14b. The paper trade briefly missing: nothing sent until MISSING_GRACE_S; then closed")
    saved = await db.premium_trades.find_one({"_id": p16b["_id"]})
    await db.premium_trades.delete_many({"_id": p16b["_id"]})
    n = len(X.orders)
    await O.cycle()
    c = await copy("opt_crypto", p16b["_id"])
    check("missing for one pass: no order, the copy still open with its legs",
          len(X.orders) == n and c["status"] == "open" and [x["held"] for x in c["legs"]] == [-1, -1], X.orders[n:])
    await db.premium_trades.insert_one(saved)
    await O.cycle()
    c = await copy("opt_crypto", p16b["_id"])
    check("back again: still open, nothing sent, the clock reset", len(X.orders) == n and c["missing_since"] is None)
    await db.premium_trades.delete_many({"_id": p16b["_id"]})
    await O.cycle()
    tick(O.MISSING_GRACE_S + 1)
    await signal(db, "DXB-16|BTC_OPT")
    await O.cycle()
    c = await copy("opt_crypto", p16b["_id"])
    check("missing past the grace: closed (both legs bought back)", c["status"] == "closed" and
          "disappeared" in c["close_reason"] and sorted(o["side"] for o in X.orders[n:]) == ["buy", "buy"], X.orders[n:])
    await db.premium_trades.insert_one(saved)
    await O.cycle()
    check("its paper trade back later: never copied again", len(X.orders) == n + 2, X.orders[n:])
    p16c = await paper(db, "DXB-16", "BTC_OPT", [leg(c16a, -1, 710.0), leg(c16b, -1, 660.0)], t=CLOCK["t"] - 30)
    await O.cycle()
    c = await copy("opt_crypto", p16c["_id"])

    section("15. Close now: needs the words, closes every leg, never copied again")
    r = await O.close_copy("opt_crypto", c["_id"], "yes")
    check("without the words: refused", not r["ok"], r)
    r = await O.close_copy("opt_crypto", c["_id"], "REAL MONEY")
    check("closed at once", r["ok"] and r["status"] == "closed", r)
    check("both legs bought back", X.pos.get(X.pid(c16a), 0) == 0 and X.pos.get(X.pid(c16b), 0) == 0)
    n = len(X.orders)
    await O.cycle()
    check("its paper trade (still open) is not copied again", len(X.orders) == n, X.orders[n:])
    check("a closed copy cannot be closed again", not (await O.close_copy("opt_crypto", c["_id"], "REAL MONEY"))["ok"])

    section("16. Add / remove from the Premium Strategies page")
    r = await O.add_pick("opt_crypto", "DXG-07|XAUT_OPT", confirm="REAL MONEY")
    check("another market refused", not r["ok"], r)
    r = await O.add_pick("opt_crypto", "DXB-50|BTC_OPT")
    check("without the words refused", not r["ok"], r)
    r = await O.add_pick("opt_crypto", "DXB-51|BTC_OPT", confirm="REAL MONEY")
    check("an account not on the server refused", not r["ok"], r)
    r = await O.add_pick("opt_crypto", "DXB-16|BTC_OPT", confirm="REAL MONEY")
    check("one already on the desk refused", not r["ok"] and r.get("already"), r)
    r = await O.add_pick("opt_crypto", "DXB-50|BTC_OPT", 2, confirm="REAL MONEY")
    check("added at 2 lots", r["ok"] and r["lots"] == 2, r)
    pp = await O.page_picks()
    check("page-picks lists it ON at 2", pp["desks"]["opt_crypto"]["picks"]["DXB-50|BTC_OPT"] ==
          {"contracts": 2, "on": True, "added_at": r["added_at"], "src": "premium"}, pp["desks"]["opt_crypto"]["picks"].get("DXB-50|BTC_OPT"))
    check("page-picks: each desk's product", pp["desks"]["opt_crypto"]["products"] == ["BTC_OPT"] and
          pp["desks"]["opt_gold"]["products"] == ["XAUT_OPT"] and pp["markets"] == {"BTC_OPT": "BTC_OPT", "XAUT_OPT": "XAUT_OPT"})
    c50a, c50b = sym("C", "BTC", 97000, 16), sym("P", "BTC", 83000, 16)
    X.add(c50a, 80.0, 85.0)
    X.add(c50b, 80.0, 85.0)
    await signal(db, "DXB-50|BTC_OPT")
    p50 = await paper(db, "DXB-50", "BTC_OPT", [leg(c50a, -1, 82.0), leg(c50b, -1, 82.0)])
    await O.cycle()
    c50 = await copy("opt_crypto", p50["_id"])
    check("the added strategy copied at 2 lots", c50 and [x["held"] for x in c50["legs"]] == [-2, -2])
    r = await O.remove_pick("opt_crypto", "DXB-50|BTC_OPT")
    check("remove refused while a copy is open", not r["ok"] and r.get("open"), r)
    r = await O.remove_pick("opt_crypto", "DXB-16|BTC_OPT")
    check("a listed strategy cannot be removed (switch it OFF)", not r["ok"], r)
    await db.premium_trades.update_one({"_id": p50["_id"]}, {"$set": {"open": False, "reason": "target"}})
    await O.cycle()
    r = await O.remove_pick("opt_crypto", "DXB-50|BTC_OPT")
    check("removed once its copy closed", r["ok"], r)
    check("gone from the page", "DXB-50|BTC_OPT" not in (await O.page_picks())["desks"]["opt_crypto"]["picks"])
    r = await O.add_pick("opt_gold", "DXG-07|XAUT_OPT", confirm="REAL MONEY")
    check("a gold book added to the gold desk", r["ok"] and r["lots"] == 1, r)

    section("17. The page's payload")
    st = await O.status("opt_crypto")
    p = next(x for x in st["picks"] if x["acct"] == "DXB-16")
    check("per strategy: the real results (DXB-16: three closed copies)", p["results"]["trades"] == 3 and p["results"]["by_day"],
          p["results"])
    check("per strategy: the paper record and its open position", "trades" in p["paper"] and "open" in p["paper"])
    check("per strategy: a 1-lot capital estimate", p["lot_capital_usd"] and p["lot_capital_usd"] > 0,
          p["lot_capital_usd"])
    check("desk results add up", st["results"]["trades"] >= 6, st["results"]["trades"])
    check("recent lists filled copies only", all(r["filled"] for r in st["recent"]))
    tr = await O.trades("opt_crypto", "DXB-16|BTC_OPT")
    check("View all details: the strategy's filled copies, newest first, adding up to its net",
          tr["ok"] and len(tr["trades"]) == 3 and abs(sum(c["pnl_usd"] for c in tr["trades"]) - p["results"]["net_usd"]) < 1e-6
          and tr["trades"][0]["closed_at"] >= tr["trades"][-1]["closed_at"], [c["pnl_usd"] for c in tr["trades"]])
    check("View all details: an unknown desk refused", not (await O.trades("nope", "x"))["ok"])
    check("wallet shown", st["wallet"]["balance"] == 500.0)
    check("account options listed", isinstance(st["account"], list))
    check("no client id but o5 sent", all(o["cid"].startswith("o5") for o in X.orders))
    check("never a market order, never without IOC (the fake asserts it)", True)

    section("18. Delta's settlement price: an expired option booked at the option's own settlement value")
    # 15 Dec 2026: P-BTC-46800-151226, settled at 1,400.35 (Delta's ledger: -$1.40 a contract), was booked at
    # 46,800 - 1,400.35 = 45,399.65 (-$44.38), and the in-the-money C-BTC-44800-151226 (Delta paid +$0.60) at 0
    await O.set_pick("opt_crypto", "DXB-04|BTC_OPT", lots=1)
    await go_live("opt_crypto")
    CLOCK["t"] = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc).timestamp()
    sp, sc = sym("P", "BTC", 46800, 18), sym("C", "BTC", 44800, 18)
    X.add(sp, 1032.0, 1040.0)
    X.add(sc, 1590.0, 1600.0)
    await signal(db, "DXB-04|BTC_OPT")
    p18 = await paper(db, "DXB-04", "BTC_OPT", [leg(sp, -1, 1036.0), leg(sc, +1, 1595.0)])
    await O.cycle()
    c18 = await copy("opt_crypto", p18["_id"])
    check("the put sold, the call bought", c18 and [x["held"] for x in c18["legs"]] == [-1, 1], c18 and c18["legs"])
    X.products[sp]["settlement_price"] = "1400.34972222224"
    X.products[sc]["settlement_price"] = "599.65027777776"
    O._PRODUCTS.clear()                         # the specs read before expiry carried no settlement price
    CLOCK["t"] = datetime(2026, 12, 18, 12, 5, tzinfo=timezone.utc).timestamp()
    await signal(db, "DXB-04|BTC_OPT")
    n = len(X.orders)
    await O.cycle()
    c18 = await copy("opt_crypto", p18["_id"])
    lp, lc = c18["legs"]
    check("no order on either settled contract", not any(o["sym"] in (sp, sc) for o in X.orders[n:]), X.orders[n:])
    check("the put booked at Delta's 1,400.35 (not 45,399.65)", lp["settled"] and lp["held"] == 0
          and abs(lp["settle_px"] - 1400.34972222224) < 1e-9 and lp["settle_src"] == "Delta's settlement price", lp)
    check("the in-the-money call booked at Delta's 599.65 (not 0)", lc["settled"] and lc["held"] == 0
          and abs(lc["settle_px"] - 599.65027777776) < 1e-9 and lc["settle_src"] == "Delta's settlement price", lc)
    X.pos.pop(X.pid(sp), None)                  # Delta settled both
    X.pos.pop(X.pid(sc), None)
    await db.premium_trades.update_one({"_id": p18["_id"]}, {"$set": {"open": False, "reason": "expiry"}})
    await O.cycle()
    c18 = await copy("opt_crypto", p18["_id"])
    want = ((1032.0 - 1400.34972222224) + (599.65027777776 - 1600.0)) * 0.001 - sum(x["fees"] for x in c18["legs"])
    check("the copy's P&L = what Delta paid and took, less fees (about -$1.37, not -$45)",
          c18["status"] == "closed" and abs(c18["pnl_usd"] - want) < 1e-6 and -1.5 < c18["pnl_usd"] < -1.3,
          (c18["pnl_usd"], want))
    finish()


if __name__ == "__main__":
    asyncio.run(main())
