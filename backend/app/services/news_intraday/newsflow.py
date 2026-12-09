"""From a raw announcement to a scored event and, when it can be traded, a candidate.

  1. duplicates   the same announcement id is one document by construction; the same content
                  (fingerprint of symbol + subject + text) or a re-filed copy (near-identical
                  text, same stock, within 24 hours) is marked a DUPLICATE of the first and never
                  classified, scored or counted again - and never as corroboration
  2. grouping     documents of one stock, one category, one session (results + press release +
                  presentation) form ONE event group; candidates and trades key on the group
  3. corrections  a correction joins the stock's latest group and suspends its new entries; a
                  withdrawal marks the group WITHDRAWN (no entries; open positions are closed)
  4. classify     the deterministic rules (classify.py) with the company's own figures - TTM
                  revenue and market value for an order; the reported quarter for results
                  (screener.in, checked to be the quarter just reported) - then, only for an
                  unclear result, the optional AI reading (ai.py), validated against the text
  5. score        the news impact score at receipt (it is re-scored at every decision, because
                  freshness changes)
  6. candidate    a clear direction, a tradeable stock and a score that can still qualify
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from app.services.news_intraday import ai, classify, config, data, scoring, store

logger = logging.getLogger("news_intraday.newsflow")
IST = config.IST

PURGE_DAYS = 120
CANDIDATE_MIN_SCORE = 55          # watched from here; a strategy still needs its own threshold to trade
FUND_DAILY_MAX = 80               # screener.in fetches a day (results checks + figures this module needs)
FUND_CACHE_DAYS = 7
RESULTS_RETRY_MIN = 30
RESULTS_MAX_TRIES = 4

stats: dict = {"processed": 0, "duplicates": 0, "classified": 0, "unclassified": 0, "candidates": 0,
               "corrections": 0, "withdrawals": 0, "fund_fetches": 0, "fund_day": None, "errors": 0,
               "last_error": None, "latency_s": []}


def _aware(d):
    if isinstance(d, datetime) and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


# ── company figures ─────────────────────────────────────────────────────────────────

def _ttm_revenue(quarters: dict) -> float | None:
    for name in ("Sales", "Revenue"):
        vals = [v for v in (quarters.get(name) or []) if isinstance(v, (int, float))]
        if len(vals) >= 4:
            return round(sum(vals[-4:]), 2)
    return None


def expected_quarter_end(filed: date) -> date:
    """The quarter a results filing on `filed` reports: the last quarter end before it."""
    y = filed.year
    for m, d in ((12, 31), (9, 30), (6, 30), (3, 31)):
        qe = date(y, m, d)
        if qe < filed:
            return qe
    return date(y - 1, 12, 31)


def _trend_departure(quarters: dict) -> float | None:
    """How far the latest quarter's operating-profit growth (YoY) departs from the average of
    the four quarters before it, in percentage points - the company's own trend, not a forecast."""
    op = quarters.get("Operating Profit") or quarters.get("Financing Profit") or []
    vals = [v if isinstance(v, (int, float)) else None for v in op]
    if len(vals) < 9:
        return None

    def g(i):
        a, b = vals[i], vals[i - 4]
        return None if a is None or b is None or b <= 0 else (a / b - 1) * 100
    latest = g(len(vals) - 1)
    prior = [g(len(vals) - 1 - k) for k in range(1, 5)]
    prior = [x for x in prior if x is not None]
    if latest is None or not prior:
        return None
    return round(latest - sum(prior) / len(prior), 2)


