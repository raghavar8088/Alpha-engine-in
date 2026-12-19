"""World Market Info API (Delta Exchange Live Trading -> World Market Info, 2026-11-28). /api/wmi/...

Reads are open, like the rest of the app. Every write - importing a source or video, a transcript, job control, the
collection toggle, schedules, review, AI-worded answers - needs the module's write key (header X-WMI-Key), and is
audited. Writes only record jobs and settings: fetching happens in the worker. Nothing here can reach an order,
an account or a credential."""

from __future__ import annotations

import time
from datetime import date, datetime

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse

from app.api.deps import get_current_user
from app.services.world_market import config as C
from app.services.world_market import jobs as J
from app.services.world_market import store, views
from app.services.world_market.access import check as check_key
from app.services.world_market.ask import ask as ask_q
from app.services.world_market.export import cards_json, cards_markdown
from app.services.world_market.ingest import parse_youtube
from app.services.world_market.search import search as search_q
from app.services.world_market.urlguard import Blocked, check_url

router = APIRouter(prefix="/api/wmi", tags=["world-market-info"])
try:  # the BTC Strategy Lab's routes come first: /api/wmi/{asset}/... below would otherwise capture /api/wmi/lab/...
    from app.api.routes.world_market_lab import router as _lab_router
    router.include_router(_lab_router)
except Exception as _lab_exc:  # noqa: BLE001 - the lab never stops the module's own API
    import logging as _logging
    _logging.getLogger("world_market").warning("[world_market] BTC Strategy Lab routes not loaded: %s", _lab_exc)
REQUESTABLE = ("source_import", "youtube_import", "transcript_import", "source_refresh", "analyses_run",
               "candles_update", "funding_update", "instrument_meta", "market_snapshot")
KINDS_OF = {"concepts", "claims", "sources", "videos", "techniques", "cards", "cases", "events", "experiments"}


