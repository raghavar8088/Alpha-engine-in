"""The engine: one loop, every 5 seconds, through Main Control's switch for "news_intraday".

  ACTIVE    collect -> classify -> score -> on each closed 5-minute bar evaluate the candidates
            for all eight strategies -> risk -> enter against a fresh quote; manage exits.
  STOPPING  (switched OFF with positions open) only the exits run: no collection, no new
            signals, no entries; stops, targets and the square-off are still managed.
  PAUSED    nothing runs. Shared services (the stream, the bar stores, the NSE session, the
            existing classifier) are never stopped or changed by this module.

Schedule (IST, NSE trading days): the collector runs all day (overnight news is in by 08:30);
08:45 the universe is read; 09:00 pre-market figures (results, order sizes) for overnight news;
09:15 monitoring; every closed 5-minute bar from 09:20 (opening-range strategies wait for 09:30);
14:30 no new entries; 15:05 square-off of every open position against fresh quotes; 15:10 the
deadline - a position still open is EXIT_FAILED, alerted, and reconciled after the close by the
documented conservative rule (never at an invented price); 15:45 the daily report.

One leader. A lease document in the module's own database means only one process can run the
engine, so two workers can never execute the same signal; the unique entry identity on the
positions is the second guard.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone

from app.services.intraday_fills import scan_exit
from app.services.news_intraday import (collector, config, data, execution, indicators, ledger, market, newsflow,
                                        risk, scoring, settings, store, strategies)

logger = logging.getLogger("news_intraday.engine")
IST = config.IST
TICK_S = 5.0
LEASE_S = 45
HEARTBEAT_S = 20
ENTRY_RETRY_S = 60
TIER_B_QUOTE_S = 15
HOLDER = f"{socket.gethostname()}:{os.getpid()}:{int(time.time())}"

st: dict = {
    "leader": False, "day": None, "last_boundary": 0, "pending": {}, "errors": deque(maxlen=60),
    "cycle_ms": None, "last_cycle_at": None, "last_scan_at": None, "last_scan_ms": None, "market": None,
    "spreads": {}, "snap_cache": {}, "short": {"day": None, "set": set(), "ban_known": False, "fno_known": False},
    "surv": {"day": None, "read": None}, "last_heartbeat": 0.0, "report_day": None, "reconcile_at": 0.0,
    "results_retry_at": 0.0, "squareoff_day": None, "tier_b_quote_at": 0.0, "state": None, "draining": False,
    "scans_today": 0, "entries_today": 0, "last_entry_at": None, "alerts": deque(maxlen=40),
}


def _err(where: str, exc: BaseException) -> None:
    st["errors"].append({"at": datetime.now(timezone.utc).isoformat(), "where": where,
                         "error": f"{type(exc).__name__}: {exc}"[:300]})
    logger.warning("news_intraday %s failed: %s", where, exc, exc_info=True)


def _alert(text: str, **kw) -> None:
    st["alerts"].append({"at": datetime.now(timezone.utc).isoformat(), "text": text, **kw})
    logger.warning("news_intraday ALERT: %s", text)


def _aware(d):
    if isinstance(d, datetime) and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


# ── leader lease ────────────────────────────────────────────────────────────────────

async def _lease(now: datetime) -> bool:
    c = store.coll(store.HEALTH)
    try:
        await c.find_one_and_update(
            {"_id": "leader", "$or": [{"until": {"$lt": now}}, {"holder": HOLDER}]},
            {"$set": {"holder": HOLDER, "until": now + timedelta(seconds=LEASE_S), "renewed_at": now}},
            upsert=True)
        st["leader"] = True
    except Exception as exc:  # noqa: BLE001 - another process holds the lease (duplicate _id on upsert)
        if "duplicate" not in str(exc).lower() and "E11000" not in str(exc) and type(exc).__name__ != "DuplicateKeyError":
            _err("lease", exc)
        st["leader"] = False
    return st["leader"]


# ── the loop ────────────────────────────────────────────────────────────────────────

async def loop() -> None:
    """Started once at app start-up. Never raises."""
    await asyncio.sleep(20)
    if not config.ENABLED:
        logger.info("News-Based Intraday Trading is OFF: FACTORY_MONGO_URL not set or NEWS_INTRADAY=0")
        return
    from app.services import desk_switches
    while True:
        t0 = time.monotonic()
        now = datetime.now(timezone.utc)
        try:
            await store.ensure_indexes()
            if await _lease(now):
                st["state"] = await desk_switches.state(config.MODULE_KEY)
                await desk_switches.gated(config.MODULE_KEY, cycle, now)
        except Exception as exc:  # noqa: BLE001
            _err("cycle", exc)
        st["cycle_ms"] = round((time.monotonic() - t0) * 1000, 1)
        st["last_cycle_at"] = now
        try:
            await heartbeat(now)
        except Exception as exc:  # noqa: BLE001
            _err("heartbeat", exc)
        await asyncio.sleep(max(1.0, TICK_S - (time.monotonic() - t0)))


async def cycle(now: datetime) -> dict:
    from app.services import desk_switches, market_calendar
    draining = desk_switches.entries_blocked()
    st["draining"] = draining
    local = now.astimezone(IST)
    hhmm = local.strftime("%H:%M")
    today = local.date().isoformat()
    trading = market_calendar.is_trading_day(local)
    await _day_start(today, now)
    cfgs = await settings.current_all()
    out: dict = {}
    in_session = trading and config.SESSION_OPEN <= hhmm <= config.SESSION_CLOSE
    if in_session:
        # exits first: nothing below (news collection, the scan) can delay a stop or the square-off
        await manage(now, cfgs, hhmm, today)
    if not draining:
        if collector.due(now, market_calendar.is_listed_trading_day):
            raws = await collector.poll(now)
            if raws:
                res = await newsflow.process(raws, now, config.DEFAULT_GATES)
                out["news"] = {k: v for k, v in res.items() if not isinstance(v, list)}
                for g in res.get("withdrawn_groups") or []:
                    await _group_status(g, "withdrawn")
                for g in res.get("corrected_groups") or []:
                    await _group_status(g, "corrected")
                if res.get("withdrawn_groups") and in_session:
                    await manage(now, cfgs, hhmm, today)      # close a withdrawn news item's positions now
        if time.monotonic() - st["results_retry_at"] > 300 and ("08:40" <= hhmm <= "15:00" or not trading):
            st["results_retry_at"] = time.monotonic()
            await newsflow.retry_results(now, config.DEFAULT_GATES)
    if in_session:
        module_paused = bool(cfgs.get(settings.MODULE, {}).get("pause_entries"))
        if not draining and not module_paused and hhmm < config.SCHEDULE["entry_cutoff"]:
            boundary = _boundary(now)
            if boundary and boundary > st["last_boundary"]:
                st["last_boundary"] = boundary
                t0 = time.monotonic()
                await scan(now, cfgs, hhmm, today)
                st["last_scan_ms"] = round((time.monotonic() - t0) * 1000, 1)
                st["last_scan_at"] = now
                st["scans_today"] += 1
            if st["pending"]:
                await process_pending(now, cfgs, today)
        elif st["pending"]:
            for k in list(st["pending"]):
                await _reject_pending(st["pending"].pop(k), "entries paused or past 14:30", now)
    if not in_session and time.monotonic() - st["reconcile_at"] > 900:
        st["reconcile_at"] = time.monotonic()
        await reconcile_failed(now)
    if trading and hhmm >= config.SCHEDULE["report"] and st["report_day"] != today:
        await daily_report(today, now)
        st["report_day"] = today
    return out


def _boundary(now: datetime) -> int | None:
    """Start epoch of the 5-minute grid point the latest closed bar ended at (with the grace),
    from 09:20 to 15:30."""
    ts = int(now.timestamp()) - config.BAR_GRACE_S
    m = indicators.minute_of_day(ts)
    if m < 9 * 60 + 20 or m > 15 * 60 + 30:
        return None
    return ts - ((m - (9 * 60 + 15)) % 5) * 60 - (ts % 60)


async def _day_start(today: str, now: datetime) -> None:
    if st["day"] == today:
        return
    await ledger.ensure_accounts()
    await settings.ensure_defaults()
    st.update(day=today, last_boundary=0, pending={}, spreads={}, snap_cache={}, scans_today=0, entries_today=0)
    data.drop_tier_b(set())
    # restart recovery: a position from an earlier session still open missed its square-off
    for p in await ledger.live_positions():
        if p.get("status") == "OPEN" and (p.get("opened_on") or today) < today:
            await ledger.mark_exit_failed(p, now, "still open after its session: the square-off did not run")
            _alert(f"{p['strategy_id']} {p['symbol']}: open after its session - marked EXIT_FAILED", position_id=p["_id"])
    # pending entries live in this process's memory: one left "pending" in the store belongs to a
    # process that stopped before filling it - it is never filled late
    await store.coll(store.SIGNALS).update_many({"status": "pending"},
                                                {"$set": {"status": "expired", "closed_at": now,
                                                          "note": "not filled before the engine restarted"}})


async def _group_status(group_id: str, status: str) -> None:
    await store.coll(store.CANDIDATES).update_many({"group_id": group_id, "status": "watching"},
                                                   {"$set": {"status": status}})
    await store.coll(store.EVENTS).update_many({"group_id": group_id}, {"$set": {"group_status": status}})
    if status == "withdrawn":
        for p in await ledger.live_positions():
            if p.get("group_id") == group_id and p.get("status") == "OPEN":
                st.setdefault("force_close", {})[p["_id"]] = "NEWS_WITHDRAWN"


# ── short eligibility, surveillance ─────────────────────────────────────────────────

async def _shortable(today: str) -> tuple[set, bool, bool]:
    s = st["short"]
    if s["day"] != today:
        fno, ban, fno_ok, ban_ok = set(), set(), False, False
        try:
            from app.services.paper_broker.market import fno_underlyings
            fno = {x["symbol"] for x in await fno_underlyings()}
            fno_ok = bool(fno)
        except Exception as exc:  # noqa: BLE001
            _err("fno list", exc)
        try:
            from app.services import nse_events
            b = nse_events.load("ban", date.fromisoformat(today))
            if b is not None:
                ban, ban_ok = set(b.get("symbols") or []), True
        except Exception as exc:  # noqa: BLE001
            _err("ban list", exc)
        s.update(day=today, set=fno - ban, ban=ban, ban_known=ban_ok, fno_known=fno_ok)
    return s["set"], s["ban_known"], s["fno_known"]


async def _bhav_turnover(today: str) -> dict:
    """symbol -> traded value (Rs crore) of the latest session in the stored NSE bhavcopy
    (nse_archives, read-only). Re-read every 15 minutes while it is still missing."""
    s = st.setdefault("bhav", {"day": None, "map": {}, "src": None, "at": 0.0})
    if s["day"] == today and (s["map"] or time.monotonic() - s["at"] < 900):
        return s
    out, src = {}, None
    try:
        from app.services import market_calendar, nse_archives
        d = market_calendar.previous_trading_day(date.fromisoformat(today))
        for _ in range(6):
            cm = await asyncio.to_thread(nse_archives.load, "cm", d)
            if cm and cm.get("x"):
                out = {sym: round(float(r[4]) / 100.0, 2) for sym, r in cm["x"].items()
                       if isinstance(r, list) and len(r) > 4 and r[4]}
                src = d.isoformat()
                break
            d = market_calendar.previous_trading_day(d)
    except Exception as exc:  # noqa: BLE001
        _err("bhavcopy turnover", exc)
    s.update(day=today, map=out, src=src, at=time.monotonic())
    return s


async def _surv(today: str):
    if st["surv"]["day"] != today or st["surv"]["read"] is None:
        try:
            from app.services import nse_surveillance
            st["surv"] = {"day": today, "read": await nse_surveillance.snapshot_reader()}
        except Exception as exc:  # noqa: BLE001
            _err("surveillance", exc)
            st["surv"] = {"day": today, "read": lambda sym: {"known": False}}
    return st["surv"]["read"]


# ── the scan: every candidate x every strategy on a closed bar ──────────────────────

def event_view(ev: dict, cand: dict, now: datetime, gates: dict) -> dict:
    cls = ev.get("classification") or {}
    dis = _aware(ev["disseminated_at"])
    frac, label, expired = scoring.freshness(ev["timing"], ev["session_day"], dis, now, gates)
    ns = scoring.news_score(cls, reliability=float(ev.get("source_reliability") or 1.0), freshness_frac=frac,
                            independent_sources=0)
    proc = _aware(ev.get("processed_at") or ev.get("first_received_at"))
    return {"event_id": ev["_id"], "group_id": cand["group_id"], "category": cls.get("category"),
            "direction": cls.get("direction"), "direction_label": cls.get("direction_label"),
            "strength": cls.get("strength"), "news_score": ns["total"], "news_class": ns["class"],
            "news_parts": ns["parts"], "timing": ev["timing"], "session_day": ev["session_day"],
            "disseminated_epoch": int(dis.timestamp()), "processed_epoch": int(proc.timestamp()) if proc else None,
            "age_min": round(scoring.age_minutes(dis, now), 1), "expired": expired, "fresh_label": label,
            "figures": cls.get("figures") or {}, "correction": cls.get("correction"),
            "withdrawn": cand.get("status") == "withdrawn" or ev.get("group_status") == "withdrawn"}


def settings_block(gates: dict, long_side: bool, hhmm: str) -> str | None:
    """A strategy's own settings may narrow when and which way it trades - never widen."""
    if long_side and not gates.get("allow_long", True):
        return "long entries are switched off in this strategy's settings"
    if not long_side and not gates.get("allow_short", True):
        return "short entries are switched off in this strategy's settings"
    a, b = str(gates.get("entry_start") or "09:15"), str(gates.get("entry_end") or "14:30")
    if hhmm < a:
        return f"before this strategy's entry window ({a}-{b})"
    if hhmm >= b:
        return f"after this strategy's entry window ({a}-{b})"
    return None


