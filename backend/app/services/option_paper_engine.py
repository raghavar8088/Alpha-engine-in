"""Indian Market Option Live Trading > Paper Trades - PAPER MONEY ONLY.

Built 16 Dec 2026 at the owner's request: "in this module, create sub module paper trades ... we will do trading with 1
lot paper money for each account, let say 50k for each account, but lot is only 1 per trade, all the strategies will be
trades ... let it trades from tomorrow with paper money, this configuration should not impact the main live trading".

OPTION BUYING ONLY (the owner, the same evening: "in this strategies list i want only option buying strategies"). Every
strategy of the live desk (option_live_engine.PICKS) that BUYS options has its own Rs 50,000 paper account here and is
always on: no switch, no lots, 1 lot a trade, every trade. AT2-03, which sold a straddle, was taken off both desks the
same evening; a strategy of a selling market gets no account, and a signal that would open by selling is refused whatever
its strategy. A buying strategy added to the live desk later gets its account here by itself.

THE SAME RULES AS THE LIVE DESK, read from its module and never changed there:
  * which paper entries are copied: entered today and still open, within COPY_WINDOW_S, inside half the stop distance
    (waiting while the price has run further), not beyond the stop or at the target, none from 15:00 (copy_check);
  * the contract: an index book buys the at-the-money call (long) or put (short) of the nearest expiry, the next one on
    an expiry day; a scalping book buys the very option its desk bought;
  * the exits: Nifty (or the option) at the paper trade's stop or target on Angel's live prices, the paper trade
    closing, and the 15:12 square-off; a scalping book only when its desk sells, or at the square-off (_exit_reason).

THE PRICE OF THE SIGNAL'S OWN MINUTE since 4 Jan 2027 (the owner, 1 Jan: no delay may change a paper trade's profit or loss).
An index strategy's trade reaches the Premium desk's records 3 to 12 minutes after its signal; it is held here in the option, at
the price and at the time the desk stored for the signal's minute, and ends at the desk's own exit: option_paper_desk.py.

PAPER FILLS of the other trades on Angel's live quotes: bought at the best offer, sold to close at the best bid (the last price when that
side is empty), Angel's option charges on every close. A buy needs its premium in the account (Rs 50,000 + closed P&L -
the premium of its open trades); when the account cannot pay, the entry is skipped and says so.

SEPARATE FROM THE LIVE DESK. Its own collections (option_paper_positions, option_paper_state) and its own claims, so it
can neither use up nor block a live copy; its own loop, started by its own guarded hook in main.py; no order call is
made or imported here - only Angel's quotes, one or two batched calls every TICK_S seconds in the session. Of the live
desk it reads the strategy list, the pure rules above and the contract lookup (a shared cache of contract records);
it writes nothing of the live desk's. An error here is logged and the next pass starts again.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from app.core.db import db
from app.services import option_paper_desk as DESK      # an index trade at the price of its signal's minute
from app.services import option_live_engine as LE      # read only: its strategies, its rules, its quote and contract calls

logger = logging.getLogger("option_paper")

ENABLED = os.getenv("OPTION_PAPER_ENABLED", "1").strip().lower() not in ("0", "false", "off", "no")
TICK_S = float(os.getenv("OPTION_PAPER_TICK_S", "15"))
START_DELAY_S = 90.0                   # after the live desk's own start (60 s)
START_CASH = 50_000.0                  # the owner: "let say 50k for each account"
LOTS = 1                               # the owner: "lot is only 1, per trade"
SELLING_MARKETS = {"NIFTY_OPTS"}       # sold straddles: this desk only buys options (the owner, 16 Dec 2026)
PICKS = tuple(p for p in LE.PICKS if p.mkt not in SELLING_MARKETS)
PICKS_BY_BOOK = {p.book: p for p in PICKS}
NO_QUOTE_CLOSE_HHMM = "15:20"          # an exit still without a price by then is booked at the last price seen

positions_coll = db["option_paper_positions"]      # _id "op|<paper id>"
state_coll = db["option_paper_state"]              # _id "paper|<paper id>": what was decided about each paper trade

_last: dict = {"at": None, "notes": []}
_decided: set[str] = set()             # paper ids already taken or refused this process; the database is the record


def _iso(x) -> str | None:
    return LE._iso(x)


def _day(x) -> str:
    """The IST day of a stored time."""
    x = LE._aware(x)
    return x.astimezone(LE.IST).date().isoformat() if isinstance(x, datetime) else ""


# ── paper fills ───────────────────────────────────────────────────────────────────────────────────────────────────


def fill_price(side: str, q: dict | None) -> float | None:
    """A buy at the best offer, a sale at the best bid, the last price when that side is empty; None without a price."""
    q = q or {}
    want = q.get("ask") if side == "BUY" else q.get("bid")
    px = float(want or 0.0) or float(q.get("ltp") or 0.0)
    return round(px, 2) if px > 0 else None


def unrealised(p: dict, q: dict | None) -> float | None:
    """Open P&L at what selling the option now would fetch, before charges."""
    px = fill_price("SELL", q)
    return None if px is None else round((px - float(p["entry_price"])) * int(p["qty"]), 2)


# ── the paper accounts ────────────────────────────────────────────────────────────────────────────────────────────


async def account_cash(book: str) -> float:
    """Rs 50,000 + the account's closed P&L - the premium of its open trades."""
    cash = START_CASH
    async for p in positions_coll.find({"book": book}, {"status": 1, "entry_price": 1, "qty": 1, "realized_pnl": 1}):
        if p.get("status") == "CLOSED":
            cash += float(p.get("realized_pnl") or 0.0)
        elif p.get("status") != DESK.REMOVED:
            cash -= float(p.get("entry_price") or 0.0) * int(p.get("qty") or 0)
    return round(cash, 2)


