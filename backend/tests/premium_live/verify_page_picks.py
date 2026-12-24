"""10 Dec 2026, the owner: "give me configuration in the premium strategies for crypto and the gold strategies
leaderboard, when I can add that strategy to the Delta Exchange Live Trading module, main desk and premium gold desk if
the strategy is gold, and to premium crypto desk if the strategy is crypto" - and the same at the strategy level on the
Main Desk: a gold strategy to the Premium Gold Desk, a crypto one to the Premium Crypto Desk. Later that evening: "if gold
strategy is there, I can add it to only the main gold desk, or only to the premium gold desk, or I can add it to both,
same for crypto BTC strategies" - so the Main Desk's bitcoin desk takes a crypto strategy too (P10).

premium_live.add_pick / remove_pick / page_picks on PAGE_DESKS (the gold desk and the bitcoin desk of the Main Desk, the
Premium Gold Desk, the Premium Crypto Desk), with no deploy: the strategy is kept in the desk's state (added_picks) and joins its list LAST. What this pins down:
- the keys: a gold book (XAUTUSD or XAUUSD paper) trades XAUTUSD, a bitcoin or ether book BTCUSD or ETHUSD; nothing else;
- the refusals: another desk, another product, no REAL MONEY, already listed, no such paper account, a bad lot size - and
  a refusal changes nothing;
- a new Premium book: its paper account's name, "never backtested here", its record now by the Premium method, its pick
  time the add, one lot and ON; LAST, the code's list untouched; on the page (page_picks, status, the notes); its signal a
  real trade on that desk's own account only; the paper desk told its book (live_priority);
- kept over a restart: the first page read or pass puts it back, once; a stored row the desk cannot hold is left out;
- a change waits for the desk's pass in progress (its lock);
- another desk's pick of it is copied unchanged (the Main Desk's Gold Desk H1 and Strategy Factory strategies too), at
  the lot size the strategy has on the account's other desks, or at the size the page names;
- ether joining the Premium Crypto Desk trades there;
- removed: never the code's own, never while a trade of it is open there; then it takes no new trade;
- the routes;
- a crypto strategy on the bitcoin desk, the Premium Crypto Desk or both: on both, a real trade on each account at each
  desk's own lots; taken off one (switched OFF while its trade is open, removed once closed), the other keeps it;
- a strategy of the Gold Desk's Strategy Factory tab that no desk lists (24 Dec 2026, P11): added by its id to a gold desk as
  the listed ones are, copied from the tab's positions on both accounts; never under a second key, never an unknown id, never
  when the tab cannot be read, and none on a desk by itself.

Run:  python backend/tests/premium_live/verify_page_picks.py
It reuses verify_sub_accounts' scenes (three fake Delta accounts) and verify_premium_live's fake exchange, clock and
helpers - no network, no database.
"""

import asyncio
import math
import statistics
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_sub_accounts as S  # noqa: E402  (the scenes on three fake accounts; its main() does not run)

V, M, R = S.V, S.M, S.R
check, section, finish = V.check, V.section, V.finish
GOLD, BTC, ETH = S.GOLD, S.BTC, V.SPECS["ETHUSD"]["id"]
WORDS = "REAL MONEY"
REAL = {k: V._REAL_DESKS[k].picks for k in ("premium_gold_desk", "premium_crypto_desk")}
PG, PC = "premium_gold_desk", "premium_crypto_desk"


def accounts(db, *ids):
    """The paper desk's accounts (premium_accounts): each id with a name, as the paper desk writes them."""
    db.premium_accounts = V.Coll("pa")
    for a in ids:
        db.premium_accounts.docs.append({"_id": a, "name": f"{a} strategy", "channel": "test", "source": "test"})


def closed_paper(db, acct, mkt, rs, qty=1.0):
    """Closed paper trades of a book with these net R (the record add_pick reads)."""
    for i, r in enumerate(rs):
        db.premium_trades.docs.append({"_id": f"{acct}|{mkt}|c{i}|{qty}", "acct": acct, "mkt": mkt, "sym": mkt, "side": 1,
                                       "qty": qty, "open": False, "r_net": r, "entry": 3885.0, "stop": 3878.0,
                                       "target": 3899.0, "exit": 3885.0 + 7.0 * r, "reason": "target" if r > 0 else "stop",
                                       "entry_t": V.CLOCK[0] - 9000 + i, "exit_t": V.CLOCK[0] - 8000 + i})


def utc_naive(s):
    """A time as the Gold Desk's stores keep it."""
    return datetime.fromtimestamp(s, UTC).replace(tzinfo=None)


def st_of(db, desk):
    return next((d for d in getattr(db, M.DESKS[desk].state_coll).docs if d["_id"] == "state"), {}) or {}


def keys(desk):
    return [(p.acct, p.mkt) for p in M.DESKS[desk].picks]


def restart(*desks):
    """What a restart leaves: the code's lists only, nothing read yet."""
    for k in desks:
        M.DESKS[k] = replace(M.DESKS[k], picks=tuple(p for p in M.DESKS[k].picks if p.added_at is None))
    M._ADDED_LOADED["done"] = False


