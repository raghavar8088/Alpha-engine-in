"""Paper Trades: an index strategy's trade carries the option price of the signal's OWN minute - no delay in its profit or loss.

Why (1 Jan 2027, the owner: "the live data reaches the paper strategies with so much delay ... no impact on the profit and loss").
The Premium paper desk works in rounds: it writes an index trade down 3 to 12 minutes after the signal. This page saw it only then
and bought at Angel's offer of that later moment, 6 minutes late in the middle of 25 trades; a trade that was over before the desk
had written it down was never seen at all. The desk stores beside every index trade the option trade of the same signal, at the
quotes recorded in the signal's minute (premium-paper-service/ix_options.py): bought at the offer + Rs 0.05, sold at the bid -
Rs 0.05. From FROM_DAY on that record is the trade here, as Best Backtested Strategies has it since 28 Dec 2026:

  bought    the desk's option, at the desk's price and time; 1 lot, Angel's charges - also a trade already over when it is written.
  open      marked at Angel's live price every TICK_S. NIFTY (Bank Nifty) at the stop or target, or the 15:12 square-off: shown as
            closed at once, at the live bid (`provisional`), and set to the desk's own exit as soon as the desk has written it.
  reopened  the desk still holds it REOPEN_S after this page closed it: the page was wrong (a live print no candle shows).
  gone      the desk took the trade back (it works the day out again in the evening): REMOVED, kept on file, in no sum or list.
  no price  at the desk yet for a trade NO_PRICE_S after this page first saw it: taken the old way, at the live offer.

What this page's own late quotes gave is kept in `own`, so the delay that is no longer paid for can still be measured.
Trades before FROM_DAY are left as they were. The two scalping strategies are not touched: their desk trades on live prices and
this page follows it within seconds. OPTION_PAPER_DESK_PRICES=0 brings the old behaviour back. PAPER ONLY: it reads the Premium
desk's records and writes nothing but this page's own two collections."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

from app.services import best_bt_desk as BD          # read only: its pure helpers (the option trades of one desk record)

logger = logging.getLogger("option_paper")

ENABLED = os.getenv("OPTION_PAPER_DESK_PRICES", "1").strip().lower() not in ("0", "false", "off", "no")
FROM_DAY = os.getenv("OPTION_PAPER_DESK_FROM", "2027-01-04")     # the first session after the fix; earlier trades stay as they are
DAYS = 10                              # how far back the five-minute pass looks (the desk's evening pass, a repair)
WIDE_S = 300.0
NO_PRICE_S = 90.0                      # the desk writes the index trade and its option trade seconds apart
REOPEN_S = 1500.0                      # the desk's longest round was 11 min 43 s; 25 minutes is no delay any more
GONE_S = 280.0                         # a record missing this long was taken back (the desk rewrites its day in between)
REMOVED = "REMOVED"
OWN = ("entry_price", "opened_at", "exit_price", "closed_at", "exit_reason", "realized_pnl")
OPEN = {"status": "OPEN", "exit_price": None, "closed_at": None, "closed_on": None, "exit_reason": None, "exit_estimated": None,
        "gross_pnl": None, "fees": None, "realized_pnl": None, "provisional": False}
last: dict = {"at": None, "wide": None, "changed": 0, "held_back": None}
_first_seen: dict[str, float] = {}     # a desk record without an option price yet: when this process saw it first


def covers(pick, day: str) -> bool:
    """Does this strategy's trade of this IST day carry the desk's price?"""
    return ENABLED and pick.kind == "index" and day >= FROM_DAY


def _start(E) -> int:
    d = datetime.fromisoformat(FROM_DAY)
    return int(d.replace(tzinfo=E.LE.IST).timestamp())


def _books(E) -> dict[str, object]:
    return {p.book: p for p in E.PICKS if p.kind == "index"}


async def records(E, t0: int, ids=()) -> dict[str, dict]:
    """The desk's records of the index strategies entered from t0 on, and those of `ids` from before, with their option trades."""
    pdb = E.LE._paper_db()
    if pdb is None:
        raise RuntimeError("the Premium paper desk's database is not configured")
    books = _books(E)
    q = {"acct": {"$in": sorted({p.acct for p in books.values()})}, "entry_t": {"$gte": t0},
         "mkt": {"$in": sorted({m for p in books.values() for m in (p.mkt, p.mkt + BD.IXO)})}}
    rows = {str(t["_id"]): t async for t in pdb.premium_trades.find(q, {**BD.FIELDS, "target": 1})}
    older = [i for i in ids if i not in rows]
    if older:
        older += [f"{i}{BD.IXO}" for i in older]
        async for t in pdb.premium_trades.find({"_id": {"$in": older}}, {**BD.FIELDS, "target": 1}):
            rows[str(t["_id"])] = t
    return rows


