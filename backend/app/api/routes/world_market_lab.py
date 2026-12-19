"""BTC Strategy Lab & Paper Trading - World Market Info's paper-trading tab. /api/wmi/lab/...

Reads are open like the rest of the module. Every change (settings, a strategy's ON/OFF, emergency close, resume)
needs the module's write key (X-WMI-Key) and is audited. Changes are written to the lab's settings or command
collection; the engine (its own container) applies them within seconds. PAPER ONLY: nothing here, and nothing the
engine runs, can reach an order, an account or a credential."""

from __future__ import annotations

import time
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query

from app.api.deps import get_current_user
from app.services.world_market import store
from app.services.world_market.access import check as check_key
from app.services.world_market.lab import config as C
from app.services.world_market.lab import views as V
from app.services.world_market.lab.risk import clamp_settings

router = APIRouter(prefix="/lab", tags=["world-market-info-lab"])


def _j(x):
    if isinstance(x, dict):
        return {str(k): _j(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_j(v) for v in x]
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, float) and x != x:
        return None
    if type(x).__name__ == "ObjectId":
        return str(x)
    return x


def _db():
    db = store.adb()
    if db is None:
        raise HTTPException(503, "World Market Info's database is not configured on this server (FACTORY_MONGO_URL)")
    return db


async def _need_key(db, key: str | None):
    ok, why = await check_key(db, key)
    if not ok:
        raise HTTPException(403, why)


async def _audit(db, action: str, target: str, detail: dict | None = None):
    await store.col(db, "audit").insert_one({"t": time.time(), "actor": "owner (write key)", "action": f"lab_{action}",
                                             "target": target, "detail": detail or {}})


# ----------------------------------------------------------------------------------------------------- reads
@router.get("/overview")
async def overview(_user: dict = Depends(get_current_user)):
    return _j(await V.overview(_db()))


@router.get("/market")
async def market(hours: int = 48, _user: dict = Depends(get_current_user)):
    return _j(await V.market(_db(), hours))


@router.get("/research")
async def research(_user: dict = Depends(get_current_user)):
    return _j(await V.research(_db()))


@router.get("/strategies")
async def strategies(_user: dict = Depends(get_current_user)):
    return _j(await V.strategies(_db()))


@router.get("/strategies/{key}")
async def strategy(key: str, _user: dict = Depends(get_current_user)):
    d = await V.strategy(_db(), key[:40])
    if not d:
        raise HTTPException(404, "no such strategy version")
    return _j(d)


@router.get("/board")
async def board(_user: dict = Depends(get_current_user)):
    return _j(await V.board(_db()))


@router.get("/signals")
async def signals(key: str | None = None, action: str | None = None, limit: int = Query(200, ge=1, le=1000),
                  _user: dict = Depends(get_current_user)):
    return _j(await V.signals(_db(), key, action, limit))


@router.get("/positions")
async def positions(book: str | None = None, _user: dict = Depends(get_current_user)):
    return _j(await V.positions(_db(), book))


@router.get("/trades")
async def trades(book: str | None = None, key: str | None = None, day: str | None = None,
                 limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0), _user: dict = Depends(get_current_user)):
    return _j(await V.trades(_db(), book, key, day, limit, skip))


@router.get("/daily")
async def daily(_user: dict = Depends(get_current_user)):
    return _j(await V.daily(_db()))


@router.get("/performance")
async def performance(_user: dict = Depends(get_current_user)):
    return _j(await V.performance(_db()))


@router.get("/risk")
async def risk(_user: dict = Depends(get_current_user)):
    return _j(await V.risk(_db()))


@router.get("/logs")
async def logs(level: str | None = None, q: str | None = None, limit: int = Query(300, ge=1, le=2000),
               _user: dict = Depends(get_current_user)):
    return _j(await V.logs(_db(), level, q, limit))


@router.get("/orders")
async def orders(limit: int = Query(300, ge=1, le=2000), _user: dict = Depends(get_current_user)):
    return _j(await V.orders(_db(), limit))


@router.get("/settings")
async def get_settings(_user: dict = Depends(get_current_user)):
    return _j(await V.settings(_db()))


@router.get("/commands/{cid}")
async def command(cid: str, _user: dict = Depends(get_current_user)):
    d = await _db()[C.COLL["commands"]].find_one({"_id": cid[:60]})
    if not d:
        raise HTTPException(404, "no such command")
    return _j(d)


# ---------------------------------------------------------------------------------------------------- writes
@router.post("/settings")
async def set_settings(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                       _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    cur = (await V.settings(db))["values"]
    new, notes = clamp_settings(cur, payload.get("values") or {})
    changed = {k: new[k] for k in new if new[k] != cur.get(k)}
    await db[C.COLL["settings"]].update_one(
        {"_id": "settings"},
        {"$set": {"values": new, "changed_t": time.time()},
         "$push": {"history": {"$each": [{"t": time.time(), "changed": changed}], "$slice": -200}}}, upsert=True)
    await _audit(db, "settings", "settings", {"changed": changed})
    return {"ok": True, "values": new, "notes": notes,
            "note": "the engine applies settings within 10 seconds; open positions keep the stops they were opened with"}


@router.post("/strategies/{key}/toggle")
async def toggle(key: str, payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                 _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    key = key[:40]
    if not await db[C.COLL["strategies"]].find_one({"_id": key}, {"_id": 1}):
        raise HTTPException(404, "no such strategy version")
    on = bool(payload.get("on"))
    await db[C.COLL["settings"]].update_one({"_id": "settings"}, {"$set": {f"strategies.{key}": on, "changed_t": time.time()}},
                                            upsert=True)
    await _audit(db, "strategy_on" if on else "strategy_off", key)
    return {"ok": True, "key": key, "on": on,
            "note": "new entries " + ("resume" if on else "stop") + " within 10 seconds; an open position keeps its stop and target"}


@router.post("/strategies/toggle-all")
async def toggle_all(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                     _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    on = bool(payload.get("on"))
    keys = await db[C.COLL["strategies"]].distinct("_id")
    sel = payload.get("keys")
    if isinstance(sel, list):
        keys = [k for k in keys if k in set(map(str, sel))]
    await db[C.COLL["settings"]].update_one({"_id": "settings"}, {"$set": {**{f"strategies.{k}": on for k in keys},
                                                                          "changed_t": time.time()}}, upsert=True)
    await _audit(db, "strategies_on" if on else "strategies_off", f"{len(keys)} strategies")
    return {"ok": True, "on": on, "n": len(keys)}


@router.post("/command")
async def command_post(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                       _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    cmd = payload.get("cmd")
    if cmd not in ("close_all", "resume", "close"):
        raise HTTPException(422, "cmd must be close_all, resume or close")
    doc = {"_id": f"cmd-{uuid.uuid4().hex[:16]}", "cmd": cmd, "t": time.time(), "status": "new"}
    if cmd == "close_all":
        doc["scope"] = "desk" if payload.get("scope") == "desk" else "all"
    if cmd == "close":
        doc["pos"] = str(payload.get("pos") or "")[:200]
    await db[C.COLL["commands"]].insert_one(doc)
    await _audit(db, f"command_{cmd}", doc["_id"], {k: v for k, v in doc.items() if k not in ("_id", "t", "status")})
    return {"ok": True, "id": doc["_id"], "note": "the engine runs it within a few seconds (paper positions only)"}
