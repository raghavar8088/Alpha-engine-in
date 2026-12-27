"""Delta Exchange Live Trading -> P&L & Activity Tracker (5 Dec 2026): the account-level monitor of every real-money
desk on Delta Exchange India. STRICTLY READ ONLY.

Every route here is a GET. None places, changes or cancels an order, closes a position, changes leverage or margin,
switches a desk or a strategy, or writes a desk's records: the services behind them read Delta through a client that
has only GET (delta_tracker.core.ReadOnlyDelta), read the desks' records with find(), and write only the tracker's own
dtk_* collections. Mounted under the premium routes (/api/premium-paper/live/tracker/...), so the door-level cache
leaves it alone (premium-paper/live is in api_cache.NEVER_CACHE) and its own shared caches set the pace.
"""

from __future__ import annotations

import asyncio
import json
import logging
from decimal import Decimal
from functools import wraps

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user

logger = logging.getLogger("delta_tracker")
router = APIRouter(prefix="/live/tracker", tags=["delta-tracker"])

_tasks: set = set()
_HEALTH = {"at": 0.0, "out": None}
_HEALTH_LOCK = asyncio.Lock()
HEALTH_TTL_S = 5.0


@router.on_event("startup")
async def _start_tracker() -> None:
    # FastAPI runs an included router's startup handler more than once: the pass must start once. A fault here never
    # touches the desks' own start (their hook is separate and runs first).
    if _tasks:
        return
    try:
        from app.services.delta_tracker import runner
        _tasks.add(asyncio.create_task(runner.run()))
    except Exception:  # noqa: BLE001
        logger.exception("delta tracker: background pass not started")


def _default(o):
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    return str(o)


def _json(out, status: int = 200) -> Response:
    return Response(content=json.dumps(out, separators=(",", ":"), default=_default), media_type="application/json",
                    status_code=status)


def _guard(fn):
    """A read the tracker cannot make answers 503 with the reason (never a key or a signature); anything else 500."""
    @wraps(fn)
    async def inner(*a, **k):
        from app.services.delta_tracker.core import TrackerError
        try:
            out = await fn(*a, **k)
        except TrackerError as exc:
            return _json({"error": str(exc), "unavailable": True}, 503)
        except Exception as exc:  # noqa: BLE001
            logger.warning("delta tracker: %s failed", fn.__name__, exc_info=True)
            return _json({"error": f"{exc.__class__.__name__}: {str(exc)[:200]}"}, 500)
        return out if isinstance(out, Response) else _json(out)
    return inner


def _days(from_: str | None, to: str | None, default_days: int = 30):
    from app.services.delta_tracker.core import day_start, ist_day, next_day, now, parse_day
    today = ist_day(now())
    to_day = parse_day(to, today)
    if to_day > today:
        to_day = today
    from_day = parse_day(from_, next_day(to_day, -(default_days - 1)))
    if from_day > to_day:
        from_day = to_day
    return from_day, to_day, day_start(from_day), day_start(next_day(to_day))


async def _db():
    from app.services.delta_tracker import core
    database = core.db()
    if database is None:
        raise core.TrackerError("the tracker's database is not configured on this server")
    return database


# ── now ──────────────────────────────────────────────────────────────────────────────────────────────────────────


@router.get("/live")
@_guard
async def tracker_live(force: bool = False, _user: dict = Depends(get_current_user)):
    """The account now: wallet, positions (netted, with the trades inside each), resting orders, the account against
    the records per product, prices. Shared by every viewer for 1.5 s."""
    from app.services.delta_tracker import live, runner
    snap = await live.snapshot(force=force)
    return {**snap, "runner": runner.STATUS}


async def _health_cached(database):
    from app.services.delta_tracker import core, health
    async with _HEALTH_LOCK:
        if _HEALTH["out"] is None or core.now() - _HEALTH["at"] > HEALTH_TTL_S:
            _HEALTH["out"] = await health.health(database)
            _HEALTH["at"] = core.now()
        return _HEALTH["out"]


