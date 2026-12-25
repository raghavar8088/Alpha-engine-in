"""25 Dec 2026, the owner: "provide a delete button for the turned off strategies in this module; I want to delete the data
and the strategies ... once I delete, all the data should be removed from this module".

premium_live.delete_picks. What this pins down:
- the refusals (no DELETE, ON, a trade open, not on the desk, a bad list) change nothing;
- a deleted strategy leaves the desk's list and every figure the page reads (status, days, log, note, matched lines); the
  other strategies' trades, the other desks and Delta (no order) stay as they were;
- it stays deleted over a restart, the code's own strategies too, and its stored switch is OFF;
- added back, it starts from zero with the code's own data, and never copies a paper trade it already copied; nor does
  another desk of the account that lists it;
- a desk's last strategy on a product stays while the account has a trade open there;
- the tracker still knows a deleted trade's fills; the route.

Run:  python backend/tests/premium_live/verify_delete_pick.py     (no network, no database)
"""

import asyncio
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_page_picks as P  # noqa: E402

S, V, M, R = P.S, P.V, P.M, P.R
check, section, finish = V.check, V.section, V.finish
PC, BTC = P.PC, P.BTC
WORD = "DELETE"


def new_colls(db):
    db.live_deleted_strategies = V.Coll("del")
    db.live_strategy_notes = V.Coll("notes")


def orders(*fakes):
    return [getattr(f, "oid", 0) for f in fakes]


def restart():
    """The code's lists only, nothing read yet (sub-account lists as the scene set them)."""
    for k, d in V._REAL_DESKS.items():
        M.DESKS[k] = d
    M._DELETED.clear()
    M._ADDED_LOADED["done"] = False


async def settle(db):
    for _ in range(3):
        V.advance(20)
        await V.cyc(db)


