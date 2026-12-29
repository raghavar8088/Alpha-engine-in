"""30 Dec 2026, two settings of the Delta options desks (delta_options_live), fields of each desk's state document, both
OFF until the owner switches them on (set_setting):

  legs_together  off | shadow | on: the legs of one trade at the same moment; a new trade goes in whole or not at all
  look_s         0 | seconds: between two passes the paper rows are looked at, news starts the next pass at once

On the fake exchange and the in-memory database of verify_delta_options.py (no network, no Mongo):

 1. OFF: one leg after another, as always; the pass comes after TICK_S; nothing new in the database
 2. a strangle: both quotes first, then both orders in the air together
 3. not enough free margin for both legs: nothing is sent, the page says the numbers; once it is there, both go in
 4. one leg refused: the other is closed again in the same pass; tried again after RETRY_S, three times, then it stays out
 5. a leg that does not fill is quoted and sent again at once; never: what was in comes out
 6. what went in cannot be closed at once: every pass goes on closing it, nothing is opened meanwhile, also with the desk OFF
 7. a calendar: the bought leg not in = the sold leg is never sent
 8. exits: both legs together; one that does not fill is sent again at once
 9. a later leg (a re-entry) refused: the position it belongs to stays
10. a copy that was half open when the setting came on: never closed by it, completed when it can be
11. the paper trade loses a leg before the copy is in: never copied by halves
12. more lots: filled in parts within the pass; not in whole = all of it out
13. an answer that was lost, a fault in one leg: what the others filled is kept
14. the look: new rows, legs and exits are news; a row that is missing for a moment, or without a size, is not
15. the switches: a step up needs the words (and the PIN), a step down never; one desk at a time; from the next pass;
    anything but a known value is OFF; a state that cannot be read: no order and no looks; the route
16. OFF while a trade is on its way: what only waited goes in the old way; what was being taken out is closed to the last
    contract and stays out; what is in stays in
17. shadow: the same orders as OFF, nothing sent or set by it; its answer on the copy; what goes wrong in it stays there

Run:  python backend/tests/delta_options/verify_legs_together.py
"""

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_delta_options as V  # noqa: E402
from verify_delta_options import (CLOCK, DBH, F, O, DeltaError, check, copy, finish, go_live, leg, section, signal, sym,  # noqa: E402
                                  tick)


class Side(V.Fake):
    """The fake exchange with an answer time: requests that are sent together overlap."""

    def __init__(self):
        super().__init__()
        self.flying = self.most = 0
        self.free = 400.0
        self.dry: dict[str, int] = {}                # symbol -> its next n orders find nobody
        self.refuse_always: dict[str, str] = {}
        self.fault: set[str] = set()                 # symbol -> its next order raises something unexpected here

    async def request(self, method, path, body=None, signed=True):
        post = method == "POST"
        self.flying += post
        self.most = max(self.most, self.flying)
        try:
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            if post:
                s = self.sym_of(body["product_id"])
                if s in self.refuse_always and not (body["side"] == "buy" and self.pos.get(body["product_id"], 0) < 0):
                    self.calls.append(f"POST refused {s}")
                    raise DeltaError(f"POST /v2/orders: HTTP 400 {self.refuse_always[s]}")
                if s in self.fault:
                    self.fault.discard(s)
                    raise KeyError("something unexpected")
                if self.dry.get(s, 0) > 0:
                    self.dry[s] -= 1
                    cap, self.fill_cap[s] = self.fill_cap.get(s), 0
                    try:
                        return await super().request(method, path, body, signed)
                    finally:
                        self.fill_cap.pop(s)
                        if cap is not None:
                            self.fill_cap[s] = cap
            return await super().request(method, path, body, signed)
        finally:
            self.flying -= post

    async def wallet(self):
        self.calls.append("wallet")
        return {"asset": "USD", "balance": 500.0, "available": self.free, "blocked": 0.0}


async def begin(how="on"):
    V.fresh()
    F["x"] = X = Side()
    O._CLIENT = X
    O._LOOK.clear()
    O._SEEN.clear()
    db = DBH["db"]
    await V.seed_accounts(db)
    for d in ("opt_crypto", "opt_gold"):
        await go_live(d)
        if how != "off":
            await put(how, desk=d)
    await signal(db, "DXB-16|BTC_OPT", "DXG-01|XAUT_OPT")
    return db, X


async def put(value, name="legs_together", desk="opt_crypto", confirm="REAL MONEY", pin=None):
    return await O.set_setting(desk, name, value, confirm, pin)


async def state(desk="opt_crypto"):
    return await getattr(DBH["db"], O.STATE).find_one({"_id": desk})


async def trade(db, X, acct="DXB-16", mkt="BTC_OPT", legs=None):
    """A paper trade as the desk writes it: every first leg has the trade's own minute."""
    t = int(CLOCK["t"] - 60)
    if legs is None:
        a, b = sym("C", "BTC", 95000, 15), sym("P", "BTC", 85000, 15)
        X.add(a, 400.0, 420.0)
        X.add(b, 380.0, 400.0)
        legs = [(a, -1), (b, -1)]
    await signal(db, f"{acct}|{mkt}")
    return await V.paper(db, acct, mkt, [leg(s, side, 400.0, t=t) for s, side in legs], t=t), [s for s, _ in legs]


