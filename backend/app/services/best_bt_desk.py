"""Best Backtested Strategies: a trade copied from the Premium paper desk IS the desk's trade - its option, price and time.

Why (28 Dec 2026, the owner: "same strategy is showing different wins in two modules, Premium Strategies and Best Backtested
Strategies"). The desk works in rounds: an index or option trade is written down 3 to 13 minutes after its signal, at the price
of the signal's minute. This module saw it only then, and bought and sold at Angel's quote of that later moment. So one and the
same trade could win here and lose there (SPI-01 on 23 Dec 2026: sold at 130.50 at the desk, at 143.70 here 8 min 40 s later);
a trade that opened and closed between two rounds was never seen here; and a trade the desk took back when it worked the day out
again in the evening stayed here.

What it does, on every pass for today's trades and every five minutes, day and night, for the last ten days:
  follows   the 19 plain copies, and the versions that only leave trades out (a filter, no other option or exit): the position is
            the desk's record - bought and sold when the desk was, in its option, at its prices, at this module's 1 lot with
            Angel's charges. A plain copy also gets the trades it did not see in time. An index strategy's record has its option
            trade beside it (premium-paper-service/ix_options.py), one more for every expiry it is held past: those are followed.
  the rest  a version with exits of its own, in the desk's option: bought at the desk's price and time; sold at the desk's too
            when the desk's exit ended it; its own exits keep this module's live price. In another option (another strike or
            expiry): not touched, the desk has no price for it.
  gone      a trade the desk took back is taken back here too: status REMOVED, kept on file, in no sum and no list.
Without an option price at the desk (Bank Nifty before 28 Dec 2026, a record not priced yet) this module's own live price stands.
What this module's own later quotes gave is kept in `own`: that is what copying the desk with real orders would have got.

PAPER ONLY. It reads the desk's records and writes nothing but best_bt_positions and best_bt_state."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("best_bt")

IXO = "_IXO"                           # an index record's option trade: "<its id>_IXO", then "_IXO#2" ... after each expiry
LEGS = 6
DAYS = 10                              # how far back the five-minute pass looks (the desk's evening pass, a repair)
WIDE_S = 300.0
GONE_S = 280.0                         # a record missing this long was taken back (the desk rewrites its day in between)
REMOVED = "REMOVED"
LOT = {"NIFTY": 65, "BANKNIFTY": 30}   # for a contract that has left the instrument list
FIELDS = {k: 1 for k in ("acct", "mkt", "sym", "side", "variant", "date", "entry_t", "exit_t", "entry", "exit", "stop", "unit",
                         "reason", "open", "qty", "paper_qty", "setup", "no_quote", "last")}
OWN = ("entry_price", "opened_at", "exit_price", "closed_at", "exit_reason", "gross_pnl", "fees", "realized_pnl")
last: dict = {"at": None, "wide": None, "changed": 0, "held_back": None, "seen": None}


def follows(E, book) -> bool:
    """Does this account hold the desk's own trades from start to end?"""
    return (book.source == "premium" and book.family in ("copy", "vrun") and E._exit_mode(book, False) == "source"
            and same_option(book))


def same_option(book) -> bool:
    """Does this account buy the very option the desk buys?"""
    return book.source == "premium" and not {"strike", "expiry"} & set(book.spec)


def legs(row: dict, rows: dict, parse) -> list[tuple[dict, tuple]]:
    """The option trades of one desk record: [(record, (under, expiry, strike, CE/PE))]; [] when the desk has no option price
    for it, or it is not an option bought."""
    if not str(row.get("mkt") or "").startswith(("NIFTY", "BANKNIFTY")):
        return []
    if row["mkt"] == "NIFTY_OPT":
        got = [row] if int(row.get("side") or 0) > 0 else []
    else:
        got = []
        for n in range(1, LEGS + 1):
            x = rows.get(f"{row['_id']}{IXO}" + (f"#{n}" if n > 1 else ""))
            if x is None:
                break
            got.append(x)
    out = []
    for x in got:
        key = parse(x.get("sym"))
        if key is None or x.get("no_quote") or not float(x.get("entry") or 0.0) > 0:
            return []
        if not x.get("open") and (x.get("exit") is None or not x.get("exit_t")):
            return []                                       # closed, but its price is not written yet
        out.append((x, key))
    return out


def _utc(t) -> datetime:
    return datetime.fromtimestamp(int(t), timezone.utc)


def _same(a, b) -> bool:
    if isinstance(a, datetime) and isinstance(b, datetime):
        a, b = (x if x.tzinfo else x.replace(tzinfo=timezone.utc) for x in (a, b))
        return abs((a - b).total_seconds()) < 0.5
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(float(a) - float(b)) < 0.005
    return a == b


