"""Premium Strategies paper desk API. Read only.

  GET /api/premium-paper/summary                 every Rs 10 lakh account, and how fresh each feed is
  GET /api/premium-paper/accounts/{id}           one account: equity curve, open positions, P&L by market
  GET /api/premium-paper/accounts/{id}/trades    its trades, newest first (?limit=&offset=)
  GET /api/premium-paper/today-bars              today's finished bars from this process's memory, for the desk's cycle

  GET  /api/premium-paper/live                   the Delta real-money GOLD desk (premium_live; the original routes)
  POST /api/premium-paper/live/mode              {"mode": "off" | "shadow" | "live", "pin", "confirm"}
  POST /api/premium-paper/live/flatten           {"pin"}: close its open positions now and switch it off
  GET  /api/premium-paper/live/desk/{desk}       any desk: gold, or crypto (the Delta Exchange Live Trading module)
  POST /api/premium-paper/live/desk/{desk}/mode, /live/desk/{desk}/flatten   the same controls, per desk
  POST /api/premium-paper/live/pick, /live/desk/{desk}/pick   {"key": "acct|mkt", "contracts", "on", "confirm"}: one
       strategy's own lot size and ON/OFF (raising or switching on needs confirm "REAL MONEY")
  POST /api/premium-paper/live/desk/{desk}/close  {"id", "confirm"}: one open real trade closed now at the market
  POST /api/premium-paper/live/desk/{desk}/book-closed  {"id", "confirm"}: one open real trade Delta no longer holds
       (closed there outside this app) booked closed with no order, its own stop and target on Delta cancelled
  GET  /api/premium-paper/live/books             the Delta account against every desk's open real trades, per product
  POST /api/premium-paper/live/books/close       {"product", "size", "confirm"}: contracts no trade owns closed on Delta
       (one reduce-only market order)
  POST /api/premium-paper/live/books/book-all    {"product", "confirm"}: Delta holds none of a product: every open
       trade on it, on every desk, booked closed with no order
  POST /api/premium-paper/live/books/match       {"product", "side", "size", "confirm"}: ONE market order on Delta for
       the difference, so the account holds what every desk's open trades hold (reduce-only when it only reduces)
  GET  /api/premium-paper/live/page-picks        the four desks a strategy is added to from the Premium Strategies page
       (gold, crypto, premium_gold_desk, premium_crypto_desk) and every Premium book each lists (10 Dec 2026)
  POST /api/premium-paper/live/desk/{desk}/add-pick     {"key": "acct|mkt", "confirm": "REAL MONEY", "contracts"?}: a
       Premium paper book added to that desk from the page; real money from the desk's next pass
  POST /api/premium-paper/live/desk/{desk}/remove-pick  {"key"}: one the page added, taken off (none open there)
  GET  /api/premium-paper/live/fast              the fast lane's door (fast_door): each desk's setting, counts, delays, last ones
  POST /api/premium-paper/live/desk/{desk}/fast  {"value": "off" | "shadow" | "on", "confirm"?, "pin"?}: that desk's setting
  GET  /api/premium-paper/live/notes/{desk}      each strategy's own note, {"notes": {"acct|mkt": {"text", "at"}}}
  POST /api/premium-paper/live/notes/{desk}      {"key": "acct|mkt", "text"}: set one (at most NOTE_MAX characters; an empty
       text removes it). Notes are the owner's words only: kept apart from the desks' state, never read by the engine.
  GET  /api/premium-paper/live-versions/{name}   one file of the Options & F&O paper trading since 28 Dec 2026 (fno_versions: the
       strategies of Backtested Results and their 10 optimized versions), gzipped JSON as that job wrote it. Paper only.
  GET  /api/premium-paper/version2/controls/{kind}   kind v2 | ycg2 | yci2 | yg50 | yg100 | ygs: the entry switches (master + one per
       strategy) and their history
  POST /api/premium-paper/version2/controls/{kind}   {"sid": null | "<id>", "on": true | false}: OFF stops new entries
       from now (open trades keep their exits), ON lets them in again. Paper only.

The desk itself runs in its own container (premium-paper-service), because this process sits at its memory cap; its
records are in the box's second MongoDB (FACTORY_MONGO_URL), never on the near-quota Atlas cluster. Everything above
the live routes is paper. The live routes are the one part that reaches a broker: premium_live sends real orders to Delta
Exchange India for ten strategies, at the owner's size. Going live and flattening need the owner's PIN; switching off
never does.
"""