def sent(X, n=0):
    return [(o["sym"], o["side"], o["filled"]) for o in X.orders[n:]]


def held(c):
    return [x["held"] for x in c["legs"]]


async def again(db, X, wait=0.0, keys=("DXB-16|BTC_OPT",)):
    tick(wait)
    await signal(db, "DXG-01|XAUT_OPT", *keys)
    n = len(X.orders)
    await O.cycle()
    return n


async def switches():
    section("15. The switches: the words, the PIN, one desk at a time, from the next pass, anything unknown is OFF")
    db, X = await begin("off")
    for v in ("shadow", "on"):
        r = await put(v, confirm=None)
        check(f"{v} without the words: refused, nothing written", not r["ok"] and "REAL MONEY" in r["why"] and "legs_together" not in await state(), r)
    r = await put("on")
    check("on with the words", r["ok"] and r["settings"] == {"legs_together": "on", "look_s": 0.0}, r)
    check("the other desk is as it was", "legs_together" not in await state("opt_gold"))
    check("the page's answer says it", (await O.status("opt_crypto"))["settings"]["legs_together"] == "on")
    log = (await state())["settings_log"]
    check("with its time in the log", [(x["name"], x["from"], x["to"], x["at"]) for x in log] == [("legs_together", "off", "on", CLOCK["t"])], log)
    check("back to shadow: no words", (await put("shadow", confirm=None))["ok"] and (await state())["legs_together"] == "shadow")
    check("up again: the words", not (await put("on", confirm="real"))["ok"] and (await state())["legs_together"] == "shadow")
    check("OFF: no words", (await put("off", confirm=None))["ok"] and (await state())["legs_together"] == "off")
    for v in (None, "", "yes", "ON!", 1, True, ["on"]):
        check(f"{v!r} is refused", not (await put(v))["ok"] and (await state())["legs_together"] == "off")
    for v in (0.5, -2, O.TICK_S, 1e9, "abc", None, True, float("nan")):
        check(f"look_s {v!r} is refused", not (await put(v, "look_s"))["ok"] and "look_s" not in await state())
    check("look_s 5 needs the words", not (await put(5, "look_s", confirm=None))["ok"] and (await put(5, "look_s"))["ok"])
    check("looking more often too", not (await put(2, "look_s", confirm=None))["ok"] and (await put(2, "look_s"))["ok"])
    check("less often does not, nor OFF", (await put(4, "look_s", confirm=None))["ok"] and (await put(0, "look_s", confirm=None))["ok"]
          and (await state())["look_s"] == 0.0)
    check("an unknown setting, an unknown desk: refused", not (await put("on", "legs"))["ok"] and not (await put("on", desk="x"))["ok"])
    from app.services import premium_live as PL
    keep = PL.REQUIRE_PIN, PL._pin_ok
    PL.REQUIRE_PIN, PL._pin_ok = True, lambda pin: pin == "1234"
    try:
        check("a PIN is required: ON without it, or a wrong one, is refused", not (await put("on"))["ok"] and not (await put("on", pin="1"))["ok"])
        check("the words are needed all the same", not (await put("on", confirm=None, pin="1234"))["ok"])
        check("with both it is ON", (await put("on", pin="1234"))["ok"] and (await state())["legs_together"] == "on")
        check("OFF needs neither", (await put("off", confirm=None))["ok"] and (await state())["legs_together"] == "off")
    finally:
        PL.REQUIRE_PIN, PL._pin_ok = keep

    check("anything but a known value counts as OFF", all(O._settings({"legs_together": v, "look_s": v}) == {"legs_together": "off", "look_s": 0.0}
          for v in (None, True, "ON", "yes", 0, -1, 0.5, 20, 1e9, float("nan"), float("inf"), ["on"], {"on": 1}, "2")))
    g1, g2 = sym("C", "XAUT", 4300, 14), sym("P", "XAUT", 4200, 14)
    X.add(g1, 9.0, 9.5)
    X.add(g2, 8.0, 8.5)
    await put("on")
    await trade(db, X, "DXG-04", "XAUT_OPT", [(g1, -1), (g2, -1)])
    await O.cycle()
    check("crypto ON: gold sends one leg after another", len(X.orders) == 2 and X.most == 1, (X.most, sent(X)))
    await trade(db, X)
    n = await again(db, X, 20)
    check("and crypto both legs together, from its next pass, no restart", len(sent(X, n)) == 2 and X.most == 2, (X.most, sent(X, n)))

    db, X = await begin()
    await put(2, "look_s")
    await O.cycle()
    p, (a, b) = await trade(db, X)
    keep = O._state

    async def unread(db, desk):
        raise RuntimeError("the database does not answer")
    O._state = unread
    try:
        await O.cycle()
    finally:
        O._state = keep
    check("a state that cannot be read: no order at all, no looks", not X.orders and not O._LOOK, (sent(X), O._LOOK))
    n = await again(db, X, 20)
    check("read again: the trade goes in whole, the looks are back", held(await copy("opt_crypto", p["_id"])) == [-1, -1]
          and X.most == 2 and list(O._LOOK) == ["opt_crypto"], sent(X, n))

    from app.api.routes import delta_options as R
    r = await R.options_desk_setting("opt_crypto", {"name": "legs_together", "value": "off"}, {})
    check("the route: OFF without words, the page's answer with it", r["ok"] and r["status"]["settings"]["legs_together"] == "off", r.get("why"))
    r = await R.options_desk_setting("opt_crypto", {"name": "legs_together", "value": "on"}, {})
    check("the route: ON without words refused", not r["ok"] and r["status"]["settings"]["legs_together"] == "off", r.get("why"))
    r = await R.options_desk_setting("opt_crypto", {"name": "legs_together", "value": "on", "confirm": "REAL MONEY"}, {})
    check("the route: ON with them", r["ok"] and r["status"]["settings"]["legs_together"] == "on", r.get("why"))
    r = await R.options_desk_setting("opt_crypto", {}, {})
    check("the route: an empty request changes nothing", not r["ok"] and r["status"]["settings"]["legs_together"] == "on", r.get("why"))


