"""News-Based Intraday Trading API - /api/news-intraday. PAPER ONLY.

Reads come from this module's own database and the engine's memory: no GET calls the broker or
NSE. Writes change only this module's versioned settings, or close this module's PAPER positions
(the emergency square-off). The module has no order client: nothing here can reach a live order.

Main Control (key "news_intraday") gates the whole prefix: while the module is OFF its settings
writes are refused and the emergency square-off - an exit - is still served.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.api.deps import get_current_user
from app.services.news_intraday import (analytics, classify, collector, config, data, engine, indicators, ledger,
                                        store, strategies)
from app.services.news_intraday import settings as nsettings

router = APIRouter(prefix="/api/news-intraday", tags=["news-intraday"])

_SYM = re.compile(r"^[A-Z0-9&\-_.]{1,30}$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID = re.compile(r"^[A-Za-z0-9:_\-|.&]{1,200}$")
_WORD = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")
_TEXT = re.compile(r"^[A-Za-z0-9 &\-_.,()/]{1,60}$")
ACTOR = "owner (app user)"

EVENT_LIST_PROJ = {
    "symbol": 1, "company": 1, "sector": 1, "sector_index": 1, "headline": 1, "source": 1, "url": 1,
    "disseminated_at": 1, "published_at": 1, "first_received_at": 1, "processed_at": 1, "classified_at": 1,
    "ingestion_latency_s": 1, "processing_latency_s": 1, "timing": 1, "session_day": 1, "status": 1,
    "tradeable": 1, "tier": 1, "group_id": 1, "duplicate_of": 1, "group_status": 1, "price_at_detection": 1,
    "price_source": 1, "direction_label": 1, "received_via": 1, "announcement_id": 1, "corrects_group": 1,
    "classification.category": 1, "classification.direction": 1, "classification.direction_label": 1,
    "classification.strength": 1, "classification.clarity": 1, "classification.materiality": 1,
    "classification.unexpectedness": 1, "classification.evidence": 1, "classification.figures": 1,
    "classification.correction": 1, "classification.method": 1, "classification.scheduled": 1,
    "classification.notes": 1, "classification.confidence": 1,
    "score_at_receipt.total": 1, "score_at_receipt.class": 1, "score_at_receipt.parts": 1,
    "score_at_receipt.freshness_label": 1, "score_at_receipt.expired": 1,
    "ai.model": 1, "ai.valid": 1, "ai.prompt_version": 1, "ai.source": 1,
}
POSITION_LIST_PROJ = {"evidence": 0, "sizing": 0, "entry_fill": 0, "exit_fill": 0, "charges_breakdown": 0}


def _j(x):
    """JSON-safe: datetimes -> ISO strings, sets/tuples -> lists, ObjectId -> str, recursively."""
    if isinstance(x, dict):
        return {str(k): _j(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_j(v) for v in x]
    if isinstance(x, datetime):
        return (x if x.tzinfo else x.replace(tzinfo=timezone.utc)).isoformat()
    if isinstance(x, date):
        return x.isoformat()
    if type(x).__name__ == "ObjectId":
        return str(x)
    if isinstance(x, float) and x != x:      # NaN
        return None
    return x


def _need_store() -> None:
    if not store.available():
        raise HTTPException(503, "News-Based Intraday Trading is not enabled on this server "
                                 "(its database, FACTORY_MONGO_URL, is not configured)")


def _today() -> str:
    return datetime.now(config.IST).date().isoformat()


def _day(v: str | None, default_today: bool = True) -> str | None:
    if v in (None, ""):
        return _today() if default_today else None
    if not _DAY.match(v):
        raise HTTPException(400, "a date is YYYY-MM-DD")
    return v


def _sym(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    s = v.strip().upper()
    if not _SYM.match(s):
        raise HTTPException(400, "bad symbol")
    return s


def _sid(v: str | None, allow_module: bool = False) -> str | None:
    if v in (None, ""):
        return None
    if v in config.BY_ID or (allow_module and v == nsettings.MODULE):
        return v
    raise HTTPException(404, "unknown strategy")


def _word(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    if not _WORD.match(v):
        raise HTTPException(400, "bad filter value")
    return v


def _text(v: str | None) -> str | None:
    if v in (None, ""):
        return None
    if not _TEXT.match(v):
        raise HTTPException(400, "bad filter value")
    return v


async def _module_state() -> str:
    try:
        from app.services import desk_switches
        return await desk_switches.state(config.MODULE_KEY)
    except Exception:  # noqa: BLE001
        return "UNKNOWN"


async def _health() -> dict:
    """The engine's live state when this process runs it, else its last heartbeat."""
    if engine.st.get("leader"):
        return engine.snapshot(datetime.now(timezone.utc))
    d = await store.coll(store.HEALTH).find_one({"_id": "engine"})
    return d or {}


