"""Fundamentally Strong Bull-Run Stocks, a submodule of Fundamental Rating. Mounted inside the fundamentals router,
so every path is /api/fundamentals/bull-run/... ; Main Control's "bull_run" switch owns that prefix.

  GET  /summary                 dashboard cards, distributions, top lists, sector table, run status
  GET  /table?tab=&q=&...       one tab of the leaderboard (filters, sort, page)
  GET  /facets                  filter values, tabs, columns
  GET  /export?fmt=csv|xlsx     the current view as a file (cols= picks the columns; b64=1 wraps it in JSON)
  GET  /stock/{symbol}          the stock page
  GET  /events?days=            what changed (new qualifications, stage moves, upgrades...)
  GET  /record                  the live record of every qualification since the first run
  GET  /backtest                the 2016-2026 backtest of the price rules (research/bull_run_2026_12)
  GET  /paper                   the paper book: Rs 10 lakh per qualified stock, stop -10%, half at +10%, rest at +20%
  GET  /config  POST /config    weights and qualification thresholds (saving re-scores every stock)
  POST /refresh                 run now (in the background); GET /status for progress
  GET/POST/DELETE /watchlist
"""

from __future__ import annotations

import asyncio
import logging
import os

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import Response

from app.api.deps import get_current_user
from app.services.bull_run import engine as E
from app.services.bull_run import query as Q
from app.services.bull_run import score as S

router = APIRouter(prefix="/bull-run", tags=["bull-run"])
logger = logging.getLogger("bull_run.routes")
_task: asyncio.Task | None = None


async def _start_loop() -> None:
    if os.getenv("BULL_RUN_ENABLED", "1") == "0":
        logger.info("Bull-Run loop disabled (BULL_RUN_ENABLED=0)")
        return
    try:
        asyncio.create_task(E.loop())
        from app.services.bull_run import paper
        asyncio.create_task(paper.loop())
    except Exception:                                    # a startup hook must never raise
        logger.exception("Bull-Run loop failed to start")


router.add_event_handler("startup", _start_loop)


def _filters(cap, sector, industry, index, stages, rating, risk, max_risk, min_overall, min_fund, min_bull, min_liq,
             universe) -> dict:
    return {k: v for k, v in dict(cap=cap, sector=sector, industry=industry, index=index, stages=stages, rating=rating,
                                  risk=risk, max_risk=max_risk, min_overall=min_overall, min_fund=min_fund,
                                  min_bull=min_bull, min_liq=min_liq, universe=universe).items() if v not in (None, "")}


@router.get("/summary")
async def summary(_u: dict = Depends(get_current_user)):
    doc = await E.meta.find_one({"_id": "summary"}) or {}
    doc.pop("_id", None)
    st = await E.meta.find_one({"_id": "status"}, {"sectors": 0}) or {}
    st.pop("_id", None)
    cfg = await E.config()
    rec = await Q.record()
    rec.pop("episodes", None)
    return {**doc, "status": st, "running": E.state["running"], "phase": E.state["phase"],
            "weights": cfg["weights"], "thresholds": cfg["thresholds"], "record": rec,
            "labels": S.CATEGORY_LABELS}


@router.get("/table")
async def table(tab: str = "qualified", q: str | None = None, sort: str | None = None, desc: bool = True,
                page: int = Query(0, ge=0), size: int = Query(50, ge=1, le=500), cap: str | None = None,
                sector: str | None = None, industry: str | None = None, index: str | None = None,
                stages: str | None = None, rating: str | None = None, risk: str | None = None,
                max_risk: str | None = None, min_overall: float | None = None, min_fund: float | None = None,
                min_bull: float | None = None, min_liq: float | None = None, universe: str = "strong",
                _u: dict = Depends(get_current_user)):
    f = _filters(cap, sector, industry, index, stages, rating, risk, max_risk, min_overall, min_fund, min_bull, min_liq,
                 universe)
    return await Q.table(tab, q, f, sort, desc, page, size)


@router.get("/facets")
async def facets(_u: dict = Depends(get_current_user)):
    return await Q.facets()


