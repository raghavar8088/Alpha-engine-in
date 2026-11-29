"""What the World Market Info page reads. Every view says where its numbers come from and how fresh they are; data
that is not there is reported as unavailable (None with a reason), never as a zero."""

from __future__ import annotations

import time

from . import config as C
from .store import col

LIVE = {"retired": {"$ne": True}}
LIST_FIELDS = {
    "concepts": {"title": 1, "category": 1, "summary": 1, "topics": 1, "claim_ids": 1, "source_ids": 1, "review": 1,
                 "gaps": 1, "version": 1, "updated_at": 1},
    "claims": {"text": 1, "category": 1, "class": 1, "strength": 1, "scope": 1, "evidence.source_id": 1,
               "evidence.stance": 1, "evidence.locator": 1, "review": 1, "version": 1},
    "sources": {"title": 1, "kind": 1, "publisher": 1, "url": 1, "published": 1, "retrieved_at": 1, "access_status": 1,
                "authority": 1, "storage": 1, "categories": 1, "origin": 1, "review": 1, "refresh": 1, "fetch.status": 1,
                "fetch.fetched_at": 1, "latest_version": 1, "versions_n": 1},
    "videos": {"title": 1, "channel": 1, "url": 1, "published": 1, "language": 1, "duration_s": 1, "access": 1,
               "transcript.source": 1, "transcript.words": 1, "transcript.quality": 1, "extraction": 1,
               "discovery": 1, "techniques": 1, "summary": 1, "origin": 1, "review": 1, "relevance": 1},
    "techniques": {"name": 1, "family": 1, "category": 1, "summary": 1, "evidence_level": 1, "evidence_note": 1,
                   "testability": 1, "data_status": 1, "claim_ids": 1},
    "cards": {"name": 1, "family": 1, "card_version": 1, "direction": 1, "timeframes": 1, "lifecycle": 1,
              "testability": 1, "is_variant": 1, "parent": 1, "missing": 1, "summary": 1, "technique": 1,
              "instrument": 1, "venue": 1, "chart_dependent": 1, "lifecycle_note": 1, "validation.status": 1},
    "cases": {"title": 1, "category": 1, "start": 1, "end": 1, "summary": 1, "tags": 1, "delta_window": 1},
    "events": {"title": 1, "kind": 1, "at": 1, "status": 1, "importance": 1, "time_local": 1, "notes": 1,
               "source_ids": 1},
    "experiments": {"title": 1, "analysis": 1, "summary": 1, "n": 1, "start": 1, "end": 1, "computed_at": 1,
                    "dataset.id": 1, "dataset.version": 1, "oos_status": 1},
}


def _age(t) -> float | None:
    return round(time.time() - float(t), 1) if t else None


async def _count(db, key, q):
    return await col(db, key).count_documents(q)


async def overview(db, asset: str) -> dict:
    a = {"asset": asset, **LIVE}
    counts = {k: await _count(db, k, a) for k in ("concepts", "claims", "sources", "videos", "techniques", "cards",
                                                  "cases", "events")}
    counts["segments"] = await _count(db, "segments", {"asset": asset})
    counts["experiments"] = await _count(db, "experiments", {"asset": asset, "latest": True})
    by_class = {r["_id"]: r["n"] for r in await col(db, "claims").aggregate(
        [{"$match": a}, {"$group": {"_id": "$class", "n": {"$sum": 1}}}]).to_list(50)}
    vids = {r["_id"]: r["n"] for r in await col(db, "videos").aggregate(
        [{"$match": a}, {"$group": {"_id": "$access.transcript", "n": {"$sum": 1}}}]).to_list(20)}
    cards = {r["_id"]: r["n"] for r in await col(db, "cards").aggregate(
        [{"$match": a}, {"$group": {"_id": "$lifecycle", "n": {"$sum": 1}}}]).to_list(20)}
    st = await col(db, "settings").find_one({"_id": "settings"}) or {}
    w = st.get("worker") or {}
    snap = await col(db, "snapshots").find_one({"asset": asset}, sort=[("observed_at", -1)])
    exps = await col(db, "experiments").find({"asset": asset, "latest": True}, LIST_FIELDS["experiments"]).to_list(50)
    jobs24 = {r["_id"]: r["n"] for r in await col(db, "jobs").aggregate(
        [{"$match": {"updated_at": {"$gte": time.time() - 86400}}}, {"$group": {"_id": "$state", "n": {"$sum": 1}}}]).to_list(20)}
    return {"asset": asset, "asset_name": C.ASSETS[asset]["name"], "venue": C.VENUE_LABEL, "counts": counts,
            "claims_by_class": by_class, "videos_by_transcript": vids, "cards_by_lifecycle": cards,
            "collection_on": st.get("collection_on", True) is not False,
            "worker": {"state": w.get("state"), "note": w.get("note"), "age_s": _age(w.get("at")),
                       "version": w.get("version"), "alive": bool(w.get("at")) and _age(w.get("at")) < 180},
            "seed": st.get("seed"), "jobs_24h": jobs24,
            "market": _snap_view(snap), "experiments": exps,
            "notes": ["Research only: nothing here places, changes or cancels an order.",
                      "Coverage is counted against an expandable taxonomy; it is never exhaustive.",
                      "Search is lexical (MongoDB text indexes), not semantic."]}


