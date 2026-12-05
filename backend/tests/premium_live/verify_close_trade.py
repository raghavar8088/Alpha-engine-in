"""2 Dec 2026, the owner: "close all the open positions of the btc strategies other than the Premium 7 book's".

One open real trade closed now, and only that one (premium_live.close_trade, POST /live/desk/{desk}/close): its own
stop and target on Delta cancelled first, only its own contracts closed at the market, the close recorded. The desk's
switch and every strategy's own switch and lots stay as they are, the other trades keep their legs, and its paper trade
is never copied again. It needs the words REAL MONEY (and the PIN when the server requires one).

Run:  python backend/tests/premium_live/verify_close_trade.py
It reuses verify_premium_live's fake exchange (FakeDelta, faked at the HTTP layer), clock and scenario helpers: no
network, no database.
"""

import asyncio
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_premium_live as V  # noqa: E402  (the fake exchange, the clock, the helpers; its main() does not run)

try:
    import fastapi  # noqa: F401
except ImportError:                                   # a stand-in, as verify_notes: decorators return the function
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

M = V.M
check, section, finish = V.check, V.section, V.finish
BTC = V.SPECS["BTCUSD"]["id"]
ETH = V.SPECS["ETHUSD"]["id"]
WORDS = "REAL MONEY"


def scene():
    """The bitcoin desk and its Premium 7 book both live (as on 2 Dec 2026), production rules."""
    db = V.fresh()
    db.live_pbtc_state.docs.append({"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                    "pin_fails": [], "products": {s: {"leverage": 10} for s in V.SPECS},
                                    "sizing": "risk"})
    return db


def mine(db, coll, acct):
    return [d for d in getattr(db, coll).docs if d.get("acct") == acct]


def pos(pid):
    return int((M.D.pos.get(pid) or {}).get("size") or 0)


def booked(db, sym):
    """Every desk's open real trades on one product, signed: what the account must hold."""
    return sum(int(d["side"]) * int(d.get("contracts") or 0)
               for c in ("live_delta_trades", "live_crypto_trades", "live_pgold_trades", "live_pbtc_trades")
               for d in getattr(db, c).docs
               if d.get("mode") == "live" and d.get("status") in ("open", "closing") and d.get("product") == sym)