@router.get("/export")
async def export(tab: str = "qualified", fmt: str = "csv", cols: str = "", q: str | None = None, sort: str | None = None,
                 desc: bool = True, cap: str | None = None, sector: str | None = None, industry: str | None = None,
                 index: str | None = None, stages: str | None = None, rating: str | None = None,
                 risk: str | None = None, max_risk: str | None = None, min_overall: float | None = None,
                 min_fund: float | None = None, min_bull: float | None = None, min_liq: float | None = None,
                 universe: str = "strong", b64: bool = False, _u: dict = Depends(get_current_user)):
    f = _filters(cap, sector, industry, index, stages, rating, risk, max_risk, min_overall, min_fund, min_bull, min_liq,
                 universe)
    body, name, ctype = await Q.export(tab, q, f, sort, desc, [c for c in cols.split(",") if c], "xlsx" if fmt == "xlsx" else "csv")
    if b64:
        # The site's API proxy re-reads every non-streaming response as text and forwards only its type, which would
        # corrupt an .xlsx and drop the file name. Base64 inside JSON survives any proxy; the page rebuilds the file.
        import base64
        return {"name": name, "type": ctype, "size": len(body), "data": base64.b64encode(body).decode("ascii")}
    return Response(content=body, media_type=ctype, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/stock/{symbol}")
async def stock(symbol: str, _u: dict = Depends(get_current_user)):
    out = await Q.stock(symbol)
    if out is None:
        raise HTTPException(404, f"{symbol.upper()} is not in the Bull-Run table (not listed, or not priced yet)")
    return out


@router.get("/events")
async def events(days: int = Query(30, ge=1, le=400), kind: str | None = None, _u: dict = Depends(get_current_user)):
    from datetime import date, timedelta
    flt: dict = {"day": {"$gte": (date.today() - timedelta(days=days)).isoformat()}}
    if kind:
        flt["kind"] = kind
    out = [e async for e in E.events.find(flt, {"_id": 0}).sort([("day", -1), ("kind", 1)]).limit(1500)]
    return {"events": out}


@router.get("/record")
async def record(_u: dict = Depends(get_current_user)):
    return await Q.record()


@router.get("/backtest")
async def backtest(_u: dict = Depends(get_current_user)):
    return E.backtest()


@router.get("/paper")
async def paper_book(_u: dict = Depends(get_current_user)):
    """The paper book: Rs 10 lakh per qualified stock, stop -10%, half at +10%, the rest at +20%."""
    from app.services.bull_run import paper
    return await paper.book()


@router.get("/config")
async def get_config(_u: dict = Depends(get_current_user)):
    cfg = await E.config()
    return {**cfg, "defaults": {"weights": S.DEFAULT_WEIGHTS, "thresholds": S.DEFAULT_THRESHOLDS},
            "labels": S.CATEGORY_LABELS, "fund_keys": S.FUND_KEYS, "tech_keys": S.TECH_KEYS}


@router.post("/config")
async def set_config(payload: dict = Body(...), _u: dict = Depends(get_current_user)):
    from datetime import datetime, timezone
    w, err = S.validate_weights(payload.get("weights") or S.DEFAULT_WEIGHTS)
    if err:
        raise HTTPException(400, err)
    t, err = S.validate_thresholds(payload.get("thresholds") or {})
    if err:
        raise HTTPException(400, err)
    await E.meta.replace_one({"_id": "config"}, {"_id": "config", "weights": w, "thresholds": t,
                                                 "updated_at": datetime.now(timezone.utc)}, upsert=True)
    started = _kick("settings changed")
    return {"weights": w, "thresholds": t, "rescoring": started}


def _kick(reason: str) -> bool:
    global _task
    if E.state["running"] or (_task and not _task.done()):
        return False
    _task = asyncio.create_task(E.run(force=True, reason=reason))
    return True


@router.post("/refresh")
async def refresh(_u: dict = Depends(get_current_user)):
    started = _kick("manual refresh")
    return {"started": started, "running": True, "phase": E.state["phase"]}


@router.get("/status")
async def status(_u: dict = Depends(get_current_user)):
    st = await E.meta.find_one({"_id": "status"}, {"sectors": 0}) or {}
    st.pop("_id", None)
    return {**st, "running": E.state["running"], "phase": E.state["phase"], "started": E.state["started"],
            "last_error": E.state["last_error"] or st.get("last_error")}


@router.get("/watchlist")
async def get_watchlist(_u: dict = Depends(get_current_user)):
    return {"items": [d async for d in E.watchlist.find({}).sort("added_at", -1)]}


@router.post("/watchlist")
async def add_watch(payload: dict = Body(...), _u: dict = Depends(get_current_user)):
    from datetime import datetime, timezone
    sym = str(payload.get("symbol") or "").upper().strip()
    if not sym:
        raise HTTPException(400, "symbol is required")
    row = await E.rows.find_one({"_id": sym}, {"close": 1, "overall": 1, "stage": 1})
    if not row:
        raise HTTPException(404, f"{sym} is not in the table")
    await E.watchlist.update_one({"_id": sym}, {"$set": {"note": (payload.get("note") or "")[:300]},
                                                "$setOnInsert": {"added_at": datetime.now(timezone.utc),
                                                                 "added_px": row.get("close"),
                                                                 "added_overall": row.get("overall"),
                                                                 "added_stage": row.get("stage")}}, upsert=True)
    return {"ok": True, "symbol": sym}


@router.delete("/watchlist/{symbol}")
async def del_watch(symbol: str, _u: dict = Depends(get_current_user)):
    await E.watchlist.delete_one({"_id": symbol.upper().strip()})
    return {"ok": True}