import json
import logging
import os
import re
import time
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.api.deps import get_current_user

logger = logging.getLogger("premium_paper")
router = APIRouter(prefix="/api/premium-paper", tags=["premium-paper"])

IST = timezone(timedelta(hours=5, minutes=30))
_URL = os.getenv("FACTORY_MONGO_URL", "").strip()
_DB = os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")
_db = None


def _database():
    global _db
    if _db is None and _URL:
        from motor.motor_asyncio import AsyncIOMotorClient
        _db = AsyncIOMotorClient(_URL, serverSelectionTimeoutMS=5000, maxPoolSize=4)[_DB]
    return _db


@router.get("/summary")
async def summary(_user: dict = Depends(get_current_user)):
    db = _database()
    if db is None:
        return {"accounts": [], "status": {}, "configured": False}
    # every account, uncapped: a cap of 200 hid the newest ones (277 on 10 Nov 2026) and a cap of 1000 did again (1011
    # on 11 Dec 2026, with the Delta-options list 2)
    rows = await db.premium_accounts.find({}, {"positions": 0, "curve": 0}).to_list(None)
    for r in rows:
        r["id"] = r.pop("_id")
    status = await db.premium_meta.find_one({"_id": "status"}) or {}
    status.pop("_id", None)
    return {"accounts": rows, "status": status, "configured": True}


@router.get("/accounts/{account_id}")
async def account(account_id: str, _user: dict = Depends(get_current_user)):
    db = _database()
    doc = await db.premium_accounts.find_one({"_id": account_id}) if db is not None else None
    if doc is None:
        raise HTTPException(status_code=404, detail="No such paper account")
    doc["id"] = doc.pop("_id")
    return doc


@router.get("/accounts/{account_id}/trades")
async def trades(account_id: str, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                 _user: dict = Depends(get_current_user)):
    db = _database()
    if db is None:
        return {"trades": [], "total": 0}
    q = {"acct": account_id}
    fields = {"sym": 1, "mkt": 1, "side": 1, "setup": 1, "date": 1, "entry_t": 1, "exit_t": 1, "entry": 1, "exit": 1, "stop": 1, "target": 1,
              "reason": 1, "open": 1, "last": 1, "qty": 1, "pnl": 1, "skip": 1, "sealed": 1, "r_net": 1,
              "paper_qty": 1, "over_limit": 1}
    rows = await db.premium_trades.find(q, fields).sort("entry_t", -1).skip(offset).limit(limit).to_list(limit)
    for r in rows:
        r["id"] = r.pop("_id")
        if not r.get("qty") and r.get("paper_qty"):     # taken on paper past the sizing limits (29 Nov 2026,
            r["qty"] = r["paper_qty"]                     # premium-paper-service ledger.OVER_LIMIT): shown at its paper size
    return {"trades": rows, "total": await db.premium_trades.count_documents(q)}


def _rows(b, lo: int, hi: int) -> list:
    return [[b.t[i], b.o[i], b.h[i], b.l[i], b.c[i], b.v[i]] for i in range(lo, hi)]


@router.get("/today-bars")
async def today_bars(group: str = Query("index"), _user: dict = Depends(get_current_user)):
    """Runs on the event loop on purpose: these structures are written there, and building the answer takes milliseconds.
    Answers a plain Response: FastAPI's encoder walks every number, which is seconds for a whole universe."""
    now = datetime.now(IST)
    out: dict = {}
    if group == "index":
        from app.services.index_intraday.feed import feed
        for sym in ("NIFTY", "BANKNIFTY"):
            out[sym] = [[t, *bar] for t, bar in sorted(feed.today(sym, now).items())]
    elif group == "stocks":
        from app.services.intraday_store import store5
        open_t = int(now.replace(hour=9, minute=15, second=0, microsecond=0).timestamp())
        close_t = int(time.time()) - 300        # a bar is finished five minutes after it starts
        stocks = {}
        for sym, b in list(store5._mem.items()):
            lo, hi = bisect_left(b.t, open_t), bisect_right(b.t, close_t)
            if hi > lo:
                stocks[sym] = _rows(b, lo, hi)
        out["stocks"] = stocks
    else:
        raise HTTPException(status_code=422, detail="group is index or stocks")
    return Response(content=json.dumps(out, separators=(",", ":")), media_type="application/json")