def _snap_view(s: dict | None) -> dict | None:
    if not s:
        return None
    s = {k: v for k, v in s.items() if k != "_id"}
    s["age_s"] = _age(s.get("observed_at"))
    s["stale"] = s["age_s"] is None or s["age_s"] > 900
    return s


async def taxonomy(db, asset: str) -> dict:
    a = {"asset": asset, **LIVE}
    cons = await col(db, "concepts").find(a, {"title": 1, "category": 1, "topics": 1}).to_list(2000)
    claims = {r["_id"]: r["n"] for r in await col(db, "claims").aggregate(
        [{"$match": a}, {"$group": {"_id": "$category", "n": {"$sum": 1}}}]).to_list(50)}
    srcs = {r["_id"]: r["n"] for r in await col(db, "sources").aggregate(
        [{"$match": a}, {"$unwind": "$categories"}, {"$group": {"_id": "$categories", "n": {"$sum": 1}}}]).to_list(50)}
    out = []
    for cat, label in C.CATEGORIES.items():
        mine = [c for c in cons if c.get("category") == cat]
        # an article names the topics it covers as "category.topic", and may cover a topic of another category
        # (the funding article covers delta_venue.funding_fees, for example)
        topics = []
        for k, v in C.TOPICS.get(cat, {}).items():
            q = f"{cat}.{k}"
            arts = [{"id": c["_id"], "title": c["title"]} for c in cons if q in (c.get("topics") or [])]
            topics.append({"key": q, "label": v, "covered": bool(arts), "articles": arts})
        out.append({"category": cat, "label": label, "articles": len(mine), "claims": claims.get(cat, 0),
                    "sources": srcs.get(cat, 0), "topics": topics,
                    "topics_covered": sum(t["covered"] for t in topics), "topics_total": len(topics)})
    tot = sum(x["topics_total"] for x in out)
    cov = sum(x["topics_covered"] for x in out)
    return {"asset": asset, "categories": out, "topics_covered": cov, "topics_total": tot,
            "note": "A topic counts as covered when at least one knowledge article addresses it; covered is not complete."}


async def list_items(db, key: str, asset: str, filt: dict | None = None, limit: int = 200, skip: int = 0,
                     sort=None) -> dict:
    q = {"asset": asset, **LIVE, **(filt or {})}
    total = await col(db, key).count_documents(q)
    cur = col(db, key).find(q, LIST_FIELDS.get(key))
    if sort:
        cur = cur.sort(sort)
    rows = await cur.skip(skip).limit(min(limit, 500)).to_list(min(limit, 500))
    return {"total": total, "items": rows, "skip": skip, "limit": limit}


async def item(db, key: str, iid: str) -> dict | None:
    doc = await col(db, key).find_one({"_id": iid})
    if doc is None:
        return None
    doc.pop("write_key", None)
    if key == "claims":
        ids = [e.get("source_id") for e in doc.get("evidence") or []]
        doc["sources"] = await _resolve(db, ids)
        doc["concepts"] = await col(db, "concepts").find({"claim_ids": iid}, {"title": 1}).to_list(50)
        doc["techniques"] = await col(db, "techniques").find({"claim_ids": iid}, {"name": 1}).to_list(50)
    elif key == "sources":
        doc["versions"] = await col(db, "source_versions").find({"source_id": iid}, {"text_sample": 0}).sort(
            "version", -1).to_list(50)
        doc["cited_by"] = await col(db, "claims").find({"evidence.source_id": iid}, {"text": 1, "class": 1}).to_list(200)
    elif key == "videos":
        doc["segments"] = await col(db, "segments").find({"video_id": iid}).sort("start_s", 1).to_list(3000)
        doc["cited_by"] = await col(db, "claims").find({"evidence.source_id": iid}, {"text": 1, "class": 1}).to_list(200)
        doc["cards"] = await col(db, "cards").find({"sources.source_id": iid}, {"name": 1, "lifecycle": 1}).to_list(50)
    elif key == "concepts":
        doc["claims"] = await col(db, "claims").find({"_id": {"$in": doc.get("claim_ids") or []}}).to_list(200)
        doc["sources"] = await _resolve(db, doc.get("source_ids") or [])
    elif key == "techniques":
        doc["claims"] = await col(db, "claims").find({"_id": {"$in": doc.get("claim_ids") or []}}, {"text": 1, "class": 1}).to_list(200)
        doc["sources"] = await _resolve(db, doc.get("source_ids") or [])
        doc["cards"] = await col(db, "cards").find({"technique": iid}, {"name": 1, "lifecycle": 1, "is_variant": 1}).to_list(50)
    elif key == "cards":
        ids = [s.get("source_id") for s in doc.get("sources") or []]
        doc["resolved_sources"] = await _resolve(db, ids)
        doc["revisions"] = await col(db, "revisions").find({"item_id": iid}, {"doc": 0}).sort("version", -1).to_list(50)
        doc["variants"] = await col(db, "cards").find({"parent": iid}, {"name": 1, "lifecycle": 1}).to_list(50)
    elif key in ("cases", "events"):
        ids = list(doc.get("source_ids") or []) + [s for t in doc.get("timeline") or [] for s in t.get("source_ids") or []]
        doc["sources"] = await _resolve(db, ids)
    return doc