async def main():
    M._read_fx = V._fake_fx
    M.STAYS_ON = True                                 # production (1 Dec 2026)
    M.REQUIRE_PIN = False                             # the owner's choice (15 Nov)
    M.ONE_TRADE_A_SIGNAL = V.PROD_ONE                 # production: on
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = frozenset(), frozenset()   # every leg rests on Delta
    S.key_files()

    section("P1. The desks and the keys")
    check("four desks take a strategy from the page: the gold desk and the bitcoin desk (Main Desk), the Premium Gold "
          "Desk, the Premium Crypto Desk; gold on XAUTUSD, crypto on BTCUSD and ETHUSD",
          M.PAGE_DESKS == {"gold": ("XAUTUSD",), "crypto": ("BTCUSD", "ETHUSD"), PG: ("XAUTUSD",),
                           PC: ("BTCUSD", "ETHUSD")}, M.PAGE_DESKS)
    check("every pick the code lists has no added_at", all(p.added_at is None for d in M.DESKS.values() for p in d.picks))
    good = {"YS-01|XAUTUSD": ("YS-01", "XAUTUSD", "XAUTUSD"), "CP-23|XAUUSD": ("CP-23", "XAUUSD", "XAUTUSD"),
            "DD-04|ETHUSD": ("DD-04", "ETHUSD", "ETHUSD"), " DT-05|BTCUSD ": ("DT-05", "BTCUSD", "BTCUSD"),
            "SF0451|XAUTUSD": ("SF0451", "XAUTUSD", "XAUTUSD")}
    check("a row's key -> (account, market, Delta product)", all(M._page_key(k) == v for k, v in good.items()),
          {k: M._page_key(k) for k in good})
    bad = ["CP-24|XAGUSD", "X-1|BTC_SPOT", "a.b|BTCUSD", "$a|BTCUSD", "nobar", "|BTCUSD", "A|", "", None, "A\n|BTCUSD",
           "A|NIFTY", "x" * 90 + "|BTCUSD"]
    check("anything else is no key: silver, spot, Indian markets, stored-field-unsafe or control characters, too long",
          all(M._page_key(k) is None for k in bad), {str(k)[:20]: M._page_key(k) for k in bad})

    section("P2. The refusals change nothing")
    db, fm, fc, fg = S.scene({PG: REAL[PG]}, sub_live=(PG,))
    accounts(db, "YS-01")
    before = keys(PG)
    refusals = {
        "another desk (the gold Set 01)": (await M.add_pick("premium_gold_set01", "YS-01|XAUTUSD", None, None, WORDS),
                                           "only to the gold desk"),
        "no REAL MONEY": (await M.add_pick(PG, "YS-01|XAUTUSD", None, None, None), "REAL MONEY"),
        "a bitcoin book to the gold desk": (await M.add_pick(PG, "DT-05|BTCUSD", None, None, WORDS), "trades XAUTUSD"),
        "a gold book to the crypto desk": (await M.add_pick(PC, "YS-01|XAUTUSD", None, None, WORDS), "trades BTCUSD"),
        "a gold book to the bitcoin desk": (await M.add_pick("crypto", "YS-01|XAUTUSD", None, None, WORDS),
                                            "the bitcoin desk trades BTCUSD"),
        "a bitcoin book to the gold desk": (await M.add_pick("gold", "DT-05|BTCUSD", None, None, WORDS),
                                            "the gold desk trades XAUTUSD"),
        "silver": (await M.add_pick(PG, "CP-24|XAGUSD", None, None, WORDS), "not a gold, bitcoin or ether"),
        "already listed (TNU-02)": (await M.add_pick(PG, "TNU-02|XAUTUSD", None, None, WORDS), "already on"),
        "no such paper account": (await M.add_pick(PG, "NOPE-1|XAUTUSD", None, None, WORDS), "no Premium paper account"),
        "0 lots": (await M.add_pick(PG, "YS-01|XAUTUSD", 0, None, WORDS), "1 to 250"),
        "251 lots": (await M.add_pick(PG, "YS-01|XAUTUSD", 251, None, WORDS), "1 to 250"),
        "1.5 lots": (await M.add_pick(PG, "YS-01|XAUTUSD", 1.5, None, WORDS), "whole number"),
        "'x' lots": (await M.add_pick(PG, "YS-01|XAUTUSD", "x", None, WORDS), "whole number"),
    }
    check("each refused, saying why", all(not r["ok"] and w in r["why"] for r, w in refusals.values()),
          {k: r.get("why") for k, (r, w) in refusals.items() if r["ok"] or w not in r["why"]})
    check("... and the list and the state untouched", keys(PG) == before and not st_of(db, PG).get("added_picks")
          and not (st_of(db, PG).get("pick_cfg") or {}).get("YS-01|XAUTUSD"), keys(PG)[-2:])
    check("TNU-02's refusal says it is there already", refusals["already listed (TNU-02)"][0].get("already") is True)

    section("P3. A new Premium gold book on the Premium Gold Desk: its own data, LAST, one lot and ON, real money there")
    rs = [1.5, -1.0, 2.0]
    closed_paper(db, "YS-01", "XAUTUSD", rs)
    closed_paper(db, "YS-01", "XAUTUSD", [5.0], qty=0)           # not sized: no record
    closed_paper(db, "YS-01", "XAUUSD", [9.0])                   # its other market: not this book's record
    r = await M.add_pick(PG, "YS-01|XAUTUSD", None, None, WORDS, name="ignored: the account has a name")
    p = M.DESKS[PG].pick.get(("YS-01", "XAUTUSD"))
    t_exp = round(statistics.mean(rs) / (statistics.stdev(rs) / math.sqrt(len(rs))), 2)
    check("added: one lot (the default; no other desk of the gold sub-account lists it) and ON",
          r["ok"] and r["contracts"] == 1 and r["on"] and r["lots_from"] == "default" and r["key"] == "YS-01|XAUTUSD", r)
    check("its record now by the Premium method: 3 closed sized trades, +2.5R, its t, 67% won",
          p is not None and (p.trades, p.sum_r, p.t, p.win) == (3, 2.5, t_exp, 67), p and (p.trades, p.sum_r, p.t, p.win))
    check("its paper account's name, never backtested here, a Premium book on XAUTUSD, picked when added",
          p.name == "YS-01 strategy" and p.backtest.startswith("never backtested here") and p.src == M.PREMIUM
          and p.product == "XAUTUSD" and p.template is None and p.picked_at == p.added_at == r["added_at"], p)
    check("LAST, after the code's twelve, which are untouched", keys(PG) == before + [("YS-01", "XAUTUSD")]
          and M.DESKS[PG].picks[:12] == REAL[PG] and M.DESKS[PG].products == ["XAUTUSD"], keys(PG)[-2:])
    s = st_of(db, PG)
    check("kept in the desk's state: added_picks, its size and switch, the change in the log",
          [x["acct"] for x in s.get("added_picks") or []] == ["YS-01"]
          and {k: v for k, v in (s["pick_cfg"]["YS-01|XAUTUSD"]).items() if k != "at"} == {"contracts": 1, "on": True}
          and s["pick_log"][-1]["key"] == "YS-01|XAUTUSD" and "added" in s["pick_log"][-1]["via"], s.get("pick_log", [])[-1:])
    pp = await M.page_picks()
    row = pp["desks"][PG]["picks"].get("YS-01|XAUTUSD")
    check("page_picks: the four desks; YS-01 added from the page at one lot ON; TNU-02 the desk's own",
          pp["ok"] and set(pp["desks"]) == set(M.PAGE_DESKS) and row and row["added_at"] and row["contracts"] == 1
          and row["on"] and pp["desks"][PG]["picks"]["TNU-02|XAUTUSD"]["added_at"] is None
          and pp["desks"][PG]["account"] == "gold_sub" and pp["desks"]["gold"]["account"] == "main"
          and pp["desks"]["crypto"]["account"] == "main" and pp["desks"][PC]["account"] == "crypto_sub"
          and pp["markets"]["XAUUSD"] == "XAUTUSD" and pp["confirm"] == WORDS, (row, list(pp["desks"])))
    sg = await M.status(PG)
    sp = next((x for x in sg["picks"] if (x["acct"], x["mkt"]) == ("YS-01", "XAUTUSD")), None)
    check("the desk's page lists it (added_at), and its notes end with the page-added ones",
          sp and sp["added_at"] and sp["cfg"]["contracts"] == 1 and sp["cfg"]["on"]
          and "Added from the Premium Strategies page" in sg["notes"][-1] and "YS-01" in sg["notes"][-1],
          (sp and sp.get("added_at"), sg["notes"][-1:]))
    t1 = V.paper(db, "YS-01", "XAUTUSD", 1, 3885.0, 3878.0, 3899.0)
    await V.cyc(db)
    ts = S.tr(db, PG, t1)
    check("its signal: a real trade of 1 lot on the gold sub-account; the original account, where no desk lists it, "
          "takes nothing", ts and ts["status"] == "open" and ts["contracts"] == 1 and S.size(fg, GOLD) == 1
          and not S.size(fm, GOLD) and S.tr(db, "gold", t1) is None, (ts and ts.get("status"), fg.pos, fm.pos))
    M._PRIORITY_SENT = None
    await M._publish_priority()
    pr = next((d for d in db.premium_meta.docs if d["_id"] == "live_priority"), {})
    check("the paper desk is told its book (live_priority)", "YS-01|XAUTUSD" in (pr.get("books") or []))

    section("P4. Kept over a restart; a stored row the desk cannot hold is left out")
    restart(PG)
    gone = ("YS-01", "XAUTUSD") not in M.DESKS[PG].pick
    sg = await M.status(PG)
    check("after a restart the first page read puts it back, LAST",
          gone and keys(PG)[-1] == ("YS-01", "XAUTUSD") and len(M.DESKS[PG].picks) == 13
          and any((x["acct"], x["mkt"]) == ("YS-01", "XAUTUSD") for x in sg["picks"]), keys(PG)[-2:])
    restart(PG)
    await V.cyc(db)
    check("... and so does the first pass, once (a pass never adds it twice)", keys(PG).count(("YS-01", "XAUTUSD")) == 1
          and len(M.DESKS[PG].picks) == 13 and M.DESKS[PG].pick[("YS-01", "XAUTUSD")] == p, len(M.DESKS[PG].picks))
    s = st_of(db, PG)
    junk = [{"acct": "BAD-1", "mkt": "BTCUSD", "product": "BTCUSD", "name": "x", "trades": 0, "sum_r": 0.0, "t": 0.0,
             "win": 0, "backtest": "x", "added_at": "2026-12-10T21:00:00+05:30"},              # a bitcoin book: not here
            {"acct": "BAD-2", "mkt": "XAUTUSD"},                                                  # not a whole pick
            "not a row",
            {**s["added_picks"][0]},                                                              # twice: once only
            {**s["added_picks"][0], "acct": "BAD-3", "added_at": None}]                           # no added_at
    s["added_picks"] = s["added_picks"] + junk
    changed = M._apply_added(PG, s["added_picks"])
    check("rows it cannot hold are left out, never fatal", not changed and keys(PG)[-1] == ("YS-01", "XAUTUSD")
          and len(M.DESKS[PG].picks) == 13 and not any(a.startswith("BAD") for a, _ in keys(PG)), keys(PG)[-3:])
    s["added_picks"] = s["added_picks"][:1]

    section("P5. A change waits for the desk's pass in progress (its lock)")
    accounts(db, "YS-01", "YS-02")
    lock = M._LOCKS[PG]
    await lock.acquire()
    task = asyncio.create_task(M.add_pick(PG, "YS-02|XAUTUSD", None, None, WORDS))
    await asyncio.sleep(0.05)
    waited = not task.done() and ("YS-02", "XAUTUSD") not in M.DESKS[PG].pick
    lock.release()
    r2 = await task
    check("the add waited while the pass held the lock, then went in", waited and r2["ok"]
          and keys(PG)[-2:] == [("YS-01", "XAUTUSD"), ("YS-02", "XAUTUSD")], (waited, r2.get("why")))

    section("P6. Removed: only one the page added, only with no trade of it open there")
    r = await M.remove_pick(PG, "RU-02|XAUTUSD")
    check("the desk's own strategy (the code's list) is not removed: switch it OFF instead",
          not r["ok"] and "own strategies" in r["why"] and ("RU-02", "XAUTUSD") in M.DESKS[PG].pick, r)
    r = await M.remove_pick(PG, "YS-01|XAUTUSD")
    check("refused while its real trade is open there", not r["ok"] and r.get("open") and "trade open" in r["why"]
          and ("YS-01", "XAUTUSD") in M.DESKS[PG].pick, r)
    r = await M.remove_pick(PG, "NOTON-1|XAUTUSD")
    check("one the desk does not list", not r["ok"] and "is not on" in r["why"], r)
    V.close_paper(db, t1, "target", 3899.0)
    V.advance(20)
    await V.cyc(db)
    if S.tr(db, PG, t1)["status"] != "closed":
        V.advance(20)
        await V.cyc(db)
    check("its paper trade closed: the real trade closed with it", S.tr(db, PG, t1)["status"] == "closed"
          and not S.size(fg, GOLD), (S.tr(db, PG, t1)["status"], fg.pos))
    r = await M.remove_pick(PG, "YS-01|XAUTUSD")
    s = st_of(db, PG)
    check("then removed: off the list and the state, the change in the log, the other page-added one kept",
          r["ok"] and ("YS-01", "XAUTUSD") not in M.DESKS[PG].pick and ("YS-02", "XAUTUSD") in M.DESKS[PG].pick
          and [x["acct"] for x in s["added_picks"]] == ["YS-02"] and "removed" in s["pick_log"][-1]["via"]
          and "YS-01|XAUTUSD" not in (await M.page_picks())["desks"][PG]["picks"], r)
    V.advance(60)
    t2 = V.paper(db, "YS-01", "XAUTUSD", 1, 3885.0, 3878.0, 3899.0)
    await V.cyc(db)
    check("its next signal: no trade there", S.tr(db, PG, t2) is None and not S.size(fg, GOLD), fg.pos)
    restart(PG)
    await V.cyc(db)
    check("and a restart does not bring it back", ("YS-01", "XAUTUSD") not in M.DESKS[PG].pick
          and ("YS-02", "XAUTUSD") in M.DESKS[PG].pick, keys(PG)[-2:])

    section("P7. To the Main Desk (the gold desk): the gold Set 01's own pick, at the lot size it has there")
    db, fm, fc, fg = S.scene()
    accounts(db)
    st_of(db, "gold")["sizing"] = "min"           # as on the server: each strategy's lots (the old suite sizes by risk)
    db.live_pgset01_state.docs.append({"_id": "state", "mode": "off", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                       "pin_fails": [], "pick_cfg": {"TNU-02|XAUTUSD": {"contracts": 7, "on": True}}})
    src = M.DESKS["premium_gold_set01"].pick[("TNU-02", "XAUTUSD")]
    n_gold = len(M.DESKS["gold"].picks)
    r = await M.add_pick("gold", "TNU-02|XAUTUSD", None, None, WORDS)
    pg_ = M.DESKS["gold"].pick.get(("TNU-02", "XAUTUSD"))
    check("added at 7 lots: the strategy's size on the account's other desk (one lot size a strategy)",
          r["ok"] and r["contracts"] == 7 and r["lots_from"] == "shared", r)
    check("the gold Set 01's own pick, unchanged but for added_at (name, record, backtest note, pick time)",
          pg_ is not None and replace(pg_, added_at=None) == replace(src, picked_at=src.picked_at or M.NEW_PICKED_AT_10)
          and pg_.picked_at == M.NEW_PICKED_AT_10, pg_)
    check("LAST on the gold desk, its own list untouched, still XAUTUSD only",
          len(M.DESKS["gold"].picks) == n_gold + 1 and M.DESKS["gold"].picks[-1] == pg_
          and M.DESKS["gold"].picks[:n_gold] == V._REAL_DESKS["gold"].picks and M.DESKS["gold"].products == ["XAUTUSD"])
    t3 = V.paper(db, "TNU-02", "XAUTUSD", -1, 3885.0, 3892.0, 3871.0)
    await V.cyc(db)
    tg = S.tr(db, "gold", t3)
    check("its signal: ONE real trade of 7 on the original account, by the gold desk (first in order); the gold Set 01 "
          "(off here) none", tg and tg["status"] == "open" and tg["contracts"] == 7 and S.size(fm, GOLD) == -7
          and S.tr(db, "premium_gold_set01", t3) is None, (tg and tg.get("status"), fm.pos))
    r = await M.add_pick("gold", f"{M.DESKS['gold'].picks[0].acct}|{M.DESKS['gold'].picks[0].mkt}", None, None, WORDS)
    check("one of the gold desk's own: already on it", not r["ok"] and r.get("already"), r)

    section("P8. The Main Desk's strategies to the sub-account desks: Factory, H1, bitcoin; ether joins; a size named")
    db, fm, fc, fg = S.scene({PG: REAL[PG], PC: REAL[PC]}, sub_live=(PG, PC))
    accounts(db, "EE-01")
    sf = next(p for p in M.DESKS["gold"].picks if p.src == M.GOLD_SF and (p.acct, p.mkt) not in M.DESKS[PG].pick)
    h1 = next(p for p in M.DESKS["gold"].picks if p.src == M.GOLD_H1 and (p.acct, p.mkt) not in M.DESKS[PG].pick)
    btc = next(p for p in M.DESKS["crypto"].picks if p.mkt == "BTCUSD" and (p.acct, p.mkt) not in M.DESKS[PC].pick)
    out = {}
    for desk, q in ((PG, sf), (PG, h1), (PC, btc)):
        out[q.acct] = await M.add_pick(desk, f"{q.acct}|{q.mkt}", None, None, WORDS)
    def copied(desk, q):
        x = M.DESKS[desk].pick.get((q.acct, q.mkt))
        return x is not None and replace(x, added_at=None, picked_at=None) == replace(q, picked_at=None) and x.added_at
    check("a Gold Desk Strategy Factory strategy and an H1 template to the Premium Gold Desk, a bitcoin desk strategy "
          "to the Premium Crypto Desk: each the Main Desk's own pick (its template too), one lot",
          all(r["ok"] and r["contracts"] == 1 for r in out.values()) and copied(PG, sf) and copied(PG, h1)
          and copied(PC, btc), {k: (r.get("ok"), r.get("why")) for k, r in out.items()})
    restart(PG, PC)
    await M.status(PG)
    check("kept over a restart (a Factory or H1 pick stored with its template)", copied(PG, sf) and copied(PG, h1)
          and copied(PC, btc), keys(PG)[-3:])
    r = await M.add_pick(PC, f"{sf.acct}|{sf.mkt}", None, None, WORDS)
    check("a gold strategy is never added to the crypto desk", not r["ok"] and "trades BTCUSD" in r["why"], r)
    r = await M.add_pick(PC, "EE-01|ETHUSD", 3, None, WORDS)
    pe = M.DESKS[PC].pick.get(("EE-01", "ETHUSD"))
    check("an ether book at the 3 lots the page names: ETHUSD joins the Premium Crypto Desk",
          r["ok"] and r["contracts"] == 3 and pe is not None and pe.product == "ETHUSD"
          and M.DESKS[PC].products == ["BTCUSD", "ETHUSD"], r)
    t4 = V.paper(db, "EE-01", "ETHUSD", -1, 1690.0, 1720.0, 1640.0)
    await V.cyc(db)
    te = S.tr(db, PC, t4)
    check("its signal: a real ETHUSD trade of 3 on the crypto sub-account only", te and te["status"] == "open"
          and te["contracts"] == 3 and S.size(fc, ETH) == -3 and not S.size(fm, ETH), (te and te.get("status"), fc.pos))

    section("P9. The routes")
    paths = {(m, x.path) for x in R.router.routes for m in getattr(x, "methods", ())}
    check("GET /live/page-picks, POST /live/desk/{desk}/add-pick and /remove-pick",
          {("GET", "/api/premium-paper/live/page-picks"), ("POST", "/api/premium-paper/live/desk/{desk}/add-pick"),
           ("POST", "/api/premium-paper/live/desk/{desk}/remove-pick")} <= paths)
    accounts(db, "EE-01", "YS-03")
    rr = await R.live_desk_add_pick(PG, {"key": "YS-03|XAUUSD", "confirm": WORDS, "contracts": 2}, _user={})
    check("add through the route: XAUUSD paper on XAUTUSD, at 2 lots; the page's lists in the answer",
          rr["ok"] and rr["contracts"] == 2 and rr["page"]["desks"][PG]["picks"]["YS-03|XAUUSD"]["contracts"] == 2
          and M.DESKS[PG].pick[("YS-03", "XAUUSD")].product == "XAUTUSD", rr.get("why"))
    rr = await R.live_desk_remove_pick(PG, {"key": "YS-03|XAUUSD"}, _user={})
    check("remove through the route", rr["ok"] and "YS-03|XAUUSD" not in rr["page"]["desks"][PG]["picks"], rr.get("why"))
    gp = await R.live_page_picks(_user={})
    check("GET page-picks: the four desks", gp["ok"] and set(gp["desks"]) == {"gold", "crypto", PG, PC})
    codes = []
    for fn, arg in ((R.live_desk_add_pick, {"key": "YS-03|XAUTUSD", "confirm": WORDS}), (R.live_desk_remove_pick, {"key": "x"})):
        try:
            await fn("nodesk", arg, _user={})
            codes.append(None)
        except S.HTTPException as exc:
            codes.append(exc.status_code)
    check("an unknown desk is 404", codes == [404, 404], codes)

    section("P10. A desk, the other or both (later on 10 Dec): the Main Desk's bitcoin desk takes a crypto strategy too")
    db, fm, fc, fg = S.scene({PC: REAL[PC]}, sub_live=(PC,))
    st_of(db, "crypto")["sizing"] = "min"          # as on the server: each strategy's lots (the old suite sizes by risk)
    accounts(db, "BB-01")
    n_c = len(M.DESKS["crypto"].picks)
    r = await M.add_pick("crypto", "BB-01|BTCUSD", None, None, WORDS)
    pb = M.DESKS["crypto"].pick.get(("BB-01", "BTCUSD"))
    check("a new Premium bitcoin book to the bitcoin desk (the Main Desk): one lot and ON, LAST, the desk's own list "
          "untouched, still BTCUSD and ETHUSD", r["ok"] and r["contracts"] == 1 and r["on"] and r["lots_from"] == "default"
          and pb is not None and pb.product == "BTCUSD" and pb.src == M.PREMIUM and pb.added_at
          and len(M.DESKS["crypto"].picks) == n_c + 1 and M.DESKS["crypto"].picks[-1] == pb
          and M.DESKS["crypto"].picks[:n_c] == V._REAL_DESKS["crypto"].picks
          and M.DESKS["crypto"].products == ["BTCUSD", "ETHUSD"], r)
    r = await M.add_pick(PC, "BB-01|BTCUSD", 2, None, WORDS)
    check("... and to the Premium Crypto Desk too (both), at the 2 lots the page names: lots of its own there, another "
          "Delta account (the bitcoin desk keeps 1)", r["ok"] and r["contracts"] == 2 and r["lots_from"] == "default"
          and ("BB-01", "BTCUSD") in M.DESKS[PC].pick
          and st_of(db, "crypto")["pick_cfg"]["BB-01|BTCUSD"]["contracts"] == 1, r)
    pp = await M.page_picks()
    bb = {x: pp["desks"][x]["picks"].get("BB-01|BTCUSD") for x in ("crypto", PC)}
    check("page_picks: the bitcoin desk on the main account, BTCUSD and ETHUSD; BB-01 on both, added, ON, each at its "
          "own lots", pp["desks"]["crypto"]["account"] == "main" and pp["desks"]["crypto"]["products"] == ["BTCUSD", "ETHUSD"]
          and all(v and v["added_at"] and v["on"] for v in bb.values())
          and (bb["crypto"]["contracts"], bb[PC]["contracts"]) == (1, 2), bb)
    t5 = V.paper(db, "BB-01", "BTCUSD", 1, 69000.0, 68800.0, 69400.0)
    await V.cyc(db)
    tc, tp = S.tr(db, "crypto", t5), S.tr(db, PC, t5)
    check("its signal: a real trade of 1 on the original account (the bitcoin desk) and one of 2 on the crypto "
          "sub-account (the Premium Crypto Desk) - a trade on each account",
          tc and tc["status"] == "open" and tc["contracts"] == 1 and tp and tp["status"] == "open"
          and tp["contracts"] == 2 and S.size(fm, BTC) == 1 and S.size(fc, BTC) == 2,
          (tc and tc.get("status"), tp and tp.get("status"), fm.pos, fc.pos))
    r = await M.remove_pick("crypto", "BB-01|BTCUSD")
    check("unticked on the bitcoin desk while its trade is open there: not removed (open)",
          not r["ok"] and r.get("open") and "trade open on the bitcoin desk" in r["why"]
          and ("BB-01", "BTCUSD") in M.DESKS["crypto"].pick, r)
    r = await M.set_pick("BB-01|BTCUSD", None, False, None, None, desk="crypto")
    cfg_c, cfg_p = st_of(db, "crypto")["pick_cfg"]["BB-01|BTCUSD"], st_of(db, PC)["pick_cfg"]["BB-01|BTCUSD"]
    check("... so the page switches it OFF there, with no words; the Premium Crypto Desk's switch and lots untouched",
          r["ok"] and not cfg_c["on"] and cfg_p["on"] and cfg_p["contracts"] == 2, (r.get("why"), cfg_c, cfg_p))
    V.close_paper(db, t5, "target", 69400.0)
    V.advance(20)
    await V.cyc(db)
    if S.tr(db, "crypto", t5)["status"] != "closed" or S.tr(db, PC, t5)["status"] != "closed":
        V.advance(20)
        await V.cyc(db)
    check("its paper trade closed: both real trades closed with it (switched OFF, the open one was still managed)",
          S.tr(db, "crypto", t5)["status"] == "closed" and S.tr(db, PC, t5)["status"] == "closed"
          and not S.size(fm, BTC) and not S.size(fc, BTC),
          (S.tr(db, "crypto", t5)["status"], S.tr(db, PC, t5)["status"], fm.pos, fc.pos))
    r = await M.remove_pick("crypto", "BB-01|BTCUSD")
    check("then removed from the bitcoin desk: only the Premium Crypto Desk lists it",
          r["ok"] and ("BB-01", "BTCUSD") not in M.DESKS["crypto"].pick and ("BB-01", "BTCUSD") in M.DESKS[PC].pick
          and "BB-01|BTCUSD" not in (await M.page_picks())["desks"]["crypto"]["picks"], r)
    V.advance(60)
    t6 = V.paper(db, "BB-01", "BTCUSD", 1, 69000.0, 68800.0, 69400.0)
    await V.cyc(db)
    t6p = S.tr(db, PC, t6)
    check("its next signal: a real trade of 2 on the crypto sub-account only", S.tr(db, "crypto", t6) is None
          and t6p and t6p["status"] == "open" and t6p["contracts"] == 2 and not S.size(fm, BTC) and S.size(fc, BTC) == 2,
          (t6p and t6p.get("status"), fm.pos, fc.pos))
    s01 = st_of(db, "premium_set01")               # the bitcoin Set 01's state (the passes above wrote one): SA-02 at 3
    if s01:
        s01["pick_cfg"] = {**(s01.get("pick_cfg") or {}), "SA-02|ETHUSD": {"contracts": 3, "on": True}}
    else:
        db.live_pset01_state.docs.append({"_id": "state", "mode": "off", "since": V.CLOCK[0] - 3600, "errors_in_row": 0,
                                          "pin_fails": [], "pick_cfg": {"SA-02|ETHUSD": {"contracts": 3, "on": True}}})
    src = M.DESKS["premium_set01"].pick[("SA-02", "ETHUSD")]
    r = await M.add_pick("crypto", "SA-02|ETHUSD", None, None, WORDS)
    pe = M.DESKS["crypto"].pick.get(("SA-02", "ETHUSD"))
    check("an ether book of the bitcoin Set 01 to the bitcoin desk: the Set 01's own pick (name, record), at its 3 lots "
          "there (one lot size a strategy on an account)", r["ok"] and r["contracts"] == 3 and r["lots_from"] == "shared"
          and pe is not None and replace(pe, added_at=None, picked_at=None) == replace(src, picked_at=None), r)
    own = M.DESKS["crypto"].picks[0]
    r1 = await M.add_pick("crypto", f"{own.acct}|{own.mkt}", None, None, WORDS)
    r2 = await M.remove_pick("crypto", f"{own.acct}|{own.mkt}")
    check("one of the bitcoin desk's own: already on it, and never removed from the page (switched OFF instead)",
          not r1["ok"] and r1.get("already") and not r2["ok"] and "own strategies" in r2["why"], (r1, r2))

    section("P11. A Strategy Factory strategy that no desk lists (24 Dec 2026), on both gold desks")
    NEW = ("SF0023", "SF0310", "SF0469", "SF0484")
    db, fm, fc, fg = S.scene({PG: REAL[PG]}, sub_live=(PG,))
    st_of(db, "gold")["sizing"] = "min"            # as on the server: each strategy's lots
    accounts(db)
    check("none of the four is on any desk by itself: the code lists none of them",
          not any(p.acct in NEW for d in V._REAL_DESKS.values() for p in d.picks))

    def tab(pid, sid, side="BUY", stop=3878.0, target=3906.0, r=None, ago=30):
        """A position on the Gold Desk's Strategy Factory tab: open, or closed at `r` times what it risked."""
        qty = 1111.11 / 3885.0
        at = utc_naive(V.CLOCK[0] - ago)
        M._sf_coll().docs.append({
            "position_id": pid, "desk": "gold", "strategy_id": sid, "strategy_name": f"{sid} name", "symbol": "XAUTUSD",
            "signal_side": side, "side": side, "kind": "perp", "entry_px": 3885.0, "under_entry": 3885.0, "stop": stop,
            "target": target, "capital_deployed": 1111.11, "status": "OPEN" if r is None else "CLOSED", "opened_at": at,
            "closed_at": None if r is None else at, "exit_px": None if r is None else 3885.0,
            "exit_reason": None if r is None else "target", "under_ltp": 3885.0, "pattern": "p",
            "realized_pnl": None if r is None else r * abs(3885.0 - stop) * qty})
        return "SF|" + pid

    for i, x in enumerate((1.5, -1.0, 2.0)):
        tab(f"old{i}", "SF0023", r=x, ago=90000 - i)
    tab("other", "SF0310", r=-1.0, ago=80000)                 # another strategy's: not in SF0023's record
    before = keys(PG)
    no = {"an id the Factory does not have": (await M.add_pick(PG, "SF9999|XAUTUSD", None, None, WORDS), "no Premium paper account"),
          "the same strategy under gold's other key (it would trade every signal twice)":
              (await M.add_pick(PG, "SF0023|XAUUSD", None, None, WORDS), "no Premium paper account"),
          "on the crypto desk": (await M.add_pick(PC, "SF0023|XAUTUSD", None, None, WORDS), "trades BTCUSD"),
          "without REAL MONEY": (await M.add_pick(PG, "SF0023|XAUTUSD", None, None, "yes"), "REAL MONEY")}
    real_coll = M._sf_coll

    class Down:
        def find(self, *a, **k):
            raise RuntimeError("the Factory's store is down")
    M._sf_coll = lambda: Down()
    no["the tab cannot be read"] = (await M.add_pick(PG, "SF0023|XAUTUSD", None, None, WORDS), "could not be read")
    M._sf_coll = real_coll
    check("refused, saying why: " + "; ".join(no), all(not r["ok"] and w in r["why"] for r, w in no.values()),
          {k: r.get("why") for k, (r, w) in no.items()})
    check("... and nothing written", keys(PG) == before and not st_of(db, PG).get("added_picks")
          and not (st_of(db, PG).get("pick_cfg") or {}).get("SF0023|XAUTUSD"), keys(PG)[-2:])
    r = await M.add_pick(PG, "SF0023|XAUTUSD", 1, None, WORDS, name="ignored: the Factory has a name")
    q = M.DESKS[PG].pick.get(("SF0023", "XAUTUSD"))
    listed = next(p for p in M.DESKS["gold"].picks if p.src == M.GOLD_SF)
    mean, sd = statistics.mean([1.5, -1.0, 2.0]), statistics.stdev([1.5, -1.0, 2.0])
    check("added: a Factory pick like the listed ones (its id its template), its note only how the Factory graded it, the "
          "catalogue's name, its own closed positions its record, its pick time the add, LAST, one lot and ON",
          r["ok"] and r["contracts"] == 1 and r["on"] and r["lots_from"] == "default" and q is not None and q.src == M.GOLD_SF
          and q.template == "SF0023" and q.product == "XAUTUSD" and listed.backtest.startswith(q.backtest + ", and its forward")
          and q.name == "Gold Desk Strategy Factory: Triple Top / Bottom · 4h"
          and (q.trades, q.sum_r, q.win) == (3, 2.5, 67) and abs(q.t - round(mean / (sd / math.sqrt(3)), 2)) < 1e-9
          and q.added_at and q.picked_at == q.added_at and keys(PG) == before + [("SF0023", "XAUTUSD")], (r.get("why"), q))
    check("on the page with its source",
          (await M.page_picks())["desks"][PG]["picks"]["SF0023|XAUTUSD"]["src"] == M.GOLD_SF)
    r = await M.add_pick(PG, "SF0023|XAUTUSD", None, None, WORDS)
    check("a second time: already on it", not r["ok"] and r.get("already"), r)
    r = await M.add_pick("gold", "SF0023|XAUTUSD", 1, None, WORDS)
    g = M.DESKS["gold"].pick.get(("SF0023", "XAUTUSD"))
    check("to the gold desk (the Main Desk) too: the same pick, one lot there", r["ok"] and r["contracts"] == 1
          and g is not None and replace(g, added_at=None) == replace(q, added_at=None)
          and M.DESKS["gold"].picks[-1] == g, (r.get("why"), g))
    restart("gold", PG)
    check("a restart forgets the lists ...", ("SF0023", "XAUTUSD") not in M.DESKS[PG].pick and ("SF0023", "XAUTUSD") not in M.DESKS["gold"].pick)
    s1 = tab("n1", "SF0023")                       # a new signal of it; and one of a Factory strategy no desk has
    s2 = tab("n2", "SF0310", side="SELL", stop=3892.0, target=3864.0)
    M._PRIORITY_SENT = None
    await V.cyc(db)
    a, b = S.tr(db, "gold", s1), S.tr(db, PG, s1)
    check("... and the first pass puts them back: its signal is a real XAUTUSD trade of one lot on each account, with the "
          "position's own stop and target",
          all(x is not None and x["status"] == "open" and x["contracts"] == 1 and x["product"] == "XAUTUSD" and x["side"] == 1
              and x["acct"] == "SF0023" and abs(float(x["legs"]["stop"]) - 3878.0) < 1e-6
              and abs(float(x["legs"]["target"]) - 3906.0) < 1e-6 for x in (a, b))
          and S.size(fm, GOLD) == 1 and S.size(fg, GOLD) == 1,
          (a and (a.get("status"), a.get("reason"), a.get("legs")), b and (b.get("status"), b.get("reason")), fm.pos, fg.pos))
    check("a Factory strategy that nobody added is not traded (SF0310), nor the added one's old closed positions",
          S.tr(db, "gold", s2) is None and S.tr(db, PG, s2) is None
          and not any(S.tr(db, d, f"SF|old{i}") for d in ("gold", PG) for i in range(3)))
    doc = next((d for d in db.premium_meta.docs if d["_id"] == "live_priority"), None)
    check("the paper desk's list of books names no Factory strategy", doc is not None
          and not any(x.startswith("SF") for x in doc["books"]), doc and doc["books"][-3:])
    r = await M.remove_pick(PG, "SF0023|XAUTUSD")
    check("not removed while its trade is open", not r["ok"] and r.get("open") and ("SF0023", "XAUTUSD") in M.DESKS[PG].pick, r)
    pos = next(d for d in M._sf_coll().docs if d["position_id"] == "n1")
    pos.update(status="CLOSED", exit_px=3906.0, exit_reason="target", realized_pnl=6.0, closed_at=utc_naive(V.CLOCK[0]))
    for _ in range(3):
        V.advance(20)
        await V.cyc(db)
    check("its position closed on the tab: both real trades closed with it", S.tr(db, "gold", s1)["status"] == "closed"
          and S.tr(db, PG, s1)["status"] == "closed" and not S.size(fm, GOLD) and not S.size(fg, GOLD),
          (S.tr(db, "gold", s1)["status"], S.tr(db, PG, s1)["status"], fm.pos, fg.pos))
    r = await M.remove_pick(PG, "SF0023|XAUTUSD")
    check("then removed from the Premium Gold Desk; the gold desk keeps it", r["ok"] and ("SF0023", "XAUTUSD") not in M.DESKS[PG].pick
          and ("SF0023", "XAUTUSD") in M.DESKS["gold"].pick, r)
    out = {x: await M.add_pick(d, f"{x}|XAUTUSD", 1, None, WORDS) for x in NEW[1:] for d in ("gold", PG)}
    names = {x: M.DESKS[PG].pick[(x, "XAUTUSD")].name.split(": ", 1)[1] for x in NEW[1:]}
    check("the other three of the owner's four: added on both, each by its own name", all(r["ok"] for r in out.values())
          and names == {"SF0310": "Change of Character · 4h", "SF0469": "Breakout + Volume + HTF Trend · 4h",
                        "SF0484": "Squeeze + Momentum + Volume · 4h"}, (names, {k: r.get("why") for k, r in out.items()}))

    finish()


if __name__ == "__main__":
    asyncio.run(main())