@router.get("/overview")
@_guard
async def tracker_overview(_user: dict = Depends(get_current_user)):
    """The Overview tab and the top strip: the account, P&L by period, activity, and the ten quick answers."""
    from app.services.delta_tracker import core, health, live, pnl, recon
    from app.services.delta_tracker.core import fl, ist_day, next_day, now
    database = await _db()
    snap = await live.snapshot()
    ds = await pnl.dataset()
    at = now()
    today = ist_day(at)
    yday = next_day(today, -1)
    fresh = await asyncio.to_thread(pnl.daily, ds["txs"], ds["fills"], ds["marks"], ds["cv"], snap["positions"],
                                    pnl.live_marks(snap), at, yday)
    days = [r for r in ds["days"] if r["day"] < yday] + fresh
    periods = pnl.period_sums(days, today)
    rows = pnl.whole(ds["rows"])                             # an option position of several legs is one trade
    closed_all = [t for t in rows if t["status"] == "closed"]
    life = pnl.metrics(days, closed_all)
    closed_today = [t for t in rows if t["status"] == "closed" and t["day_closed"] == today]
    opened_today = [t for t in rows if t["day_opened"] == today]
    wins = [t for t in closed_today if (t.get("net") or 0) > 0]
    losses = [t for t in closed_today if (t.get("net") or 0) < 0]
    day0 = core.day_start(today)
    rejected = failed = 0
    for x in ds["join"]["per"].values():
        t = x["t"]
        if t.get("deleted") or float(t.get("created_at") or 0) < day0:
            continue
        if t.get("status") == "error":
            rejected += 1
            failed += 1
        elif t.get("status") == "skipped" and ("did not fill" in str(t.get("reason") or "") or "refused" in str(t.get("reason") or "")):
            failed += 1
    active = 0
    for k, d in core.desks().items():
        st = (ds.get("states") or {}).get(k) or {}
        if st.get("mode") == "live":
            active += sum(1 for p in d.picks if live.pick_on(st, p.acct, p.mkt))
    for st in (ds.get("states") or {}).values():             # the options desks
        if st.get("opt") and st.get("mode") == "live":
            active += sum(1 for acct, mkt, _name in st["picks"] if live.pick_on(st, acct, mkt))
    rec = snap.get("recon") or []
    mism = [r for r in rec if r["status"] == "mismatch"]
    unmanaged = [r for r in rec if r.get("unmanaged")]
    rep = await recon.report()
    outside24 = [o for o in rep.get("outside") or [] if at - o["at"] < 86400]
    hl = await _health_cached(database)
    pos = [p for p in snap["positions"] if p["size"]]
    seen = [p for p in pos if p["protection"] == "watched"]
    acct = snap["account"]
    crit = (hl.get("alerts_active") or {}).get("critical", 0)
    exe = [c for c in hl["checks"] if c["group"] == "execution" and c["key"] in ("unconfirmed", "failures") or
           c["key"].startswith("engine_")]
    exe_bad = [c for c in exe if c["status"] in ("critical", "attention")]
    conn = hl["overall"]["connection"]

    def ans(q, a, status, detail=None, tone=None):
        return {"q": q, "a": a, "status": status, "detail": detail, "tone": tone}
    tnet = periods["today"]["net"]
    answers = [
        ans("Money on Delta", f"${acct.get('equity'):,.2f}" if acct.get("equity") is not None else "unavailable",
            "ok" if acct.get("ok") else "unknown",
            f"balance {core.usd_text(acct.get('balance'), 2)}, available {core.usd_text(acct.get('available'), 2)}"
            if acct.get("ok") else None),
        ans("Today's P&L", "unavailable" if tnet is None else f"{'+' if tnet >= 0 else '-'}${abs(tnet):,.4f}",
            "unknown" if tnet is None else "ok", "net: realised + fees + funding + today's unrealised change",
            None if tnet is None else "pos" if tnet > 0 else "neg" if tnet < 0 else None),
        ans("Open positions", str(len(pos)), "ok", ", ".join(f"{p['product']} {p['size']:+d}" for p in pos) or "flat"),
        ans("Active orders", str(len(snap.get("orders") or [])), "ok",
            f"{sum(1 for o in snap['orders'] if o.get('stype') == 'stop_loss_order')} stop(s), "
            f"{sum(1 for o in snap['orders'] if o.get('stype') == 'take_profit_order')} target(s)"),
        ans("All protected?", "Yes" if all(p["protection"] == "protected" for p in pos) else "No",
            "ok" if all(p["protection"] == "protected" for p in pos) else
            "bad" if any(p["protection"] == "unprotected" for p in pos) else "warn",
            "; ".join([f"{p['product']}: {p['protection']}" for p in pos if p["protection"] not in ("protected", "watched")]
                      + ([health.options_watched(len(seen))] if seen else [])) or None),
        ans("App = Delta?", "Yes" if not mism else "No", "ok" if not mism else "bad",
            "; ".join(f"{r['product']}: Delta {r['delta']:+d}, app {r['app']:+d}" for r in mism) or None),
        ans("Strategies executing correctly?", "Yes" if not exe_bad else "Check", "ok" if not exe_bad else "warn",
            "; ".join(f"{c['label']}: {c['detail'] or c['value']}" for c in exe_bad) or None),
        ans("Unknown or manual trades?",
            f"{len(outside24)} order(s) in 24 h" if outside24
            else f"{sum(int(r['unmanaged']) for r in unmanaged)} contract(s) no trade owns" if unmanaged else "None",
            "bad" if outside24 else "warn" if unmanaged else "ok",
            "; ".join(f"{o['side']} {o['size']} {o['product']} ({o['source']})" for o in outside24[:4])
            or "; ".join(f"{r['product']}: {r['unmanaged']} on Delta that no open trade owns" for r in unmanaged) or None),
        ans("Integration OK?", {"healthy": "Yes"}.get(conn, conn.capitalize()),
            "ok" if conn == "healthy" else "unknown" if conn == "unknown" else "warn" if conn == "degraded" else "bad"),
        ans("Needs attention now?", "Yes" if crit or hl["overall"]["status"] == "critical" else "No",
            "bad" if crit or hl["overall"]["status"] == "critical" else "ok",
            f"{crit} critical alert(s)" if crit else None),
    ]
    return {
        "at": at, "today": today, "account": acct, "periods": periods,
        "lifetime": {k: life.get(k) for k in ("return_pct_twr", "max_dd", "max_dd_pct", "fees", "funding", "gst",
                                              "net_total", "costs", "unavailable_days")},
        "first_day": days[0]["day"] if days else None,
        "open_pnl": fl(sum((Decimal(str(p.get("unrealised_usd") or 0)) for p in pos), Decimal(0)), 6),
        "activity": {"open_positions": len(pos), "open_orders": len(snap.get("orders") or []),
                     "entered_today": len(opened_today), "closed_today": len(closed_today), "wins": len(wins),
                     "losses": len(losses),
                     "win_rate": round(len(wins) / len(closed_today) * 100, 2) if closed_today else None,
                     "active_strategies": active, "rejected_today": rejected, "failed_today": failed,
                     "mismatches": len(mism), "unmanaged_products": len(unmanaged),
                     "unmanaged_contracts": sum(int(r["unmanaged"]) for r in unmanaged),
                     "outside_orders_24h": len(outside24)},
        "answers": answers, "health": hl["overall"], "alerts_active": hl.get("alerts_active"),
        "fresh": snap.get("fresh"), "copied_to": ds["fills"][-1]["at"] if ds["fills"] else None, "data_at": ds["at"],
        "currency": {"inr_rate": acct.get("inr_rate"), "source": acct.get("inr_rate_src")}}