def _compact(dec: dict) -> dict:
    tech = dec.get("tech") or {}
    return {"status": dec["status"], "label": dec["label"], "side": dec.get("side"), "reasons": dec.get("reasons"),
            "checks": dec.get("checks"), "tech_score": tech.get("total"), "tech_groups": tech.get("groups"),
            "tech_checks": tech.get("checks"), "trigger": dec.get("trigger"), "version": dec.get("version")}


async def _bars_for(cand: dict, now: datetime) -> list[tuple]:
    if cand.get("tier") == "A":
        return data.stream_bars(cand["symbol"], now)
    return await data.tier_b_bars(cand["symbol"], cand["token"], cand.get("exchange") or "NSE", now)


async def scan(now: datetime, cfgs: dict, hhmm: str, today: str) -> None:
    mkt = await market.context(now)
    st["market"] = mkt
    cands = [c async for c in store.coll(store.CANDIDATES).find({"session": today, "status": "watching"})]
    if not cands:
        return
    # tier B budget: the highest-scoring outside-universe names only
    tb = sorted((c for c in cands if c.get("tier") == "B"), key=lambda c: -(c.get("news_score_at_receipt") or 0))
    allowed_b = {c["_id"] for c in tb[:config.TIER_B_MAX]}
    data.drop_tier_b({c["symbol"] for c in tb[:config.TIER_B_MAX]} | {p["symbol"] for p in await ledger.live_positions()})
    states = await ledger.states(now)
    shortable, ban_known, fno_known = await _shortable(today)
    surv = await _surv(today)
    now_ts = now.timestamp()
    ev_coll = store.coll(store.EVENTS)
    for cand in cands:
        try:
            ev = await ev_coll.find_one({"_id": cand["event_id"]})
            if ev is None:
                continue
            base_view = event_view(ev, cand, now, config.DEFAULT_GATES)
            if cand.get("tier") == "B" and cand["_id"] not in allowed_b:
                await store.coll(store.CANDIDATES).update_one({"_id": cand["_id"]}, {"$set": {
                    "last_eval_at": now, "note": f"outside the {config.TIER_B_MAX}-stock budget for unstreamed names",
                    "news_now": {"score": base_view["news_score"], "class": base_view["news_class"],
                                 "fresh": base_view["fresh_label"]}}})
                continue
            bars = await _bars_for(cand, now)
            key = (cand["symbol"], bars[-1][0] if bars else 0, base_view["disseminated_epoch"])
            snap = st["snap_cache"].get(key)
            if snap is None:
                snap = await asyncio.to_thread(indicators.snapshot, bars, base_view["disseminated_epoch"])
                st["snap_cache"][key] = snap
                if len(st["snap_cache"]) > 600:
                    st["snap_cache"].clear()
            rel = market.stock_relative(snap, cand.get("sector_index") or "NIFTY", mkt)
            turnover = cand.get("turnover_cr")
            if turnover is None:
                # outside the streamed universe: the last session's traded value from NSE's bhavcopy
                bt = await _bhav_turnover(today)
                turnover = bt["map"].get(cand["symbol"])
                cand["turnover_cr"] = turnover
                cand["turnover_source"] = f"NSE bhavcopy {bt['src']}" if turnover is not None else "unknown"
            liq = {"turnover_cr": turnover, "spread_bp": st["spreads"].get(cand["symbol"])}
            sv = surv(cand["symbol"]) if callable(surv) else {"known": False}
            band = sv.get("band_pct") if sv else None
            pc = snap.get("pdc")
            day_s = data.stream_day(cand["symbol"]) if cand.get("tier") == "A" else None
            if day_s and day_s.get("prev_close"):
                pc = day_s["prev_close"]
            circuit = ({"band_pct": band, "upper": round(pc * (1 + band / 100), 2), "lower": round(pc * (1 - band / 100), 2)}
                       if band and pc else None)
            sym = cand["symbol"]
            if not fno_known:
                short_ok, short_reason = False, "the F&O list is unavailable"
            elif sym not in shortable:
                short_ok, short_reason = False, ("in today's F&O ban list" if sym in st["short"].get("ban", set())
                                                 else "not an F&O stock (no intraday short in the cash market here)")
            elif not ban_known:
                short_ok, short_reason = False, "today's F&O ban list is not available"
            else:
                short_ok, short_reason = True, "F&O stock, not banned"
            if sv and (sv.get("t2t") or sv.get("gsm")):
                short_ok, short_reason = False, "trade-for-trade / GSM: no intraday"
            elig = _aware(cand.get("eligible_from") or ev.get("processed_at"))
            since = sum(1 for b in bars if b[0] + 300 > elig.timestamp() and indicators.day_key(b[0]) == indicators.day_key(int(now_ts)))
            extras = {"short_ok": short_ok, "short_reason": short_reason, "circuit": circuit, "bars": bars,
                      "bars_since_eligible": since}
            decisions: dict = {}
            all_dead = True
            for sid in config.STRATEGY_IDS:
                cfg = cfgs[sid]
                if not cfg.get("enabled", True):
                    decisions[sid] = {"status": "OFF", "label": "STRATEGY OFF", "reasons": ["switched off in settings"]}
                    continue
                gates = cfg["gates"]
                allowed = gates.get("allowed_categories")
                cat = (ev.get("classification") or {}).get("category")
                if allowed and cat not in allowed:
                    decisions[sid] = {"status": "NOT_APPLICABLE", "label": strategies.STATUS_LABEL["NOT_APPLICABLE"],
                                      "reasons": [f"{cat} news is not in this strategy's allowed categories (its settings)"]}
                    continue
                view = event_view(ev, cand, now, gates)
                dec = strategies.evaluate(sid, cfg["params"], gates, view, snap, rel, liq, extras, now_ts, hhmm)
                if dec["status"] in ("BUY_CONFIRMED", "SHORT_CONFIRMED"):
                    narrowed = settings_block(gates, dec["status"] == "BUY_CONFIRMED", hhmm)
                    if narrowed:
                        dec.update(status="REJECTED", label=strategies.STATUS_LABEL["REJECTED"], reasons=[narrowed])
                    elif sv and (sv.get("t2t") or sv.get("gsm")):
                        dec.update(status="REJECTED", label=strategies.STATUS_LABEL["REJECTED"],
                                   reasons=["trade-for-trade / GSM stock: no intraday trading"])
                    else:
                        blocks = risk.entry_blocks(states[sid], cfg["risk"], sym, cand["group_id"], now)
                        if blocks:
                            dec.update(status="RISK_LIMIT", label=strategies.STATUS_LABEL["RISK_LIMIT"], reasons=blocks)
                        else:
                            await _queue_entry(cand, ev, view, dec, snap, rel, mkt, sid, cfg, now)
                if dec["status"] not in ("NEWS_EXPIRED", "NOT_APPLICABLE", "REJECTED"):
                    all_dead = False
                if dec["status"] in ("REJECTED", "INSUFFICIENT_VOLUME", "PRICE_OVEREXTENDED", "RISK_LIMIT"):
                    await _reject(cand, sid, dec["status"], dec.get("reasons") or [], view, dec, snap, now)
                decisions[sid] = _compact(dec)
            upd = {"last_eval_at": now, "last_bar_t": snap.get("t"), "decisions": decisions,
                   "snapshot": {k: snap.get(k) for k in ("c", "vwap", "ema9", "ema20", "ema50", "rsi", "rvol", "rvol_bar",
                                                           "atr", "or_high", "or_low", "gap_pct", "ret_open_pct",
                                                           "pdh", "pdl", "adx", "macd_hist", "body_pct", "pre_news_high",
                                                           "pre_news_low", "t")},
                   "relative": rel, "news_now": {"score": base_view["news_score"], "class": base_view["news_class"],
                                                 "fresh": base_view["fresh_label"], "parts": base_view["news_parts"],
                                                 "age_min": base_view["age_min"]},
                   "short_ok": short_ok, "short_reason": short_reason, "circuit": circuit,
                   "turnover_cr": turnover, "turnover_source": cand.get("turnover_source") or "streamed universe"}
            if all_dead and base_view["expired"]:
                upd["status"] = "expired"
            await store.coll(store.CANDIDATES).update_one({"_id": cand["_id"]}, {"$set": upd})
        except Exception as exc:  # noqa: BLE001 - one stock never stops the scan
            _err(f"scan {cand.get('symbol')}", exc)