async def _decide(t: dict, pick, decision: str, **extra) -> None:
    _decided.add(t["id"])
    try:
        await state_coll.insert_one({
            "_id": f"paper|{t['id']}", "at": LE._now(), "book": pick.book, "acct": pick.acct, "mkt": pick.mkt,
            "strategy_name": pick.name, "decision": decision, "side": t.get("side"), "paper_sym": t.get("sym"),
            "paper_entry": t.get("entry"), "paper_entry_t": t.get("entry_t"), **extra})
    except DuplicateKeyError:
        pass                                              # already decided (a restart between the two writes)


async def _seen_before(paper_id: str) -> bool:
    if paper_id in _decided:
        return True
    if (await state_coll.find_one({"_id": f"paper|{paper_id}"}, {"_id": 1})
            or await positions_coll.find_one({"_id": f"op|{paper_id}"}, {"_id": 1})):
        _decided.add(paper_id)
        return True
    return False


# ── one pass ──────────────────────────────────────────────────────────────────────────────────────────────────────


async def _open_positions() -> list[dict]:
    return [p async for p in positions_coll.find({"status": "OPEN"})]


def _desk_priced(p: dict) -> bool:
    pick = PICKS_BY_BOOK.get(p.get("book"))
    return pick is not None and DESK.covers(pick, p.get("opened_on") or "")


async def _close(p: dict, px: float, reason: str, q: dict | None = None, estimated: bool = False) -> None:
    now = LE._now()
    fin = LE._charges(p["leg"], float(p["entry_price"]), float(px), int(p["qty"]))
    await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {
        "status": "CLOSED", "exit_price": round(float(px), 2), "exit_reason": reason, "exit_estimated": bool(estimated),
        "exit_quote": {k: (q or {}).get(k) for k in ("ltp", "bid", "ask")} if q else None,
        "closed_at": now, "closed_on": LE._ist().date().isoformat(), "updated_at": now, "unrealized_pnl": 0.0,
        "provisional": _desk_priced(p),                   # until the desk has written its own exit (option_paper_desk.py)
        "gross_pnl": fin["gross_pnl"], "fees": fin["fees"], "realized_pnl": fin["realized_pnl"]}})
    logger.info("[option_paper] %s closed %s at %.2f (%s): net %.2f", p["acct"], p["contract"]["tradingsymbol"],
                float(px), reason, fin["realized_pnl"])


async def _close_stale(today: str) -> int:
    """Positions still open from an EARLIER day (the desk was not running at the 15:12 square-off): closed at the last
    price seen, marked as estimated."""
    n = 0
    for p in await _open_positions():
        if (p.get("opened_on") or today) < today:
            await _close(p, float(p.get("ltp") or p["entry_price"]), "missed_square_off", estimated=True)
            n += 1
    return n