# ── orders and fills ─────────────────────────────────────────────────────────────────────────────────────────────


def _order_row(o: dict, w: dict, x: dict | None, fills: list[dict]) -> dict:
    from app.services.delta_tracker import core
    from app.services.delta_tracker.core import dec, fl
    t = (x or {}).get("t") or {}
    role = w.get("role")
    avg = dec(o.get("avg"))
    if role == "entry":
        ref = dec((t.get("plan") or {}).get("price"))
        ref_what = "the strategy's planned price"
    elif o.get("stop_px"):
        ref, ref_what = dec(o.get("stop_px")), "the trigger price"
    elif o.get("limit_px") and o.get("otype") == "limit_order":
        ref, ref_what = dec(o.get("limit_px")), "the limit price"
    else:
        ref, ref_what = None, None
    sgn_ = 1 if o.get("side") == "buy" else -1
    slip = fl(sgn_ * (avg - ref) / ref * 10000, 3) if (avg is not None and ref) else None
    lat = None
    if role == "entry" and t.get("created_at"):
        lat = round(float(o["at"]) - float(t["created_at"]), 3)
    return {"id": o["_id"], "cid": o.get("cid"), "kind": w["kind"], "role": role,
            "role_text": core.ROLE_WORDS.get(role or "", "Outside this app" if w["kind"] == "outside" else None),
            "desk": w.get("desk"), "desk_title": core.desk_title(w.get("desk")) if w.get("desk") else None,
            "trade_id": w.get("trade_id"), "strategy": t.get("acct"), "strategy_name": t.get("name"),
            "product": o.get("product"), "side": o.get("side"), "otype": o.get("otype"), "stype": o.get("stype"),
            "size": o.get("size"), "filled": o.get("filled"), "unfilled": o.get("unfilled"), "limit_px": o.get("limit_px"),
            "stop_px": o.get("stop_px"), "avg": o.get("avg"), "trig": o.get("trig"), "tif": o.get("tif"),
            "reduce_only": o.get("reduce_only"), "state": o.get("state"), "cancel": o.get("cancel"),
            "created": o.get("at"), "updated": o.get("upd"), "fee": o.get("fee"),
            "source": "Delta" if w["kind"] == "settlement" else core.source_text(o.get("src"), o.get("ip"), o.get("osrc")),
            "delta_pnl": o.get("pnl"), "delta_net_pnl": o.get("net_pnl"),
            "slippage_bps": slip, "slippage_ref": ref_what, "latency_s": lat,
            "fills": [{"id": f["_id"], "at": f["at"], "size": f["size"], "price": f["price"], "fee": f.get("fee"),
                       "role": f.get("role"), "pos_after": f.get("pos_after")} for f in fills]}