# -- the Delta real-money desk (premium_live, 2026-11-13) ---------------------------------------------------
# Imported inside each route and the startup hook, so a fault there can only break these routes, never the paper
# desk's or the app's start.

_live_tasks: set = set()


@router.on_event("startup")
async def _start_premium_live() -> None:
    # FastAPI 0.115 runs an included router's startup handler twice (the app's list and the router's own lifespan,
    # both). The loop must start once.
    if _live_tasks:
        return
    try:
        import asyncio
        from app.services import premium_live
        _live_tasks.add(asyncio.create_task(premium_live.loop()))
        # 28 Nov 2026: the watcher - Delta's live gold quotes, and each trade closed the moment its watched stop or
        # target is reached
        _live_tasks.add(asyncio.create_task(premium_live.watch()))
    except Exception:  # noqa: BLE001
        logger.exception("premium live desk not started")
    # 1 Jan 2027: the two Telegram desks are live desks like the others (the loop above runs them); this runs their pass at
    # once when one of their channels' signals reaches its entry price, instead of at the loop's next round
    try:
        import asyncio
        from app.services import telegram_delta
        _live_tasks.add(asyncio.create_task(telegram_delta.watch()))
    except Exception:  # noqa: BLE001
        logger.exception("the Telegram desks' quick look is not started")
    # 30 Dec 2026: the fast lane's door. Every desk's setting is off until the owner changes it: then it only looks at the
    # settings once a minute. A fault there never stops the desks above.
    try:
        import asyncio
        from app.services import fast_door
        _live_tasks.add(asyncio.create_task(fast_door.run()))
    except Exception:  # noqa: BLE001
        logger.exception("the fast lane's door is not started")
    # 13 Dec 2026: Delta Options Trading's two real-money option desks (their own loop; a fault there never stops the
    # futures desks above)
    try:
        import asyncio
        from app.services import delta_options_live
        _live_tasks.add(asyncio.create_task(delta_options_live.loop()))
    except Exception:  # noqa: BLE001
        logger.exception("the Delta options desks are not started")


@router.get("/live")
async def live_status(_user: dict = Depends(get_current_user)):
    from app.services import premium_live
    return await premium_live.status()


