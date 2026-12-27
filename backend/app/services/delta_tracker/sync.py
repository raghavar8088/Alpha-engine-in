"""Delta's account history copied into the tracker's own collections, incrementally (5 Dec 2026).

Three streams, each deduped by Delta's own id (an upsert per row, so a page read twice changes nothing):
- dtk_fills   GET /v2/fills                 every execution, with Delta's fee (GST included) and the position after it
- dtk_orders  GET /v2/orders/history        every closed or cancelled order, with its client order id, where it came
                                             from (meta_data.source / order_source; the address masked, see core.mask_ip)
                                             and Delta's own realised P&L for it
- dtk_tx      GET /v2/wallet/transactions   the wallet ledger: realised P&L (cashflow), fees, funding, deposits ...,
                                             each with the balance after it
and dtk_marks: Delta's mark price at each 00:00 IST (30-minute MARK:<symbol> candles), for the daily P&L.

Each pass reads what is new (from the newest row already copied, less OVERLAP_S, paging Delta's `after` cursor);
the backfill walks back through older pages, one paced page at a time, until Delta has no older page: that row is
the earliest history Delta serves (shown on the page). Progress lives in dtk_state, so a restart resumes where it
stopped. Every read goes through core.C (GET only, paced).
"""

from __future__ import annotations

import asyncio
import logging
import os

from pymongo import UpdateOne

from app.services.delta_tracker import core
from app.services.delta_tracker.core import C, TrackerError, learn_server_ip, mask_ip, now, num, us_of

logger = logging.getLogger("delta_tracker")

PAGE = int(os.getenv("DELTA_TRACKER_PAGE", "500"))
OVERLAP_S = 180                 # each forward pass re-reads this much before the newest row it has (late rows)
FWD_PAGES = 60                  # pages a forward pass may read (500 rows each) before leaving the rest for the next
BACK_PAGES = int(os.getenv("DELTA_TRACKER_BACK_PAGES", "12"))   # older pages read per pass while the backfill runs
LINK_BATCH = 3000               # fills joined to their orders per pass
LOOKUP_PER_PASS = 20            # orders still unread (open, part-filled) asked for by id per pass
STATE = "dtk_state"

STREAMS = {
    "fills": {"path": "/v2/fills", "coll": "dtk_fills", "what": "fills"},
    "orders": {"path": "/v2/orders/history", "coll": "dtk_orders", "what": "orders (closed and cancelled)"},
    "tx": {"path": "/v2/wallet/transactions", "coll": "dtk_tx", "what": "wallet transactions"},
}


# ── one row of each stream, as stored ────────────────────────────────────────────────────────────────────────────


def _s(v) -> str | None:
    return None if v is None or v == "" else str(v)


def norm_fill(r: dict) -> dict | None:
    us = us_of(r.get("created_at"))
    fid = r.get("id")
    if us is None or not fid:
        return None
    meta = r.get("meta_data") or {}
    npos = meta.get("new_position") or {}
    size = int(round(num(r.get("size"))))
    return {"_id": str(fid), "us": us, "at": us / 1e6, "product": r.get("product_symbol"),
            "pid": int(num(r.get("product_id"))), "side": r.get("side"), "size": size,
            "signed": size if r.get("side") == "buy" else -size, "price": _s(r.get("price")),
            "notional": _s(r.get("notional")), "fee": _s(r.get("commission")) or "0",
            "fee_ex_gst": _s(meta.get("rack_commission_without_gst")), "role": r.get("role"),
            "order_id": _s(r.get("order_id")), "fill_type": r.get("fill_type"), "src": meta.get("source"),
            "otype": meta.get("order_type"), "mark": _s(meta.get("mark")), "order_price": _s(meta.get("order_price")),
            "pos_after": None if npos.get("size") is None else int(round(num(npos.get("size")))),
            "liq_after": _s(npos.get("liquidation_price")), "settle": r.get("settling_asset_symbol"),
            "cv": _s((r.get("product") or {}).get("contract_value")) if isinstance(r.get("product"), dict) else None,
            "osize": None if meta.get("order_size") is None else int(round(num(meta.get("order_size")))),
            "ounfilled": None if meta.get("order_unfilled_size") is None else int(round(num(meta.get("order_unfilled_size"))))}


