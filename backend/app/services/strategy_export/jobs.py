"""Export jobs: one JSON file per job beside its output, in STRATEGY_EXPORT_DIR. No database is written.

One worker PROCESS at a time (python -m app.services.strategy_export.worker): the web process only starts it and
reads its progress. The worker runs at low CPU priority, is the first process the kernel kills if memory runs out
(oom_score_adj 1000) and has its own address-space cap, so an export can never take the trading loops down with it.
Queued jobs wait their turn; the same request twice while one is queued or running is the same job.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
from typing import Any

from . import spec

logger = logging.getLogger("strategy_export")

EXPORT_DIR = os.getenv("STRATEGY_EXPORT_DIR", os.path.join(tempfile.gettempdir(), "strategy_exports"))
RETENTION_H = float(os.getenv("STRATEGY_EXPORT_RETENTION_HOURS", "72"))
MAX_MB = float(os.getenv("STRATEGY_EXPORT_MAX_MB", "2048"))
MAX_QUEUED = 20
MAX_HISTORY = 200
_ID = re.compile(r"^[a-f0-9]{16}$")
_procs: dict[str, asyncio.subprocess.Process] = {}
_lock = asyncio.Lock()


def _dir() -> str:
    os.makedirs(EXPORT_DIR, exist_ok=True)
    return EXPORT_DIR


def meta_path(jid: str) -> str:
    return os.path.join(_dir(), f"{jid}.json")


def valid_id(jid: str) -> bool:
    return bool(_ID.match(jid or ""))


def read(jid: str) -> dict | None:
    if not valid_id(jid):
        return None
    try:
        with open(meta_path(jid), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write(meta: dict) -> None:
    p = meta_path(meta["id"])
    tmp = p + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, default=str)
    os.replace(tmp, p)


def _alive(pid: Any) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if os.name == "nt":                    # os.kill(pid, 0) sends Ctrl+C on Windows: ask the process table instead
        import ctypes
        k32 = ctypes.windll.kernel32       # type: ignore[attr-defined]
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                                   # a finished child not yet reaped is a zombie: not running
        with open(f"/proc/{pid}/stat", encoding="ascii") as fh:
            return fh.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def public(meta: dict) -> dict:
    """What the page sees of a job (no paths)."""
    req = meta.get("request") or {}
    sel = req.get("select") or {}
    return {
        "id": meta["id"], "status": meta.get("status"), "file": meta.get("file"), "module": req.get("module"),
        "report": req.get("report"), "report_label": spec.REPORTS.get(req.get("report", ""), req.get("report")),
        "format": req.get("format"), "strategies": meta.get("strategies") or (
            f"{len(sel.get('ids') or [])} chosen" if sel.get("ids") else "all"),
        "selection": sel.get("mode"), "range": (req.get("range") or {}).get("label"),
        "range_from": (req.get("range") or {}).get("from"), "range_to": (req.get("range") or {}).get("to"),
        "records": meta.get("records"), "rows": meta.get("rows"), "size": meta.get("size"),
        "created_at": meta.get("created_at"), "started_at": meta.get("started_at"),
        "finished_at": meta.get("finished_at"), "progress": meta.get("progress") or {}, "error": meta.get("error"),
        "source": req.get("source"),
    }


def all_jobs() -> list[dict]:
    out = []
    for name in os.listdir(_dir()):
        if name.endswith(".json") and valid_id(name[:-5]):
            m = read(name[:-5])
            if m:
                out.append(m)
    out.sort(key=lambda m: m.get("created_at") or 0, reverse=True)
    return out


def _settle(m: dict) -> dict:
    """A running job whose process is gone was interrupted (a restart): it fails, and says so."""
    if m.get("status") == "running" and not _alive(m.get("pid")) and m["id"] not in _procs:
        m.update(status="failed", error="interrupted: the export process stopped (the server restarted?) - retry it",
                 finished_at=time.time())
        write(m)
    return m


def cleanup() -> None:
    """Retention: finished jobs older than RETENTION_H hours go, then the oldest until the folder is under MAX_MB."""
    now = time.time()
    jobs = [_settle(m) for m in all_jobs()]
    done = [m for m in jobs if m.get("status") in ("done", "failed", "cancelled")]
    for m in done:
        if now - float(m.get("finished_at") or m.get("created_at") or now) > RETENTION_H * 3600:
            remove(m["id"])
    for m in sorted([m for m in done[MAX_HISTORY:]], key=lambda m: m.get("created_at") or 0):
        remove(m["id"])
    total = sum(os.path.getsize(os.path.join(_dir(), f)) for f in os.listdir(_dir())
                if os.path.isfile(os.path.join(_dir(), f)))
    for m in sorted((m for m in all_jobs() if m.get("status") in ("done", "failed", "cancelled")),
                    key=lambda m: m.get("finished_at") or 0):
        if total <= MAX_MB * 1024 * 1024:
            break
        total -= int(m.get("size") or 0)
        remove(m["id"])
    known = {m["id"] for m in all_jobs()}
    for f in os.listdir(_dir()):               # files of jobs that no longer exist
        jid = f[:16]
        if valid_id(jid) and jid not in known and not f.endswith(".json"):
            try:
                os.remove(os.path.join(_dir(), f))
            except OSError:
                pass


def remove(jid: str) -> None:
    for f in os.listdir(_dir()):
        if f.startswith(jid):
            try:
                os.remove(os.path.join(_dir(), f))
            except OSError:
                pass


def file_path(m: dict) -> str | None:
    p = m.get("path")
    if not p or os.path.dirname(os.path.abspath(p)) != os.path.abspath(_dir()) or not os.path.isfile(p):
        return None
    return p


async def create(req: dict) -> dict:
    async with _lock:
        cleanup()
        fp = spec.fingerprint(req)
        jobs = [_settle(m) for m in all_jobs()]
        for m in jobs:
            if m.get("fingerprint") == fp and m.get("status") in ("queued", "running"):
                return m
        if sum(1 for m in jobs if m.get("status") in ("queued", "running")) >= MAX_QUEUED:
            raise ValueError(f"{MAX_QUEUED} exports are already waiting: try again when they finish")
        jid = secrets.token_hex(8)
        m = {"id": jid, "status": "queued", "created_at": time.time(), "fingerprint": fp, "request": req,
             "progress": {"phase": "Waiting to start", "pct": 0}}
        write(m)
    await kick()
    return read(jid) or m


async def kick() -> None:
    """Start the oldest queued job when nothing is running."""
    async with _lock:
        jobs = [_settle(m) for m in all_jobs()]
        if any(m.get("status") == "running" for m in jobs):
            return
        queued = sorted((m for m in jobs if m.get("status") == "queued"), key=lambda m: m.get("created_at") or 0)
        if not queued:
            return
        m = queued[0]
        m.update(status="running", started_at=time.time(), progress={"phase": "Starting", "pct": 1})
        write(m)
        env = dict(os.environ)
        env["STRATEGY_EXPORT_DIR"] = _dir()
        env.setdefault("PYTHONPATH", os.getcwd())
        log = open(os.path.join(_dir(), f"{m['id']}.log"), "ab")
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "app.services.strategy_export.worker", m["id"], cwd=os.getcwd(), env=env,
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=log)
        except Exception as exc:  # noqa: BLE001
            m.update(status="failed", error=f"could not start the export process: {exc}", finished_at=time.time())
            write(m)
            return
        finally:
            log.close()
        m["pid"] = proc.pid
        write(m)
        _procs[m["id"]] = proc
        asyncio.get_running_loop().create_task(_watch(m["id"], proc))


async def _watch(jid: str, proc: asyncio.subprocess.Process) -> None:
    try:
        rc = await proc.wait()
    finally:
        _procs.pop(jid, None)
    m = read(jid)
    flag = meta_path(jid)[:-5] + ".cancel"
    if m and m.get("status") == "running":
        m.update(status="cancelled" if os.path.exists(flag) else "failed",
                 error=None if os.path.exists(flag) else
                 f"the export process ended unexpectedly (exit {rc})" + (": out of memory - narrow the date range or "
                                                                          "the strategies" if rc in (-9, 137) else ""),
                 finished_at=time.time())
        write(m)
    leftovers = [flag]                           # the cancel request is answered: its flag file goes
    if (read(jid) or {}).get("status") != "done":  # a stopped or killed worker leaves its half-written file
        leftovers += [os.path.join(_dir(), f) for f in os.listdir(_dir()) if f.startswith(f"{jid}.part")]
    for p in leftovers:
        try:
            os.remove(p)
        except OSError:
            pass
    try:
        await kick()
    except Exception:  # noqa: BLE001
        logger.warning("[strategy export] could not start the next job", exc_info=True)


async def cancel(jid: str) -> dict | None:
    m = read(jid)
    if not m:
        return None
    if m.get("status") == "queued":
        m.update(status="cancelled", finished_at=time.time())
        write(m)
    elif m.get("status") == "running":
        open(meta_path(jid)[:-5] + ".cancel", "w").close()
        proc = _procs.get(jid)
        await asyncio.sleep(1.5)                 # the worker stops itself at its next check
        m2 = read(jid) or m
        if m2.get("status") == "running" and proc is not None and proc.returncode is None:
            proc.terminate()
        m = m2
    return read(jid) or m


async def delete(jid: str) -> bool:
    m = read(jid)
    if not m:
        return False
    if m.get("status") in ("queued", "running"):
        await cancel(jid)
        await asyncio.sleep(0.5)
    remove(jid)
    return True


async def retry(jid: str) -> dict | None:
    m = read(jid)
    if not m:
        return None
    return await create(m["request"])


def disk_free_mb() -> float:
    try:
        return shutil.disk_usage(_dir()).free / 1024 / 1024
    except OSError:
        return 0.0