@router.post("/live/mode")
async def live_mode(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    r = await premium_live.set_mode(str(payload.get("mode") or ""), payload.get("pin"), payload.get("confirm"))
    return {**r, "status": await premium_live.status()}


@router.post("/live/flatten")
async def live_flatten(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    r = await premium_live.flatten(payload.get("pin"))
    return {**r, "status": await premium_live.status()}


@router.post("/live/risk")
async def live_risk(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    r = await premium_live.set_risk(payload.get("risk_usd"), payload.get("pin"))
    return {**r, "status": await premium_live.status()}


@router.post("/live/pick")
async def live_pick(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    r = await premium_live.set_pick(payload.get("key"), payload.get("contracts"), payload.get("on"), payload.get("pin"),
                                    payload.get("confirm"))
    return {**r, "status": await premium_live.status()}


def _desk_or_404(desk: str) -> None:
    from app.services import premium_live
    if desk not in premium_live.DESKS:
        raise HTTPException(status_code=404, detail="Not Found")


@router.get("/live/desk/{desk}")
async def live_desk_status(desk: str, _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    _desk_or_404(desk)
    return await premium_live.status(desk)


@router.post("/live/desk/{desk}/mode")
async def live_desk_mode(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.set_mode(str(payload.get("mode") or ""), payload.get("pin"), payload.get("confirm"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


@router.post("/live/desk/{desk}/flatten")
async def live_desk_flatten(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.flatten(payload.get("pin"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


@router.post("/live/desk/{desk}/risk")
async def live_desk_risk(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.set_risk(payload.get("risk_usd"), payload.get("pin"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


@router.post("/live/desk/{desk}/pick")
async def live_desk_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.set_pick(payload.get("key"), payload.get("contracts"), payload.get("on"), payload.get("pin"),
                                    payload.get("confirm"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


@router.get("/live/fast")
async def live_fast(_user: dict = Depends(get_current_user)):
    """The fast lane's door (30 Dec 2026), read only: every desk's setting, what it did or would have done, how fast."""
    from app.services import fast_door
    return fast_door.DOOR.status()


@router.post("/live/desk/{desk}/fast")
async def live_desk_fast(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """One desk's fast setting: {"value": "off" | "shadow" | "on", "confirm"?, "pin"?}. "on" sends real orders: it needs the
    words REAL MONEY (and the PIN where one is required) and is refused until it is released on the server."""
    from app.services import fast_door
    _desk_or_404(desk)
    r = await fast_door.set_fast(desk, payload.get("value"), payload.get("pin"), payload.get("confirm"))
    return {**r, "status": fast_door.DOOR.status()}


@router.get("/live/page-picks")
async def live_page_picks(_user: dict = Depends(get_current_user)):
    """What the Premium Strategies page reads to add a strategy (10 Dec 2026): the four desks that take one (the gold
    desk and the bitcoin desk of the Main Desk, the Premium Gold Desk, the Premium Crypto Desk), each with its switch,
    products and every Premium book it lists (lots, switch, added from the page or not). Read only."""
    from app.services import premium_live
    return await premium_live.page_picks()


@router.get("/live/telegram")
async def live_telegram_page(_user: dict = Depends(get_current_user)):
    """What the Telegram Signals page reads to add a channel to Delta Live Telegram Trading (1 Jan 2027): the two Telegram
    desks (crypto, gold), each with its switch and the channels it lists (lots, switch), and the reader's pulse. Read only."""
    from app.services import telegram_delta
    return await telegram_delta.page()


async def _picks_page(desk: str) -> dict:
    """What the page that added or removed something on `desk` reads back."""
    from app.services import premium_live, telegram_delta
    return await (telegram_delta.page() if telegram_delta.on(desk) else premium_live.page_picks())


@router.post("/live/desk/{desk}/add-pick")
async def live_desk_add_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """A Premium paper book added to a desk from the Premium Strategies page (10 Dec 2026): {"key": "acct|mkt",
    "confirm": "REAL MONEY", "contracts"?, "pin"?, "name"?}. Real money from the desk's next pass. On a Telegram desk
    (1 Jan 2027) a channel, from the Telegram Signals page: {"key": "channel|CRYPTO" or "channel|GOLD", ...}."""
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.add_pick(desk, payload.get("key"), payload.get("contracts"), payload.get("pin"),
                                    payload.get("confirm"), payload.get("name"))
    return {**r, "page": await _picks_page(desk)}


@router.post("/live/desk/{desk}/remove-pick")
async def live_desk_remove_pick(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """A strategy the Premium Strategies page added, taken off the desk (10 Dec 2026): {"key": "acct|mkt"}. Refused for
    the desk's own strategies and while a trade of it is open there."""
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.remove_pick(desk, payload.get("key"))
    return {**r, "page": await _picks_page(desk)}


@router.post("/live/desk/{desk}/delete-picks")
async def live_desk_delete_picks(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """25 Dec 2026, the owner: delete switched-off strategies ({"keys": ["acct|mkt", ...], "confirm": "DELETE"}) from a
    desk with all their data there. Never one that is ON or holds an open trade; it sends no order."""
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.delete_picks(desk, payload.get("keys"), payload.get("confirm"))
    return {**r, "status": await premium_live.status(desk)}


@router.post("/live/desk/{desk}/close")
async def live_desk_close(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """One open real trade closed now (2 Dec 2026, the owner's ask): {"id": the trade, "confirm": "REAL MONEY"}. Its own
    stop and target on Delta are cancelled and only its own contracts closed at the market; the desk's switch and every
    strategy's own switch stay as they are."""
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.close_trade(payload.get("id"), payload.get("confirm"), payload.get("pin"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


@router.post("/live/desk/{desk}/book-closed")
async def live_desk_book_closed(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """One open real trade that Delta no longer holds (closed there outside this app) booked closed here with NO order
    (3 Dec 2026, the owner's ask): {"id", "confirm": "REAL MONEY"}. Its own stop and target on Delta are cancelled
    first; refused unless the account, read again, shows Delta does not hold it."""
    from app.services import premium_live
    _desk_or_404(desk)
    r = await premium_live.book_closed(payload.get("id"), payload.get("confirm"), payload.get("pin"), desk=desk)
    return {**r, "status": await premium_live.status(desk)}


def _books_desk(desk) -> str | None:
    """8 Dec 2026: the desk whose Delta account a books call is about (a sub-account desk's tab names its own); None,
    the original account's desks, as before."""
    if desk in (None, ""):
        return None
    _desk_or_404(str(desk))
    return str(desk)


@router.get("/live/books")
async def live_books(desk: str | None = None, _user: dict = Depends(get_current_user)):
    """The Delta account against every desk's open real trades, per product (the page's caution; read only). `desk`
    (8 Dec 2026): that desk's account's report (a sub-account's); none, the original account's, as before."""
    from app.services import premium_live
    return await premium_live.books_report(desk=_books_desk(desk))


@router.post("/live/books/close")
async def live_books_close(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """Contracts on Delta that no trade of these desks owns, closed on Delta (3 Dec 2026, the owner's ask):
    {"product", "size", "confirm": "REAL MONEY"}. One reduce-only market order, never more than the account holds
    beyond every desk's open trades at that moment."""
    from app.services import premium_live
    desk = _books_desk(payload.get("desk"))         # 8 Dec 2026: a sub-account's tab names its desk
    r = await premium_live.close_unmanaged(payload.get("product"), payload.get("size"), payload.get("confirm"),
                                           payload.get("pin"), desk=desk)
    return {**r, "books": await premium_live.books_report(desk=desk)}


@router.post("/live/books/book-all")
async def live_books_book_all(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """Delta holds nothing on a product while trades here are open on it: every one of them, on every desk, booked
    closed with no order (3 Dec 2026): {"product", "confirm": "REAL MONEY"}."""
    from app.services import premium_live
    desk = _books_desk(payload.get("desk"))         # 8 Dec 2026: a sub-account's tab names its desk
    r = await premium_live.book_all_closed(payload.get("product"), payload.get("confirm"), payload.get("pin"), desk=desk)
    return {**r, "books": await premium_live.books_report(desk=desk)}


@router.post("/live/books/match")
async def live_books_match(payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    """The account matched to the desks' trades on a product (4 Dec 2026, the owner: "trades in the application and
    delta exchange are not matching, fix this"): {"product", "side", "size", "confirm": "REAL MONEY"}. ONE market order
    for the difference, refused unless the difference read again is exactly that side and size."""
    from app.services import premium_live
    desk = _books_desk(payload.get("desk"))         # 8 Dec 2026: a sub-account's tab names its desk
    r = await premium_live.match_account(payload.get("product"), payload.get("side"), payload.get("size"),
                                         payload.get("confirm"), payload.get("pin"), desk=desk)
    return {**r, "books": await premium_live.books_report(desk=desk)}


@router.get("/live/desk/{desk}/days")
async def live_desk_days(desk: str, key: str | None = None, _user: dict = Depends(get_current_user)):
    """Each strategy's real-money P&L by IST day, and with ?key=acct|mkt its real trades (2 Dec 2026; read only)."""
    from app.services import premium_live
    _desk_or_404(desk)
    return await premium_live.days(desk, key)


# -- each strategy's own note (24 Nov 2026) ---------------------------------------------------------------------------
# The owner asked for a note per strategy in the Delta desks' strategies tables. Kept in its own collection of this
# database (live_strategy_notes, _id "<desk>|<acct>|<mkt>"), apart from the desks' state: the trading engine never reads
# it, so a note can change nothing a desk does. Only a key of the desk's own strategies is taken.
NOTE_MAX = 1000


def _desk_keys(desk: str) -> set:
    from app.services import premium_live
    d = premium_live.DESKS.get(desk)
    if d is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return {f"{p.acct}|{p.mkt}" for p in d.picks}


@router.get("/live/notes/{desk}")
async def live_notes(desk: str, _user: dict = Depends(get_current_user)):
    _desk_keys(desk)
    db = _database()
    if db is None:
        return {"notes": {}, "max": NOTE_MAX, "configured": False}
    rows = await db.live_strategy_notes.find({"desk": desk}, {"key": 1, "text": 1, "at": 1}).to_list(1000)
    return {"notes": {r["key"]: {"text": r["text"], "at": r.get("at")} for r in rows if r.get("key") and r.get("text")},
            "max": NOTE_MAX, "configured": True}


@router.post("/live/notes/{desk}")
async def live_note_set(desk: str, payload: dict = Body(...), _user: dict = Depends(get_current_user)):
    keys = _desk_keys(desk)
    key, text = str(payload.get("key") or ""), payload.get("text")
    if key not in keys:
        return {"ok": False, "why": f"{key!r} is not one of this desk's strategies"}
    if text is not None and not isinstance(text, str):
        return {"ok": False, "why": "a note is text"}
    text = (text or "").strip()
    if len(text) > NOTE_MAX:
        return {"ok": False, "why": f"a note is at most {NOTE_MAX} characters"}
    db = _database()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    _id = f"{desk}|{key}"
    if not text:                                         # an empty note removes it
        await db.live_strategy_notes.delete_one({"_id": _id})
        return {"ok": True, "key": key, "text": "", "at": None}
    at = time.time()
    await db.live_strategy_notes.update_one({"_id": _id}, {"$set": {"desk": desk, "key": key, "text": text, "at": at}},
                                            upsert=True)
    return {"ok": True, "key": key, "text": text, "at": at}


# -- the Version 2 entry switches (2 Dec 2026) ------------------------------------------------------------------------
# Five collections paper trade on the desk with entry switches - the three Version 2 lists, the YouTube 50 gold
# strategies (4 Dec 2026), the YouTube 100 gold strategies (6 Dec 2026) and the gold scalping list (10 Dec 2026) - each with a master switch and one switch per strategy, kept as one
# premium_meta document each: {"master": {"off": [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}} (epoch
# seconds). The desk's cycle drops a NEW entry whose time falls inside an off window of the master switch or of its own
# (cycle._v2_gate / _ycg2_gate / _yci2_gate / _yg50_gate / _yg100_gate / _ygs_gate); recorded trades always keep their stops, targets and forced
# exits, so switching off never closes or abandons a position. Paper only: nothing here reaches a broker.
V2_CONTROLS = {
    "v2": ("v2_controls", "youtube_v2", "Version 2 - the 100-channel Indian list"),
    "ycg2": ("ycg2_controls", "youtube_gold_v2", "Gold Version 2 - the 100-channel gold list"),
    "yci2": ("yci2_controls", "youtube_index_v2", "Index option buying Version 2"),
    "yg50": ("yg50_controls", "youtube_gold_50", "YouTube 50 gold strategies"),
    "yg100": ("yg100_controls", "youtube_gold_100", "YouTube 100 gold strategies"),
    "ygs": ("ygs_controls", "youtube_gold_scalp", "Gold scalping list (Version 2)"),
}


def _open_window(w: dict | None) -> bool:
    return any(x[1] is None for x in ((w or {}).get("off") or []))


async def _v2_controls_view(db, kind: str) -> dict:
    doc_id, source, label = V2_CONTROLS[kind]
    doc = await db.premium_meta.find_one({"_id": doc_id}) or {}
    sids = sorted(r["_id"] for r in await db.premium_accounts.find({"source": source}, {"_id": 1}).to_list(2000))
    books = doc.get("books") or {}
    return {"kind": kind, "source": source, "label": label, "configured": True,
            "master": {"on": not _open_window(doc.get("master")), "off": (doc.get("master") or {}).get("off") or []},
            "books": {s: {"on": not _open_window(books.get(s)), "off": (books.get(s) or {}).get("off") or []} for s in sids},
            "log": (doc.get("log") or [])[-50:]}


_VERSIONS_DIR = os.getenv("FNV_OUT", "/data/intraday/fno_versions")
_VERSIONS_FILE = re.compile(r"(?:status|[ov]_(?:now|hist|t[0-9]{1,3}))\.bin")


@router.get("/live-versions/{name}")
def live_versions(name: str, user: dict = Depends(get_current_user)):
    """One of the job's own files, by its exact name; nothing else in that folder or outside it can be asked for."""
    path = os.path.join(_VERSIONS_DIR, name)
    if not _VERSIONS_FILE.fullmatch(name) or not os.path.isfile(path):
        raise HTTPException(404, "Not written yet")
    return FileResponse(path, media_type="application/octet-stream")


@router.get("/version2/controls/{kind}")
async def v2_controls(kind: str, _user: dict = Depends(get_current_user)):
    if kind not in V2_CONTROLS:
        raise HTTPException(status_code=404, detail="Not Found")
    db = _database()
    if db is None:
        return {"kind": kind, "configured": False}
    return await _v2_controls_view(db, kind)


@router.post("/version2/controls/{kind}")
async def v2_controls_set(kind: str, payload: dict = Body(...), user: dict = Depends(get_current_user)):
    """{"sid": null for the master switch or one strategy's id, "on": true | false}: OFF opens an off window from now,
    ON closes the open one now. Setting a switch to the state it already has changes nothing."""
    if kind not in V2_CONTROLS:
        raise HTTPException(status_code=404, detail="Not Found")
    on = payload.get("on")
    if not isinstance(on, bool):
        return {"ok": False, "why": "'on' must be true or false"}
    db = _database()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    doc_id, source, _ = V2_CONTROLS[kind]
    sid = payload.get("sid")
    if sid is not None:
        sid = str(sid)
        if not await db.premium_accounts.find_one({"_id": sid, "source": source}, {"_id": 1}):
            return {"ok": False, "why": f"{sid!r} is not one of this collection's strategies"}
    path = "master" if sid is None else f"books.{sid}"
    doc = await db.premium_meta.find_one({"_id": doc_id}) or {}
    cur = doc.get("master") if sid is None else (doc.get("books") or {}).get(sid)
    wins = [list(w) for w in ((cur or {}).get("off") or [])]
    now = int(time.time())
    changed = False
    if not on and not _open_window(cur):
        wins.append([now, None])
        changed = True
    elif on and _open_window(cur):
        wins = [[w[0], now] if w[1] is None else w for w in wins]
        changed = True
    if changed:
        u = user if isinstance(user, dict) else {}
        who = str(u.get("email") or u.get("id") or "user")[:80]
        await db.premium_meta.update_one({"_id": doc_id}, {"$set": {f"{path}.off": wins},
                                                           "$push": {"log": {"t": now, "sid": sid, "on": on, "by": who}}},
                                         upsert=True)
    return {"ok": True, "changed": changed, **(await _v2_controls_view(db, kind))}


# Delta Exchange Live Trading -> P&L & Activity Tracker (5 Dec 2026): read only (GET routes; it writes only its own
# dtk_ collections). Mounted here so it sits under premium-paper/live (never cached at the door). A fault there must never
# break these routes or the desks' start.
try:
    from app.api.routes.delta_tracker import router as _tracker_router
    router.include_router(_tracker_router)
except Exception:  # noqa: BLE001
    logger.exception("the Delta P&L tracker's routes are not mounted")


# Delta Exchange Live Trading -> Delta Options Trading (13 Dec 2026): the two real-money option desks' routes, under
# premium-paper/live/options (never cached at the door). A fault there must never break these routes or the desks' start.
try:
    from app.api.routes.delta_options import router as _options_router
    router.include_router(_options_router)
except Exception:  # noqa: BLE001
    logger.exception("the Delta options desks' routes are not mounted")
