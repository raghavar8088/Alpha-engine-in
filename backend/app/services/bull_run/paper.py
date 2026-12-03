"""Bull-Run paper trading: every fundamentally and technically strong stock gets its own Rs 10 lakh paper position.

RULES (the owner's, 3 Dec 2026)
  Entry     a stock on the All Qualified list at a scan (both the fundamental and the technical scores strong, every
            gate passed) is bought at the next session's opening price: the first live price from 09:16 IST, or, if
            the live prices were not running by 09:30 (a restart, a broker outage), the session's official open, set
            that evening. Rs 10,00,000 worth, whole shares, a market order (0.05% slippage). One position per stock at
            a time; a stock that qualifies again after its position closed opens a new one.
  Stop      10% below the entry price: every share still held is sold (market order, 0.05% slippage).
  Target 1  10% above the entry: half the shares are sold (a limit order, filled at the target price).
  Target 2  20% above the entry: the other half is sold (limit order). Until then that half keeps the -10% stop.
Nothing else closes a position: a stock that stops qualifying keeps its paper trade until the stop or the target.

PRICES  Angel One's last traded price every minute in market hours, for the stocks held or due to be bought. Each
  evening the day's NSE open, high and low (the module's own price store) fill what the minutes missed, the way an
  exchange order would have: a target at its price (or the open, when the day opened beyond it), a stop at its price
  (or the open, when the day opened below it). When the day's range touched the stop and a target and the minutes do
  not show which came first, the stop is taken first. A purchase the live prices could not make is made at the day's
  open the same way.
COSTS   Angel One delivery charges on every leg, from angel_fees' rates: brokerage min(Rs 20, 0.1%) per order, STT
  0.1% on each side, exchange, SEBI and IPFT fees, stamp duty 0.015% on the buy, GST on the service charges, and a
  Rs 20 + GST DP charge on each day shares are sold.
SPLITS AND BONUSES  On an ex-date the quantity and every level are restated to the new share count before the day's
  first price is read, so a bonus never reads as a stop-out.

Paper only: no order is ever sent to a broker. Main Control's "bull_run" switch: OFF stops new purchases and cancels
those not yet filled, while open positions keep their stops and targets until they close (the module drains).
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import date, datetime, timedelta, timezone

from pymongo import UpdateOne

from app.core.db import db

logger = logging.getLogger("bull_run.paper")

IST = timezone(timedelta(hours=5, minutes=30))
SWITCH = "bull_run"
positions = db["bull_run_paper_positions"]
daily = db["bull_run_paper_daily"]
pmeta = db["bull_run_paper_meta"]

CAPITAL = 1_000_000.0
SL_PCT = 10.0
T1_PCT = 10.0
T1_FRACTION = 0.5
T2_PCT = 20.0
SLIP = 0.0005                      # market orders (entry, stop); targets are limit orders
ENTRY_FROM = "09:16"
ENTRY_TO = "09:30"                 # after this the live loop leaves a purchase to the evening (the session's open)
MARKET_TO = "15:30"
TICK_SECONDS = 60
RULES = {"capital": CAPITAL, "sl_pct": SL_PCT, "t1_pct": T1_PCT, "t1_fraction": T1_FRACTION, "t2_pct": T2_PCT,
         "slippage_pct": SLIP * 100,
         "entry": f"the next session's open: first live price {ENTRY_FROM}-{ENTRY_TO} IST, else the official open",
         "prices": "Angel One every minute in market hours; NSE's day high/low/open each evening"}

state = {"tick_at": None, "tick_err": None, "eod_at": None}


# ── pure rules ───────────────────────────────────────────────────────────────────


def first_session(signal_day: str, is_trading_day) -> date:
    """The first trading day after the day a stock qualified (its purchase day)."""
    d = date.fromisoformat(signal_day) + timedelta(days=1)
    for _ in range(15):
        if d.weekday() < 5 and is_trading_day(d):
            return d
        d += timedelta(days=1)
    return d


def live_fill_allowed(signal_day: str, now: datetime, is_trading_day) -> bool:
    """The minute loop buys only at the opening of the purchase day (09:16-09:30 IST); any later, the evening
    settlement fills at that session's official open, so a purchase is always at the open."""
    hm = now.strftime("%H:%M")
    return now.date() == first_session(signal_day, is_trading_day) and ENTRY_FROM <= hm <= ENTRY_TO