def norm_order(r: dict) -> dict | None:
    us = us_of(r.get("created_at"))
    oid = r.get("id")
    if us is None or not oid:
        return None
    meta = r.get("meta_data") or {}
    cid = _s(r.get("client_order_id"))
    learn_server_ip(cid, meta.get("ip"))
    size = int(round(num(r.get("size"))))
    unfilled = int(round(num(r.get("unfilled_size"))))
    upd = us_of(r.get("updated_at"))
    return {"_id": str(oid), "us": us, "at": us / 1e6, "upd": None if upd is None else upd / 1e6, "cid": cid,
            "cid24": cid[:24] if cid else None, "app": core.is_app_cid(cid),
            "product": r.get("product_symbol"), "pid": int(num(r.get("product_id"))), "side": r.get("side"),
            "size": size, "unfilled": unfilled, "filled": max(0, size - unfilled), "state": r.get("state"),
            "otype": r.get("order_type"), "stype": r.get("stop_order_type"), "stop_px": _s(r.get("stop_price")),
            "limit_px": _s(r.get("limit_price")), "trig": r.get("stop_trigger_method"), "tif": r.get("time_in_force"),
            "reduce_only": bool(r.get("reduce_only")), "avg": _s(r.get("average_fill_price")),
            "fee": _s(r.get("paid_commission")) or "0", "cancel": r.get("cancellation_reason"),
            "src": meta.get("source"), "ip": mask_ip(meta.get("ip")), "osrc": meta.get("order_source"),
            "pnl": _s(meta.get("pnl")), "net_pnl": _s(meta.get("net_pnl")), "entry_px": _s(meta.get("entry_price")),
            "exit_px": _s(meta.get("avg_exit_price")), "bracket": bool(r.get("bracket_order"))}


TX_META = ("fill_uuid", "gst", "amount_without_gst", "entry_price", "exit_price", "position_size", "product_symbol",
           "order_id", "remarks", "transaction_id", "conversion_rate", "funding_rate")


def norm_tx(r: dict) -> dict | None:
    us = us_of(r.get("created_at"))
    tid = r.get("uuid") or r.get("id")
    if us is None or not tid:
        return None
    meta = r.get("meta_data") or {}
    return {"_id": str(tid), "us": us, "at": us / 1e6, "type": str(r.get("transaction_type") or "unknown"),
            "amount": _s(r.get("amount")) or "0", "balance": _s(r.get("balance")), "asset": r.get("asset_symbol"),
            "product": r.get("product_symbol") or meta.get("product_symbol"), "pid": r.get("product_id"),
            "fill": _s(meta.get("fill_uuid")), "gst": _s(meta.get("gst")), "ex_gst": _s(meta.get("amount_without_gst")),
            "entry_px": _s(meta.get("entry_price")), "exit_px": _s(meta.get("exit_price")),
            "pos": meta.get("position_size"),
            "meta": {k: meta[k] for k in TX_META if k in meta and k not in ("fill_uuid", "gst", "amount_without_gst",
                                                                             "entry_price", "exit_price",
                                                                             "position_size", "product_symbol")}}


NORM = {"fills": norm_fill, "orders": norm_order, "tx": norm_tx}


# ── progress ─────────────────────────────────────────────────────────────────────────────────────────────────────


async def state(database, name: str) -> dict:
    return await getattr(database, STATE).find_one({"_id": f"sync|{name}"}) or {"_id": f"sync|{name}"}


async def _save(database, name: str, **fields) -> None:
    await getattr(database, STATE).update_one({"_id": f"sync|{name}"}, {"$set": {**fields, "updated": now()}},
                                              upsert=True)