async def fundamentals(symbol: str, *, fresh: bool = False) -> dict | None:
    """The company's figures: this module's own copy, else the shared screener cache (READ only),
    else one screener.in fetch (budgeted) stored in this module's database."""
    c = store.coll(store.FUNDAMENTALS)
    mine = await c.find_one({"_id": symbol})
    now = datetime.now(timezone.utc)
    if mine and not fresh and now - _aware(mine.get("fetched_at") or now - timedelta(days=99)) < timedelta(days=FUND_CACHE_DAYS):
        return mine
    if not fresh:
        try:
            from app.core.db import screener_fundamentals_collection
            shared = await screener_fundamentals_collection.find_one(
                {"_id": symbol}, {"quarters": 1, "quarters_periods": 1, "ratios": 1, "fetched_at": 1, "name": 1,
                                  "sector": 1, "industry": 1, "basis": 1})
            if shared and shared.get("quarters"):
                return {"_id": symbol, **shared, "source": "shared screener cache (read-only)"}
        except Exception:  # noqa: BLE001
            pass
    day = datetime.now(IST).date().isoformat()
    if stats["fund_day"] != day:
        stats.update(fund_day=day, fund_fetches=0)
    if stats["fund_fetches"] >= FUND_DAILY_MAX:
        return mine
    stats["fund_fetches"] += 1
    try:
        from app.services import screener_in
        parsed = await screener_in.fetch_company(symbol)
    except Exception as exc:  # noqa: BLE001
        logger.info("news_intraday: screener.in fetch for %s failed: %s", symbol, exc)
        return mine
    doc = {"_id": symbol, "quarters": parsed.get("quarters") or {}, "quarters_periods": parsed.get("quarters_periods") or [],
           "ratios": parsed.get("ratios") or {}, "name": parsed.get("name"), "sector": parsed.get("sector"),
           "industry": parsed.get("industry"), "basis": parsed.get("basis"), "source_url": parsed.get("source_url"),
           "fetched_at": now, "source": "screener.in (fetched by this module)"}
    try:
        from app.services.screener_in import latest_quarter_end
        lq = latest_quarter_end(parsed)
        doc["latest_quarter_end"] = lq.isoformat() if lq else None
    except Exception:  # noqa: BLE001
        doc["latest_quarter_end"] = None
    await c.replace_one({"_id": symbol}, doc, upsert=True)
    return doc


async def cached_figures(symbol: str) -> tuple[float | None, float | None]:
    """TTM revenue and market value from figures already held - never a new fetch."""
    f = None
    try:
        f = await store.coll(store.FUNDAMENTALS).find_one({"_id": symbol}, {"quarters": 1, "ratios": 1})
        if not f:
            from app.core.db import screener_fundamentals_collection
            f = await screener_fundamentals_collection.find_one({"_id": symbol}, {"quarters": 1, "ratios": 1})
    except Exception:  # noqa: BLE001
        f = None
    return figures_of(f)


def figures_of(f: dict | None) -> tuple[float | None, float | None]:
    if not f:
        return None, None
    rev = _ttm_revenue(f.get("quarters") or {})
    mcap = (f.get("ratios") or {}).get("Market Cap")
    return rev, (float(mcap) if isinstance(mcap, (int, float)) and mcap > 0 else None)


async def results_analysis(symbol: str, filed: datetime) -> dict | None:
    """results_strength's reading of the quarter just reported - or a 'not matched yet' marker
    when screener.in still shows an older quarter (then the results are NOT judged)."""
    from app.services import results_strength
    f = await fundamentals(symbol, fresh=True)
    if not f or not f.get("quarters"):
        return None
    try:
        a = results_strength.analyse(f)
    except Exception:  # noqa: BLE001
        return None
    exp = expected_quarter_end(filed.astimezone(IST).date())
    lq = f.get("latest_quarter_end")
    if lq is None:
        try:
            from app.services.screener_in import latest_quarter_end
            v = latest_quarter_end(f)
            lq = v.isoformat() if v else None
        except Exception:  # noqa: BLE001
            lq = None
    a["expected_quarter_end"] = exp.isoformat()
    a["reported_quarter_end"] = lq
    a["quarter_matches"] = lq == exp.isoformat()
    a["trend_departure_pts"] = _trend_departure(f.get("quarters") or {})
    a["fetched_at"] = f.get("fetched_at")
    a["source"] = f.get("source")
    return a


# ── the pipeline ────────────────────────────────────────────────────────────────────

async def _is_duplicate(doc: dict) -> dict | None:
    c = store.coll(store.EVENTS)
    same = await c.find_one({"fingerprint": doc["fingerprint"], "duplicate_of": None, "_id": {"$ne": doc["_id"]}},
                            {"_id": 1, "group_id": 1, "classification": 1})
    if same:
        return same
    since = doc["disseminated_at"] - timedelta(hours=24)
    async for e in c.find({"symbol": doc["symbol"], "disseminated_at": {"$gte": since}, "duplicate_of": None,
                           "_id": {"$ne": doc["_id"]}}, {"_id": 1, "group_id": 1, "headline": 1, "summary": 1,
                                                         "classification": 1}).limit(30):
        if (classify.similarity(e.get("summary"), doc["summary"]) >= 0.9
                and classify.similarity(e.get("headline"), doc["headline"]) >= 0.8 and len(doc["summary"]) >= 80):
            return e
    return None


