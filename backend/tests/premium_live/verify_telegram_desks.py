"""1 Jan 2027, the owner: "create a module, Delta Live Telegram Trading; configuration in the Telegram Signals module at each
channel level, where I can add the channel's signals for live trading; if I add there, the channel's signals take positions
here; two desks, one crypto and one gold; the same accounts: gold to the Premium Gold Desk, crypto to the Premium Crypto Desk".

Two desks of premium_live (telegram_delta.py says how). What this pins down:
- the registry: LAST, OFF, empty, their own collections and order-id salts, on the two sub-accounts; the Premium desks stay the
  accounts' first desks; the Premium Strategies page cannot add to them;
- a channel: added only with the words, ON at its lots, kept over a restart, its own switch and lots, removed only flat;
- which signals: only posted after the channel was added and last switched ON, only reached while the desk is live, only within
  10 minutes, never past half way to the first target, never across a wide spread, never while the reader is silent;
- the size: gold lots are contracts, a crypto lot is one bitcoin contract's money, shared out over the targets; a dollar risk
  when the desk is set so;
- every part its own trade with the signal's stop and its own target, on the right sub-account, at 10x on every coin;
- what closes: its own stop or target, the channel's close, 7 days - never the reader's silence, its own count of the signal, a
  signal that cannot be found or read;
- the account shared with the Premium desk: one netted position, the books check, the safety stop and the page over both;
- the page: a row a signal with what the desk did, the reader's pulse, every open trade of the account;
- the quick look: the desk's pass at once when the reader opens a signal, through Main Control.

Run:  python backend/tests/premium_live/verify_telegram_desks.py
It reuses verify_sub_accounts' fake accounts (faked at the HTTP layer), clock and helpers - no network, no database.
"""

import asyncio
import sys
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_sub_accounts as S  # noqa: E402  (the three fake accounts, the helpers; its main() does not run)
import _harness as H  # noqa: E402

V, M, R = S.V, S.M, S.R
TG = M.TG
check, section, finish = V.check, V.section, V.finish
WORDS, C, G, PC, PG = "REAL MONEY", "tg_crypto", "tg_gold", "premium_crypto_desk", "premium_gold_desk"
NOW = V.CLOCK

# more of Delta's own coins, as its public list gave them on 1 Jan 2027
V.SPECS.update({
    "SOLUSD": {"id": 14823, "cv": "1", "tick": "0.0001", "mm": "0.5", "taker": "0.0005", "spread": 0.02, "lev": 50},
    "DOGEUSD": {"id": 14745, "cv": "100", "tick": "0.00001", "mm": "1", "taker": "0.0005", "spread": 0.00002, "lev": 20},
    "1000PEPEUSD": {"id": 25000, "cv": "1000", "tick": "0.0000001", "mm": "2.5", "taker": "0.0005", "spread": 0.0000004, "lev": 20},
    "THINUSD": {"id": 25001, "cv": "1", "tick": "0.0001", "mm": "5", "taker": "0.0005", "spread": 0.001, "lev": 10}})
V.BY_ID.update({v["id"]: k for k, v in V.SPECS.items()})
MID = {"SOLUSD": 60.0, "DOGEUSD": 0.046, "1000PEPEUSD": 0.0037, "THINUSD": 1.0, "BTCUSD": 50000.0, "XAUTUSD": 3570.0}
BTC, XAU, SOL, DOGE, PEPE, THIN = (V.SPECS[s]["id"] for s in ("BTCUSD", "XAUTUSD", "SOLUSD", "DOGEUSD", "1000PEPEUSD", "THINUSD"))

_plain = H._match


def _match(doc, q):
    """The harness's query match, and $exists (a signal's `plan` is written once)."""
    for k, c in q.items():
        if isinstance(c, dict) and "$exists" in c and (H._get(doc, k) is not None) != c["$exists"]:
            return False
    return _plain(doc, {k: c for k, c in q.items() if not (isinstance(c, dict) and "$exists" in c)})


H._match = _match


def scene(picks=None, live=(C, G), lots="min"):
    """Three fake accounts, the two Telegram desks live (or `live`), the reader's pulse fresh."""
    db, fm, fc, fg = S.scene(picks or {}, tuple(k for k in (picks or {})))
    for f in (fm, fc, fg):
        f.mid.update(MID)
    for k in (C, G):
        M.DESKS[k] = replace(V._REAL_DESKS[k])
    for k in live:
        getattr(db, M.DESKS[k].state_coll).docs.append(
            {"_id": "state", "mode": "live", "since": NOW[0] - 3600, "errors_in_row": 0, "pin_fails": [], "products": {},
             "sizing": lots})
    db.tg_live_meta.docs.append({"_id": "reader", "at": NOW[0], "channels": {}})
    M._QUOTES.clear()
    TG._GO["n"] = None
    M._ADDED_LOADED["done"] = False
    M._CUR.set("gold")
    return db, fm, fc, fg


def price(fakes, sym, px):
    """The market moves: the same on every fake account (the watcher reads a quote as the original one)."""
    for f in fakes:
        f.set_price(sym, px)


def beat(db):
    db.tg_live_meta.docs[0]["at"] = NOW[0]


async def cyc(db, pulse=True):
    if pulse:
        beat(db)
    return await V.cyc(db)