def _leg(E, row: dict, rows: dict):
    """The option trade of a desk record: (record, contract key), or None while the desk has no price for it. These strategies
    are out the same day, so there is one; if a trade was ever rolled to the next expiry, the first is the one this page held."""
    L = BD.legs(row, rows, E.LE.parse_paper_symbol)
    return L[0] if L else None


def waiting(trade_id: str, now_s: float) -> bool:
    """May the old way not take this trade yet? True until the desk has had NO_PRICE_S to write its option price."""
    return now_s - _first_seen.setdefault(trade_id, now_s) < NO_PRICE_S


async def _new(E, pick, row: dict, x: dict, c: dict) -> bool:
    """Book a desk trade this page does not hold yet. False when its account cannot pay for it (said once)."""
    view = E.LE._paper_view(row)
    told = await E.state_coll.find_one({"_id": f"paper|{row['_id']}"}, {"decision": 1})
    if told and str(told.get("decision")).startswith("needs Rs"):
        return False                                     # refused before, for want of money: it stays refused
    qty = int(c["lot_size"]) * E.LOTS
    want = BD._entry(E, x, qty)
    cash = await E.account_cash(pick.book)
    if want["premium"] > cash:
        await E._decide(view, pick, f"needs Rs {want['premium']:,.0f} of premium; the paper account has Rs {cash:,.0f}")
        return False
    now, closed = E.LE._now(), not x.get("open")
    mark = float(x.get("last") or 0.0) or want["entry_price"]          # until this page's own next live quote
    doc = {
        "_id": f"op|{row['_id']}", "book": pick.book, "acct": pick.acct, "mkt": pick.mkt, "strategy_name": pick.name,
        "paper_id": str(row["_id"]), "paper": view, "basis": "index", "underlying": pick.underlying, "contract": c, "leg": "BUY",
        "lots": E.LOTS, "qty": qty, "entry_quote": None, "index_at_entry": view["entry"], "ltp": round(mark, 2),
        "updated_at": now, **OPEN, **want, "unrealized_pnl": 0.0 if closed else round((mark - want["entry_price"]) * qty, 2),
        "desk": True, "seen_at": now, "own": None}
    if closed:
        doc.update(_exit(E, x, want["entry_price"], qty))
    try:
        await E.positions_coll.insert_one(doc)
    except E.DuplicateKeyError:
        return False                                     # the other pass has just booked it
    await _told(E, pick, view, c, want)
    logger.info("[option_paper] %s bought %d %s at %.2f, the price of its signal's minute%s", pick.acct, qty, c["tradingsymbol"],
                want["entry_price"], " (already closed)" if closed else "")
    return True


async def _told(E, pick, view: dict, c: dict, want: dict) -> None:
    """The page's list of today's signals: taken, at the signal's own time and price."""
    say = {"decision": "taken", "at": want["opened_at"], "tradingsymbol": c["tradingsymbol"], "price": want["entry_price"]}
    await E._decide(view, pick, say["decision"], **{k: v for k, v in say.items() if k != "decision"}, seen_at=E.LE._now())
    await E.state_coll.update_one({"_id": f"paper|{view['id']}"}, {"$set": say})     # it was decided before: the old way, a wait


def _exit(E, x: dict, entry: float, qty: int) -> dict:
    got = BD._exit(E, x, entry, qty, False)
    return {**{k: got[k] for k in ("status", "exit_price", "closed_at", "closed_on", "exit_estimated", "unrealized_pnl", "gross_pnl",
                                   "fees", "realized_pnl")}, "exit_reason": f"paper_{x.get('reason') or 'closed'}", "provisional": False}


async def _bring(E, pick, p: dict, x: dict, key: tuple, c: dict) -> bool:
    """Bring a position this page holds to the desk's record; True when something changed."""
    qty = int(c["lot_size"]) * E.LOTS
    want = {**BD._entry(E, x, qty), "contract": c, "qty": qty, "desk": True}
    if not x.get("open"):
        want.update(_exit(E, x, want["entry_price"], qty))
    elif p.get("status") == REMOVED:
        want.update(OPEN)
    elif p.get("status") == "CLOSED" and want["opened_on"] >= E.LE._today():
        at = E.LE._aware(p.get("closed_at"))
        if not p.get("provisional") or at is None or (E.LE._now() - at).total_seconds() > REOPEN_S:
            want.update(OPEN)                            # the desk never left it
        elif p.get("exit_price") is not None:            # closed on the live price: stands until the desk has written its own exit
            fin = E.LE._charges("BUY", want["entry_price"], float(p["exit_price"]), qty)
            want.update(gross_pnl=fin["gross_pnl"], fees=fin["fees"], realized_pnl=fin["realized_pnl"])
    diff = {k: v for k, v in want.items() if not BD._same(p.get(k), v)}
    if "contract" in diff and BD._key_of(p.get("contract") or {}) == key:
        del diff["contract"]
    if not diff:
        return False
    own = dict(p.get("own") or {})
    if not p.get("desk"):                                # bought the old way first: what that gave is kept
        own = {**{k: p.get(k) for k in OWN}, "tradingsymbol": (p.get("contract") or {}).get("tradingsymbol")}
    elif p.get("status") == "CLOSED" and p.get("provisional") and "status" not in diff and diff.get("provisional") is False:
        own.update({k: p.get(k) for k in ("exit_price", "closed_at", "exit_reason")})
    if "contract" in diff:
        diff.update(ltp=want["entry_price"], **({"unrealized_pnl": 0.0} if want.get("status", p.get("status")) == "OPEN" else {}))
    if p.get("status") == REMOVED and "status" in diff:
        diff.update(gone_since=None, removed_at=None)
    diff.update(own=own, updated_at=E.LE._now())
    await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": diff})
    p.update(diff)
    if "contract" in diff or "entry_price" in diff:
        await _told(E, pick, p["paper"], c, want)
    return True