async def _upsert(database, name: str, rows: list) -> tuple[int, int | None, int | None]:
    """Rows stored (deduped by Delta's id), and the newest / oldest time among them (microseconds)."""
    if name == "orders":                          # this server's address first, so an order before ours reads it too
        for r in rows or []:
            if isinstance(r, dict):
                learn_server_ip(_s(r.get("client_order_id")), (r.get("meta_data") or {}).get("ip"))
    docs = [d for d in (NORM[name](r) for r in rows or [] if isinstance(r, dict)) if d is not None]
    if not docs:
        return 0, None, None
    extra = {"linked": False} if name == "fills" else {}
    ops = [UpdateOne({"_id": d["_id"]}, {"$set": d, **({"$setOnInsert": extra} if extra else {})}, upsert=True)
           for d in docs]
    await getattr(database, STREAMS[name]["coll"]).bulk_write(ops, ordered=False)
    return len(docs), max(d["us"] for d in docs), min(d["us"] for d in docs)


# ── the forward pass and the backfill ─────────────────────────────────────────────────────────────────────────────


async def forward(database, name: str) -> int:
    """What is new since the newest row copied (and the first page, the first time). Returns the rows read. A window
    too busy for one pass (FWD_PAGES pages) is kept in `holes` (its cursor and floor) and finished by later passes."""
    spec = STREAMS[name]
    st = await state(database, name)
    if st.get("newest_us") is None:
        res, meta = await C.get(f"{spec['path']}?page_size={PAGE}", paced=True)
        rows = res or []
        n, hi, lo = await _upsert(database, name, rows)
        await _save(database, name, newest_us=hi, oldest_us=lo, back_after=meta.get("after"),
                    back_done=not meta.get("after") or len(rows) < PAGE, rows_read=n, started=now(), last_ok=now(),
                    last_err=None, holes=[])
        return n
    total, newest = 0, int(st["newest_us"])
    jobs = [(int(h["floor_us"]), h.get("after")) for h in (st.get("holes") or []) if h.get("floor_us") is not None]
    jobs.append((newest - OVERLAP_S * 1_000_000, None))
    holes = []
    for floor_us, after in jobs:
        pages = 0
        while True:
            q = f"{spec['path']}?page_size={PAGE}&start_time={floor_us}" + (f"&after={after}" if after else "")
            res, meta = await C.get(q, paced=True)
            rows = res or []
            n, hi, _lo = await _upsert(database, name, rows)
            total += n
            if hi is not None:
                newest = max(newest, hi)
            after = meta.get("after")
            pages += 1
            if not after or len(rows) < PAGE:
                break
            if pages >= FWD_PAGES:
                holes.append({"after": after, "floor_us": floor_us})
                break
    await _save(database, name, newest_us=newest, holes=holes, last_ok=now(), last_err=None,
                rows_read=int(st.get("rows_read") or 0) + total)
    return total


async def backfill(database, name: str, pages: int = BACK_PAGES) -> bool:
    """Up to `pages` older pages; True once Delta has no older one (the earliest history it serves is copied)."""
    spec = STREAMS[name]
    st = await state(database, name)
    if st.get("back_done") or st.get("oldest_us") is None:
        return bool(st.get("back_done"))
    oldest, after, total = int(st["oldest_us"]), st.get("back_after"), 0
    done = False
    for _ in range(max(1, pages)):
        q = f"{spec['path']}?page_size={PAGE}&" + (f"after={after}" if after else f"end_time={oldest}")
        try:
            res, meta = await C.get(q, paced=True)
        except TrackerError as exc:
            if after and "HTTP 4" in str(exc):     # a cursor Delta no longer takes: go on by time instead
                after = None
                continue
            raise
        rows = res or []
        n, _hi, lo = await _upsert(database, name, rows)
        total += n
        if lo is not None:
            oldest = min(oldest, lo)
        after = meta.get("after")
        if not rows or not after:
            done = True
            break
    await _save(database, name, oldest_us=oldest, back_after=after, back_done=done,
                **({"back_done_at": now()} if done else {}), rows_read=int(st.get("rows_read") or 0) + total,
                last_ok=now(), last_err=None)
    return done