def sig(db, desk, ch, post, side, px, stop, tps, *, posted=30, opened=5, s="open", sym=None, lim=None, **kw):
    """A signal as the reader writes it, its entry price reached `opened` seconds ago."""
    sym = sym or TG.SIZED_IN[desk]
    d = {"_id": f"{ch}-{post}-0", "desk": desk, "ch": ch, "post": post, "url": f"https://t.me/{ch}/{post}", "text": "a post",
         "t": NOW[0] - posted, "seen": NOW[0] - posted + 4, "side": side, "sym": sym, "coin": sym, "e": [px, px], "ek": "at",
         "tp": tps, "sl": stop, "s": s}
    if s in ("open", "end"):
        d.update(open_t=NOW[0] - opened, px=px, stop=stop, tps=tps, last=px,
                 lim=lim if lim is not None else (px + (tps[0] - px) / 2 if tps else None))
    d.update(kw)
    db.tg_live_signals.docs.append(d)
    return d["_id"]


def doc(db, sid):
    return next(d for d in db.tg_live_signals.docs if d["_id"] == sid)


def parts(db, desk, sid):
    return sorted((t for t in getattr(db, M.DESKS[desk].trades_coll).docs if t["_id"].startswith(f"TG|{sid}|")),
                  key=lambda t: t["_id"])


def held(db, desk, sid):
    return [t for t in parts(db, desk, sid) if t["status"] in ("open", "closing")]


def st(db, desk):
    return getattr(db, M.DESKS[desk].state_coll).docs[0]


async def added(db, desk, ch, lots=1, ago=600):
    """A channel added `ago` seconds ago."""
    NOW[0] -= ago
    r = await M.add_pick(desk, f"{ch}|{TG.MARKET[desk]}", lots, confirm=WORDS, name=f"{ch} name")
    NOW[0] += ago
    assert r["ok"], r
    return r


