"""Strategy Data Export API (7 Dec 2026). Included by the strategy-rank router: /api/strategy-rank/export/...

  GET    /export/capabilities           what can be exported (the page shows its Export button only when this answers)
  POST   /export/jobs                   start an export (services/strategy_export/spec.py describes the body) -> the job
  GET    /export/jobs                   the export history, newest first
  GET    /export/jobs/{id}              one job: status and progress (percent, records done / total)
  POST   /export/jobs/{id}/cancel       stop it
  POST   /export/jobs/{id}/retry        the same export again, as a new job
  DELETE /export/jobs/{id}              remove it and its file
  GET    /export/jobs/{id}/download     the file

Read-only on every trading collection. The pages send ?fresh=1 on every GET here: the door-level API cache must never
answer a progress poll or a download from memory.
"""

from __future__ import annotations

import importlib.util

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.api.deps import get_current_user
from app.services.strategy_export import jobs, spec

router = APIRouter(prefix="/export", tags=["strategy-export"])


def _xlsx() -> bool:
    return importlib.util.find_spec("xlsxwriter") is not None


@router.get("/capabilities")
async def capabilities(_user: dict = Depends(get_current_user)):
    return {"ok": True, "xlsx": _xlsx(), "formats": [f for f in spec.FORMATS if f != "xlsx" or _xlsx()],
            "reports": spec.REPORTS, "ranges": spec.RANGE_LABELS, "selections": list(spec.SELECT_MODES),
            "retention_hours": jobs.RETENTION_H, "max_strategies": spec.MAX_IDS}


@router.post("/jobs", status_code=202)
async def start(body: dict = Body(...), _user: dict = Depends(get_current_user)):
    try:
        req = spec.parse(body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if req["format"] == "xlsx" and not _xlsx():
        raise HTTPException(400, "Excel files cannot be built on this server yet: choose CSV or JSON")
    if jobs.disk_free_mb() < 500:
        raise HTTPException(507, "the server is short of disk space for an export")
    try:
        m = await jobs.create(req)
    except ValueError as exc:
        raise HTTPException(429, str(exc)) from exc
    return jobs.public(m)


@router.get("/jobs")
async def history(module: str | None = Query(None, max_length=80), limit: int = Query(50, ge=1, le=200),
                  _user: dict = Depends(get_current_user)):
    jobs.cleanup()
    await jobs.kick()
    out = [jobs.public(jobs._settle(m)) for m in jobs.all_jobs()]
    if module:
        out = [j for j in out if j.get("module") == module]
    return {"jobs": out[:limit], "retention_hours": jobs.RETENTION_H}


def _job(jid: str) -> dict:
    m = jobs.read(jid)
    if not m:
        raise HTTPException(404, "no such export")
    return m


@router.get("/jobs/{jid}")
async def job(jid: str, _user: dict = Depends(get_current_user)):
    return jobs.public(jobs._settle(_job(jid)))


@router.post("/jobs/{jid}/cancel")
async def cancel(jid: str, _user: dict = Depends(get_current_user)):
    _job(jid)
    return jobs.public(await jobs.cancel(jid) or _job(jid))


@router.post("/jobs/{jid}/retry", status_code=202)
async def retry(jid: str, _user: dict = Depends(get_current_user)):
    _job(jid)
    try:
        m = await jobs.retry(jid)
    except ValueError as exc:
        raise HTTPException(429, str(exc)) from exc
    return jobs.public(m or _job(jid))


@router.delete("/jobs/{jid}")
async def delete(jid: str, _user: dict = Depends(get_current_user)):
    _job(jid)
    await jobs.delete(jid)
    return {"ok": True, "id": jid}


@router.get("/jobs/{jid}/download")
async def download(jid: str, _user: dict = Depends(get_current_user)):
    m = _job(jid)
    if m.get("status") != "done":
        raise HTTPException(409, "the export is not ready")
    path = jobs.file_path(m)
    if not path:
        raise HTTPException(410, "the file is gone (removed after the retention period): retry the export")
    # octet-stream: the door-level cache passes it straight through, headers and all
    return FileResponse(path, media_type="application/octet-stream", filename=m.get("file") or "export")
