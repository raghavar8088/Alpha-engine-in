"""25 Dec 2026, the owner: "provide a delete button for the turned off strategies in this module; I want to delete the data
and the strategies ... once I delete, all the data should be removed from this module".

premium_live.delete_picks. What this pins down:
- the refusals (no DELETE, ON, a trade open, not on the desk, a bad list) change nothing;
- a deleted strategy leaves the desk's list and every figure the page reads (status, days, log, note, matched lines); the
  other strategies' trades, the other desks and Delta (no order) stay as they were;
- it stays deleted over a restart, the code's own strategies too, and its stored switch is OFF;
- added back, it starts from zero with the code's own data, and never copies a paper trade it already copied; nor does
  another desk of the account that lists it;
- a delete running in the middle of another desk's pass, or while the desks' lists are being read, changes neither;
- a desk's last strategy on a product stays only while a trade there needs the desk to list it;
- the tracker still knows a deleted trade's fills; the route;
- many at once, in one go: the switched-off ones go, the ON ones stay and are named; the desks' notes count and name only
  what is on the desk now, whatever was deleted.

Run:  python backend/tests/premium_live/verify_delete_pick.py     (no network, no database)
"""

import asyncio
import re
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
    r = [await M.delete_picks(PC, [ka], w) for w in (None, "", "yes", "REAL MONEY")]
    check("OFF and closed, but without the word DELETE: refused, nothing changed", all(not x["ok"] and WORD in x["why"]
          for x in r) and (a.acct, a.mkt) in M.DESKS[PC].pick and S.tr(db, PC, ta) is not None, r[0])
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

    section("D5b. ... nor when the delete runs in the middle of that desk's pass")
    db, fm, fc, fg = S.scene()
    new_colls(db)
    ts = V.paper(db, shared.acct, shared.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    V.close_paper(db, ts, "target", 70000.0)
    await settle(db)
    next(x for x in db.premium_trades.docs if x["_id"] == ts)["open"] = True
    db.live_pbtc_state.docs[:] = [{"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                   "pin_fails": [], "products": {x: {"leverage": 10} for x in V.SPECS}}]
    await M.set_pick(ks, None, False, desk="crypto")
    real, done = M._shared_owner, []

    async def owner_mid_delete(db_, pk, tid):
        if M._d().key == "premium_btc" and tid == ts and not done:      # its deleted list was read before: nothing in it
            done.append(await asyncio.create_task(M.delete_picks("crypto", [ks], WORD)))
        return await real(db_, pk, tid)

    n_orders = orders(fm)
    M._shared_owner = owner_mid_delete
    try:
        await V.cyc(db)
    finally:
        M._shared_owner = real
    check("the delete finished inside the Premium 7 book's pass, and that pass did not copy the trade",
          done and done[0]["ok"] and S.tr(db, "premium_btc", ts) is None and orders(fm) == n_orders, done)
    check("nothing is left marked as being deleted", not M._DELETING)

    db, fm, fc, fg = S.scene()
    new_colls(db)
    ts = V.paper(db, shared.acct, shared.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    V.close_paper(db, ts, "target", 70000.0)
    await settle(db)
    next(x for x in db.premium_trades.docs if x["_id"] == ts)["open"] = True
    db.live_pbtc_state.docs[:] = [{"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                   "pin_fails": [], "products": {x: {"leverage": 10} for x in V.SPECS}}]
    await M.set_pick(ks, None, False, desk="crypto")
    db.live_strategy_notes.docs.append({"_id": f"crypto|{ks}", "desk": "crypto", "key": ks, "text": "x"})
    gate, at_gate, wipe = asyncio.Event(), asyncio.Event(), db.live_strategy_notes.delete_many

    async def held_delete(q):                       # the trades are gone from the desk, its list not written yet
        at_gate.set()
        await gate.wait()
        return await wipe(q)

    db.live_strategy_notes.delete_many = held_delete
    n_orders = orders(fm)
    task = asyncio.create_task(M.delete_picks("crypto", [ks], WORD))
    await at_gate.wait()
    half = S.tr(db, "crypto", ts) is None and (shared.acct, shared.mkt) in M.DESKS["crypto"].pick
    await M.cycle("premium_btc")
    gate.set()
    r = await task
    check("a delete only half done: the other book's pass does not copy the trade either", half and r["ok"]
          and S.tr(db, "premium_btc", ts) is None and orders(fm) == n_orders, (half, r))

    section("D5c. A delete while the desks' lists are being read: the page-added strategy does not come back")
    db, fm, fc, fg = S.scene({PC: P.REAL[PC]}, sub_live=(PC,))
    new_colls(db)
    P.accounts(db, "ZZ-01")
    await M.add_pick(PC, "ZZ-01|BTCUSD", None, None, "REAL MONEY")
    await M.set_pick("ZZ-01|BTCUSD", None, False, desk=PC)
    coll, hit = db.live_pcdesk_state, []
    find_one = coll.find_one

    async def slow_find_one(q=None, projection=None, sort=None):
        got = await find_one(q, projection, sort)
        if projection and "deleted_picks" in projection and not hit:    # read; the answer arrives after the delete
            hit.append(await asyncio.create_task(M.delete_picks(PC, ["ZZ-01|BTCUSD"], WORD)))
        return got

    coll.find_one = slow_find_one
    await M._load_added(db)
    del coll.find_one
    check("the older answer is not applied", hit and hit[0]["ok"] and ("ZZ-01", "BTCUSD") not in M.DESKS[PC].pick
          and "ZZ-01|BTCUSD" in M._DELETED[PC], hit)
    await M._load_added(db)
    check("... and the next read agrees", ("ZZ-01", "BTCUSD") not in M.DESKS[PC].pick)

    section("D5d. A delete that fails half way: still listed, still OFF, and a second one finishes it")
    db, fm, fc, fg = S.scene({PC: P.REAL[PC]}, sub_live=(PC,))
    new_colls(db)
    t5 = V.paper(db, a.acct, a.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    V.close_paper(db, t5, "target", 70000.0)
    await settle(db)
    await M.set_pick(ka, None, False, desk=PC)
    good = db.live_pcdesk_trades.delete_many

    async def broken(q):
        raise RuntimeError("the database went away")

    db.live_pcdesk_trades.delete_many = broken
    try:
        await M.delete_picks(PC, [ka], WORD)
        raised = False
    except RuntimeError:
        raised = True
    db.live_pcdesk_trades.delete_many = good
    await V.cyc(db)
    with M._use(PC):
        off = M._cfg(P.st_of(db, PC), a)["on"] is False
    check("after the failure: listed, OFF, its trade still here, the lock free", raised and off and not M._DELETING
          and (a.acct, a.mkt) in M.DESKS[PC].pick and S.tr(db, PC, t5) is not None and not M._LOCKS[PC].locked())
    r = await M.delete_picks(PC, [ka], WORD)
    kept = [x for x in db.live_deleted_strategies.docs if x["kind"] == "trade"]
    check("the second delete finishes it, with one copy of the trade", r["ok"] and r["trades"] == 1
          and S.tr(db, PC, t5) is None and [x["trade_id"] for x in kept] == [t5] and kept[0]["doc"]["_id"] == t5, r)

    section("D6. The tracker still knows whose a deleted trade's fills are")
    db, fm, fc, fg = S.scene()
    new_colls(db)
    ts = V.paper(db, shared.acct, shared.mkt, 1, 69000.0, 68500.0, 70000.0)
    await V.cyc(db)
    V.close_paper(db, ts, "target", 70000.0)
    await settle(db)
    await M.set_pick(ks, None, False, desk="crypto")
    await M.delete_picks("crypto", [ks], WORD)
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
    check("the first desk listing bitcoin: refused while any is open on the account, then deleted", not r["ok"]
          and "last BTCUSD" in r["why"] and r2["ok"] and not M.DESKS["crypto"].picks, (r, r2))
    check("a desk with no strategy left still reads and runs", (await M.status("crypto"))["picks"] == [])
    await V.cyc(db)
    db, fm, fc, fg = S.scene()
    new_colls(db)
    two = M.DESKS["premium_btc"].picks[:2]
    M.DESKS["premium_btc"] = replace(M.DESKS["premium_btc"], picks=two)
    k2 = [f"{p.acct}|{p.mkt}" for p in two]
    for k in k2:
        await M.set_pick(k, None, False, desk="premium_btc")
    db.live_crypto_trades.docs.append({"_id": "y", "acct": "Y", "mkt": "BTCUSD", "product": "BTCUSD", "mode": "live",
                                       "status": "open", "side": 1, "contracts": 1})
    db.live_pbtc_trades.docs.append({"_id": "x", "acct": "X", "mkt": "BTCUSD", "product": "BTCUSD", "mode": "live",
                                     "status": "open", "side": 1, "contracts": 1})      # one it no longer lists
    r = await M.delete_picks("premium_btc", k2, WORD)
    db.live_pbtc_trades.docs.clear()
    r2 = await M.delete_picks("premium_btc", k2[1:], WORD)
    check("another desk: only a trade open on itself holds its last strategy back (and only that one), never the "
          "bitcoin desk's", r["deleted"] == k2[:1] and [x["key"] for x in r["refused"]] == k2[1:]
          and r2["deleted"] == k2[1:] and not M.DESKS["premium_btc"].picks, (r, r2))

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

    section("D9. The desks' notes: what is on the desk now, never a deleted strategy")
    db, fm, fc, fg = S.scene()
    new_colls(db)
    names = {p.acct for d in V._REAL_DESKS.values() for p in d.picks}
    word = lambda n, text: re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text)      # noqa: E731
    counts = re.compile(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|"
                        r"sixty|seventy|\w+ty-\w+|\d+)\s+(?:(?:more|other|new|gold|bitcoin|ether|crypto|Premium|H1|Factory|"
                        r"unproven|of|its|the|these|them)\s+)*(?:strateg|templates|picks|rows|lose\b|earn\b|were never)", re.I)
    fixed = {k: " ".join(d.notes) for k, d in V._REAL_DESKS.items()}
    bad = {k: [n for n in names if word(n, t)] + [m.group() for m in counts.finditer(t)] for k, t in fixed.items()}
    check("the fixed notes name no strategy and count none, on any of the desks", len(fixed) == 10
          and not any(bad.values()) and counts.search("the 210 Factory strategies") and counts.search("Forty-six lose in")
          and counts.search("twenty gold strategies"), {k: v for k, v in bad.items() if v})
    s = await M.status("crypto")
    n0 = len(s["picks"])
    said = lambda s_: next(n for n in s_["notes"] if n.startswith(("On this desk now", "No strategy")))      # noqa: E731
    check("a desk's notes count its list, by coin and by backtest", said(s).startswith(f"On this desk now: {n0} strategies (")
          and any(n.startswith("TH-04's paper stops") for n in s["notes"]) and s["limits"]["delete_hides"] is True, said(s))
    off = ["TH-04|BTCUSD"] + [f"{p.acct}|{p.mkt}" for p in M.DESKS["crypto"].picks if p.acct != "TH-04"][:6]
    on = f"{M.DESKS['crypto'].picks[-1].acct}|{M.DESKS['crypto'].picks[-1].mkt}"
    for k in off:
        await M.set_pick(k, None, False, desk="crypto")
    r = await M.delete_picks("crypto", off + [on], WORD)
    s = await M.status("crypto")
    lose = sum(1 for p in M.DESKS["crypto"].picks if p.backtest.startswith("loses"))
    check("seven switched-off ones deleted in one go; one ON among them refused by itself and kept", r["ok"]
          and r["deleted"] == off and [x["key"] for x in r["refused"]] == [on] and "ON" in r["refused"][0]["why"]
          and len(s["picks"]) == n0 - 7 and on in {f"{p['acct']}|{p['mkt']}" for p in s["picks"]}, r)
    left = {p["acct"] for p in s["picks"]}
    told = " ".join(s["notes"])
    check("the notes: the new counts, and no line about a deleted one (TH-04's own line is gone with it)",
          said(s).startswith(f"On this desk now: {n0 - 7} strategies (") and f": {lose} lose in their own" in said(s)
          and not [k for k in off if k.split("|")[0] not in left and word(k.split("|")[0], told)], s["notes"])
    all_off = [f"{p.acct}|{p.mkt}" for p in M.DESKS["premium_gold_set01"].picks]
    for k in all_off:
        await M.set_pick(k, None, False, desk="premium_gold_set01")
    r = await M.delete_picks("premium_gold_set01", all_off, WORD)
    s = await M.status("premium_gold_set01")
    check("every strategy of a desk deleted: its notes say none is on it, and name none", r["ok"] and len(r["deleted"]) == len(all_off)
          and said(s).startswith("No strategy is on this desk now") and not [n for n in names if word(n, " ".join(s["notes"]))], s["notes"][:3])
    finish()


if __name__ == "__main__":
    asyncio.run(main())