async def main():
    M._read_fx = V._fake_fx
    M.STAYS_ON, M.REQUIRE_PIN, M.ONE_TRADE_A_SIGNAL = True, False, V.PROD_ONE
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = V.PROD_APP_TARGET, V.PROD_APP_STOP      # gold as the server runs it
    S.key_files()

    section("T1. The registry: two desks, last, OFF, empty, each on its Premium desk's sub-account")
    dc, dg = V._REAL_DESKS[C], V._REAL_DESKS[G]
    check("they come last, titled as the page names them", list(V._REAL_DESKS)[-2:] == [C, G]
          and (dc.title, dg.title) == ("Telegram Crypto Desk", "Telegram Gold Desk"))
    check("crypto on the Premium Crypto Desk's sub-account, gold on the Premium Gold Desk's",
          dc.account == V._REAL_DESKS[PC].account == "crypto_sub" and dg.account == V._REAL_DESKS[PG].account == "gold_sub")
    check("empty, every signal followed, their own collections and order-id salts",
          not dc.picks and not dg.picks and dc.follow_all and dg.follow_all
          and len({d.state_coll for d in V._REAL_DESKS.values()}) == len({d.trades_coll for d in V._REAL_DESKS.values()}) == 10
          and dc.cid_salt and dg.cid_salt and len({dc.cid_salt, dg.cid_salt, "pcdesk|", "pgdesk|"}) == 4)
    db, fm, fc, fg = scene(live=())
    check("the Premium desks stay each account's first desk, and keep the gold safety stop",
          M._lead("crypto_sub") == PC and M._lead("gold_sub") == PG)
    with M._use(G):
        check("the gold account's safety stop is still kept by the Premium Gold Desk", M._owner("XAUTUSD") == PG)
    check("the Premium Strategies page does not offer them", not {C, G} & set((await M.page_picks())["desks"])
          and not {C, G} & set(M.PAGE_DESKS))
    r = await cyc(db)
    s = await M.status(C)
    check("OFF until the owner switches them on", r[C]["mode"] == r[G]["mode"] == "off" and s["mode"] == "off"
          and s["picks"] == [] and "No channel is on this desk now" in " ".join(s["notes"]), s["mode"])
    r = await M.set_mode("live", confirm="yes", desk=G)
    check("switching one on needs the words", not r["ok"] and (await M.status(G))["mode"] == "off", r)
    r = await M.set_mode("live", confirm=WORDS, desk=G)
    check("... and with them it is live, empty as it is", r["ok"] and (await M.status(G))["mode"] == "live", r)

    section("T2. A channel: added with the words, ON at its lots, kept, switched, removed")
    db, fm, fc, fg = scene()
    for what, desk, key, lots, words in (
            ("no words", G, "goldchan|GOLD", 1, None), ("a crypto key on the gold desk", G, "goldchan|CRYPTO", 1, WORDS),
            ("a dot in the name", G, "gold.chan|GOLD", 1, WORDS), ("a $ name", G, "$goldchan|GOLD", 1, WORDS),
            ("no market", G, "goldchan", 1, WORDS), ("0 lots", G, "goldchan|GOLD", 0, WORDS),
            ("half a lot", G, "goldchan|GOLD", 1.5, WORDS), ("251 gold lots", G, "goldchan|GOLD", 251, WORDS),
            ("11 crypto lots", C, "coinchan|CRYPTO", 11, WORDS), ("a Premium strategy", G, "SF0451|XAUTUSD", 1, WORDS)):
        r = await M.add_pick(desk, key, lots, confirm=words)
        check(f"refused: {what}", not r["ok"] and r.get("why"), r)
    check("nothing was listed", not M.DESKS[G].picks and not M.DESKS[C].picks)
    r = await R.live_desk_add_pick(G, {"key": "goldchan|GOLD", "contracts": 3, "confirm": WORDS, "name": "Gold <Chan>"}, _user={})
    check("added with the words: ON at 3 lots", r["ok"] and r["contracts"] == 3 and r["on"] is True, r)
    p = M.DESKS[G].pick.get(("goldchan", "GOLD"))
    check("its Pick: the gold product, its source, its own time", p and p.product == "XAUTUSD" and p.src == TG.TELEGRAM
          and p.added_at and p.name == "Gold <Chan>", p)
    check("the answer carries the page's view of both desks", r["page"]["desks"][G]["picks"]["goldchan|GOLD"]["on"] is True
          and r["page"]["desks"][C]["picks"] == {}, r["page"])
    r = await M.add_pick(G, "goldchan|GOLD", 5, confirm=WORDS)
    check("the same again: already there, its lots unchanged", not r["ok"] and r.get("already")
          and st(db, G)["pick_cfg"]["goldchan|GOLD"]["contracts"] == 3, r)
    M.DESKS[G] = replace(M.DESKS[G], picks=())
    M._ADDED_LOADED["done"] = False
    await cyc(db)
    check("after a restart the next pass lists it again", ("goldchan", "GOLD") in M.DESKS[G].pick)
    junk = [{"acct": "x.y", "mkt": "GOLD"}, "text", {**asdict(p), "acct": "other", "product": "BTCUSD"},
            {**asdict(p), "acct": "late", "added_at": None}, {**asdict(p), "acct": "prem", "src": "premium"}]
    st(db, G)["added_picks"] = junk + st(db, G)["added_picks"]
    await cyc(db)
    check("a stored row that is not a channel of the desk is left out, never fatal",
          [q.acct for q in M.DESKS[G].picks] == ["goldchan"], [q.acct for q in M.DESKS[G].picks])
    r1 = await M.set_pick("goldchan|GOLD", contracts=5, desk=G)
    r2 = await M.set_pick("goldchan|GOLD", contracts=5, confirm=WORDS, desk=G)
    r3 = await M.set_pick("goldchan|GOLD", contracts=300, confirm=WORDS, desk=G)
    r4 = await M.set_pick("goldchan|GOLD", contracts=2, desk=G)
    check("more lots need the words, fewer do not, 300 is refused", not r1["ok"] and r2["ok"] and not r3["ok"]
          and "from 1 to 250" in r3["why"] and r4["ok"] and st(db, G)["pick_cfg"]["goldchan|GOLD"]["contracts"] == 2, (r1, r3))

    section("T3. Gold: one signal, its lots shared out over the targets, each part with its own stop and target")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 7)
    a = sig(db, G, "goldchan", 11, 1, 3570.0, 3560.0, [3576.0, 3582.0, 3590.0])
    await cyc(db)
    ps = parts(db, G, a)
    check("7 lots over three targets: 3, 2 and 2 contracts, three trades", [(t["contracts"], t["target"], t["status"]) for t in ps]
          == [(3, 3576.0, "open"), (2, 3582.0, "open"), (2, 3590.0, "open")], [(t["contracts"], t["target"], t["status"]) for t in ps])
    check("on the gold sub-account only, 7 contracts long", S.size(fg, XAU) == 7 and not fc.pos and not fm.pos, fg.pos)
    check("every part has the signal's stop on Delta and its target watched by this server (gold's rule)",
          all(float(t["legs"]["stop"]) == 3560.0 and t["legs"]["stop_id"] and float(t["legs"]["target_app"]) == t["target"] for t in ps),
          [t["legs"] for t in ps])
    check("each names its channel and its post", all(t["acct"] == "goldchan" and t["signal"]["url"] == "https://t.me/goldchan/11"
                                                     and t["signal"]["part"] == i + 1 and t["signal"]["of"] == 3
                                                     for i, t in enumerate(ps)), ps[0].get("signal"))
    n = len(fg.orders)
    await cyc(db)
    await cyc(db)
    check("the next passes send nothing more", len(fg.orders) == n and len(parts(db, G, a)) == 3)
    safe = [o for o in fg.stops.values() if o.get("reduce_only") and o["state"] == "pending"]
    check("one safety stop covers the account's 7 contracts", len(safe) == 1 and int(safe[0]["size"]) >= 7 and "safety" not in str(st(db, G).keys()), safe)
    V.advance(60)
    price((fm, fc, fg), "XAUTUSD", 3576.5)
    beat(db)
    M._LIVEQ.clear()
    M._WATCH_ROWS.update(at=0.0, rows=[])
    await M._watch_once()
    ps = parts(db, G, a)
    check("target 1 reached: part 1 closed by the watcher within its second, the others stay",
          [t["status"] for t in ps] == ["closed", "open", "open"] and ps[0]["pnl_usd"] > 0 and S.size(fg, XAU) == 4,
          [(t["status"], t.get("close_reason"), t.get("pnl_usd")) for t in ps])
    V.advance(60)
    price((fm, fc, fg), "XAUTUSD", 3559.5)
    await cyc(db)
    ps = parts(db, G, a)
    check("the stop reached: the other two closed there", [t["status"] for t in ps] == ["closed"] * 3 and XAU not in fg.pos
          and all(t["pnl_usd"] < 0 for t in ps[1:]), [(t["status"], t.get("close_reason")) for t in ps])
    b = sig(db, G, "goldchan", 12, -1, 3559.5, 3566.0, [3552.0, 3540.0])
    price((fm, fc, fg), "XAUTUSD", 3559.5)
    await M.set_pick("goldchan|GOLD", contracts=1, desk=G)
    await cyc(db)
    check("1 lot with two targets: one contract, to the first target", [(t["contracts"], t["target"], t["side"]) for t in
                                                                       parts(db, G, b)] == [(1, 3552.0, -1)])

    section("T4. Which signals: after the channel was added and switched ON, reached while live, in time")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 1, ago=600)
    old = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0], posted=900, opened=5)
    other = sig(db, G, "nochan", 2, 1, 3570.0, 3560.0, [3580.0])
    wait = sig(db, G, "goldchan", 3, 1, 3565.0, 3560.0, [3580.0], s="wait")
    wrong = sig(db, C, "goldchan", 4, 1, 50000.0, 49000.0, [52000.0])
    await cyc(db)
    check("not one posted before the channel was added, of a channel not added, still waiting for its price, or of the other desk",
          not fg.orders and not fc.orders and not db.live_tggold_trades.docs, db.live_tggold_trades.docs)
    await M.set_pick("goldchan|GOLD", on=False, desk=G)
    off = sig(db, G, "goldchan", 5, 1, 3570.0, 3560.0, [3580.0], posted=10, opened=3)
    await cyc(db)
    check("the channel OFF: nothing", not fg.orders)
    V.advance(30)
    r = await M.set_pick("goldchan|GOLD", on=True, desk=G)
    check("switching it ON needs the words", not r["ok"], r)
    r = await M.set_pick("goldchan|GOLD", on=True, confirm=WORDS, desk=G)
    await cyc(db)
    check("switched ON again: what it posted while OFF is not taken afterwards", r["ok"] and not fg.orders, fg.orders)
    V.advance(5)
    good = sig(db, G, "goldchan", 6, 1, 3570.0, 3560.0, [3580.0], posted=3, opened=1)
    await cyc(db)
    check("the next one is", len(held(db, G, good)) == 1, parts(db, G, good))
    r = await M.set_pick("goldchan|GOLD", contracts=2, confirm=WORDS, desk=G)
    check("changing the lots keeps the time it was switched on", r["ok"] and st(db, G)["pick_cfg"]["goldchan|GOLD"]["on_at"] < NOW[0])
    db, fm, fc, fg = scene(live=())
    await added(db, G, "goldchan", 1)
    early = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0], opened=20)
    await cyc(db)
    await M.set_mode("live", confirm=WORDS, desk=G)
    await cyc(db)
    check("its entry reached before the desk went live: not taken", not fg.orders, fg.orders)
    V.advance(60)
    later = sig(db, G, "goldchan", 2, 1, 3570.0, 3560.0, [3580.0], posted=300, opened=5)
    await cyc(db)
    check("posted before, reached after: taken", len(held(db, G, later)) == 1)
    assert old and other and wait and wrong and off and early

    section("T5. Late, too far, a wide spread, a silent reader: it waits, and is left after 10 minutes")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 2)
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    price((fm, fc, fg), "XAUTUSD", 3575.5)
    r = await cyc(db)
    w = (await M.status(G))["signals"]
    check("the price past half way to the first target: it waits", not fg.orders and r[G].get("waiting") == 2
          and w[0]["desk"]["status"] == "waiting" and "half way" in w[0]["desk"]["why"], (r[G], w[0]["desk"]))
    V.advance(120)
    price((fm, fc, fg), "XAUTUSD", 3571.0)
    await cyc(db)
    check("back near the entry: both parts go in", len(held(db, G, a)) == 2)
    b = sig(db, G, "goldchan", 2, 1, 3570.0, 3560.0, [3580.0], opened=590)
    price((fm, fc, fg), "XAUTUSD", 3576.0)
    await cyc(db)
    V.advance(20)
    await cyc(db)
    t = parts(db, G, b)
    check("never in within 10 minutes: left, with the reason", t[0]["status"] == "skipped" and "10 minutes" in t[0]["reason"]
          and "half way" in t[0]["reason"], t[0].get("reason"))
    price((fm, fc, fg), "XAUTUSD", 3570.0)
    await cyc(db)
    check("... and not taken later", parts(db, G, b)[0]["status"] == "skipped")
    c = sig(db, G, "goldchan", 3, 1, 3570.0, 3560.0, [3580.0])
    NOW[0] += 130
    n = len(fg.orders)
    await cyc(db, pulse=False)
    check("the reader silent for over 2 minutes: nothing is opened", len(fg.orders) == n and not held(db, G, c))
    await cyc(db)
    check("... and when it is back, in time, it is", len(held(db, G, c)) == 1)
    d = sig(db, G, "goldchan", 4, 1, 3570.0, 3560.0, [3580.0])
    was, V.SPECS["XAUTUSD"]["spread"] = V.SPECS["XAUTUSD"]["spread"], 40.0
    n = len(fg.orders)
    M._QUOTES.clear()
    await cyc(db)
    V.SPECS["XAUTUSD"]["spread"] = was
    check("buyers and sellers over 1% apart: it waits", len(fg.orders) == n and not parts(db, G, d))

    section("T6. What closes a real trade, and what never does")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 2)
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    await cyc(db)
    doc(db, a).update(s="end", why="stop", end_t=NOW[0], exit=3560.0, r=-1.1)
    await cyc(db)
    check("the reader counts the signal as stopped, Delta does not: the trades stay with their own stops", len(held(db, G, a)) == 2)
    doc(db, a).update(s="end", why="target", r=1.5)
    await cyc(db)
    check("... nor for its targets", len(held(db, G, a)) == 2)
    for _ in range(4):
        V.advance(1800)
        await cyc(db, pulse=False)
    check("the reader silent for two hours: the trades stay", len(held(db, G, a)) == 2)
    keep = doc(db, a)
    db.tg_live_signals.docs.remove(keep)
    for _ in range(4):
        V.advance(600)
        await cyc(db)
    check("the signal cannot be found: the trades stay", len(held(db, G, a)) == 2)
    db.tg_live_signals.docs.append(keep)
    real_find = db.tg_live_signals.find

    def broken(*a_, **k_):
        raise RuntimeError("no answer")
    db.tg_live_signals.find = broken
    r = await cyc(db)
    check("the signals cannot be read: the trades wait, both desks' passes go on and say so", len(held(db, G, a)) == 2
          and all("error" not in r[k] and "could not be read" in r[k].get("telegram", "") for k in (C, G)), (r[C], r[G]))
    db.tg_live_signals.find = real_find
    keep.update(s="end", why="channel")
    await cyc(db)
    ps = parts(db, G, a)
    check("the channel says close: both closed at the market at once, and why", [t["status"] for t in ps] == ["closed"] * 2
          and all(t["close_reason"] == "the channel said close" for t in ps) and XAU not in fg.pos, [t.get("close_reason") for t in ps])
    check("no order of theirs is left resting", not [o for o in fg.stops.values() if o["state"] == "pending" and not o.get("reduce_only")])
    b = sig(db, G, "goldchan", 2, -1, 3570.0, 3580.0, [3550.0])
    await cyc(db)
    doc(db, b).update(s="end", why="time")
    await cyc(db)
    check("7 days over: closed, and why", parts(db, G, b)[0]["close_reason"] == "7 days were over", parts(db, G, b)[0].get("close_reason"))
    b = sig(db, G, "goldchan", 21, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    await cyc(db)
    doc(db, b).update(s="end", why="stop", end_t=NOW[0], exit=3560.0, r=-1.1)
    await cyc(db)
    still = len(held(db, G, b))
    doc(db, b)["shut"] = "channel"                                    # the channel's "close" after the reader had counted it out
    await cyc(db)
    check("the channel says close after the reader's own count had ended the signal: the real trades close too", still == 2
          and [t["close_reason"] for t in parts(db, G, b)] == ["the channel said close"] * 2, [t.get("close_reason") for t in parts(db, G, b)])
    b = sig(db, G, "goldchan", 22, 1, 3570.0, 3560.0, [3580.0])
    await cyc(db)
    for hours in (6 * 24, 23):
        V.advance(hours * 3600)
        await cyc(db, pulse=False)
    still = len(held(db, G, b))
    V.advance(3700)
    await cyc(db, pulse=False)
    check("the reader silent for a week: the desk counts the 7 days itself", still == 1
          and parts(db, G, b)[0]["close_reason"] == "7 days were over", (still, parts(db, G, b)[0].get("close_reason")))
    c = sig(db, G, "goldchan", 3, 1, 3570.0, None, [3580.0])
    await cyc(db)
    t = parts(db, G, c)[0]
    check("a signal without a stop: one 3% from the price", t["status"] == "open" and t.get("guard_stop")
          and abs(float(t["legs"]["stop"]) / t["fill"] - 0.97) < 0.0002, t.get("legs"))
    far = sig(db, G, "goldchan", 4, 1, 3570.0, 3480.0, [3574.0, 3600.0])
    await cyc(db)
    check("a stop 90 dollars away and a first target 4 away: taken all the same", len(held(db, G, far)) == 2,
          (await M.status(G))["signals"][0]["desk"])
    doc(db, far).update(s="end", why="channel")
    await cyc(db)
    await M.set_pick("goldchan|GOLD", on=False, desk=G)
    await M.set_mode("off", desk=G)
    await cyc(db)
    check("the channel and the desk OFF: the open trade stays managed", len(held(db, G, c)) == 1)
    doc(db, c).update(s="end", why="channel")
    await cyc(db)
    check("... and the channel's close still closes it", parts(db, G, c)[0]["status"] == "closed")

    section("T7. Crypto: any coin of Delta's, a lot is a bitcoin contract's money, 10x on each, the stop before liquidation")
    db, fm, fc, fg = scene()
    await added(db, C, "coinchan", 2)
    a = sig(db, C, "coinchan", 1, 1, 60.0, 57.0, [63.0, 66.0], sym="SOLUSD")
    b = sig(db, C, "coinchan", 2, -1, 0.046, 0.0475, [0.044, 0.042, 0.040], sym="DOGEUSD")
    await cyc(db)
    check("2 lots = $100: 2 SOL contracts of $60, one a target", [(t["contracts"], t["product"]) for t in held(db, C, a)]
          == [(1, "SOLUSD"), (1, "SOLUSD")], [(t["contracts"], t["product"]) for t in parts(db, C, a)])
    check("... and 22 of DOGE's of $4.60, over three targets", [t["contracts"] for t in held(db, C, b)] == [8, 7, 7]
          and S.size(fc, DOGE) == -22, [t["contracts"] for t in parts(db, C, b)])
    check("both coins were set to 10x before their first order", fc.lev[SOL] == fc.lev[DOGE] == 10
          and st(db, C)["products"]["SOLUSD"]["leverage"] == 10)
    check("on coins both orders rest on Delta", all(t["legs"]["stop_id"] and t["legs"]["target_id"] for t in held(db, C, a) + held(db, C, b)))
    check("only the crypto sub-account was used", not fg.pos and not fm.pos and not fg.orders and not fm.orders)
    check("the desk's products follow its signals", set(M.DESKS[C].products) == {"BTCUSD", "SOLUSD", "DOGEUSD"}, M.DESKS[C].products)
    bk = await M.books_report(desk=C)
    check("the account check covers the coins, and they match", bk["ok"] is True and bk["account"]["SOLUSD"]["size"] == 2, bk)
    V.advance(60)
    price((fm, fc, fg), "SOLUSD", 63.1)
    await cyc(db)
    check("SOL's first target filled on Delta: part 1 closed, part 2 open", [t["status"] for t in parts(db, C, a)] == ["closed", "open"]
          and S.size(fc, SOL) == 1, [(t["status"], t.get("close_reason")) for t in parts(db, C, a)])
    V.advance(4 * 86400)
    price((fm, fc, fg), "SOLUSD", 66.2)
    doc(db, b).update(s="end", why="channel")
    await cyc(db)
    check("all closed", not held(db, C, a) and not held(db, C, b) and not fc.pos, fc.pos)
    V.advance(4 * 86400)
    await cyc(db)
    await cyc(db)
    check("days later its coins have left the desk's products", M.DESKS[C].products == ["BTCUSD"], M.DESKS[C].products)
    fc.mid.update(MID)
    far = sig(db, C, "coinchan", 3, 1, 0.0037, 0.0030, [0.0045], sym="1000PEPEUSD")
    thin = sig(db, C, "coinchan", 4, 1, 1.0, 0.80, [1.5], sym="THINUSD")
    none = sig(db, C, "coinchan", 5, -1, 0.0037, None, [0.0030], sym="1000PEPEUSD")
    btc = sig(db, C, "coinchan", 6, 1, 50000.0, 40000.0, [60000.0], sym="BTCUSD")
    await cyc(db)
    share = {k: abs(float(parts(db, C, x)[0]["legs"]["stop"]) / parts(db, C, x)[0]["fill"] - 1) for k, x in
             (("pepe", far), ("thin", thin), ("none", none), ("btc", btc))}
    check("a far stop is pulled in to 7% on bitcoin, 6% and 4% on coins Delta liquidates earlier; none posted: 3%",
          abs(share["btc"] - .07) < .0003 and abs(share["pepe"] - .06) < .0003 and abs(share["thin"] - .04) < .0003
          and abs(share["none"] - .03) < .0003, share)
    t = parts(db, C, far)[0]
    check("a coin of a third of a cent: exact prices on its tick", t["legs"]["stop"] == "0.0034782" and t["contracts"] == 27, (t["legs"]["stop"], t["contracts"]))
    price((fm, fc, fg), "THINUSD", 0.955)
    await cyc(db)
    check("its stop closed it", parts(db, C, thin)[0]["status"] == "closed")

    section("T8. A stop-limit the price jumped past, on a coin: closed at the market, not left open")
    db, fm, fc, fg = scene()
    await added(db, C, "coinchan", 1)
    a = sig(db, C, "coinchan", 1, 1, 60.0, 58.0, [64.0], sym="SOLUSD")
    await cyc(db)
    fc.mid["SOLUSD"] = 55.0                                 # a jump: the stop's limit is above the market and does not fill
    await cyc(db)
    first = parts(db, C, a)[0]["status"]
    V.advance(20)
    await cyc(db)
    t = parts(db, C, a)[0]
    check("still resting at the first look, closed at the market at the next", first == "open" and t["status"] == "closed"
          and abs(t["exit_price"] - 55.0) < 0.1 and SOL not in fc.pos, (first, t["status"], t.get("exit_price"), t.get("close_reason")))
    check("its orders on Delta are gone", not [o for o in fc.stops.values() if o["state"] == "pending"])

    section("T9. Delta gives no data for one coin: that signal waits, every other trade goes on")
    db, fm, fc, fg = scene()
    await added(db, C, "coinchan", 1)
    gone = sig(db, C, "coinchan", 1, 1, 1.0, 0.95, [1.1], sym="THINUSD")
    ok = sig(db, C, "coinchan", 2, 1, 60.0, 58.0, [64.0], sym="SOLUSD")
    real_req = fc.request

    async def no_thin(method, path, body=None, signed=True):
        if path.endswith("/products/THINUSD"):
            raise S.DR.DeltaError("GET /v2/products/THINUSD: HTTP 500")
        return await real_req(method, path, body, signed)
    fc.request = no_thin
    r = await cyc(db)
    check("the pass goes on without it", len(held(db, C, ok)) == 1 and not parts(db, C, gone) and "error" not in r[C], r[C])
    fc.request = real_req
    await cyc(db)
    check("... and it goes in when Delta answers", len(held(db, C, gone)) == 1)

    section("T10. One account, two desks: the Premium Gold Desk's trades and the channel's on one netted position")
    x451 = next(p for p in V._REAL_DESKS["gold"].picks if p.acct == "RU-02" and p.mkt == "XAUTUSD")
    db, fm, fc, fg = scene({PG: (x451,)})
    st(db, PG)["sizing"] = "min"
    await added(db, G, "goldchan", 3)
    prem = V.paper(db, "RU-02", "XAUTUSD", -1, 3570.0, 3585.0, None)
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0, 3590.0, 3600.0])
    await cyc(db)
    await cyc(db)
    tp = S.tr(db, PG, prem)
    check("the Premium Gold Desk holds its short, the Telegram desk its three longs, the account the difference",
          tp and tp["status"] == "open" and len(held(db, G, a)) == 3 and S.size(fg, XAU) == 3 - tp["contracts"], (tp and tp["status"], fg.pos))
    bk = await M.books_report(desk=PG)
    check("the account check adds both desks up: it matches, seen from either", bk["ok"] is True
          and (await M.books_report(desk=G))["ok"] is True, bk.get("rows"))
    s1, s2 = await M.status(PG), await M.status(G)
    both = {(t["desk"], t["side"], t["contracts"]) for t in s1["account_open"]}
    check("each desk's page gets every open trade on the account, and lists only its own as open",
          both == {(PG, -1, tp["contracts"]), (G, 1, 1)} and len(s1["account_open"]) == len(s2["account_open"]) == 4
          and len(s1["open"]) == 1 and len(s2["open"]) == 3, both)
    check("a desk of the original account has no such list", "account_open" not in await M.status("gold"))
    r = await M.flatten(desk=G)
    check("closing everything on the Telegram desk closes its three and leaves the Premium trade",
          r["ok"] and not held(db, G, a) and S.tr(db, PG, prem)["status"] == "open" and S.size(fg, XAU) == -tp["contracts"], (r, fg.pos))
    check("... and switches only the Telegram desk off", st(db, G)["mode"] == "off" and st(db, PG)["mode"] == "live")

    section("T11. The owner's controls on a channel with a trade open")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 2)
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    await cyc(db)
    r = await R.live_desk_remove_pick(G, {"key": "goldchan|GOLD"}, _user={})
    check("it cannot be removed while a trade is open", not r["ok"] and r.get("open") and ("goldchan", "GOLD") in M.DESKS[G].pick, r)
    r = await M.close_trade(f"TG|{a}|2", WORDS, desk=G)
    check("one part closed by hand, the other stays", r["ok"] and [t["status"] for t in parts(db, G, a)] == ["open", "closed"], r.get("why"))
    await cyc(db)
    check("... and is not opened again", [t["status"] for t in parts(db, G, a)] == ["open", "closed"])
    r = await M.close_trade(f"TG|{a}|1", WORDS, desk=G)
    r = await R.live_desk_remove_pick(G, {"key": "goldchan|GOLD"}, _user={})
    check("flat: removed", r["ok"] and not M.DESKS[G].picks and r["page"]["desks"][G]["picks"] == {}, r)
    await cyc(db)
    check("... also after the next pass", not M.DESKS[G].picks)
    await added(db, G, "goldchan", 1, ago=0)
    b = sig(db, G, "goldchan", 2, 1, 3570.0, 3560.0, [3580.0], posted=60)
    await cyc(db)
    check("added again: a signal from before that is not taken", not parts(db, G, b))
    V.advance(10)
    c = sig(db, G, "goldchan", 3, 1, 3570.0, 3560.0, [3580.0], posted=3, opened=1)
    await cyc(db)
    await M.close_trade(f"TG|{c}|1", WORDS, desk=G)
    await M.set_pick("goldchan|GOLD", on=False, desk=G)
    db.live_deleted_strategies = V.Coll("dl")
    db.live_strategy_notes = V.Coll("nt")
    r = await M.delete_picks(G, ["goldchan|GOLD"], "DELETE")
    check("switched off and flat it can be deleted with its trades, as a strategy", r["ok"] and not M.DESKS[G].picks, r)
    await cyc(db)
    await added(db, G, "goldchan", 1, ago=0)
    V.advance(10)
    d = sig(db, G, "goldchan", 4, 1, 3570.0, 3560.0, [3580.0], posted=3, opened=1)
    await cyc(db)
    check("deleted and added again: its next signal is taken", len(held(db, G, d)) == 1, [q.acct for q in M.DESKS[G].picks])
    fg.pos[SOL] = {"size": 3, "entry": 60.0}              # contracts on the account no trade owns, on a coin no desk lists
    r = await M.close_unmanaged("SOLUSD", 3, WORDS, desk=G)
    check("the page's account controls still refuse a product these desks do not trade", not r["ok"] and "not a product" in r["why"], r)
    fg.pos.pop(SOL)
    db, fm, fc, fg = scene()
    db.live_books_fixes = V.Coll("bf")
    await added(db, C, "coinchan", 1)
    sig(db, C, "coinchan", 1, 1, 60.0, 58.0, [64.0], sym="SOLUSD")
    await cyc(db)
    fc._fill(SOL, "buy", 4, 60.0)                         # the owner buys 4 more by hand
    await cyc(db)
    M._books_c()
    bk = await M.books_report(desk=PC)
    r = await M.close_unmanaged("SOLUSD", 4, WORDS, desk=C)
    check("4 contracts of a coin bought by hand beside the channel's own: closed from the page, the channel's trade stays",
          r["ok"] and S.size(fc, SOL) == 1, (r, bk.get("rows") and bk["rows"][0].get("unmanaged")))

    section("T12. Sized to a dollar risk, when the desk is set so")
    db, fm, fc, fg = scene(lots="risk")
    await added(db, G, "goldchan", 1)
    st(db, G)["risk_usd"] = 1.0
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    await cyc(db)
    ps = held(db, G, a)
    lose = sum(t["plan"]["risk_usd"] for t in ps)
    with M._use(G):
        risk = M._risk(st(db, G))
    check("the whole signal loses at most the desk's risk at its stop, shared out over its targets",
          len(ps) == 2 and 0.85 * risk <= lose <= risk * 1.01, (risk, lose, [t["contracts"] for t in ps]))

    section("T13. The quick look: the desk's pass at once when the reader opens a signal")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 1)
    await M._load_added(db)
    M._ADDED_LOADED["done"] = True
    from app.services import desk_switches as SW
    ran, on = [], [True]

    async def gated(key, fn, *args):
        ran.append((key, args))
        return await fn(*args) if on[0] else {}
    real_gate, SW.gated = SW.gated, gated
    check("no news: nothing runs", await TG.look() == [] and not ran)
    a = sig(db, G, "goldchan", 1, 1, 3570.0, 3560.0, [3580.0])
    db.tg_live_meta.docs.append({"_id": "go", "n": 1})
    r = await TG.look()
    check("news: that desk's pass runs through Main Control and the trade is in", r == [G] and ran == [("delta_live", (G,))]
          and len(held(db, G, a)) == 1, (r, ran))
    check("the same news: nothing runs again", await TG.look() == [] and len(ran) == 1)
    on[0] = False
    b = sig(db, G, "goldchan", 2, 1, 3570.0, 3560.0, [3580.0])
    db.tg_live_meta.docs[-1]["n"] = 2
    await TG.look()
    check("Main Control OFF: nothing is opened", not parts(db, G, b))
    SW.gated = real_gate

    section("T14. The page: every signal of the channels with what the desk did")
    db, fm, fc, fg = scene()
    await added(db, G, "goldchan", 2, ago=9000)
    st(db, G)["since"] = NOW[0] - 5000
    sig(db, G, "goldchan", 1, 1, 3550.0, 3540.0, [3560.0], posted=8000, opened=7900, s="end", why="target", end_t=NOW[0] - 7000, exit=3560.0, r=0.9, cost_r=0.1)
    sig(db, G, "goldchan", 2, 1, 3500.0, 3490.0, [3510.0], posted=4000, s="none", why="ran")
    sig(db, G, "goldchan", 3, 1, 3565.0, 3555.0, [3575.0], posted=300, s="wait")
    a = sig(db, G, "goldchan", 4, 1, 3570.0, 3560.0, [3580.0, 3590.0])
    sig(db, G, "goldchan", 5, 1, 3570.0, 3560.0, [3580.0], posted=2500, opened=2400, s="end", why="stop", end_t=NOW[0] - 2000, exit=3560.0, r=-1.1)
    db.tg_live_meta.docs[0]["channels"] = {"goldchan": {"at": NOW[0] - 3}}
    await cyc(db)
    M._PAPER_CACHE.clear()
    s = await M.status(G)
    by = {x["id"]: x for x in s["signals"]}
    say = {i: by[f"TG|goldchan-{i}-0"]["desk"]["status"] for i in range(1, 6)}
    check("before the switch-on, not taken, waiting, open, missed", say == {1: "before", 2: "missed", 3: "waiting", 4: "open", 5: "missed"}, say)
    check("each with the post's link and coin", all(x["tg"]["url"] and x["tg"]["product"] == "XAUTUSD" for x in s["signals"]))
    check("why it was not taken in plain words", by["TG|goldchan-2-0"]["desk"]["why"] == "the first target was reached before its entry price")
    o = by[f"TG|{a}"]["desk"]
    check("the open one: 2 parts, 2 contracts, its open result", (o["parts"], o["parts_open"], o["contracts"]) == (2, 2, 2)
          and o["unrealised_usd"] is not None, o)
    rec = s["picks"][0]["paper"]
    check("the channel's record counts only signals that opened and ended: 2, one won, -0.2 R", (rec["trades"], rec["wins"], rec["sum_r"])
          == (2, 1, -0.2) and len(rec["open"]) == 1, rec)
    check("the reader's pulse, one signal waiting", s["telegram"]["reader"]["ok"] is True and s["telegram"]["waiting"] == 1
          and s["telegram"]["market"] == "GOLD", s["telegram"])
    check("the channel's name, lots, switch and real record", s["picks"][0]["name"] == "goldchan name" and s["picks"][0]["cfg"]["contracts"] == 2
          and s["picks"][0]["cfg"]["max"] == 250 and s["picks"][0]["live"]["open"] == 2, s["picks"][0]["cfg"])
    check("the desk's notes talk of channels", "On this desk now: 1 channel." in " ".join(s["notes"])
          and "strateg" not in " ".join(s["notes"]).lower(), s["notes"])
    d = await R.live_desk_days(G, key="goldchan|GOLD", _user={})
    check("the channel's days and trades open as a strategy's do", d and "error" not in d, str(d)[:200])
    NOW[0] += 400
    M._PAPER_CACHE.clear()
    s = await M.status(G)
    check("the reader silent: the page is told", s["telegram"]["reader"]["ok"] is False and s["telegram"]["reader"]["age_s"] >= 400, s["telegram"])
    pg = await R.live_telegram_page(_user={})
    check("what the Telegram Signals page reads: both desks, their switch, lots and channels", pg["ok"] and set(pg["desks"]) == {C, G}
          and pg["desks"][G]["picks"]["goldchan|GOLD"]["contracts"] == 2 and pg["desks"][C]["lots_max"] == 10
          and pg["desks"][G]["mode"] == "live", pg)

    section("T15. Shadow: what it would do, with no order")
    db, fm, fc, fg = scene()
    st(db, C)["mode"] = "shadow"
    await added(db, C, "coinchan", 1)
    a = sig(db, C, "coinchan", 1, 1, 60.0, 58.0, [64.0], sym="SOLUSD")
    await cyc(db)
    t = parts(db, C, a)
    check("recorded, nothing sent", len(t) == 1 and t[0]["mode"] == "shadow" and not fc.orders and not fc.pos, t and t[0]["mode"])

    section("T16. The money rules the desk works by")
    check("a lot: gold one contract, crypto one bitcoin contract's money and at least one contract",
          (TG.lots_to_contracts(G, 7, 3570, .001, None), TG.lots_to_contracts(C, 1, 60.0, 1, 49.1), TG.lots_to_contracts(C, 1, 0.0046, 100, 49.1),
           TG.lots_to_contracts(C, 1, 1007, .1, 49.1)) == (7, 1, 107, 1))
    check("shared out: the earlier targets first, never more parts than contracts or five", (TG.share_out(1, 4), TG.share_out(7, 3),
          TG.share_out(3, 0), TG.share_out(20, 9)) == ([1], [3, 2, 2], [3], [4, 4, 4, 4, 4]))
    check("how far a stop may be", [round(TG.stop_share(m, 10, .07), 4) for m in (.25, .5, 1, 2.5, 5)] == [.07, .07, .07, .06, .04])
    check("a trade's signal", TG.signal_of("TG|a_b-12-0|3") == "a_b-12-0")

    finish()


if __name__ == "__main__":
    asyncio.run(main())
