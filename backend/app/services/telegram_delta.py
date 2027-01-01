"""Delta Live Telegram Trading (1 Jan 2027). REAL MONEY.

The owner: "create a module, Delta Live Telegram Trading; give configuration in the Telegram Signals module at each channel
level, where I can add the channel's signals for live trading; if I add there, the channel's signals take positions here;
two desks, one crypto, one gold; the same accounts: gold to the Premium Gold Desk, crypto to the Premium Crypto Desk".

Two more desks of premium_live, "tg_crypto" and "tg_gold", each on the Delta sub-account its Premium desk trades. A channel
stands where the other desks have a strategy: its Pick is acct = the channel's name, mkt = CRYPTO or GOLD. It is added from
the Telegram Signals page (add) and kept in the desk's state, like a strategy added from the Premium Strategies page.

The signals come from a small program of its own, the reader: it reads the added channels' public pages every few seconds,
follows the prices, and writes every signal to SIGNALS and its own pulse to META. This file turns a signal whose entry price
was reached into trades of the desk. premium_live does everything that touches money, as for every other desk.

The rules of a signal:
- only one posted after its channel was added and switched ON; only when its entry is reached while the desk is live;
- its size is shared out over its targets: one trade a target, all with the signal's stop (1 contract: the first target);
- in within LATE_S of its entry price being reached, or not at all, and never more than half way to its first target;
- then its own stop and targets close it, the channel's clear "close" in an answer to the signal, or the end of 7 days.
A reader that stops opens nothing and closes nothing: the trades keep their stops and targets, and the 7 days are counted here.

A signal as the reader writes it: _id "<channel>-<post>-<n>", desk, ch, post, url, text, t (posted), seen, side (1 / -1), sym
(the Delta product), coin (its name); e, ek, tp, sl as posted; s: "wait" (for its entry price), "open" (reached), "none" (not
taken, why), "end" (over by the reader's own count, why: target, stop, channel, time); from the moment it opened, in Delta's
own prices: open_t, px, stop, tps, lim (no entry past it), last, h (targets reached), end_t, exit, r and cost_r (its result on
paper, in R); shut: "channel" once the channel said close, also when the reader's own count had ended it before.
This file adds `plan`: the contracts of each part, fixed once.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
from dataclasses import asdict, replace

logger = logging.getLogger("telegram_delta")

CRYPTO, GOLD = "tg_crypto", "tg_gold"
MARKET = {CRYPTO: "CRYPTO", GOLD: "GOLD"}            # a desk's market: the second half of its channels' keys
SIZED_IN = {CRYPTO: "BTCUSD", GOLD: "XAUTUSD"}       # the product a lot is counted in (see lots_to_contracts)
TELEGRAM = "telegram"                                # a pick's source
ID = "TG|"                                           # a trade's id: "TG|<channel>-<post>-<n>|<part>"
SIGNALS, META = "tg_live_signals", "tg_live_meta"
LATE_S = 600                     # a signal not in this long after its entry price was reached is left
HOLD_S = 7 * 86400               # a signal's trades are closed this long after it opened
MAX_PARTS = 5                    # targets one signal is shared out over, at most
SPREAD_MAX = 0.01                # no entry while buyers and sellers are farther apart than this share of the price
READER_STALE_S = 120             # the page says so when the reader has been silent this long
COINS_KEEP_S = 3 * 86400         # a coin stays among the desk's products this long after its last trade (the account check)
SHOW_S = 30 * 86400              # signals the page reads back
CHANNEL = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,63}")
UNTESTED = "never tested on past years: what the channel writes, as it writes it"

NOTES = {
    CRYPTO: (
        "Real positions from the Telegram channels you add in the Telegram Signals module, Crypto tab. This desk trades the "
        "Premium Crypto Desk's Delta sub-account: both desks share its money.",
        "Which signals: only those posted after you added the channel and switched it ON, and only while this desk is LIVE. "
        "The coin must be on Delta, and the signal must name a stop loss or a target. The same signal posted again is not "
        "traded twice.",
        "Entry: at the market price when the signal's entry price is reached. In the first 2 minutes after the post also "
        "a little later, but never more than half way to the first target. A signal waits for its price for up to 2 days. "
        "When the price reaches the first target or the stop first, the signal is dropped.",
        "Size: 1 lot is about the money of one bitcoin contract (0.001 BTC), and at least one contract of the coin. The "
        "contracts are shared out over the signal's targets, each part its own trade; a single contract goes to the first "
        "target. 10x leverage, at most $2,500 a signal.",
        "Exit: each part has its own stop and target orders on Delta. A stop more than 7% away is pulled in to 7% (small coins: "
        "to 4% or 6%, before Delta would liquidate at 10x); a signal without a stop gets one 3% away. A channel that clearly "
        "answers its own signal with \"close\" closes it. Its other advice (\"move the stop to the entry\", \"close half\") is not "
        "followed. After 7 days the rest is closed.",
        "If the program that reads the channels stops, nothing new is opened and the open trades keep their stops and targets.",
    ),
    GOLD: (
        "Real positions from the Telegram channels you add in the Telegram Signals module, Gold tab. This desk trades "
        "XAUTUSD on the Premium Gold Desk's Delta sub-account: both desks share its money.",
        "Which signals: only those posted after you added the channel and switched it ON, and only while this desk is LIVE. "
        "The signal must name a stop loss or a target. Silver and MCX gold are not traded. The same signal posted again is "
        "not traded twice.",
        "Prices: the channels write spot gold (XAUUSD); Delta's XAUTUSD stands some dollars apart from it. The entry is judged "
        "on live spot gold, and the stop and the targets are moved by that difference. No entry while spot gold is closed.",
        "Entry: at the market price when the signal's entry price is reached. In the first 2 minutes after the post also "
        "a little later, but never more than half way to the first target. A signal waits for its price for up to 2 days. "
        "When the price reaches the first target or the stop first, the signal is dropped.",
        "Size: 1 lot is one XAUTUSD contract (0.001 XAUT). The lots are shared out over the signal's targets, each part its "
        "own trade; 1 lot goes to the first target. 10x leverage, at most $2,500 a signal.",
        "Exit: each part has its own stop, on Delta or watched by this server with every target, and one safety stop covers "
        "the account's gold position. A signal without a stop gets one 3% away. A channel that clearly answers its own signal "
        "with \"close\" closes it. Its other advice (\"move the stop to the entry\", \"close half\") is not followed. After 7 days "
        "the rest is closed.",
        "If the program that reads the channels stops, nothing new is opened and the open trades keep their stops and targets.",
    ),
}
# why the reader did not take a signal, or ended it, in the page's words
WHY = {"ran": "the first target was reached before its entry price", "stop_first": "the stop was reached before its entry price",
       "time": "its entry price was not reached within 2 days", "cancel": "the channel cancelled it",
       "gone": "the channel deleted the post", "bare": "it names no stop loss and no target",
       "noentry": "it names no entry price and does not say \"now\"", "old": "it reports on an earlier signal",
       "repeat": "the same signal was posted before", "coin": "this coin is not on Delta",
       "late": "the post was seen too late", "far": "its prices do not fit the market price",
       "market": "silver and MCX gold are not traded", "levels": "its prices do not fit each other"}
ENDED = {"target": "the last target", "stop": "the stop loss", "channel": "the channel said close",
         "time": "7 days were over"}


def _m():
    from app.services import premium_live
    return premium_live


def on(desk: str) -> bool:
    """Is this desk one of the two Telegram desks?"""
    return desk in MARKET


def is_tg(trade_id) -> bool:
    return str(trade_id).startswith(ID)


def signal_of(trade_id: str) -> str:
    """A trade's signal: "TG|goldchannel-15956-0|2" -> "goldchannel-15956-0"."""
    return str(trade_id)[len(ID):].rpartition("|")[0]