async def _group_for(doc: dict, category: str, correction: str | None) -> tuple[str, str | None]:
    """(group id, the group a correction/withdrawal applies to)."""
    c = store.coll(store.EVENTS)
    if correction:
        since = doc["disseminated_at"] - timedelta(days=3)
        q = {"symbol": doc["symbol"], "duplicate_of": None, "disseminated_at": {"$gte": since},
             "_id": {"$ne": doc["_id"]}, "classification.correction": None}
        prev = None
        async for e in c.find(q, {"group_id": 1, "classification.category": 1}).sort("disseminated_at", -1).limit(20):
            if prev is None or (e.get("classification") or {}).get("category") == category:
                prev = e
                if (e.get("classification") or {}).get("category") == category:
                    break
        if prev:
            return prev["group_id"], prev["group_id"]
        return doc["_id"], None
    if category in ("other", "routine_compliance", "clarification"):
        return doc["_id"], None
    g = await c.find_one({"symbol": doc["symbol"], "session_day": doc["session_day"], "duplicate_of": None,
                          "classification.category": category, "_id": {"$ne": doc["_id"]}}, {"group_id": 1})
    return (g["group_id"] if g else doc["_id"]), None


async def tradeable(symbol: str) -> dict | None:
    """Tier A (streamed) or tier B (an Angel-quotable EQ stock), with its token; None otherwise."""
    uni = await data.universe()
    m = uni.get(symbol)
    if m:
        return {"tier": "A", "token": str(m["token"]), "exchange": m.get("exchange") or "NSE", "cas": m.get("cas"),
                "turnover_cr": m.get("turnover_cr")}
    ins = await data.instrument(symbol)
    if ins and (ins.get("series") in (None, "EQ")):
        return {"tier": "B", "token": ins["token"], "exchange": ins.get("exchange") or "NSE", "cas": ins.get("cas"),
                "turnover_cr": None}
    return None


async def classify_event(doc: dict, now: datetime, allow_ai: bool = True) -> classify.Classification:
    """The deterministic reading with the company's figures; the AI only for an unclear one."""
    first = classify.classify(doc["headline"], doc["summary"])
    rev = mcap = None
    results = None
    if first.category in ("order_win", "order_prospect", "order_cancellation", "mna", "buyback") and classify.amounts(doc["summary"]):
        f = await fundamentals(doc["symbol"])
        rev, mcap = figures_of(f)
    if first.category == "results":
        tries = (doc.get("results_check") or {}).get("tries", 0)
        if tries < RESULTS_MAX_TRIES:
            results = await results_analysis(doc["symbol"], doc["disseminated_at"])
            doc["results_check"] = {"tries": tries + 1, "last_at": now,
                                    "matched": bool(results and results.get("quarter_matches")),
                                    "reported": (results or {}).get("reported_quarter_end"),
                                    "expected": (results or {}).get("expected_quarter_end")}
    cls = classify.classify(doc["headline"], doc["summary"], ttm_revenue_cr=rev, mcap_cr=mcap, results=results)
    if results is not None:
        cls.figures.setdefault("results_check", {k: results.get(k) for k in ("expected_quarter_end",
                                                                              "reported_quarter_end",
                                                                              "quarter_matches")})
    if cls.direction is None and cls.category != "results" and not cls.correction and allow_ai:
        ext = doc.get("external_label")
        reading = None
        if ext and isinstance(ext.get("label"), dict):
            lab = ext["label"]
            dmap = {"positive": "positive", "negative": "negative"}.get(lab.get("direction"), "unclear")
            reading = {"model": ext.get("model"), "provider": ext.get("provider"),
                       "prompt_version": ext.get("prompt_version"), "answer": {"category": "other", "direction": dmap,
                                                                                 "evidence": lab.get("evidence") or "",
                                                                                 "amounts": []},
                       "source": "existing classifier (market_events)"}
            reading["valid"] = classify.quote_in_text(reading["answer"]["evidence"], f"{doc['headline']}. {doc['summary']}")
        elif doc.get("tradeable") and len(doc["summary"]) >= 60:
            reading = await ai.read(doc["headline"], doc["summary"], doc["symbol"], doc.get("company"))
        if reading:
            doc["ai"] = {k: v for k, v in reading.items() if k != "answer"} | {"answer": reading.get("answer")}
            cls = ai.apply(cls, reading)
    return cls