async def _contract(E, key: tuple, closed: bool) -> dict | None:
    """The contract's record; a finished trade in an option that has left the list still gets its name and lot size."""
    c, _why = await E.LE.find_contract(*key)
    if c is None and closed:
        under, exp, k, opt = key
        c = {"tradingsymbol": E.LE.angel_symbol(under, exp, k, opt), "token": None, "exchange": "NFO", "underlying": under,
             "expiry": exp, "strike": float(k), "option_type": opt, "lot_size": LOT[under], "tick_size": 0.05}
    return c


def _key_of(c: dict) -> tuple:
    return c.get("underlying"), c.get("expiry"), float(c.get("strike") or 0.0), c.get("option_type")


def _entry(E, x: dict, qty: int) -> dict:
    en = round(float(x["entry"]), 2)
    t = _utc(x["entry_t"])
    return {"entry_price": en, "opened_at": t, "opened_on": t.astimezone(E.LE.IST).date().isoformat(), "premium": round(en * qty, 2)}


def _exit(E, x: dict, en: float, qty: int, more: bool) -> dict:
    """The end of the trade as the desk has it. `more`: the option of the next expiry follows it."""
    ex, t, why = round(float(x["exit"]), 2), _utc(x["exit_t"]), x.get("reason") or "closed"
    fin = E.LE._charges("BUY", en, ex, qty)
    return {"status": "CLOSED", "exit_price": ex, "closed_at": t, "closed_on": t.astimezone(E.LE.IST).date().isoformat(),
            "exit_reason": "roll" if more else f"source_{why}", "exit_estimated": False, "unrealized_pnl": 0.0, "src_closed": True,
            "src_reason": why, "gross_pnl": fin["gross_pnl"], "fees": fin["fees"], "realized_pnl": fin["realized_pnl"]}


OPEN = {"status": "OPEN", "exit_price": None, "closed_at": None, "closed_on": None, "exit_reason": None, "exit_estimated": None,
        "gross_pnl": None, "fees": None, "realized_pnl": None}


async def _put(E, p: dict, want: dict, quotes: dict | None) -> bool:
    """Bring one position to `want`; True when something changed. What it held before the desk's price is kept in `own`."""
    diff = {k: v for k, v in want.items() if not _same(p.get(k), v)}
    if not diff:
        return False
    now = E.LE._now()
    own = dict(p.get("own") or {}) if p.get("desk") else {**{k: p.get(k) for k in OWN},
                                                          "tradingsymbol": (p.get("contract") or {}).get("tradingsymbol")}
    if p.get("desk") and diff.get("status") == "CLOSED" and p.get("status") == "OPEN" and own.get("exit_price") is None and quotes:
        px = E.fill_price("SELL", quotes.get((p.get("contract") or {}).get("token")))
        if px is not None:
            own.update(exit_price=px, closed_at=now)        # what a sale at this moment would have got
    elif p.get("desk") and own.get("exit_price") is None and p.get("exit_price") is not None and "exit_price" in diff:
        own.update({k: p.get(k) for k in ("exit_price", "closed_at", "exit_reason")})        # it had sold by itself already
    if want.get("status", p.get("status")) == "OPEN" and "entry_price" in diff and p.get("unrealized_pnl") is not None \
            and "contract" not in diff:
        diff["unrealized_pnl"] = round(float(p["unrealized_pnl"]) + (float(p["entry_price"]) - want["entry_price"]) * int(p["qty"]), 2)
    diff.update(desk=True, own=own, updated_at=now)
    if p.get("status") == REMOVED and "status" in diff:
        diff.update(gone_since=None, removed_at=None)
    await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": diff})
    p.update(diff)
    return True