async def _reject(cand: dict, sid: str, code: str, reasons: list[str], view: dict, dec: dict, snap: dict,
                  now: datetime) -> None:
    key = f"{cand['session']}|{sid}|{cand['symbol']}|{cand['group_id']}|{code}"
    tech = (dec.get("tech") or {}).get("total")
    await store.coll(store.REJECTIONS).update_one({"_id": key}, {
        "$setOnInsert": {"session": cand["session"], "strategy_id": sid, "symbol": cand["symbol"],
                         "group_id": cand["group_id"], "event_id": cand["event_id"], "code": code,
                         "first_seen": now, "price_at_reject": snap.get("c") if snap else None,
                         "side": dec.get("side"), "category": view.get("category"),
                         "purge_at": now + timedelta(days=180)},
        "$set": {"last_seen": now, "label": strategies.STATUS_LABEL.get(code, code), "reasons": reasons[:6],
                 "news_score": view.get("news_score"), "tech_score": tech,
                 "checks": [c for c in (dec.get("checks") or []) if c.get("status") != "pass"][:12]},
        "$inc": {"count": 1}}, upsert=True)


# ── entries ─────────────────────────────────────────────────────────────────────────

async def _queue_entry(cand, ev, view, dec, snap, rel, mkt, sid, cfg, now) -> None:
    trig = dec["trigger"]
    ek = ledger.entry_key(sid, cand["symbol"], cand["group_id"], cand["session"], trig["setup_id"])
    if ek in st["pending"]:
        return
    sig = {"_id": ek, "strategy_id": sid, "symbol": cand["symbol"], "event_id": ev["_id"], "group_id": cand["group_id"],
           "session": cand["session"], "setup_id": trig["setup_id"], "side": dec["side"], "decided_at": now,
           "bar_t": trig.get("bar_t"), "level": trig.get("level"), "level_name": trig.get("level_name"),
           "stop": trig.get("stop"), "target_r": trig.get("target_r"), "news_score": view["news_score"],
           "tech_score": (dec.get("tech") or {}).get("total"), "status": "pending",
           "settings_version": cfg.get("version"), "rule_version": dec.get("version")}
    try:
        await store.coll(store.SIGNALS).insert_one(sig)
    except Exception:  # noqa: BLE001 - this setup already signalled (filled, rejected or pending): never again
        return
    st["pending"][ek] = {"key": ek, "cand": cand, "ev": ev, "view": view, "dec": dec, "snap": snap, "rel": rel,
                         "regime": mkt.get("regime"), "market": {k: (mkt.get(k) or {}).get("ret_pct") if isinstance(mkt.get(k), dict) else mkt.get(k)
                                                                 for k in ("nifty", "banknifty", "regime", "volatility")},
                         "sid": sid, "decided_at": now, "deadline": now + timedelta(seconds=ENTRY_RETRY_S), "attempts": 0}