async def process(raws: list[dict], now: datetime, gates: dict) -> dict:
    """Store, de-duplicate, classify, score and (where it can trade) list as a candidate."""
    from app.services import market_calendar
    from app.services.news_intraday import collector
    out = {"new": 0, "duplicates": 0, "candidates": 0, "withdrawn_groups": [], "corrected_groups": []}
    ev_coll = store.coll(store.EVENTS)
    ai.begin_batch(now)
    for r in raws:
        try:
            doc = dict(r)
            doc["disseminated_at"] = _aware(doc["disseminated_at"])
            doc["first_received_at"] = _aware(doc["first_received_at"])
            ev_timing, session_day = scoring.timing(doc["disseminated_at"], market_calendar.is_listed_trading_day,
                                                    market_calendar.next_trading_day)
            doc.update(timing=ev_timing, session_day=session_day, duplicate_of=None,
                       fingerprint=classify.fingerprint(doc["symbol"], doc["headline"], doc["summary"]),
                       ingestion_latency_s=round((doc["first_received_at"] - doc["disseminated_at"]).total_seconds(), 1))
            dup = await _is_duplicate(doc)
            if dup:
                doc.update(status="duplicate", duplicate_of=dup["_id"], group_id=dup.get("group_id") or dup["_id"],
                           classification=dup.get("classification"), purge_at=now + timedelta(days=PURGE_DAYS),
                           processed_at=now)
                await _insert(ev_coll, doc)
                collector.mark_seen(doc)
                out["duplicates"] += 1
                stats["duplicates"] += 1
                continue
            sectors, names = await data.sectors([doc["symbol"]])
            doc["sector"] = sectors.get(doc["symbol"])
            doc["company"] = doc.get("company") or names.get(doc["symbol"])
            doc["sector_index"] = data.sector_index(doc["sector"], doc.get("nse_industry"))
            trd = await tradeable(doc["symbol"])
            doc["tradeable"] = bool(trd)
            doc["tier"] = (trd or {}).get("tier")
            cls = await classify_event(doc, now)
            doc["classification"] = cls.as_dict()
            doc["classified_at"] = data.utcnow()
            gid, applies_to = await _group_for(doc, cls.category, cls.correction)
            doc["group_id"] = gid
            if cls.correction:
                doc["corrects_group"] = applies_to
                if applies_to:
                    if cls.correction == "withdrawal":
                        out["withdrawn_groups"].append(applies_to)
                        stats["withdrawals"] += 1
                    else:
                        out["corrected_groups"].append(applies_to)
                        stats["corrections"] += 1
            frac, label, expired = scoring.freshness(ev_timing, session_day, doc["disseminated_at"], now, gates)
            ns = scoring.news_score(doc["classification"], reliability=doc.get("source_reliability", 1.0),
                                    freshness_frac=frac, independent_sources=0)
            doc["score_at_receipt"] = {**ns, "freshness_label": label, "expired": expired}
            doc["direction_label"] = doc["classification"]["direction_label"]
            q = data.stream_quote(doc["symbol"], now) if doc["tier"] == "A" else None
            doc["price_at_detection"] = q["ltp"] if q else None
            doc["price_source"] = "stream" if q else None
            doc["processed_at"] = data.utcnow()
            doc["processing_latency_s"] = round((doc["processed_at"] - doc["first_received_at"]).total_seconds(), 2)
            d = doc["classification"]["direction"]
            today = now.astimezone(IST).date().isoformat()
            can = (d in (1, -1) and doc["tradeable"] and not cls.correction and session_day >= today
                   and (ns["total"] + (15 - ns["parts"]["freshness"])) >= CANDIDATE_MIN_SCORE)
            if cls.direction is None and cls.category not in ("results",):
                doc["status"] = "unclassified" if cls.category == "other" else "unclear"
            elif can:
                doc["status"] = "candidate"
            elif expired:
                doc["status"] = "expired"
            else:
                doc["status"] = "ignored"
            if doc["status"] in ("ignored", "unclassified", "unclear") and ns["total"] < 45:
                doc["purge_at"] = now + timedelta(days=PURGE_DAYS)
            if cls.category == "results" and d is None and (doc.get("results_check") or {}).get("tries", 0) < RESULTS_MAX_TRIES:
                doc["status"] = "awaiting_figures"
            await _insert(ev_coll, doc)
            collector.mark_seen(doc)
            out["new"] += 1
            stats["processed"] += 1
            stats["classified" if d is not None else "unclassified"] += 1
            lat = stats["latency_s"]
            lat.append(doc["ingestion_latency_s"])
            del lat[:-200]
            if doc["status"] == "candidate":
                await upsert_candidate(doc, trd, now)
                out["candidates"] += 1
                stats["candidates"] += 1
        except Exception as exc:  # noqa: BLE001 - one bad item never stops the rest
            stats["errors"] += 1
            stats["last_error"] = f"{type(exc).__name__}: {exc}"[:300]
            logger.exception("news_intraday: processing %s failed", r.get("_id"))
    return out


