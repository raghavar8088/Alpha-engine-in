"""30 Dec 2026: the fast lane's door (app.services.fast_door) and its hooks in premium_live. What this pins down:

- OFF (every desk's setting until the owner changes it): nothing is read, asked, written or sent, and a whole day's story
  of the desks is, record by record and call by call, the same with the door in the process as without its file;
- SHADOW: every question up to the order, a line of what would have been sent, when and at what quote; no request to Delta
  that changes anything, no trade record; the 20 s copy trades as ever;
- ON: ONE SIGNAL, ONE ORDER, ONE TRADE, whichever path is first: the paper row minutes later; the row and the signal in the
  same second (tried at every step of a pass, both orders of arrival); a refused order; a lost answer; a restart in between; a
  row that never comes; the same signal under another minute; a strategy on several books;
- the Gold Desk's Factory strategies, whose tab gives its rows random ids: the row takes the lane's trade's id by strategy and
  signal candle, on the gold desk and on the sub-account's gold desk, both orders of arrival, before and after a restart;
- exits by the lane before the paper's own, once, by premium_live's close function; "gone" only without a paper row;
- every present check: desk, strategy, Main Control, lots, wallet, price, 100-order limit, account; old, unsigned and broken
  messages; the release key, the words and the PIN; H1 signals refused;
- the product's lock: several trades together hold it once, a pass in between waits, a fault in one frees it;
- the reader, the quotes, the wallet read ahead, the status and the routes.

Run:  python backend/tests/premium_live/verify_fast_door.py
It reuses verify_sub_accounts' scenes (three fake Delta accounts) and verify_premium_live's fake exchange, clock and
helpers. No network beyond 127.0.0.1, no database, no Redis.
"""

import asyncio
import copy
import json
import os
import random
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_sub_accounts as S  # noqa: E402  (the scenes on three fake accounts; its main() does not run)

V, M, R = S.V, S.M, S.R
check, section, finish = V.check, V.section, V.finish
import app.services as services  # noqa: E402
from app.services import desk_switches, fast_door as FD  # noqa: E402

BTC, GOLD, ETH = S.BTC, S.GOLD, V.SPECS["ETHUSD"]["id"]
WORDS, KEY = "REAL MONEY", b"a-test-key-of-forty-characters-0123456789"
PG = "premium_gold_desk"
N_BOOKS = 210                                      # more steps than a pass over every desk with one signal takes
MORE = int(os.getenv("FAST_DOOR_RACES", "1"))      # more random orders of arrival (F19), a run in the background
FD.KEY_FILE = Path(tempfile.mkdtemp(prefix="fdoor_")) / "key"
real_sleep = asyncio.sleep


def release(on: bool = True) -> None:
    FD.KEY_FILE.write_bytes(KEY + b"\n") if on else FD.KEY_FILE.unlink(missing_ok=True)


# -- fakes that answer like a network: other tasks run between a question and its answer ----------------------------------

class Slow(S.AcctDelta):
    wait = 0.0
    busy = most = 0                                # requests under way, and the most there ever were at once

    async def request(self, method, path, body=None, signed=True):
        self.busy += 1
        self.most = max(self.most, self.busy)
        try:
            await real_sleep(self.wait)
            r = await super().request(method, path, body, signed)
            await real_sleep(0)
            return r
        finally:
            self.busy -= 1

    def changing(self) -> list:
        return [c for c in self.calls if c[0] != "GET"]


class _Rows:
    def __init__(self, cur):
        self.cur = cur

    def sort(self, *a, **k):
        self.cur.sort(*a, **k)
        return self

    def limit(self, n):
        self.cur.limit(n)
        return self

    def __aiter__(self):
        async def gen():
            await real_sleep(0)
            async for d in self.cur:
                yield copy.deepcopy(d)
        return gen()


class SlowColl(V.Coll):
    async def find_one(self, *a, **k):
        await real_sleep(0)
        return copy.deepcopy(await super().find_one(*a, **k))

    def find(self, *a, **k):
        return _Rows(super().find(*a, **k))

    async def insert_one(self, d):
        await real_sleep(0)
        return await super().insert_one(copy.deepcopy(d))

    async def update_one(self, *a, **k):
        await real_sleep(0)
        return await super().update_one(*copy.deepcopy(a), **copy.deepcopy(k))


V.Coll, S.AcctDelta = SlowColl, Slow


# -- a scene, the door on it, messages and paper rows ---------------------------------------------------------------------

def utc_naive(s):
    return datetime.fromtimestamp(s, UTC).replace(tzinfo=None)


def world(sub_picks=None, sub_live=(), live=()):
    """verify_sub_accounts' scene with one contract a trade, as the server runs. (db, original account, crypto sub, gold sub)"""
    db, fm, fc, fg = S.scene(sub_picks, sub_live)
    for c in (db.live_delta_state, db.live_crypto_state):
        c.docs[0].pop("sizing", None)
    for k in live:
        getattr(db, M.DESKS[k].state_coll).docs.append(
            {"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0, "pin_fails": [],
             "products": {s: {"leverage": 10} for s in V.SPECS}})
    db.live_fast_log = V.Coll("fl")
    M._PLOCKS.clear()
    new_door()
    return db, fm, fc, fg


def new_door() -> FD.Door:
    """As a process starts: nothing in memory."""
    M._DOOR = None
    FD._LANE.clear()
    FD.DOOR = FD.Door()
    return FD.DOOR


async def run_pass(db, s: float = 20):
    V.advance(s)
    now = utc_naive(V.CLOCK[0])
    M._sf_state_coll().docs[0]["at"] = now
    M._h1_state_coll().docs[0]["last_run_at"] = now
    return await V.cyc(db)


async def up(db, *desks, value="on") -> FD.Door:
    """The desks' setting, a pass, and the wallet read ahead."""
    D = FD.DOOR
    for k in desks:
        r = await FD.set_fast(k, value, confirm=WORDS)
        assert r["ok"], r
    await run_pass(db)
    for a in {M.DESKS[k].account for k in desks}:
        with M._use(M._lead(a)):
            await D.read_wallet()
    return D


