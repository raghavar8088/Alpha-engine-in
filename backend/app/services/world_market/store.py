"""World Market Info's collections and indexes, on the box's second MongoDB (config.DB_URL = FACTORY_MONGO_URL).

The API uses Motor (async); the worker uses PyMongo (sync). Both see the same collections. `ensure_indexes*` never
raise: an index failure is logged and the module keeps working (startup hooks must not raise)."""

from __future__ import annotations

import logging

from . import config as C

logger = logging.getLogger("world_market")

# every collection, one place
COLL = {
    "settings": "wmi_settings",            # one doc: the collection toggle, schedules, budgets, the write key's hash
    "assets": "wmi_assets",
    "instruments": "wmi_instruments",      # the current spec per instrument
    "instrument_versions": "wmi_instrument_versions",   # every distinct spec seen, with when it was seen
    "sources": "wmi_sources",
    "source_versions": "wmi_source_versions",
    "videos": "wmi_videos",
    "segments": "wmi_segments",            # timestamped transcript segments (cited excerpts, or full where permitted)
    "concepts": "wmi_concepts",            # knowledge articles
    "claims": "wmi_claims",
    "techniques": "wmi_techniques",
    "cards": "wmi_cards",
    "revisions": "wmi_revisions",          # every earlier version of a curated item (cards, claims, ...)
    "cases": "wmi_cases",
    "events": "wmi_events",
    "datasets": "wmi_datasets",
    "bars": "wmi_bars",                    # candles of every dataset: (ds, t)
    "snapshots": "wmi_snapshots",          # ticker snapshots
    "experiments": "wmi_experiments",      # analyses with their definitions, data versions and results
    "jobs": "wmi_jobs",
    "audit": "wmi_audit",
    "ai_usage": "wmi_ai_usage",
    "key_fails": "wmi_key_fails",
}

TEXT_FIELDS = {    # the lexical search index of each searchable collection (MongoDB allows one text index each)
    "concepts": [("title", 10), ("summary", 5), ("body", 1), ("tags", 4)],
    "claims": [("text", 10), ("explanation", 3), ("evidence.excerpt", 1), ("tags", 4)],
    "sources": [("title", 10), ("publisher", 3), ("summary", 4), ("excerpts.text", 1), ("text_sample", 1),
                ("tags", 4)],
    "segments": [("text", 1)],
    "videos": [("title", 10), ("channel", 4), ("summary", 3), ("tags", 4)],
    "techniques": [("name", 10), ("family", 5), ("mechanism", 2), ("summary", 3), ("tags", 4)],
    "cards": [("name", 10), ("family", 5), ("summary", 3), ("entry.value", 2), ("original_wording.text", 1),
              ("tags", 4)],
    "cases": [("title", 10), ("summary", 4), ("lessons", 2), ("tags", 4)],
    "events": [("title", 10), ("notes", 2), ("tags", 4)],
    "experiments": [("title", 10), ("hypothesis", 4), ("summary", 3), ("tags", 4)],
}

INDEXES = {        # collection -> [(keys, options)]
    "instrument_versions": [([("instrument", 1), ("seen_at", -1)], {}), ([("instrument", 1), ("hash", 1)], {"unique": True})],
    "sources": [([("asset", 1), ("kind", 1)], {}), ([("canonical_url", 1)], {"sparse": True})],
    "source_versions": [([("source_id", 1), ("version", -1)], {"unique": True})],
    "videos": [([("asset", 1), ("published_at", -1)], {})],
    "segments": [([("video_id", 1), ("start_s", 1)], {})],
    "concepts": [([("asset", 1), ("category", 1)], {})],
    "claims": [([("asset", 1), ("category", 1), ("class", 1)], {}), ([("evidence.source_id", 1)], {})],
    "techniques": [([("asset", 1), ("family", 1)], {})],
    "cards": [([("asset", 1), ("lifecycle", 1)], {})],
    "revisions": [([("item_id", 1), ("version", -1)], {})],
    "cases": [([("asset", 1), ("start", 1)], {})],
    "events": [([("asset", 1), ("at", 1)], {}), ([("kind", 1), ("at", 1)], {})],
    "bars": [([("ds", 1), ("t", 1)], {"unique": True})],
    "snapshots": [([("instrument", 1), ("t", -1)], {})],
    "experiments": [([("asset", 1), ("analysis", 1), ("computed_at", -1)], {})],
    "jobs": [([("key", 1)], {"unique": True}), ([("state", 1), ("next_run_at", 1), ("priority", -1)], {}),
             ([("kind", 1), ("created_at", -1)], {}), ([("created_at", -1)], {})],
    "audit": [([("t", -1)], {}), ([("target", 1), ("t", -1)], {})],
    "ai_usage": [([("day", 1)], {"unique": True})],
    "key_fails": [([("t", 1)], {"expireAfterSeconds": 3600})],
}

_adb = None


def configured() -> bool:
    return bool(C.DB_URL)


def adb():
    """The async database (Motor) for the API; None when FACTORY_MONGO_URL is not set."""
    global _adb
    if _adb is None and C.DB_URL:
        from motor.motor_asyncio import AsyncIOMotorClient
        _adb = AsyncIOMotorClient(C.DB_URL, serverSelectionTimeoutMS=5000, maxPoolSize=6)[C.DB_NAME]
    return _adb


def sdb(url: str | None = None, name: str | None = None):
    """A sync database (PyMongo) for the worker and the tests."""
    from pymongo import MongoClient
    return MongoClient(url or C.DB_URL, serverSelectionTimeoutMS=8000, maxPoolSize=4)[name or C.DB_NAME]


def col(db, key: str):
    return db[COLL[key]]


def _index_specs():
    for key, specs in INDEXES.items():
        for keys, opts in specs:
            yield key, keys, opts
    for key, fields in TEXT_FIELDS.items():
        # English stemming ("breakouts" finds "breakout"); the language override points at a field no document has,
        # because MongoDB would otherwise read each document's own `language` ("hi", "en") as a stemming language
        # and refuse the ones it does not support
        yield key, [(f, "text") for f, _w in fields], {"weights": {f: w for f, w in fields}, "default_language": "english",
                                                         "language_override": "_text_lang", "name": f"text_{key}"}


def ensure_indexes_sync(db) -> list[str]:
    """Create every index (idempotent). Returns the failures, never raises."""
    bad = []
    for key, keys, opts in _index_specs():
        try:
            col(db, key).create_index(keys, **opts)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{key}: {str(exc)[:160]}")
            logger.warning("[world_market] index on %s failed: %s", key, exc)
    return bad


async def ensure_indexes(db) -> list[str]:
    bad = []
    for key, keys, opts in _index_specs():
        try:
            await col(db, key).create_index(keys, **opts)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{key}: {str(exc)[:160]}")
            logger.warning("[world_market] index on %s failed: %s", key, exc)
    return bad