# ── the channels of a desk ────────────────────────────────────────────────────────────────────────────────────────


def channel_key(desk: str, key) -> tuple[str, str] | None:
    """"goldchannel|GOLD" as (channel, market), or None when it cannot be a channel of this desk."""
    ch, _, mkt = str(key or "").strip().partition("|")
    return (ch, mkt) if on(desk) and mkt == MARKET[desk] and CHANNEL.fullmatch(ch) else None


def stored_pick(desk: str, x):
    """One stored channel as its Pick, or None when it is not one of this desk (left out, never fatal)."""
    M = _m()
    if not isinstance(x, dict):
        return None
    try:
        p = M.Pick(**{f: x[f] for f in M._PICK_FIELDS if f in x})
    except TypeError:
        return None
    ok = channel_key(desk, f"{p.acct}|{p.mkt}") and p.product == SIZED_IN[desk] and p.src == TELEGRAM and p.added_at
    return p if ok else None


async def add(desk: str, key, contracts=None, pin=None, confirm=None, name=None) -> dict:
    """Add a channel to its desk from the Telegram Signals page: ON at `contracts` lots. Needs confirm=REAL MONEY (and the PIN
    when one is required). Its signals posted from now on are traded while the desk is live. Sends no order itself."""
    M = _m()
    db = M._db()
    if db is None:
        return {"ok": False, "why": "the desks' database is not configured on this server"}
    k2 = channel_key(desk, key)
    if k2 is None:
        return {"ok": False, "why": f"{str(key or '')[:80]!r} is not a channel for {M._book_name(desk)}"}
    ch, mkt = k2
    k, hi = f"{ch}|{mkt}", M._lots_max(SIZED_IN[desk])
    try:
        n = float(contracts) if contracts is not None and str(contracts).strip() else float(M.LOTS_DEFAULT)
    except (TypeError, ValueError):
        n = float("nan")
    if not (math.isfinite(n) and n == int(n) and 1 <= n <= hi):
        return {"ok": False, "why": f"the lots must be a whole number from 1 to {hi}"}
    if str(confirm or "").strip().upper() != M.CONFIRM:
        return {"ok": False, "why": f"adding a channel to a real-money desk needs the words {M.CONFIRM}"}
    await M._added_ready(db)
    async with M._LOCKS[desk]:                       # never inside the desk's pass: it sees its list whole
        with M._use(desk):
            title, name_ = M._d().title, M._book_name(desk)
            if (ch, mkt) in M._d().pick:
                return {"ok": False, "already": True, "why": f"{ch} is already on {name_}"}
            st = await M._state(db)
            why = await M._check_pin(db, st, pin)
            if why:
                return {"ok": False, "why": why}
            rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict) and f"{x.get('acct')}|{x.get('mkt')}" != k]
            if len(rows) >= M.PAGE_ADDED_MAX:
                return {"ok": False, "why": f"{name_} already holds {M.PAGE_ADDED_MAX} channels"}
            at, now = M._iso_now(), M._now()
            p = M.Pick(ch, mkt, SIZED_IN[desk], M._page_name(name) or ch, 0, 0.0, 0.0, 0, UNTESTED, at, TELEGRAM, None, at)
            log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(M.PICK_LOG_N - 1):] + [
                {"key": k, "at": now, "from": {"contracts": M._cfg(st, p)["contracts"], "on": False},
                 "to": {"contracts": int(n), "on": True}, "via": "added from the Telegram Signals module"}]
            rows = rows + [asdict(p)]
            await M._set_state(db, **{"added_picks": rows, "pick_log": log,
                                      f"pick_cfg.{k}": {"contracts": int(n), "on": True, "at": now, "on_at": now}})
            M._apply_added(desk, rows)
            logger.info("[%s] %s added at %d lots", desk, k, int(n))
    return {"ok": True, "desk": desk, "title": title, "key": k, "contracts": int(n), "on": True, "added_at": at}