async def _follow(E, book, row: dict, L: list, have: dict, quotes: dict | None) -> int:
    """This account's position(s) for one desk record = the record's option trades."""
    n_changed, base = 0, f"bb|{book.id}|{row['_id']}"
    first = have.get(base)
    if first is None:
        if book.family != "copy" or not await _may_book(E, book, row, L):
            return 0                                        # a version holds only what its filters let in
    for n, (x, key) in enumerate(L):
        _id, closed, more = base + (f"|r{n}" if n else ""), not x.get("open"), n < len(L) - 1
        if not closed and key[1] < E.LE._today():
            break                                           # expired, and the desk has not ended it: the engine's own exit does
        p = have.get(_id)
        c = p["contract"] if p is not None and _key_of(p["contract"]) == key else await _contract(E, key, closed)
        if c is None:
            break                                           # an open trade in an option without a record: the next pass
        qty = int(c["lot_size"]) * int(book.spec.get("lots", E.LOTS))
        want = _entry(E, x, qty)
        want.update(_exit(E, x, want["entry_price"], qty, more) if closed else OPEN)
        if p is None:
            v = E._prem_view(row)
            extra = {**want, "desk": True, "follows": True, "own": None, "src_closed": closed}
            now_px = float(x.get("last") or 0.0) or want["entry_price"]
            if not closed:                                  # until this module's next live quote: the desk's own mark
                extra.update(ltp=round(now_px, 2), unrealized_pnl=round((now_px - want["entry_price"]) * qty, 2))
            if n:
                extra.update(rolls=n, rolled_from=base + (f"|r{n - 1}" if n > 1 else ""), roll_base=base)
            en = want["entry_price"]
            p = await E._open(book, v, c, {"ltp": en, "bid": en, "ask": en}, want["opened_on"], False, extra, _id)
            if p is None:
                continue
            have[_id] = p
            if not n:
                await E._decide(book, v, "taken", tradingsymbol=c["tradingsymbol"], price=en)
                await E.state_coll.update_one({"_id": base}, {"$set": {"decision": "taken", "tradingsymbol": c["tradingsymbol"],
                                                                     "price": en}})
            n_changed += 1
            continue
        want["follows"] = True
        if c is not p["contract"]:
            want.update(contract=c, qty=qty, underlying=c["underlying"], ltp=want["entry_price"], unrealized_pnl=0.0)
        if await _put(E, p, want, quotes):
            n_changed += 1
            if not n:
                await E.state_coll.update_one({"_id": base}, {"$set": {"tradingsymbol": c["tradingsymbol"],
                                                                     "price": want["entry_price"]}})
    return n_changed


async def _may_book(E, book, row: dict, L: list) -> bool:
    """May a plain copy book a desk trade it does not hold? Not one it refused for a reason that still stands, and not one its
    account cannot pay for."""
    s = await E.state_coll.find_one({"_id": f"bb|{book.id}|{row['_id']}"}, {"decision": 1})
    if s and s.get("decision") != "taken" and "minutes old" not in str(s.get("decision")):
        return False
    x, key = L[0]
    need, cash = float(x["entry"]) * LOT.get(key[0], 65) * E.LOTS, await E.account_cash(book.id)
    if need > cash:
        await E._decide(book, E._prem_view(row), f"needs Rs {need:,.0f} of premium; the paper account has Rs {cash:,.0f}")
        return False
    return True


async def _own_exits(E, p: dict, L: list, quotes: dict | None) -> int:
    """A version with exits of its own, in the desk's option: the desk's price and time to buy; to sell only when the desk's
    exit is what ended it (for one that also leaves with the desk: whenever the desk was out first)."""
    x, key = L[0]
    if p.get("contract_changed") or _key_of(p["contract"]) != key:
        return 0
    qty = int(p["qty"])
    want = _entry(E, x, qty)
    if p.get("status") == "CLOSED":
        en, out, at = want["entry_price"], not x.get("open"), E.LE._aware(p.get("closed_at"))
        by_desk = str(p.get("exit_reason") or "").startswith("source_")
        if out and (by_desk or (p.get("exit_mode") in ("source", "both") and at is not None and _utc(x["exit_t"]) < at)):
            want.update(_exit(E, x, en, qty, False))
        elif p.get("exit_price") is not None:
            fin = E.LE._charges("BUY", en, float(p["exit_price"]), qty)
            want.update(gross_pnl=fin["gross_pnl"], fees=fin["fees"], realized_pnl=fin["realized_pnl"])
    elif p.get("best") is not None and float(p["best"]) < want["entry_price"]:
        want["best"] = want["entry_price"]
    return int(await _put(E, p, want, quotes))


async def _gone(E, docs: list[dict], there: set, extra: list[dict], ids: set) -> list[str]:
    """Positions whose desk record is not there any more (or, on file as taken back, is there again). Many at once is a desk
    in trouble, not trades taken back: left alone."""
    beyond = {p["_id"] for p in extra}
    lost = [p for p in docs if (p["src_id"] not in there or p["_id"] in beyond) and p.get("status") != REMOVED]
    for p in docs:
        if p["src_id"] in there and p["_id"] not in beyond and (p.get("gone_since") or p.get("status") == REMOVED):
            fix = {"gone_since": None}
            if p.get("status") == REMOVED:
                fix.update(status=p.get("removed_from") or "CLOSED", removed_at=None)
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": fix})
            p.update(fix)
    away = {p["src_id"] for p in lost if p["src_id"] not in there}
    if len(away) > max(4, 0.2 * len(ids)) or (away and not ids & there):
        last["held_back"] = f"{len(away)} of {len(ids)} copied trades are not at the desk just now"
        logger.warning("[best_bt] %s: nothing taken back", last["held_back"])
        return []
    last["held_back"] = None
    now, notes = E.LE._now(), []
    for p in lost:
        since = E.LE._aware(p.get("gone_since"))
        if since is None:
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": {"gone_since": now}})
        elif (now - since).total_seconds() >= GONE_S:
            await E.positions_coll.update_one({"_id": p["_id"]}, {"$set": {
                "status": REMOVED, "removed_from": p.get("status"), "removed_at": now, "updated_at": now}})
            notes.append(f"{p['name']}: {p['contract']['tradingsymbol']} taken back, as at the Premium desk.")
            logger.info("[best_bt] %s taken back: its record is no longer at the desk", p["_id"])
    return notes