def levels(entry_px: float) -> dict:
    return {"sl_px": round(entry_px * (1 - SL_PCT / 100), 2), "t1_px": round(entry_px * (1 + T1_PCT / 100), 2),
            "t2_px": round(entry_px * (1 + T2_PCT / 100), 2)}


def leg_fees(turnover: float, side: str) -> float:
    """Angel One delivery charges on one order (side BUY or SELL), from angel_fees' own rates."""
    from app.services import angel_fees as A
    if turnover <= 0:
        return 0.0
    brokerage = min(A.BROKERAGE_CAP, turnover * A.BROKERAGE_PCT["DELIVERY"])
    stt = turnover * (A.STT_BUY["DELIVERY"] if side == "BUY" else A.STT_SELL["DELIVERY"])
    exch = turnover * A.EXCHANGE_TXN
    sebi = turnover * A.SEBI_TURNOVER
    ipft = turnover * A.NSE_IPFT
    stamp = turnover * A.STAMP_DUTY_BUY["DELIVERY"] if side == "BUY" else 0.0
    gst = A.GST_RATE * (brokerage + exch + sebi + ipft)
    dp = A.DP_CHARGE * (1 + A.GST_RATE) if side == "SELL" else 0.0
    return round(brokerage + stt + exch + sebi + ipft + stamp + gst + dp, 2)