async def _candidates(now_ist: datetime) -> list[dict]:
    """The paper entries a pass may take: every strategy's, not yet decided here. Contract books know their contract."""
    hhmm = now_ist.strftime("%H:%M")
    if not LE.SESSION[0] <= hhmm < LE.ENTRY_CUTOFF_HHMM:
        return []
    since = int((LE._now() - timedelta(seconds=LE.COPY_WINDOW_S + 4 * TICK_S)).timestamp())
    papers = await LE._paper_entries(set(PICKS_BY_BOOK), since)
    out = []
    for t in papers:
        if await _seen_before(t["id"]):
            continue
        pick = PICKS_BY_BOOK.get(f"{t['acct']}|{t['mkt']}")
        if pick is None:
            continue
        if DESK.covers(pick, now_ist.date().isoformat()) and DESK.waiting(t["id"], LE._now().timestamp()):
            continue                                                  # the desk is about to write its option price
        i = {"t": t, "pick": pick, "contract": None, "why": None}
        if pick.kind == "contract":                                   # an index book's short is not a sale: it buys the put
            parsed = LE.parse_paper_symbol(t["sym"])
            if t["side"] <= 0:
                i["why"] = "it opens by SELLING an option; this desk only buys options"
            elif parsed is None:
                i["why"] = f"cannot read the paper contract '{t['sym']}'"
            else:
                i["contract"], i["why"] = await LE.find_contract(*parsed)
        out.append(i)
    return out


async def _enter(todo: list[dict], quotes: dict, today: str) -> list[str]:
    notes: list[str] = []
    # index books: the at-the-money call or put at the live index price
    for i in todo:
        if i["why"] or i["pick"].kind != "index":
            continue
        spot = LE._index_ltp(quotes, i["pick"].underlying)
        i["level"] = spot
        if not spot:
            continue                                                     # no live index price yet: the next pass
        why, _final = LE.copy_check(i["t"], spot, LE._now())
        if why:
            i["why_check"] = (why, _final)
            continue
        exp = await LE.pick_expiry(i["pick"].underlying, today)
        if not exp:
            i["why"] = f"no {i['pick'].underlying} option expiry on file"
            continue
        step = LE.UNDERLYINGS[i["pick"].underlying]["step"]
        i["contract"], i["why"] = await LE.find_contract(
            i["pick"].underlying, exp, LE.atm_strike(spot, step), "CE" if i["t"]["side"] > 0 else "PE")
    need = [i["contract"]["token"] for i in todo if i["contract"] and not i["why"] and i["contract"]["token"] not in quotes]
    if need:
        quotes.update(await LE._quotes(need))
    for i in todo:
        t, pick, c = i["t"], i["pick"], i["contract"]
        label = f"{pick.acct} {'long' if t['side'] > 0 else 'short'} {t['sym']}"
        if i["why"]:
            await _decide(t, pick, i["why"])
            notes.append(f"{label}: {i['why']}.")
            continue
        q = quotes.get((c or {}).get("token") or "") or {}
        level = i.get("level") if pick.kind == "index" else (float(q.get("ltp") or 0.0) or None)
        why, final = i.get("why_check") or LE.copy_check(t, level, LE._now())
        if why and not final:
            notes.append(f"Waiting: {label}: {why}.")
            continue
        if why:
            await _decide(t, pick, why)
            notes.append(f"Skipped: {label}: {why}.")
            continue
        if not c:
            continue
        px = fill_price("BUY", q)
        if px is None:
            notes.append(f"Waiting: {label}: no live price for {c['tradingsymbol']}.")
            continue
        qty = int(c["lot_size"]) * LOTS
        cash = await account_cash(pick.book)
        if px * qty > cash:
            why = f"needs Rs {px * qty:,.0f} of premium; the paper account has Rs {cash:,.0f}"
            await _decide(t, pick, why)
            notes.append(f"Skipped: {label}: {why}.")
            continue
        now = LE._now()
        doc = {
            "_id": f"op|{t['id']}", "book": pick.book, "acct": pick.acct, "mkt": pick.mkt, "strategy_name": pick.name,
            "paper_id": t["id"], "paper": t, "basis": "index" if pick.kind == "index" else "option",
            "underlying": pick.underlying, "contract": c, "leg": "BUY", "lots": LOTS, "qty": qty,
            "entry_price": px, "entry_quote": {k: q.get(k) for k in ("ltp", "bid", "ask")}, "index_at_entry": i.get("level"),
            "premium": round(px * qty, 2), "ltp": float(q.get("ltp") or px), "unrealized_pnl": 0.0, "status": "OPEN",
            "opened_at": now, "opened_on": today, "updated_at": now, "closed_at": None, "closed_on": None,
            "exit_price": None, "exit_reason": None, "gross_pnl": None, "fees": None, "realized_pnl": None,
        }
        try:
            await positions_coll.insert_one(doc)
        except DuplicateKeyError:                                        # taken already (a restart between the writes)
            await _decide(t, pick, "taken")
            continue
        await _decide(t, pick, "taken", tradingsymbol=c["tradingsymbol"], price=px)
        notes.append(f"Paper buy {qty} {c['tradingsymbol']} at {px:g} ({label}).")
        logger.info("[option_paper] %s bought %d %s at %.2f", pick.acct, qty, c["tradingsymbol"], px)
    return notes


