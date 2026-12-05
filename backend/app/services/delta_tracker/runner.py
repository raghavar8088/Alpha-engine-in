"""The tracker's background pass (5 Dec 2026): every LOOP_S it copies what is new in Delta's fills, orders and wallet
ledger (paced GETs), joins new fills to their orders, reads older history while the backfill runs, keeps the 00:00 IST
marks, and runs the monitoring pass (alerts and events). Read only towards Delta and the desks; it writes only the
tracker's dtk_* collections. DELTA_TRACKER_LOOP=0 switches it off (the page then reads what is already copied).

It never raises and never touches premium_live's loop or watcher: its reads go through its own paced client, and a
429 makes it wait out Delta's reset, so the desks' own requests keep priority."""

from __future__ import annotations

import asyncio
import logging
import os
import time

from app.services.delta_tracker import core, health, live, sync
from app.services.delta_tracker.core import TrackerError, day_start, ist_day, next_day, now

logger = logging.getLogger("delta_tracker")

ENABLED = os.getenv("DELTA_TRACKER_LOOP", "1").strip() != "0"
LOOP_S = float(os.getenv("DELTA_TRACKER_LOOP_S", "15"))
START_DELAY_S = float(os.getenv("DELTA_TRACKER_START_DELAY_S", "90"))
BACKFILL_EVERY_S = 60.0
MARKS_EVERY_S = 300.0

STATUS = {"enabled": ENABLED, "started_at": None, "passes": 0, "last_pass_at": None, "last_pass_s": None,
          "last_error": None, "last_error_at": None, "loop_s": LOOP_S}


async def mark_boundaries(database) -> tuple[list[str], list[float]]:
    """The products and the 00:00 IST boundaries the daily P&L needs marks for."""
    syms = set(await database.dtk_fills.distinct("product"))
    try:
        snap = await live.snapshot()
        syms |= {p["product"] for p in snap["positions"] if p.get("size")}
    except TrackerError:
        pass
    firsts = []
    for coll in (database.dtk_fills, database.dtk_tx):
        f = await coll.find_one({}, {"at": 1}, sort=[("at", 1)])
        if f and f.get("at"):
            firsts.append(float(f["at"]))
    if not firsts:
        return sorted(s for s in syms if s), []
    d, today, out = ist_day(min(firsts)), ist_day(now()), []
    while d <= today:
        out.append(day_start(d))
        d = next_day(d)
    return sorted(s for s in syms if s), out


async def one_pass(database, *, backfill: bool, marks: bool) -> dict:
    out = {}
    for name in ("orders", "fills", "tx"):            # orders first, so new fills find theirs
        try:
            out[name] = {"new": await sync.forward(database, name)}
            if backfill:
                out[name]["back_done"] = await sync.backfill(database, name)
        except TrackerError as exc:
            await sync._save(database, name, last_err=str(exc)[:240], last_err_at=now())
            out[name] = {"error": str(exc)[:240]}
    try:
        out["linked"] = await sync.link_fills(database)
    except TrackerError as exc:
        out["linked"] = str(exc)[:200]
    if marks:
        syms, bounds = await mark_boundaries(database)
        out["marks"] = await sync.ensure_marks(database, syms, bounds)
    out["observe"] = await health.observe(database)
    return out


async def run() -> None:
    """Started once by the tracker routes' startup hook."""
    if not ENABLED:
        logger.info("delta tracker: background pass off (DELTA_TRACKER_LOOP=0)")
        return
    await asyncio.sleep(START_DELAY_S)              # the desks arm and settle first
    database = core.db()
    if database is None:
        logger.info("delta tracker: no database configured; background pass not started")
        return
    await sync.ensure_indexes(database)
    STATUS["started_at"] = now()
    await health._event(database, "tracker_started", "Tracker started (the backend started)", group="system",
                        data={"loop_s": LOOP_S})
    last_back = last_marks = 0.0
    while True:
        t0 = time.monotonic()
        try:
            back = now() - last_back > BACKFILL_EVERY_S
            mk = now() - last_marks > MARKS_EVERY_S
            await one_pass(database, backfill=back, marks=mk)
            if back:
                last_back = now()
            if mk:
                last_marks = now()
        except asyncio.CancelledError:
            raise
        except Exception as exc:                     # noqa: BLE001 - the pass must outlive any one failure
            STATUS.update(last_error=f"{exc.__class__.__name__}: {str(exc)[:200]}", last_error_at=now())
            logger.warning("delta tracker: pass failed", exc_info=True)
        STATUS.update(passes=STATUS["passes"] + 1, last_pass_at=now(), last_pass_s=round(time.monotonic() - t0, 2))
        await asyncio.sleep(max(5.0, LOOP_S - (time.monotonic() - t0)))
