"""World Market Info's job runner, in its own process (on the box: its own container, alpha-engine-wmi-worker, with
memory and CPU caps and no trading secrets).

    python -m app.services.world_market.worker          # run for ever
    python -m app.services.world_market.worker --once   # one pass (tests)

Each pass: write a heartbeat; if the module's collection is OFF, do nothing else (saved research stays readable);
otherwise enqueue the scheduled jobs whose time slot has come (one job per slot, by key), import the curated
knowledge base when its files changed, then claim and run ONE job. Jobs whose worker died are taken over from their
checkpoint when their lease expires."""

from __future__ import annotations

import logging
import os
import socket
import sys
import time
import traceback

from . import config as C
from . import jobs as J
from . import urlguard
from .store import col, ensure_indexes_sync, sdb

log = logging.getLogger("world_market.worker")
OWNER = f"{socket.gethostname()}:{os.getpid()}"
VERSION = "wmi-worker-1"


def settings(db) -> dict:
    return col(db, "settings").find_one({"_id": "settings"}) or {}


def collection_on(st: dict) -> bool:
    return st.get("collection_on", True) is not False


def heartbeat(db, state: str, note: str = "") -> None:
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"worker": {
        "owner": OWNER, "at": time.time(), "state": state, "note": note[:200], "version": VERSION}}}, upsert=True)


def schedule(db, st: dict, asset: str = C.DEFAULT_ASSET, t: float | None = None) -> int:
    n = 0
    every = {**C.SCHEDULED, **{k: int(v) for k, v in (st.get("schedules") or {}).items() if k in C.SCHEDULED}}
    for kind, s in every.items():
        if s <= 0:
            continue                                   # a schedule set to 0 is off
        _, made = J.enqueue_sync(db, kind, {}, J.slot_key(kind, asset, s, t), asset=asset, created_by="worker",
                                 priority=5 if kind == "market_snapshot" else 1)
        n += int(made)
    return n


def seed_check(db) -> bool:
    from . import seed as SEED
    try:
        d = SEED.digest(SEED.load_seed())
    except Exception:  # noqa: BLE001
        log.exception("could not read the knowledge base files")
        return False
    if (settings(db).get("seed") or {}).get("digest") == d:
        return False
    _, made = J.enqueue_sync(db, "kb_seed", {"digest": d}, f"kb_seed:{d[:20]}", created_by="worker", priority=9)
    return made


def _cleanup_jobs(db, now: float) -> int:
    """Finished scheduled jobs are kept 3 days (their results are in the data they wrote); requested jobs are kept."""
    return col(db, "jobs").delete_many({"created_by": "worker", "state": {"$in": ["completed", "partial", "cancelled"]},
                                        "finished_at": {"$lt": now - 3 * 86400}}).deleted_count


