"""The durable job queue (MongoDB `wmi_jobs`).

- One document per job, with a unique idempotency `key`: asking for the same import twice returns the first job;
  scheduled kinds use one key per time slot, so a slot never runs twice.
- A worker CLAIMS a job with a lease (LEASE_S). It renews the lease as it goes (`beat`), saving progress and a
  checkpoint. A worker that dies leaves the lease to expire; the next claim takes the job over from its checkpoint
  (restart recovery). A job that loses its worker MAX_ATTEMPTS times fails.
- A failed attempt is retried with back-off (BACKOFF_S); a `blocked` job (a known, non-transient reason) is not.
- Pause, resume, cancel and retry are requests on the document; a running job sees them at its next beat.
- States: discovered, queued, processing, paused, completed, partial, blocked, failed, cancelled."""

from __future__ import annotations

import hashlib
import time
import uuid

from . import config as C
from .store import col


def now() -> float:
    return time.time()


def url_key(kind: str, url: str) -> str:
    return f"{kind}:{hashlib.sha256(url.strip().encode()).hexdigest()[:24]}"


def slot_key(kind: str, asset: str, every_s: int, t: float | None = None) -> str:
    return f"{kind}:{asset}:{int((t or now()) // every_s)}"


def new_job(kind: str, payload: dict, key: str, asset: str = C.DEFAULT_ASSET, priority: int = 0,
            created_by: str = "worker", state: str = "queued", t: float | None = None) -> dict:
    if kind not in C.JOB_KINDS:
        raise ValueError(f"unknown job kind {kind!r}")
    t = t or now()
    return {"_id": uuid.uuid4().hex, "kind": kind, "key": key, "asset": asset, "state": state, "priority": priority,
            "payload": payload, "progress": {"done": 0, "total": None, "note": ""}, "checkpoint": {}, "attempts": 0,
            "max_attempts": C.MAX_ATTEMPTS, "next_run_at": t, "lease_owner": None, "lease_until": 0.0,
            "created_at": t, "updated_at": t, "started_at": None, "finished_at": None, "error": None,
            "blocked_reason": None, "result": None, "cost": {"http_requests": 0, "ai_usd": 0.0},
            "cancel_requested": False, "pause_requested": False, "created_by": created_by, "history": []}


def enqueue_sync(db, kind, payload, key, **kw) -> tuple[dict, bool]:
    from pymongo.errors import DuplicateKeyError
    j = new_job(kind, payload, key, **kw)
    try:
        col(db, "jobs").insert_one(j)
        return j, True
    except DuplicateKeyError:
        return col(db, "jobs").find_one({"key": key}), False


async def enqueue(db, kind, payload, key, **kw) -> tuple[dict, bool]:
    """For the API. (job, created). The queue is bounded and on-request jobs are rate-limited."""
    from pymongo.errors import DuplicateKeyError
    old = await col(db, "jobs").find_one({"key": key})
    if old is not None:
        return old, False
    t = now()
    waiting = await col(db, "jobs").count_documents({"state": {"$in": ["queued", "discovered", "paused"]},
                                                     "created_by": {"$ne": "worker"}})
    if waiting >= C.MAX_QUEUED_REQUESTS:
        raise OverflowError(f"the queue already holds {waiting} requested jobs (limit {C.MAX_QUEUED_REQUESTS}): wait "
                            "for them to finish")
    hour = await col(db, "jobs").count_documents({"created_at": {"$gte": t - 3600}, "created_by": {"$ne": "worker"}})
    if hour >= C.MAX_REQUESTS_PER_HOUR:
        raise OverflowError(f"{hour} jobs were requested in the last hour (limit {C.MAX_REQUESTS_PER_HOUR})")
    j = new_job(kind, payload, key, t=t, **kw)
    try:
        await col(db, "jobs").insert_one(j)
        return j, True
    except DuplicateKeyError:
        return await col(db, "jobs").find_one({"key": key}), False


def claim(db, owner: str, kinds: list[str] | None = None) -> dict | None:
    """Take the next runnable job: queued and due, or processing with an expired lease (its worker died)."""
    from pymongo import ReturnDocument
    t = now()
    q = {"$or": [{"state": "queued", "next_run_at": {"$lte": t}},
                 {"state": "processing", "lease_until": {"$lt": t}}]}
    if kinds:
        q = {"$and": [q, {"kind": {"$in": kinds}}]}
    j = col(db, "jobs").find_one_and_update(
        q, {"$set": {"state": "processing", "lease_owner": owner, "lease_until": t + C.LEASE_S, "updated_at": t},
            "$inc": {"attempts": 1}, "$push": {"history": {"t": t, "event": "claimed", "by": owner}}},
        sort=[("priority", -1), ("next_run_at", 1)], return_document=ReturnDocument.AFTER)
    if j is None:
        return None
    if not j.get("started_at"):
        col(db, "jobs").update_one({"_id": j["_id"]}, {"$set": {"started_at": t}})
    if j["attempts"] > j.get("max_attempts", C.MAX_ATTEMPTS):
        finish(db, j, "failed", error=f"gave up after {j['attempts'] - 1} attempts (its worker kept stopping or "
                                      "it kept failing)")
        return None
    return j


