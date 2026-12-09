"""Where the news comes from - and only from where it may.

CONNECTED
  NSE corporate announcements, through the app's ONE shared NSE session (nse_client: its
  cookies, its 0.6-second pacing, its retries) and the same endpoint and parser the existing
  event classifier uses. The existing classifier's own store (alpha_engine_intraday.market_events,
  every 5 minutes, 08:30-15:35) is READ first; this module adds only what that job does not
  cover - a 60-second cadence in the session, and the evening, the night and closed days, when
  results and board outcomes are filed and that job is asleep. Nothing is written to its store.

NOT CONNECTED (see the module's System Health)
  BSE announcements - an API exists, but its terms for automated use were not verified.
  Moneycontrol, Economic Times, Business Standard, CNBC-TV18, Reuters, Mint, Financial Express,
  BusinessLine - each needs a licensed feed or API credentials; none is configured, and no page
  is scraped or paywall bypassed. Their absence is why corroboration scores 0 today.

Back-off: a failed poll doubles the interval (to 15 minutes at most), so a refusing NSE is not
hammered and the session every other module shares is not put at risk.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from app.services.news_intraday import classify, config, store

logger = logging.getLogger("news_intraday.collector")
IST = config.IST

ANN_API = "/api/corporate-announcements?index=equities&from_date={d}&to_date={d}"
ANN_REFERER = "/companies-listing/corporate-filings-announcements"

SOURCES = [
    {"id": "nse_announcements", "name": "NSE corporate announcements", "kind": "exchange filing",
     "status": "connected", "reliability": 1.0,
     "detail": "Shared NSE session; polled every 60 s from 08:00 to 15:30 on trading days, every 10 min otherwise"},
    {"id": "market_events", "name": "App event classifier store (NSE announcements)", "kind": "exchange filing",
     "status": "connected (read-only)", "reliability": 1.0,
     "detail": "alpha_engine_intraday.market_events, written by the existing 5-minute job; read, never written"},
    {"id": "bse", "name": "BSE corporate announcements", "kind": "exchange filing", "status": "not connected",
     "reliability": 1.0, "detail": "Terms for automated access not verified; not integrated"},
    *[{"id": k, "name": n, "kind": "news publisher", "status": "needs a licensed feed / credentials",
       "reliability": None, "detail": "Not integrated: no licence or API key configured; pages are never scraped"}
      for k, n in (("moneycontrol", "Moneycontrol"), ("economic_times", "The Economic Times"),
                   ("business_standard", "Business Standard"), ("cnbc_tv18", "CNBC-TV18"), ("reuters", "Reuters"),
                   ("mint", "Mint"), ("financial_express", "Financial Express"),
                   ("businessline", "BusinessLine"))],
]

stats: dict = {"polls": 0, "ok": 0, "failed": 0, "new": 0, "last_poll_at": None, "last_ok_at": None,
               "last_error": None, "interval_s": config.POLL_SESSION_S, "market_events_read": 0,
               "items_last_poll": 0, "backoff_s": 0}
_seen: dict[str, set] = {}
_day_complete: dict[str, bool] = {}
_next_at: float = 0.0
_failures: int = 0


def _when(s) -> datetime | None:
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(str(s).strip(), fmt).replace(tzinfo=IST).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def raw_from_nse(it: dict, now: datetime) -> dict | None:
    if not isinstance(it, dict) or not it.get("symbol") or not it.get("seq_id"):
        return None
    sym = str(it["symbol"]).strip().upper()
    dis = _when(it.get("exchdisstime")) or _when(it.get("an_dt")) or _when(it.get("sort_date"))
    if dis is None:
        return None
    return {"_id": f"NSE:{sym}:{it['seq_id']}", "source": "NSE", "source_kind": "exchange_filing",
            "source_reliability": 1.0, "announcement_id": str(it["seq_id"]), "symbol": sym,
            "company": it.get("sm_name"), "nse_industry": it.get("smIndustry"),
            "headline": classify.norm(it.get("desc"))[:300], "summary": classify.norm(it.get("attchmntText"))[:config.TEXT_MAX],
            "url": it.get("attchmntFile") or None, "disseminated_at": dis, "published_at": _when(it.get("an_dt")),
            "first_received_at": now, "received_via": "nse_poll",
            "ann_day": dis.astimezone(IST).date().isoformat()}


def raw_from_market_events(d: dict) -> dict | None:
    key = str(d.get("_id") or "")
    if ":" not in key or not d.get("symbol"):
        return None
    sym, seq = key.split(":", 1)
    t = d.get("t")
    if not isinstance(t, datetime):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    rec = d.get("stored_at") if isinstance(d.get("stored_at"), datetime) else datetime.now(timezone.utc)
    if rec.tzinfo is None:
        rec = rec.replace(tzinfo=timezone.utc)
    out = {"_id": f"NSE:{sym}:{seq}", "source": "NSE", "source_kind": "exchange_filing", "source_reliability": 1.0,
           "announcement_id": seq, "symbol": sym, "company": d.get("name"), "nse_industry": d.get("industry"),
           "headline": classify.norm(d.get("desc"))[:300], "summary": classify.norm(d.get("text"))[:config.TEXT_MAX],
           "url": d.get("file") or None, "disseminated_at": t, "published_at": t, "first_received_at": rec,
           "received_via": "market_events", "ann_day": t.astimezone(IST).date().isoformat()}
    if isinstance(d.get("label"), dict):
        out["external_label"] = {"label": d["label"], "model": d.get("model"), "provider": d.get("provider"),
                                 "prompt_version": d.get("prompt_version"), "classified_at": d.get("classified_at")}
    return out


def days_to_fetch(now: datetime, is_trading_day, previous_trading_day) -> list:
    """Today, and - before today's session opens, or on a closed day - every calendar day back to
    the previous session, so filings of the evening, the night and the weekend are all in."""
    local = now.astimezone(IST)
    today = local.date()
    days = [today]
    if not is_trading_day(today) or local.strftime("%H:%M") < config.SESSION_OPEN:
        prev = previous_trading_day(today)
        d = today - timedelta(days=1)
        while d >= prev and len(days) < 6:
            days.append(d)
            d -= timedelta(days=1)
    return days


def due(now: datetime, is_trading_day) -> bool:
    return time.monotonic() >= _next_at


def _schedule(now: datetime, is_trading_day, ok: bool) -> None:
    global _next_at, _failures
    local = now.astimezone(IST)
    in_core = is_trading_day(local.date()) and "08:00" <= local.strftime("%H:%M") <= config.SESSION_CLOSE
    base = config.POLL_SESSION_S if in_core else config.POLL_OFF_HOURS_S
    if ok:
        _failures = 0
        wait = base
    else:
        _failures += 1
        wait = min(config.POLL_BACKOFF_MAX_S, base * (2 ** min(_failures, 4)))
    stats["interval_s"] = base
    stats["backoff_s"] = 0 if ok else wait
    _next_at = time.monotonic() + wait


async def _load_seen(days: list) -> None:
    want = [d.isoformat() for d in days if d.isoformat() not in _seen]
    if not want:
        return
    for d in want:
        _seen[d] = set()
    async for doc in store.coll(store.EVENTS).find({"ann_day": {"$in": want}}, {"_id": 1, "ann_day": 1}):
        _seen.setdefault(doc["ann_day"], set()).add(doc["_id"])
    for k in list(_seen):
        if k < min(d.isoformat() for d in days) and len(_seen) > 8:
            _seen.pop(k, None)


def mark_seen(doc: dict) -> None:
    _seen.setdefault(doc["ann_day"], set()).add(doc["_id"])


def is_seen(doc: dict) -> bool:
    return doc["_id"] in _seen.get(doc["ann_day"], set())


async def poll(now: datetime) -> list[dict]:
    """New announcements since the last poll: raw documents, earliest receipt kept."""
    from app.services import market_calendar
    days = days_to_fetch(now, market_calendar.is_listed_trading_day, market_calendar.previous_trading_day)
    await _load_seen(days)
    fresh: dict[str, dict] = {}
    stats["polls"] += 1
    stats["last_poll_at"] = now
    ok_any = False
    # 1) what the existing classifier job already stored (read-only)
    try:
        from app.services import intraday_signal_ledger as shared_ledger
        if shared_ledger.ENABLED:
            ds = [d.isoformat() for d in days]
            async for d in shared_ledger._db()["market_events"].find({"d": {"$in": ds}}, {"text": 1, "symbol": 1,
                                                                                          "name": 1, "desc": 1,
                                                                                          "file": 1, "t": 1,
                                                                                          "industry": 1, "label": 1,
                                                                                          "model": 1, "provider": 1,
                                                                                          "prompt_version": 1,
                                                                                          "classified_at": 1,
                                                                                          "stored_at": 1}):
                r = raw_from_market_events(d)
                if r and not is_seen(r):
                    fresh[r["_id"]] = r
                    stats["market_events_read"] += 1
    except Exception as exc:  # noqa: BLE001 - that store is optional for this module
        logger.info("news_intraday: market_events read failed: %s", exc)
    # 2) NSE itself, through the shared session
    from app.services.nse_client import nse
    n_items = 0
    today = now.astimezone(IST).date()
    for d in days:
        key = d.isoformat()
        if d < today and _day_complete.get(key):
            ok_any = True
            continue                # a past day already read in full after it ended: nothing new comes
        try:
            items = await nse.api(ANN_API.format(d=d.strftime("%d-%m-%Y")), ANN_REFERER)
        except Exception as exc:  # noqa: BLE001
            items = None
            stats["last_error"] = f"{type(exc).__name__}: {exc}"[:300]
        if not isinstance(items, list):
            stats["last_error"] = stats.get("last_error") or f"NSE returned no list for {d.isoformat()}"
            continue
        ok_any = True
        day_end = datetime(d.year, d.month, d.day, 23, 59, tzinfo=IST) + timedelta(minutes=60)
        if now >= day_end:
            _day_complete[key] = True
        n_items += len(items)
        for it in items:
            r = raw_from_nse(it, now)
            if r is None or is_seen(r):
                continue
            prev = fresh.get(r["_id"])
            if prev is not None:
                # keep the EARLIER receipt and any label the classifier job attached
                if prev["first_received_at"] <= r["first_received_at"]:
                    prev.setdefault("also_via", []).append("nse_poll")
                    continue
                r["external_label"] = prev.get("external_label")
                r["also_via"] = ["market_events"]
            fresh[r["_id"]] = r
    stats["items_last_poll"] = n_items
    if ok_any:
        stats["ok"] += 1
        stats["last_ok_at"] = now
        stats["last_error"] = None
    else:
        stats["failed"] += 1
    from app.services import market_calendar as mc
    _schedule(now, mc.is_listed_trading_day, ok_any)
    out = sorted(fresh.values(), key=lambda r: r["disseminated_at"])
    stats["new"] += len(out)
    return out


def describe() -> dict:
    s = dict(stats)
    for k in ("last_poll_at", "last_ok_at"):
        if isinstance(s.get(k), datetime):
            s[k] = s[k].isoformat()
    s["next_in_s"] = max(0, round(_next_at - time.monotonic()))
    return {"stats": s, "sources": SOURCES}