async def _insert(c, doc: dict) -> None:
    try:
        await c.insert_one(doc)
    except Exception as exc:  # noqa: BLE001 - already stored by an earlier poll
        if "duplicate" not in str(exc).lower() and "E11000" not in str(exc) and type(exc).__name__ != "DuplicateKeyError":
            raise


async def upsert_candidate(ev: dict, trd: dict | None, now: datetime) -> None:
    """One candidate per session, stock and event group; the strongest document represents it."""
    c = store.coll(store.CANDIDATES)
    key = f"{ev['session_day']}:{ev['symbol']}:{ev['group_id']}"
    cur = await c.find_one({"_id": key}, {"news_score_at_receipt": 1, "event_id": 1})
    score = ev["score_at_receipt"]["total"]
    eligible_from = max(ev["processed_at"], ev["first_received_at"])
    base = {"session": ev["session_day"], "symbol": ev["symbol"], "group_id": ev["group_id"],
            "company": ev.get("company"), "sector": ev.get("sector"), "sector_index": ev.get("sector_index"),
            "tier": (trd or {}).get("tier"), "token": (trd or {}).get("token"), "exchange": (trd or {}).get("exchange"),
            "cas": (trd or {}).get("cas"), "turnover_cr": (trd or {}).get("turnover_cr"), "created_at": now,
            "status": "watching", "decisions": {}}
    if cur is None:
        try:
            await c.insert_one({"_id": key, **base, "event_id": ev["_id"], "category": ev["classification"]["category"],
                                "direction": ev["classification"]["direction"], "timing": ev["timing"],
                                "news_score_at_receipt": score, "eligible_from": eligible_from,
                                "disseminated_at": ev["disseminated_at"], "documents": [ev["_id"]]})
            return
        except Exception:  # noqa: BLE001 - created a moment ago by the same cycle
            cur = await c.find_one({"_id": key}, {"news_score_at_receipt": 1, "event_id": 1})
    upd: dict = {"$addToSet": {"documents": ev["_id"]}}
    if cur and score > float(cur.get("news_score_at_receipt") or 0):
        upd["$set"] = {"event_id": ev["_id"], "news_score_at_receipt": score,
                       "direction": ev["classification"]["direction"], "category": ev["classification"]["category"]}
    await c.update_one({"_id": key}, upd)


async def retry_results(now: datetime, gates: dict) -> int:
    """Results filed before screener.in showed the new quarter: look again every 30 minutes,
    a few times; once the quarter matches, the event is re-classified and may become a candidate."""
    c = store.coll(store.EVENTS)
    today = now.astimezone(IST).date().isoformat()
    n = 0
    async for doc in c.find({"status": "awaiting_figures", "session_day": {"$gte": today}}).limit(20):
        last = _aware((doc.get("results_check") or {}).get("last_at"))
        if last and now - last < timedelta(minutes=RESULTS_RETRY_MIN):
            continue
        cls = await classify_event(doc, now, allow_ai=False)
        frac, label, expired = scoring.freshness(doc["timing"], doc["session_day"], _aware(doc["disseminated_at"]), now, gates)
        ns = scoring.news_score(cls.as_dict(), reliability=1.0, freshness_frac=frac, independent_sources=0)
        d = cls.direction
        status = doc["status"]
        if d in (1, -1) and doc.get("tradeable") and not expired:
            status = "candidate"
        elif (doc.get("results_check") or {}).get("tries", 0) >= RESULTS_MAX_TRIES:
            status = "unclear"
        await c.update_one({"_id": doc["_id"]}, {"$set": {
            "classification": cls.as_dict(), "classified_at": data.utcnow(), "status": status,
            "results_check": doc.get("results_check"), "score_at_receipt": {**ns, "freshness_label": label,
                                                                             "expired": expired},
            "direction_label": cls.as_dict()["direction_label"], "processed_at": data.utcnow()}})
        if status == "candidate":
            doc.update(classification=cls.as_dict(), score_at_receipt={**ns}, processed_at=data.utcnow())
            trd = await tradeable(doc["symbol"])
            await upsert_candidate(doc, trd, now)
            n += 1
    return n