async def _records(E, T, t0: int, ids: set) -> dict:
    """The desk's records entered from t0 on, and those of `ids` from before, each index record with its option trades."""
    keys = [k.split("|", 1) for k in E.PREMIUM_KEYS]
    mkts = sorted({m + x for _, m in keys for x in (("",) if m == "NIFTY_OPT" else ("", IXO))})
    q = {"acct": {"$in": sorted({a for a, _ in keys})}, "mkt": {"$in": mkts}, "entry_t": {"$gte": t0}}
    rows = {str(t["_id"]): t async for t in T.find(q, FIELDS)}
    older = sorted(i for i in ids if i not in rows)
    older += [f"{i}{IXO}" + (f"#{n}" if n > 1 else "") for i in older if "|NIFTY_OPT|" not in i for n in range(1, LEGS + 1)]
    if older:
        async for t in T.find({"_id": {"$in": older}}, FIELDS):
            rows[str(t["_id"])] = t
    return rows


def _shape(rows: dict) -> int:
    """Everything of the records that a pass acts on: not the running price of an open one."""
    return hash(tuple((i, r.get("sym"), r.get("entry"), r.get("entry_t"), bool(r.get("qty") or r.get("paper_qty")), r.get("no_quote"),
                       "open" if r.get("open") else (r.get("exit"), r.get("exit_t"), r.get("reason"))) for i, r in sorted(rows.items())))


async def sync(E, now_ist: datetime, quotes: dict | None = None, wide: bool = False, opn: list[dict] | None = None,
               force: bool = True) -> list[str]:
    """One pass. `wide`: the last DAYS days; else today's trades and the open positions `opn`, and only when the desk's records
    changed since the last pass (or `force`: this module opened or closed a position), so the app's database is hardly read."""
    pdb = E.LE._paper_db()
    if pdb is None:
        return []
    midnight = datetime.combine(now_ist.date() - timedelta(days=DAYS if wide else 0), datetime.min.time(), E.LE.IST)
    t0 = max(await E._started_t(), int(midnight.timestamp()))
    q = {"src": "premium", "$or": [{"status": "OPEN"}, {"src_entry_t": {"$gte": t0}}]}
    docs = [p async for p in E.positions_coll.find(q)] if wide else []
    rows = await _records(E, pdb.premium_trades, t0, {str(p["src_id"]) for p in (docs if wide else opn or ()) if p.get("src") == "premium"})
    if not wide:
        seen = (now_ist.date().isoformat(), _shape(rows))
        if seen == last["seen"] and not force:
            return []
        docs = [p async for p in E.positions_coll.find(q)]
    ids = {str(p["src_id"]) for p in docs}
    have = {p["_id"]: p for p in docs}
    changed, extra, there = 0, [], set()
    for i in sorted(rows, key=lambda i: (int(rows[i].get("entry_t") or 0), i)):
        row = rows[i]
        books = E.BOOKS_BY_SRC.get(f"{row.get('acct')}|{row.get('mkt')}")
        if not books or (row.get("variant") or "V0") != "V0" or not float(row.get("qty") or row.get("paper_qty") or 0.0) > 0:
            continue
        there.add(i)
        L = legs(row, rows, E.LE.parse_paper_symbol)
        if not L:
            for x in () if row.get("open") else (f"bb|{b.id}|{i}" + (f"|r{n}" if n else "") for b in books for n in range(LEGS)):
                if x in have and have[x].get("follows") and have[x].get("status") == "OPEN":     # over, and no price at the desk:
                    await E.positions_coll.update_one({"_id": x}, {"$set": {"follows": False}})  # the engine sells it, live
            continue
        for book in books:
            base = f"bb|{book.id}|{i}"
            if follows(E, book):
                changed += await _follow(E, book, row, L, have, quotes)
                extra += [have[x] for x in (f"{base}|r{n}" for n in range(len(L), LEGS)) if x in have]
            elif base in have:
                changed += await _own_exits(E, have[base], L, quotes)
    notes = await _gone(E, docs, there, extra, ids)
    now = E.LE._now()
    last.update(at=now, changed=changed, **({"wide": now} if wide else {"seen": seen}))
    if changed:
        logger.info("[best_bt] %d positions set to the desk's own option, price and time", changed)
    return notes
