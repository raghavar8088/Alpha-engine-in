"""1 Dec 2026, the owner: "at whatever condition I want to turn it on ... let it on, rest I will take care".

A Delta desk the owner switches ON stays ON (premium_live.STAYS_ON): nothing switches it off by itself and switching on is
never refused for the account's position or for a check Delta did not answer. Every protective action still happens.

Run:  python backend/tests/premium_live/verify_stays_on.py
It reuses verify_premium_live's fake exchange (FakeDelta, faked at the HTTP layer), clock and scenario helpers: no
network, no database. verify_premium_live itself runs with PREMIUM_LIVE_STAYS_ON=0 and keeps testing the old rules.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_premium_live as V  # noqa: E402  (the fake exchange, the clock, the helpers; its main() does not run)

M = V.M
check, section, finish = V.check, V.section, V.finish
BTC = V.SPECS["BTCUSD"]["id"]
GOLD = V.SPECS["XAUTUSD"]["id"]


async def main():
    M.STAYS_ON = True
    # as verify_premium_live's early sections: both legs rest on Delta (the gold app-watched target and hybrid stop have
    # their own sections there), and the owner's production choice of no PIN except in S6
    M.APP_TARGET_PRODUCTS = frozenset()
    M.APP_STOP_PRODUCTS = frozenset()
    M.REQUIRE_PIN = False

    section("S1. The account holds gold no trade accounts for: the gold desk stays on and keeps entering")
    db = V.fresh()
    M.D.pos[GOLD] = {"size": 50, "entry": 3880.0}          # say, the owner's own gold
    g = V.paper(db, "YT-14", "XAUUSD", 1, 3885.0, 3878.0, 3899.0)
    for _ in range(4):
        await V.cyc(db)
    sg, t = V.st_of(db, "gold"), V.trade(db, g)
    check("four checks with the account 50 off: still live, never switched off",
          sg.get("mode") == "live" and not sg.get("switched_off"), (sg.get("mode"), sg.get("switched_off")))
    check("the gold signal was entered anyway: entries never wait on a mismatch",
          t is not None and t["status"] == "open", t and (t.get("status"), t.get("reason")))
    check("the page says the desk stays on, with the order that makes the account match",
          "stays on" in (sg.get("last_error") or "") and "XAUTUSD" in (sg.get("last_error") or ""), sg.get("last_error"))
    check("the mismatch is still counted for the page", int(sg.get("mismatch_checks") or 0) >= 3, sg.get("mismatch"))
    check("only the desk's own trade moved the account (the 50 untouched otherwise)",
          t is not None and M.D.pos[GOLD]["size"] == 50 + t["contracts"], M.D.pos.get(GOLD))

    section("S2. Delta fails again and again: the errors are counted and shown, the desk stays on")
    db = V.fresh()
    M.D.fail["positions"] = "definite"
    for _ in range(4):
        await V.cyc(db)
    sc = V.st_of(db, "crypto")
    check("4 failed reads in a row: still live, never switched off",
          sc.get("mode") == "live" and int(sc.get("errors_in_row") or 0) >= 3 and not sc.get("switched_off"),
          (sc.get("mode"), sc.get("errors_in_row"), sc.get("switched_off")))
    check("the last error is on the page", "positions" in (sc.get("last_error") or ""), sc.get("last_error"))
    M.D.fail.pop("positions")
    t1 = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None, ago=10)
    await V.cyc(db)
    check("Delta answers again: the next signal is taken", (V.trade(db, t1) or {}).get("status") == "open",
          (V.trade(db, t1) or {}).get("reason"))

    section("S3. Delta refuses a trade's stop: the trade is still closed at once, the desk stays on")
    db = V.fresh()
    M.D.fail["stop_order"] = "definite"
    t8 = V.paper(db, "TH-01", "BTCUSD", 1, 69000.0, 68650.0, None)
    await V.cyc(db)
    t, sc = V.trade(db, t8), V.st_of(db, "crypto")
    check("closed in the same pass, never left unprotected", BTC not in M.D.pos and t["status"] == "closed"
          and "stop or target refused" in (t.get("close_reason") or ""), t.get("close_reason"))
    check("the desk stays on and the page says why", sc.get("mode") == "live" and not sc.get("switched_off")
          and "stays on" in (sc.get("last_error") or ""), (sc.get("mode"), sc.get("last_error")))
    M.D.fail.pop("stop_order")
    t9 = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None, ago=10)
    await V.cyc(db)
    check("the next signal is taken as usual, with its own stop", (V.trade(db, t9) or {}).get("status") == "open"
          and (V.own_leg(V.trade(db, t9), "stop") or {}).get("state") == "pending", (V.trade(db, t9) or {}).get("reason"))
    db = V.fresh(gold=3885.0)
    M.D.fail["stop_order_after"] = 1                       # the stop goes through, the target is refused
    t8b = V.paper(db, "DR-01", "XAUTUSD", 1, 3885.0, 3880.0, 3895.0)
    await V.cyc(db)
    t = V.trade(db, t8b)
    check("a target refused after its stop: the stop cancelled, the trade closed at once, the gold desk still live",
          t["status"] == "closed" and (V.own_leg(t, "stop") or {}).get("state") == "cancelled" and GOLD not in M.D.pos
          and V.st_of(db, "gold").get("mode") == "live", (t.get("status"), V.st_of(db, "gold").get("mode")))

    section("S4. Switching on while the account differs from the trades: switched on, the fix in the warning")
    db = V.fresh(mode="off")
    M.D.pos[BTC] = {"size": 3, "entry": 69000.0}
    r = await M.set_mode("live", V.PIN, "REAL MONEY", desk="crypto")
    sc = V.st_of(db, "crypto")
    check("switched on", r.get("ok") and r.get("mode") == "live" and sc.get("mode") == "live", r)
    check("the warning names the gap and the order that makes it match",
          any("BTCUSD: the account holds +3 contracts" in w for w in r.get("warnings") or [])
          and "switched on by the owner" in (sc.get("last_error") or ""), r.get("warnings"))
    check("leverage still set to 10x on the way", (r.get("leverage") or {}).get("BTCUSD") == 10, r.get("leverage"))
    M.D.pos.pop(BTC)

    section("S5. Switching on while Delta does not answer: switched on; nothing trades at a leverage not confirmed")
    db = V.fresh(mode="off")
    M.D.fail["positions"] = "definite"
    r = await M.set_mode("live", V.PIN, "REAL MONEY", desk="crypto")
    check("switched on, with the reason in the warning", r.get("ok") and V.st_of(db, "crypto").get("mode") == "live"
          and any("did not answer" in w for w in r.get("warnings") or []), r)
    M.D.fail.pop("positions")

    section("S6. What still refuses: a wrong PIN (when the server requires one) and a missing REAL MONEY; the owner's OFF")
    db = V.fresh(mode="off")
    M.REQUIRE_PIN = True
    r = await M.set_mode("live", "0000", "REAL MONEY", desk="crypto")
    check("a wrong PIN is refused", not r.get("ok") and "wrong PIN" in (r.get("why") or ""), r)
    M.REQUIRE_PIN = False
    r = await M.set_mode("live", V.PIN, "yes", desk="crypto")
    check("without the words REAL MONEY it is refused", not r.get("ok") and "REAL MONEY" in (r.get("why") or ""), r)
    db = V.fresh()
    r = await M.set_mode("off", desk="crypto")
    check("the owner's OFF switches the desk off", r.get("ok") and V.st_of(db, "crypto").get("mode") == "off", r)

    section("S8. The page's caution: the account against every desk's trades, whatever the desks' modes (read only)")
    db = V.fresh(mode="off")
    M._BOOKS.update(at=0.0, out=None, seen={})
    r = await M.books_report(db)
    check("account and trades both flat: nothing to show", r["ok"] and not r["rows"], r)
    M.D.pos[GOLD] = {"size": -1, "entry": 3880.0}          # Delta holds -1 XAUTUSD ...
    for tid, side, n in (("g1", -1, 12), ("g2", -1, 10)):   # ... and the gold desk's records say -22 (two shorts)
        db.live_delta_trades.docs.append({"_id": tid, "mode": "live", "status": "open", "product": "XAUTUSD",
                                          "side": side, "contracts": n, "acct": "SF0001", "mkt": "XAUTUSD",
                                          "created_at": V.CLOCK[0] - 600, "updated_at": V.CLOCK[0] - 600})
    M._BOOKS["at"] = 0.0
    sent = len(M.D.orders)
    r = await M.books_report(db)
    row = next((x for x in r["rows"] if x["product"] == "XAUTUSD"), None)
    check("the gap is found at once, but not shown before it has lasted 30 s", row is not None and not row["show"]
          and row["account"] == -1 and row["trades"] == -22, row)
    V.advance(31)
    M._BOOKS["at"] = 0.0
    r = await M.books_report(db)
    row = next((x for x in r["rows"] if x["product"] == "XAUTUSD"), None)
    check("after 30 s: a caution, with the order that makes them match and what the account keeps if left",
          row is not None and row["show"] and not r["ok"] and row["fix"] == "sell 21 XAUTUSD on Delta" and row["left"] == 21
          and row["desks"] and row["desks"][0]["net"] == -22 and row["desks"][0]["trades"] == 2, row)
    check("read only: no order was sent", len(M.D.orders) == sent, len(M.D.orders))
    db.live_delta_trades.docs.append({"_id": "g3", "mode": "live", "status": "closing", "product": "XAUTUSD", "side": -1,
                                      "contracts": 1, "acct": "SF0002", "mkt": "XAUTUSD",
                                      "created_at": V.CLOCK[0] - 5, "updated_at": V.CLOCK[0] - 5})
    M._BOOKS["at"] = 0.0
    r = await M.books_report(db)
    row = next((x for x in r["rows"] if x["product"] == "XAUTUSD"), None)
    check("a trade closing right now: the product is settling, not a caution", row is not None and row["settling"]
          and not row["show"], row)
    V.advance(5)
    M._BOOKS["at"] = 0.0
    M.D.fail["positions"] = "definite"
    r = await M.books_report(db)
    check("Delta not answering: the last rows are kept and the reason is given", r["ok"] is None
          and "did not answer" in (r.get("why") or "") and r["rows"], r.get("why"))
    M.D.fail.pop("positions")
    M._BOOKS.update(at=0.0, out=None, seen={})

    section("S7. PREMIUM_LIVE_STAYS_ON=0 brings back the old rule (three mismatched checks switch it off)")
    M.STAYS_ON = False
    db = V.fresh()
    M.D.pos[GOLD] = {"size": 50, "entry": 3880.0}
    V.paper(db, "YT-14", "XAUUSD", 1, 3885.0, 3878.0, 3899.0)
    for _ in range(3):
        await V.cyc(db)
    check("the old rule: off after three checks", V.st_of(db, "gold").get("mode") == "off", V.st_of(db, "gold").get("switched_off"))
    M.STAYS_ON = True
    finish()


if __name__ == "__main__":
    asyncio.run(main())