def beat(db, job: dict, done=None, total=None, note=None, checkpoint=None, http=0, ai_usd=0.0) -> dict:
    """Renew the lease, save progress/checkpoint/cost; returns {cancel, pause} as requested on the document."""
    t = now()
    st = {"lease_until": t + C.LEASE_S, "updated_at": t}
    if done is not None:
        st["progress.done"] = done
    if total is not None:
        st["progress.total"] = total
    if note is not None:
        st["progress.note"] = str(note)[:300]
    if checkpoint is not None:
        st["checkpoint"] = checkpoint
    inc = {}
    if http:
        inc["cost.http_requests"] = http
    if ai_usd:
        inc["cost.ai_usd"] = ai_usd
    upd = {"$set": st}
    if inc:
        upd["$inc"] = inc
    cur = col(db, "jobs").find_one_and_update({"_id": job["_id"], "lease_owner": job["lease_owner"]}, upd,
                                              projection={"cancel_requested": 1, "pause_requested": 1})
    if cur is None:                       # someone else holds it now (our lease had expired): stop
        return {"cancel": True, "pause": False, "lost": True}
    return {"cancel": bool(cur.get("cancel_requested")), "pause": bool(cur.get("pause_requested")), "lost": False}


def finish(db, job: dict, state: str, result=None, error: str | None = None, blocked: str | None = None) -> None:
    assert state in ("completed", "partial", "blocked", "failed", "cancelled", "paused")
    t = now()
    st = {"state": state, "updated_at": t, "lease_owner": None, "lease_until": 0.0}
    if state != "paused":
        st["finished_at"] = t
    if result is not None:
        st["result"] = result
    if error is not None:
        st["error"] = str(error)[:1000]
    if blocked is not None:
        st["blocked_reason"] = str(blocked)[:1000]
    if state == "paused":
        st["pause_requested"] = False
    col(db, "jobs").update_one({"_id": job["_id"]}, {"$set": st, "$push": {"history": {"t": t, "event": state}}})


def retry_or_fail(db, job: dict, error: str) -> str:
    """A transient failure: back off and try again, or fail after MAX_ATTEMPTS."""
    n = int(job.get("attempts") or 1)
    if n >= int(job.get("max_attempts") or C.MAX_ATTEMPTS):
        finish(db, job, "failed", error=error)
        return "failed"
    t = now()
    wait = C.BACKOFF_S[min(n - 1, len(C.BACKOFF_S) - 1)]
    col(db, "jobs").update_one({"_id": job["_id"]}, {
        "$set": {"state": "queued", "next_run_at": t + wait, "lease_owner": None, "lease_until": 0.0, "updated_at": t,
                 "error": str(error)[:1000]},
        "$push": {"history": {"t": t, "event": "retry", "in_s": wait, "error": str(error)[:200]}}})
    return "queued"


async def request(db, job_id: str, action: str) -> tuple[bool, str]:
    """pause / resume / cancel / retry, from the API."""
    j = await col(db, "jobs").find_one({"_id": job_id})
    if j is None:
        return False, "no such job"
    t, s = now(), j["state"]
    upd = None
    if action == "cancel":
        if s in ("queued", "paused", "discovered"):
            upd = {"$set": {"state": "cancelled", "finished_at": t, "updated_at": t}}
        elif s == "processing":
            upd = {"$set": {"cancel_requested": True, "updated_at": t}}
    elif action == "pause":
        if s in ("queued", "discovered"):
            upd = {"$set": {"state": "paused", "updated_at": t}}
        elif s == "processing":
            upd = {"$set": {"pause_requested": True, "updated_at": t}}
    elif action == "resume":
        if s == "paused":
            upd = {"$set": {"state": "queued", "next_run_at": t, "pause_requested": False, "updated_at": t}}
    elif action == "retry":
        if s in ("failed", "blocked", "cancelled", "partial"):
            upd = {"$set": {"state": "queued", "next_run_at": t, "attempts": 0, "error": None, "blocked_reason": None,
                            "cancel_requested": False, "pause_requested": False, "finished_at": None, "updated_at": t}}
    else:
        return False, f"unknown action {action!r}"
    if upd is None:
        return False, f"a {s} job cannot be asked to {action}"
    upd.setdefault("$push", {})["history"] = {"t": t, "event": f"{action} requested"}
    await col(db, "jobs").update_one({"_id": job_id}, upd)
    return True, f"{action} requested"