async def link_fills(database) -> int:
    """Each copied fill joined to its order: client order id, order type, source. Orders not in the history yet (still
    open, or only part-filled) are asked for by id, a few a pass. An expiry is no order's fill: Delta settles the option
    itself and gives the fill a code of its own, not an order's number. Asked for as an order, Delta refused it, eight of
    them every pass for a day after each expiry (28 Dec 2026: every read this tracker had failed)."""
    fills, orders = database.dtk_fills, database.dtk_orders
    todo = [f async for f in fills.find({"linked": False}, {"order_id": 1, "at": 1, "fill_type": 1}).sort("at", -1).limit(LINK_BATCH)]
    expired = [f["_id"] for f in todo if f.get("fill_type") == "settlement"]
    if expired:
        await fills.bulk_write([UpdateOne({"_id": i}, {"$set": {"linked": True, "cid": None, "app": False}}) for i in expired],
                               ordered=False)
        todo = [f for f in todo if f.get("fill_type") != "settlement"]
    if not todo:
        return len(expired)
    ids = sorted({f["order_id"] for f in todo if f.get("order_id")})
    found: dict[str, dict] = {}
    for i in range(0, len(ids), 500):
        async for o in orders.find({"_id": {"$in": ids[i:i + 500]}}, {"cid": 1, "cid24": 1, "app": 1, "otype": 1,
                                                                      "stype": 1, "reduce_only": 1, "src": 1, "ip": 1,
                                                                      "osrc": 1}):
            found[o["_id"]] = o
    asked = 0
    for oid in ids:
        if oid in found or asked >= LOOKUP_PER_PASS or not str(oid).isdigit():     # an order's id is a number
            continue
        asked += 1
        try:
            res, _meta = await C.get(f"/v2/orders/{oid}", paced=True)
        except TrackerError:
            continue
        d = norm_order(res) if isinstance(res, dict) else None
        if d:
            found[oid] = d
            if d.get("state") in ("closed", "cancelled"):
                await orders.update_one({"_id": d["_id"]}, {"$set": d}, upsert=True)
    ops, linked = [], len(expired)
    for f in todo:
        o = found.get(f.get("order_id") or "")
        if o is None:
            continue
        linked += 1
        ops.append(UpdateOne({"_id": f["_id"]}, {"$set": {
            "linked": True, "cid": o.get("cid"), "cid24": o.get("cid24"), "app": bool(o.get("app")),
            "o_type": o.get("otype"), "o_stype": o.get("stype"), "o_reduce": bool(o.get("reduce_only")),
            "o_src": o.get("src"), "o_ip": o.get("ip"), "o_osrc": o.get("osrc")}}))
    ost = await state(database, "orders")
    if ost.get("back_done"):                          # the orders history is complete: an order still missing is
        for f in todo:                                # older than what Delta serves, or gone; the fill keeps no id
            if f.get("order_id") not in found and float(f.get("at") or 0) < now() - 86400:
                ops.append(UpdateOne({"_id": f["_id"]}, {"$set": {"linked": True, "cid": None, "app": False,
                                                                  "order_missing": True}}))
    if ops:
        await fills.bulk_write(ops, ordered=False)
    return linked


# ── marks at 00:00 IST ───────────────────────────────────────────────────────────────────────────────────────────

MARK_STEP_S = 1800              # 30-minute candles: the one that ends at 00:00 IST closes on the boundary
MARK_SPAN = 1900                # candles a request asks for (Delta serves up to 2000)