async def remove(desk: str, key) -> dict:
    """Take a channel off its desk, only while none of its trades is open there. It only takes risk away: no words, no PIN."""
    M = _m()
    db = M._db()
    if db is None:
        return {"ok": False, "why": "the desks' database is not configured on this server"}
    k2 = channel_key(desk, key)
    if k2 is None:
        return {"ok": False, "why": f"{str(key or '')[:80]!r} is not a channel for {M._book_name(desk)}"}
    ch, mkt = k2
    k = f"{ch}|{mkt}"
    await M._added_ready(db)
    async with M._LOCKS[desk]:
        with M._use(desk):
            title, name_, p = M._d().title, M._book_name(desk), M._d().pick.get((ch, mkt))
            if p is None:
                return {"ok": False, "why": f"{ch} is not on {name_}"}
            if await M._tc(db).find_one({"acct": ch, "mkt": mkt, "status": {"$in": list(M.OPEN_STATUSES)}}) is not None:
                return {"ok": False, "open": True, "why": f"{ch} has a trade open on {name_}: switch it OFF, and remove it once "
                                                          "that trade has closed"}
            st = await M._state(db)
            cur = M._cfg(st, p)
            rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict) and f"{x.get('acct')}|{x.get('mkt')}" != k]
            log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(M.PICK_LOG_N - 1):] + [
                {"key": k, "at": M._now(), "from": {"contracts": cur["contracts"], "on": cur["on"]},
                 "to": {"contracts": cur["contracts"], "on": False}, "via": "removed in the Telegram Signals module"}]
            await M._set_state(db, added_picks=rows, pick_log=log)
            M._apply_added(desk, rows)
            waits = M._WAITING.get(desk) or {}
            for tid in [i for i in waits if str(i).startswith(f"{ID}{ch}-")]:
                waits.pop(tid, None)
            logger.info("[%s] %s removed", desk, k)
    return {"ok": True, "desk": desk, "title": title, "key": k, "removed": True}