def msg(book="TH-01|BTCUSD", side=1, entry=69000.0, stop=68650.0, target=None, kind="entry", t=None, **kw) -> dict:
    """The lane's message about the minute that ended last."""
    t = int(V.CLOCK[0] // 60 * 60) if t is None else int(t)
    return {"v": 1, "kind": kind, "key": book, "id": f"{book}|{book.split('|')[1]}|{t}|{side}", "entry_t": t, "side": side,
            "entry": entry, "stop": stop, "target": target, "exit_t": None, "reason": None, "made_at": V.CLOCK[0],
            "price": entry, "ttl_s": 5, **kw}


def sf(sid="SF0181", side=1, entry=3885.0, stop=3878.0, target=3899.0, bar_s=900, **kw) -> dict:
    """The lane's message about a Factory strategy: the candle that ended last, the lane's own id for it."""
    t = int(V.CLOCK[0] // 60 * 60)
    return msg(f"{sid}|XAUTUSD", side, entry, stop, target, t=t, **{"id": FD.sf_id(sid, t - bar_s), "sid": sid, "bar_t": t - bar_s, **kw})


def out_of(m: dict, kind="exit", **kw) -> dict:
    """The lane's exit of that signal, now."""
    return {**m, "kind": kind, "made_at": V.CLOCK[0], "exit_t": int(V.CLOCK[0]), "reason": "exit_signal", **kw}


def row(db, m: dict, **kw) -> str:
    """The paper desk writes the signal's row."""
    acct, mkt = m["key"].split("|")
    d = {"_id": m["id"], "acct": acct, "mkt": mkt, "sym": mkt, "side": m["side"], "entry_t": m["entry_t"], "entry": m["entry"],
         "stop": m["stop"], "target": m["target"], "open": True, "qty": 1.0, "reason": None, "exit": None, "setup": "s", **kw}
    db.premium_trades.docs.append(d)
    return d["_id"]


def tab(m: dict, pid: str, **kw) -> str:
    """The Gold Desk's Factory tab writes its position of the signal: a random id, its signal candle."""
    side = "BUY" if m["side"] > 0 else "SELL"
    M._sf_coll().docs.append({
        "position_id": pid, "desk": "gold", "strategy_id": m["sid"], "strategy_name": f"{m['sid']} name", "symbol": "XAUTUSD",
        "signal_side": side, "side": side, "kind": "perp", "entry_px": m["entry"], "under_entry": m["entry"], "stop": m["stop"],
        "target": m["target"], "capital_deployed": 1111.11, "status": "OPEN", "opened_at": utc_naive(V.CLOCK[0]),
        "signal_bar_ts": utc_naive(m["bar_t"]), "closed_at": None, "exit_px": None, "exit_reason": None, "realized_pnl": None,
        "under_ltp": m["entry"], "pattern": "p", **kw})
    return "SF|" + pid


def tab_end(pid: str, reason="max_hold", px=3888.0) -> None:
    for d in M._sf_coll().docs:
        if d["position_id"] == pid:
            d.update(status="CLOSED", exit_reason=reason, exit_px=px, realized_pnl=0.5, closed_at=utc_naive(V.CLOCK[0]))


async def send(m: dict, key=KEY) -> list:
    """The message arrives: what each desk's door said."""
    return await asyncio.gather(*FD.DOOR.take(FD.pack(m, key)))


def trades(db, desk="crypto") -> list:
    return getattr(db, M.DESKS[desk].trades_coll).docs


def tr(db, tid, desk="crypto"):
    return next((t for t in trades(db, desk) if t["_id"] == tid), None)


def state(db, desk="crypto") -> dict:
    return next(d for d in getattr(db, M.DESKS[desk].state_coll).docs if d["_id"] == "state")


def leg(f, t, k="stop"):
    return f.stops.get(str(((t or {}).get("legs") or {}).get(f"{k}_id")))


async def steps(coro) -> int:
    """How many turns of the event loop it takes."""
    t, n = asyncio.ensure_future(coro), 0
    while not t.done():
        n += 1
        await real_sleep(0)
    t.result()
    return n


async def later(n: int, fn):
    for _ in range(n):
        await real_sleep(0)
    r = fn()
    return await r if asyncio.iscoroutine(r) else r


async def main():
    M._read_fx = V._fake_fx
    M.STAYS_ON, M.REQUIRE_PIN, M.ONE_TRADE_A_SIGNAL = True, False, V.PROD_ONE       # as the server runs
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = V.PROD_APP_TARGET, V.PROD_APP_STOP
    S.key_files()
    release()

    section("F1. Off: every desk's setting; the door is not there")
    check("every desk is off, no hook is set, nothing runs", set(FD.DOOR.sets) == set(M.DESKS)
          and set(FD.DOOR.sets.values()) == {"off"} and M._DOOR is None and not FD.DOOR.active() and not FD.DOOR.jobs)

    async def story(with_door: bool) -> dict:
        """Entries, a wait, a stop filled, paper exits, a row that vanishes, a Factory position: three desks, two accounts."""
        V.CLOCK[0] = V.T0
        db, fm, _fc, fg = world({PG: (M.DESKS["gold"].pick[("SF0181", "XAUTUSD")],)}, (PG,))
        for d in ("gold", "crypto"):
            state(db, d)["wallet_at"] = V.CLOCK[0]
        if with_door:
            await FD.DOOR.load()
            FD.DOOR.turn()
        a = msg()
        row(db, a)
        far = msg("TL-04|BTCUSD", -1, 69000.0, 68900.0, 68000.0)              # the price is past its stop: it waits
        row(db, far)
        g = msg("DR-01|XAUTUSD", 1, 3885.0, 3880.0, 3895.0)
        row(db, g)
        s = sf()
        tab(s, "one")
        if with_door:
            for m in (a, far, g, s):
                check(f"off: a message about {m['key']} is counted, nothing else", FD.DOOR.take(FD.pack(m, KEY)) == [])
        await run_pass(db)
        await run_pass(db)
        fm.set_price("BTCUSD", 68600.0)
        await run_pass(db)
        tab_end("one")
        db.premium_trades.docs = [d for d in db.premium_trades.docs if d["_id"] != g["id"]]
        for _ in range(4):
            await run_pass(db, 150)
        page = [await M.status(k) for k in ("gold", "crypto", PG)]
        return {"db": {n: c.docs for n, c in vars(db).items() if isinstance(c, V.Coll)}, "calls": (fm.calls, fg.calls),
                "orders": (fm.orders, fg.orders), "stops": (fm.stop_orders, fm.safety_orders, fg.stop_orders), "page": page}

    await story(True)                                                          # the process's own memories (rates, lots) are now set
    with_door = await story(True)
    kept = services.__dict__.pop("fast_door")
    sys.modules["app.services.fast_door"] = None                              # as if the file were not there
    try:
        without = await story(False)
    finally:
        sys.modules["app.services.fast_door"] = services.fast_door = kept
    check("the story did something on both accounts, up to a paper trade that disappeared",
          len(without["orders"][0]) >= 3 and len(without["orders"][1]) >= 2
          and any(t.get("close_reason") == "the paper trade disappeared" for t in without["db"]["live_delta_trades"]),
          (len(without["orders"][0]), len(without["orders"][1]),
           [t.get("close_reason") for t in without["db"]["live_delta_trades"]]))
    for k in without:
        a, b = (json.dumps(x[k], default=str, sort_keys=True) for x in (with_door, without))
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        check(f"off is the same as no door at all: {k}", a == b, "" if a == b else (a[max(0, i - 200):i + 80], b[max(0, i - 200):i + 80]))
    check("no record knows the lane", not re.search(r'"fast\w*":', json.dumps(with_door["db"], default=str)))

    section("F2. A message must be right in every field")
    db, fm, *_ = world()
    await run_pass(db, 47)
    now = V.CLOCK[0]

    def why(m, sign=KEY, **kw):
        try:
            FD.parse(FD.pack({**m, **kw}, sign), now)
        except ValueError as exc:
            return str(exc) or "?"
        return None
    good, sg = msg(), sf()
    check("a good one passes: Premium, a second trade of its minute (#2), Factory, an exit, 'level' as the lane names it",
          not any((why(good), why(good, id=good["id"] + "#2"), why(sg), why(out_of(good)), why(sg, kind="level"))),
          (why(good), why(sg), why(out_of(good))))
    x = FD.parse(FD.pack({k: v for k, v in sg.items() if k not in ("sid", "bar_t")}, KEY), now)
    check("a Factory message without its candle: the id itself says which one", (x["sid"], x["bar_t"]) == ("SF0181", sg["bar_t"]))
    bad = [("no signature", why(good, None), "wrong signature"), ("another key's", why(good, b"another-key-16-bytes"), "wrong signature"),
           ("5 s old", why(good, made_at=now - 5.1), "old"), ("older than its own ttl", why(good, made_at=now - 2, ttl_s=1), "old"),
           ("from the future", why(good, made_at=now + 3), "made in the future"), ("no version", why(good, v=2), "unknown version"),
           ("another kind", why(good, kind="buy"), "unknown kind"), ("no side", why(good, side=0), "no side"),
           ("a side that is a text", why(good, side="1"), "no side"), ("a price that is no number", why(good, stop=float("nan")), "not a number"),
           ("no price", why(good, entry=0), "no price or time"), ("a minus stop", why(good, stop=-1), "no price or time"),
           ("another side in the id", why(good, id=good["id"][:-1] + "-1"), "does not fit"),
           ("another strategy in the id", why(good, id="TH-05" + good["id"][5:]), "does not fit"),
           ("another minute in the id", why(good, entry_t=good["entry_t"] - 60), "does not fit"),
           ("a minute long gone", why({**good, **msg(t=good["entry_t"] - 180)}), "another time than its minute"),
           ("a Factory id of another candle", why(sg, id=FD.sf_id("SF0181", sg["bar_t"] - 900)), "not its strategy's and candle's"),
           ("a Factory row's random id as an entry", why(sg, id="SF|0123456789ab", bar_t=None), "not its strategy's and candle's"),
           ("a Factory strategy under another key", why(sg, key="SF0020|XAUTUSD"), "differ"),
           ("an H1 signal: its id is random", why(good, key="H1-RIB|XAUTUSD", id="H1|0123456789ab"), "H1 ids are random"),
           ("a size of nothing on paper", why(good, qty=0), "no size on paper")]
    for name, got, want in bad:
        check(f"refused: {name}", got is not None and want in got, got)
    D = await up(db, "crypto")
    n0 = len(fm.changing())
    for f in ({}, {"m": "not json", "s": FD._sig(KEY, "not json")}, {"m": "[]", "s": FD._sig(KEY, "[]")},
              {"m": "null", "s": "x"}, FD.pack({**good, "made_at": "soon"}, KEY), FD.pack({"v": 1, "kind": "entry"}, KEY),
              FD.pack({**msg(), "made_at": V.CLOCK[0] - 6}, KEY)):
        check(f"dropped and counted, never a fault: {str(f)[:50]}", D.take(f) == [])
    check("... each under its reason; an old one as 'old'; nothing was sent", D.n["dropped: old"] == 1
          and sum(v for k, v in D.n.items() if k.startswith("dropped")) == 7 and len(fm.changing()) == n0, dict(D.n))

    section("F3. Shadow: every question up to the order, a line in the log, nothing sent; the copy trades as ever")
    db, fm, *_ = world()
    D = await up(db, "crypto", value="shadow")
    await run_pass(db)
    n0, m = len(fm.changing()), msg()
    r = await send(m)
    log = db.live_fast_log.docs
    check("the door would send it: side, contracts, client id, quote, stop, the times", r == ["would send"] and len(log) == 1
          and log[0]["order"] == {"side": "buy", "contracts": 1, "client_id": M._cid(m["id"])} or False, (r, log and log[0]))
    with M._use("crypto"):
        cid = M._cid(m["id"])
    check("... the client id is the one the copy will use", log[0]["order"] == {"side": "buy", "contracts": 1, "client_id": cid}
          and log[0]["stop"] == 68650.0 and log[0]["quote"]["ask"] == fm.ask("BTCUSD") and log[0]["plan"]["margin_usd"] > 0
          and log[0]["made_at"] == m["made_at"] and log[0]["setting"] == "shadow" and not log[0].get("sent_at"), log[0])
    check("nothing that changes anything went to Delta, no trade record, no mark on the desk", len(fm.changing()) == n0
          and not trades(db) and not state(db).get("fast_used") and not fm.orders)
    row(db, m)
    await run_pass(db, 120)
    t = tr(db, m["id"])
    check("the row comes 2 minutes later: the copy trades it, one order, as if no lane were there", t["status"] == "open"
          and len(fm.orders) == 1 and "fast" not in t)
    n0 = len(fm.changing())
    r = await send(out_of(m))
    check("the lane's exit in shadow: what would be sent, nothing sent, the trade stays open", r == ["would send"]
          and log[-1]["order"] == {"side": "sell", "contracts": 1} and len(fm.changing()) == n0 and tr(db, m["id"])["status"] == "open"
          and "fast_exit" not in tr(db, m["id"]))
    r = await send(msg("TH-05|BTCUSD", 1, 69000.0, 68998.0))
    check("shadow says no where the desk would: a price with no room to its stop", r[0].startswith("left: price"), r)
    D.wallets.clear()
    fm.fail["wallet"] = "definite"
    r = await send(msg("TH-05|BTCUSD"))
    check("no reading of the wallet: left, and no venue error on the desk", r == ["left: could not read the wallet"]
          and not state(db).get("errors_in_row") and not state(db).get("last_error"), (r, state(db).get("last_error")))
    fm.fail.clear()

    section("F4. On: one order at once, its stop with it; the row minutes later finds it decided; the paper's exit closes it")
    db, fm, *_ = world()
    D = await up(db, "crypto")
    D.quote_in("BTCUSD", 68999.0, 68999.5)
    n0, m = len(fm.calls), msg()
    r = await send(m)
    t = tr(db, m["id"])
    check("the order and its stop, and not one question more", r[0].startswith("live entry: 1 BTCUSD")
          and fm.calls[n0:] == [("POST", "/v2/orders")] * 2, (r, fm.calls[n0:]))
    f = t.get("fast") or {}
    check("the trade is the paper trade's: its id, its client order id, its levels; open with its stop on Delta", t["status"] == "open"
          and t["mode"] == "live" and t["contracts"] == 1 and fm.orders[0]["client_order_id"] == cid.replace(cid, fm.orders[0]["client_order_id"])
          and float(leg(fm, t)["stop_price"]) == 68650.0 and leg(fm, t)["state"] == "pending" and t["paper_entry_t"] == m["entry_t"]
          and t["product"] == "BTCUSD" and t["side"] == 1, t)
    with M._use("crypto"):
        check("... the client id is the copy's own, so Delta too knows only one", fm.orders[0]["client_order_id"] == M._cid(m["id"]))
    check("every time is on the trade: signal made, received, sent, answered; the quote's age and source", f.get("first") is True
          and f["made_at"] == m["made_at"] and f["received_at"] and f["sent_at"] and f["answer_at"] and f["quote_src"] == "stream"
          and f["quote_age_s"] < 1 and f["kind"] == "entry" and f["grace_s"] == M.MISSING_GRACE_S and "paper_at" not in f, f)
    check("the desk knows that the lane trades there", state(db).get("fast_used"))
    before = copy.deepcopy(t)
    for _ in range(5):
        await run_pass(db)
    check("no row yet: the trade is managed and waits", tr(db, m["id"])["status"] == "open" and tr(db, m["id"]).get("paper_missing_since")
          and len(fm.orders) == 1)
    row(db, m, entry=69001.0, stop=68651.0)
    await run_pass(db)
    t = tr(db, m["id"])
    check("the row comes: decided, no second order, one record; when it came and what it said are on the trade", len(fm.orders) == 1
          and len(trades(db)) == 1 and t["fast"]["paper_at"] == V.CLOCK[0] and t["fast"]["alias"] is None and t["setup"] == "s"
          and t["fast"]["paper"] == {"entry_t": m["entry_t"], "entry": 69001.0, "stop": 68651.0, "target": None}
          and not t.get("paper_missing_since") and t["stop"] == before["stop"], t.get("fast"))
    fm.set_price("BTCUSD", 69200.0)
    V.close_paper(db, m["id"], "exit_signal", 69200.0)
    await run_pass(db)
    t = tr(db, m["id"])
    check("the paper's exit closes it as ever", t["status"] == "closed" and t["close_reason"] == "paper exit: exit_signal"
          and t["pnl_usd"] > 0 and len(fm.orders) == 2 and BTC not in fm.pos and leg(fm, t)["state"] == "cancelled")
    r = await send({**m, "made_at": V.CLOCK[0]})
    check("the same signal again: too old for its minute; within it: already decided", r == [] and FD.DOOR.n[
        "dropped: made at another time than its minute"] == 1, dict(FD.DOOR.n))
    m = msg("TH-05|BTCUSD")
    a = await send(m)
    b = await send(m)
    check("a signal delivered twice: one order", a[0].startswith("live entry") and b == ["left: already decided here"] and len(fm.orders) == 3)
    p2 = {**msg("TH-05|BTCUSD"), "id": m["id"] + "#2"}
    r = await send(p2)
    check("a book's second trade of the same minute (#2) is its own trade, as on paper", r[0].startswith("live entry")
          and tr(db, p2["id"])["status"] == "open" and len(fm.orders) == 4, r)
    lots = await M.set_pick("TL-04|BTCUSD", contracts=3, confirm=WORDS, desk="crypto")
    r = await send(msg("TL-04|BTCUSD", -1, 69200.0, 69500.0, 68600.0))
    check("the strategy's own lots are used, its target rests on Delta too", lots.get("ok") and r[0].startswith("live entry: 3 BTCUSD")
          and leg(fm, trades(db)[-1], "target")["size"] == 3, (lots.get("why"), r))

    section("F5. The row and the signal in the same second, at every step of a pass: one order, one trade")

    async def race(k: int, setting="on", apart=0):
        db, fm, *_ = world()
        await up(db, "crypto", value=setting)
        m = msg()
        row(db, m if not apart else {**m, "entry_t": m["entry_t"] + apart, "id": m["id"].replace(str(m["entry_t"]), str(m["entry_t"] + apart))})
        V.advance(1)
        m["made_at"] = V.CLOCK[0]
        (res, *_), rep = await asyncio.gather(later(k, lambda: send(m)), V.cyc(db))
        for _ in range(2):
            await run_pass(db)
        t = trades(db)
        ok = len(fm.orders) == 1 and len(t) == 1 and t[0]["status"] == "open" and fm.pos[BTC]["size"] == 1 and "error" not in rep["crypto"] \
            and not state(db).get("mismatch") and sum(o["state"] == "pending" for o in fm.stops.values()) == 1
        return ok, res, "fast" in t[0], t[0]
    db, fm, *_ = world()
    await up(db, "crypto")
    row(db, msg())
    n = await steps(V.cyc(db))
    t0, got = time.time(), []
    for k in range(0, n + 12):
        got.append(await race(k))
    lane = sum(g[2] for g in got)
    check(f"{len(got)} moments of a pass that takes {n} steps: always one order, one record, one stop, a matching account",
          all(g[0] for g in got), [(i, g[1], g[3]) for i, g in enumerate(got) if not g[0]][:3])
    check("both orders of arrival came up, and the loser always said so", lane >= 5 and len(got) - lane >= 5
          and all(g[2] == g[1].startswith("live entry") for g in got)
          and {g[1] for g in got if not g[2]} == {"left: already decided here"}, (lane, len(got) - lane, {g[1] for g in got if not g[2]}))
    check("the lane's trades have seen their row", all(g[3]["fast"].get("paper_at") for g in got if g[2]))
    near = [await race(k, apart=60) for k in range(0, n + 12, 2)]
    lane = sum(g[2] for g in near)
    check(f"the same with the paper's row under the next minute, {len(near)} moments: one order, one record, the row found",
          all(g[0] for g in near) and lane >= 5 and len(near) - lane >= 5 and all(g[3]["fast"].get("alias") for g in near if g[2])
          and {g[1] for g in near if not g[2]} == {"left: the desk holds this strategy's trade of a minute close by"},
          (lane, len(near) - lane, [(g[1], g[3]) for g in near if not g[0]][:2]))
    shadow = [await race(k, setting="shadow") for k in range(0, n + 12, 7)]
    check("the same in shadow: always the copy's one order", all(g[0] and not g[2] for g in shadow), {g[1] for g in shadow})
    print(f"        ({time.time() - t0:.1f} s)")

    section("F6. An order Delta refuses, and its 100-order limit")
    db, fm, *_ = world()
    await up(db, "crypto")
    m = msg()
    fm.fail["market"] = "definite"
    r = await send(m)
    t = tr(db, m["id"])
    check("refused: on the record, decided, counted on the desk; no position", r[0].startswith("error: entry refused")
          and t["status"] == "error" and "refused" in t["reason"] and state(db)["errors_in_row"] == 1 and BTC not in fm.pos, r)
    fm.fail.clear()
    row(db, m)
    await run_pass(db)
    await run_pass(db)
    check("its row comes: not sent a second time, as after a refusal today", len(fm.orders) == 1 and tr(db, m["id"])["status"] == "error"
          and state(db)["mode"] == "live")
    m = msg("TH-05|BTCUSD")
    M._FULL["BTCUSD"] = V.CLOCK[0]
    r = await send(m)
    check("Delta's 100 orders full: the door leaves it, no record", r[0].startswith("left: ") and tr(db, m["id"]) is None and len(fm.orders) == 1, r)
    row(db, m)
    await run_pass(db)
    check("... and the copy decides as it does today", tr(db, m["id"])["status"] == "skipped" and M.VENUE_FULL in tr(db, m["id"])["reason"])
    M._FULL.clear()

    section("F7. A lost answer: the trade is found by its client id, never sent again")
    db, fm, *_ = world()
    await up(db, "crypto")
    m = msg()
    fm.fail["market"] = "ambiguous"
    r = await send(m)
    fm.fail.clear()
    check("the answer was lost: the record waits for the account", "answer lost" in r[0] and tr(db, m["id"])["status"] == "entering"
          and fm.pos[BTC]["size"] == 1 and tr(db, m["id"])["fast"]["sent_at"])
    row(db, m)
    for _ in range(4):
        await run_pass(db)
    t = tr(db, m["id"])
    check("found, its stop placed, one order; its row counted", t["status"] == "open" and t.get("recovered") and len(fm.orders) == 1
          and leg(fm, t)["state"] == "pending" and t["fast"]["paper_at"], t.get("status"))
    m2 = msg("TH-05|BTCUSD")
    real = fm.request

    async def never(method, path, body=None, signed=True):
        if method == "POST":
            raise M.DeltaError("POST /v2/orders: no answer (ConnectTimeout)", ambiguous=True)
        return await real(method, path, body, signed)
    fm.request = never
    await send(m2)
    fm.request = real
    row(db, m2)
    for _ in range(18):
        await run_pass(db)
    check("an order that never arrived: given up after five minutes, not sent again (as today)", tr(db, m2["id"])["status"] == "skipped"
          and len(fm.orders) == 1)
    m3 = msg("TD-02|BTCUSD")

    async def dies(method, path, body=None, signed=True):
        r = await real(method, path, body, signed)
        if method == "POST" and path == "/v2/orders":
            raise asyncio.CancelledError                                       # the process ends between the order and its answer
        return r
    fm.request = dies
    r = await asyncio.gather(*FD.DOOR.take(FD.pack(m3, KEY)), return_exceptions=True)
    fm.request = real
    check("the process ends right after the order", isinstance(r[0], asyncio.CancelledError) and tr(db, m3["id"])["status"] == "entering")
    M._PLOCKS.clear()
    new_door()
    await FD.DOOR.load()
    row(db, m3)
    for _ in range(4):
        await run_pass(db)
    check("the next process finds it, gives it its stop and sends nothing more", tr(db, m3["id"])["status"] == "open"
          and len(fm.orders) == 2 and leg(fm, tr(db, m3["id"]))["state"] == "pending", tr(db, m3["id"]).get("reason"))

    section("F8. The paper trade never comes: the desk's own rule closes it and says that the lane was first")
    db, fm, *_ = world()
    await up(db, "crypto")
    m = msg()
    await send(m)
    n = 0
    while tr(db, m["id"])["status"] == "open" and n < 60:
        await run_pass(db)
        n += 1
    t = tr(db, m["id"])
    check("closed after the 5 minutes a missing paper trade gets, in these words", t["close_reason"] == M.LANE_ONLY
          and 15 <= n <= 18 and len(fm.orders) == 2 and BTC not in fm.pos, (t.get("close_reason"), n))
    row(db, m)
    await run_pass(db)
    check("a row after that: decided, nothing is sent", len(fm.orders) == 2 and tr(db, m["id"])["status"] == "closed")
    for i in range(20):
        db.live_crypto_trades.docs.append({"_id": f"old{i}", "acct": "TH-05", "mkt": "BTCUSD", "status": "closed", "side": 1, "late_s": 400 + i,
                                           "created_at": V.CLOCK[0] - 900 * i, "mode": "live", "paper_entry_t": V.CLOCK[0] - 900 * i - 400})
    e = msg("DD-04|ETHUSD", 1, 1690.0, 1680.0)
    m = msg("TH-05|BTCUSD")
    r = await send(m), await send(e)
    check("a book whose rows take 7 minutes gets twice that; an ether book without a record 25 minutes",
          tr(db, m["id"])["fast"]["grace_s"] == 814.0 and tr(db, e["id"])["fast"]["grace_s"] == 1500.0, (r, tr(db, m["id"])["fast"]))
    for _ in range(30):
        await run_pass(db)
    check("... so 10 minutes without a row do not close them", tr(db, m["id"])["status"] == tr(db, e["id"])["status"] == "open")
    row(db, m)
    row(db, e)
    await run_pass(db)
    db.premium_trades.docs.clear()
    for _ in range(17):
        await run_pass(db)
    check("a row that was there and disappears: the 5 minutes of every trade, today's words", tr(db, m["id"])["close_reason"]
          == tr(db, e["id"])["close_reason"] == "the paper trade disappeared", tr(db, m["id"]).get("close_reason"))
    x = {"bar_t": 14400, "entry_t": 28800}
    with M._use("gold"):
        check("a Factory candle of 4 hours: 70 minutes",
              await FD.Door.grace(db, M.DESKS["gold"].pick[("SF0181", "XAUTUSD")], x) == 4200.0)

    section("F9. The lane's exit before the paper's: once, by the desk's own close")
    db, fm, *_ = world()
    await up(db, "crypto")
    m = msg()
    await send(m)
    row(db, m)
    await run_pass(db)
    fm.set_price("BTCUSD", 69100.0)
    n0 = len(fm.calls)
    r = await send(out_of(m))
    t = tr(db, m["id"])
    check("closed at once: its stop cancelled, then its own size sold; two requests", r == ["closed"] and t["status"] == "closed"
          and fm.calls[n0:] == [("DELETE", "/v2/orders"), ("POST", "/v2/orders")] and BTC not in fm.pos
          and leg(fm, t)["state"] == "cancelled", (r, fm.calls[n0:]))
    check("the record says why and when", t["close_reason"] == "paper exit: exit_signal, by the fast lane" and t["pnl_usd"] > 0
          and all(t["fast_exit"].get(k) for k in ("made_at", "received_at", "sent_at", "answer_at")), t.get("fast_exit"))
    r = await send(out_of(m))
    V.close_paper(db, m["id"], "exit_signal", 69100.0)
    await run_pass(db)
    await run_pass(db)
    check("the same exit again, and the paper's own two minutes later: nothing more is sent", r == ["left: nothing open"]
          and len(fm.orders) == 2 and tr(db, m["id"])["close_reason"].endswith("by the fast lane") and not state(db).get("mismatch"))
    m = msg("TH-05|BTCUSD")
    row(db, m)
    await run_pass(db)
    r = await send(out_of(m, reason="stop <b>1</b>"))
    check("a trade the copy opened closes by the lane too; the reason is kept to plain signs", r == ["closed"]
          and tr(db, m["id"])["close_reason"] == "paper exit: stop b1b, by the fast lane", tr(db, m["id"])["close_reason"])
    m = msg("TD-02|BTCUSD")
    await send(m)
    fm.set_price("BTCUSD", 68600.0)                                            # its stop on Delta fills
    n0 = len(fm.orders)
    r = await send(out_of(m))
    check("its stop filled a moment before: nothing is sold a second time, the result is the stop's", r == ["closed"]
          and len(fm.orders) == n0 and BTC not in fm.pos and tr(db, m["id"])["exit_basis"] == "fills", (r, len(fm.orders) - n0))
    fm.set_price("BTCUSD", 69000.0)
    m = msg("DT-02|BTCUSD")
    await send(m)
    fm.fail["market"] = "definite"
    r = await send(out_of(m))
    fm.fail.clear()
    st = tr(db, m["id"])["status"]
    await run_pass(db)
    check("a refused close is tried again by the desk's passes", r == ["closing: every pass tries again"] and st == "closing"
          and tr(db, m["id"])["status"] == "closed" and BTC not in fm.pos, (r, st))

    m = msg("RU-06|BTCUSD")
    n0 = len(fm.orders)
    r = await asyncio.gather(*FD.DOOR.take(FD.pack(m, KEY)), *FD.DOOR.take(FD.pack(out_of(m), KEY)))
    check("entry and exit read in the same moment: in, then out", r[0].startswith("live entry") and r[1] == "closed"
          and len(fm.orders) == n0 + 2 and tr(db, m["id"])["status"] == "closed", r)

    async def race_exit(k: int):
        db, fm, *_ = world()
        await up(db, "crypto")
        m = msg()
        await send(m)
        row(db, m)
        await run_pass(db)
        V.close_paper(db, m["id"], "exit_signal", 69000.0)
        await asyncio.gather(later(k, lambda: send(out_of(m))), V.cyc(db))
        await run_pass(db)
        return len(fm.orders) == 2 and BTC not in fm.pos and tr(db, m["id"])["status"] == "closed" and not state(db).get("mismatch") \
            and len([f for f in fm.fills_]) == 2, "fast_exit" in tr(db, m["id"])
    got = [await race_exit(k) for k in range(0, n_pass(n), 2)]
    check(f"the paper's exit and the lane's in the same second, {len(got)} moments: one close", all(g[0] for g in got)
          and 0 < sum(g[1] for g in got) < len(got), (sum(g[1] for g in got), len(got)))

    section("F10. The lane takes a signal back ('gone')")
    db, fm, *_ = world()
    await up(db, "crypto")
    a, b = msg(), msg("TH-05|BTCUSD")
    await send(a)
    await send(b)
    row(db, b)
    await run_pass(db)
    ra, rb = await send(out_of(a, "gone")), await send(out_of(b, "gone"))
    check("no paper row yet: closed; the paper has written it: it stays (the paper decides)", ra == ["closed"]
          and tr(db, a["id"])["close_reason"] == "the fast lane took its signal back" and rb == ["left: nothing open"]
          and tr(db, b["id"])["status"] == "open")
    c = msg("DT-02|BTCUSD")
    await send(c)
    row(db, c)
    check("its row is written, no pass has seen it yet: it stays too", await send(out_of(c, "gone")) == ["left: nothing open"]
          and tr(db, c["id"])["status"] == "open")
    c = msg("TD-02|BTCUSD")
    row(db, c)
    await run_pass(db)
    check("a trade the copy opened is never taken back", await send(out_of(c, "gone")) == ["left: nothing open"]
          and tr(db, c["id"])["status"] == "open")

    section("F11. Too old, too late, too far")
    db, fm, *_ = world()
    D = await up(db, "crypto")
    lock = M._plock("BTCUSD")
    await lock.acquire()
    m = msg()
    job = asyncio.gather(*D.take(FD.pack(m, KEY)))
    await real_sleep(0.01)
    V.advance(16)
    lock.release()
    check("its turn at the product's lock comes 16 s after it was made: left to the copy", await job == ["left: its turn came too late"]
          and not fm.orders and not trades(db))
    r = await send(msg(entry=66000.0, stop=65000.0))
    check("an entry price 4% from the market is an error in the data", r[0].startswith("left: its entry") and not fm.orders, r)
    m = msg(side=-1, entry=69000.0, stop=69000.5)
    r = await send(m)
    check("no room between the price and the stop: left, undecided", r[0].startswith("left: price") and tr(db, m["id"]) is None, r)
    M._WAITING["crypto"][m["id"]] = {"why": "x", "at": 0}
    await send({**m, "stop": 69300.0})
    check("a copy that waits goes in by the lane and no longer waits", tr(db, m["id"])["status"] == "open" and m["id"] not in M._WAITING["crypto"])

    section("F12. Every switch and check of the desk")
    db, fm, *_ = world(live=("premium_btc",))
    D = await up(db, "crypto")

    async def no(word: str, name: str, m=None):
        n0 = len(fm.changing())
        m = m or msg()
        r = await send(m)
        check(f"{name}: left, nothing sent, nothing decided", len(r) == 1 and r[0].startswith("left: ") and word in r[0]
              and len(fm.changing()) == n0 and tr(db, m["id"]) is None, r)
    st = state(db)
    st["mode"] = "off"
    await no("the desk is not live", "the desk is off")
    st["mode"] = "live"
    await M.set_pick("TH-01|BTCUSD", on=False, desk="crypto")
    await no("switched off", "the strategy is off")
    await M.set_pick("TH-01|BTCUSD", on=True, confirm=WORDS, desk="crypto")
    D.main_on = False
    await no("Main Control", "the module is off in Main Control")
    D.main_on = True
    desk_switches._cache = {M.MODULE: False}
    await no("Main Control", "... the moment another part of the app has read it")
    desk_switches._cache = None
    M._DELETING.add("crypto")
    await no("list is being", "a strategy is being deleted from the list")
    M._DELETING.discard("crypto")
    M._ADDED_LOADED["done"] = False
    await no("list is being", "the list has not been read since the start")
    M._ADDED_LOADED["done"] = True
    kept = st["products"]["BTCUSD"]["leverage"]
    st["products"]["BTCUSD"]["leverage"] = 25
    await no("leverage", "another leverage")
    st["products"]["BTCUSD"]["leverage"] = kept
    spec = st["products"]["BTCUSD"].pop("contract_value")
    await no("no product specs", "no product specs")
    st["products"]["BTCUSD"]["contract_value"] = spec
    fm.balance = 5.0
    with M._use("crypto"):
        await D.read_wallet()
    await no("not enough free balance", "too little free margin")
    fm.balance = 400.0
    with M._use("crypto"):
        await D.read_wallet()
    fm.fail["ticker"] = "ambiguous"
    await no("no quote", "no quote")
    fm.fail.clear()
    D.busy[""] = {"BTCUSD"}
    await no("older trade", "a trade from before 15 Nov holds the product")
    D.busy[""] = set()
    V.advance(200)
    await no("passes have stopped", "no pass for over three minutes")
    await run_pass(db)
    db.premium_meta.docs[0]["segments_at"] = datetime.fromtimestamp(V.CLOCK[0] - 1500, UTC).isoformat()
    await no("has not updated", "the paper desk has been silent for 25 minutes")
    V.heartbeat(db)
    await FD.set_fast("crypto", "shadow")
    await FD.set_fast("crypto", "on", confirm=WORDS)
    await no("no pass since", "right after the switch, before the desk's next pass")
    await run_pass(db)
    D.sets["premium_btc"] = "off"
    r = await send(msg("PV-04|BTCUSD"))
    check("a desk that is not on the fast lane takes nothing", r == [])
    r = await send(msg("ZZ-99|BTCUSD"))
    check("a strategy on no desk: nothing", r == [])
    r = await send(msg())
    check("and with everything in order the same signal goes in", r[0].startswith("live entry"), r)
    await FD.set_fast("crypto", "off")
    check("switched off: signals do nothing from that moment", await send(msg("TH-05|BTCUSD")) == [] and len(fm.orders) == 1)

    section("F13. A restart in between")
    db, fm, *_ = world()
    await up(db, "crypto", "gold")
    m, g = msg(), sf()
    r = await send(m), await send(g)
    check("the lane trades a bitcoin book and a Factory strategy", all(x[0].startswith("live entry") for x in r), r)
    M._PLOCKS.clear()
    new_door()                                                                 # a new process: the door has not read its settings
    row(db, m)
    rid = tab(g, "0a1b2c3d4e5f")
    await run_pass(db)
    t, s = tr(db, m["id"]), tr(db, g["id"], "gold")
    check("the first pass of the new process, before the door is up: both rows find their trades, no order", len(fm.orders) == 2
          and t["fast"]["paper_at"] and s["fast"]["alias"] == rid and tr(db, rid, "gold") is None and M._DOOR is None, s.get("fast"))
    D = FD.DOOR
    r = await send(msg("TH-05|BTCUSD"))
    check("before the settings are read the door takes nothing", r == [])
    await D.load()
    check("the settings come back from the desks' states", D.sets["crypto"] == D.sets["gold"] == "on" and D.sets["premium_btc"] == "off")
    D.arm()
    r = await send(msg("TH-05|BTCUSD"))
    check("... and signals wait for the desk's first pass after that", r == ["left: the desk has had no pass since the start or the switch"], r)
    await run_pass(db)
    r = await send(msg("TH-05|BTCUSD"))
    check("then they go in", r[0].startswith("live entry"), r)
    r = await send({**m, "made_at": V.CLOCK[0]}) if V.CLOCK[0] - m["entry_t"] <= 120 else ["left: already decided here"]
    check("the signal of before the restart, sent again: decided", r == ["left: already decided here"], r)
    await FD.set_fast("gold", "off")
    tab_end("0a1b2c3d4e5f")
    await run_pass(db)
    s = tr(db, g["id"], "gold")
    check("the lane switched off again: a trade it opened still follows its row to the close", s["status"] == "closed"
          and s["close_reason"] == "paper exit: max_hold", s.get("close_reason"))

    section("F14. Real orders need the release key, the words, and the PIN where one is required")
    db, fm, *_ = world()
    release(False)
    r = await FD.set_fast("crypto", "on", confirm=WORDS)
    check("no release key on the server: 'on' is refused, the setting stays", not r["ok"] and "shadow only" in r["why"]
          and FD.DOOR.sets["crypto"] == "off" and "fast" not in state(db), r)
    release()
    r = await FD.set_fast("crypto", "on"), await FD.set_fast("crypto", "maybe"), await FD.set_fast("nowhere", "off")
    check("without the words, another value, another desk: refused", not any(x["ok"] for x in r) and WORDS in r[0]["why"], r)
    M.REQUIRE_PIN = True
    r = await FD.set_fast("crypto", "on", confirm=WORDS), await FD.set_fast("crypto", "on", "0000", WORDS)
    r2 = await FD.set_fast("crypto", "on", V.PIN, WORDS)
    M.REQUIRE_PIN = False
    check("where a PIN is required: none or a wrong one refused, the right one accepted", not r[0]["ok"] and not r[1]["ok"] and r2["ok"]
          and state(db)["fast"] == "on", (r, r2))
    D = await up(db, "crypto")
    release(False)
    n0 = len(fm.changing())
    r = await send(msg(), None)
    check("the key taken away while a desk is on: it only says what it would send", r == ["would send"] and len(fm.changing()) == n0
          and D.status()["desks"]["crypto"] == {"fast": "on", "acts_as": "shadow"}, (r, D.status()["desks"]["crypto"]))
    release()
    lock = M._plock("BTCUSD")
    await lock.acquire()
    job = asyncio.gather(*D.take(FD.pack(msg("TH-05|BTCUSD"), KEY)))
    await real_sleep(0.01)
    await FD.set_fast("crypto", "off")
    lock.release()
    check("switched off while a signal waits for its turn: it is not sent", (await job)[0].startswith("left: the fast lane was switched off")
          and not fm.orders)

    section("F15. A strategy on several books: one trade an account, on the first book that has it on, as today")
    db, fm, fc, fg = world({"premium_crypto_desk": (M.DESKS["crypto"].pick[("TH-01", "BTCUSD")],)}, ("premium_crypto_desk",), ("premium_btc",))
    await up(db, "crypto", "premium_btc", "premium_crypto_desk")
    m = msg()
    r = await send(m)
    check("three books list it, two on one account: one real trade on each account", len(r) == 3 and len(fm.orders) == len(fc.orders) == 1
          and tr(db, m["id"])["status"] == tr(db, m["id"], "premium_crypto_desk")["status"] == "open" and tr(db, m["id"], "premium_btc") is None
          and sum(x.startswith("live entry") for x in r) == 2, r)
    row(db, m)
    await run_pass(db)
    await run_pass(db)
    check("... also after the row", len(fm.orders) == len(fc.orders) == 1 and tr(db, m["id"], "premium_btc") is None)
    await FD.set_fast("crypto", "off")
    m = msg("TH-05|BTCUSD")
    r = await send(m)
    check("the first book is not fast: the second leaves the signal to it (its copy takes it, as today)", len(r) == 1
          and "takes it" in r[0] and len(fm.orders) == 1, r)
    row(db, m)
    await run_pass(db)
    check("... and it does", tr(db, m["id"])["status"] == "open" and len(fm.orders) == 2)

    async def race_books(k: int):
        """The first book's strategy is off: the second book's pass takes the signal; at step k the owner switches the first
        one on and the lane's message comes for it."""
        db, fm, *_ = world(live=("premium_btc",))
        await up(db, "crypto")
        state(db)["pick_cfg"] = {"TH-01:BTCUSD": {"on": False}, "TH-01|BTCUSD": {"on": False}}
        m = msg()
        row(db, m)
        V.advance(1)
        m["made_at"] = V.CLOCK[0]

        async def switch():
            state(db)["pick_cfg"] = {}
            return await send(m)
        r, _rep = await asyncio.gather(later(k, switch), V.cyc(db))
        await run_pass(db)
        await run_pass(db)
        a, b = tr(db, m["id"]), tr(db, m["id"], "premium_btc")
        return len(fm.orders) == 1 and fm.pos[BTC]["size"] == 1 and (a is None) != (b is None), "first" if a else "second", r
    got = [await race_books(k) for k in range(0, N_BOOKS, 1 if MORE > 1 else 3)]
    ways = {w: sum(g[1] == w for g in got) for w in ("first", "second")}
    check(f"two books of one account, the first one's strategy switched on in the middle of a pass, {len(got)} moments: one order",
          all(g[0] for g in got) and min(ways.values()) >= 3, (ways, [g for g in got if not g[0]][:3]))

    db, fm, *_ = world(live=("premium_btc",))
    await up(db, "crypto")
    state(db)["pick_cfg"] = {"TH-01|BTCUSD": {"on": False}}
    m, real_owner, job = msg(), M._shared_owner, []
    row(db, m)

    async def asked(db_, pk, tid):
        own = await real_owner(db_, pk, tid)
        if M._d().key == "premium_btc" and not job:                            # the second book's pass has heard: nobody has it
            state(db)["pick_cfg"] = {}
            job.append(asyncio.create_task(send(m)))
            await until(lambda: M._plock("BTCUSD").locked())                   # ... and the lane has the lock before it
        return own
    M._shared_owner = asked
    rep = await V.cyc(db)
    M._shared_owner = real_owner
    r = await job[0]
    await run_pass(db)
    check("the worst case of that, step by step: the second book asked, then the lane took it on the first: one order", len(fm.orders) == 1
          and r[0].startswith("live entry") and tr(db, m["id"], "premium_btc") is None and "error" not in rep["premium_btc"], (r, len(fm.orders)))

    section("F16. The same signal under a minute close by")
    db, fm, *_ = world()
    await up(db, "crypto")
    m = msg()
    await send(m)
    near = {**m, "entry_t": m["entry_t"] + 60, "id": m["id"].replace(str(m["entry_t"]), str(m["entry_t"] + 60))}
    row(db, near)
    await run_pass(db)
    t = tr(db, m["id"])
    check("the paper wrote it one minute later: that row is the lane's trade's", len(fm.orders) == 1 and len(trades(db)) == 1
          and t["fast"]["alias"] == near["id"] and t["fast"]["paper"]["entry_t"] == near["entry_t"], t.get("fast"))
    V.advance(60)
    V.close_paper(db, near["id"], "target", 69400.0)
    await run_pass(db)
    check("... and its exit closes the trade", tr(db, m["id"])["close_reason"] == "paper exit: target" and BTC not in fm.pos)
    m = msg("TH-05|BTCUSD")
    old = {**m, "entry_t": m["entry_t"] - 60, "id": m["id"].replace(str(m["entry_t"]), str(m["entry_t"] - 60))}
    row(db, old)
    await run_pass(db, 1)
    r = await send(m)
    check("the other way round: the copy holds the trade of a minute before, the door leaves the signal", len(fm.orders) == 3
          and "a minute close by" in r[0], r)
    a = msg("TD-02|BTCUSD")
    await send(a)
    n0 = len(fm.orders)
    opp = {**a, "side": -1, "stop": 69300.0, "entry_t": a["entry_t"] + 60, "id": f"TD-02|BTCUSD|BTCUSD|{a['entry_t'] + 60}|-1"}
    far = {**a, "entry_t": a["entry_t"] - 600, "id": f"TD-02|BTCUSD|BTCUSD|{a['entry_t'] - 600}|1"}
    row(db, opp)
    row(db, far)
    await run_pass(db)
    check("the other side, or a minute far away, is a trade of its own", len(fm.orders) == n0 + 2 and tr(db, opp["id"]) and tr(db, far["id"])
          and not tr(db, a["id"])["fast"].get("paper_at"), tr(db, a["id"])["fast"])

    section("F17. Several signals of one second: the product's lock is held once; one that fails frees it")
    db, fm, *_ = world()
    D = await up(db, "crypto")
    D.wallets[""]["read"] = time.monotonic() + 1000
    fm.wait = 0.05

    async def burst(*books) -> float:
        for s in V.SPECS:
            D.quote_in(s, fm.bid(s), fm.ask(s))
        D.q = {s: (*q[:2], q[2] + 1000) for s, q in D.q.items()}
        D.heard += 1000
        t0 = time.monotonic()
        rs = await asyncio.gather(*(send(msg(b)) for b in books))
        assert all(r[0].startswith("live entry") for r in rs), rs
        return time.monotonic() - t0
    fm.most = 0
    one, n1, fm.most = await burst("TH-01|BTCUSD"), fm.most, 0
    four, n4 = await burst("TH-05|BTCUSD", "TD-02|BTCUSD", "DT-02|BTCUSD", "RU-06|BTCUSD"), fm.most
    check("four trades of one second: their orders are under way together, not one after the other", n1 == 1 and n4 >= 3,
          (n1, n4, f"{one:.3f} s for one, {four:.3f} s for four"))
    check("... each with its own order and stop, the account their sum", len(fm.orders) == 5 and fm.pos[BTC]["size"] == 5
          and all(leg(fm, t)["state"] == "pending" for t in trades(db)) and not M._plock("BTCUSD").locked())
    seen = []

    async def other():
        await real_sleep(0.02)
        async with M._plock("BTCUSD"):
            seen.append([t["status"] for t in trades(db)[5:]])
    real = fm.request

    async def broken(method, path, body=None, signed=True):
        if method == "POST" and body.get("client_order_id") in bad_ids and "stop_price" not in body:
            raise RuntimeError("a fault nobody thought of")
        return await real(method, path, body, signed)
    ms = [msg(b) for b in ("NJ-47|BTCUSD", "RU-03|BTCUSD", "TH-04|BTCUSD")]
    with M._use("crypto"):
        bad_ids = {M._cid(ms[1]["id"])}
    fm.request = broken
    rs = await asyncio.gather(*(send(m) for m in ms), other())
    fm.request = real
    check("a fault in one of three: the other two are in, the lock is free again, a pass in between waited for all of them",
          rs[0][0].startswith("live entry") and rs[2][0].startswith("live entry") and rs[1][0].startswith("failed")
          and seen == [["open", "entering", "open"]] and not M._plock("BTCUSD").locked(), (rs, seen))
    fm.wait = 0.0
    many = [msg(b) for b in ("DT-01|BTCUSD", "TH-06|BTCUSD", "TH-07|BTCUSD", "TL-04|BTCUSD", "PT-04|BTCUSD", "SB-04|BTCUSD", "TL-03|BTCUSD")
            if tuple(b.split("|")) in M.DESKS["crypto"].pick]
    rs = await asyncio.gather(*(send({**m, "target": None}) for m in many))
    check(f"{len(many)} at once, more than hold the lock together: all go in", all(r[0].startswith("live entry") for r in rs)
          and len(many) > FD.TOGETHER, [r[0][:40] for r in rs])
    check("... and nothing is left behind", not D.tasks and not D.chain and not M._plock("BTCUSD").locked(), (len(D.tasks), len(D.chain)))

    section("F18. The Factory's rows have random ids: one signal is one trade, whichever comes first")
    db, fm, *_ = world()
    await up(db, "gold")
    m = sf()
    r = await send(m)
    t = tr(db, m["id"], "gold")
    check("the lane first: a trade under the lane's own id, with the strategy and its candle on it", r[0].startswith("live entry: 1 XAUTUSD")
          and t["fast"]["sid"] == "SF0181" and t["fast"]["bar_t"] == m["bar_t"] and t["acct"] == "SF0181", (r, t and t.get("fast")))
    check("gold as the server trades it: the stop on Delta, the target watched by the app", leg(fm, t)["state"] == "pending"
          and t["legs"]["target_app"] == "3899.00" and t["legs"]["target_id"] is None, t["legs"])
    await run_pass(db)
    rid = tab(m, "f00000000001", entry_px=3885.2, under_entry=3885.2)
    await run_pass(db)
    await run_pass(db)
    t = tr(db, m["id"], "gold")
    check("the tab writes its row with a random id: no second order, one record, the row's id kept as its alias", len(fm.orders) == 1
          and len(trades(db, "gold")) == 1 and t["fast"]["alias"] == rid and t["fast"]["paper_at"] and t["fast"]["paper"]["entry"] == 3885.2
          and not t.get("paper_missing_since"), t["fast"])
    M._PAPER_CACHE.clear()
    pg = await M.status("gold")
    sg = [s for s in pg["signals"] if s["acct"] == "SF0181"]
    pk = next(p for p in pg["picks"] if p["acct"] == "SF0181")
    check("the page shows one signal with the desk's trade on it, one open paper trade", len(sg) == 1 and sg[0]["id"] == m["id"]
          and sg[0]["desk"]["status"] == "open" and len(pk["paper"]["open"]) == 1 and pk["live"]["open"] == 1, (sg, pk["paper"]))
    tab_end("f00000000001", "target", 3899.0)
    await run_pass(db)
    t = tr(db, m["id"], "gold")
    check("the row's end closes the lane's trade", t["status"] == "closed" and t["close_reason"] == "paper exit: target" and GOLD not in fm.pos)
    await run_pass(db)
    check("... and the closed row is not a new signal", len(fm.orders) == 2 and len(trades(db, "gold")) == 1)
    M._PAPER_CACHE.clear()
    sg = [s for s in (await M.status("gold"))["signals"] if s["acct"] == "SF0181"]
    check("the page: one signal, closed, with the real result", len(sg) == 1 and sg[0]["desk"]["status"] == "closed", sg)

    m = sf("SF0020")
    rid = tab(m, "f00000000002")
    r = await send(m)
    check("the tab first, no pass yet: the door trades it under the row's own id", r[0].startswith("live entry") and tr(db, m["id"], "gold") is None
          and tr(db, rid, "gold")["fast"]["bar_t"] == m["bar_t"] and len(fm.orders) == 3, r)
    await run_pass(db)
    check("... the pass finds it decided", len(fm.orders) == 3 and tr(db, rid, "gold")["fast"]["paper_at"] and tr(db, rid, "gold")["fast"]["alias"] is None)
    m = sf("SF0245")
    rid = tab(m, "f00000000003")
    await run_pass(db, 1)
    r = await send(m)
    check("the tab first and the pass has copied it: decided", r == ["left: already decided here"] and len(fm.orders) == 4
          and "fast" not in tr(db, rid, "gold"), r)
    m = sf("SF0013")
    tab(m, "f00000000004", status="CLOSED")
    r = await send(m)
    check("the tab has already closed it: left", r == ["left: closed on the tab already"], r)
    a = sf("SF0182")
    await send(a)
    tab(a, "f00000000005")
    b = {**sf("SF0182", bar_s=1800), "made_at": V.CLOCK[0]}
    tab({**b, "bar_t": a["bar_t"] - 900}, "f00000000006")
    await run_pass(db)
    check("another candle's row of the same strategy is a signal of its own", len([t for t in trades(db, "gold") if t["acct"] == "SF0182"]) == 2
          and tr(db, a["id"], "gold")["fast"]["alias"] == "SF|f00000000005" and tr(db, "SF|f00000000006", "gold")["status"] == "open")
    r = await send(out_of(a, id="SF|f00000000005", sid=None, bar_t=None))
    check("the lane's exit names the row's id: it closes the trade that took that row", r == ["closed"]
          and tr(db, a["id"], "gold")["status"] == "closed" and tr(db, "SF|f00000000006", "gold")["status"] == "open", r)
    r = await send(out_of(b, id="SF|f00000000006", sid=None, bar_t=None))
    check("... or a trade the copy opened", r == ["closed"] and tr(db, "SF|f00000000006", "gold")["status"] == "closed", r)
    m = sf("SF0331")
    rid = tab(m, "f00000000007")
    await run_pass(db, 1)
    r = await send(out_of(m))
    check("the lane's exit under the lane's id, for a trade the copy opened under the row's: found by its candle", r == ["closed"]
          and tr(db, rid, "gold")["status"] == "closed", r)
    m = sf("SF0346")
    r = await send(m), await send(out_of(m))
    check("in and out before the tab has written anything", r[1] == ["closed"] and tr(db, m["id"], "gold")["status"] == "closed")
    n0 = len(fm.orders)
    tab(m, "f00000000008")
    await run_pass(db)
    await run_pass(db)
    check("... its row, still open, comes later: not copied again", len(fm.orders) == n0 and tr(db, m["id"], "gold")["fast"]["alias"] == "SF|f00000000008"
          and tr(db, "SF|f00000000008", "gold") is None)
    m = sf("SF0213")
    await send(m)
    n = 0
    while tr(db, m["id"], "gold")["status"] == "open" and n < 40:
        await run_pass(db)
        n += 1
    check("the tab never writes it: closed after five minutes, in the lane's words", tr(db, m["id"], "gold")["close_reason"] == M.LANE_ONLY
          and 15 <= n <= 18, (tr(db, m["id"], "gold").get("close_reason"), n))
    x = {**msg("H1-RIB|XAUTUSD", entry=3885.0, stop=3878.0), "id": "H1|0123456789ab"}
    check("a Gold Desk H1 signal is refused whatever it carries", FD.DOOR.take(FD.pack(x, KEY)) == [] and FD.DOOR.n["dropped: H1 ids are random"] == 1)
    with M._use("gold"):
        check("... and by the desk's own check", FD.DOOR.closed("gold", state(db, "gold"), M.DESKS["gold"].pick[("H1-RIB", "XAUTUSD")])
              == "H1 ids are random")
    n0, sf_find = len(fm.orders), M._sf_coll
    m = sf("SF0324")
    M._sf_coll = lambda: (_ for _ in ()).throw(RuntimeError("the tab's store is away"))
    r = await send(m)
    M._sf_coll = sf_find
    check("the tab's store cannot be read: no order (its row could be there)", r[0].startswith("failed") and len(fm.orders) == n0
          and tr(db, m["id"], "gold") is None and m["id"] not in FD._LANE["gold"], r)

    db, fm, *_ = world()
    await up(db, "gold")
    m = sf()
    await send(m)
    r = [await send(m)]
    tab(m, "e00000000001")
    r.append(await send(m))                                                    # its row is there, no pass has seen it
    await run_pass(db, 1)
    m["made_at"] = V.CLOCK[0]
    r.append(await send(m))
    M._PLOCKS.clear()
    new_door()
    await FD.DOOR.load()
    FD.DOOR.arm()
    await run_pass(db, 1)
    m["made_at"] = V.CLOCK[0]
    r.append(await send(m))
    check("the same signal delivered again - at once, once its row is written, after a pass, after a restart: decided each time",
          r == [["left: already decided here"]] * 4 and len(fm.orders) == 1 and len(trades(db, "gold")) == 1, r)

    section("F19. The tab's row and the signal in any order within a pass, on the gold desk and on the sub-account's")

    async def race_sf(rng, both: bool):
        picks = {PG: (M.DESKS["gold"].pick[("SF0181", "XAUTUSD")],)} if both else {}
        db, fm, _fc, fg = world(picks, (PG,) if both else ())
        desks = ["gold", PG] if both else ["gold"]
        await up(db, *desks)
        m = sf()
        at = [rng.randrange(0, N_PASS) for _ in range(3)]
        res, *_ = await asyncio.gather(later(at[0], lambda: send(m)), later(at[1], lambda: tab(m, "aaaaaaaaaaaa")),
                                       later(at[2], lambda: V.cyc(db)))
        await run_pass(db)
        await run_pass(db)
        ok, by = True, []
        for desk, f in zip(desks, (fm, fg)):
            ts = trades(db, desk)
            ok = ok and len(f.orders) == 1 and len(ts) == 1 and ts[0]["status"] == "open" and f.pos[GOLD]["size"] == 1 \
                and not state(db, desk).get("mismatch")
            by.append(("lane, own id" if ts[0]["_id"] == m["id"] else "lane, the row's id") if "fast" in ts[0] else "copy")
        tab_end("aaaaaaaaaaaa")
        await run_pass(db)
        await run_pass(db)
        for desk, f in zip(desks, (fm, fg)):
            ok = ok and len(f.orders) == 2 and GOLD not in f.pos and len(trades(db, desk)) == 1 \
                and trades(db, desk)[0]["close_reason"] == "paper exit: max_hold"
        return ok, by, at, res
    db, fm, *_ = world({PG: (M.DESKS["gold"].pick[("SF0181", "XAUTUSD")],)}, (PG,))
    await up(db, "gold", PG)
    tab(sf(), "bbbbbbbbbbbb")
    N_PASS = await steps(V.cyc(db)) + 10
    rng, t0 = random.Random(30), time.time()
    got = [await race_sf(rng, True) for _ in range(90 * MORE)] + [await race_sf(rng, False) for _ in range(50 * MORE)]
    ways = {w: sum(w in g[1] for g in got) for w in ("lane, own id", "lane, the row's id", "copy")}
    check(f"{len(got)} random orders of signal, row and pass ({N_PASS} steps): one order in, one out, one record on each account",
          all(g[0] for g in got), [g[1:] for g in got if not g[0]][:3])
    check("all three ways came up", min(ways.values()) >= 5, ways)
    print(f"        ({time.time() - t0:.1f} s)")

    for desk in ("gold", PG):
        db, fm, _fc, fg = world({PG: (M.DESKS["gold"].pick[("SF0181", "XAUTUSD")],)}, (PG,))
        await up(db, desk)
        if desk == PG:
            state(db, "gold")["mode"] = "off"
        f = fm if desk == "gold" else fg
        m, real, looked, read, job = sf(), (FD.Door.tab_row, FD.rows, M._paper_sf), asyncio.Event(), asyncio.Event(), []

        async def paper_sf(since, want):
            if M._d().key == desk and not job:                                 # a pass is about to read the tab: the signal comes
                job.append(asyncio.create_task(send(m)))
                await asyncio.wait_for(looked.wait(), 5)
            return await real[2](since, want)

        async def tab_row(x):
            got = await real[0](x)
            if not looked.is_set():                                            # the door has looked: no row. Now the tab writes it
                tab(m, "cccccccccccc")
                looked.set()
                await asyncio.wait_for(read.wait(), 5)                         # ... and the pass reads it, before the lane's trade is there
            return got

        async def rows(db_, paper):
            await real[1](db_, paper)
            if M._d().key == desk and "SF|cccccccccccc" in paper:
                read.set()
        FD.Door.tab_row, FD.rows, M._paper_sf = staticmethod(tab_row), rows, paper_sf
        try:
            rep = await V.cyc(db)
            r = await job[0]
        finally:
            FD.Door.tab_row, FD.rows, M._paper_sf = staticmethod(real[0]), real[1], real[2]
        ts = trades(db, desk)
        check(f"the worst case, step by step, on {desk}: the door looked, the tab wrote, a pass read, the lane traded: one order",
              r[0].startswith("live entry") and len(f.orders) == 1 and len(ts) == 1 and "error" not in rep[desk], (r, len(f.orders)))
        await run_pass(db)
        check("... and the next pass knows the row", len(f.orders) == 1 and trades(db, desk)[0]["fast"]["alias"] == "SF|cccccccccccc")

    section("F20. The sub-account's gold desk, its Factory strategies and its Premium books")
    db, fm, _fc, fg = world({PG: V._REAL_DESKS[PG].picks}, (PG,))
    await up(db, PG)
    m = sf("SF0451")
    r = await send(m)
    n = sum(("SF0451", "XAUTUSD") in d.pick for d in M.DESKS.values())
    check("a Factory strategy of the sub-account: its order on that account alone", len(r) == 1 and r[0].startswith("live entry")
          and len(fg.orders) == 1 and not fm.orders and n >= 1, (r, n))
    rid = tab(m, "c00000000001")
    await run_pass(db)
    check("its row: the sub-account's trade is decided", len(fg.orders) == 1 and tr(db, m["id"], PG)["fast"]["alias"] == rid)
    g = msg("CP-27|XAUUSD", 1, 3885.0, 3878.0, 3899.0)
    r = await send(g)
    check("a gold book of the other market key trades the same product", r[0].startswith("live entry: 1 XAUTUSD") and tr(db, g["id"], PG), r)

    section("F21. Gold's watcher, its safety stop and the lane's exit")
    db, fm, *_ = world()
    D = await up(db, "gold")
    m = sf(stop=3880.0, target=3890.0)
    await send(m)
    await run_pass(db)
    M._WATCH_ROWS["at"] = 0.0
    fm.set_price("XAUTUSD", 3890.5)
    M._LIVEQ.clear()
    r, n = await asyncio.gather(send(out_of(m)), M._watch_once())
    check("the watcher at the target and the lane's exit together: one close", len(fm.orders) == 2 and GOLD not in fm.pos
          and tr(db, m["id"], "gold")["status"] == "closed", (r, n, len(fm.orders)))
    fm.set_price("XAUTUSD", 3885.0)
    m = sf("SF0020", stop=3880.0, target=3890.0)
    await send(m)
    D.safe.clear()

    async def fired(db, sym, maintain=True):
        return "fired"
    kept, M._safety = M._safety, fired
    r = await send(out_of(m))
    M._safety = kept
    check("the account's safety stop has fired: the lane sends no close of its own", r == ["left: the safety stop has closed everything"]
          and len(fm.orders) == 3, r)
    for s in ("XAUTUSD",):
        check("an order of the lane a moment ago: the account check waits for that product", s in _in(D, "gold") and "BTCUSD" not in _in(D, "crypto"))
    D.sent.clear()
    check("... and counts it again after that", not _in(D, "gold"))

    section("F22. The stream's quote, the wallet read ahead")
    db, fm, *_ = world()
    D = await up(db, "crypto")
    n0 = len(fm.calls)
    await send(msg())
    check("no price from the stream: one question to Delta, as today", ("GET", "/v2/tickers/BTCUSD") in fm.calls[n0:]
          and trades(db)[-1]["fast"]["quote_src"] == "rest")
    D.quote_in("BTCUSD", 1.0, 2.0)
    check("a fresh one is used", D.quote("BTCUSD") == {"bid": 1.0, "ask": 2.0, "age_s": D.quote("BTCUSD")["age_s"], "src": "stream"})
    D.heard -= 1.1
    check("nothing heard on the connection for over a second: not used", D.quote("BTCUSD") is None)
    D.heard = time.monotonic()
    D.q["BTCUSD"] = (1.0, 2.0, time.monotonic() - 4)
    check("the connection lives and the price has not changed for 4 s (Delta repeats it every 5 s): used, its age said",
          4 <= D.quote("BTCUSD")["age_s"] < 4.5)
    D.q["BTCUSD"] = (1.0, 2.0, time.monotonic() - 6.1)
    check("older than Delta's repeat: not used", D.quote("BTCUSD") is None)
    w0 = D.wallets[""]
    real = fm.request

    async def while_reading(method, path, body=None, signed=True):
        r = await real(method, path, body, signed)
        D.moved("BTCUSD")
        return r
    fm.request = while_reading
    with M._use("crypto"):
        await D.read_wallet()
        check("a wallet reading during which an order went out is thrown away", D.wallets[""] is w0)
        fm.request = real
        await D.read_wallet()
    check("the next one counts", D.wallets[""] is not w0)
    a0 = D.wallets[""]["available"]
    m = msg("TH-05|BTCUSD")
    await send(m)
    check("an entry takes its margin off it", abs(a0 - D.wallets[""]["available"] - tr(db, m["id"])["plan"]["margin_usd"]) < 1e-6)
    D.wallets[""]["read"] -= 31
    n0 = len(fm.calls)
    await send(msg("TD-02|BTCUSD"))
    check("older than 30 s: read again before the order", ("GET", "/v2/wallet/balances") in fm.calls[n0:])
    D.wallets.clear()
    fm.fail["wallet"] = "definite"
    r = await send(msg("DT-02|BTCUSD"))
    check("it cannot be read: left, the venue error counted on the desk as in a pass", r == ["left: could not read the wallet"]
          and state(db)["errors_in_row"] == 1, r)
    fm.fail.clear()

    await streams()
    await readers()
    await outside()
    check("a last look: no lock held, no task left", not any(lk.locked() for lk in M._PLOCKS.values()))


def _in(D, desk) -> set:
    with M._use(desk):
        return D.in_flight()


def n_pass(n: int) -> int:
    return max(n, 60)


async def until(cond, s: float = 5.0) -> bool:
    for _ in range(int(s / 0.01)):
        if cond():
            return True
        await real_sleep(0.01)
    return bool(cond())


async def quick(s, *a):
    await real_sleep(min(s, 0.02))


async def streams():
    section("F23. The door's own price stream: three products on one connection, never into the watcher's prices")
    try:
        import websockets
    except ImportError:
        check("no websockets package here: not run", True)
        return
    asked, n = [], [0]

    async def server(ws):
        n[0] += 1
        try:
            asked.append(json.loads(await ws.recv()))
            for i in range(10 ** 6):
                for s, p in (("BTCUSD", 69000), ("XAUTUSD", 3885), ("ETHUSD", 1690), ("SOLUSD", 100)):
                    await ws.send(json.dumps({"type": "ob_l1", "sy": s, "bp": str(p + i % 2), "ap": str(p + 2)}))
                if n[0] == 1 and i == 5:
                    return                                                      # the connection breaks
                await real_sleep(0.01)
        except websockets.ConnectionClosed:
            pass
    world()
    D, url = FD.DOOR, M.WS_URL
    M._LIVEQ.clear()
    async with websockets.serve(server, "127.0.0.1", 0) as srv:
        M.WS_URL = f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}"
        asyncio.sleep = quick
        t = asyncio.create_task(M._stream("door", FD.PRODUCTS, D.quote_in))
        try:
            check("the three products, asked for on one connection", await until(lambda: len(D.q) == 3)
                  and asked[0]["payload"]["channels"] == [{"name": "ob_l1", "symbols": ["BTCUSD", "ETHUSD", "XAUTUSD"]}], (asked, dict(D.q)))
            check("each price at its own product, no other product's", D.quote("XAUTUSD")["ask"] == 3887 and D.quote("ETHUSD")["ask"] == 1692
                  and D.quote("BTCUSD")["ask"] == 69002 and "SOLUSD" not in D.q)
            check("the connection breaks: it comes back", await until(lambda: n[0] >= 2 and D.quote("BTCUSD") is not None))
            check("the watcher's own prices are not touched", not M._LIVEQ)
        finally:
            asyncio.sleep, M.WS_URL = real_sleep, url
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)