async def _resolve(db, ids) -> list[dict]:
    ids = [i for i in dict.fromkeys(ids) if i]
    s = {x["_id"]: x for x in await col(db, "sources").find(
        {"_id": {"$in": ids}}, {"title": 1, "url": 1, "publisher": 1, "kind": 1, "published": 1, "authority": 1,
                                "access_status": 1}).to_list(500)}
    v = {x["_id"]: {**x, "kind": "creator_video", "publisher": x.get("channel")} for x in await col(db, "videos").find(
        {"_id": {"$in": ids}}, {"title": 1, "url": 1, "channel": 1, "published": 1, "access": 1}).to_list(500)}
    return [s.get(i) or v.get(i) or {"_id": i, "missing": True} for i in ids]


async def market(db, asset: str) -> dict:
    snap = await col(db, "snapshots").find_one({"asset": asset}, sort=[("observed_at", -1)])
    recent = await col(db, "snapshots").find({"asset": asset, "observed_at": {"$gte": time.time() - 86400}},
                                             {"_id": 0, "observed_at": 1, "mark": 1, "index": 1, "spread_bp": 1,
                                              "oi_btc": 1, "funding_rate_pct": 1}).sort("observed_at", 1).to_list(400)
    insts = await col(db, "instruments").find({"asset": asset}).to_list(20)
    for i in insts:
        i["versions"] = await col(db, "instrument_versions").count_documents({"instrument": i["_id"]})
        i["age_s"] = _age(i.get("observed_at"))
    ds = await col(db, "datasets").find({}).to_list(50)
    for d in ds:
        d["age_s"] = _age(d.get("last_bar_close"))
    return {"asset": asset, "latest": _snap_view(snap), "last_24h": recent, "instruments": insts, "datasets": ds,
            "unavailable": [
                {"what": "Liquidation events", "why": "Delta's public API has no liquidation feed (its socket refuses "
                                                     "the channel); estimated liquidation levels are never shown as events"},
                {"what": "Order-flow history (trades, CVD, footprints)", "why": "not reconstructed from candles; only the "
                                                                                 "top of book is sampled, every 5 minutes"},
                {"what": "On-chain metrics", "why": "no on-chain provider key is configured (Glassnode needs a paid key); "
                                                     "methodology is in the knowledge base"},
                {"what": "ETF flows and macro series", "why": "no provider configured; the event calendar holds "
                                                             "scheduled releases from official calendars"},
                {"what": "BTC history before Delta's book was liquid", "why": "Delta India listed BTCUSD on 18 Dec 2023 "
                                                                             "but its book was nearly empty until March "
                                                                             "2024, so analyses start on 23 Mar 2024; "
                                                                             "other venues' history is never substituted"}]}