ORDERS_SCAN = 20000             # copied orders one page of the history may read past


@router.get("/orders")
@_guard
async def tracker_orders(scope: str = "open", from_: str | None = Query(None, alias="from"), to: str | None = None,
                         product: str | None = None, desk: str | None = None, strategy: str | None = None,
                         q: str | None = None, limit: int = 300, before: float | None = None,
                         _user: dict = Depends(get_current_user)):
    """Orders: resting now (open), Delta's order history (history), or the app's requests that failed (failed)."""
    from app.services.delta_tracker import live, options, pnl
    from app.services.delta_tracker.core import now
    limit = max(1, min(int(limit), 2000))
    if scope == "open":
        snap = await live.snapshot()
        rows = list(snap.get("orders") or [])
        if product:
            rows = [o for o in rows if o.get("product") == product]
        if desk:
            rows = [o for o in rows if o.get("desk") == desk]
        if strategy:
            rows = [o for o in rows if o.get("strategy") == strategy]
        return {"scope": scope, "at": snap["at"], "orders": rows, "n": len(rows), "fresh": snap["fresh"]["orders"]}
    ds = await pnl.dataset()
    from_day, to_day, f_ts, t_ts = _days(from_, to, 7)
    per = ds["join"]["per"]
    if scope == "failed":
        out = []
        for (dk, tid), x in per.items():
            t = x["t"]
            st = t.get("status")
            at = float(t.get("updated_at") or t.get("created_at") or 0)
            if t.get("deleted") or st not in ("error", "skipped") or not (f_ts <= at < t_ts):
                continue
            reason = str(t.get("reason") or "")
            if st == "skipped" and not any(w in reason for w in ("did not fill", "refused", "rejected", "failed", "error")):
                continue
            out.append({"desk": dk, "trade_id": tid, "strategy": t.get("acct"), "product": t.get("product"),
                        "side": t.get("side"), "contracts": t.get("contracts"), "status": st, "reason": reason[:400],
                        "at": at, "entry_order": t.get("entry_order"), "plan": t.get("plan")})
        out.sort(key=lambda r: -r["at"])
        return {"scope": scope, "from": from_day, "to": to_day, "orders": out[:limit], "n": len(out)}
    database = ds["database"]
    hi = min(t_ts, before) if before else t_ts
    # read until the page is full or the range ends (at most ORDERS_SCAN): most of a desk's old orders may be a deleted
    # strategy's (25 Dec 2026), or filtered out, and a page of none would leave no way to the older ones
    rows, seen, last_at = [], 0, None
    async for o in database.dtk_orders.find({"at": {"$gte": f_ts, "$lt": hi}}).sort("at", -1).limit(ORDERS_SCAN):
        seen, last_at = seen + 1, o["at"]
        w = options.sender(o)
        if w.get("deleted"):
            continue
        x = per.get((w.get("desk"), w.get("trade_id"))) if w["kind"] == "app" else None
        if product and o.get("product") != product:
            continue
        if desk and w.get("desk") != desk:
            continue
        if strategy and ((x or {}).get("t") or {}).get("acct") != strategy:
            continue
        rows.append((o, w, x))
        if len(rows) >= limit:
            break
    ids = [o["_id"] for o, _w, _x in rows]
    fills: dict[str, list] = {}
    if ids:
        async for f in database.dtk_fills.find({"order_id": {"$in": ids}}).sort("at", 1):
            fills.setdefault(f["order_id"], []).append(f)
    out = [_order_row(o, w, x, fills.get(o["_id"], [])) for o, w, x in rows]
    if q:
        ql = q.lower()
        out = [r for r in out if ql in json.dumps(r, default=str).lower()]
    return {"scope": "history", "from": from_day, "to": to_day, "orders": out, "n": len(out),
            "more": seen >= ORDERS_SCAN or len(rows) >= limit,
            "next_before": last_at, "at": now(),
            "note": "Delta's order history holds closed and cancelled orders; an order Delta refused at placement is "
                    "not there (see Failed: the app's own record of the refusal)."}