async def main():
    M.STAYS_ON = True                     # production since 1 Dec 2026
    M.ONE_TRADE_A_SIGNAL = False          # these scenarios copy a shared strategy into two books, each its own, as
                                          # before 5 Dec 2026 (night); verify_premium_live section 54 pins the rule
    M.REQUIRE_PIN = False                 # the owner's production choice (15 Nov); S5 requires one
    M._read_fx = V._fake_fx

    section("S1. Close one trade on a product two other trades hold: only its own contracts, only its legs")
    db = scene()
    a = V.paper(db, "TL-03", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)      # the bitcoin desk and the Premium 7 book
    b = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68000.0, 70500.0)      # the bitcoin desk only
    await V.cyc(db)
    ta, tb = V.trade(db, a), V.trade(db, b)
    pa = next(iter(mine(db, "live_pbtc_trades", "TL-03")), None)
    check("set up: TL-03 open on both books, TH-05 open on the bitcoin desk, each with its own legs",
          ta and tb and pa and ta["status"] == tb["status"] == pa["status"] == "open"
          and (V.own_leg(ta, "stop") or {}).get("state") == "pending" and (V.own_leg(ta, "target") or {}).get("state") == "pending",
          (ta and ta.get("status"), tb and tb.get("status"), pa and pa.get("status")))
    held = pos(BTC)
    check("the account holds every open trade's contracts (TH-05 is in the Premium 7 book too: two copies)",
          held == booked(db, "BTCUSD") and len(mine(db, "live_pbtc_trades", "TH-05")) == 1, (held, booked(db, "BTCUSD")))
    cfg0 = dict(V.st_of(db, "crypto").get("pick_cfg") or {})
    sent = len(M.D.orders)
    r = await M.close_trade(a, WORDS, desk="crypto")
    ta = V.trade(db, a)
    check("closed in the same call, the reason recorded", r.get("ok") and r.get("closed") and ta["status"] == "closed"
          and ta.get("close_reason") == M.OWNER_CLOSE and r.get("pnl_usd") == ta.get("pnl_usd"), r)
    check("its stop and target on Delta cancelled", (V.own_leg(ta, "stop") or {}).get("state") == "cancelled"
          and (V.own_leg(ta, "target") or {}).get("state") == "cancelled",
          (V.own_leg(ta, "stop"), V.own_leg(ta, "target")))
    o = M.D.orders[sent:]
    check("one market order, for its own contracts only, on the side that closes it",
          len(o) == 1 and o[0]["size"] == ta["contracts"] and o[0]["side"] == "sell" and o[0]["product_id"] == BTC
          and not o[0].get("reduce_only"), o)
    check("the account now holds exactly the other trades' contracts: its own closed, nothing else",
          pos(BTC) == booked(db, "BTCUSD") == held - ta["contracts"], (pos(BTC), booked(db, "BTCUSD"), held, ta["contracts"]))
    tb, pa = V.trade(db, b), next(iter(mine(db, "live_pbtc_trades", "TL-03")))
    check("TH-05 still open with its legs resting", tb["status"] == "open"
          and (V.own_leg(tb, "stop") or {}).get("state") == "pending", tb.get("status"))
    check("the Premium 7 book's TL-03 still open with its legs resting (another desk, its own trade)",
          pa["status"] == "open" and (V.own_leg(pa, "stop") or {}).get("state") == "pending", pa.get("status"))
    check("the P&L is from the fill: (exit - entry) x contracts x 0.001 - both fees",
          abs(ta["pnl_usd"] - round((ta["exit_price"] - ta["fill"]) * ta["contracts"] * 0.001 - ta["fees"], 4)) < 1e-6,
          (ta.get("fill"), ta.get("exit_price"), ta.get("fees"), ta.get("pnl_usd")))
    sc = V.st_of(db, "crypto")
    check("the desk stays live, nothing switched, no strategy's switch or lots changed",
          sc.get("mode") == "live" and not sc.get("switched_off") and dict(sc.get("pick_cfg") or {}) == cfg0,
          (sc.get("mode"), sc.get("switched_off"), sc.get("pick_cfg")))
    V.advance(30)
    await V.cyc(db)
    V.advance(30)
    await V.cyc(db)
    check("its paper trade, still open, is never copied again: one real trade for it, the account unchanged",
          len(mine(db, "live_crypto_trades", "TL-03")) == 1 and pos(BTC) == booked(db, "BTCUSD") == held - ta["contracts"],
          (len(mine(db, "live_crypto_trades", "TL-03")), pos(BTC), booked(db, "BTCUSD")))
    r = await M.close_trade(a, WORDS, desk="crypto")
    check("pressed again: refused, already closed, no order", not r.get("ok") and "already closed" in (r.get("why") or "")
          and len(M.D.orders) == sent + 1, r)

    section("S2. The owner's case: strategies switched OFF, on bitcoin and ether; the Premium 7 book's trades untouched")
    db = scene()
    ids = {k: V.paper(db, k, mkt, side, px, stop, tgt) for k, mkt, side, px, stop, tgt in (
        ("RU-04", "BTCUSD", -1, 69000.0, 69400.0, 68300.0), ("BX-01", "ETHUSD", 1, 1690.0, 1670.0, 1730.0),
        ("BX-02", "ETHUSD", -1, 1690.0, 1710.0, 1650.0), ("TH-01", "BTCUSD", 1, 69000.0, 68650.0, 69800.0))}
    await V.cyc(db)
    for k in ("RU-04", "BX-01", "BX-02"):
        await M.set_pick(f"{k}|{'BTCUSD' if k == 'RU-04' else 'ETHUSD'}", on=False, desk="crypto")
    th1 = next(iter(mine(db, "live_pbtc_trades", "TH-01")), None)
    check("set up: four open on the bitcoin desk, TH-01 also on the Premium 7 book",
          all((V.trade(db, i) or {}).get("status") == "open" for i in ids.values()) and th1 and th1["status"] == "open",
          {k: (V.trade(db, i) or {}).get("status") for k, i in ids.items()})
    for k in ("RU-04", "BX-01", "BX-02"):
        r = await M.close_trade(ids[k], WORDS, desk="crypto")
        check(f"{k} (switched OFF) closed", r.get("ok") and r.get("closed"), r)
    th1d = V.trade(db, ids["TH-01"])
    th1 = next(iter(mine(db, "live_pbtc_trades", "TH-01")))
    check("ether flat: both ether trades closed, nothing else held there", pos(ETH) == 0, M.D.pos.get(ETH))
    check("bitcoin: only the two TH-01 trades held (the bitcoin desk's and the Premium 7 book's)",
          pos(BTC) == th1d["contracts"] + th1["contracts"] and th1d["status"] == th1["status"] == "open",
          (pos(BTC), th1d["contracts"], th1["contracts"]))
    sc = V.st_of(db, "crypto")
    check("the three stay OFF and the desk stays live", sc.get("mode") == "live" and all(
        (sc.get("pick_cfg") or {}).get(key, {}).get("on") is False for key in ("RU-04|BTCUSD", "BX-01|ETHUSD", "BX-02|ETHUSD")),
        sc.get("pick_cfg"))
    check("the Premium 7 book: still live, its TH-01 legs resting", V.st_of(db, "premium_btc").get("mode") == "live"
          and (V.own_leg(th1, "stop") or {}).get("state") == "pending", V.st_of(db, "premium_btc").get("mode"))

    section("S3. Delta refuses the market order: the trade stays closing, the next pass closes it")
    db = scene()
    c = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)
    await V.cyc(db)
    M.D.fail["market"] = "definite"
    r = await M.close_trade(c, WORDS, desk="crypto")
    t = V.trade(db, c)
    check("accepted, not closed yet: closing, with the note", r.get("ok") and not r.get("closed") and t["status"] == "closing"
          and "tries again" in (r.get("note") or ""), r)
    check("its legs were cancelled first; the desk stays live", (V.own_leg(t, "stop") or {}).get("state") == "cancelled"
          and V.st_of(db, "crypto").get("mode") == "live", V.st_of(db, "crypto").get("mode"))
    r2 = await M.close_trade(c, WORDS, desk="crypto")
    check("pressed again while closing: taken, its own reason kept", r2.get("ok") and r2.get("already_closing")
          and V.trade(db, c).get("close_reason") == M.OWNER_CLOSE, r2)
    M.D.fail.pop("market")
    V.advance(20)
    await V.cyc(db)
    t = V.trade(db, c)
    check("Delta answers again: the next pass closes it; the account holds only the Premium 7 book's copy",
          t["status"] == "closed" and pos(BTC) == booked(db, "BTCUSD") and len(mine(db, "live_pbtc_trades", "TH-05")) == 1
          and mine(db, "live_pbtc_trades", "TH-05")[0]["status"] == "open", (t.get("status"), M.D.pos.get(BTC), booked(db, "BTCUSD")))

    section("S4. A leg filled just before the press: no second close, the leg's fill booked")
    db = scene()
    d = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)
    await V.cyc(db)
    M.D.set_price("BTCUSD", 68600.0)                       # through its stop, before any pass has seen it
    sent = len(M.D.orders)
    r = await M.close_trade(d, WORDS, desk="crypto")
    t = V.trade(db, d)
    check("closed with no market order sent: the stop had closed its contracts", r.get("closed") and t["status"] == "closed"
          and len(M.D.orders) == sent, (r, M.D.orders[sent:]))
    check("its result is the stop's fill", t.get("exit_price") is not None and t["exit_price"] <= 68650.0,
          t.get("exit_price"))

    section("S5. What is refused, with nothing sent")
    db = scene()
    e = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)
    await V.cyc(db)
    sent = len(M.D.orders)
    for words in (None, "", "yes", "real"):
        r = await M.close_trade(e, words, desk="crypto")
        check(f"confirm={words!r}: refused, it needs the words REAL MONEY", not r.get("ok") and WORDS in (r.get("why") or ""), r)
    r = await M.close_trade(e, " real money ", desk="crypto")
    check("the words in any case and spacing are taken", r.get("ok") and r.get("closed"), r)
    db = scene()
    e = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)
    await V.cyc(db)
    sent = len(M.D.orders)
    r = await M.close_trade("nope", WORDS, desk="crypto")
    check("an unknown trade is refused", not r.get("ok") and "not one of this desk's trades" in (r.get("why") or ""), r)
    r = await M.close_trade(e, WORDS, desk="gold")
    check("another desk's trade is refused (each desk closes only its own)", not r.get("ok"), r)
    r = await M.close_trade("", WORDS, desk="crypto")
    check("no id: refused", not r.get("ok") and "missing" in (r.get("why") or ""), r)
    r = await M.close_trade(e, WORDS, desk="nope")
    check("an unknown desk is refused", not r.get("ok") and "unknown desk" in (r.get("why") or ""), r)
    base = {"acct": "TL-03", "mkt": "BTCUSD", "product": "BTCUSD", "side": 1, "contracts": 1, "fill": 69000.0,
            "stop": 68650.0, "created_at": V.CLOCK[0] - 60, "updated_at": V.CLOCK[0] - 60}
    db.live_crypto_trades.docs += [{**base, "_id": "x-entering", "mode": "live", "status": "entering", "protect": "own"},
                                   {**base, "_id": "x-shadow", "mode": "shadow", "status": "open"},
                                   {**base, "_id": "x-bracket", "mode": "live", "status": "open"},
                                   {**base, "_id": "x-skipped", "mode": "live", "status": "skipped"}]
    for tid, why in (("x-entering", "still being entered"), ("x-shadow", "shadow trade"),
                     ("x-bracket", "only Flatten closes it"), ("x-skipped", "not an open trade")):
        r = await M.close_trade(tid, WORDS, desk="crypto")
        check(f"{tid[2:]}: refused ({why})", not r.get("ok") and why in (r.get("why") or ""), r)
    check("the bracket trade untouched (it covers the whole position)",
          next(x for x in db.live_crypto_trades.docs if x["_id"] == "x-bracket")["status"] == "open")
    M.REQUIRE_PIN = True
    r = await M.close_trade(e, WORDS, "0000", desk="crypto")
    check("a wrong PIN, when the server requires one, is refused", not r.get("ok") and "wrong PIN" in (r.get("why") or ""), r)
    r = await M.close_trade(e, WORDS, V.PIN, desk="crypto")
    check("the right PIN is taken", r.get("ok") and r.get("closed"), r)
    M.REQUIRE_PIN = False
    check("nothing was sent for the refused ones: one order, the one with the right PIN", len(M.D.orders) == sent + 1,
          M.D.orders[sent:])

    section("S6. The route and the page's flag")
    db = scene()
    f = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, 69700.0)
    await V.cyc(db)
    s = await M.status("crypto")
    check("the status says this server closes one trade (the page shows Close now only then)",
          (s.get("limits") or {}).get("close_trade") is True, (s.get("limits") or {}).get("close_trade"))
    ep = next((x for x in R.router.routes if getattr(x, "path", "").endswith("/live/desk/{desk}/close")
               and "POST" in (getattr(x, "methods", None) or set())), None)
    check("POST /live/desk/{desk}/close is routed", ep is not None, [getattr(x, "path", "") for x in R.router.routes][-8:])
    r = await R.live_desk_close("crypto", {"id": f, "confirm": WORDS}, _user={})
    check("through the route: closed, with the desk's status for the page", r.get("ok") and r.get("closed")
          and V.trade(db, f)["status"] == "closed" and "open" in (r.get("status") or {}), {k: r.get(k) for k in ("ok", "closed", "why")})
    r = await R.live_desk_close("crypto", {"id": f}, _user={})
    check("through the route without the words: refused", not r.get("ok") and WORDS in (r.get("why") or ""), r.get("why"))
    try:
        await R.live_desk_close("nope", {"id": f, "confirm": WORDS}, _user={})
        check("an unknown desk is 404", False)
    except HTTPException as exc:
        check("an unknown desk is 404", exc.status_code == 404, exc.status_code)
    finish()


if __name__ == "__main__":
    asyncio.run(main())