async def bars(db, ds: str, t0: float | None = None, t1: float | None = None, limit: int = 2000) -> dict:
    if ds not in C.DATASETS:
        return {"error": "unknown dataset"}
    q = {"ds": ds}
    if t0 or t1:
        q["t"] = {**({"$gte": int(t0)} if t0 else {}), **({"$lte": int(t1)} if t1 else {})}
    n = await col(db, "bars").count_documents(q)
    step = max(1, n // max(1, min(limit, 5000)))
    rows = await col(db, "bars").find(q, {"_id": 0, "t": 1, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "rev": 1}).sort(
        "t", 1).to_list(n if n <= 20000 else 20000)
    return {"ds": ds, "meta": C.DATASETS[ds], "rows": rows[::step], "n": n, "every": step,
            "note": "downsampled for display (every Nth bar)" if step > 1 else None}


async def coverage(db, asset: str) -> dict:
    a = {"asset": asset, **LIVE}
    tax = await taxonomy(db, asset)
    kinds = {r["_id"]: r["n"] for r in await col(db, "sources").aggregate(
        [{"$match": a}, {"$group": {"_id": "$kind", "n": {"$sum": 1}}}]).to_list(50)}
    auth = {r["_id"]: r["n"] for r in await col(db, "sources").aggregate(
        [{"$match": a}, {"$group": {"_id": "$authority", "n": {"$sum": 1}}}]).to_list(50)}
    access = {r["_id"]: r["n"] for r in await col(db, "sources").aggregate(
        [{"$match": a}, {"$group": {"_id": "$access_status", "n": {"$sum": 1}}}]).to_list(50)}
    one_source = await col(db, "claims").count_documents({**a, "evidence.1": {"$exists": False}})
    contradicted = await col(db, "claims").count_documents({**a, "evidence.stance": "contradicts"})
    unreviewed = await col(db, "sources").count_documents({**a, "review.status": "unreviewed"})
    vids = await col(db, "videos").find(a, {"access": 1, "transcript.source": 1, "extraction.status": 1}).to_list(5000)
    channels = await col(db, "videos").distinct("channel", a)
    ds = await col(db, "datasets").find({}).to_list(50)
    refresh = {r["_id"]: r["n"] for r in await col(db, "sources").aggregate(
        [{"$match": a}, {"$group": {"_id": "$refresh.result", "n": {"$sum": 1}}}]).to_list(20)}
    return {"asset": asset, "taxonomy": tax, "sources_by_kind": kinds, "sources_by_authority": auth,
            "sources_by_access": access, "sources_refresh": refresh, "unreviewed_sources": unreviewed,
            "claims_with_one_source": one_source, "claims_with_contradicting_evidence": contradicted,
            "videos": {"total": len(vids), "channels": len([c for c in channels if c]),
                       "with_transcript": sum(1 for v in vids if (v.get("access") or {}).get("transcript")
                                              in ("full_captions", "auto_captions", "user_supplied", "partial")),
                       "metadata_only": sum(1 for v in vids if (v.get("access") or {}).get("transcript") == "none"),
                       "extracted": sum(1 for v in vids if (v.get("extraction") or {}).get("status") == "extracted"),
                       "frames_inspected": sum(1 for v in vids if (v.get("access") or {}).get("frames") != "not_inspected")},
            "datasets": [{k: d.get(k) for k in ("_id", "rows", "start", "end", "missing_bars", "flat_bars",
                                                 "zero_volume_bars", "liquid_from", "liquidity_rule", "revised_bars",
                                                 "resolution", "units", "reference", "source", "described_at")}
                         for d in ds],
            "independence_note": "Claims repeated across sites are not counted as independent: each claim lists its own "
                                 "evidence and says when sources copy one another."}


async def jobs_list(db, state: str | None = None, kind: str | None = None, limit: int = 100) -> dict:
    q = {}
    if state:
        q["state"] = state
    if kind:
        q["kind"] = kind
    rows = await col(db, "jobs").find(q, {"payload.text": 0, "history": {"$slice": -6}}).sort(
        "created_at", -1).limit(min(limit, 300)).to_list(min(limit, 300))
    by = {r["_id"]: r["n"] for r in await col(db, "jobs").aggregate(
        [{"$group": {"_id": "$state", "n": {"$sum": 1}}}]).to_list(20)}
    return {"jobs": rows, "by_state": by, "kinds": C.JOB_KINDS}


async def settings_view(db) -> dict:
    st = await col(db, "settings").find_one({"_id": "settings"}) or {}
    w = st.get("worker") or {}
    from .ask import spent_today
    return {"collection_on": st.get("collection_on", True) is not False,
            "schedules": {**C.SCHEDULED, **(st.get("schedules") or {})}, "write_key_set": bool(st.get("write_key")),
            "worker": {**w, "age_s": _age(w.get("at"))}, "seed": st.get("seed"),
            "limits": {"max_queued_requests": C.MAX_QUEUED_REQUESTS, "max_requests_per_hour": C.MAX_REQUESTS_PER_HOUR,
                       "fetch_max_bytes": C.FETCH_MAX_BYTES, "fetch_timeout_s": C.FETCH_TIMEOUT_S,
                       "host_min_interval_s": C.HOST_MIN_INTERVAL_S, "retention_days": C.RETENTION_DAYS},
            "ai": {"daily_budget_usd": C.AI_DAILY_USD, "spent_today_usd": round(await spent_today(db), 6),
                   "model": C.AI_MODEL, "configured": __import__("os").getenv("ANTHROPIC_API_KEY", "") != ""},
            "database": C.DB_NAME, "isolation": "no trading credentials; the worker runs in its own container; writes "
                                                "need the module's write key"}
