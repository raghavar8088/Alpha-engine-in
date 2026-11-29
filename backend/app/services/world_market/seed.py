"""The curated knowledge base: versioned JSON in git (backend/research/world_market_info/kb/*.json), imported into the
database idempotently.

- An item is keyed by its stable id and compared by content hash: unchanged items are left alone, so re-importing
  the same seed changes nothing; a changed item keeps its earlier version in `wmi_revisions` and gets version + 1.
- An item that disappears from the seed is RETIRED (kept, flagged), never deleted.
- Fields the worker or the owner maintain on an item (fetch history, review log, ingestion status) survive a
  re-import.
- The whole seed is validated first (every item, then every reference between items); an invalid seed imports
  nothing and reports why."""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import config as C
from . import schema as S
from .store import col

SEED_DIR = Path(__file__).resolve().parents[3] / "research" / "world_market_info" / "kb"
FILES = {k: f"{k}.json" for k in S.KINDS}
PRESERVE = ("fetch", "refresh", "latest_version", "versions_n", "review_log", "ingest", "versions")


def load_seed(path: Path | str | None = None) -> dict[str, list[dict]]:
    base = Path(path) if path else SEED_DIR
    out: dict[str, list[dict]] = {}
    for kind, fname in FILES.items():
        p = base / fname
        out[kind] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return out


def check_seed(seed: dict[str, list[dict]]) -> list[str]:
    errs = []
    for kind, items in seed.items():
        for x in items:
            for e in S.validate(kind, x):
                errs.append(f"{kind}/{x.get('id', '?')}: {e}")
    return errs + S.cross_check(seed)


def digest(seed: dict[str, list[dict]]) -> str:
    import hashlib
    h = hashlib.sha256()
    for kind in sorted(seed):
        for x in sorted(seed[kind], key=lambda i: str(i.get("id"))):
            h.update(f"{kind}|{x.get('id')}|{S.content_hash(x)}\n".encode())
    return h.hexdigest()


def _segments(video: dict) -> list[dict]:
    out = []
    for s in video.get("segments") or []:
        sid = f"{video['id']}@{int(s['start_s'])}"
        out.append({"_id": sid, "video_id": video["id"], "asset": video["asset"], "start_s": s["start_s"],
                    "end_s": s.get("end_s"), "text": s["text"], "lang": s.get("lang") or video.get("language"),
                    "translation": s.get("translation"), "url": f"{video['url']}&t={int(s['start_s'])}s"
                    if "?" in video["url"] else f"{video['url']}?t={int(s['start_s'])}s", "origin": "seed"})
    return out


def import_seed(db, seed: dict[str, list[dict]] | None = None, actor: str = "kb_seed", now: float | None = None) -> dict:
    """Import (sync PyMongo `db`). Returns {ok, counts, errors}. Idempotent."""
    seed = seed if seed is not None else load_seed()
    now = now or time.time()
    errs = check_seed(seed)
    if errs:
        return {"ok": False, "errors": errs[:200], "n_errors": len(errs), "counts": {}}
    counts = {}
    for kind in S.KINDS:
        c = col(db, kind)
        n_new = n_same = n_changed = n_retired = n_back = 0
        ids = set()
        for item in seed.get(kind, []):
            iid = item["id"]
            ids.add(iid)
            h = S.content_hash(item)
            old = c.find_one({"_id": iid})
            doc = {**item, "_id": iid, "hash": h, "schema_version": C.SCHEMA_VERSION, "origin": "seed"}
            if old is None:
                c.insert_one({**doc, "version": 1, "created_at": now, "updated_at": now})
                n_new += 1
            elif old.get("hash") == h:
                if old.get("retired"):
                    c.update_one({"_id": iid}, {"$set": {"retired": False, "updated_at": now},
                                                "$unset": {"retired_at": ""}})
                    n_back += 1
                else:
                    n_same += 1
            else:
                col(db, "revisions").insert_one({"item_id": iid, "kind": kind, "version": old.get("version", 1),
                                                 "hash": old.get("hash"), "doc": old, "replaced_at": now,
                                                 "replaced_by_hash": h, "actor": actor})
                keep = {k: old[k] for k in PRESERVE if k in old}
                c.replace_one({"_id": iid}, {**doc, **keep, "version": int(old.get("version", 1)) + 1,
                                             "created_at": old.get("created_at", now), "updated_at": now,
                                             "retired": False})
                n_changed += 1
            if kind == "videos":
                for seg in _segments(item):
                    col(db, "segments").replace_one({"_id": seg["_id"]}, seg, upsert=True)
        # retire seed items no longer in the seed (never delete)
        for old in c.find({"origin": "seed", "retired": {"$ne": True}}, {"_id": 1}):
            if old["_id"] not in ids:
                c.update_one({"_id": old["_id"]}, {"$set": {"retired": True, "retired_at": now}})
                n_retired += 1
        counts[kind] = {"new": n_new, "unchanged": n_same, "changed": n_changed, "retired": n_retired,
                        "restored": n_back}
    d = digest(seed)
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"seed": {"digest": d, "imported_at": now,
                                                                            "counts": counts}}}, upsert=True)
    col(db, "audit").insert_one({"t": now, "actor": actor, "action": "kb_seed", "target": "kb",
                                 "detail": {"digest": d, "counts": counts}})
    return {"ok": True, "digest": d, "counts": counts, "errors": []}