@router.get("/fills")
@_guard
async def tracker_fills(from_: str | None = Query(None, alias="from"), to: str | None = None, product: str | None = None,
                        kind: str | None = None, desk: str | None = None, strategy: str | None = None,
                        q: str | None = None, limit: int = 500, before: float | None = None,
                        _user: dict = Depends(get_current_user)):
    """Every fill on Delta in the range, attributed: this app's trade and role, its safety stop, a page fix, or an
    order sent outside this app."""
    from app.services.delta_tracker import core, pnl
    ds = await pnl.dataset()
    from_day, to_day, f_ts, t_ts = _days(from_, to, 7)
    hi = min(t_ts, before) if before else t_ts
    per = ds["join"]["per"]
    out = []
    for f, k in zip(reversed(ds["join"]["fills"]), reversed(ds["join"]["kinds"])):
        if f["at"] >= hi:
            continue
        if f["at"] < f_ts:
            break
        if k.get("deleted") or product and f["product"] != product:
            continue
        if kind and k["kind"] != kind:
            continue
        x = per.get((k.get("desk"), k.get("trade_id"))) if k["kind"] == "app" else None
        t = (x or {}).get("t") or {}
        if desk and k.get("desk") != desk:
            continue
        if strategy and t.get("acct") != strategy:
            continue
        row = {"id": f["_id"], "at": f["at"], "product": f["product"], "side": f["side"], "size": f["size"],
               "price": f["price"], "fee": f.get("fee"), "fee_ex_gst": f.get("fee_ex_gst"), "liquidity": f.get("role"),
               "order_id": f.get("order_id"), "cid": f.get("cid"), "kind": k["kind"],
               "kind_text": pnl.KIND_WORDS.get(k["kind"], "This app's trade" if k["kind"] == "app" else k["kind"]),
               "role": k.get("role"), "role_text": core.ROLE_WORDS.get(k.get("role") or ""), "desk": k.get("desk"),
               "trade_id": k.get("trade_id"), "strategy": t.get("acct"),
               "source": "Delta" if k["kind"] == "settlement" else
               core.source_text(f.get("o_src") or f.get("src"), f.get("o_ip"), f.get("o_osrc")),
               "otype": f.get("o_type") or f.get("otype"), "pos_after": f.get("pos_after"), "liq_after": f.get("liq_after"),
               "partial": (f.get("ounfilled") or 0) > 0 if f.get("ounfilled") is not None else None}
        if q and q.lower() not in json.dumps(row, default=str).lower():
            continue
        out.append(row)
        if len(out) >= max(1, min(int(limit), 3000)):
            break
    return {"from": from_day, "to": to_day, "fills": out, "n": len(out), "next_before": out[-1]["at"] if out else None,
            "copied_to": ds["fills"][-1]["at"] if ds["fills"] else None, "earliest": ds["fills"][0]["at"] if ds["fills"] else None}


# ── trades, analytics, strategies ────────────────────────────────────────────────────────────────────────────────


