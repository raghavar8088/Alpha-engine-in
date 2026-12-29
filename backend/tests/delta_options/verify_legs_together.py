"""30 Dec 2026, two settings of the Delta options desks (delta_options_live), both OFF by default:

  DELTA_OPT_LEGS_TOGETHER  the legs of one trade at the same moment; a new trade goes in whole or not at all
  DELTA_OPT_LOOK_S         between two passes the paper rows are looked at, news starts the next pass at once

On the fake exchange and the in-memory database of verify_delta_options.py (no network, no Mongo):

 1. OFF: one leg after another, as always; the pass comes after TICK_S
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

Run:  python backend/tests/delta_options/verify_legs_together.py
"""

import asyncio
import sys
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


async def begin(on=True):
    V.fresh()
    F["x"] = X = Side()
    O._CLIENT = X
    O._ON.clear()
    O._SEEN.clear()
    O.LEGS_TOGETHER = on
    db = DBH["db"]
    await V.seed_accounts(db)
    await go_live("opt_crypto")
    await go_live("opt_gold")
    await signal(db, "DXB-16|BTC_OPT", "DXG-01|XAUT_OPT")
    return db, X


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


async def main():
    section("1. OFF by default: one leg after another, the pass after TICK_S")
    check("both settings are OFF unless the environment says otherwise", O.LEGS_TOGETHER is False and O.LOOK_S == 0)
    db, X = await begin(on=False)
    p, (a, b) = await trade(db, X)
    await O.cycle()
    c = await copy("opt_crypto", p["_id"])
    check("both legs, never two orders in the air", held(c) == [-1, -1] and X.most == 1, (held(c), X.most))
    check("no wallet read before the orders, no word of a pair on the copy", "wallet" not in X.calls and "pair" not in c, c.keys())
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
    db, X = await begin(on=False)
    p, (a, b) = await trade(db, X)
    X.refuse_always[b] = "insufficient_margin"
    await O.cycle()
    check("the old way leaves one leg", held(await copy("opt_crypto", p["_id"])) == [-1, 0])
    O.LEGS_TOGETHER = True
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
    db, X = await begin(on=False)
    check("no desk has passed yet: nothing to look at", await O._news(db) is False)
    await O.cycle()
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
    O.LOOK_S = 2.0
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
    finally:
        O.asyncio.sleep = real
        O.LOOK_S, O.LEGS_TOGETHER = 0.0, False
    finish()


if __name__ == "__main__":
    asyncio.run(main())