def _age_min(d) -> float | None:
    if not isinstance(d, datetime):
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - d).total_seconds() / 60.0, 1)


def _strategy_meta() -> list[dict]:
    return [{"id": s["id"], "name": s["name"], "short": s["short"], "sides": list(s["sides"]),
             "timeframe": s["timeframe"], "version": s["version"], "summary": s["summary"]} for s in config.STRATEGIES]


# ── overview ────────────────────────────────────────────────────────────────────────

@router.get("/overview")
async def overview(_u: dict = Depends(get_current_user)):
    _need_store()
    now = datetime.now(timezone.utc)
    today = _today()
    summ = await ledger.summary(now)
    cfgs = await nsettings.current_all()
    rows = summ["strategies"]
    for r in rows:
        r["enabled"] = bool(cfgs.get(r["strategy_id"], {}).get("enabled", True))
    live = await ledger.live_positions()
    by_sym: dict[str, list[dict]] = {}
    for p in live:
        by_sym.setdefault(p["symbol"], []).append(p)
    overlap = [{"symbol": s, "strategies": sorted({p["strategy_id"] for p in ps}),
                "notional": round(sum(float(p.get("notional") or 0) for p in ps), 2),
                "sides": sorted({p["side"] for p in ps})}
               for s, ps in by_sym.items() if len({p["strategy_id"] for p in ps}) > 1]
    # today's entries that shared one news item across strategies
    shared: dict[str, set] = {}
    async for p in store.coll(store.POSITIONS).find({"opened_on": today}, {"group_id": 1, "strategy_id": 1}):
        shared.setdefault(p.get("group_id") or "", set()).add(p["strategy_id"])
    latest = [e async for e in store.coll(store.EVENTS).find(
        {"duplicate_of": None}, EVENT_LIST_PROJ).sort("first_received_at", -1).limit(8)]
    h = await _health()
    # today's announcements by sentiment and impact (duplicates left out)
    news_today = {"total": 0, "positive": 0, "negative": 0, "neutral": 0, "uncertain": 0, "high_impact": 0,
                  "tradeable": 0}
    async for g in store.coll(store.EVENTS).aggregate([
            {"$match": {"session_day": today, "duplicate_of": None}},
            {"$group": {"_id": "$classification.direction", "n": {"$sum": 1},
                        "hi": {"$sum": {"$cond": [{"$gte": ["$score_at_receipt.total", 80]}, 1, 0]}},
                        "tr": {"$sum": {"$cond": [{"$eq": ["$tradeable", True]}, 1, 0]}}}}]):
        k = {1: "positive", -1: "negative", 0: "neutral"}.get(g["_id"], "uncertain")
        news_today[k] += int(g["n"])
        news_today["total"] += int(g["n"])
        news_today["high_impact"] += int(g["hi"])
        news_today["tradeable"] += int(g["tr"])
    tot_init = sum(r["initial_capital"] for r in rows)
    totals = {k: round(sum(float(r.get(k) or 0) for r in rows), 2)
              for k in ("equity", "realized", "unrealized", "today_pnl", "today_realized", "today_unrealized",
                        "deployed", "available_cash", "charges", "net_pnl", "gross_pnl")}
    totals.update(initial_capital=tot_init, trades=sum(r["trades"] for r in rows),
                  open_positions=sum(r["open_positions"] for r in rows),
                  trades_today=sum(r["trades_today"] for r in rows),
                  return_pct=round((totals["equity"] - tot_init) / tot_init * 100, 4) if tot_init else None)
    return _j({
        "paper_only": True, "module_state": await _module_state(),
        "entries_paused": bool(cfgs.get(nsettings.MODULE, {}).get("pause_entries")),
        "strategies": rows, "totals": totals, "overlap_open": overlap,
        "overlap_today": [{"group_id": g, "strategies": sorted(s)} for g, s in shared.items() if g and len(s) > 1],
        "failed_exits": sum(1 for p in live if p.get("status") == "EXIT_FAILED"),
        "latest_news": [{**e, "age_min": _age_min(e.get("disseminated_at"))} for e in latest],
        "funnel": await analytics.funnel(today), "news_today": news_today, "schedule": config.SCHEDULE, "today": today,
        "stream": h.get("stream"), "data": h.get("data"), "tier_b_watched": h.get("tier_b_watched"),
        "market": engine.st.get("market") or h.get("market"),
        "engine": {k: h.get(k) for k in ("at", "leader", "module_state", "draining", "cycle_ms", "last_scan_at",
                                         "last_scan_ms", "scans_today", "entries_today", "last_entry_at",
                                         "pending_entries")},
        "collector": (h.get("collector") or {}).get("stats"), "ai": h.get("ai"),
        "alerts": (h.get("alerts") or [])[-10:], "min_trades": summ["strategies"][0]["min_trades"] if rows else 30,
        "strategy_meta": _strategy_meta(),
    })