@router.get("/trades")
@_guard
async def tracker_trades(from_: str | None = Query(None, alias="from"), to: str | None = None, kind: str = "all",
                         desk: str | None = None, strategy: str | None = None, product: str | None = None,
                         basis: str | None = None, status: str | None = None, q: str | None = None,
                         limit: int = 1000, _user: dict = Depends(get_current_user)):
    """The trade history: this app's real trades (exchange-confirmed where Delta's fills allow) and the orders no
    strategy owns (outside this app, the safety stop, page fixes), each kept apart."""
    from app.services.delta_tracker import pnl
    from app.services.delta_tracker.core import dz, fl
    ds = await pnl.dataset()
    from_day, to_day, f_ts, t_ts = _days(from_, to, 30)
    rows = []
    if kind in ("all", "app"):
        for r in ds["rows"]:
            a, b = r.get("entry_at") or 0, r.get("exit_at")
            if not ((f_ts <= a < t_ts) or (b and f_ts <= b < t_ts) or (r["status"] != "closed" and a < t_ts)):
                continue
            if desk and r["desk"] != desk or strategy and r["strategy"] != strategy or product and r["product"] != product:
                continue
            if basis and not r["basis"].startswith(basis):
                continue
            if status and r["status"] != status:
                continue
            rows.append(r)
    other = []
    if kind in ("all", "outside", "other"):
        if "outside_rows" not in ds:
            ds["outside_rows"] = pnl.outside_rows(ds["join"])
        for o in ds["outside_rows"]:
            if not (f_ts <= o["entry_at"] < t_ts) or product and o["product"] != product:
                continue
            if desk or strategy:
                continue                                 # orders no strategy owns are never put under one
            other.append(o)
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in json.dumps(r, default=str).lower()]
        other = [o for o in other if ql in json.dumps(o, default=str).lower()]
    closed = [r for r in rows if r["status"] == "closed"]
    conf = [r for r in closed if r["basis"] == "confirmed"]
    est = [r for r in closed if r["basis"] != "confirmed"]
    tot = {"closed": len(closed), "open": sum(1 for r in rows if r["status"] != "closed"),
           "confirmed": len(conf), "estimated": len(est),
           "net_confirmed": fl(sum((dz(r["net"]) for r in conf if r.get("net") is not None), Decimal(0)), 6),
           "net_estimated": fl(sum((dz(r["net"]) for r in est if r.get("net") is not None), Decimal(0)), 6),
           "app_net": fl(sum((dz(r["app_net"]) for r in closed if r.get("app_net") is not None), Decimal(0)), 6),
           "fees": fl(sum((dz(r["fees"]) for r in closed), Decimal(0)), 6),
           "funding_est": fl(sum((dz(r["funding_est"]) for r in closed if r.get("funding_est") is not None), Decimal(0)), 6),
           "other_orders": len(other), "other_fees": fl(sum((dz(o["fees"]) for o in other), Decimal(0)), 6)}
    rows.sort(key=lambda r: -(r.get("exit_at") or r.get("entry_at") or 0))
    return {"from": from_day, "to": to_day, "trades": rows[: max(1, min(int(limit), 5000))], "n": len(rows),
            "other": other[:1000], "totals": tot, "method": pnl.METHOD, "at": ds["at"],
            "earliest_fill": ds["fills"][0]["at"] if ds["fills"] else None}


@router.get("/analytics")
@_guard
async def tracker_analytics(from_: str | None = Query(None, alias="from"), to: str | None = None,
                            _user: dict = Depends(get_current_user)):
    from app.services.delta_tracker import pnl
    ds = await pnl.dataset()
    from_day, to_day, _a, _b = _days(from_, to, 30)
    return await asyncio.to_thread(pnl.analytics, ds, from_day, to_day)


@router.get("/strategies")
@_guard
async def tracker_strategies(from_: str | None = Query(None, alias="from"), to: str | None = None,
                             _user: dict = Depends(get_current_user)):
    """The real-money strategy leaderboard (one row per strategy per desk), and how the strategies' total differs from
    the account's."""
    from app.services.delta_tracker import pnl
    from app.services.delta_tracker.core import dz, fl, usd_text
    ds = await pnl.dataset()
    from_day, to_day, _a, _b = _days(from_, to, 30) if (from_ or to) else (None, None, None, None)
    rows = await asyncio.to_thread(pnl.strategies, ds, from_day, to_day)
    days = [r for r in ds["days"] if (from_day is None or r["day"] >= from_day) and (to_day is None or r["day"] <= to_day)]
    acct_realised_net = sum((r["realised_net"] for r in days), Decimal(0))
    strat_net = sum((dz(r["net"]) for r in rows), Decimal(0))
    gone = [r for r in ds.get("gone") or [] if r["day_closed"] and (from_day is None or r["day_closed"] >= from_day)
            and (to_day is None or r["day_closed"] <= to_day)]
    gone_net = sum((dz(r["net"]) for r in gone if r["net"] is not None), Decimal(0))
    return {"from": from_day, "to": to_day, "strategies": rows, "at": ds["at"], "method": pnl.METHOD,
            "account_vs_strategies": {
                "account_realised_net": fl(acct_realised_net, 6), "strategies_net": fl(strat_net, 6),
                "strategies_funding_est": fl(sum((dz(r["funding_est"]) for r in rows), Decimal(0)), 6),
                "difference": fl(acct_realised_net - strat_net, 6),
                "deleted_trades": len(gone), "deleted_net": fl(gone_net, 6),
                "explained_by": "orders no strategy owns (outside this app, the safety stop, page fixes), funding "
                                "charged on the netted position, "
                                + (f"the {len(gone)} closed trade{'' if len(gone) == 1 else 's'} of strategies deleted "
                                   f"from a desk ({usd_text(gone_net)} net), " if gone else "")
                                + "and trades closed in another period than they opened"}}