async def switched_off():
    section("16. OFF while a trade is on its way")
    for how in ("off", "shadow"):
        db, X = await begin()
        X.free = 14.0
        p, (a, b) = await trade(db, X)
        await O.cycle()
        check(f"{how}: a trade that waits for margin", not X.orders and "pair" in await copy("opt_crypto", p["_id"]))
        await put(how, confirm=None)
        X.refuse_always[b] = "insufficient_margin"
        n = await again(db, X, 20)
        c = await copy("opt_crypto", p["_id"])
        check(f"{how}: nothing of it was sent, so it goes the old way: the call in, the put refused", held(c) == [-1, 0]
              and "pair" not in c and sent(X, n) == [(a, "sell", 1)], (held(c), sent(X, n)))
        await put("on")
        n = await again(db, X, O.RETRY_S + 1)
        c = await copy("opt_crypto", p["_id"])
        check(f"{how}: ON again never closes that call", held(c) == [-1, 0] and "pair" not in c and not sent(X, n), sent(X, n))

        # one leg in, one refused, and nobody sells the call back
        db, X = await begin()
        p, (a, b) = await trade(db, X)
        X.refuse_always[b] = "insufficient_margin"
        q, order = X.tickers[a]["quotes"], X._order

        def nobody_sells(body):
            if X.sym_of(body["product_id"]) == a and body["side"] == "buy":
                q["best_ask"] = "999999"
            try:
                return order(body)
            finally:
                q["best_ask"] = "420.0"
        X._order = nobody_sells
        await O.cycle()
        check(f"{how}: the call is still in and being taken out", held(await copy("opt_crypto", p["_id"])) == [-1, 0])
        await put(how, confirm=None)
        X.refuse_always.clear()                         # the put would go in now
        O._NEXT_TRY.clear()                             # ... also after a restart
        for _ in range(3):
            n = await again(db, X, 20)
            check(f"{how}: it goes on being taken out, nothing is sold", [o[:2] for o in sent(X, n)] == [(a, "buy")], sent(X, n))
        X._order = order
        n = await again(db, X, 20)
        c, st = await copy("opt_crypto", p["_id"]), await O.status("opt_crypto")
        check(f"{how}: out to the last contract", sent(X, n) == [(a, "buy", 1)] and held(c) == [0, 0] and not any(X.pos.values())
              and not c["pair"]["undo"], (sent(X, n), c["pair"]))
        check(f"{how}: the page says why it stays out", "stays out until its paper trade closes" in str(st["waiting"].get(c["_id"])), st["waiting"])
        n = await again(db, X, 20 * O.RETRY_S)
        check(f"{how}: and it stays out", not sent(X, n) and "pair_shadow" not in await copy("opt_crypto", p["_id"]), sent(X, n))
        await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"open": False, "reason": "target"}})
        n = await again(db, X, 20)
        c = await copy("opt_crypto", p["_id"])
        check(f"{how}: closed with its paper trade, the cost booked", c["status"] == "closed" and not sent(X, n)
              and abs(c["pnl_usd"] - ((400.0 - 420.0) * 0.001 - 2 * 0.0005)) < 1e-9, (c["status"], c["pnl_usd"]))

    db, X = await begin()                               # taken out, waiting for its second try
    p, (a, b) = await trade(db, X)
    X.refuse[b] = "insufficient_margin"
    await O.cycle()
    await put("off", confirm=None)
    n = await again(db, X, O.RETRY_S + 1)
    check("OFF between two tries: no more try, no leg alone", not sent(X, n) and held(await copy("opt_crypto", p["_id"])) == [0, 0], sent(X, n))
    await put("on")
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("ON again: the second try, in whole", held(c) == [-1, -1] and c["pair"]["whole"] and c["pair"]["tries"] == 1, (held(c), c["pair"]))
    await put("off", confirm=None)
    n = await again(db, X, 20)
    check("OFF with the trade in: it stays in", not sent(X, n) and held(await copy("opt_crypto", p["_id"])) == [-1, -1])
    X.most = 0
    t = int(CLOCK["t"])
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"open": False, "reason": "target", "legs": [
        leg(s, -1, 400.0, t=p["entry_t"], exit_=300.0, exit_t=t) for s in (a, b)]}})
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("and goes out the old way, one leg after another", sent(X, n) == [(a, "buy", 1), (b, "buy", 1)] and X.most == 1
          and c["status"] == "closed", (sent(X, n), X.most))