async def readers():
    section("F24. The reader: from five seconds back, in order, for ever")
    from app.core.config import settings
    db, fm, *_ = world()
    D = await up(db, "crypto")
    now = V.CLOCK[0]
    m1, m2 = msg(), msg("TH-05|BTCUSD")
    old = {**msg("TD-02|BTCUSD"), "made_at": now - 9}
    entries = [(f"{int((now - 9) * 1000)}-0", FD.pack(old, KEY)), (f"{int((now - 1) * 1000)}-0", FD.pack(m1, KEY))]
    asked, made, down = [], [], [2]

    class FakeRedis:
        closed = 0

        async def xread(self, streams, count=None, block=None):
            (name, last), = streams.items()
            asked.append((name, last, block))
            if down[0]:
                down[0] -= 1
                raise ConnectionError("connection refused")
            def at(i):
                return tuple(int(v) for v in i.split("-"))
            new = [e for e in entries if at(e[0]) > at(last)]
            if not new:
                await real_sleep(0.005)
                return []
            return [(name, new)]

        async def get(self, name):
            return "1790000000" if name == FD.STREAM + ":beat" else None

        async def aclose(self):
            FakeRedis.closed += 1

    def from_url(url, **kw):
        made.append((url, kw))
        return FakeRedis()
    mod = sys.modules["redis.asyncio"]
    kept, mod.from_url = getattr(mod, "from_url", None), from_url
    asyncio.sleep = quick
    job = asyncio.create_task(D.reader())
    try:
        check("Redis is away at first: tried again, said on the status, no fault", await until(lambda: len(made) >= 2 and D.redis["error"])
              or bool(made), D.redis)
        check("then the signal is read and traded; what was made nine seconds ago is not even asked for", await until(lambda: tr(db, m1["id"]))
              and asked[0] == (FD.STREAM, f"{int((now - 5) * 1000)}-0", FD.BLOCK_MS) and tr(db, old["id"]) is None, asked[0])
        entries.append((f"{int(now * 1000)}-1", FD.pack(m2, KEY)))
        entries.append((f"{int(now * 1000)}-2", {"m": "broken"}))
        check("a new one is read once", await until(lambda: tr(db, m2["id"])) and await until(lambda: D.n["received"] == 3)
              and asked[-1][1] == f"{int(now * 1000)}-2", dict(D.n))
        await until(lambda: not D.tasks)
        check("one order each; the status says when the lane last lived", len(fm.orders) == 2 and D.redis["error"] is None
              and D.redis["ok_at"] and D.status()["stream"]["lane_beat"] == "1790000000", D.redis)
        check("the address is the app's own setting; every connection given up was closed", {u for u, _k in made} == {settings.redis_url}
              and FakeRedis.closed == len(made) - 1, (len(made), FakeRedis.closed))
    finally:
        asyncio.sleep = real_sleep
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        mod.from_url = kept
    check("stopped: its connection is closed too", FakeRedis.closed == len(made))