@router.get("/strategy")
@_guard
async def tracker_strategy(desk: str, acct: str, mkt: str, from_: str | None = Query(None, alias="from"),
                           to: str | None = None, _user: dict = Depends(get_current_user)):
    """One strategy on one desk: its leaderboard row, every trade, its cumulative P&L by day and its switch log."""
    from app.services.delta_tracker import options, pnl
    from app.services.delta_tracker.core import dz, fl
    ds = await pnl.dataset()
    from_day, to_day, _a, _b = _days(from_, to, 30) if (from_ or to) else (None, None, None, None)
    rows = await asyncio.to_thread(pnl.strategies, ds, from_day, to_day)
    if desk in options.desks():                              # the position rows name the contract, the strategy its market
        mkt = options.desks()[desk].mkt
    row = next((r for r in rows if r["desk"] == desk and r["strategy"] == acct and r["mkt"] == mkt), None)
    if row is None:
        return _json({"error": "no such strategy on this desk"}, 404)
    trades = [t for t in ds["rows"] if t["desk"] == desk and t["strategy"] == acct and t["mkt"] == mkt]
    trades.sort(key=lambda t: t.get("exit_at") or t.get("entry_at") or 0)
    cum, curve = Decimal(0), []
    by_day: dict[str, Decimal] = {}
    for t in trades:
        if t["status"] == "closed" and t.get("net") is not None and t["day_closed"] and \
                (from_day is None or t["day_closed"] >= from_day) and (to_day is None or t["day_closed"] <= to_day):
            by_day[t["day_closed"]] = by_day.get(t["day_closed"], Decimal(0)) + dz(t["net"])
    for d in sorted(by_day):
        cum += by_day[d]
        curve.append({"day": d, "net": fl(by_day[d], 6), "cum": fl(cum, 6)})
    st = (ds.get("states") or {}).get(desk) or {}
    log = [p for p in (st.get("pick_log") or []) if p.get("key") == f"{acct}|{mkt}"]
    return {"row": row, "trades": list(reversed(trades)), "curve": curve, "switch_log": log, "at": ds["at"]}


# ── timeline, trace, reconciliation ──────────────────────────────────────────────────────────────────────────────


@router.get("/timeline")
@_guard
async def tracker_timeline(from_: str | None = Query(None, alias="from"), to: str | None = None,
                           groups: str | None = None, product: str | None = None, desk: str | None = None,
                           strategy: str | None = None, q: str | None = None, severity: str | None = None,
                           limit: int = 300, before: float | None = None, _user: dict = Depends(get_current_user)):
    from app.services.delta_tracker import activity
    from_day, to_day, f_ts, t_ts = _days(from_, to, 1)
    out = await activity.timeline(f_ts, t_ts, groups=set(groups.split(",")) if groups else None, product=product,
                                  desk=desk, strategy=strategy, q=q, severity=severity, limit=int(limit), before=before)
    return {**out, "from_day": from_day, "to_day": to_day}


@router.get("/trace")
@_guard
async def tracker_trace(desk: str, id: str, extremes: bool = True, _user: dict = Depends(get_current_user)):
    from app.services.delta_tracker import activity
    out = await activity.trace(desk, id, with_extremes=extremes)
    if out is None:
        return _json({"error": "no real-money trade with that desk and id"}, 404)
    return out


@router.get("/recon")
@_guard
async def tracker_recon(_user: dict = Depends(get_current_user)):
    """App vs Delta: each product now, every mismatch in the available history with its cause and evidence, and the
    issues found on each trade."""
    from app.services.delta_tracker import recon
    return await recon.report()


# ── the wallet, health, alerts, coverage ─────────────────────────────────────────────────────────────────────────