async def _reject_pending(pend: dict, why: str, now: datetime, code: str = "DATA_UNAVAILABLE") -> None:
    await store.coll(store.SIGNALS).update_one({"_id": pend["key"], "status": "pending"},
                                               {"$set": {"status": "rejected", "reject_reason": why, "closed_at": now}})
    dec = dict(pend["dec"])
    await _reject(pend["cand"], pend["sid"], code, [why], pend["view"], dec, pend["snap"], now)


async def process_pending(now: datetime, cfgs: dict, today: str) -> None:
    for k in list(st["pending"]):
        pend = st["pending"].get(k)
        if pend is None:
            continue
        try:
            done = await _enter(pend, now, cfgs, today)
        except Exception as exc:  # noqa: BLE001
            _err(f"entry {k}", exc)
            done = True
            await _reject_pending(pend, f"entry failed: {type(exc).__name__}", now)
        if done:
            st["pending"].pop(k, None)


async def _verified_leverage(sym: str, token: str, qty: int, price: float, side: str, want: float, sv: dict | None) -> tuple[float, str]:
    """Leverage above 1x only when Angel's own margin calculator shows the lower margin for
    THIS stock and size; anything else (throttled, zero, surveillance) is 1x."""
    if want <= 1.0:
        return 1.0, "1x (setting)"
    if sv and (sv.get("asm") or sv.get("gsm") or sv.get("t2t")):
        return 1.0, "1x: stock under surveillance"
    try:
        from app.services.angel_client import angel_client
        m = await angel_client.margin_batch([{"exchange": "NSE", "qty": int(qty), "price": float(price),
                                              "productType": "INTRADAY", "token": str(token),
                                              "tradeType": side, "orderType": "MARKET"}])
    except Exception as exc:  # noqa: BLE001
        return 1.0, f"1x: margin check failed ({type(exc).__name__})"
    if not m or m <= 0:
        return 1.0, "1x: margin calculator gave no figure"
    lev = min(want, config.LEVERAGE_MAX, qty * price / m)
    return (round(lev, 3), f"{lev:.2f}x verified by Angel's margin calculator (Rs {m:,.0f})") if lev > 1 else (1.0, "1x")