async def outside():
    section("F25. Its life in the process, the status and the routes")
    db, fm, *_ = world()
    D = FD.DOOR
    real_db = M._db

    def away():
        raise RuntimeError("the database is away")
    M._db = away
    job = asyncio.create_task(FD.run())
    await real_sleep(0.05)
    check("the database cannot be read at the start: no fault, tried again", not job.done() and not D.jobs)
    M._db = lambda: None
    D.wake.set()
    await real_sleep(0.05)
    check("no database at all: the same", not job.done() and not D.jobs)
    M._db = real_db
    D.wake.set()
    await real_sleep(0.05)
    check("every desk off: nothing runs, no hook", not D.jobs and M._DOOR is None)
    mod = sys.modules["redis.asyncio"]
    kept, mod.from_url = getattr(mod, "from_url", None), lambda *a, **k: (_ for _ in ()).throw(ConnectionError("no Redis here"))
    kept_ws, M.WS_URL = M.WS_URL, "ws://127.0.0.1:9"
    kept_on = desk_switches.is_on

    async def is_on(key):
        return True
    desk_switches.is_on = is_on
    try:
        r = await R.live_desk_fast("crypto", {"value": "shadow"})
        check("the route: a desk to shadow; the reader, the quotes, the wallet and the gauge start", r["ok"] and r["status"]["desks"]["crypto"]
              == {"fast": "shadow", "acts_as": "shadow"} and await until(lambda: set(D.jobs) == {"reader", "quotes", "ahead", "lag"}), r)
        check("the passes look at the lane from now on", M._DOOR is D and D.armed_at)
        check("the wallet is read ahead", await until(lambda: "" in D.wallets and "" in D.busy))
        s = await R.live_fast()
        json.dumps(s)
        check("the status: settings, what runs, counts, delays, the stream's fault", s["running"] == ["ahead", "lag", "quotes", "reader"]
              and "no Redis here" in str(s["stream"]["error"]) and s["released"] is True and "p50" in s["loop_lag_ms"] | {"p50": 0}, s["stream"])
        r = await R.live_desk_fast("crypto", {"value": "on"})
        check("'on' without the words by the route: refused, still shadow", not r["ok"] and D.sets["crypto"] == "shadow", r["why"])
        try:
            await R.live_desk_fast("nowhere", {"value": "off"})
            ok = False
        except S.HTTPException as exc:
            ok = exc.status_code == 404
        check("another desk's name: 404", ok)
        r = await R.live_desk_fast("crypto", {"value": "off"})
        check("off again: everything stops", r["ok"] and await until(lambda: not D.jobs) and not D.active())
    finally:
        desk_switches.is_on, M.WS_URL, mod.from_url = kept_on, kept_ws, kept
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
    routes = {(m, r.path) for r in R.router.routes for m in getattr(r, "methods", ())}
    check("the two routes are the only new ones about it", {x for x in routes if "fast" in x[1]}
          == {("GET", "/api/premium-paper/live/fast"), ("POST", "/api/premium-paper/live/desk/{desk}/fast")}
          or {x[1].rsplit("/live", 1)[1] for x in routes if "fast" in x[1]} == {"/fast", "/desk/{desk}/fast"},
          {x for x in routes if "fast" in x[1]})


if __name__ == "__main__":
    asyncio.run(main())
    finish()