async def shadow():
    section("17. Shadow: the same orders as OFF, its answer on the copy")

    async def story(how):
        """A trade in, a trade that finds margin for one leg only, a stop, a close: what was sent and set, what was kept."""
        db, X = await begin(how)
        p, (a, b) = await trade(db, X)
        await O.cycle()
        e, f = sym("C", "BTC", 97000, 15), sym("P", "BTC", 83000, 15)
        X.add(e, 200.0, 210.0)
        X.add(f, 190.0, 200.0)
        X.refuse_always[f] = "insufficient_margin"
        p2, _ = await trade(db, X, "DXB-73", legs=[(e, -1), (f, -1)])
        keys = ("DXB-16|BTC_OPT", "DXB-73|BTC_OPT")
        for _ in range(8):
            await again(db, X, 20, keys)
        t = int(CLOCK["t"])
        await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"legs": [
            leg(a, -1, 400.0, t=p["entry_t"], exit_=700.0, exit_t=t), leg(b, -1, 400.0, t=p["entry_t"])]}})
        await again(db, X, 20, keys)
        X.refuse_always.clear()
        await again(db, X, O.RETRY_S + 1, keys)
        await db.premium_trades.update_one({"_id": p2["_id"]}, {"$set": {"open": False, "reason": "target"}})
        await again(db, X, 20, keys)
        rows = [{k: v for k, v in c.items() if k != "pair_shadow"} for c in getattr(db, O.TRADES).docs]
        return X, [x for x in X.calls if x.startswith(("POST", "leverage"))], rows, dict(O._WAITING["opt_crypto"]), p, p2, getattr(db, O.TRADES)
    X0, calls0, rows0, wait0, *_ = await story("off")
    X1, calls1, rows1, wait1, p, p2, coll = await story("shadow")
    check("the same orders, one after another, with the same ids", X0.orders == X1.orders and len(X1.orders) == 7 and X1.most == 1, (len(X0.orders), len(X1.orders)))
    check("and nothing else sent or set at Delta", calls0 == calls1 and "leverage" in str(calls1), (len(calls0), len(calls1)))
    check("the same copies but for its answer, the same words on the page", rows0 == rows1 and wait0 == wait1, (wait0, wait1))
    s1 = (await coll.find_one({"_id": f"opt_crypto|{p['_id']}"}))["pair_shadow"]
    s2 = (await coll.find_one({"_id": f"opt_crypto|{p2['_id']}"}))["pair_shadow"]
    check("the first trade: it would have sent both legs, at these prices", s1["looks"] == 1 and s1["first"]["ok"] and s1["over"] and
          [(x["sym"][0], x["side"], x["contracts"], x["price"]) for x in s1["first"]["legs"]] == [("C", "sell", 1, 400.0), ("P", "sell", 1, 380.0)], s1)
    need = 2 * (90000 * 0.001 / 10 + 0.0001 * 90000 * 0.001 * 1.18) * 1.01
    check("the margin of both and the free money", abs(s1["first"]["need"] - need) < 1e-3 and s1["first"]["free"] == 400.0
          and s1["first"]["covered"] is True, (s1["first"], need))
    check("the second trade too: it is Delta that refuses its put", s2["looks"] == 1 and s2["first"]["ok"], s2)

    db, X = await begin("shadow")
    X.free = 14.0
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    s = c["pair_shadow"]
    check("margin for one leg only: the old way sells it", held(c) == [-1, 0] and sent(X) == [(a, "sell", 1)], sent(X))
    check("the shadow: it would have sent nothing, and why", not s["first"]["ok"] and s["first"]["covered"] is False and s["first"]["free"] == 14.0
          and abs(s["first"]["need"] - need) < 1e-3 and "not enough free margin for all 2 legs" in s["first"]["why"], s)
    st = await O.status("opt_crypto")
    check("on the page's answer: with the copy, not among what waits", st["open"][0]["pair_shadow"]["first"] == s["first"]
          and "for all 2 legs" not in str(st["waiting"]), st["waiting"])
    X.free = 5.0                                        # what is left with the call in
    await again(db, X, 20)
    check("not looked at again before a minute", (await copy("opt_crypto", p["_id"]))["pair_shadow"]["looks"] == 1)
    await again(db, X, 41)
    s = (await copy("opt_crypto", p["_id"]))["pair_shadow"]
    check("then it is: what the call holds counts as free", s["looks"] == 2 and not s["last"]["ok"] and abs(s["last"]["own"] - need / 2.02) < 1e-3
          and s["last"]["free"] == 5.0 and not s["over"], s["last"])
    X.free = 12.0
    await again(db, X, 61)
    s, t = (await copy("opt_crypto", p["_id"]))["pair_shadow"], CLOCK["t"]
    check("both would go in now: written with its time, the first look kept", s["looks"] == 3 and s["last"]["ok"] and s["last"]["covered"]
          and s["last"]["at"] == t and s["over"] and not s["first"]["ok"], s)
    await again(db, X, 61)
    check("then no more looks", (await copy("opt_crypto", p["_id"]))["pair_shadow"]["looks"] == 3)
    check("not one order of its own in all of it", sent(X) == [(a, "sell", 1)], sent(X))

    db, X = await begin("shadow")                       # the paper trade loses a leg first
    X.free = 14.0
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    await O.cycle()
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"legs": [
        leg(a, -1, 400.0, t=p["entry_t"], exit_=700.0, exit_t=int(CLOCK["t"])), leg(b, -1, 400.0, t=p["entry_t"])]}})
    await again(db, X, 61)
    s = (await copy("opt_crypto", p["_id"]))["pair_shadow"]
    check("the paper trade lost a leg first: it would never have been copied", s["over"] and not s["last"]["ok"] and "lost a leg" in s["last"]["why"], s)

    for name, how in (("never answers", "hang"), ("breaks", "raise"), ("is refused", "refuse")):
        db, X = await begin("shadow")
        p, (a, b) = await trade(db, X)

        async def wallet():
            if how == "hang":
                await asyncio.sleep(30)
            raise KeyError("wallet") if how == "raise" else DeltaError("GET /v2/wallet/balances: HTTP 429")
        X.wallet = wallet
        keep, O.SHADOW_WAIT_S, began = O.SHADOW_WAIT_S, 0.05, time.monotonic()
        try:
            await O.cycle()
        finally:
            O.SHADOW_WAIT_S = keep
            del X.wallet
        check(f"its wallet read {name}: the pass goes on after SHADOW_WAIT_S", time.monotonic() - began < 1.0, round(time.monotonic() - began, 2))
        c = await copy("opt_crypto", p["_id"])
        s = c["pair_shadow"]
        check(f"its wallet read {name}: the trade goes in all the same", held(c) == [-1, -1] and not s["first"]["ok"] and s["first"]["why"]
              and s["first"]["free"] is None and s["first"]["covered"] is None, (held(c), s["first"]))
        check("... no error counted, nothing on the page's waiting list", not (await O.status("opt_crypto"))["errors_in_row"] and not O._WAITING["opt_crypto"], O._WAITING)

    db, X = await begin("shadow")                       # the account cannot be read: no order, as always, and no second read
    p, (a, b) = await trade(db, X)
    reads = []

    async def positions():
        reads.append(1)
        raise DeltaError("GET /v2/positions/margined: HTTP 500")
    X.positions = positions
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("the account cannot be read: nothing is sent, as always; read once in the pass", not X.orders and len(reads) == 1
          and "could not be read" in c["pair_shadow"]["first"]["why"], (sent(X), len(reads), c["pair_shadow"]["first"]))

    db, X = await begin("shadow")                       # one leg, and a copy that was in before
    X.add(sym("C", "BTC", 95000, 15), 400.0, 420.0)
    p, _ = await trade(db, X, legs=[(sym("C", "BTC", 95000, 15), -1)])
    await O.cycle()
    check("a trade of one leg: nothing to say", "pair_shadow" not in await copy("opt_crypto", p["_id"]))
    db, X = await begin("off")
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    await O.cycle()
    await put("shadow")
    await again(db, X, 20)
    check("a copy that was half in before: nothing to say", "pair_shadow" not in await copy("opt_crypto", p["_id"]))