async def main():
    M._read_fx = V._fake_fx
    M.STAYS_ON, M.REQUIRE_PIN, M.ONE_TRADE_A_SIGNAL = True, False, V.PROD_ONE
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = frozenset(), frozenset()
    S.key_files()

    section("D1. A strategy with real trades, on the Premium Crypto Desk")
    db, fm, fc, fg = S.scene({PC: P.REAL[PC]}, sub_live=(PC,))
    new_colls(db)
    a, b = [p for p in P.REAL[PC] if p.product == "BTCUSD"][:2]
    ka, kb = f"{a.acct}|{a.mkt}", f"{b.acct}|{b.mkt}"
    ta = V.paper(db, a.acct, a.mkt, 1, 69000.0, 68500.0, 70000.0)
    tb = V.paper(db, b.acct, b.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    check("both trade", S.tr(db, PC, ta)["status"] == "open" and S.tr(db, PC, tb)["status"] == "open")
    n_picks = len(M.DESKS[PC].picks)
    r = {"no word": await M.delete_picks(PC, [ka]), "ON": await M.delete_picks(PC, [ka], WORD),
         "unknown": await M.delete_picks(PC, ["NO-1|BTCUSD"], WORD), "empty": await M.delete_picks(PC, [], WORD),
         "not a list": await M.delete_picks(PC, ka, WORD), "desk": await M.delete_picks("nope", [ka], WORD)}
    await M.set_pick(ka, None, False, desk=PC)
    r["open"] = await M.delete_picks(PC, [ka], WORD)
    check("refused: no DELETE, ON, a trade open, not listed, a bad list, an unknown desk",
          all(not x["ok"] and x["why"] for x in r.values()) and "switch it OFF" in r["ON"]["why"]
          and "trade open" in r["open"]["why"], {k: x.get("why") for k, x in r.items()})
    check("... and nothing changed", len(M.DESKS[PC].picks) == n_picks and S.tr(db, PC, ta)["status"] == "open"
          and not db.live_deleted_strategies.docs)

    section("D2. Deleted with all its data; everything else as it was")
    V.close_paper(db, ta, "target", 70000.0)            # b's stays open
    await settle(db)
    check("its trade closed", S.tr(db, PC, ta)["status"] == "closed" and S.tr(db, PC, tb)["status"] == "open")
    # the paper desk still shows it open (the real one closed first): the case that could be copied twice
    next(d for d in db.premium_trades.docs if d["_id"] == ta)["open"] = True
    db.live_strategy_notes.docs += [{"_id": f"{PC}|{k}", "desk": PC, "key": k, "text": "x"} for k in (ka, kb)]
    db.live_books_fixes.docs += [{"_id": f"f{i}", "at": V.CLOCK[0], "desk": PC, "acct": p.acct, "mkt": p.mkt, "kind": "booked",
                                  "subaccount": "crypto_sub"} for i, p in enumerate((a, b))]
    before = await M.status(PC)
    pnl_a = S.tr(db, PC, ta)["pnl_usd"]
    n_orders = orders(fm, fc, fg)
    out = await M.delete_picks(PC, [ka, kb], WORD)
    check("a deleted; b (ON, open) refused by itself; the answer counts its trades and money",
          out["ok"] and out["deleted"] == [ka] and [x["key"] for x in out["refused"]] == [kb] and out["trades"] == 1
          and abs(out["net_usd"] - pnl_a) < 1e-6, out)
    s = await M.status(PC)
    d = await M.days(PC)
    check("off the desk's list, its results, totals, trades, signals, log and days",
          ka not in {f"{p['acct']}|{p['mkt']}" for p in s["picks"]} and len(s["picks"]) == n_picks - 1
          and before["totals"]["live"]["trades"] == 1 and s["totals"]["live"]["trades"] == 0
          and s["totals"]["live"]["pnl_usd"] == 0 and not any(t["acct"] == a.acct for t in s["open"] + s["recent"])
          and not any(x["acct"] == a.acct for x in s["signals"]) and not any(x["key"] == ka for x in s["pick_log"])
          and ka not in d["days"] and S.tr(db, PC, ta) is None, s["totals"])
    check("its note and its matched line gone, b's kept",
          [x["key"] for x in db.live_strategy_notes.docs] == [kb] and [x["acct"] for x in db.live_books_fixes.docs] == [b.acct])
    check("b untouched, still open; no order sent to any account",
          S.tr(db, PC, tb)["status"] == "open" and S.size(fc, BTC) == S.tr(db, PC, tb)["contracts"]
          and orders(fm, fc, fg) == n_orders)
    check("the page is told this server deletes", s["limits"]["delete_pick"] is True)
    check("the bitcoin desk's own copy of the strategy stays", (a.acct, a.mkt) in M.DESKS["crypto"].pick)

    section("D3. Still deleted after a restart, though the code lists it")
    restart()
    listed = (a.acct, a.mkt) in M.DESKS[PC].pick
    with M._use(PC):
        off = M._cfg(P.st_of(db, PC), a)["on"] is False
    await V.cyc(db)
    check("the code lists it, its stored switch is OFF, and the first pass takes it out",
          listed and off and (a.acct, a.mkt) not in M.DESKS[PC].pick and len(M.DESKS[PC].picks) == n_picks - 1)
    again = await M.delete_picks(PC, [ka], WORD)
    check("deleting it again: not on the desk", not again["ok"] and "is not on" in again["why"], again)

    section("D4. Added back: from zero, the code's own data, and never the same paper trade twice")
    M.DESKS["crypto"] = replace(M.DESKS["crypto"], picks=tuple(p for p in M.DESKS["crypto"].picks if p.acct != a.acct))
    for k, dk in list(M.DESKS.items()):                 # listed nowhere else: its data can only be the code's
        if k != PC:
            M.DESKS[k] = replace(dk, picks=tuple(p for p in dk.picks if (p.acct, p.mkt) != (a.acct, a.mkt)))
    P.accounts(db)
    r = await M.add_pick(PC, ka, None, None, "REAL MONEY")
    p2 = M.DESKS[PC].pick.get((a.acct, a.mkt))
    check("added with the code's name, record and backtest note, ON at one lot", r["ok"] and r["contracts"] == 1 and p2
          and (p2.name, p2.backtest, p2.trades) == (a.name, a.backtest, a.trades), r)
    await settle(db)
    check("the paper trade it had already copied is not copied again", S.tr(db, PC, ta) is None)
    V.advance(60)
    t2 = V.paper(db, a.acct, a.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    check("its next signal is", (S.tr(db, PC, t2) or {}).get("status") == "open", S.tr(db, PC, t2))
    restart()
    await V.cyc(db)
    check("and it stays, once, after a restart", P.keys(PC).count((a.acct, a.mkt)) == 1
          and M.DESKS[PC].pick[(a.acct, a.mkt)].added_at)

    section("D5. Another desk of the same account never copies a deleted strategy's trade a second time")
    db, fm, fc, fg = S.scene()
    new_colls(db)
    shared = next(p for p in M.DESKS["premium_btc"].picks if (p.acct, p.mkt) in M.DESKS["crypto"].pick)
    ks = f"{shared.acct}|{shared.mkt}"
    ts = V.paper(db, shared.acct, shared.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    held = (S.tr(db, "crypto", ts) or {}).get("status")
    V.close_paper(db, ts, "target", 70000.0)
    await settle(db)
    next(x for x in db.premium_trades.docs if x["_id"] == ts)["open"] = True
    db.live_pbtc_state.docs[:] = [{"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                    "pin_fails": [], "products": {x: {"leverage": 10} for x in V.SPECS}}]
    await M.set_pick(ks, None, False, desk="crypto")
    r = await M.delete_picks("crypto", [ks], WORD)
    n_orders = orders(fm)
    await settle(db)
    check("deleted from the bitcoin desk; the Premium 7 book, live with it ON, does not copy that trade",
          held == "open" and r["ok"] and S.tr(db, "premium_btc", ts) is None and orders(fm) == n_orders, (held, r))

    section("D6. The tracker still knows whose a deleted trade's fills are")
    from app.services.delta_tracker import core
    got = await core.deleted_trades(db, "crypto")
    m = core.CidMap()
    await m.refresh(db, force=True)
    base = core.cid_base(M.DESKS["crypto"].cid_salt, ts)
    check("the trade as it was recorded, and its order id", [t["_id"] for t in got] == [ts]
          and m.by24.get(base[:24], ("",))[:2] == ("crypto", ts), got[:1])

    section("D7. A desk's last strategy on a product, while the account holds a trade there")
    db, fm, fc, fg = S.scene()
    new_colls(db)
    M.DESKS["crypto"] = replace(M.DESKS["crypto"], picks=(M.DESKS["crypto"].pick[(shared.acct, shared.mkt)],))
    await M.set_pick(ks, None, False, desk="crypto")
    db.live_pbtc_trades.docs.append({"_id": "z", "acct": "Z", "mkt": "BTCUSD", "product": "BTCUSD", "mode": "live",
                                     "status": "open", "side": 1, "contracts": 1})
    r = await M.delete_picks("crypto", [ks], WORD)
    db.live_pbtc_trades.docs.clear()
    r2 = await M.delete_picks("crypto", [ks], WORD)
    check("refused while it is open, then deleted", not r["ok"] and "last BTCUSD" in r["why"] and r2["ok"]
          and not M.DESKS["crypto"].picks, (r, r2))
    check("a desk with no strategy left still reads and runs", (await M.status("crypto"))["picks"] == [])
    await V.cyc(db)

    section("D8. The route")
    db, fm, fc, fg = S.scene({PC: P.REAL[PC]})
    new_colls(db)
    await M.set_pick(ka, None, False, desk=PC)
    rr = await R.live_desk_delete_picks(PC, {"keys": [ka], "confirm": WORD}, _user={})
    check("deletes and answers with the desk's status", rr["ok"] and rr["deleted"] == [ka]
          and len(rr["status"]["picks"]) == n_picks - 1, rr.get("why"))
    check("a strategy with no trade: zero counted", rr["trades"] == 0 and rr["net_usd"] == 0)
    try:
        await R.live_desk_delete_picks("nope", {"keys": [ka], "confirm": WORD}, _user={})
        code = 200
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "status_code", None)
    check("an unknown desk is 404", code == 404, code)
    finish()


if __name__ == "__main__":
    asyncio.run(main())