async def _manage(opn: list[dict], quotes: dict, now_ist: datetime) -> int:
    if not opn:
        return 0
    try:
        closed, seen = await LE._paper_status([p["paper_id"] for p in opn])
    except Exception as exc:  # noqa: BLE001 - without the paper desks, a missing trade is never taken as gone
        logger.warning("[option_paper] paper desks unreadable for exits: %s", exc)
        closed, seen = {}, None
    n = 0
    for p in opn:
        reason, save = LE._exit_reason(p, quotes, closed, seen, now_ist)
        if save:
            await positions_coll.update_one({"_id": p["_id"]}, {"$set": save})
        if not reason:
            continue
        q = quotes.get(p["contract"]["token"]) or {}
        px = fill_price("SELL", q)
        if px is None:
            if now_ist.strftime("%H:%M") < NO_QUOTE_CLOSE_HHMM:
                continue                                                 # no price this pass: the next one
            await _close(p, float(p.get("ltp") or p["entry_price"]), reason, estimated=True)
        else:
            await _close(p, px, reason, q)
        n += 1
    return n


async def _mark(opn: list[dict], quotes: dict) -> None:
    now = LE._now()
    for p in opn:
        q = quotes.get(p["contract"]["token"]) or {}
        u = unrealised(p, q)
        if u is None:
            continue
        late = None
        if p.get("desk") and p.get("own") is None and (late := fill_price("BUY", q)) is not None:
            late = {"own": {"entry_price": late, "opened_at": now}}       # what buying only now would have cost
        await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {
            "ltp": float(q.get("ltp") or p.get("ltp") or 0.0), "unrealized_pnl": u,
            "index_ltp": LE._index_ltp(quotes, p["underlying"]), "updated_at": now, **(late or {})}})


async def tick() -> dict:
    """One pass: stale positions, open positions marked and exited, then new entries. One or two batched quote calls."""
    now_ist = LE._ist()
    today = now_ist.date().isoformat()
    out: dict = {"stale": await _close_stale(today)}
    notes: list[str] = []
    try:
        notes += await DESK.sync(sys.modules[__name__], now_ist)
    except Exception as exc:  # noqa: BLE001 - what is open is still marked and exited below, on live prices
        logger.warning("[option_paper] the desk's prices could not be read: %s", str(exc)[:160])
    opn = await _open_positions()
    try:
        todo = await _candidates(now_ist)
    except Exception as exc:  # noqa: BLE001 - no new entry this pass; open positions are still marked and exited below
        logger.warning("[option_paper] paper desks unreadable for entries: %s", str(exc)[:160])
        todo = []
        notes.append(f"The paper desks could not be read this pass: {str(exc)[:120]}.")
    tokens = {p["contract"]["token"] for p in opn} | {i["contract"]["token"] for i in todo if i["contract"]}
    unders = {p["underlying"] for p in opn if p.get("basis") == "index"} | {i["pick"].underlying for i in todo
                                                                           if i["pick"].kind == "index"}
    quotes: dict = {}
    if tokens or unders:
        try:
            quotes = dict(await LE._quotes(tokens, unders))
        except Exception as exc:  # noqa: BLE001 - exits that need no price wait one pass; entries too
            logger.warning("[option_paper] quotes unavailable: %s", str(exc)[:160])
    await _mark(opn, quotes)
    out["closed"] = await _manage(opn, quotes, now_ist)
    if todo:
        try:
            notes += await _enter(todo, quotes, today)
        except Exception as exc:  # noqa: BLE001 - the entries not taken yet are tried again next pass
            logger.warning("[option_paper] entries stopped this pass: %s", str(exc)[:160])
            notes.append(f"Entries stopped this pass: {str(exc)[:120]}; tried again next pass.")
    _last.update(at=LE._now(), notes=notes[-12:])
    out["notes"] = notes
    return out