async def main():
    section("1. OFF by default: one leg after another, the pass after TICK_S")
    db, X = await begin("off")
    said = [(await O.status(d))["settings"] for d in O.DESKS]
    check("both settings are OFF on both desks", said == 2 * [{"legs_together": "off", "look_s": 0.0}], said)
    X.calls.clear()                                 # the page's own reads
    p, (a, b) = await trade(db, X)
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("both legs, never two orders in the air", held(c) == [-1, -1] and X.most == 1, (held(c), X.most))
    check("no wallet read before the orders, no word of a pair on the copy", "wallet" not in X.calls and "pair" not in c
          and "pair_shadow" not in c, c.keys())
    check("nor of a setting in the desk's state", not {"legs_together", "look_s", "settings_log"} & set(await state()), (await state()).keys())
    naps = []

    async def nap(s):
        naps.append(s)
    real, O.asyncio.sleep = asyncio.sleep, nap
    try:
        await O._rest()
    finally:
        O.asyncio.sleep = real
    check("the pass comes after TICK_S", naps == [O.TICK_S], naps)

    section("2. A strangle: both quotes first, then both orders together")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("both legs in, their orders in the air together", held(c) == [-1, -1] and X.most == 2, (held(c), X.most))
    first = next(i for i, x in enumerate(X.calls) if x == "POST /v2/orders")
    check("the wallet and both quotes were read before the first order", "wallet" in X.calls[:first] and all(
        f"GET /v2/tickers/{s}" in X.calls[:first] for s in (a, b)), X.calls[:first])
    check("both at 10x before", all(X.lev[X.pid(s)] == 10 for s in (a, b)))
    check("whole", c["pair"]["whole"] and c["pair"]["tries"] == 0, c["pair"])
    n = await again(db, X)
    check("then nothing more", not sent(X, n))

    section("3. Not enough free margin for both legs: nothing is sent")
    db, X = await begin()
    X.free = 14.0                                   # one leg needs 90,000 x 0.001 / 10 = $9 and its fee, both $18
    p, (a, b) = await trade(db, X)
    await O.cycle()
    c, st = await copy("opt_crypto", p["_id"]), await O.status("opt_crypto")
    check("no order at all", not X.orders and "POST /v2/orders" not in X.calls and held(c) == [0, 0], X.orders)
    check("the page says the numbers", any("not enough free margin for all 2 legs" in str(v) and "$14.00 free" in str(v)
                                           for v in st["waiting"].values()), st["waiting"])
    check("no error is counted for it", not st["errors_in_row"], st["errors_in_row"])
    for _ in range(5):
        n = await again(db, X, 20)
    check("nor on the next passes; it is no try", not X.orders and (await copy("opt_crypto", p["_id"]))["pair"]["tries"] == 0)
    X.free = 30.0
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("the margin is there: both go in on the next pass", held(c) == [-1, -1] and len(X.orders) == 2, sent(X))

    section("4. One leg refused: the other is closed again in the same pass; three tries, then it stays out")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    for k in range(1, 4):
        n = len(X.orders)
        if k == 1:
            await O.cycle()
        else:
            await again(db, X, O.RETRY_S + 1)
        c = await copy("opt_crypto", p["_id"])
        check(f"try {k}: the call sold and bought back at once, nothing is held", sent(X, n) == [(a, "sell", 1), (a, "buy", 1)]
              and held(c) == [0, 0] and not any(X.pos.values()), (sent(X, n), X.pos))
        n = await again(db, X, 20)
        check(f"try {k}: no order before RETRY_S", not sent(X, n), sent(X, n))
    st = await O.status("opt_crypto")
    check("the page says why", any("insufficient_margin" in str(v) and "stays out" in str(v) for v in st["waiting"].values()), st["waiting"])
    check("the desk stays ON", st["mode"] == "live")
    X.refuse_always.clear()
    n = await again(db, X, 10 * O.RETRY_S)
    check("after three tries it stays out", not sent(X, n), sent(X, n))
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"open": False, "reason": "target"}})
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    want = 3 * (400.0 - 420.0) * 0.001 - 6 * 0.0005
    check("its paper trade closed: closed, with what the tries cost", c["status"] == "closed" and not sent(X, n)
          and abs(c["pnl_usd"] - want) < 1e-9, (c["status"], c["pnl_usd"], want))
    # refused once, then not
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.refuse[b] = "insufficient_margin"
    await O.cycle()
    check("refused once: out again", held(await copy("opt_crypto", p["_id"])) == [0, 0] and not any(X.pos.values()))
    n = await again(db, X, O.RETRY_S + 1)
    c = await copy("opt_crypto", p["_id"])
    check("in whole on the second try", held(c) == [-1, -1] and c["pair"]["whole"], (held(c), c["pair"]))

    section("5. A leg that does not fill is quoted and sent again at once")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.dry[b] = 2
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("the third order of the same pass filled", held(c) == [-1, -1] and [o for o in sent(X) if o[0] == b] ==
          [(b, "sell", 0), (b, "sell", 0), (b, "sell", 1)], sent(X))
    check("a new quote before each of them", X.calls.count(f"GET /v2/tickers/{b}") >= 4, X.calls.count(f"GET /v2/tickers/{b}"))
    check("no client id twice", len({o["cid"] for o in X.orders}) == len(X.orders))
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.dry[b] = 99
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("never filled: the call is bought back in the same pass", held(c) == [0, 0] and not any(X.pos.values())
          and sent(X)[-1] == (a, "buy", 1), sent(X))

    section("6. What went in cannot be closed at once: every pass goes on, nothing is opened meanwhile")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    q = X.tickers[a]["quotes"]
    order = X._order

    def nobody_sells(body):                         # the call can be sold, nobody sells it back
        if X.sym_of(body["product_id"]) == a and body["side"] == "buy":
            q["best_ask"] = "999999"
        try:
            return order(body)
        finally:
            q["best_ask"] = "420.0"
    X._order = nobody_sells
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("the call is still held, wanted 0, being closed", held(c) == [-1, 0] and c["legs"][0]["want"] == 0 and c["pair"]["undo"], c["pair"])
    X.refuse_always.clear()
    n = await again(db, X, O.RETRY_S + 1)
    check("next pass: only buying it back is tried, nothing is sold", sent(X, n) and all(o[:2] == (a, "buy") for o in sent(X, n)), sent(X, n))
    await O.set_mode("opt_crypto", "off")
    X._order = order
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("closed as soon as somebody sells, also with the desk OFF", sent(X, n) == [(a, "buy", 1)] and held(c) == [0, 0]
          and not any(X.pos.values()) and not c["pair"]["undo"], (sent(X, n), c["pair"]))
    n = await again(db, X, O.RETRY_S + 1)
    check("the desk OFF: not opened again", not sent(X, n), sent(X, n))

    section("7. A calendar: the bought leg is not in = the sold leg is never sent")
    db, X = await begin()
    g1, g2 = sym("C", "XAUT", 4300, 14), sym("C", "XAUT", 4300, 15)
    X.add(g1, 9.0, 9.5)
    X.add(g2, 14.0, 14.6)
    X.dry[g2] = 99
    p, _ = await trade(db, X, "DXG-01", "XAUT_OPT", [(g1, -1), (g2, +1)])
    await O.cycle()
    check("nothing was sold", sent(X) and all(o[0] == g2 for o in sent(X)) and held(await copy("opt_gold", p["_id"])) == [0, 0], sent(X))
    X.dry.clear()
    n = await again(db, X, O.RETRY_S + 1, ("DXG-01|XAUT_OPT",))
    check("once it fills: bought first, then sold", sent(X, n) == [(g2, "buy", 1), (g1, "sell", 1)], sent(X, n))

    section("8. Exits: both legs together; one that does not fill is sent again at once")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    await O.cycle()
    X.most, X.dry[a] = 0, 1
    t = int(CLOCK["t"])
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"open": False, "reason": "target", "legs": [
        leg(s, -1, 400.0, t=p["entry_t"], exit_=300.0, exit_t=t) for s in (a, b)]}})
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("both bought back side by side, the call again in the same pass", X.most == 2 and sorted(sent(X, n)) ==
          sorted([(a, "buy", 0), (b, "buy", 1), (a, "buy", 1)]), (X.most, sent(X, n)))
    check("the copy closed", c["status"] == "closed" and not any(X.pos.values()), c["status"])

    db, X = await begin()
    p, (a, b) = await trade(db, X)
    await O.cycle()
    X.most, n = 0, len(X.orders)
    r = await O.close_copy("opt_crypto", f"opt_crypto|{p['_id']}", "REAL MONEY")
    check("Close now: both bought back side by side", r["status"] == "closed" and X.most == 2 and len(sent(X, n)) == 2, (r, X.most))

    section("9. A re-entry leg refused: the position it belongs to stays")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    await O.cycle()
    e = sym("C", "BTC", 96000, 15)
    X.add(e, 300.0, 310.0)
    X.refuse_always[e] = "insufficient_margin"
    t = int(CLOCK["t"])
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"legs": [
        leg(a, -1, 400.0, t=p["entry_t"], exit_=700.0, exit_t=t), leg(b, -1, 400.0, t=p["entry_t"]), leg(e, -1, 305.0, t=t)]}})
    n = await again(db, X, 20)
    c = await copy("opt_crypto", p["_id"])
    check("the stopped call bought back, the put kept, the new call waits", sent(X, n) == [(a, "buy", 1)] and held(c) == [0, -1, 0], (sent(X, n), held(c)))
    X.refuse_always.clear()
    n = await again(db, X, O.RETRY_S + 1)
    check("and goes in later", held(await copy("opt_crypto", p["_id"])) == [0, -1, -1])

    section("10. A copy that was half open when the setting came on: never closed by it, completed when it can be")
    db, X = await begin("off")
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    await O.cycle()
    check("the old way leaves one leg", held(await copy("opt_crypto", p["_id"])) == [-1, 0])
    await put("on")
    n = await again(db, X, O.RETRY_S + 1)
    c = await copy("opt_crypto", p["_id"])
    check("the setting ON: its leg is not closed", held(c) == [-1, 0] and not sent(X, n) and "pair" not in c, (held(c), sent(X, n)))
    X.refuse_always.clear()
    n = await again(db, X, O.RETRY_S + 1)
    check("the missing leg goes in when Delta takes it", held(await copy("opt_crypto", p["_id"])) == [-1, -1])

    section("11. The paper trade loses a leg before the copy is in: never copied by halves")
    db, X = await begin()
    X.free = 14.0
    p, (a, b) = await trade(db, X)
    await O.cycle()
    e = sym("C", "BTC", 96000, 15)
    X.add(e, 300.0, 310.0)
    t = int(CLOCK["t"])
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"legs": [
        leg(a, -1, 400.0, t=p["entry_t"], exit_=700.0, exit_t=t), leg(b, -1, 400.0, t=p["entry_t"]), leg(e, -1, 305.0, t=t)]}})
    X.free = 400.0
    n = await again(db, X, 20)
    check("neither the put alone nor the re-entry", not X.orders, sent(X))
    await trade(db, X, "DXB-73", legs=[(b, -1)])
    n = await again(db, X, 20, ("DXB-16|BTC_OPT", "DXB-73|BTC_OPT"))
    check("a paper trade of one leg goes in as always", sent(X, n) == [(b, "sell", 1)], sent(X, n))

    section("12. More lots: filled in parts within the pass; not in whole = all of it out")
    db, X = await begin()
    await O.set_pick("opt_crypto", "DXB-16|BTC_OPT", lots=3, confirm="REAL MONEY")
    p, (a, b) = await trade(db, X)
    X.fill_cap[b] = 1
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("3 and 1 + 1 + 1", held(c) == [-3, -3] and c["pair"]["whole"], (held(c), sent(X)))
    db, X = await begin()
    await O.set_pick("opt_crypto", "DXB-16|BTC_OPT", lots=5, confirm="REAL MONEY")
    p, (a, b) = await trade(db, X)
    X.fill_cap[b] = 1
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("5 and only 3: all of it out again", held(c) == [0, 0] and not any(X.pos.values()), (held(c), sent(X)))

    section("13. An answer that was lost, a fault in one leg")
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.lose.add(b)
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("the lost answer's fill is found by its client id: whole", held(c) == [-1, -1] and len(X.orders) == 2, sent(X))
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    X.fault.add(b)
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("a fault in the put's order: it may have got through, so it is not sent again; the call is taken back",
          held(c) == [0, 0] and not any(X.pos.values()) and sent(X) == [(a, "sell", 1), (a, "buy", 1)], (held(c), X.pos, sent(X)))
    db, X = await begin()
    p, (a, b) = await trade(db, X)
    order_ = X._order

    def through(body):                              # the put's order is carried out, then something breaks here
        o = order_(body)
        if X.sym_of(body["product_id"]) == b:
            raise KeyError("something unexpected after the order")
        return o
    X._order = through
    await O.cycle()
    X._order = order_
    check("it had got through: the call is out, the put is on the account and not on the copy", held(await copy("opt_crypto", p["_id"])) == [0, 0]
          and X.pos[X.pid(b)] == -1 and X.pos[X.pid(a)] == 0, X.pos)
    n = await again(db, X, O.RETRY_S + 1)
    st = await O.status("opt_crypto")
    check("then nothing is sent, and the page says that the account does not match", not sent(X, n) and any("Delta holds -1" in str(v) for v in st["waiting"].values())
          and any(m["symbol"] == b for m in st["mismatch"]), (sent(X, n), st["waiting"], st["mismatch"]))

    section("14. The look at the paper rows between two passes")
    db, X = await begin("off")
    await O.cycle()
    p, _ = await trade(db, X, "DXB-73", legs=[(sym("C", "BTC", 99000, 15), -1)])
    check("OFF: nothing is looked at", await O._news(db) is False and not O._LOOK and not O._SEEN)
    await db.premium_trades.delete_many({"_id": p["_id"]})
    check("2 seconds, with the words", (await put(2, "look_s"))["ok"] and (await state())["look_s"] == 2.0)
    check("not before the desk's next pass", await O._news(db) is False)
    await O.cycle()
    check("that desk only", list(O._LOOK) == ["opt_crypto"] and O._LOOK["opt_crypto"][0] == 2.0, O._LOOK)
    check("no row: no news", await O._news(db) is False)
    p, (a, b) = await trade(db, X)
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"qty": 0}})
    check("a row without a size yet is no news", await O._news(db) is False)
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"qty": 1}})
    check("a new position is", await O._news(db) is True)
    check("once", await O._news(db) is False)
    await O.cycle()
    row = await db.premium_trades.find_one({"_id": p["_id"]})
    await db.premium_trades.delete_many({"_id": p["_id"]})
    check("missing for a moment: no news", await O._news(db) is False)
    await db.premium_trades.insert_one(row)
    check("back again: no news", await O._news(db) is False)
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"legs": [
        leg(a, -1, 400.0, t=p["entry_t"], exit_=300.0, exit_t=int(CLOCK["t"])), leg(b, -1, 400.0, t=p["entry_t"])]}})
    check("a leg closed on paper is news", await O._news(db) is True and await O._news(db) is False)
    await db.premium_trades.update_one({"_id": p["_id"]}, {"$set": {"open": False, "reason": "target"}})
    check("the copied trade closed on paper is news", await O._news(db) is True and await O._news(db) is False)
    other = await V.paper(db, "DXB-50", "BTC_OPT", [leg(a, -1, 1.0)])
    check("a book that is not on the desk is none", await O._news(db) is False, other["_id"])
    g = sym("C", "XAUT", 4300, 15)
    X.add(g, 9.0, 9.5)
    pg, _ = await trade(db, X, "DXG-01", "XAUT_OPT", [(g, -1)])
    check("nor a row of the desk whose looks are OFF", await O._news(db) is False)
    await O.cycle()
    await db.premium_trades.update_one({"_id": pg["_id"]}, {"$set": {"open": False, "reason": "target"}})
    check("nor the close of what that desk has copied", (await copy("opt_gold", pg["_id"]))["status"] == "open" and await O._news(db) is False)
    naps.clear()

    async def nap2(s):
        naps.append(s)
        if len(naps) == 3:
            await trade(db, X, "DXB-73")
    O.asyncio.sleep = nap2
    try:
        await O._rest()
        check("news after 6 of the 20 seconds: the pass starts then", naps == [2.0, 2.0, 2.0], naps)
        naps.clear()
        naps += [0, 0, 0]
        await O._rest()
        check("no news: TICK_S as always", sum(naps) == O.TICK_S, naps)
        keep, O._news = O._news, lambda db: 1 / 0
        naps.clear()
        naps += [0, 0, 0]
        await O._rest()
        O._news = keep
        check("a look that fails: TICK_S as always", sum(naps) == O.TICK_S, naps)
        await put("off", "look_s", confirm=None)
        await O.cycle()
        naps.clear()
        naps += [0, 0, 0]
        await O._rest()
        check("switched OFF: one sleep of TICK_S from the next pass on", naps == [0, 0, 0, O.TICK_S] and not O._LOOK, naps)
    finally:
        O.asyncio.sleep = real

    await switches()
    await switched_off()
    await shadow()
    finish()


if __name__ == "__main__":
    asyncio.run(main())