@router.get("/market")
async def market_now(_u: dict = Depends(get_current_user)):
    """The market picture from the shared stream's closed bars (no request is made)."""
    from app.services.news_intraday import market
    try:
        return _j(await market.context(datetime.now(timezone.utc)))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"market data unavailable: {type(exc).__name__}") from None


# ── live news feed ──────────────────────────────────────────────────────────────────

@router.get("/news")
async def news(day: str | None = None, status: str | None = None, category: str | None = None,
               direction: str | None = None, symbol: str | None = None, min_score: float | None = None,
               tradeable: bool | None = None, duplicates: bool = False, q: str | None = None,
               limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0, le=100000),
               _u: dict = Depends(get_current_user)):
    _need_store()
    f: dict = {}
    d = _day(day, default_today=False)
    if d:
        f["session_day"] = d
    if status:
        f["status"] = _word(status)
    elif not duplicates:
        f["duplicate_of"] = None
    if category:
        f["classification.category"] = _word(category)
    if direction in ("1", "-1", "0"):
        f["classification.direction"] = int(direction)
    elif direction == "unclear":
        f["classification.direction"] = None
    if symbol:
        f["symbol"] = _sym(symbol)
    if min_score is not None:
        f["score_at_receipt.total"] = {"$gte": float(min_score)}
    if tradeable is not None:
        f["tradeable"] = tradeable
    if q:
        f["headline"] = {"$regex": re.escape(q.strip()[:60]), "$options": "i"}
    c = store.coll(store.EVENTS)
    items = [e async for e in c.find(f, EVENT_LIST_PROJ).sort("first_received_at", -1).skip(skip).limit(limit)]
    await _join_scan(items)
    for e in items:
        e["age_min"] = _age_min(e.get("disseminated_at"))
        e["age_bucket"] = config.age_bucket(e["age_min"])
    counts: dict[str, int] = {}
    if d:
        async for g in c.aggregate([{"$match": {"session_day": d}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
            counts[str(g["_id"])] = int(g["n"])
    return _j({"items": items, "counts": counts, "day": d, "sources": collector.SOURCES,
               "note": "NSE exchange filings, collected automatically. The manually entered News & Events module "
                       "is a separate, manual record and is NOT part of this feed."})


_CONFIRMED = ("BUY_CONFIRMED", "SHORT_CONFIRMED")


async def _join_scan(items: list[dict]) -> None:
    """What the scanner and the accounts made of each announcement: two queries for the page,
    not one per row. `price_now` is the last CLOSED 5-minute bar the scanner read."""
    keys = list({f"{e.get('session_day')}:{e.get('symbol')}:{e.get('group_id')}" for e in items if e.get("group_id")})
    groups = list({e.get("group_id") for e in items if e.get("group_id")})
    cands: dict[str, dict] = {}
    if keys:
        async for x in store.coll(store.CANDIDATES).find(
                {"_id": {"$in": keys}}, {"decisions": 1, "snapshot.c": 1, "snapshot.rvol": 1, "status": 1, "last_eval_at": 1}):
            cands[x["_id"]] = x
    traded: dict[str, list[dict]] = {}
    if groups:
        async for p in store.coll(store.POSITIONS).find({"group_id": {"$in": groups}},
                                                          {"group_id": 1, "strategy_id": 1, "status": 1, "side": 1}):
            traded.setdefault(p["group_id"], []).append({"strategy_id": p["strategy_id"], "status": p["status"],
                                                         "side": p.get("side")})
    for e in items:
        x = cands.get(f"{e.get('session_day')}:{e.get('symbol')}:{e.get('group_id')}")
        decs = (x or {}).get("decisions") or {}
        techs = [d.get("tech_score") for d in decs.values() if isinstance(d.get("tech_score"), (int, float))]
        snap = (x or {}).get("snapshot") or {}
        now_px, det = snap.get("c"), e.get("price_at_detection")
        e["scan"] = {
            "candidate": x is not None, "status": (x or {}).get("status"), "last_eval_at": (x or {}).get("last_eval_at"),
            "price_now": now_px, "rvol": snap.get("rvol"), "tech_score": max(techs) if techs else None,
            "change_since_detection_pct": (round((now_px / det - 1) * 100, 3)
                                           if isinstance(now_px, (int, float)) and isinstance(det, (int, float)) and det
                                           else None),
            "eligible": sorted(k for k, d in decs.items() if d.get("status") not in ("NOT_APPLICABLE", "OFF")),
            "confirmed": sorted(k for k, d in decs.items() if d.get("status") in _CONFIRMED),
            "traded": traded.get(e.get("group_id"), []),
        }


@router.get("/news/{event_id}")
async def news_item(event_id: str, _u: dict = Depends(get_current_user)):
    _need_store()
    if not _ID.match(event_id):
        raise HTTPException(400, "bad id")
    c = store.coll(store.EVENTS)
    ev = await c.find_one({"_id": event_id})
    if not ev:
        raise HTTPException(404, "no such announcement")
    group = [e async for e in c.find({"group_id": ev.get("group_id")}, EVENT_LIST_PROJ).sort("disseminated_at", 1).limit(50)]
    cands = [x async for x in store.coll(store.CANDIDATES).find({"group_id": ev.get("group_id")},
                                                                  {"decisions": 0}).limit(10)]
    pos = [p async for p in store.coll(store.POSITIONS).find(
        {"group_id": ev.get("group_id")}, {"strategy_id": 1, "symbol": 1, "side": 1, "status": 1, "qty": 1,
                                           "entry_price": 1, "exit_price": 1, "realized_pnl": 1, "unrealized_pnl": 1,
                                           "opened_at": 1, "closed_at": 1, "exit_reason": 1})]
    reaction = await store.coll(store.REACTIONS).find_one({"_id": event_id})
    ev["age_min"] = _age_min(ev.get("disseminated_at"))
    return _j({"event": ev, "group": group, "candidates": cands, "positions": pos, "reaction": reaction})


# ── confirmation scanner ────────────────────────────────────────────────────────────

@router.get("/scanner")
async def scanner(day: str | None = None, status: str | None = None, _u: dict = Depends(get_current_user)):
    _need_store()
    d = _day(day)
    f: dict = {"session": d}
    if status and status != "all":
        f["status"] = _word(status)
    items = [x async for x in store.coll(store.CANDIDATES).find(f)]
    items.sort(key=lambda x: -float((x.get("news_now") or {}).get("score") or x.get("news_score_at_receipt") or 0))
    h = await _health()
    return _j({"day": d, "items": items, "strategies": _strategy_meta(),
               "last_scan_at": engine.st.get("last_scan_at") or h.get("last_scan_at"),
               "market": engine.st.get("market") or h.get("market"),
               "status_labels": {**strategies.STATUS_LABEL, "OFF": "STRATEGY OFF"}})


@router.get("/scanner/{symbol}")
async def scanner_symbol(symbol: str, day: str | None = None, _u: dict = Depends(get_current_user)):
    _need_store()
    sym = _sym(symbol)
    d = _day(day)
    cands = [x async for x in store.coll(store.CANDIDATES).find({"session": d, "symbol": sym})]
    now = datetime.now(timezone.utc)
    bars = data.cached_bars(sym, now)
    day_bars = [b for b in bars if datetime.fromtimestamp(b[0], config.IST).date().isoformat() == d]
    tail = indicators.series_tail(bars, len(day_bars) or min(75, len(bars))) if bars else None
    events = [e async for e in store.coll(store.EVENTS).find(
        {"symbol": sym, "session_day": d, "duplicate_of": None}, EVENT_LIST_PROJ).sort("disseminated_at", 1)]
    pos = [p async for p in store.coll(store.POSITIONS).find({"symbol": sym, "opened_on": d}, POSITION_LIST_PROJ)]
    return _j({"symbol": sym, "day": d, "candidates": cands, "series": tail, "events": events, "positions": pos})


# ── leaderboard ─────────────────────────────────────────────────────────────────────

@router.get("/leaderboard")
async def leaderboard(_u: dict = Depends(get_current_user)):
    _need_store()
    summ = await ledger.summary(datetime.now(timezone.utc))
    cfgs = await nsettings.current_all()
    meta = {m["id"]: m for m in _strategy_meta()}
    rows = []
    for r in summ["strategies"]:
        c = cfgs.get(r["strategy_id"], {})
        rows.append({**r, "enabled": bool(c.get("enabled", True)), "settings_version": c.get("version"),
                     "summary": meta[r["strategy_id"]]["summary"], "timeframe": meta[r["strategy_id"]]["timeframe"]})
    return _j({"strategies": rows, "at": summ["at"], "rank_board": "news-intraday",
               "note": "Each strategy trades its own Rs 10,00,000 paper account. A strategy with fewer than "
                       f"{rows[0]['min_trades'] if rows else 30} closed trades is not judged: its numbers describe, they do not prove."})


# ── positions and trades ────────────────────────────────────────────────────────────

@router.get("/positions")
async def positions(strategy: str | None = None, _u: dict = Depends(get_current_user)):
    _need_store()
    sid = _sid(strategy)
    live = await ledger.live_positions(sid)
    for p in live:
        p.pop("evidence", None)
        p["holding_min"] = _age_min(p.get("opened_at"))
    return _j({"items": live, "paper_only": True})


@router.get("/trades")
async def trades(frm: str | None = Query(None, alias="from"), to: str | None = None, strategy: str | None = None,
                 symbol: str | None = None, side: str | None = None, category: str | None = None,
                 exit_reason: str | None = None, sector: str | None = None, sentiment: str | None = None,
                 min_news: float | None = Query(None, ge=0, le=100), min_tech: float | None = Query(None, ge=0, le=100),
                 outcome: str | None = None, full: bool = False,
                 limit: int = Query(500, ge=1, le=5000), skip: int = Query(0, ge=0, le=1000000),
                 _u: dict = Depends(get_current_user)):
    _need_store()
    f: dict = {"status": "CLOSED"}
    a, b = _day(frm, False), _day(to, False)
    if a or b:
        f["closed_on"] = {k: v for k, v in (("$gte", a), ("$lte", b)) if v}
    if strategy:
        f["strategy_id"] = _sid(strategy)
    if symbol:
        f["symbol"] = _sym(symbol)
    if side in ("BUY", "SELL"):
        f["side"] = side
    if category:
        f["category"] = _word(category)
    if exit_reason:
        f["exit_reason"] = _word(exit_reason)
    if sector:
        f["sector"] = _text(sector)
    if sentiment in ("positive", "negative"):
        f["evidence.news.classification.direction"] = 1 if sentiment == "positive" else -1
    if min_news is not None:
        f["news_score"] = {"$gte": min_news}
    if min_tech is not None:
        f["tech_score"] = {"$gte": min_tech}
    if outcome in ("profit", "loss"):
        f["realized_pnl"] = {"$gt": 0} if outcome == "profit" else {"$lte": 0}
    proj = None if full else POSITION_LIST_PROJ
    c = store.coll(store.POSITIONS)
    items = [p async for p in c.find(f, proj).sort("closed_at", -1).skip(skip).limit(limit)]
    total = await c.count_documents(f)
    sums = {"net": 0.0, "gross": 0.0, "charges": 0.0, "wins": 0}
    async for g in c.aggregate([{"$match": f}, {"$group": {
            "_id": None, "net": {"$sum": "$realized_pnl"}, "gross": {"$sum": "$gross_pnl"}, "charges": {"$sum": "$charges"},
            "wins": {"$sum": {"$cond": [{"$gt": ["$realized_pnl", 0]}, 1, 0]}}}}]):
        sums = {k: g.get(k) or 0 for k in ("net", "gross", "charges", "wins")}
    sectors = sorted(x for x in await c.distinct("sector", {"status": "CLOSED"}) if isinstance(x, str) and x)
    cats = sorted(x for x in await c.distinct("category", {"status": "CLOSED"}) if isinstance(x, str) and x)
    return _j({"items": items, "total": total, "sums": sums, "sectors": sectors, "categories": cats, "paper_only": True})


@router.get("/trades/{position_id}")
async def trade(position_id: str, _u: dict = Depends(get_current_user)):
    _need_store()
    if not _ID.match(position_id):
        raise HTTPException(400, "bad id")
    p = await store.coll(store.POSITIONS).find_one({"_id": position_id})
    if not p:
        raise HTTPException(404, "no such position")
    fills = [f async for f in store.coll(store.TRADES).find({"position_id": position_id}).sort("at", 1)]
    sig = await store.coll(store.SIGNALS).find_one({"_id": p.get("entry_key")})
    return _j({"position": p, "fills": fills, "signal": sig, "paper_only": True})


# ── rejected signals ────────────────────────────────────────────────────────────────

@router.get("/rejections")
async def rejections(day: str | None = None, strategy: str | None = None, code: str | None = None,
                     symbol: str | None = None, limit: int = Query(500, ge=1, le=5000),
                     _u: dict = Depends(get_current_user)):
    _need_store()
    d = _day(day, default_today=False)
    f: dict = {}
    if d:
        f["session"] = d
    if strategy:
        f["strategy_id"] = _sid(strategy)
    if code:
        f["code"] = _word(code)
    if symbol:
        f["symbol"] = _sym(symbol)
    c = store.coll(store.REJECTIONS)
    items = [r async for r in c.find(f).sort("last_seen", -1).limit(limit)]
    counts: dict[str, int] = {}
    async for g in c.aggregate([{"$match": f}, {"$group": {"_id": "$code", "n": {"$sum": 1}}}]):
        counts[str(g["_id"])] = int(g["n"])
    signals = [s async for s in store.coll(store.SIGNALS).find(
        {**({"session": d} if d else {}), **({"strategy_id": f["strategy_id"]} if "strategy_id" in f else {}),
         "status": {"$in": ["rejected", "expired", "duplicate"]}}).sort("decided_at", -1).limit(200)]
    return _j({"items": items, "counts": counts, "signals_refused_at_fill": signals,
               "note": "Setups that confirmed or triggered and were refused, with the reason. What a refused stock "
                       "did afterwards is shown for study only: it is hypothetical and never part of any account."})


# ── analytics ───────────────────────────────────────────────────────────────────────

@router.get("/analytics")
async def analytics_view(frm: str | None = Query(None, alias="from"), to: str | None = None,
                         strategy: str | None = None, _u: dict = Depends(get_current_user)):
    _need_store()
    a, b, sid = _day(frm, False), _day(to, False), _sid(strategy)
    return _j({"executed": await analytics.executed(a, b, sid), "reactions": await analytics.reactions(a, b),
               "missed": await analytics.missed(a, b, sid), "funnel_today": await analytics.funnel(_today()),
               "min_sample": analytics.MIN_SAMPLE})


@router.get("/daily")
async def daily(strategy: str | None = None, frm: str | None = Query(None, alias="from"), to: str | None = None,
                _u: dict = Depends(get_current_user)):
    _need_store()
    f: dict = {}
    if strategy:
        f["strategy_id"] = _sid(strategy)
    a, b = _day(frm, False), _day(to, False)
    if a or b:
        f["day"] = {k: v for k, v in (("$gte", a), ("$lte", b)) if v}
    rows = [r async for r in store.coll(store.DAILY).find(f).sort("day", 1).limit(20000)]
    return _j({"items": rows})


@router.get("/equity")
async def equity(strategy: str | None = None, _u: dict = Depends(get_current_user)):
    _need_store()
    f: dict = {}
    if strategy:
        f["strategy_id"] = _sid(strategy)
    rows = [r async for r in store.coll(store.EQUITY).find(f).sort("day", 1).limit(20000)]
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(r["strategy_id"], []).append({"day": r["day"], "equity": r["equity"], "net": r.get("net")})
    return _j({"initial_capital": config.INITIAL_CAPITAL, "series": out})


# ── settings ────────────────────────────────────────────────────────────────────────

@router.get("/settings")
async def get_settings(_u: dict = Depends(get_current_user)):
    _need_store()
    cfgs = await nsettings.current_all(fresh=True)
    out = []
    for s in config.STRATEGIES:
        c = cfgs[s["id"]]
        out.append({"strategy_id": s["id"], "name": s["name"], "summary": s["summary"], "sides": list(s["sides"]),
                    "enabled": bool(c.get("enabled", True)), "version": c.get("version"),
                    "params": c.get("params"), "risk": c.get("risk"), "gates": c.get("gates"),
                    "rule_version": c.get("rule_version") or s["version"], "created_at": c.get("created_at"),
                    "created_by": c.get("created_by"), "note": c.get("note"),
                    "defaults": nsettings.defaults(s["id"])})
    m = cfgs.get(nsettings.MODULE, {})
    return _j({"strategies": out, "module": {"pause_entries": bool(m.get("pause_entries")), "version": m.get("version")},
               "ranges": {k: list(v) for k, v in config.PARAM_RANGES.items()},
               "time_keys": {k: list(v) for k, v in config.TIME_KEYS.items()}, "bool_keys": sorted(config.BOOL_KEYS),
               "list_keys": sorted(config.LIST_KEYS), "categories": list(classify.CATEGORIES),
               "leverage_max": config.LEVERAGE_MAX, "paper_only": True,
               "notes": ["A change writes a new version and applies to entries decided after it; an open position "
                         "keeps the stop, target and size it opened with.",
                         "Leverage above 1x is used only when Angel's margin calculator confirms the lower margin for "
                         "that stock and size; otherwise the position is sized at 1x."]})


@router.get("/settings/{sid}/history")
async def settings_history(sid: str, _u: dict = Depends(get_current_user)):
    _need_store()
    return _j({"items": await nsettings.history(_sid(sid, allow_module=True))})


@router.post("/settings/{sid}")
async def set_settings(sid: str, body: dict = Body(...), _u: dict = Depends(get_current_user)):
    _need_store()
    s = _sid(sid)
    changes = body.get("changes")
    if not isinstance(changes, dict) or not changes:
        raise HTTPException(400, "send {changes: {params|risk|gates: {...}}}")
    try:
        doc = await nsettings.update(s, changes, ACTOR, body.get("note"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return _j({"ok": True, "version": doc["version"], "settings": doc})


@router.post("/strategies/{sid}/toggle")
async def toggle(sid: str, body: dict = Body(...), _u: dict = Depends(get_current_user)):
    _need_store()
    s = _sid(sid)
    if not isinstance(body.get("enabled"), bool):
        raise HTTPException(400, "send {enabled: true|false}")
    doc = await nsettings.update(s, {"enabled": body["enabled"]}, ACTOR,
                                 body.get("note") or ("switched ON" if body["enabled"] else "switched OFF"))
    return _j({"ok": True, "strategy_id": s, "enabled": doc["enabled"], "version": doc["version"],
               "note": "OFF stops this strategy's NEW entries; its open positions keep their stops, targets and "
                       "the 15:05 square-off."})


@router.post("/control")
async def control(body: dict = Body(...), _u: dict = Depends(get_current_user)):
    _need_store()
    if not isinstance(body.get("pause_entries"), bool):
        raise HTTPException(400, "send {pause_entries: true|false}")
    doc = await nsettings.update(nsettings.MODULE, {"pause_entries": body["pause_entries"]}, ACTOR, body.get("note"))
    return _j({"ok": True, "pause_entries": doc["pause_entries"], "version": doc["version"]})


@router.post("/emergency/square-off")
async def emergency_square_off(body: dict = Body(default={}), _u: dict = Depends(get_current_user)):
    """Close this module's PAPER positions now, against fresh quotes. A position without a fresh
    quote is retried by the engine every 5 seconds - never closed at an invented price."""
    _need_store()
    if (body or {}).get("confirm") != "SQUARE OFF":
        raise HTTPException(400, "send {confirm: \"SQUARE OFF\"} (and optionally strategy_id)")
    sid = _sid((body or {}).get("strategy_id"))
    return _j(await engine.emergency_square_off(sid, ACTOR))


# ── system health ───────────────────────────────────────────────────────────────────

@router.get("/health")
async def health(_u: dict = Depends(get_current_user)):
    out: dict = {"enabled": config.ENABLED, "store": store.available(), "paper_only": True,
                 "module_state": await _module_state(), "sources": collector.SOURCES}
    if not store.available():
        return _j(out)
    h = await _health()
    today = _today()
    ev = store.coll(store.EVENTS)
    lease = await store.coll(store.HEALTH).find_one({"_id": "leader"})
    report = await store.coll(store.HEALTH).find_one({"_id": "report"})
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    last_ev = await ev.find_one({}, {"first_received_at": 1, "symbol": 1, "headline": 1}, sort=[("first_received_at", -1)])
    cands = store.coll(store.CANDIDATES)
    last_bar = await cands.find_one({"session": today, "last_bar_t": {"$ne": None}}, {"last_bar_t": 1, "symbol": 1},
                                    sort=[("last_bar_t", -1)])
    last_eval = await cands.find_one({"session": today, "last_eval_at": {"$ne": None}}, {"last_eval_at": 1},
                                     sort=[("last_eval_at", -1)])
    last_mark = await store.coll(store.POSITIONS).find_one({"status": {"$in": ["OPEN", "EXIT_FAILED"]}, "ltp_at": {"$ne": None}},
                                                           {"ltp_at": 1, "symbol": 1}, sort=[("ltp_at", -1)])
    by_status = {str(g["_id"]): int(g["n"]) async for g in ev.aggregate(
        [{"$match": {"session_day": today}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    out.update({
        "freshness": {"last_bar_t": (last_bar or {}).get("last_bar_t"), "last_bar_symbol": (last_bar or {}).get("symbol"),
                      "last_eval_at": (last_eval or {}).get("last_eval_at"),
                      "last_mark_at": (last_mark or {}).get("ltp_at"), "last_mark_symbol": (last_mark or {}).get("symbol")},
        "events_by_status_today": by_status,
        "failed_exits": await store.coll(store.POSITIONS).count_documents({"status": "EXIT_FAILED"}),
        "engine": h, "lease": lease, "last_report": report, "indexes_ready": await store.ensure_indexes(),
        "counts": {"announcements_today": await ev.count_documents({"session_day": today}),
                   "announcements_24h": await ev.count_documents({"first_received_at": {"$gte": since}}),
                   "candidates_today": await store.coll(store.CANDIDATES).count_documents({"session": today}),
                   "positions_open": await ledger.open_count(),
                   "positions_total": await store.coll(store.POSITIONS).count_documents({})},
        "last_announcement": last_ev,
        "schedule": config.SCHEDULE,
        "limits": {"tier_b_max": config.TIER_B_MAX, "quote_max_age_s": config.QUOTE_MAX_AGE_S,
                   "poll_session_s": config.POLL_SESSION_S, "poll_off_hours_s": config.POLL_OFF_HOURS_S,
                   "ai_daily_max": config.AI_DAILY_MAX},
    })
    return _j(out)


@router.get("/sources")
async def sources(_u: dict = Depends(get_current_user)):
    return _j({"sources": collector.SOURCES, "collector": collector.describe()["stats"]})