async def loop() -> None:
    """Every TICK_S seconds in the session of a trading day. Started by its own hook in main.py."""
    from app.services import market_calendar
    await asyncio.sleep(START_DELAY_S)
    logger.info("[option_paper] loop started: %d paper accounts of Rs %.0f, ticks every %.0f s", len(PICKS), START_CASH, TICK_S)
    wide = None
    while True:
        try:
            if DESK.ENABLED and (wide is None or LE._mono() - wide >= DESK.WIDE_S):     # day and night: the desk works its day out
                wide = LE._mono()                                                       # again after the close
                try:
                    await DESK.sync(sys.modules[__name__], LE._ist(), wide=True)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("[option_paper] the desk's last days could not be read: %s", str(exc)[:160])
            now = LE._ist()
            if market_calendar.is_trading_day(now) and LE.SESSION[0] <= now.strftime("%H:%M") <= LE.SESSION[1]:
                await tick()
        except Exception:  # noqa: BLE001 - the loop survives any one bad pass
            logger.exception("[option_paper] pass failed")
        await asyncio.sleep(TICK_S)


async def ensure_indexes() -> None:
    try:
        await positions_coll.create_index([("status", 1)])
        await positions_coll.create_index([("book", 1), ("status", 1)])
        await state_coll.create_index([("at", -1)])
    except Exception:  # noqa: BLE001 - a startup hook never raises
        logger.exception("[option_paper] could not create indexes")


# ── the page ──────────────────────────────────────────────────────────────────────────────────────────────────────


def _row(p: dict) -> dict:
    c = p.get("contract") or {}
    return {
        "id": p["_id"], "book": p.get("book"), "acct": p.get("acct"), "mkt": p.get("mkt"),
        "strategy_name": p.get("strategy_name"), "status": p.get("status"), "leg": p.get("leg"),
        "tradingsymbol": c.get("tradingsymbol"), "underlying": p.get("underlying"), "expiry": c.get("expiry"),
        "strike": c.get("strike"), "option_type": c.get("option_type"), "lots": p.get("lots"), "qty": p.get("qty"),
        "entry_price": p.get("entry_price"), "exit_price": p.get("exit_price"), "ltp": p.get("ltp"),
        "index_ltp": p.get("index_ltp"), "premium": p.get("premium"), "unrealized_pnl": p.get("unrealized_pnl"),
        "gross_pnl": p.get("gross_pnl"), "fees": p.get("fees"), "realized_pnl": p.get("realized_pnl"),
        "exit_reason": p.get("exit_reason"), "exit_estimated": p.get("exit_estimated"), "paper": p.get("paper"),
        "opened_at": _iso(p.get("opened_at")), "closed_at": _iso(p.get("closed_at")), "opened_on": p.get("opened_on"),
        "closed_on": p.get("closed_on"), "desk_price": bool(p.get("desk")), "provisional": bool(p.get("provisional")),
    }


async def positions(status: str | None = None, book: str | None = None, limit: int = 200) -> list[dict]:
    q: dict = {"status": {"$ne": DESK.REMOVED}}
    if status in ("OPEN", "CLOSED"):
        q["status"] = status
    if book:
        q["book"] = book
    key = "closed_at" if status == "CLOSED" else "opened_at"
    return [_row(p) async for p in positions_coll.find(q).sort(key, -1).limit(max(1, min(int(limit), 2000)))]