async def _enter(pend: dict, now: datetime, cfgs: dict, today: str) -> bool:
    """Try to fill one confirmed setup. True when it is finished (filled or refused)."""
    cand, sid, dec, snap = pend["cand"], pend["sid"], pend["dec"], pend["snap"]
    cfg = cfgs[sid]
    rcfg, gates = cfg["risk"], cfg["gates"]
    sym = cand["symbol"]
    side = "BUY" if dec["side"] > 0 else "SELL"
    if now.astimezone(IST).strftime("%H:%M") >= config.SCHEDULE["entry_cutoff"]:
        await _reject_pending(pend, "the 14:30 entry cut-off passed before a fill", now)
        return True
    if now.astimezone(IST).strftime("%H:%M") >= str(gates.get("entry_end") or "14:30"):
        await _reject_pending(pend, f"this strategy's entry window closed ({gates.get('entry_end')}) before a fill", now)
        return True
    states = await ledger.states(now)
    stt = states[sid]
    blocks = risk.entry_blocks(stt, rcfg, sym, cand["group_id"], now)
    if blocks:
        await _reject_pending(pend, "; ".join(blocks), now, code="RISK_LIMIT")
        return True
    ins = {"token": cand.get("token"), "exchange": cand.get("exchange") or "NSE"}
    q, src = await execution.fresh_quote(ins, sym, pend["decided_at"], now, cand.get("tier") == "A")
    pend["attempts"] += 1
    if q is None:
        if now < pend["deadline"]:
            return False
        await _reject_pending(pend, f"no executable quote within {ENTRY_RETRY_S} s ({src})", now)
        return True
    sp = execution.spread_bp(q)
    if sp is not None:
        st["spreads"][sym] = sp
        if sp > float(gates.get("max_spread_bp", 25)):
            await _reject_pending(pend, f"spread {sp:.1f} bp at the fill", now, code="REJECTED")
            return True
    ltp = float(q["ltp"])
    trig = dec["trigger"]
    stop = float(trig["stop"])
    level = float(trig["level"])
    a = snap.get("atr") or 0
    max_ext = float((cfg["params"] or {}).get("max_ext_atr", 0.8)) + 0.5
    if a and ((ltp - level) / a if side == "BUY" else (level - ltp) / a) > max_ext:
        await _reject_pending(pend, "the price ran away from the level before the fill", now, code="PRICE_OVEREXTENDED")
        return True
    if (side == "BUY" and ltp <= stop) or (side == "SELL" and ltp >= stop):
        await _reject_pending(pend, "the price is already through the stop", now, code="REJECTED")
        return True
    turnover = cand.get("turnover_cr")
    slip = execution.slippage_bp(turnover, None)
    sv = (await _surv(today))(sym)
    want_lev = float(rcfg.get("leverage", 1.0))
    lev, lev_note = 1.0, "1x (setting)"
    target_r = float(trig.get("target_r") or gates.get("target_r", 2.0))
    sz = risk.size(stt, rcfg, entry=ltp, stop=stop, target_r=target_r, slip_bp=slip, fee_fn=execution.fee_total,
                   avg_bar_volume=snap.get("avg_bar_volume"), leverage=1.0, side=side)
    if want_lev > 1.0 and sz.qty > 0:
        lev, lev_note = await _verified_leverage(sym, ins["token"], sz.qty, ltp, side, want_lev, sv)
        if lev > 1.0:
            sz = risk.size(stt, rcfg, entry=ltp, stop=stop, target_r=target_r, slip_bp=slip,
                           fee_fn=execution.fee_total, avg_bar_volume=snap.get("avg_bar_volume"), leverage=lev, side=side)
    if sz.qty > 0:
        slip = execution.slippage_bp(turnover, sz.qty * ltp)
    if sz.qty <= 0:
        await _reject_pending(pend, "; ".join(sz.reasons) or "quantity is zero", now, code="RISK_LIMIT")
        return True
    fill = execution.entry_fill(q, side, sz.qty, slip)
    if not fill.get("filled"):
        await _reject_pending(pend, f"no fill: {fill.get('reason')}", now, code="REJECTED")
        return True
    entry = float(fill["price"])
    qty = int(fill["filled"])
    risk_ps = (entry - stop) if side == "BUY" else (stop - entry)
    if risk_ps <= 0:
        await _reject_pending(pend, "the fill is through the stop", now, code="REJECTED")
        return True
    target = entry + target_r * risk_ps if side == "BUY" else entry - target_r * risk_ps
    notional = qty * entry
    margin = notional / lev
    if margin > stt.available_cash:
        await _reject_pending(pend, "not enough cash at the fill price", now, code="RISK_LIMIT")
        return True
    est_fees = execution.fee_total(entry, target, qty, side)
    # break-even = entry plus the round trip's charges and the stop order's slippage, a share
    be_ps = (execution.fee_total(entry, entry, qty, side) / qty + entry * slip / 1e4) if qty else 0.0
    exit_rules = {"breakeven_r": float(rcfg.get("breakeven_r") or 0), "trail_r": float(rcfg.get("trail_r") or 0),
                  "trail_atr": float(rcfg.get("trail_atr") or 1.0), "atr": snap.get("atr"), "cost_ps": round(be_ps, 4)}
    pid = ledger.position_id(pend["key"])
    view, ev = pend["view"], pend["ev"]
    cls = ev.get("classification") or {}
    _rev, mcap = await newsflow.cached_figures(sym)
    doc = {
        "_id": pid, "position_id": pid, "entry_key": pend["key"], "strategy_id": sid,
        "strategy_version": config.BY_ID[sid]["version"], "settings_version": cfg.get("version"),
        "symbol": sym, "company": cand.get("company"), "sector": cand.get("sector"), "sector_index": cand.get("sector_index"),
        "mcap_cr": mcap, "source": ev.get("source"),
        "tier": cand.get("tier"), "token": ins["token"], "exchange": ins["exchange"], "cas": cand.get("cas"),
        "turnover_cr": turnover, "side": side, "direction": "LONG" if side == "BUY" else "SHORT", "qty": qty,
        "requested_qty": sz.qty, "partial_fill": qty < sz.qty, "entry_price": round(entry, 4),
        "entry_fill_price": round(entry, 4), "entry_ref_price": fill.get("ref_price"), "entry_fill": {**fill, "quote_source": src},
        "decided_at": pend["decided_at"], "quote_received_at": datetime.fromtimestamp(float(q.get("received_at") or now.timestamp()), timezone.utc),
        "opened_at": now, "opened_on": today, "stoploss": round(stop, 2), "initial_stoploss": round(stop, 2),
        "exit_rules": exit_rules, "target": round(target, 2), "target_r": target_r,
        "initial_risk_ps": round(risk_ps, 4), "rr": target_r, "net_rr": sz.net_rr,
        "capital_deployed": round(margin, 2), "notional": round(notional, 2), "leverage": lev, "leverage_note": lev_note,
        "estimated_charges": est_fees, "sizing": sz.as_dict(), "slippage_bp_model": slip, "status": "OPEN",
        "checked_through": (int(now.timestamp()) // 60) * 60 + 60, "ltp": ltp, "ltp_at": now, "unrealized_pnl": 0.0,
        "group_id": cand["group_id"], "event_id": ev["_id"], "session": cand["session"],
        "headline": ev.get("headline"), "news_url": ev.get("url"), "disseminated_at": ev.get("disseminated_at"),
        "news_score": view["news_score"], "news_class": view["news_class"], "tech_score": (dec.get("tech") or {}).get("total"),
        "category": view.get("category"), "timing": view.get("timing"), "news_age_min": view.get("age_min"),
        "ingestion_latency_s": ev.get("ingestion_latency_s"), "regime": pend.get("regime"),
        "evidence": {
            "news": {"headline": ev.get("headline"), "summary": (ev.get("summary") or "")[:600], "url": ev.get("url"),
                     "source": ev.get("source"), "disseminated_at": ev.get("disseminated_at"),
                     "first_received_at": ev.get("first_received_at"), "processed_at": ev.get("processed_at"),
                     "classification": cls, "score_parts": view.get("news_parts"), "freshness": view.get("fresh_label")},
            "technical": {"checks": dec.get("checks"), "tech": dec.get("tech"), "trigger": trig,
                          "snapshot": {k: snap.get(k) for k in ("t", "o", "h", "l", "c", "v", "vwap", "ema9", "ema20", "ema50",
                                                                "ema200", "rsi", "macd_hist", "adx", "pdi", "mdi", "rvol",
                                                                "rvol_bar", "atr", "or_high", "or_low", "gap_pct",
                                                                "ret_open_pct", "st_dir", "trend15", "pdh", "pdl")}},
            "market": {"relative": pend.get("rel"), "market": pend.get("market")},
        },
    }
    doc["explanation"] = explain(doc)
    if not await ledger.insert_position(doc):
        await store.coll(store.SIGNALS).update_one({"_id": pend["key"]}, {"$set": {"status": "duplicate"}})
        return True
    await ledger.record_fill(pid, "entry", {"strategy_id": sid, "symbol": sym, "side": side, "qty": qty, "price": round(entry, 4),
                                            "at": now, "method": fill.get("method"), "ref_price": fill.get("ref_price"),
                                            "effective_bp": fill.get("effective_bp"), "levels": fill.get("levels"),
                                            "quote_source": src, "partial": fill.get("partial")})
    await store.coll(store.SIGNALS).update_one({"_id": pend["key"]}, {"$set": {"status": "filled", "position_id": pid,
                                                                               "filled_at": now}})
    await store.coll(store.CANDIDATES).update_one({"_id": cand["_id"]}, {"$addToSet": {"positions": pid}})
    st["entries_today"] += 1
    st["last_entry_at"] = now
    logger.info("news_intraday %s %s %d %s @ %.2f (paper)", sid, side, qty, sym, entry)
    return True


def _rs(x) -> str:
    return "—" if x is None else f"Rs {float(x):,.2f}"


def explain(p: dict) -> str:
    """The news-to-trade story, from recorded data only. Charges are booked at the close and
    shown separately."""
    ev = p["evidence"]["news"]
    tech = p["evidence"]["technical"]
    cls = ev.get("classification") or {}
    fig = cls.get("figures") or {}
    snap = tech.get("snapshot") or {}
    rel = (p["evidence"].get("market") or {}).get("relative") or {}
    trig = tech.get("trigger") or {}

    def t(v):
        v = _aware(v)
        return v.astimezone(IST).strftime("%d %b %H:%M:%S") if isinstance(v, datetime) else "?"
    side_w = "bought" if p["side"] == "BUY" else "sold short"
    bits = [f"{p['strategy_id']} {side_w} {p['qty']:,} {p['symbol']} at {_rs(p['entry_price'])} on {t(p['opened_at'])} IST (paper)."]
    bits.append(f"News: \"{ev.get('headline')}\" from {ev.get('source')}, disseminated {t(ev.get('disseminated_at'))} IST, "
                f"received {t(ev.get('first_received_at'))} IST, processed {t(ev.get('processed_at'))} IST.")
    if fig.get("order_value_cr") is not None:
        s = f"Order value Rs {fig['order_value_cr']:,.0f} crore"
        if fig.get("pct_of_ttm_revenue") is not None:
            s += f" = {fig['pct_of_ttm_revenue']:.1f}% of trailing-twelve-month revenue"
        bits.append(s + " (a booking, not revenue).")
    if fig.get("headline") and cls.get("category") == "results":
        bits.append(f"Results: {fig['headline']}")
    parts = ev.get("score_parts") or {}
    bits.append(f"News impact score {p['news_score']:.0f} ({p['news_class']}): " +
                ", ".join(f"{k} {v:.0f}" for k, v in parts.items()) + f". Direction: {cls.get('direction_label')}; "
                f"freshness at the decision: {ev.get('freshness')}.")
    bits.append(f"Confirmation on the 5-minute bar of {datetime.fromtimestamp(snap['t'], IST).strftime('%H:%M') if snap.get('t') else '?'}: "
                f"close {_rs(snap.get('c'))} vs {trig.get('level_name')} {_rs(trig.get('level'))}; VWAP {_rs(snap.get('vwap'))}; "
                f"EMA9/20 {snap.get('ema9')}/{snap.get('ema20')}; RSI {snap.get('rsi')}; relative volume {snap.get('rvol')}x. "
                f"Technical score {p['tech_score']:.0f}.")
    if rel:
        bits.append(f"Market: NIFTY {rel.get('nifty_ret_pct')}% since the open ({rel.get('regime')}); "
                    f"{rel.get('sector_index')} {rel.get('sector_ret_pct')}% (rank {rel.get('sector_rank')}); "
                    f"stock vs sector {rel.get('stock_vs_sector_pct')}% ({rel.get('move_type')}).")
    sz = p.get("sizing") or {}
    bits.append(f"Risk: stop {_rs(p['stoploss'])} ({p['initial_risk_ps']:.2f} a share), target {_rs(p['target'])} "
                f"({p['target_r']:g}R); {p['qty']:,} shares from a risk budget of {_rs(sz.get('risk_budget'))}, "
                f"binding limit: {sz.get('binding')}; margin {_rs(p['capital_deployed'])} at {p['leverage']:g}x.")
    xr = p.get("exit_rules") or {}
    if execution.rules_active(p):
        parts = []
        if xr.get("breakeven_r"):
            parts.append(f"stop to break-even after charges once it runs {xr['breakeven_r']:g}R")
        if xr.get("trail_r"):
            parts.append(f"trailing {xr.get('trail_atr', 1):g} ATR behind the best price once it runs {xr['trail_r']:g}R")
        bits.append("Exit rules: " + "; ".join(parts) + " (the stop only ever tightens).")
    f = p.get("entry_fill") or {}
    bits.append(f"Fill: {f.get('method')} against a {f.get('quote_source')} quote (reference {_rs(f.get('ref_price'))}, "
                f"{f.get('effective_bp')} bp){'; partial fill' if p.get('partial_fill') else ''}. "
                f"Estimated round-trip charges {_rs(p.get('estimated_charges'))}, booked separately at the close.")
    return " ".join(bits)


# ── managing what is open ───────────────────────────────────────────────────────────

async def _exit_quotes(positions: list[dict]) -> dict[str, dict]:
    ins = [{"token": p.get("token"), "exchange": p.get("exchange") or "NSE"} for p in positions if p.get("token")]
    return await data.full_quotes(ins) if ins else {}


def _quote_for(p: dict, qs: dict[str, dict], now: datetime) -> tuple[dict | None, str]:
    q = qs.get(str(p.get("token")))
    after = now - timedelta(seconds=10)
    ok, why = data.executable(q, data.utcnow(), after=after)
    if ok:
        return q, "angel_full"
    if p.get("tier") == "A":
        sq = data.stream_quote(p["symbol"], data.utcnow())
        ok2, why2 = data.executable(sq, data.utcnow(), after=after)
        if ok2:
            return sq, "stream"
        return None, f"{why}; stream: {why2}"
    return None, why


async def _market_close(p: dict, reason: str, q: dict, src: str, now: datetime) -> bool:
    slip = execution.slippage_bp(p.get("turnover_cr"), p.get("notional"))
    fill = execution.market_exit_fill(q, p["side"], int(p["qty"]), slip)
    fill["quote_source"] = src
    res = await ledger.close(p, float(fill["price"]), reason, now, fill)
    return res is not None


async def _mark(p: dict, ltp: float, now: datetime) -> None:
    """Mark to market - written when the price moved, or every 30 seconds at least."""
    last = _aware(p.get("ltp_at"))
    if p.get("ltp") == ltp and isinstance(last, datetime) and (now - last).total_seconds() < 30:
        return
    await ledger.mark(p, ltp, now)


async def _save_walk(p: dict, chg: dict, now: datetime) -> None:
    """Persist a walk's tighter stop, best price and progress (compare-and-set on OPEN)."""
    if not chg:
        return
    upd = {k: chg[k] for k in ("stoploss", "best_price", "checked_through") if k in chg}
    op: dict = {"$set": upd} if upd else {}
    moves = [{**m, "at": now} for m in chg.get("stop_moves") or []]
    if moves:
        op["$push"] = {"stop_moves": {"$each": moves, "$slice": -50}}
    if op:
        await store.coll(store.POSITIONS).update_one({"_id": p["_id"], "status": "OPEN"}, op)
    p.update(upd)
    if moves:
        p["stop_moves"] = (p.get("stop_moves") or []) + moves


async def manage(now: datetime, cfgs: dict, hhmm: str, today: str) -> None:
    positions = [p for p in await ledger.live_positions() if p.get("status") == "OPEN"]
    if not positions:
        return
    squaring = hhmm >= config.SCHEDULE["squareoff_start"]
    deadline = hhmm >= config.SCHEDULE["squareoff_deadline"]
    force = st.setdefault("force_close", {})
    need_quotes = squaring or any(p["_id"] in force for p in positions)
    tier_b = [p for p in positions if p.get("tier") != "A"]
    qs: dict[str, dict] = {}
    if need_quotes:
        qs = await _exit_quotes(positions)
    elif tier_b and time.monotonic() - st["tier_b_quote_at"] >= TIER_B_QUOTE_S:
        st["tier_b_quote_at"] = time.monotonic()
        qs = await _exit_quotes(tier_b)
    for p in positions:
        try:
            if (p.get("opened_on") or today) < today:
                continue                      # handled by _day_start / reconcile
            reason = force.get(p["_id"]) or ("SQUARE_OFF" if squaring else None)
            if reason:
                q, src = _quote_for(p, qs, now)
                if q is not None and await _market_close(p, reason, q, src, now):
                    force.pop(p["_id"], None)
                    continue
                if deadline and reason == "SQUARE_OFF":
                    await ledger.mark_exit_failed(p, now, f"no executable quote by {config.SCHEDULE['squareoff_deadline']} ({src})")
                    _alert(f"{p['strategy_id']} {p['symbol']}: square-off FAILED - no executable quote by 15:10",
                           position_id=p["_id"])
                continue
            hit = None
            if p.get("tier") == "A":
                mins = data.stream_minutes(p["symbol"], int(p.get("checked_through") or 0))
                if execution.rules_active(p):
                    hit, chg = execution.walk_exit(p, mins, 60, now.timestamp(), scan_exit)
                    await _save_walk(p, chg, now)
                    mins = []
                else:
                    hit = scan_exit(p, mins)
                if hit is None and mins:
                    last_start = int(mins[-1][0])
                    if last_start != p.get("checked_through"):
                        await store.coll(store.POSITIONS).update_one({"_id": p["_id"], "status": "OPEN"},
                                                                     {"$set": {"checked_through": last_start}})
                        p["checked_through"] = last_start
                sq = data.stream_quote(p["symbol"], now)
                if hit is None and sq:
                    b = execution.quote_breach(p, sq["ltp"])
                    if b:
                        hit = (b[0], b[1], int(now.timestamp()))
                    else:
                        await _mark(p, float(sq["ltp"]), now)
            else:
                bars = await data.tier_b_bars(p["symbol"], p["token"], p.get("exchange") or "NSE", now)
                since = int(p.get("checked_through") or 0)
                five = [(b[0], b[1], b[2], b[3], b[4]) for b in bars if b[0] >= since]
                if execution.rules_active(p):
                    hit, chg = execution.walk_exit(p, five, 300, now.timestamp(), scan_exit)
                    await _save_walk(p, chg, now)
                    five = []
                else:
                    hit = scan_exit(p, five)
                if hit is None and five:
                    nxt = int(five[-1][0]) + 300
                    await store.coll(store.POSITIONS).update_one({"_id": p["_id"], "status": "OPEN"},
                                                                 {"$set": {"checked_through": nxt}})
                    p["checked_through"] = nxt
                q = qs.get(str(p.get("token")))
                if hit is None and q and data.executable(q, data.utcnow())[0]:
                    b = execution.quote_breach(p, float(q["ltp"]))
                    if b:
                        hit = (b[0], b[1], int(now.timestamp()))
                    else:
                        await _mark(p, float(q["ltp"]), now)
            if hit:
                why, level, _t = hit
                slip = execution.slippage_bp(p.get("turnover_cr"), p.get("notional"))
                if why == "stoploss":
                    px = execution.stop_fill(level, p["side"], slip)
                    fill = {"method": "stop-market", "level": level, "ref_price": level, "effective_bp": slip}
                    moved = p.get("stop_moves") or []
                    reason = ("STOP_LOSS" if not moved else
                              "TRAILING_STOP" if moved[-1].get("rule") == "trailing" else "BREAKEVEN_STOP")
                else:
                    px = execution.target_fill(level)
                    fill = {"method": "limit at target", "level": level, "ref_price": level, "effective_bp": 0.0}
                    reason = "TARGET"
                fill["minute"] = _t
                await ledger.close(p, px, reason, now, fill)
        except Exception as exc:  # noqa: BLE001
            _err(f"manage {p.get('symbol')}", exc)
    if not squaring:
        await _daily_limits(now, cfgs, today)


async def _daily_limits(now: datetime, cfgs: dict, today: str) -> None:
    """An account at its daily loss limit stops entries and closes its open positions."""
    states = await ledger.states(now)
    for sid, s in states.items():
        dl = risk.daily_limit(s, cfgs[sid]["risk"])
        if dl["hit"] and not s.halted_today:
            await ledger.set_halt(sid, today, f"day P&L {dl['day_pnl']:,.0f} at the -{dl['limit']:,.0f} limit")
            _alert(f"{sid}: daily loss limit reached ({dl['day_pnl']:,.0f}); entries stopped, open positions closing")
            for p in await ledger.live_positions(sid):
                if p.get("status") == "OPEN":
                    st.setdefault("force_close", {})[p["_id"]] = "DAILY_LOSS_LIMIT"
            ledger.invalidate()


async def emergency_square_off(strategy_id: str | None, user: str | None) -> dict:
    """Paper square-off NOW, against fresh quotes; anything without a quote is retried by the
    engine every 5 seconds (it is flagged, never filled at an invented price)."""
    now = data.utcnow()
    positions = [p for p in await ledger.live_positions(strategy_id) if p.get("status") == "OPEN"]
    qs = await _exit_quotes(positions)
    closed, queued = [], []
    for p in positions:
        q, src = _quote_for(p, qs, now)
        if q is not None and await _market_close(p, "EMERGENCY_SQUARE_OFF", q, src, now):
            closed.append(p["_id"])
        else:
            st.setdefault("force_close", {})[p["_id"]] = "EMERGENCY_SQUARE_OFF"
            queued.append(p["_id"])
    _alert(f"emergency paper square-off by {user or 'unknown'}: {len(closed)} closed, {len(queued)} waiting for a quote")
    return {"closed": closed, "waiting_for_quote": queued, "paper_only": True}


# ── after the close ─────────────────────────────────────────────────────────────────

async def reconcile_failed(now: datetime) -> int:
    """EXIT_FAILED positions, after their session closed, at the WORST real print between the
    15:10 deadline and the 15:30 close (lowest low for a long, highest high for a short), moved
    once more by the market-order cost; failing those bars, NSE's official closing price for the
    day, moved the same way. With neither, the position stays EXIT_FAILED and keeps blocking
    its account's entries. Never an invented price."""
    n = 0
    for p in await ledger.live_positions():
        if p.get("status") != "EXIT_FAILED":
            continue
        day = p.get("opened_on")
        if not day:
            continue
        d = date.fromisoformat(day)
        close_at = scoring.at_ist(d, config.SESSION_CLOSE)
        if now < close_at + timedelta(minutes=2):
            continue
        price, basis = None, None
        try:
            if p.get("tier") == "A":
                bars = data.stream_bars(p["symbol"], now)
            else:
                bars = await data.tier_b_bars(p["symbol"], p["token"], p.get("exchange") or "NSE", now)
            dk = indicators.day_key(int(close_at.timestamp()))
            after = [b for b in bars if indicators.day_key(b[0]) == dk and indicators.minute_of_day(b[0]) >= 15 * 60 + 10]
            if after:
                worst = min(b[3] for b in after) if p["side"] == "BUY" else max(b[2] for b in after)
                price, basis = worst, "worst 5-minute print between 15:10 and 15:30"
        except Exception as exc:  # noqa: BLE001
            _err("reconcile bars", exc)
        if price is None:
            try:
                from app.services import nse_archives
                cm = nse_archives.load("cm", d)
                row = ((cm or {}).get("x") or {}).get(p["symbol"])
                if row and row[0]:
                    price, basis = float(row[0]), "NSE bhavcopy closing price"
            except Exception as exc:  # noqa: BLE001
                _err("reconcile bhavcopy", exc)
        if price is None:
            continue
        slip = execution.slippage_bp(p.get("turnover_cr"), p.get("notional"))
        px = execution.adverse(price, p["side"], slip, opening=False)
        fill = {"method": "reconciled", "basis": basis, "ref_price": price, "effective_bp": slip,
                "policy": "worst print after the 15:10 deadline, else the official close; plus one market-order cost"}
        if await ledger.close(p, px, "SQUARE_OFF_FAILED_RECONCILED", now, fill, closed_on=day):
            n += 1
            _alert(f"{p['strategy_id']} {p['symbol']}: failed exit reconciled at {px:.2f} ({basis})", position_id=p["_id"])
    return n


async def daily_report(day: str, now: datetime) -> None:
    try:
        await ledger.write_daily(day, now)
    except Exception as exc:  # noqa: BLE001
        _err("daily report", exc)
    try:
        await _after_moves(day, now)
    except Exception as exc:  # noqa: BLE001
        _err("rejection follow-up", exc)
    try:
        await _reactions(day, now)
    except Exception as exc:  # noqa: BLE001
        _err("news reactions", exc)
    await store.coll(store.HEALTH).replace_one({"_id": "report"}, {"_id": "report", "day": day, "at": now}, upsert=True)


async def _bars_any(symbol: str, tier: str | None, token: str | None, exchange: str | None, now: datetime) -> list[tuple]:
    if tier == "A":
        return data.stream_bars(symbol, now)
    if token:
        return await data.tier_b_bars(symbol, token, exchange or "NSE", now)
    return []


def _ret_after(bars: list[tuple], t0: int, p0: float, minutes: int, sign: int) -> float | None:
    target = t0 + minutes * 60
    after = [b for b in bars if b[0] + 300 <= target and b[0] >= t0]
    if not after or not p0:
        return None
    return round(sign * (after[-1][4] / p0 - 1) * 100, 3)


async def _after_moves(day: str, now: datetime) -> None:
    """How a REJECTED setup's stock moved afterwards - kept apart from executed performance."""
    c = store.coll(store.REJECTIONS)
    cand_tier = {d["symbol"]: d async for d in store.coll(store.CANDIDATES).find({"session": day},
                                                                                {"symbol": 1, "tier": 1, "token": 1,
                                                                                 "exchange": 1})}
    async for r in c.find({"session": day, "after": None}):
        p0 = r.get("price_at_reject")
        side = r.get("side") or 0
        if not p0 or side not in (1, -1):
            continue
        cd = cand_tier.get(r["symbol"]) or {}
        bars = await _bars_any(r["symbol"], cd.get("tier"), cd.get("token"), cd.get("exchange"), now)
        t0 = int(_aware(r["first_seen"]).timestamp())
        dk = indicators.day_key(t0)
        later = [b for b in bars if b[0] >= t0 and indicators.day_key(b[0]) == dk]
        if not later:
            continue
        hi, lo = max(b[2] for b in later), min(b[3] for b in later)
        fav = (hi / p0 - 1) * 100 if side > 0 else (1 - lo / p0) * 100
        adv = (lo / p0 - 1) * 100 if side > 0 else (1 - hi / p0) * 100
        await c.update_one({"_id": r["_id"]}, {"$set": {"after": {
            "m15": _ret_after(later, t0, p0, 15, side), "m30": _ret_after(later, t0, p0, 30, side),
            "m60": _ret_after(later, t0, p0, 60, side), "eod": round(side * (later[-1][4] / p0 - 1) * 100, 3),
            "max_favourable_pct": round(fav, 3), "max_adverse_pct": round(adv, 3), "measured_at": now,
            "note": "hypothetical: what the stock did after the refusal; never part of the paper record"}}})


async def _reactions(day: str, now: datetime) -> None:
    """The stock's move 5/15/30/60 minutes and to the close after each directional news item of
    the session - for the analytics tab only; never read by an entry decision."""
    ev_c = store.coll(store.EVENTS)
    out = store.coll(store.REACTIONS)
    async for ev in ev_c.find({"session_day": day, "duplicate_of": None, "tradeable": True,
                               "classification.direction": {"$in": [1, -1]}}).limit(400):
        if await out.find_one({"_id": ev["_id"]}, {"_id": 1}):
            continue
        trd = await newsflow.tradeable(ev["symbol"])
        if not trd:
            continue
        bars = await _bars_any(ev["symbol"], trd.get("tier"), trd.get("token"), trd.get("exchange"), now)
        d0 = date.fromisoformat(day)
        open_at = int(scoring.at_ist(d0, config.SESSION_OPEN).timestamp())
        rec = int(_aware(ev.get("processed_at") or ev["first_received_at"]).timestamp())
        t0 = max(rec, open_at)
        later = [b for b in bars if b[0] + 300 > t0 and indicators.day_key(b[0]) == indicators.day_key(open_at)]
        if not later:
            continue
        p0 = later[0][1] if t0 == open_at else later[0][4]
        sign = int(ev["classification"]["direction"])
        await out.replace_one({"_id": ev["_id"]}, {
            "_id": ev["_id"], "session": day, "symbol": ev["symbol"], "category": ev["classification"].get("category"),
            "direction": sign, "news_score": (ev.get("score_at_receipt") or {}).get("total"), "timing": ev.get("timing"),
            "p0": p0, "p0_basis": "the open" if t0 == open_at else "the first 5-minute close after receipt",
            "m5": _ret_after(later, t0, p0, 5, sign), "m15": _ret_after(later, t0, p0, 15, sign),
            "m30": _ret_after(later, t0, p0, 30, sign), "m60": _ret_after(later, t0, p0, 60, sign),
            "eod": round(sign * (later[-1][4] / p0 - 1) * 100, 3) if p0 else None, "measured_at": now,
            "note": "measured after the session, in the news direction; never used by a live decision"}, upsert=True)


# ── health ──────────────────────────────────────────────────────────────────────────

async def heartbeat(now: datetime) -> None:
    if time.monotonic() - st["last_heartbeat"] < HEARTBEAT_S:
        return
    st["last_heartbeat"] = time.monotonic()
    await store.coll(store.HEALTH).replace_one({"_id": "engine"}, snapshot(now), upsert=True)


def snapshot(now: datetime) -> dict:
    from app.services.news_intraday import ai
    nf = {k: v for k, v in newsflow.stats.items() if k != "latency_s"}
    lat = newsflow.stats.get("latency_s") or []
    if lat:
        srt = sorted(lat)
        nf["latency_median_s"] = srt[len(srt) // 2]
        nf["latency_p90_s"] = srt[int(len(srt) * 0.9)]
    try:
        from app.services.angel_stream import stream
        stream_d = {"connected": stream.connected, "tokens": len(stream.states)}
    except Exception:  # noqa: BLE001
        stream_d = {"connected": None}
    mk = st.get("market") or {}
    return {"_id": "engine", "at": now, "holder": HOLDER, "leader": st["leader"], "module_state": st.get("state"),
            "draining": st.get("draining"), "cycle_ms": st.get("cycle_ms"), "last_scan_ms": st.get("last_scan_ms"),
            "last_scan_at": st.get("last_scan_at"), "scans_today": st.get("scans_today"),
            "entries_today": st.get("entries_today"), "last_entry_at": st.get("last_entry_at"),
            "pending_entries": len(st.get("pending") or {}), "errors": list(st["errors"])[-25:],
            "alerts": list(st["alerts"])[-25:], "collector": collector.describe(), "newsflow": nf, "ai": ai.describe(),
            "data": dict(data.stats), "tier_b_watched": data.tier_b_symbols(), "stream": stream_d,
            "market": {"regime": mk.get("regime"), "volatility": mk.get("volatility"),
                       "nifty": (mk.get("nifty") or {}).get("ret_pct"), "at": mk.get("at"),
                       "breadth": mk.get("breadth")},
            "paper_only": config.PAPER_ONLY}