@router.get("/ledger")
@_guard
async def tracker_ledger(from_: str | None = Query(None, alias="from"), to: str | None = None, kind: str | None = None,
                         type: str | None = None, product: str | None = None, limit: int = 300,
                         before: float | None = None, _user: dict = Depends(get_current_user)):
    """The wallet ledger with its reconciliation: opening and closing balance, credits and debits, the balance chain,
    the ledger against Delta's wallet now and against the fills' fees. Deposits and withdrawals are never P&L."""
    from app.services.delta_tracker import live, pnl
    from app.services.delta_tracker.core import dz, fl, now
    ds = await pnl.dataset()
    from_day, to_day, f_ts, t_ts = _days(from_, to, 30)
    summary = await asyncio.to_thread(pnl.ledger_summary, ds["txs"], f_ts, t_ts)
    database = ds["database"]
    hi = min(t_ts, before) if before else t_ts
    qy: dict = {"at": {"$gte": f_ts, "$lt": hi}}
    if type:
        qy["type"] = type
    elif kind:
        qy["type"] = {"$in": [t for t, k in pnl.TX_KIND.items() if k == kind]}
    if product:
        qy["product"] = product
    lim = max(1, min(int(limit), 2000))
    rows = [pnl.tx_out(t) async for t in database.dtk_tx.find(qy).sort("at", -1).limit(lim)]
    fills_fee = sum((dz(f["fee"]) for f in ds["fills"] if f_ts <= f["at"] < t_ts), Decimal(0))
    fees_tx = -sum((dz(t["amount"]) for t in ds["txs"] if t["type"] == "commission" and f_ts <= t["at"] < t_ts), Decimal(0))
    snap = await live.snapshot()
    wal = snap["account"]
    is_now = t_ts > now()
    recon_rows = [
        {"check": "Opening balance + transactions = closing balance", "ok": summary["checks"]["matches_closing"],
         "detail": f"{summary['opening']} + {summary['net']} = {summary['checks']['opening_plus_net']} "
                   f"(closing {summary['closing']})"},
        {"check": "Each balance = the previous + its amount", "ok": summary["checks"]["chain_breaks_n"] == 0,
         "detail": f"{summary['checks']['chain_breaks_n']} break(s)"},
        {"check": "Trading P&L + excluded flows = all transactions", "ok": summary["checks"]["equals_net"],
         "detail": f"{summary['trading_pnl']} + {summary['excluded_from_pnl']} = {summary['net']}"},
        {"check": "Fees in the ledger = fees on Delta's fills", "ok": abs(fills_fee - fees_tx) < Decimal("0.000001"),
         "detail": f"ledger ${fl(fees_tx, 8)}, fills ${fl(fills_fee, 8)} (difference ${fl(fees_tx - fills_fee, 8)}; "
                   "a fill or fee in the last seconds may not be copied yet)"},
    ]
    if is_now and wal.get("ok"):
        diff = (dz(wal["balance"]) - dz(summary["closing"])) if summary["closing"] is not None else None
        recon_rows.append({"check": "Ledger's closing balance = Delta's wallet now",
                           "ok": diff is not None and abs(diff) < Decimal("0.000001"),
                           "detail": f"wallet ${wal['balance']}, ledger ${summary['closing']}"
                                     + (f" (difference ${fl(diff, 8)}: transactions not copied yet)" if diff else "")})
    return {"from": from_day, "to": to_day, "summary": summary, "rows": rows, "n": len(rows),
            "more": len(rows) >= lim, "next_before": rows[-1]["at"] if rows else None, "reconciliation": recon_rows,
            "kinds": pnl.TX_WORDS, "earliest": summary["first_tx_at"], "at": ds["at"]}


@router.get("/health")
@_guard
async def tracker_health(_user: dict = Depends(get_current_user)):
    from app.services.delta_tracker import runner, sync
    database = await _db()
    out = dict(await _health_cached(database))
    out["coverage"] = await sync.coverage(database)
    out["runner"] = runner.STATUS
    return out


@router.get("/alerts")
@_guard
async def tracker_alerts(status: str | None = None, severity: str | None = None, product: str | None = None,
                         strategy: str | None = None, from_: str | None = Query(None, alias="from"),
                         to: str | None = None, limit: int = 300, _user: dict = Depends(get_current_user)):
    from app.services.delta_tracker import health
    database = await _db()
    f_ts = t_ts = None
    if from_ or to:
        _f, _t, f_ts, t_ts = _days(from_, to, 30)
    return await health.alerts(database, status=status, severity=severity, product=product, strategy=strategy,
                               from_ts=f_ts, to_ts=t_ts, limit=max(1, min(int(limit), 2000)))


@router.get("/coverage")
@_guard
async def tracker_coverage(_user: dict = Depends(get_current_user)):
    """How far back each copied history reaches (the earliest date Delta serves), and the background pass."""
    from app.services.delta_tracker import runner, sync
    database = await _db()
    return {"streams": await sync.coverage(database), "runner": runner.STATUS}