async def page() -> dict:
    """What the Telegram Signals page reads: each Telegram desk's switch and the channels it lists. Read only."""
    M = _m()
    db = M._db()
    if db is None:
        return {"ok": False, "why": "the desks' database is not configured on this server", "desks": {}}
    await M._added_ready(db)
    desks = {}
    for k in MARKET:
        with M._use(k):
            st = await M._state(db)
            desks[k] = {"title": M._d().title, "account": M._d().account, "market": MARKET[k], "mode": st.get("mode"),
                        "switched_off": st.get("switched_off"), "lots_max": M._lots_max(SIZED_IN[k]),
                        "picks": {M._pkey(p): {**{x: c[x] for x in ("contracts", "on")}, "added_at": p.added_at}
                                  for p in M._d().picks for c in (M._cfg(st, p),)}}
    return {"ok": True, "desks": desks, "lots_default": M.LOTS_DEFAULT, "pin_required": M.REQUIRE_PIN, "confirm": M.CONFIRM,
            "reader": await _pulse(db)}


# ── a signal as trades of the desk ────────────────────────────────────────────────────────────────────────────────


def lots_to_contracts(desk: str, lots: int, px: float, cv: float, btc_usd: float | None) -> int:
    """The contracts `lots` buy. Gold: a lot is a contract. Crypto: a lot is the money of one bitcoin contract (`btc_usd`), so a
    lot is about the same money on every coin, and at least one contract."""
    if desk == GOLD:
        return int(lots)
    return max(1, round(lots * float(btc_usd) / (px * cv)))