async def _gone(E, docs: list[dict], there: set[str]) -> list[str]:
    """Positions whose desk record is not there any more. Many at once is a desk in trouble, not trades taken back: left alone."""
    notes, now = [], E.LE._now()
    for p in docs:
        if p["paper_id"] in there and p.get("gone_since"):
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": {"gone_since": None}})
    lost = [p for p in docs if p["paper_id"] not in there and p.get("status") != REMOVED]
    if len(lost) > max(3, 0.2 * len(docs)) or (lost and not there):
        last["held_back"] = f"{len(lost)} of {len(docs)} trades are not at the desk just now"
        logger.warning("[option_paper] %s: nothing taken back", last["held_back"])
        return notes
    last["held_back"] = None
    for p in lost:
        since = E.LE._aware(p.get("gone_since"))
        if since is None:
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": {"gone_since": now}})
        elif (now - since).total_seconds() >= GONE_S:
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": {
                "status": REMOVED, "removed_from": p.get("status"), "removed_at": now, "updated_at": now}})
            notes.append(f"{p['acct']}: {p['contract']['tradingsymbol']} taken back, as at the Premium desk.")
            logger.info("[option_paper] %s taken back: its record is no longer at the desk", p["_id"])
    return notes


async def sync(E, now_ist: datetime, wide: bool = False) -> list[str]:
    """One pass: the index strategies' trades here = the desk's. `wide`: the last DAYS days, else today's and whatever is open.
    Raises when the desk cannot be read; the caller's pass goes on without it."""
    if not ENABLED:
        return []
    midnight = datetime.combine(now_ist.date() - timedelta(days=DAYS if wide else 0), datetime.min.time(), E.LE.IST)
    t0 = max(_start(E), int(midnight.timestamp()))
    if now_ist.date().isoformat() < FROM_DAY:
        return []
    books = _books(E)
    q = {"book": {"$in": sorted(books)}, "opened_on": {"$gte": datetime.fromtimestamp(t0, E.LE.IST).date().isoformat()}}
    docs = [p async for p in E.positions_coll.find(q)]
    if not wide:
        docs += [p async for p in E.positions_coll.find({"book": {"$in": sorted(books)}, "status": "OPEN", "desk": True})
                 if p["_id"] not in {d["_id"] for d in docs}]
    docs = [p for p in docs if (p.get("opened_on") or "") >= FROM_DAY]
    have = {p["paper_id"]: p for p in docs}
    rows = await records(E, t0, [p["paper_id"] for p in docs])
    there, changed = set(), 0
    for i in sorted(rows, key=lambda i: (int(rows[i].get("entry_t") or 0), i)):
        row = rows[i]
        pick = books.get(f"{row.get('acct')}|{row.get('mkt')}")
        if pick is None or (row.get("variant") or "V0") != "V0" or not float(row.get("qty") or row.get("paper_qty") or 0.0) > 0:
            continue
        there.add(i)
        got = _leg(E, row, rows)
        if got is None:
            continue
        x, key = got
        p = have.get(i)
        c = p["contract"] if p is not None and BD._key_of(p.get("contract") or {}) == key else await BD._contract(E, key, not x.get("open"))
        if c is None:
            continue                                     # an open trade in an option without a record: the next pass
        try:
            changed += await (_new(E, pick, row, x, c) if p is None else _bring(E, pick, p, x, key, c))
        except Exception:  # noqa: BLE001 - one trade's trouble is not the others'
            logger.exception("[option_paper] %s could not be set to the desk's price", i)
    notes = await _gone(E, docs, there)
    now = datetime.now(timezone.utc)
    last.update(at=now, changed=changed, **({"wide": now} if wide else {}))
    if changed:
        logger.info("[option_paper] %d trades set to the price of their signal's minute", changed)
    return notes
