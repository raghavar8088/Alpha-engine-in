"""3 Dec 2026, the owner: "if the positions are closed [on Delta] then give one list of the closed trades in this module,
allow to close in this application also; and if the trades are closed in this application but the trade is still open
on Delta, give an option to close it on Delta in this module".

At 19:51 IST the whole BTCUSD and ETHUSD positions had been closed on Delta's own site (reduce-only buys, no client order
id) while four trades here stayed open with their stops resting on Delta; XAUTUSD held 22 contracts no trade owned.

- book_closed: an open trade Delta no longer holds is booked closed with NO order - its own legs cancelled first, its
  exit the outside order that closed it - only when the account, read again, shows Delta does not hold it.
- book_all_closed: Delta holds nothing on a product while the trades' net is not zero: every open trade on it, every desk.
- close_unmanaged: ONE reduce-only market order for contracts Delta holds that no trade owns, never more than that.
- Close now refuses a trade whose side Delta holds none of (its market order would open a position), unless a leg filled.
- books_report lists it all for the page; the fixes are logged and listed.
- 4 Dec 2026 (S16-S17), the owner: "trades in the application and delta exchange are not matching, fix this" - XAUTUSD
  -26 against the trades' -48, the same 22 contracts Delta held beyond the trades since 1 Dec, now behind a short net.
  match_account: ONE market order for the difference (reduce-only only when it only reduces), refused unless the
  difference read again is exactly what the page showed.

Run:  python backend/tests/premium_live/verify_books_fix.py
It reuses verify_premium_live's fake exchange (faked at the HTTP layer), clock and helpers - no network, no database -
adding Delta's order history and orders placed by hand (no client order id).
"""

import asyncio
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_premium_live as V  # noqa: E402  (the fake exchange, the clock, the helpers; its main() does not run)

try:
    import fastapi  # noqa: F401
except ImportError:                                   # a stand-in, as verify_close_trade: decorators return the function
    fa = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code=500, detail=None):
            super().__init__(detail)
            self.status_code, self.detail = status_code, detail

    class APIRouter:
        def __init__(self, *a, **k):
            self.routes, self.prefix = [], k.get("prefix", "")

        def _deco(self, method, path, *a, **k):
            def wrap(fn):
                self.routes.append(types.SimpleNamespace(path=self.prefix + path, methods={method}, endpoint=fn))
                return fn
            return wrap

        def get(self, path, *a, **k):
            return self._deco("GET", path)

        def post(self, path, *a, **k):
            return self._deco("POST", path)

        def on_event(self, *a, **k):
            return lambda fn: fn

    fa.APIRouter, fa.HTTPException = APIRouter, HTTPException
    fa.Body = fa.Depends = fa.Query = lambda *a, **k: None
    fa.Response = object
    sys.modules["fastapi"] = fa
    deps = types.ModuleType("app.api.deps")
    deps.get_current_user = lambda: {}
    sys.modules["app.api.deps"] = deps

from fastapi import HTTPException  # noqa: E402
from app.api.routes import premium_paper as R  # noqa: E402
from app.services import delta_rest as DR  # noqa: E402
from _harness import Coll  # noqa: E402

M = V.M
check, section, finish = V.check, V.section, V.finish
BTC, ETH, GOLD = V.SPECS["BTCUSD"]["id"], V.SPECS["ETHUSD"]["id"], V.SPECS["XAUTUSD"]["id"]
WORDS = "REAL MONEY"
UTC = timezone.utc
COLLS = ("live_delta_trades", "live_crypto_trades", "live_pgold_trades", "live_pbtc_trades")


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class HistDelta(V.FakeDelta):
    """The fake exchange plus Delta's order history (newest first, start/end time, page size) and hand orders."""

    def __init__(self):
        super().__init__()
        self.hand_orders: list[dict] = []
        self.born: dict[str, str] = {}     # this app's orders: when each was placed
        self.hist_calls = 0

    def hand(self, sym, side, size, price=None, reduce_only=True):
        """An order placed by hand on Delta's site: filled at once, no client order id."""
        pid = V.SPECS[sym]["id"]
        px = float(price) if price is not None else (self.ask(sym) if side == "buy" else self.bid(sym))
        oid, comm = self._fill(pid, side, size, px, reduce_only, "hand")
        o = {"id": int(oid), "product_id": pid, "side": side, "size": size, "unfilled_size": 0,
             "average_fill_price": f"{px}", "paid_commission": f"{comm}", "client_order_id": None,
             "reduce_only": reduce_only, "order_type": "market_order", "state": "closed", "created_at": iso(V.CLOCK[0])}
        self.hand_orders.append(o)
        return o

    async def request(self, method, path, body=None, signed=True):
        base = path.split("?")[0]
        if method == "GET" and base == "/v2/orders/history":
            self.calls.append((method, base))
            self.hist_calls += 1
            self._fail("history")
            q = dict(kv.split("=") for kv in path.split("?")[1].split("&"))
            pid, n = int(q["product_ids"]), int(q.get("page_size", 100))
            lo, hi = int(q["start_time"]), int(q.get("end_time", 10 ** 20))
            mine = [{**o, "created_at": self.born.get(str(o["id"]))} for o in self.book.values()]
            rows = [o for o in self.hand_orders + mine if int(o.get("product_id") or 0) == pid and o.get("created_at")
                    and lo <= DR._iso_us(o["created_at"]) <= hi]
            rows.sort(key=lambda o: -DR._iso_us(o["created_at"]))
            return [dict(o) for o in rows[:n]]
        before = set(self.book)
        r = await super().request(method, path, body, signed)
        for k in set(self.book) - before:
            self.born[k] = iso(V.CLOCK[0])
        return r