def open_position(pos: dict, px_seen: float, at: str, day: str) -> dict | None:
    """Fill a pending purchase at a seen price (market order). None when not even one share is affordable."""
    px = round(px_seen * (1 + SLIP), 2)
    qty = int(CAPITAL // px)
    if qty < 1:
        return None
    fees = leg_fees(qty * px, "BUY")
    return {**pos, "status": "OPEN", "entry_px": px, "entry_at": at, "entry_day": day, "qty": qty, "qty_open": qty,
            "buy_fees": fees, **levels(px), "t1_done": False, "exits": [], "realized": 0.0, "fees": fees,
            "last_px": px_seen, "last_at": at, "hi_px": px_seen, "lo_px": px_seen}


def _exit(pos: dict, qty: int, px: float, reason: str, at: str, day: str) -> dict:
    qty = min(qty, pos["qty_open"])
    if qty <= 0:
        return pos
    sell = leg_fees(qty * px, "SELL")
    buy_share = pos["buy_fees"] * qty / pos["qty"]
    pnl = round(qty * (px - pos["entry_px"]) - sell - buy_share, 2)
    ex = {"at": at, "day": day, "qty": qty, "px": round(px, 2), "reason": reason, "fees": round(sell, 2), "pnl": pnl}
    out = {**pos, "exits": [*pos["exits"], ex], "qty_open": pos["qty_open"] - qty,
           "realized": round(pos["realized"] + pnl, 2), "fees": round(pos["fees"] + sell, 2)}
    if reason == "Target 1":
        out["t1_done"] = True
    if out["qty_open"] <= 0:
        out.update({"status": "CLOSED", "close_day": day, "close_at": at, "close_reason": reason,
                    "pnl": out["realized"], "unrealized": 0.0,
                    "ret_pct": round(out["realized"] / (pos["entry_px"] * pos["qty"]) * 100, 2)})
    return out


def t1_qty(pos: dict) -> int:
    return max(1, int(pos["qty"] * T1_FRACTION)) if pos["qty"] > 1 else pos["qty"]


def on_price(pos: dict, ltp: float, at: str, day: str, first_of_day: bool) -> dict:
    """One live price for an OPEN position: stop first, then target 1, then target 2. A target is a resting limit
    order, so it fills at its price, or at the price seen when the session opened beyond it."""
    if pos.get("status") != "OPEN" or not ltp or ltp <= 0:
        return pos
    pos = {**pos, "last_px": ltp, "last_at": at, "hi_px": max(pos.get("hi_px") or ltp, ltp),
           "lo_px": min(pos.get("lo_px") or ltp, ltp)}
    if ltp <= pos["sl_px"]:
        return _exit(pos, pos["qty_open"], ltp * (1 - SLIP), "Stop loss", at, day)
    if not pos["t1_done"] and ltp >= pos["t1_px"]:
        pos = _exit(pos, t1_qty(pos), ltp if first_of_day else pos["t1_px"], "Target 1", at, day)
    if pos["status"] == "OPEN" and pos["t1_done"] and ltp >= pos["t2_px"]:
        pos = _exit(pos, pos["qty_open"], ltp if first_of_day else pos["t2_px"], "Target 2", at, day)
    return pos


def on_day_bar(pos: dict, o: float, h: float, l_: float, c: float, day: str) -> dict:
    """The day's NSE bar for what the minute prices missed (see the module docstring)."""
    if pos.get("status") != "OPEN" or not all(x and x > 0 for x in (o, h, l_, c)):
        return pos
    at = f"{day}T15:30:00+05:30"
    sl, t1, t2 = pos["sl_px"], pos["t1_px"], pos["t2_px"]
    if o <= sl:
        return _exit(pos, pos["qty_open"], o * (1 - SLIP), "Stop loss (gap)", f"{day}T09:15:00+05:30", day)
    if not pos["t1_done"] and o >= t1:
        pos = _exit(pos, t1_qty(pos), o, "Target 1", f"{day}T09:15:00+05:30", day)
        if pos["status"] == "OPEN" and o >= t2:
            return _exit(pos, pos["qty_open"], o, "Target 2", f"{day}T09:15:00+05:30", day)
    elif pos["t1_done"] and o >= t2:
        return _exit(pos, pos["qty_open"], o, "Target 2", f"{day}T09:15:00+05:30", day)
    if pos["status"] != "OPEN":
        return pos
    hit_sl = l_ <= sl
    if hit_sl:                                     # with a target also in range, the stop is taken first
        return _exit(pos, pos["qty_open"], sl * (1 - SLIP), "Stop loss", at, day)
    if not pos["t1_done"] and h >= t1:
        pos = _exit(pos, t1_qty(pos), t1, "Target 1", at, day)
    if pos["status"] == "OPEN" and pos["t1_done"] and h >= t2:
        pos = _exit(pos, pos["qty_open"], t2, "Target 2", at, day)
    if pos["status"] == "OPEN":
        pos = {**pos, "last_px": c, "last_at": at, "hi_px": max(pos.get("hi_px") or h, h),
               "lo_px": min(pos.get("lo_px") or l_, l_)}
    return pos


def restate(pos: dict, factor: float, ex: str) -> dict:
    """A split, bonus or consolidation: prices x factor, shares / factor (a 1:1 bonus is factor 0.5)."""
    if not factor or factor <= 0 or abs(factor - 1) < 1e-9:
        return pos
    out = dict(pos)
    for k in ("entry_px", "sl_px", "t1_px", "t2_px", "last_px", "hi_px", "lo_px", "signal_px"):
        if out.get(k):
            out[k] = round(out[k] * factor, 4)
    for k in ("qty", "qty_open"):
        if out.get(k) is not None:
            out[k] = int(round(out[k] / factor))
    out["actions"] = [*(pos.get("actions") or []), {"ex": ex, "factor": factor}]
    return out


def mark(pos: dict) -> dict:
    """Unrealised P&L of what is still held, at the last price, after its share of the buy charges."""
    if pos.get("status") != "OPEN" or not pos.get("last_px"):
        return pos
    held = pos["qty_open"]
    unreal = round(held * (pos["last_px"] - pos["entry_px"]) - pos["buy_fees"] * held / pos["qty"], 2)
    total = round(pos["realized"] + unreal, 2)
    return {**pos, "unrealized": unreal, "pnl": total, "ret_pct": round(total / (pos["entry_px"] * pos["qty"]) * 100, 2)}


# ── the book ─────────────────────────────────────────────────────────────────────


def _now() -> datetime:
    return datetime.now(IST)


async def sync_signals(rows: dict, as_of: str) -> int:
    """A PENDING purchase for every qualified stock that has no pending or open position."""
    from app.services import desk_switches
    if not await desk_switches.is_on(SWITCH):
        return 0
    held = {d["sym"] async for d in positions.find({"status": {"$in": ["PENDING", "OPEN"]}}, {"sym": 1})}
    n = 0
    for sym, r in rows.items():
        if not r.get("qualified") or sym in held:
            continue
        doc = {"_id": f"{sym}-{as_of}", "sym": sym, "name": r.get("name"), "status": "PENDING", "signal_day": as_of,
               "signal_px": r.get("close"), "capital": CAPITAL, "created_at": datetime.now(timezone.utc),
               "signal": {k: r.get(k) for k in ("overall", "fund", "bull", "technical", "stage", "stage_label", "rating")},
               "sector": r.get("sector"), "cap_bucket": r.get("cap_bucket")}
        try:
            await positions.insert_one(doc)
            n += 1
        except Exception:                 # noqa: BLE001 - the same stock and day already has its position
            pass
    return n


async def bootstrap() -> int:
    """At the first start: today's qualified stocks get their pending purchases without waiting for the next scan."""
    if await pmeta.find_one({"_id": "bootstrap"}):
        return 0
    st = await db["bull_run_meta"].find_one({"_id": "status"}, {"as_of": 1, "ok": 1}) or {}
    if not st.get("ok") or not st.get("as_of"):
        return 0
    rows = {d["_id"]: d async for d in db["bull_run_rows"].find({"qualified": True},
                                                                  {"name": 1, "close": 1, "qualified": 1, "overall": 1,
                                                                   "fund": 1, "bull": 1, "technical": 1, "stage": 1,
                                                                   "stage_label": 1, "rating": 1, "sector": 1,
                                                                   "cap_bucket": 1})}
    n = await sync_signals(rows, st["as_of"])
    await pmeta.replace_one({"_id": "bootstrap"}, {"_id": "bootstrap", "at": datetime.now(timezone.utc),
                                                   "as_of": st["as_of"], "created": n}, upsert=True)
    return n


def _actions_for(syms: set[str], since: date) -> dict[str, list[dict]]:
    from app.services.bull_run import store
    acts = store.load_actions(since)
    return {s: sorted((a for a in acts.get(s, []) if a.get("factor")), key=lambda a: a["ex"]) for s in syms}


def _apply_actions(pos: dict, acts: list[dict], upto: date) -> dict:
    """Restate for every split/bonus with an ex-date after the last one applied and on or before `upto`."""
    done = date.fromisoformat(pos["ca_upto"]) if pos.get("ca_upto") else date.fromisoformat(pos["entry_day"])
    for a in acts:
        if done < a["ex"] <= upto:
            pos = restate(pos, a["factor"], a["ex"].isoformat())
    return {**pos, "ca_upto": max(done, upto).isoformat()}


async def _save(pos: dict) -> None:
    await positions.replace_one({"_id": pos["_id"]}, pos, upsert=True)


async def tick() -> dict:
    """One minute of market hours: fill pending purchases, then stops and targets, at Angel's live prices."""
    from app.core.db import instruments_collection
    from app.services import desk_switches
    from app.services.stock_options import batched_ltp
    now = _now()
    today = now.date()
    hm = now.strftime("%H:%M")
    live = [d async for d in positions.find({"status": {"$in": ["PENDING", "OPEN"]}})]
    if not live:
        return {"positions": 0}
    blocked = desk_switches.entries_blocked()
    syms = {p["sym"] for p in live}
    eq = {d["symbol"]: str(d["angel_token"]) async for d in instruments_collection.find(
        {"asset_class": "EQUITY", "symbol": {"$in": sorted(syms)}, "angel_token": {"$ne": None}},
        {"symbol": 1, "angel_token": 1})}
    px = await batched_ltp({"NSE": sorted(set(eq.values()))}) if eq else {}
    ltp = {s: float(px[t]) for s, t in eq.items() if px.get(t)}
    acts = await asyncio.to_thread(_actions_for, syms, today - timedelta(days=400))
    at = now.isoformat(timespec="seconds")
    day = today.isoformat()
    filled = exits = 0
    for p in live:
        sym = p["sym"]
        if p["status"] == "PENDING":
            if blocked:
                p.update({"status": "CANCELLED", "cancel_reason": "the module was switched off before the purchase"})
                await _save(p)
                continue
            from app.services import market_calendar
            if not live_fill_allowed(p["signal_day"], now, market_calendar.is_listed_trading_day) or sym not in ltp:
                continue
            q = open_position(p, ltp[sym], at, day)
            if q is None:
                p.update({"status": "CANCELLED", "cancel_reason": "one share costs more than the Rs 10 lakh allocation"})
                await _save(p)
                continue
            q["ca_upto"] = day
            q["tick_day"] = day
            await _save(mark(q))
            filled += 1
            continue
        if sym not in ltp:
            continue
        p = _apply_actions(p, acts.get(sym, []), today)
        first = p.get("tick_day") != day
        n0 = len(p.get("exits") or [])
        p = on_price(p, ltp[sym], at, day, first)
        p["tick_day"] = day
        exits += len(p.get("exits") or []) - n0
        await _save(mark(p))
    state["tick_at"] = datetime.now(timezone.utc)
    return {"positions": len(live), "priced": len(ltp), "filled": filled, "exits": exits}


async def eod(upto: date) -> dict:
    """Each evening (from the scan, once NSE's day file is stored): the day's open/high/low for what the minutes
    missed, then the day's close as the mark, and one row of the daily record."""
    from app.services.bull_run import store
    m = await pmeta.find_one({"_id": "eod"}) or {}
    last = date.fromisoformat(m["day"]) if m.get("day") else None
    days = [d for d in store.stored_days() if d <= upto and (last is None or d > last)]
    first_pos = await positions.find_one({}, sort=[("signal_day", 1)])
    if not first_pos:
        return {"days": 0}
    start = date.fromisoformat(first_pos["signal_day"])
    days = [d for d in days if d > start]
    done = 0
    for d in days:
        rec = store._read_gz(store._p("days", f"{d.isoformat()}.json.gz")) or {}
        live = [x async for x in positions.find({"status": {"$in": ["PENDING", "OPEN"]}})]
        acts = await asyncio.to_thread(_actions_for, {x["sym"] for x in live}, d - timedelta(days=400))
        iso = d.isoformat()
        for p in live:
            bar = rec.get(p["sym"])
            if not bar or len(bar) < 4 or not all(bar[i] for i in range(4)):
                continue
            o, h, l_, c = (float(bar[i]) for i in range(4))
            if p["status"] == "PENDING":
                if p["signal_day"] >= iso:
                    continue
                q = open_position(p, o, f"{iso}T09:15:00+05:30", iso)
                if q is None:
                    p.update({"status": "CANCELLED", "cancel_reason": "one share costs more than the Rs 10 lakh allocation"})
                    await _save(p)
                    continue
                q["ca_upto"] = iso
                q["entry_note"] = "bought at the day's open (no live price was read)"
                p = q
            else:
                p = _apply_actions(p, acts.get(p["sym"], []), d)
            p = on_day_bar(p, o, h, l_, c, iso)
            if p["status"] == "OPEN":
                p["last_px"], p["last_at"] = c, f"{iso}T15:30:00+05:30"
            await _save(mark(p))
        await _record_day(iso)
        await pmeta.replace_one({"_id": "eod"}, {"_id": "eod", "day": iso, "at": datetime.now(timezone.utc)}, upsert=True)
        done += 1
    state["eod_at"] = datetime.now(timezone.utc)
    return {"days": done}


async def _record_day(iso: str) -> None:
    allp = [x async for x in positions.find({"status": {"$in": ["OPEN", "CLOSED"]}})]
    realized = sum(x.get("realized") or 0 for x in allp)
    unreal = sum((x.get("unrealized") or 0) for x in allp if x["status"] == "OPEN")
    deployed = sum(x["entry_px"] * x["qty"] for x in allp)
    in_use = sum(x["entry_px"] * x["qty_open"] for x in allp if x["status"] == "OPEN")
    await daily.replace_one({"_id": iso}, {"_id": iso, "realized": round(realized, 2), "unrealized": round(unreal, 2),
                                           "pnl": round(realized + unreal, 2), "deployed": round(deployed, 2),
                                           "in_use": round(in_use, 2),
                                           "open": sum(1 for x in allp if x["status"] == "OPEN"),
                                           "closed": sum(1 for x in allp if x["status"] == "CLOSED")}, upsert=True)


async def book() -> dict:
    """Everything the Paper Trading tab shows."""
    allp = [x async for x in positions.find({}).sort([("signal_day", -1), ("sym", 1)])]
    op = [x for x in allp if x["status"] == "OPEN"]
    cl = [x for x in allp if x["status"] == "CLOSED"]
    pend = [x for x in allp if x["status"] == "PENDING"]
    realized = sum(x.get("realized") or 0 for x in op + cl)
    unreal = sum(x.get("unrealized") or 0 for x in op)
    deployed = sum(x["entry_px"] * x["qty"] for x in op + cl)
    wins = [x for x in cl if (x.get("pnl") or 0) > 0]
    days = [d async for d in daily.find({}).sort("_id", 1)]
    stats = {
        "open": len(op), "pending": len(pend), "closed": len(cl), "cancelled": sum(1 for x in allp if x["status"] == "CANCELLED"),
        "in_use": round(sum(x["entry_px"] * x["qty_open"] for x in op), 2), "deployed": round(deployed, 2),
        "realized": round(realized, 2), "unrealized": round(unreal, 2), "pnl": round(realized + unreal, 2),
        "ret_pct": round((realized + unreal) / deployed * 100, 2) if deployed else None,
        "fees": round(sum(x.get("fees") or 0 for x in op + cl), 2),
        "win_pct": round(len(wins) / len(cl) * 100, 1) if cl else None,
        "t1_hits": sum(1 for x in op + cl if x.get("t1_done")),
        "t2_hits": sum(1 for x in cl if x.get("close_reason") == "Target 2"),
        "stops": sum(1 for x in cl if str(x.get("close_reason", "")).startswith("Stop")),
    }
    m = await pmeta.find_one({"_id": "eod"}) or {}
    return {"rules": RULES, "stats": stats, "open": op, "pending": pend, "closed": cl,
            "cancelled": [x for x in allp if x["status"] == "CANCELLED"][:50], "daily": days,
            "tick_at": state["tick_at"], "tick_err": state["tick_err"], "eod_day": m.get("day")}


async def loop() -> None:
    """Every minute in market hours; obeys Main Control (OFF drains: exits only, pending purchases cancelled)."""
    from app.services import desk_switches, market_calendar
    await asyncio.sleep(90)
    try:
        await bootstrap()
    except Exception:                     # noqa: BLE001 - retried on the next start
        logger.exception("bull_run paper: bootstrap failed")
    while True:
        try:
            now = _now()
            d = now.date()
            hm = now.strftime("%H:%M")
            if d.weekday() < 5 and market_calendar.is_listed_trading_day(d) and "09:15" <= hm <= MARKET_TO:
                await desk_switches.gated(SWITCH, tick)
                state["tick_err"] = None
        except Exception as exc:          # noqa: BLE001 - the loop never dies
            state["tick_err"] = f"{type(exc).__name__}: {exc}"
            logger.exception("bull_run paper: tick failed")
        await asyncio.sleep(TICK_SECONDS)