async def ensure_marks(database, symbols: list[str], boundaries: list[float], cap_requests: int = 12) -> int:
    """Delta's mark price at each boundary (epoch s of an IST midnight) for each symbol, read once and kept."""
    if not symbols or not boundaries:
        return 0
    coll = database.dtk_marks
    have = set()
    async for m in coll.find({"at": {"$gte": min(boundaries) - 1, "$lte": max(boundaries) + 1}}, {"_id": 1}):
        have.add(m["_id"])
    made, requests = 0, 0
    for sym in symbols:
        need = sorted(b for b in boundaries if f"{sym}|{int(b)}" not in have and b <= now())
        i = 0
        while i < len(need) and requests < cap_requests:
            first = need[i]
            chunk = [b for b in need[i:] if b - first <= (MARK_SPAN - 2) * MARK_STEP_S]
            i += len(chunk)
            start, end = int(first - 2 * MARK_STEP_S), int(chunk[-1] + 60)
            requests += 1
            try:
                res, _meta = await C.get(f"/v2/history/candles?resolution=30m&symbol=MARK:{sym}&start={start}&end={end}",
                                         signed=False, paced=True)
            except TrackerError:
                continue
            candles = sorted((c for c in res or [] if isinstance(c, dict) and c.get("time") is not None),
                             key=lambda c: int(c["time"]))
            ops = []
            for b in chunk:
                before = [c for c in candles if int(c["time"]) + MARK_STEP_S <= b]
                if not before:
                    continue
                c = before[-1]
                ops.append(UpdateOne({"_id": f"{sym}|{int(b)}"}, {"$set": {
                    "sym": sym, "at": float(b), "mark": _s(c.get("close")),
                    "candle_at": int(c["time"]), "src": "Delta MARK candle, 30 min"}}, upsert=True))
            if ops:
                await coll.bulk_write(ops, ordered=False)
                made += len(ops)
    return made


# ── one pass, and the indexes ────────────────────────────────────────────────────────────────────────────────────


async def ensure_indexes(database) -> None:
    """Never raises (a startup hook must not)."""
    specs = {"dtk_fills": [[("at", 1)], [("product", 1), ("at", 1)], [("order_id", 1)], [("linked", 1)],
                           [("cid24", 1)]],
             "dtk_orders": [[("at", 1)], [("cid24", 1)], [("app", 1), ("at", 1)], [("product", 1), ("at", 1)]],
             "dtk_tx": [[("at", 1)], [("type", 1), ("at", 1)], [("fill", 1)]],
             "dtk_marks": [[("at", 1)]], "dtk_events": [[("at", 1)], [("kind", 1), ("at", 1)]],
             "dtk_alerts": [[("last_seen", 1)], [("resolved_at", 1)]]}
    for coll, keys in specs.items():
        for k in keys:
            try:
                await getattr(database, coll).create_index(k)
            except Exception:                         # noqa: BLE001
                logger.warning("delta tracker: index %s %s not made", coll, k, exc_info=True)


async def sync_once(database, backfill_pages: int = BACK_PAGES) -> dict:
    """One pass of every stream: what is new, then some older pages while the backfill runs, then fills linked to
    their orders. A stream that fails keeps its error for the health tab; the others go on."""
    out = {}
    for name in ("orders", "fills", "tx"):            # orders first, so new fills find theirs
        try:
            n = await forward(database, name)
            done = await backfill(database, name, backfill_pages)
            out[name] = {"new": n, "back_done": done}
        except TrackerError as exc:
            await _save(database, name, last_err=str(exc)[:240], last_err_at=now())
            out[name] = {"error": str(exc)[:240]}
        except Exception as exc:                     # noqa: BLE001 - one stream never stops the others
            logger.warning("delta tracker: %s sync failed", name, exc_info=True)
            await _save(database, name, last_err=f"{exc.__class__.__name__}: {str(exc)[:200]}", last_err_at=now())
            out[name] = {"error": str(exc)[:240]}
    try:
        out["linked"] = await link_fills(database)
    except Exception:                                # noqa: BLE001
        logger.warning("delta tracker: fills not linked this pass", exc_info=True)
    return out


async def coverage(database) -> dict:
    """For the page: each stream's earliest and newest copied row, whether the backfill reached Delta's earliest, and
    the last good and failed pass."""
    out = {}
    for name, spec in STREAMS.items():
        st = await state(database, name)
        out[name] = {"what": spec["what"], "rows": await getattr(database, spec["coll"]).count_documents({}),
                     "earliest": (st.get("oldest_us") or 0) / 1e6 or None, "newest": (st.get("newest_us") or 0) / 1e6 or None,
                     "complete": bool(st.get("back_done")), "last_ok": st.get("last_ok"), "last_err": st.get("last_err"),
                     "last_err_at": st.get("last_err_at"), "holes": len(st.get("holes") or [])}
    return out