def share_out(total: int, targets: int) -> list[int]:
    """The contracts of each part: one part a target from the first, as even as they go, the earlier ones first."""
    k = max(1, min(int(targets), MAX_PARTS, int(total)))
    return [total // k + (1 if i < total % k else 0) for i in range(k)]


def stop_share(maintenance_pct: float, leverage: int, most: float) -> float:
    """How far from the price a stop may be, as a share of it: `most`, or nearer on a coin whose maintenance margin is so
    high that Delta would liquidate the position before the stop."""
    return min(most, 0.8 * (1.0 / leverage - float(maintenance_pct) / 100.0))


def _allowed(M, st: dict, d: dict, since: float):
    """The signal's channel (its Pick) when the signal may be traded, else None: the channel is on the desk and ON, the signal
    was posted after it was added and last switched on, and its entry was reached after the desk went live."""
    p = M._d().pick.get((d.get("ch"), MARKET[M._d().key]))
    if p is None or not M._cfg(st, p)["on"]:
        return None
    c = (st.get("pick_cfg") or {}).get(M._pkey(p)) or {}
    start = max(float(c.get("on_at") or 0), M._iso_ts(p.added_at) or 0.0)
    return p if float(d.get("t") or 0) >= start and float(d.get("open_t") or 0) >= since else None


async def prepare(db, st: dict, open_rows: list) -> None:
    """The crypto desk's products are the coins it has to do with now: bitcoin (its lots are counted in it), its open and
    latest trades' coins, and the coins of the signals that just opened. A coin Delta gives no data for is left out (its
    signals wait); one already known keeps what was last read, so a failed read never stops the pass."""
    M = _m()
    d = M._d()
    if d.key != CRYPTO:
        return
    now = M._now()
    held = {t["product"] for t in open_rows}
    async for t in M._tc(db).find({"mode": "live", "status": "closed", "closed_at": {"$gte": now - COINS_KEEP_S}}, {"product": 1}):
        held.add(t["product"])
    try:
        new = {x["sym"] async for x in getattr(db, SIGNALS).find(
            {"desk": d.key, "s": "open", "open_t": {"$gte": now - LATE_S - 300}}, {"sym": 1}) if x.get("sym")}
    except Exception:  # noqa: BLE001 - papers() meets the same and says so; the open trades are managed all the same
        new = set(d.coins)
    specs = st.setdefault("products", {})
    for sym in sorted(held | new | {SIZED_IN[CRYPTO]}):
        c = specs.get(sym)
        if c and now - float(c.get("at") or 0) < 5.5 * 3600:          # before premium_live reads it again itself (6 h)
            continue
        try:
            specs[sym] = {**asdict(await M.D.product(sym)), "at": now, "leverage": (c or {}).get("leverage")}
        except M.DeltaError as exc:
            if c:
                c["at"] = now - 5 * 3600                              # the old one for now; asked again in half an hour
            logger.warning("[%s] %s: no contract data from Delta (%s)", d.key, sym, exc)
    coins = tuple(sorted(s for s in held | new if specs.get(s)))
    if coins != d.coins:
        M.DESKS[d.key] = replace(d, coins=coins)


async def _plan(M, db, st: dict, pick, d: dict, product) -> dict | None:
    """The contracts of each of the signal's parts, worked out once and kept on the signal. None: no price for a lot yet."""
    desk, px, side = M._d().key, float(d["px"]), int(d["side"])
    tps, lots = d.get("tps") or [], M._cfg(st, pick)["contracts"]
    one = px * product.contract_value
    if M._sizing(st) == "risk":                       # sized to the desk's dollar risk: the whole signal loses that at its stop
        most = stop_share(product.maintenance_pct, M.LEVERAGE, M.MAX_STOP_FRAC)
        far = side * (px - float(d["stop"])) / px if d.get("stop") else M.GUARD_STOP_FRAC
        total = math.floor(M._risk(st) / (one * min(far, most))) if far > 0 else 0
    else:
        btc = None
        if desk == CRYPTO:
            b = await _price(M, SIZED_IN[CRYPTO])
            spec = (st.get("products") or {}).get(SIZED_IN[CRYPTO]) or {}
            if not b or not spec.get("contract_value"):
                return None
            btc = b * float(spec["contract_value"])
        total = lots_to_contracts(desk, lots, px, product.contract_value, btc)
    total = min(total, math.floor(M.MAX_NOTIONAL_USD / one))
    plan = {"parts": share_out(total, len(tps)) if total >= 1 else [0], "total": total, "lots": lots, "at": M._now()}
    got = await getattr(db, SIGNALS).update_one({"_id": d["_id"], "plan": {"$exists": False}}, {"$set": {"plan": plan}})
    if not got.modified_count:                         # planned by a pass before this one: that plan stands
        plan = ((await getattr(db, SIGNALS).find_one({"_id": d["_id"]}, {"plan": 1})) or {}).get("plan") or plan
    return plan


async def _price(M, sym: str) -> float | None:
    """A product's price, at most a minute old."""
    hit = M._QUOTES.get(sym)
    if hit is None or M._now() - hit[1] > 60:
        try:
            hit = M._QUOTES[sym] = (float((await M.D.ticker(sym))["mark"]), M._now())
        except M.DeltaError:
            pass
    return hit[0] if hit and M._now() - hit[1] < 900 else None


def _over(d: dict, now: float) -> str | None:
    """What closes a signal's real trades: the channel's own word, or the end of its 7 days (by this clock: also when the reader
    is silent). The reader's own count of the stop and the targets does not."""
    if d.get("shut") or d.get("s") == "end" and d.get("why") == "channel":
        return "channel"
    return "time" if d.get("s") == "end" and d.get("why") == "time" or now - float(d["open_t"]) >= HOLD_S else None


def _part(d: dict, k: int, n: int, of: int, tp, open_: bool, over: str | None) -> dict:
    """Part `k` of a signal in the shape of a paper trade: what premium_live's _enter and managers read."""
    why = over or (d.get("why") if d.get("s") == "end" else None)
    return {"_id": f"{ID}{d['_id']}|{k}", "src": TELEGRAM, "acct": d["ch"], "mkt": MARKET[d["desk"]], "product": d["sym"],
            "side": int(d["side"]), "entry": float(d["px"]), "stop": float(d.get("stop") or 0.0),
            "target": float(tp) if tp else None, "entry_t": float(d["open_t"]), "open": open_, "exit": d.get("exit"),
            "reason": why, "exit_why": ENDED.get(why), "contracts": int(n), "limit": d.get("lim"),
            "setup": f"target {k} of {of}" if tp else "no target",
            "signal": {"id": d["_id"], "part": k, "of": of, "coin": d.get("coin"), "url": d.get("url"), "posted": d.get("t")}}


async def papers(db, st: dict, products: dict, since: float, held: list[str]) -> dict[str, dict]:
    """The desk's signals as the paper trades of a pass: every part of the signals it may still enter, and the parts its open
    real trades point at (`held`). Those are open until the source itself ends them - the channel's "close", or 7 days:
    their stop and targets are real orders, so the reader's own count of them decides nothing."""
    M = _m()
    me, now = M._d().key, M._now()
    mine = {i for i in held if is_tg(i)}
    out: dict[str, dict] = {}
    for i in mine:                                    # a signal that cannot be found closes nothing
        out[i] = {"_id": i, "src": TELEGRAM, "acct": None, "mkt": MARKET[me], "open": True, "entry_t": 0.0}
    q = {"$or": [{"desk": me, "open_t": {"$gte": max(since, now - LATE_S - 300)}},
                 {"_id": {"$in": sorted({signal_of(i) for i in mine})}}]}
    async for d in getattr(db, SIGNALS).find(q):
        if not d.get("open_t") or d.get("desk") != me or not d.get("sym"):
            continue
        pick, plan = _allowed(M, st, d, since), d.get("plan")
        if pick is not None and plan is None and d["sym"] in products:
            plan = await _plan(M, db, st, pick, d, products[d["sym"]])
        if plan is None:
            continue
        tps, over = d.get("tps") or [None], _over(d, now)
        for k, n in enumerate(plan["parts"], 1):
            x = _part(d, k, n, len(plan["parts"]), tps[k - 1] if k <= len(tps) else None, d.get("s") == "open" and not over, over)
            if x["_id"] in mine:
                out[x["_id"]] = {**x, "open": not over}
            elif pick is not None:
                out[x["_id"]] = x
    return out


async def age(db) -> float:
    """Seconds since the reader's last pulse."""
    m = await getattr(db, META).find_one({"_id": "reader"}, {"at": 1})
    try:
        return _m()._now() - float((m or {})["at"])
    except (KeyError, TypeError, ValueError):
        return float("inf")


_GO: dict = {"n": None}


async def look() -> list[str]:
    """One look: has the reader opened a signal since the last one? Then the live Telegram desks' passes run at once instead
    of at the next round of the loop, through Main Control's gate. Returns the desks that ran."""
    M = _m()
    db = M._db()
    if db is None or not M._ADDED_LOADED["done"]:
        return []
    n = ((await getattr(db, META).find_one({"_id": "go"}, {"n": 1})) or {}).get("n")
    if n is None or n == _GO["n"]:
        return []
    _GO["n"], ran = n, []
    from app.services import desk_switches
    for k in MARKET:
        if M.DESKS[k].picks:
            await desk_switches.gated(M.MODULE, M.cycle, k)
            ran.append(k)
    return ran


async def watch() -> None:
    """Started beside premium_live's loop: a look every second."""
    await asyncio.sleep(30)
    warned = 0.0
    while True:
        try:
            await look()
        except Exception:  # noqa: BLE001 - the loop's own pass still takes the signal within 20 s
            M = _m()
            if M._now() - warned > 300:
                logger.warning("[telegram] the quick look failed", exc_info=True)
                warned = M._now()
        await asyncio.sleep(1.0)


# ── what the page reads ───────────────────────────────────────────────────────────────────────────────────────────


async def _pulse(db) -> dict:
    """The reader's pulse for the page: how old, its last error, and when each channel was last read."""
    m = await getattr(db, META).find_one({"_id": "reader"}) or {}
    a = _m()._now() - float(m["at"]) if m.get("at") else None
    return {"age_s": None if a is None else round(a, 1), "ok": a is not None and a < READER_STALE_S, "error": m.get("error"),
            "gold": m.get("gold"), "channels": m.get("channels") or {}}


async def view(db) -> dict:
    """The Telegram part of a desk's status: the reader, and the signals waiting for their price now."""
    k = _m()._d().key
    return {"market": MARKET[k], "reader": await _pulse(db),
            "waiting": await getattr(db, SIGNALS).count_documents({"desk": k, "s": "wait"})}


async def rows(db) -> list[dict]:
    """The desk's signals for the page, one row each, in the shape of its paper trades: the result on paper (`r_net`, in R) is
    the reader's, equal parts at each target. A signal waiting for its price, or never taken, has no result."""
    M = _m()
    me = M._d()
    chs = sorted({p.acct for p in me.picks})
    out = []
    if not chs:
        return out
    async for d in getattr(db, SIGNALS).find({"desk": me.key, "ch": {"$in": chs}, "t": {"$gte": M._now() - SHOW_S}}):
        s, tps = d.get("s"), d.get("tps") or d.get("tp") or []
        px, stop = d.get("px"), d.get("stop") if d.get("px") else d.get("sl")
        out.append({"_id": ID + d["_id"], "src": TELEGRAM, "acct": d["ch"], "mkt": MARKET[me.key], "side": int(d["side"]),
                    "entry_t": float(d.get("open_t") or d["t"]), "entry": px or (d.get("e") or [None])[0], "stop": stop,
                    "target": tps[0] if tps else None, "open": s == "open", "exit": d.get("exit"), "exit_t": d.get("end_t"),
                    "reason": ENDED.get(d.get("why")) if s == "end" else WHY.get(d.get("why"), d.get("why")),
                    "last": d.get("last"), "unit": abs(px - stop) if px and stop else None, "cost_r": d.get("cost_r"),
                    "r_net": d.get("r") if s == "end" else None, "state": s,
                    "tg": {"product": d.get("sym"), "coin": d.get("coin"), "url": d.get("url"), "posted": d.get("t"),
                           "text": d.get("text"), "entry": d.get("e"), "entry_kind": d.get("ek"), "targets": tps}})
    return out


async def real(db, ids: list[str]) -> dict[str, dict]:
    """What the desk did with these signals (row ids "TG|<signal>"): its trades of each, as one."""
    M = _m()
    want = {i: [f"{i}|{k}" for k in range(1, MAX_PARTS + 1)] for i in ids}
    by: dict[str, list] = {}
    async for t in M._tc(db).find({"_id": {"$in": [x for v in want.values() for x in v]}}, M._REAL_FIELDS):
        by.setdefault(t["_id"].rpartition("|")[0], []).append(t)
    out = {}
    for i, ts in by.items():
        ts.sort(key=lambda t: t["_id"])
        took = [t for t in ts if t.get("status") in M._HELD]
        held = [t for t in took if t["status"] != "closed"]
        first = (held or took or ts)[0]
        why = (first.get("close_reason") if first["status"] in ("closed", "closing") else first.get("reason"))
        out[i] = {"status": first["status"], "why": why, "mode": first.get("mode"), "parts": len(took), "parts_open": len(held),
                  "contracts": sum(int(t.get("contracts") or 0) for t in took) or None,
                  "pnl_usd": round(sum(float(t.get("pnl_usd") or 0.0) for t in took if t["status"] == "closed"), 4) if took else None,
                  "unrealised_usd": round(sum(float(t.get("unrealised_usd") or 0.0) for t in held), 4) if held else None}
    return out


def decision(t: dict, done: dict, st: dict, waits: dict, now: float) -> dict:
    """What the desk did with a signal, for the page's list (`done`: real() of it)."""
    d = done.get(t["_id"])
    if d is not None:
        return d
    if t["state"] == "wait":
        return {"status": "waiting", "why": "waits for its entry price"}
    if t["state"] == "none":
        return {"status": "missed", "why": t.get("reason") or "not taken"}
    if st.get("mode") not in ("live", "shadow"):
        return {"status": "off", "why": "this desk is off"}
    w = next((v for i, v in waits.items() if str(i).startswith(t["_id"] + "|")), None)
    if w is not None:
        return {"status": "waiting", "why": w["why"]}
    if t["entry_t"] < float(st.get("since") or 0):
        return {"status": "before", "why": "before this desk was switched on"}
    if t["state"] == "open" and now - t["entry_t"] < LATE_S:
        return {"status": "pending", "why": "being copied"}
    return {"status": "missed", "why": "not taken: the channel was off, or it could not go in in time"}


def now_note(n: int) -> list[str]:
    """The desk's second note: how many channels it lists."""
    if not n:
        return ["No channel is on this desk now. Add one in the Telegram Signals module."]
    return [f"On this desk now: {n} channel{'' if n == 1 else 's'}. Nothing here says that a channel makes money: see its "
            "signals' own results first."]