def _j(x):
    """JSON-safe: ObjectId -> str, datetimes -> ISO strings, recursively."""
    if isinstance(x, dict):
        return {str(k): _j(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_j(v) for v in x]
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if type(x).__name__ == "ObjectId":
        return str(x)
    return x


def _db():
    db = store.adb()
    if db is None:
        raise HTTPException(503, "World Market Info's database is not configured on this server (FACTORY_MONGO_URL)")
    return db


def _asset(a: str) -> str:
    a = (a or "").upper()
    if a not in C.ASSETS:
        raise HTTPException(404, f"unknown asset {a!r}; configured: {', '.join(C.ASSETS)}")
    return a


async def _need_key(db, key: str | None):
    ok, why = await check_key(db, key)
    if not ok:
        raise HTTPException(403, why)


async def _audit(db, action: str, target: str, detail: dict | None = None):
    await store.col(db, "audit").insert_one({"t": time.time(), "actor": "owner (write key)", "action": action,
                                             "target": target, "detail": detail or {}})


# ---------------------------------------------------------------------------------------------------------- reads
@router.get("/assets")
async def assets(_user: dict = Depends(get_current_user)):
    return {"assets": [{"id": k, "name": v["name"], "kind": v["kind"], "venues": v["venues"]} for k, v in C.ASSETS.items()],
            "default": C.DEFAULT_ASSET, "categories": C.CATEGORIES, "claim_classes": C.CLAIM_CLASSES,
            "rule_labels": C.RULE_LABELS, "card_states": C.CARD_STATES, "job_states": C.JOB_STATES}


@router.get("/jobs/list")
async def jobs_list(state: str | None = None, kind: str | None = None, limit: int = 100,
                    _user: dict = Depends(get_current_user)):
    return _j(await views.jobs_list(_db(), state, kind, limit))


@router.get("/jobs/item/{job_id}")
async def job_item(job_id: str, _user: dict = Depends(get_current_user)):
    j = await store.col(_db(), "jobs").find_one({"_id": job_id}, {"payload.text": 0})
    if j is None:
        raise HTTPException(404, "no such job")
    return _j(j)


@router.get("/settings/view")
async def settings_view(_user: dict = Depends(get_current_user)):
    return _j(await views.settings_view(_db()))


@router.get("/audit/recent")
async def audit_recent(limit: int = 100, _user: dict = Depends(get_current_user)):
    rows = await store.col(_db(), "audit").find({}, {"_id": 0}).sort("t", -1).limit(min(limit, 300)).to_list(300)
    return _j({"audit": rows})


@router.get("/{asset}/overview")
async def overview(asset: str, _user: dict = Depends(get_current_user)):
    return _j(await views.overview(_db(), _asset(asset)))


@router.get("/{asset}/taxonomy")
async def taxonomy(asset: str, _user: dict = Depends(get_current_user)):
    return _j(await views.taxonomy(_db(), _asset(asset)))


@router.get("/{asset}/coverage")
async def coverage(asset: str, _user: dict = Depends(get_current_user)):
    return _j(await views.coverage(_db(), _asset(asset)))


@router.get("/{asset}/market")
async def market(asset: str, _user: dict = Depends(get_current_user)):
    return _j(await views.market(_db(), _asset(asset)))


@router.get("/{asset}/datasets/{ds}/bars")
async def bars(asset: str, ds: str, t0: float | None = None, t1: float | None = None, limit: int = 2000,
               _user: dict = Depends(get_current_user)):
    _asset(asset)
    return _j(await views.bars(_db(), ds, t0, t1, limit))


@router.get("/{asset}/search")
async def search(asset: str, q: str = "", types: str | None = None, category: str | None = None,
                 cls: str | None = None, lang: str | None = None, source: str | None = None, since: str | None = None,
                 until: str | None = None, limit: int = 40, _user: dict = Depends(get_current_user)):
    return _j(await search_q(_db(), _asset(asset), q, types.split(",") if types else None, min(limit, 100), category,
                             cls, lang, source, since, until))


@router.post("/{asset}/ask")
async def ask(asset: str, payload: dict = Body(...), x_wmi_key: str | None = Header(None),
              _user: dict = Depends(get_current_user)):
    db = _db()
    use_ai = bool(payload.get("use_ai"))
    if use_ai:
        await _need_key(db, x_wmi_key)
    out = await ask_q(db, _asset(asset), str(payload.get("question") or ""), use_ai=use_ai)
    if use_ai:
        await _audit(db, "ask_ai", asset, {"question": str(payload.get("question"))[:200],
                                           "status": (out.get("ai") or {}).get("status"),
                                           "cost_usd": (out.get("ai") or {}).get("cost_usd")})
    return _j(out)


@router.get("/{asset}/export/cards.json")
async def export_json(asset: str, _user: dict = Depends(get_current_user)):
    return _j(await cards_json(_db(), _asset(asset)))


@router.get("/{asset}/export/cards.md")
async def export_md(asset: str, _user: dict = Depends(get_current_user)):
    return PlainTextResponse(await cards_markdown(_db(), _asset(asset)), media_type="text/markdown; charset=utf-8")


@router.get("/{asset}/{kind}")
async def list_kind(asset: str, kind: str, category: str | None = None, cls: str | None = None,
                    source: str | None = None, family: str | None = None, lifecycle: str | None = None,
                    transcript: str | None = None, access: str | None = None, ev_kind: str | None = Query(None, alias="type"),
                    latest: bool = True, skip: int = 0, limit: int = 200, _user: dict = Depends(get_current_user)):
    if kind not in KINDS_OF:
        raise HTTPException(404, "Not Found")
    a = _asset(asset)
    f: dict = {}
    if category:
        f["category"] = category
    if cls and kind == "claims":
        f["class"] = cls
    if source and kind == "claims":
        f["evidence.source_id"] = source
    if family:
        f["family"] = family
    if lifecycle:
        f["lifecycle"] = lifecycle
    if transcript and kind == "videos":
        f["access.transcript"] = transcript
    if access and kind == "sources":
        f["access_status"] = access
    if ev_kind and kind in ("events", "sources"):
        f["kind"] = ev_kind
    sort = {"events": [("at", 1)], "cases": [("start", 1)], "videos": [("published", -1)],
            "experiments": [("computed_at", -1)]}.get(kind, [("_id", 1)])
    if kind == "experiments" and latest:
        f["latest"] = True
    return _j(await views.list_items(_db(), kind, a, f, limit, skip, sort))


@router.get("/{asset}/{kind}/{iid}")
async def get_item(asset: str, kind: str, iid: str, _user: dict = Depends(get_current_user)):
    if kind not in KINDS_OF:
        raise HTTPException(404, "Not Found")
    _asset(asset)
    doc = await views.item(_db(), kind, iid)
    if doc is None:
        raise HTTPException(404, f"no {kind[:-1]} {iid}")
    return _j(doc)


# --------------------------------------------------------------------------------------------------------- writes
@router.post("/jobs")
async def create_job(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                     _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    kind = str(payload.get("kind") or "")
    asset = _asset(str(payload.get("asset") or C.DEFAULT_ASSET))
    if kind not in REQUESTABLE:
        raise HTTPException(422, f"kind is one of {', '.join(REQUESTABLE)}")
    p: dict = {}
    if kind == "source_import":
        url = str(payload.get("url") or "").strip()
        try:
            check_url(url)                         # refuse internal / non-public URLs at once (the worker checks again)
        except Blocked as exc:
            raise HTTPException(422, f"this URL is not fetched: {exc}") from exc
        meta = payload.get("meta") or {}
        p = {"url": url, "meta": {"kind": meta.get("kind") if meta.get("kind") in C.SOURCE_TYPES else None,
                                  "categories": [c for c in meta.get("categories") or [] if c in C.CATEGORIES],
                                  "intended_use": str(meta.get("intended_use") or "")[:300] or None,
                                  "tags": [str(t)[:40] for t in (meta.get("tags") or [])][:12]}}
        key = J.url_key(kind, url) + (f":{int(time.time())}" if payload.get("force") else "")
    elif kind == "youtube_import":
        url = str(payload.get("url") or "").strip()
        if parse_youtube(url) is None:
            raise HTTPException(422, "not a YouTube video, playlist or channel URL (search queries need a YouTube "
                                     "Data API key, which this server does not have)")
        p = {"url": url, "query": str(payload.get("query") or "")[:200] or None}
        key = J.url_key(kind, url)
    elif kind == "transcript_import":
        vid, text = str(payload.get("video_id") or ""), str(payload.get("text") or "")
        if not vid.startswith("yt.") or not text.strip():
            raise HTTPException(422, "video_id (yt.<id>) and the transcript text are required")
        if len(text) > 200_000:
            raise HTTPException(413, "the transcript is longer than 200,000 characters")
        p = {"video_id": vid, "text": text, "lang": str(payload.get("lang") or "en")[:8],
             "note": str(payload.get("note") or "")[:300]}
        import hashlib
        key = f"transcript_import:{vid}:{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    else:
        key = f"{kind}:{asset}:requested:{int(time.time() // 60)}"     # at most one such request a minute
    try:
        job, made = await J.enqueue(db, kind, p, key, asset=asset, created_by="owner", priority=3)
    except OverflowError as exc:
        raise HTTPException(429, str(exc)) from exc
    await _audit(db, "job_requested", job["_id"], {"kind": kind, "new": made,
                                                   "url": p.get("url"), "video_id": p.get("video_id")})
    return _j({"created": made, "job": {k: v for k, v in job.items() if k != "payload"},
               "note": None if made else "the same request already exists: its job is returned (no duplicate)"})


@router.post("/jobs/{job_id}/{action}")
async def job_action(job_id: str, action: str, x_wmi_key: str | None = Header(None),
                     _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    ok, why = await J.request(db, job_id, action)
    await _audit(db, f"job_{action}", job_id, {"ok": ok, "why": why})
    if not ok:
        raise HTTPException(409, why)
    return {"ok": True, "why": why}


@router.post("/settings/collection")
async def set_collection(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                         _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    on = bool(payload.get("on"))
    await store.col(db, "settings").update_one({"_id": "settings"}, {"$set": {"collection_on": on,
                                                                              "collection_changed_at": time.time()}},
                                               upsert=True)
    await _audit(db, "collection_on" if on else "collection_off", "settings")
    return {"ok": True, "collection_on": on,
            "note": "the worker stops claiming this module's jobs within a minute; saved research stays readable"
            if not on else "the worker resumes its schedule within a minute"}


@router.post("/settings/schedules")
async def set_schedules(payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                        _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    new = {}
    for k, v in (payload.get("schedules") or {}).items():
        if k not in C.SCHEDULED:
            raise HTTPException(422, f"{k} is not a scheduled job ({', '.join(C.SCHEDULED)})")
        v = int(v)
        lo = 120 if k == "market_snapshot" else 600
        if v != 0 and not lo <= v <= 30 * 86400:
            raise HTTPException(422, f"{k}: 0 (off) or {lo} s to 30 days")
        new[f"schedules.{k}"] = v
    if new:
        await store.col(db, "settings").update_one({"_id": "settings"}, {"$set": new}, upsert=True)
    await _audit(db, "schedules", "settings", new)
    return {"ok": True, "set": new}


@router.post("/{asset}/claims/{iid}/review")
async def review_claim(asset: str, iid: str, payload: dict = Body(...), x_wmi_key: str | None = Header(None),
                       _user: dict = Depends(get_current_user)):
    db = _db()
    await _need_key(db, x_wmi_key)
    status = payload.get("status")
    if status not in C.REVIEW:
        raise HTTPException(422, f"status is one of {', '.join(C.REVIEW)}")
    note = str(payload.get("note") or "")[:500]
    r = await store.col(db, "claims").update_one({"_id": iid, "asset": _asset(asset)}, {
        "$set": {"review.status": status, "review.verified_at": time.strftime("%Y-%m-%d", time.gmtime()),
                 "review.by": "owner"},
        "$push": {"review_log": {"t": time.time(), "status": status, "note": note, "by": "owner"}}})
    if not r.matched_count:
        raise HTTPException(404, "no such claim")
    await _audit(db, "claim_review", iid, {"status": status, "note": note})
    return {"ok": True}