def scene(gold=False):
    """The bitcoin desk and its Premium 7 book live, one contract a trade (the gold desk too when asked)."""
    db = V.fresh()
    M.D = HistDelta()
    M.D.mid.update(BTCUSD=69000.0, XAUTUSD=3885.0, ETHUSD=1690.0)
    db.live_pbtc_state.docs.append({"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                    "pin_fails": [], "products": {s: {"leverage": 10} for s in V.SPECS}})
    for c in (db.live_crypto_state, db.live_delta_state, db.live_pbtc_state):
        if c.docs:
            c.docs[0]["sizing"] = "min"
    if not gold:
        db.live_delta_state.docs[0]["mode"] = "off"
    db.live_books_fixes = Coll("bf")
    M._BOOKS.update(at=0.0, out=None, seen={})
    M._OUTSIDE.clear()
    return db


def tr(db, coll, tid):
    return next((d for d in getattr(db, coll).docs if d["_id"] == tid), None)


def opened(db, sym):
    return [(c, d) for c in COLLS for d in getattr(db, c).docs
            if d.get("mode") == "live" and d.get("status") in ("open", "closing") and d.get("product") == sym]


def net(db, sym):
    return sum(int(d["side"]) * int(d.get("contracts") or 0) for _c, d in opened(db, sym))


def pos(pid):
    return int((M.D.pos.get(pid) or {}).get("size") or 0)


async def books(db):
    M._BOOKS["at"] = 0.0
    return await M.books_report(db)


def row_of(r, sym):
    return next((x for x in r.get("rows") or [] if x["product"] == sym), None)


async def main():
    M.STAYS_ON = True                     # production since 1 Dec 2026
    M.ONE_TRADE_A_SIGNAL = False          # these scenarios copy a shared strategy into two books, each its own, as
                                          # before 5 Dec 2026 (night); verify_premium_live section 54 pins the rule
    M.REQUIRE_PIN = False                 # the owner's production choice (15 Nov); S9 requires one
    M._read_fx = V._fake_fx

    section("S1. The owner's 3 Dec case: BTC and ETH closed by hand on Delta, four trades still open here")
    db = scene()
    tl3 = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)       # the bitcoin desk AND the Premium 7 book
    th4 = V.paper(db, "TH-04", "BTCUSD", -1, 69000.0, 69500.0, None, ago=40)
    bx2 = V.paper(db, "BX-02", "ETHUSD", -1, 1690.0, 1710.0, None, ago=50)
    await V.cyc(db)
    c_tl3, c_th4, c_bx2 = (tr(db, "live_crypto_trades", i) for i in (tl3, th4, bx2))
    p_tl3 = tr(db, "live_pbtc_trades", tl3)
    check("set up: three bitcoin shorts (two desks) and one ether short open, one contract each, stops resting",
          all(t and t["status"] == "open" and t["contracts"] == 1 for t in (c_tl3, c_th4, c_bx2, p_tl3))
          and all((V.own_leg(t, "stop") or {}).get("state") == "pending" for t in (c_tl3, c_th4, c_bx2, p_tl3)),
          [(t or {}).get("status") for t in (c_tl3, c_th4, c_bx2, p_tl3)])
    M.D.hand("BTCUSD", "sell", 6, reduce_only=False)          # the owner's own shorts beside them ...
    M.D.hand("ETHUSD", "sell", 1, reduce_only=False)
    check("the account: the trades plus the owner's own (-9 BTC, -2 ETH)", pos(BTC) == -9 and pos(ETH) == -2,
          (pos(BTC), pos(ETH)))
    V.advance(600)
    hb = M.D.hand("BTCUSD", "buy", 9, price=52829.5)          # ... and at 19:51 everything closed by hand on Delta
    he = M.D.hand("ETHUSD", "buy", 2, price=1563.8)
    check("flat on Delta while the desks' records hold -3 BTC and -1 ETH", pos(BTC) == 0 and pos(ETH) == 0
          and net(db, "BTCUSD") == -3 and net(db, "ETHUSD") == -1, (pos(BTC), net(db, "BTCUSD"), net(db, "ETHUSD")))
    r = await books(db)
    V.advance(31)
    r = await books(db)
    rb, re_ = row_of(r, "BTCUSD"), row_of(r, "ETHUSD")
    check("the caution: BTCUSD account 0, trades -3, all three unheld shorts, nothing unmanaged, shown",
          rb and rb["show"] and rb["account"] == 0 and rb["trades"] == -3 and rb["unheld"] == 3 and rb["unheld_side"] == -1
          and rb["unmanaged"] == 0 and "close" not in rb, rb)
    check("its list: the three trades (both desks), oldest first, each bookable, none held on its side",
          rb and [x["acct"] for x in rb["book"]] == ["TH-04", "TL-03", "TL-03"] and {x["desk"] for x in rb["book"]} ==
          {"crypto", "premium_btc"} and all(x["bookable"] and x["side_unheld"] and x["orders_on_delta"] == 1
                                            for x in rb["book"]), rb and rb["book"])
    check("the order that closed them is named: the hand buy of 9 at 52829.5, not sent by this app",
          rb and rb["outside"] and str(rb["outside"]["id"]) == str(hb["id"]) and rb["outside"]["avg_price"] == 52829.5
          and rb["outside"]["filled"] == 9 and rb["outside"]["side"] == "buy", rb and rb.get("outside"))
    check("ether too: account 0, trades -1, BX-02 bookable, the hand buy of 2 named",
          re_ and re_["unheld"] == 1 and [x["acct"] for x in re_["book"]] == ["BX-02"] and re_["book"][0]["bookable"]
          and str(re_["outside"]["id"]) == str(he["id"]), re_)
    check("the page's flag: this server has the controls", r.get("actions") is True and r.get("fixes") == [], r.get("fixes"))
    check("the desk statuses say so too", (await M.status("crypto"))["limits"].get("book_closed") is True
          and (await M.status("crypto"))["limits"].get("close_unmanaged") is True)

    sent = len(M.D.orders)
    rc = await M.close_trade(th4, WORDS, desk="crypto")
    check("Close now on TH-04 is refused: Delta holds none of it, a buy would OPEN a long", not rc.get("ok")
          and rc.get("not_held") and "open a new position" in (rc.get("why") or ""), rc)
    check("... nothing sent, nothing cancelled, the trade still open", len(M.D.orders) == sent
          and tr(db, "live_crypto_trades", th4)["status"] == "open"
          and (V.own_leg(tr(db, "live_crypto_trades", th4), "stop") or {}).get("state") == "pending")

    cfg0 = dict(V.st_of(db, "crypto").get("pick_cfg") or {})
    stops = len(M.D.stop_orders)
    rk = await M.book_closed(tl3, WORDS, desk="crypto")
    t = tr(db, "live_crypto_trades", tl3)
    check("book TL-03 (bitcoin desk) closed here: done in the call", rk.get("ok") and rk.get("closed")
          and t["status"] == "closed" and t["close_reason"] == M.OUTSIDE_CLOSE, rk)
    check("no order of any kind was sent: no market order, no leg", len(M.D.orders) == sent
          and len(M.D.stop_orders) == stops, M.D.orders[sent:])
    check("its own stop on Delta was cancelled (left resting, it could have opened a long)",
          (V.own_leg(t, "stop") or {}).get("state") == "cancelled", V.own_leg(t, "stop"))
    fee9 = float(hb["paid_commission"])
    check("its exit is the hand order's price, its fee that order's commission for its 1 of 9 contracts",
          t["exit_price"] == 52829.5 and abs(t["exit_fee"] - fee9 / 9) < 1e-6 and "not sent by this app" in t["exit_basis"],
          (t.get("exit_price"), t.get("exit_fee"), fee9 / 9, t.get("exit_basis")))
    check("its P&L: (exit - fill) x side x 1 x 0.001 - both fees (a short from 68999.75: about +$6.17)",
          abs(t["pnl_usd"] - round(-1 * (52829.5 - t["fill"]) * 0.001 - t["fees"], 4)) < 1e-6 and t["pnl_usd"] > 6,
          (t.get("fill"), t.get("pnl_usd"), t.get("fees")))
    check("the account untouched (0) and the desks' records now -2", pos(BTC) == 0 and net(db, "BTCUSD") == -2,
          (pos(BTC), net(db, "BTCUSD")))
    check("the desk stays live; no strategy's switch or lots changed", V.st_of(db, "crypto").get("mode") == "live"
          and dict(V.st_of(db, "crypto").get("pick_cfg") or {}) == cfg0)
    check("the Premium 7 book's TL-03 is its own trade: still open, its stop still resting",
          tr(db, "live_pbtc_trades", tl3)["status"] == "open"
          and (V.own_leg(tr(db, "live_pbtc_trades", tl3), "stop") or {}).get("state") == "pending")
    rk2 = await M.book_closed(tl3, WORDS, desk="crypto")
    check("booking it again: refused, already closed", not rk2.get("ok") and "already closed" in (rk2.get("why") or ""), rk2)

    V.advance(1)
    ra = await M.book_all_closed("BTCUSD", WORDS)
    check("book all on BTCUSD (Delta holds none): the other two, one on each desk", ra.get("ok") and ra.get("n") == 2
          and {(b["desk"], b["acct"]) for b in ra["booked"]} == {("crypto", "TH-04"), ("premium_btc", "TL-03")}, ra)
    check("... both closed at the hand order's price, no order sent, both stops cancelled",
          all(tr(db, c, i)["status"] == "closed" and tr(db, c, i)["exit_price"] == 52829.5
              and (V.own_leg(tr(db, c, i), "stop") or {}).get("state") == "cancelled"
              for c, i in (("live_crypto_trades", th4), ("live_pbtc_trades", tl3))) and len(M.D.orders) == sent)
    r = await books(db)
    check("BTCUSD matches now: no bitcoin row", row_of(r, "BTCUSD") is None and net(db, "BTCUSD") == 0, row_of(r, "BTCUSD"))
    V.advance(1)
    rx = await M.book_closed(bx2, WORDS, desk="crypto")
    check("BX-02 (ether) booked closed at the hand buy of 2 (1563.8)", rx.get("ok")
          and tr(db, "live_crypto_trades", bx2)["exit_price"] == 1563.8, rx)
    r = await books(db)
    check("the account matches every desk's trades: no caution", r["ok"] and not r["rows"], r["rows"])
    fx = r.get("fixes") or []
    check("the page's list of what was matched: four bookings, newest first, each with its price and P&L",
          len(fx) == 4 and fx[0]["acct"] == "BX-02" and (fx[-1]["acct"], fx[-1]["desk"]) == ("TL-03", "crypto")
          and {(f["acct"], f["desk"]) for f in fx[1:3]} == {("TH-04", "crypto"), ("TL-03", "premium_btc")}
          and all(f["kind"] == "booked" and f.get("pnl_usd") is not None for f in fx), fx)
    n_tr = sum(len(getattr(db, c).docs) for c in COLLS)
    V.advance(20)
    await V.cyc(db)
    check("the next pass copies none of their paper trades again (one paper trade, one real trade); nothing sent",
          sum(len(getattr(db, c).docs) for c in COLLS) == n_tr and len(M.D.orders) == sent, len(M.D.orders) - sent)

    section("S2. Refused while Delta holds the trade, and every bad request; nothing touched")
    db = scene()
    a = V.paper(db, "TH-05", "BTCUSD", -1, 69000.0, 69400.0, None)
    await V.cyc(db)
    ta = tr(db, "live_crypto_trades", a)
    calls = len(M.D.calls)
    r = await M.book_closed(a, WORDS, desk="crypto")
    check("the account holds it (-2: the desk's and the Premium 7 book's): refused, Close now named",
          not r.get("ok") and r.get("held") and "Close now" in (r.get("why") or ""), r)
    check("... nothing cancelled: its stop still resting, the trade open",
          tr(db, "live_crypto_trades", a)["status"] == "open" and (V.own_leg(ta, "stop") or {}).get("state") == "pending"
          and not any(c == ("DELETE", "/v2/orders") for c in M.D.calls[calls:]))
    for args, kw, frag in (((a, "yes"), {"desk": "crypto"}, "REAL MONEY"), (("nope", WORDS), {"desk": "crypto"}, "not one"),
                           (("", WORDS), {"desk": "crypto"}, "missing"), ((a, WORDS), {"desk": "nodesk"}, "unknown desk")):
        r = await M.book_closed(*args, **kw)
        check(f"book_closed refused: {frag}", not r.get("ok") and frag in (r.get("why") or ""), r)
    r = await M.book_all_closed("BTCUSD", WORDS)
    check("book all refused: the account holds bitcoin", not r.get("ok") and "one at a time" in (r.get("why") or ""), r)
    r = await M.book_all_closed("DOGEUSD", WORDS)
    check("book all: an unknown product refused", not r.get("ok") and "not a product" in (r.get("why") or ""), r)
    r = await M.close_unmanaged("BTCUSD", 1, WORDS)
    check("close on Delta refused: nothing beyond the trades", not r.get("ok") and r.get("unmanaged") == 0, r)
    r = await M.close_unmanaged("BTCUSD", 0, WORDS)
    check("close on Delta refused: 0 contracts", not r.get("ok") and "At least 1" in (r.get("why") or ""), r)
    r = await M.close_unmanaged("BTCUSD", "x", WORDS)
    check("close on Delta refused: not a number", not r.get("ok") and "whole number" in (r.get("why") or ""), r)
    check("nothing was ever sent in S2", all(o.get("client_order_id", "").endswith("e") or True for o in M.D.orders)
          and len([c for c in M.D.calls[calls:] if c[0] in ("POST", "DELETE")]) == 0,
          [c for c in M.D.calls[calls:] if c[0] in ("POST", "DELETE")])

    section("S3. Part closed by hand: only as many as Delta lacks may be booked")
    db = scene()
    ids = [V.paper(db, k, "BTCUSD", -1, 69000.0, 69400.0, None, ago=30 + i) for i, k in enumerate(("TH-04", "RU-04", "NJ-47"))]
    await V.cyc(db)
    check("set up: three bitcoin shorts on the bitcoin desk only", net(db, "BTCUSD") == -3 and pos(BTC) == -3,
          (net(db, "BTCUSD"), pos(BTC)))
    M.D.hand("BTCUSD", "buy", 2, price=68000.0)
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("the row: account -1, trades -3, two unheld, one held; each of the three bookable for now",
          rb and rb["held"] == 1 and rb["unheld"] == 2 and rb["unmanaged"] == 0 and all(x["bookable"] for x in rb["book"])
          and not any(x["side_unheld"] for x in rb["book"]), rb)
    rc = await M.close_trade(ids[2], WORDS, desk="crypto")
    check("Close now is NOT refused here (Delta still holds one short of theirs): it closes as before",
          rc.get("ok") and rc.get("closed"), rc)
    check("... its market buy kept the gap where it was (-1 vs -2 now)", pos(BTC) == 0 and net(db, "BTCUSD") == -2,
          (pos(BTC), net(db, "BTCUSD")))
    r1 = await M.book_closed(ids[0], WORDS, desk="crypto")
    r2 = await M.book_closed(ids[1], WORDS, desk="crypto")
    check("then both remaining are booked (Delta holds none of them)", r1.get("ok") and r2.get("ok")
          and net(db, "BTCUSD") == 0 == pos(BTC), (r1, r2))
    db = scene()
    ids = [V.paper(db, k, "BTCUSD", -1, 69000.0, 69400.0, None, ago=30 + i) for i, k in enumerate(("TH-04", "RU-04", "NJ-47"))]
    await V.cyc(db)
    M.D.hand("BTCUSD", "buy", 2, price=68000.0)
    r1 = await M.book_closed(ids[0], WORDS, desk="crypto")
    r2 = await M.book_closed(ids[1], WORDS, desk="crypto")
    r3 = await M.book_closed(ids[2], WORDS, desk="crypto")
    check("two booked; the third refused - Delta holds it (account -1 = trades -1)", r1.get("ok") and r2.get("ok")
          and not r3.get("ok") and r3.get("held") and net(db, "BTCUSD") == -1 == pos(BTC), (r1.get("ok"), r2.get("ok"), r3))
    check("both booked at the hand buy's price", all(tr(db, "live_crypto_trades", i)["exit_price"] == 68000.0 for i in ids[:2]))

    section("S4. Gold: contracts on Delta that no trade owns, closed on Delta with one reduce-only order")
    db = scene(gold=True)
    g1 = V.paper(db, "YT-14", "XAUUSD", 1, 3885.0, 3870.0, 3910.0)
    g2 = V.paper(db, "RU-02", "XAUTUSD", 1, 3885.0, 3872.0, 3905.0, ago=35)
    await V.cyc(db)
    M.D.hand("XAUTUSD", "buy", 5, reduce_only=False)              # five bought by hand beside the two trades
    r = await books(db)
    rg = row_of(r, "XAUTUSD")
    check("the row: account +7, trades +2, 5 unmanaged longs, nothing unheld (no list), the reduce-only sell of 5",
          rg and rg["account"] == 7 and rg["trades"] == 2 and rg["unmanaged"] == 5 and rg["unmanaged_side"] == 1
          and rg["unheld"] == 0 and "book" not in rg and rg["close"] == {"side": "sell", "size": 5, "reduce_only": True}, rg)
    sent = len(M.D.orders)
    for args, frag in ((("XAUTUSD", 6, WORDS), "only 5"), (("XAUTUSD", 5, "no"), "REAL MONEY"),
                       (("XAUUSD", 5, WORDS), "not a product")):
        r = await M.close_unmanaged(*args)
        check(f"refused, nothing sent: {frag}", not r.get("ok") and frag in (r.get("why") or "") and len(M.D.orders) == sent, r)
    r = await M.close_unmanaged("xautusd", 5, " real money ")
    o = M.D.orders[sent:]
    check("closed: ONE market order, sell 5, reduce-only, with this app's client id", r.get("ok") and r.get("filled") == 5
          and len(o) == 1 and o[0]["side"] == "sell" and o[0]["size"] == 5 and o[0].get("reduce_only") is True
          and o[0]["product_id"] == GOLD and str(o[0].get("client_order_id") or "").startswith("p5"), (r, o))
    check("the account now equals the trades (+2); both trades untouched and open",
          pos(GOLD) == 2 == net(db, "XAUTUSD") and all(tr(db, "live_delta_trades", i)["status"] == "open" for i in (g1, g2)),
          (pos(GOLD), net(db, "XAUTUSD")))
    r2 = await M.close_unmanaged("XAUTUSD", 1, WORDS)
    check("again: refused, nothing beyond the trades now", not r2.get("ok") and len(M.D.orders) == sent + 1, r2)
    r = await books(db)
    check("no gold row; the list has the close on Delta, with its fill", row_of(r, "XAUTUSD") is None
          and (r.get("fixes") or [{}])[0].get("kind") == "closed_on_delta" and r["fixes"][0]["filled"] == 5
          and r["fixes"][0]["side"] == "sell", r.get("fixes"))
    check("this app's own close order is never taken for an outside one",
          not any(str(x.get("client_order_id") or "").startswith("p5")
                  for x in await M._outside_orders(db, "XAUTUSD", V.CLOCK[0] - 3600, fresh=True)))

    section("S5. Both at once: a hand short on one side, a trade on the other")
    db = scene()
    M.D.hand("BTCUSD", "sell", 5, reduce_only=False, price=69000.0)   # the owner's own short of 5 ...
    V.advance(5)
    b = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None)     # ... then a long here (and in the Premium 7 book)
    await V.cyc(db)
    check("account -3 (hand -5, trades +2)", pos(BTC) == -3 and net(db, "BTCUSD") == 2, (pos(BTC), net(db, "BTCUSD")))
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("split: none held, 2 unheld longs (bookable), 3 unmanaged shorts (a reduce-only buy of 3)",
          rb and rb["held"] == 0 and rb["unheld"] == 2 and rb["unheld_side"] == 1 and rb["unmanaged"] == 3
          and rb["close"] == {"side": "buy", "size": 3, "reduce_only": True} and all(x["bookable"] for x in rb["book"]), rb)
    rc = await M.close_trade(b, WORDS, desk="crypto")
    check("Close now refused: its sell would grow the short instead of closing anything", not rc.get("ok")
          and rc.get("not_held"), rc)
    r = await M.close_unmanaged("BTCUSD", 3, WORDS)
    check("close the 3 on Delta: a reduce-only buy of 3; account 0", r.get("ok") and pos(BTC) == 0, (r, pos(BTC)))
    ra = await M.book_all_closed("BTCUSD", WORDS)
    check("then Delta holds none: book all books both longs (both desks)", ra.get("ok") and ra.get("n") == 2
          and net(db, "BTCUSD") == 0, ra)

    section("S6. Nothing is decided while a trade on the product is being entered or closed")
    db = scene()
    a = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)
    await V.cyc(db)
    M.D.hand("BTCUSD", "buy", 2, price=68500.0)
    db.live_crypto_trades.docs.append({"_id": "x-entering", "mode": "live", "status": "entering", "product": "BTCUSD",
                                       "side": -1, "contracts": 1, "acct": "TH-04", "mkt": "BTCUSD", "protect": "own",
                                       "created_at": V.CLOCK[0] - 5, "updated_at": V.CLOCK[0] - 5})
    sent, calls = len(M.D.orders), len(M.D.calls)
    rs = [await M.book_closed(a, WORDS, desk="crypto"), await M.book_all_closed("BTCUSD", WORDS),
          await M.close_unmanaged("BTCUSD", 1, WORDS)]
    check("book, book all and close on Delta all refused, naming the trade in flight",
          all(not x.get("ok") and "TH-04" in (x.get("why") or "") and "right now" in (x.get("why") or "") for x in rs), rs)
    check("... with nothing sent or cancelled", len(M.D.orders) == sent
          and not any(c[0] in ("POST", "DELETE") for c in M.D.calls[calls:]))
    db.live_crypto_trades.docs[-1]["status"] = "skipped"
    r = await M.book_closed(a, WORDS, desk="crypto")
    check("once it has settled, the booking goes through", r.get("ok"), r)

    section("S7. A leg filled after the hand close: not booked; the desk books that close itself")
    db = scene()
    a = V.paper(db, "TH-04", "BTCUSD", -1, 69000.0, 69400.0, None)
    await V.cyc(db)
    M.D.hand("BTCUSD", "buy", 1, price=68500.0)
    M.D.set_price("BTCUSD", 69450.0)                     # through its stop: the stop (a buy) fills, opening a long
    check("the stop filled: the account is now +1 with the trade still open here", pos(BTC) == 1
          and tr(db, "live_crypto_trades", a)["status"] == "open", pos(BTC))
    r = await M.book_closed(a, WORDS, desk="crypto")
    check("booking refused: its stop has filled, the desk books that", not r.get("ok") and "has filled" in (r.get("why") or ""), r)
    V.advance(20)
    await V.cyc(db)
    t = tr(db, "live_crypto_trades", a)
    check("the next pass closes it at the stop's fill (venue stop)", t["status"] == "closed"
          and "stop" in (t.get("close_reason") or ""), (t.get("status"), t.get("close_reason")))
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("the account's +1 is now unmanaged, closed with a reduce-only sell", rb and rb["unmanaged"] == 1
          and rb["close"]["side"] == "sell", rb)

    section("S8. Both sides open, Delta flat: one at a time stalls, book all does not")
    db = scene()
    await M.set_pick("TH-05|BTCUSD", contracts=2, confirm=WORDS, desk="crypto")
    l2 = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None)
    s1 = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None, ago=45)
    db.live_pbtc_state.docs[0]["mode"] = "off"            # the bitcoin desk only, for this one
    await V.cyc(db)
    check("set up: a long of 2 and a short of 1 on the bitcoin desk; account +1", net(db, "BTCUSD") == 1 and pos(BTC) == 1,
          (net(db, "BTCUSD"), pos(BTC)))
    M.D.hand("BTCUSD", "sell", 1, price=69100.0)
    r1 = await M.book_closed(l2, WORDS, desk="crypto")
    r2 = await M.book_closed(s1, WORDS, desk="crypto")
    check("one at a time: the long of 2 would pass the account (gap 1), the short moves the wrong way: both refused",
          not r1.get("ok") and not r2.get("ok"), (r1.get("why"), r2.get("why")))
    ra = await M.book_all_closed("BTCUSD", WORDS)
    check("book all: both booked at the hand sell's price; account and trades both 0", ra.get("ok") and ra.get("n") == 2
          and net(db, "BTCUSD") == 0 == pos(BTC) and all(tr(db, "live_crypto_trades", i)["exit_price"] == 69100.0
                                                          for i in (l2, s1)), ra)
    hs = M.D.hand_orders[-1]
    tl, ts = tr(db, "live_crypto_trades", l2), tr(db, "live_crypto_trades", s1)
    check("one price for both sides; the hand sell's commission is the long's exit fee, the short (netted) paid none",
          abs(tl["exit_fee"] - float(hs["paid_commission"])) < 1e-6 and ts["exit_fee"] == 0.0
          and "one price for every trade" in (tl.get("exit_basis") or ""), (tl.get("exit_fee"), ts.get("exit_fee")))

    section("S9. The PIN, when the server requires one")
    M.REQUIRE_PIN = True
    db = scene(gold=True)
    a = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)
    await V.cyc(db)
    M.D.hand("BTCUSD", "buy", 2, price=68500.0)
    M.D.hand("XAUTUSD", "buy", 3, reduce_only=False)
    rs = [await M.book_closed(a, WORDS, "0000", desk="crypto"), await M.book_all_closed("BTCUSD", WORDS, "0000"),
          await M.close_unmanaged("XAUTUSD", 3, WORDS, "0000")]
    check("a wrong PIN refused for all three", all(not x.get("ok") and "wrong PIN" in (x.get("why") or "") for x in rs), rs)
    r = await M.book_closed(a, WORDS, V.PIN, desk="crypto")
    r2 = await M.close_unmanaged("XAUTUSD", 3, WORDS, V.PIN)
    check("the right PIN taken", r.get("ok") and r2.get("ok"), (r, r2))
    M.REQUIRE_PIN = False

    section("S10. No outside order on Delta: booked at the market price, said so")
    db = scene()
    a = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)
    db.live_pbtc_state.docs[0]["mode"] = "off"
    await V.cyc(db)
    M.D.pos.pop(BTC, None)                                 # gone from the account with no order found (say, Delta's own)
    r = await M.book_closed(a, WORDS, desk="crypto")
    t = tr(db, "live_crypto_trades", a)
    check("booked at the ask (what a short's close would pay now), the basis says no order was found",
          r.get("ok") and t["exit_price"] == M.D.ask("BTCUSD") and "no order on Delta" in (t.get("exit_basis") or ""), r)
    M.D.fail["history"] = "definite"
    b = V.paper(db, "TH-04", "BTCUSD", -1, 69000.0, 69400.0, None)
    await V.cyc(db)
    M.D.pos.pop(BTC, None)
    r = await M.book_closed(b, WORDS, desk="crypto")
    check("Delta's history unreadable: still booked, at the market price", r.get("ok")
          and tr(db, "live_crypto_trades", b)["exit_price"] == M.D.ask("BTCUSD"), r)
    r = await books(db)
    check("the page's report survives an unreadable history", isinstance(r.get("rows"), list), r)
    M.D.fail.pop("history")

    section("S11. Gold with stops the app watches: nothing to cancel, booked")
    db = scene(gold=True)
    keep = (M.STOP_SLOTS,)
    M.STOP_SLOTS = 0                                       # every stop watched by this server, none resting on Delta
    g = V.paper(db, "YT-14", "XAUUSD", -1, 3885.0, 3900.0, 3860.0)
    await V.cyc(db)
    t = tr(db, "live_delta_trades", g)
    check("set up: a gold short with its stop and target both watched by the app", t and t["status"] == "open"
          and (t.get("legs") or {}).get("stop_app") and not (t.get("legs") or {}).get("stop_id"), t and t.get("legs"))
    M.D.hand("XAUTUSD", "buy", 1, price=3870.0)
    calls = len(M.D.calls)
    r = await M.book_closed(g, WORDS, desk="gold")
    check("booked at the hand buy, no order cancelled (none rested)", r.get("ok")
          and tr(db, "live_delta_trades", g)["exit_price"] == 3870.0
          and not any(c == ("DELETE", "/v2/orders") for c in M.D.calls[calls:]), r)
    M.STOP_SLOTS = keep[0]

    section("S12. The routes")
    paths = {(next(iter(x.methods)), x.path) for x in R.router.routes}
    for m, p in (("POST", "/api/premium-paper/live/desk/{desk}/book-closed"), ("GET", "/api/premium-paper/live/books"),
                 ("POST", "/api/premium-paper/live/books/close"), ("POST", "/api/premium-paper/live/books/book-all")):
        check(f"{m} {p} is routed", (m, p) in paths)
    db = scene()
    a = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)
    db.live_pbtc_state.docs[0]["mode"] = "off"
    await V.cyc(db)
    M.D.hand("BTCUSD", "buy", 1, price=68000.0)
    r = await R.live_desk_book_closed("crypto", {"id": a, "confirm": WORDS})
    check("through the route: booked, with the desk's status for the page", r.get("ok") and r.get("closed")
          and r.get("status", {}).get("desk") == "crypto", {k: r.get(k) for k in ("ok", "closed", "why")})
    r = await R.live_books()
    check("GET /live/books: the report", isinstance(r.get("rows"), list) and r.get("actions") is True)
    M.D.hand("BTCUSD", "buy", 2, reduce_only=False)
    r = await R.live_books_close({"product": "BTCUSD", "size": 2, "confirm": WORDS})
    check("through the route: closed on Delta, with the fresh report", r.get("ok") and isinstance(r.get("books"), dict), r)
    r = await R.live_books_book_all({"product": "BTCUSD"})
    check("through the route without the words: refused", not r.get("ok") and "REAL MONEY" in (r.get("why") or ""), r)
    try:
        await R.live_desk_book_closed("nodesk", {"id": a, "confirm": WORDS})
        check("an unknown desk is 404", False)
    except HTTPException as exc:
        check("an unknown desk is 404", exc.status_code == 404, exc.status_code)

    section("S13. Delta's order history: paged back by end_time, exact microseconds, no repeats")
    check("_iso_us is exact to the microsecond", DR._iso_us("2026-12-03T14:21:53.842640Z") == 1796307713842640
          and DR._iso_us("bad") is None and DR._iso_us(None) is None, DR._iso_us("2026-12-03T14:21:53.842640Z"))

    class Paged(DR.Delta):
        def __init__(self, n):
            super().__init__()
            base = 1796300000000000
            self.rows = [{"id": i + 1, "product_id": 1, "side": "buy", "size": 1, "unfilled_size": 0, "state": "closed",
                          "average_fill_price": "1", "paid_commission": "0", "client_order_id": None,
                          "created_at": datetime.fromtimestamp((base + i * 1000) / 1e6, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")}
                         for i in range(n)]
            self.asks = []

        async def request(self, method, path, body=None, signed=True):
            q = dict(kv.split("=") for kv in path.split("?")[1].split("&"))
            self.asks.append(q)
            lo, hi, n = int(q["start_time"]), int(q.get("end_time", 10 ** 20)), int(q["page_size"])
            rows = [r for r in self.rows if lo <= DR._iso_us(r["created_at"]) <= hi]
            return sorted(rows, key=lambda r: -DR._iso_us(r["created_at"]))[:n]

    p = Paged(1200)
    got = await p.order_history(1, 0, pages=4, page_size=500)
    check("1,200 orders in three pages of 500, all read once, newest first", len(got) == 1200 and len(p.asks) == 3
          and len({o["id"] for o in got}) == 1200 and got[0]["id"] == "1200" and got[-1]["id"] == "1", (len(got), len(p.asks)))
    check("each page after the first asks below the oldest read", "end_time" not in p.asks[0]
          and int(p.asks[1]["end_time"]) == DR._iso_us(p.rows[700]["created_at"]) - 1, p.asks[1])
    p = Paged(1200)
    got = await p.order_history(1, 0, pages=2, page_size=500)
    check("at most `pages` pages", len(got) == 1000 and len(p.asks) == 2, (len(got), len(p.asks)))
    check("each order's time in seconds", abs(got[0]["at"] - (1796300000000000 + 1199 * 1000) / 1e6) < 1e-6, got[0].get("at"))

    section("S14. The same night: TL-03's paper exit bought 2 on a flat account, TD-02 entered: TH-04 hidden, listed as maybe")
    db = scene()
    tl3 = V.paper(db, "TL-03", "BTCUSD", -1, 69000.0, 69400.0, None)       # the bitcoin desk and the Premium 7 book
    th4 = V.paper(db, "TH-04", "BTCUSD", -1, 69000.0, 69500.0, None, ago=40)
    await V.cyc(db)
    V.advance(600)
    hb = M.D.hand("BTCUSD", "buy", 3, price=52829.5)                       # 19:51: everything closed by hand on Delta
    V.advance(600)
    V.close_paper(db, tl3, "exit_signal", 53850.0)                          # 21:02: TL-03's strategy exits ...
    td2 = V.paper(db, "TD-02", "BTCUSD", 1, 53850.0, 52460.0, None, ago=5)  # ... and TD-02 enters long on both books
    await V.cyc(db)
    check("as on the box: TL-03's two closes BOUGHT 2 on the flat account, TD-02 two longs: account +4, trades +1",
          pos(BTC) == 4 and net(db, "BTCUSD") == 1 and all(tr(db, c, tl3)["status"] == "closed"
                                                            for c in ("live_crypto_trades", "live_pbtc_trades")),
          (pos(BTC), net(db, "BTCUSD")))
    r = await books(db)
    V.advance(31)
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("the split alone hides TH-04 (unheld 0, unmanaged 3) ...", rb and rb["unheld"] == 0 and rb["unmanaged"] == 3, rb)
    check("... but the history shows the 19:51 buy after it opened: TH-04 listed as maybe, the only one bookable",
          rb and rb.get("maybe") is True and [x["acct"] for x in rb["book"] if x["bookable"]] == ["TH-04"]
          and not any(x["bookable"] for x in rb["book"] if x["acct"] == "TD-02") and str(rb["outside"]["id"]) == str(hb["id"])
          and not any(x["side_unheld"] for x in rb["book"]), rb and rb.get("book"))
    calls = M.D.hist_calls
    await M._outside_orders(db, "BTCUSD", V.CLOCK[0] - 60, pages=1)
    check("the page's one-page read is reused for another one-page read from later on", M.D.hist_calls == calls, M.D.hist_calls - calls)
    await M._outside_orders(db, "BTCUSD", V.CLOCK[0] - 60)
    check("... but not for a full one (four pages)", M.D.hist_calls == calls + 1, M.D.hist_calls - calls)
    rk = await M.book_closed(th4, WORDS, desk="crypto")
    t = tr(db, "live_crypto_trades", th4)
    check("TH-04 booked closed at the 19:51 buy (52829.5), no order sent", rk.get("ok") and t["exit_price"] == 52829.5
          and t["close_reason"] == M.OUTSIDE_CLOSE and pos(BTC) == 4, (rk.get("why"), t.get("exit_price")))
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("then 2 on Delta are owned by no trade: a reduce-only sell of 2, no booking list", rb and rb["unmanaged"] == 2
          and rb["close"]["size"] == 2 and not rb.get("book"), rb)
    rc = await M.close_unmanaged("BTCUSD", 2, WORDS)
    r = await books(db)
    check("closed on Delta: the account holds TD-02's two, the trades say +2; nothing left to match",
          rc.get("ok") and pos(BTC) == 2 == net(db, "BTCUSD") and row_of(r, "BTCUSD") is None, (rc, pos(BTC), net(db, "BTCUSD")))

    section("S15. No evidence, no suspect: longs bought by hand BEFORE a short opened leave the short alone")
    db = scene()
    db.live_pbtc_state.docs[0]["mode"] = "off"
    M.D.hand("BTCUSD", "buy", 3, reduce_only=False, price=69000.0)       # the owner's own longs first ...
    V.advance(60)
    s4 = V.paper(db, "TH-04", "BTCUSD", -1, 69000.0, 69500.0, None)       # ... then a short and a long here
    l1 = V.paper(db, "TD-02", "BTCUSD", 1, 69000.0, 68600.0, None, ago=20)
    await V.cyc(db)
    V.advance(31)
    r = await books(db)
    r = await books(db)
    rb = row_of(r, "BTCUSD")
    check("account +3, trades 0: 3 unmanaged, and TH-04 (bookable by the rule) is NOT listed: no outside order after it",
          rb and pos(BTC) == 3 and net(db, "BTCUSD") == 0 and rb["unmanaged"] == 3 and not rb.get("book")
          and not rb.get("maybe"), rb)
    check("a direct call may still book it (the rule allows it; the page just does not suggest it)",
          M._bookable(3, 0, -1, 1) and tr(db, "live_crypto_trades", s4)["status"] == "open"
          and tr(db, "live_crypto_trades", l1)["status"] == "open")

    section("S16. The owner's 4 Dec case: Delta longer than gold trades that net short, nothing closed there: sell the gap")
    db = scene(gold=True)
    M.D.hand("XAUTUSD", "buy", 2, reduce_only=False, price=3885.0)    # contracts no trade owns, from before (since 1 Dec)
    V.advance(120)
    ids = [V.paper(db, a, m, -1, 3885.0, 3900.0, 3860.0, ago=30 + i) for i, (a, m) in
           enumerate((("DR-01", "XAUTUSD"), ("TL-04", "XAUTUSD"), ("DT-01", "XAUTUSD"), ("RU-02", "XAUTUSD")))]
    lg = V.paper(db, "YT-14", "XAUUSD", 1, 3885.0, 3870.0, 3910.0, ago=25)
    await V.cyc(db)
    check("set up: four gold shorts and one long open here (net -3), the account -1 (two longs no trade owns)",
          net(db, "XAUTUSD") == -3 and pos(GOLD) == -1
          and all(tr(db, "live_delta_trades", i)["status"] == "open" for i in ids + [lg]), (net(db, "XAUTUSD"), pos(GOLD)))
    r = await books(db)
    V.advance(31)
    r = await books(db)
    rg = row_of(r, "XAUTUSD")
    check("the row: account -1, trades -3 - by the nets alone 2 shorts 'unheld', nothing unmanaged, no close order",
          rg and rg["show"] and rg["account"] == -1 and rg["trades"] == -3 and rg["unheld"] == 2
          and rg["unheld_side"] == -1 and rg["unmanaged"] == 0 and "close" not in rg, rg)
    check("but no order on Delta closed them: the history was read, nothing found",
          rg and rg.get("history_read") is True and rg.get("outside") is None, rg and (rg.get("history_read"), rg.get("outside")))
    check("the order that matches them: sell 2, NOT reduce-only (it adds to the short the trades hold)",
          rg and rg.get("match") == {"side": "sell", "size": 2, "reduce_only": False}, rg and rg.get("match"))
    check("the shorts are bookable by the rule, the long is not (the page lists only the bookable ones)",
          rg and sorted((x["side"], x["bookable"]) for x in rg["book"]) == [(-1, True)] * 4 + [(1, False)], rg and rg["book"])
    check("the server says it can send it", r.get("match") is True
          and (await M.status("gold"))["limits"].get("match_account") is True)
    sent = len(M.D.orders)
    for args, frag in ((("XAUTUSD", "sell", 3, WORDS), "now sell 2"), (("XAUTUSD", "buy", 2, WORDS), "now sell 2"),
                       (("XAUTUSD", "sell", 2, "no"), "REAL MONEY"), (("XAUUSD", "sell", 2, WORDS), "not a product"),
                       (("XAUTUSD", "hold", 2, WORDS), "buy or sell"), (("XAUTUSD", "sell", 0, WORDS), "At least 1"),
                       (("XAUTUSD", "sell", "x", WORDS), "whole number")):
        rr = await M.match_account(*args)
        check(f"refused, nothing sent: {frag}", not rr.get("ok") and frag in (rr.get("why") or "")
              and len(M.D.orders) == sent, rr)
    cfg0 = dict(V.st_of(db, "gold").get("pick_cfg") or {})
    stops0, calls0 = len(M.D.stop_orders), len(M.D.calls)
    rr = await M.match_account("xautusd", "SELL", 2, " real money ")
    o = M.D.orders[sent:]
    check("matched: ONE market sell of 2, not reduce-only, with this app's client id", rr.get("ok") and rr.get("filled") == 2
          and len(o) == 1 and o[0]["side"] == "sell" and o[0]["size"] == 2 and not o[0].get("reduce_only")
          and o[0]["product_id"] == GOLD and str(o[0].get("client_order_id") or "").startswith("p5"), (rr, o))
    check("the account now holds what the trades hold (-3); every trade still open",
          pos(GOLD) == -3 == net(db, "XAUTUSD") and rr.get("account_after") == -3
          and all(tr(db, "live_delta_trades", i)["status"] == "open" for i in ids + [lg]),
          (pos(GOLD), net(db, "XAUTUSD"), rr.get("account_after")))
    check("no leg placed or cancelled, no switch or lots changed, the desk live", len(M.D.stop_orders) == stops0
          and not any(c == ("DELETE", "/v2/orders") for c in M.D.calls[calls0:])
          and dict(V.st_of(db, "gold").get("pick_cfg") or {}) == cfg0 and V.st_of(db, "gold").get("mode") == "live")
    r = await books(db)
    f0 = (r.get("fixes") or [{}])[0]
    check("no gold row now; the list has the match with its fill, side and the numbers before",
          row_of(r, "XAUTUSD") is None and f0.get("kind") == "matched_on_delta" and f0.get("filled") == 2
          and f0.get("side") == "sell" and f0.get("reduce_only") is False and f0.get("account") == -1
          and f0.get("trades") == -3, f0)
    rr = await M.match_account("XAUTUSD", "sell", 2, WORDS)
    check("again: refused, they already match; nothing sent", not rr.get("ok") and "already matches" in (rr.get("why") or "")
          and len(M.D.orders) == sent + 1, rr)
    check("this app's own match order is never taken for an outside one",
          not any(str(x.get("client_order_id") or "").startswith("p5")
                  for x in await M._outside_orders(db, "XAUTUSD", V.CLOCK[0] - 3600, fresh=True)))
    await V.cyc(db)
    check("the desk's next pass counts no mismatch", int(V.st_of(db, "gold").get("mismatch_checks") or 0) == 0,
          V.st_of(db, "gold").get("mismatch"))
    V.close_paper(db, ids[0], "target", 3860.0)
    V.advance(5)
    await V.cyc(db)
    check("a short's strategy exits: closed with a buy of 1, and the account still equals the trades (-2)",
          tr(db, "live_delta_trades", ids[0])["status"] == "closed" and pos(GOLD) == -2 == net(db, "XAUTUSD"),
          (tr(db, "live_delta_trades", ids[0])["status"], pos(GOLD), net(db, "XAUTUSD")))

    section("S17. Matching: reduce-only when it only reduces, across zero a plain order, never while a trade is in flight")
    db = scene(gold=True)
    V.paper(db, "RU-02", "XAUTUSD", 1, 3885.0, 3872.0, 3905.0)
    await V.cyc(db)
    M.D.hand("XAUTUSD", "buy", 4, reduce_only=False)                  # account +5, the trades +1
    r = await books(db)
    rg = row_of(r, "XAUTUSD")
    check("account +5, trades +1: the match is close_unmanaged's own order, a reduce-only sell of 4",
          rg and rg["match"] == {"side": "sell", "size": 4, "reduce_only": True}
          and rg["close"] == {"side": "sell", "size": 4, "reduce_only": True}, rg)
    sent = len(M.D.orders)
    rr = await M.match_account("XAUTUSD", "sell", 4, WORDS)
    check("sent reduce-only; the account +1 = the trades", rr.get("ok") and M.D.orders[sent].get("reduce_only") is True
          and pos(GOLD) == 1 == net(db, "XAUTUSD"), (rr, pos(GOLD)))
    M.D.hand("XAUTUSD", "sell", 4, reduce_only=False)                 # account -3, the trades +1: across zero
    r = await books(db)
    rg = row_of(r, "XAUTUSD")
    check("account -3, trades +1: buy 4, not reduce-only (3 close the short, 1 opens the trade's long)",
          rg and rg["match"] == {"side": "buy", "size": 4, "reduce_only": False}, rg and rg.get("match"))
    db.live_delta_trades.docs.append({"_id": "x-closing", "mode": "live", "status": "closing", "product": "XAUTUSD",
                                      "side": 1, "contracts": 1, "acct": "DR-01", "mkt": "XAUTUSD", "protect": "own",
                                      "created_at": V.CLOCK[0], "updated_at": V.CLOCK[0]})
    sent = len(M.D.orders)
    rr = await M.match_account("XAUTUSD", "buy", 4, WORDS)
    check("a trade closing on the product right now: refused, nothing sent", not rr.get("ok")
          and "right now" in (rr.get("why") or "") and len(M.D.orders) == sent, rr)
    db.live_delta_trades.docs[:] = [d for d in db.live_delta_trades.docs if d["_id"] != "x-closing"]
    M.D.fail["market"] = "ambiguous"
    rr = await M.match_account("XAUTUSD", "buy", 4, WORDS)
    M.D.fail.pop("market")
    check("Delta's answer lost but the order went through: found by its client id, matched",
          rr.get("ok") and rr.get("filled") == 4 and pos(GOLD) == 1 == net(db, "XAUTUSD"), (rr, pos(GOLD)))
    M.D.hand("XAUTUSD", "buy", 2, reduce_only=False)                  # account +3 against +1
    V.advance(1)                                                      # the list is newest first
    M.D.fail["market"] = "definite"
    sent = len(M.D.orders)
    rr = await M.match_account("XAUTUSD", "sell", 2, WORDS)
    M.D.fail.pop("market")
    check("Delta refuses the order: said so, the account unchanged", not rr.get("ok")
          and "refused the order" in (rr.get("why") or "") and pos(GOLD) == 3, rr)
    r = await books(db)
    check("the list shows the failed match", (r.get("fixes") or [{}])[0].get("kind") == "match_failed",
          (r.get("fixes") or [None])[0])
    M.REQUIRE_PIN = True
    rs = await M.match_account("XAUTUSD", "sell", 2, WORDS, "0000")
    check("a PIN required: a wrong one refused, nothing sent", not rs.get("ok") and "wrong PIN" in (rs.get("why") or "")
          and len(M.D.orders) == sent + 1, rs)
    rs = await M.match_account("XAUTUSD", "sell", 2, WORDS, V.PIN)
    check("the right PIN taken: account +1 = the trades", rs.get("ok") and pos(GOLD) == 1, rs)
    M.REQUIRE_PIN = False
    paths = {(next(iter(x.methods)), x.path) for x in R.router.routes}
    check("POST /api/premium-paper/live/books/match is routed", ("POST", "/api/premium-paper/live/books/match") in paths)
    M.D.hand("XAUTUSD", "sell", 3, reduce_only=False)                 # account -2 against +1
    rr = await R.live_books_match({"product": "XAUTUSD", "side": "buy", "size": 3, "confirm": WORDS})
    check("through the route: matched, with the fresh report", rr.get("ok") and isinstance(rr.get("books"), dict)
          and pos(GOLD) == 1 == net(db, "XAUTUSD"), {k: rr.get(k) for k in ("ok", "why", "filled")})
    rr = await R.live_books_match({"product": "XAUTUSD", "side": "buy", "size": 3})
    check("through the route without the words: refused", not rr.get("ok") and "REAL MONEY" in (rr.get("why") or ""), rr)
    check("the units: _match_order", M._match_order(-26, -48) == {"side": "sell", "size": 22, "reduce_only": False}
          and M._match_order(192, 170) == {"side": "sell", "size": 22, "reduce_only": True}
          and M._match_order(0, -3) == {"side": "sell", "size": 3, "reduce_only": False}
          and M._match_order(-2, 0) == {"side": "buy", "size": 2, "reduce_only": True}
          and M._match_order(5, -3) == {"side": "sell", "size": 8, "reduce_only": False}
          and M._match_order(7, 7) is None)

    finish()


if __name__ == "__main__":
    asyncio.run(main())