async def summary() -> dict:
    today = LE._today()
    acc: dict[str, dict] = {p.book: {"closed_net": 0.0, "unrealized": 0.0, "deployed": 0.0, "trades": 0, "wins": 0,
                                     "fees": 0.0, "open": 0, "today_net": 0.0, "today_trades": 0, "by_day": {}, "last": None}
                            for p in PICKS}
    async for p in positions_coll.find({}):
        a = acc.get(p.get("book"))
        if a is None or p.get("status") == DESK.REMOVED:
            continue
        if p.get("status") == "CLOSED":
            net = float(p.get("realized_pnl") or 0.0)
            a["closed_net"] += net
            a["trades"] += 1
            a["wins"] += 1 if net > 0 else 0
            a["fees"] += float(p.get("fees") or 0.0)
            day = p.get("closed_on") or _day(p.get("closed_at"))
            if day:
                a["by_day"][day] = a["by_day"].get(day, 0.0) + net
            if day == today:
                a["today_net"] += net
                a["today_trades"] += 1
            if a["last"] is None or str(p.get("closed_at")) > str(a["last"]):
                a["last"] = p.get("closed_at")
        else:
            a["open"] += 1
            a["unrealized"] += float(p.get("unrealized_pnl") or 0.0)
            a["deployed"] += float(p.get("entry_price") or 0.0) * int(p.get("qty") or 0)
    strategies, tot = [], {"start": 0.0, "equity": 0.0, "net_pnl": 0.0, "unrealized": 0.0, "today_net": 0.0, "trades": 0,
                           "wins": 0, "open": 0, "fees": 0.0}
    for pick in PICKS:
        a = acc[pick.book]
        equity = START_CASH + a["closed_net"] + a["unrealized"]
        row = {
            "book": pick.book, "acct": pick.acct, "mkt": pick.mkt, "name": pick.name, "channel": pick.channel,
            "kind": pick.kind, "underlying": pick.underlying, "market_label": LE.MARKETS[pick.mkt]["label"],
            "start_cash": START_CASH, "lots": LOTS, "equity": round(equity, 2),
            "cash": round(START_CASH + a["closed_net"] - a["deployed"], 2), "net_pnl": round(a["closed_net"], 2),
            "unrealized": round(a["unrealized"], 2), "return_pct": round((equity / START_CASH - 1) * 100, 2),
            "trades": a["trades"], "wins": a["wins"],
            "win_rate": round(100 * a["wins"] / a["trades"], 1) if a["trades"] else None, "fees": round(a["fees"], 2),
            "days": len(a["by_day"]), "today_net": round(a["today_net"], 2), "today_trades": a["today_trades"],
            "open": a["open"], "by_day": [{"date": d, "pnl": round(v, 2)} for d, v in sorted(a["by_day"].items())],
        }
        strategies.append(row)
        tot["start"] += START_CASH
        tot["equity"] += equity
        for k, src in (("net_pnl", "closed_net"), ("unrealized", "unrealized"), ("today_net", "today_net"),
                       ("trades", "trades"), ("wins", "wins"), ("open", "open"), ("fees", "fees")):
            tot[k] += a[src]
    for k in ("equity", "net_pnl", "unrealized", "today_net", "fees"):
        tot[k] = round(tot[k], 2)
    tot["return_pct"] = round((tot["equity"] / tot["start"] - 1) * 100, 2) if tot["start"] else None
    tot["win_rate"] = round(100 * tot["wins"] / tot["trades"], 1) if tot["trades"] else None
    start = datetime.combine(LE._ist().date(), datetime.min.time(), LE.IST).astimezone(timezone.utc)
    decisions = []
    async for d in state_coll.find({"at": {"$gte": start}}).sort("at", 1).limit(500):
        decisions.append({"at": _iso(d.get("at")), "acct": d.get("acct"), "book": d.get("book"),
                          "decision": d.get("decision"), "side": d.get("side"), "paper_sym": d.get("paper_sym"),
                          "tradingsymbol": d.get("tradingsymbol"), "price": d.get("price")})
    from app.services import market_calendar
    now = LE._ist()
    return {
        "desk": {"paper_only": True, "enabled": ENABLED, "start_cash": START_CASH, "lots": LOTS, "tick_s": TICK_S,
                 "session": list(LE.SESSION), "entry_cutoff": LE.ENTRY_CUTOFF_HHMM, "square_off": LE.SQUARE_OFF_HHMM,
                 "copy_window_min": int(LE.COPY_WINDOW_S // 60), "skip_expiry_day": LE.SKIP_EXPIRY_DAY,
                 "in_session": bool(market_calendar.is_trading_day(now) and LE.SESSION[0] <= now.strftime("%H:%M") <= LE.SESSION[1]),
                 "last_tick": _iso(_last["at"]), "last_notes": _last["notes"],
                 "signal_price_from": DESK.FROM_DAY if DESK.ENABLED else None, "desk_sync": _iso(DESK.last["at"])},
        "totals": tot, "strategies": strategies, "decisions": decisions,
        "open_positions": await positions("OPEN", limit=500),
    }