def run(db, job: dict) -> str:
    from . import analyses as A
    from . import collectors as K
    from . import ingest as I
    from . import seed as SEED
    kind, p, asset = job["kind"], job.get("payload") or {}, job.get("asset") or C.DEFAULT_ASSET
    ctl = {}

    def beat(**k):
        f = J.beat(db, job, **k)
        ctl.update(f)
        return f

    try:
        if kind == "market_snapshot":
            res = K.market_snapshot(db, asset, beat)
        elif kind == "instrument_meta":
            res = K.instrument_meta(db, asset, beat)
        elif kind in ("candles_update", "funding_update"):
            res, cp = {}, dict(job.get("checkpoint") or {})
            for ds_id, ds in C.DATASETS.items():
                if C.SERIES_JOB[ds["series"]] != kind or cp.get(ds_id) == "done":
                    continue
                res[ds_id] = K.update_dataset(db, ds_id, beat)
                cp[ds_id] = "done"
                if beat(checkpoint=cp).get("cancel"):
                    break
        elif kind == "analyses_run":
            res = A.run_all(db, beat)
        elif kind == "retention":
            res = K.retention(db)
            res["old_jobs_removed"] = _cleanup_jobs(db, time.time())
        elif kind == "kb_seed":
            res = SEED.import_seed(db)
            if not res.get("ok"):
                J.finish(db, job, "failed", result={"errors": res.get("errors")[:50]},
                         error=f"the knowledge base has {res.get('n_errors')} problems; nothing was imported")
                return "failed"
        elif kind == "source_refresh":
            cp = dict(job.get("checkpoint") or {})
            res = I.source_refresh(db, asset, cp, beat)
            tot = dict(cp.get("totals") or {})            # totals over every pass of this job
            for k, v in (res.get("counts") or {}).items():
                tot[k] = tot.get(k, 0) + v
            tot["checked"] = tot.get("checked", 0) + int(res.get("checked") or 0)
            if res.get("left") and not (ctl.get("cancel") or ctl.get("pause")):
                # more to check: continue soon from the checkpoint (not counted as a failed attempt)
                col(db, "jobs").update_one({"_id": job["_id"]}, {"$set": {
                    "state": "queued", "next_run_at": time.time() + 60, "attempts": 0, "lease_owner": None,
                    "lease_until": 0.0, "checkpoint": {"todo": res["todo"], "totals": tot},
                    "result": {"so_far": tot, "left": res["left"]}}})
                return "continued"
            res = {"checked": tot.pop("checked"), "left": int(res.get("left") or 0), "counts": tot}
        elif kind == "source_import":
            res = I.source_import(db, p["url"], asset, p.get("meta"), beat)
        elif kind == "youtube_import":
            res = I.youtube_import(db, p["url"], asset, beat, p.get("query"))
        elif kind == "transcript_import":
            res = I.transcript_import(db, p["video_id"], p.get("text") or "", p.get("lang") or "en", p.get("note") or "",
                                      beat)
        else:
            J.finish(db, job, "failed", error=f"no handler for {kind}")
            return "failed"
    except urlguard.Blocked as exc:
        J.finish(db, job, "blocked", blocked=str(exc))
        return "blocked"
    except (KeyError, ValueError, TypeError) as exc:      # a bad request: retrying will not help
        J.finish(db, job, "failed", error=f"{type(exc).__name__}: {exc}")
        return "failed"
    except Exception as exc:  # noqa: BLE001 - network and venue errors are retried with back-off
        log.warning("job %s %s failed: %s", job["_id"], kind, traceback.format_exc(limit=3))
        return J.retry_or_fail(db, job, f"{type(exc).__name__}: {str(exc)[:400]}")
    if ctl.get("lost"):
        return "lost"
    if ctl.get("cancel"):
        J.finish(db, job, "cancelled", result=res)
        return "cancelled"
    if ctl.get("pause"):
        J.finish(db, job, "paused", result=res)
        return "paused"
    if isinstance(res, dict) and res.get("blocked"):
        J.finish(db, job, "blocked", result=res, blocked=res["blocked"])
        return "blocked"
    partial = isinstance(res, dict) and res.get("metadata_only")
    J.finish(db, job, "partial" if partial else "completed", result=res)
    return "partial" if partial else "completed"


def pass_once(db) -> str:
    st = settings(db)
    if not collection_on(st):
        heartbeat(db, "off", "the module's collection is switched off")
        return "off"
    schedule(db, st)
    seed_check(db)
    job = J.claim(db, OWNER)
    if job is None:
        heartbeat(db, "idle")
        return "idle"
    heartbeat(db, "running", f"{job['kind']} {job['_id']}")
    out = run(db, job)
    heartbeat(db, "idle", f"last: {job['kind']} {out}")
    return out


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not C.DB_URL:
        log.error("FACTORY_MONGO_URL (or WMI_MONGO_URL) is not set: the worker has no database")
        sys.exit(2)
    db = sdb()
    bad = ensure_indexes_sync(db)
    if bad:
        log.warning("index problems: %s", bad)
    log.info("world market worker %s up (%s)", OWNER, VERSION)
    while True:
        try:
            out = pass_once(db)
        except Exception:  # noqa: BLE001 - the loop must outlive any one failure
            log.exception("pass failed")
            out = "error"
            time.sleep(15)
        if "--once" in argv:
            return
        if out in ("idle", "off"):
            time.sleep(30 if out == "off" else C.WORKER_IDLE_S)


if __name__ == "__main__":
    main(sys.argv[1:])
