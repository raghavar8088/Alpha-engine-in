"""The eight paper accounts and their positions - one ledger, derived balances, idempotent writes.

POSITIONS ARE THE LEDGER. An account's cash, equity, deployed capital and P&L are computed from
its positions (and its capital events) whenever they are read; no balance is stored that could
drift from the trades or count one twice.

Idempotency. A position's `_id` is a hash of its ENTRY IDENTITY - strategy, symbol, news event,
session and setup - and `entry_key` carries a unique index, so the same setup can never open
twice, whichever worker or retry tries. A close is a compare-and-set on status OPEN (or
EXIT_FAILED): a second close of the same position changes nothing.

Statuses: OPEN -> CLOSED, or OPEN -> EXIT_FAILED (no executable exit price by 15:10; it then
blocks the account's entries until it is reconciled - see engine.reconcile_failed).
"""
from __future__ import annotations

import hashlib
import logging
import math
import time
from datetime import datetime, timezone

from app.services.news_intraday import config, execution, store
from app.services.news_intraday.risk import AccountState

logger = logging.getLogger("news_intraday.ledger")

LIVE = ("OPEN", "EXIT_FAILED")
_prior: dict = {"day": None, "by_sid": {}}
_summary_cache: dict = {"at": 0.0, "data": None}


def entry_key(strategy_id: str, symbol: str, group_id: str, session: str, setup_id: str) -> str:
    return f"{strategy_id}|{symbol}|{group_id}|{session}|{setup_id}"


def position_id(key: str) -> str:
    return "NIP-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def today_ist(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(config.IST).date().isoformat()


async def ensure_accounts() -> int:
    """Create the eight Rs 10 lakh accounts once. Never resets one that exists."""
    c = store.coll(store.ACCOUNTS)
    n = 0
    now = datetime.now(timezone.utc)
    for s in config.STRATEGIES:
        r = await c.update_one({"_id": s["id"]}, {"$setOnInsert": {
            "_id": s["id"], "strategy_id": s["id"], "name": s["name"], "initial_capital": config.INITIAL_CAPITAL,
            "capital_events": [{"at": now, "kind": "initial", "amount": config.INITIAL_CAPITAL}],
            "created_at": now, "halts": {}, "paper_only": True}}, upsert=True)
        if getattr(r, "upserted_id", None) is not None:
            n += 1
    return n


async def accounts() -> dict[str, dict]:
    c = store.coll(store.ACCOUNTS)
    return {d["_id"]: d async for d in c.find({})}


def _capital(acc: dict | None) -> float:
    if not acc:
        return config.INITIAL_CAPITAL
    ev = acc.get("capital_events") or []
    return float(sum(float(e.get("amount") or 0) for e in ev)) if ev else float(acc.get("initial_capital") or
                                                                                  config.INITIAL_CAPITAL)


async def _prior_realized(today: str) -> dict[str, tuple[float, int]]:
    """Realized P&L closed before today, per strategy - computed once a day."""
    if _prior["day"] == today:
        return _prior["by_sid"]
    c = store.coll(store.POSITIONS)
    out: dict[str, tuple[float, int]] = {}
    async for g in c.aggregate([{"$match": {"status": "CLOSED", "closed_on": {"$lt": today}}},
                                {"$group": {"_id": "$strategy_id", "r": {"$sum": "$realized_pnl"}, "n": {"$sum": 1}}}]):
        out[str(g["_id"])] = (float(g.get("r") or 0.0), int(g.get("n") or 0))
    _prior.update(day=today, by_sid=out)
    return out


def invalidate() -> None:
    _prior["day"] = None
    _summary_cache["at"] = 0.0


async def states(now: datetime, cfgs: dict[str, dict] | None = None) -> dict[str, AccountState]:
    """Every account's state now, derived from the ledger."""
    today = today_ist(now)
    accs = await accounts()
    prior = await _prior_realized(today)
    c = store.coll(store.POSITIONS)
    out: dict[str, AccountState] = {}
    for s in config.STRATEGIES:
        sid = s["id"]
        acc = accs.get(sid)
        initial = _capital(acc)
        pr, _ = prior.get(sid, (0.0, 0))
        st = AccountState(strategy_id=sid, initial=initial, realized=pr, opening_equity=initial + pr)
        st.halted_today = bool(((acc or {}).get("halts") or {}).get(today))
        st.halt_reason = ((acc or {}).get("halts") or {}).get(today)
        out[sid] = st
    proj = {"strategy_id": 1, "status": 1, "realized_pnl": 1, "unrealized_pnl": 1, "capital_deployed": 1,
            "symbol": 1, "qty": 1, "entry_price": 1, "stoploss": 1, "side": 1, "closed_at": 1, "group_id": 1,
            "opened_on": 1, "closed_on": 1}
    today_closed: dict[str, list[dict]] = {}
    async for p in c.find({"$or": [{"status": {"$in": list(LIVE)}}, {"opened_on": today},
                                   {"closed_on": today}]}, proj):
        st = out.get(p.get("strategy_id"))
        if st is None:
            continue
        if p.get("opened_on") == today:
            st.trades_today += 1
            gid = p.get("group_id")
            if gid:
                st.entries_by_event[gid] = st.entries_by_event.get(gid, 0) + 1
        if p.get("status") in LIVE:
            u = float(p.get("unrealized_pnl") or 0.0)
            st.unrealized += u
            if p.get("opened_on") == today:
                st.day_unrealized += u
            st.deployed += float(p.get("capital_deployed") or 0.0)
            st.open_count += 1
            st.open_symbols.add(p.get("symbol"))
            e, s_, q = p.get("entry_price"), p.get("stoploss"), p.get("qty") or 0
            if e and s_:
                loss_side = (s_ < e) if p.get("side") == "BUY" else (s_ > e)
                st.open_risk += abs(e - s_) * q if loss_side else 0.0
            if p.get("status") == "EXIT_FAILED":
                st.failed_exits += 1
        elif p.get("status") == "CLOSED" and p.get("closed_on") == today:
            r = float(p.get("realized_pnl") or 0.0)
            st.realized += r
            st.day_realized += r
            today_closed.setdefault(st.strategy_id, []).append(p)
    for sid, rows in today_closed.items():
        st = out[sid]
        rows.sort(key=lambda r: r.get("closed_at") or datetime.min.replace(tzinfo=timezone.utc))
        streak, last_loss = 0, None
        for r in rows:
            if float(r.get("realized_pnl") or 0.0) < 0:
                streak += 1
                last_loss = r.get("closed_at")
            else:
                streak, last_loss = 0, None
        st.loss_streak = streak
        if isinstance(last_loss, datetime) and last_loss.tzinfo is None:
            last_loss = last_loss.replace(tzinfo=timezone.utc)
        st.last_loss_at = last_loss
    return out


async def open_count() -> int:
    """Main Control's probe: positions this module still has to manage (OPEN or EXIT_FAILED)."""
    if not store.available():
        return 0
    return int(await store.coll(store.POSITIONS).count_documents({"status": {"$in": list(LIVE)}}))


async def live_positions(strategy_id: str | None = None) -> list[dict]:
    q: dict = {"status": {"$in": list(LIVE)}}
    if strategy_id:
        q["strategy_id"] = strategy_id
    return [p async for p in store.coll(store.POSITIONS).find(q).sort("opened_at", 1)]


async def insert_position(doc: dict) -> bool:
    """False when this entry identity already exists (a duplicate, by design never an error)."""
    try:
        await store.coll(store.POSITIONS).insert_one(doc)
        invalidate()
        return True
    except Exception as exc:  # noqa: BLE001
        if "duplicate" in str(exc).lower() or "E11000" in str(exc) or type(exc).__name__ == "DuplicateKeyError":
            return False
        raise


async def record_fill(position_id: str, leg: str, info: dict) -> None:
    try:
        await store.coll(store.TRADES).insert_one({"_id": f"{position_id}:{leg}", "position_id": position_id,
                                                   "leg": leg, **info})
    except Exception as exc:  # noqa: BLE001 - the same leg twice is the same fill
        if "duplicate" not in str(exc).lower() and "E11000" not in str(exc) and type(exc).__name__ != "DuplicateKeyError":
            raise


async def mark(p: dict, ltp: float, at: datetime) -> float:
    """Mark an open position at `ltp`: unrealized P&L net of the charges to close it now."""
    fees = execution.fee_total(p["entry_price"], ltp, p["qty"], p["side"])
    u = round(execution.gross(p, ltp) - fees, 2)
    sign = 1 if p["side"] == "BUY" else -1
    fav = sign * (ltp - p["entry_price"])
    upd = {"ltp": ltp, "ltp_at": at, "unrealized_pnl": u}
    mfe, mae = p.get("mfe_ps"), p.get("mae_ps")
    if mfe is None or fav > mfe:
        upd["mfe_ps"] = round(fav, 4)
    if mae is None or fav < mae:
        upd["mae_ps"] = round(fav, 4)
    await store.coll(store.POSITIONS).update_one({"_id": p["_id"], "status": {"$in": list(LIVE)}}, {"$set": upd})
    p.update(upd)
    return u


async def close(p: dict, exit_price: float, reason: str, at: datetime, fill: dict,
                closed_on: str | None = None) -> dict | None:
    """Book the exit. Compare-and-set on the live status: a second close does nothing."""
    qty = int(p["qty"])
    fees, breakdown = execution.fee_model(p["entry_price"], exit_price, qty, p["side"])
    g = round(execution.gross(p, exit_price), 2)
    net = round(g - fees, 2)
    held_min = None
    if isinstance(p.get("opened_at"), datetime):
        oa = p["opened_at"] if p["opened_at"].tzinfo else p["opened_at"].replace(tzinfo=timezone.utc)
        held_min = round((at - oa).total_seconds() / 60.0, 1)
    upd = {"status": "CLOSED", "exit_price": round(exit_price, 4), "exit_reason": reason, "closed_at": at,
           "closed_on": closed_on or today_ist(at), "gross_pnl": g, "charges": fees, "charges_breakdown": breakdown,
           "realized_pnl": net, "unrealized_pnl": 0.0,
           "return_pct": round(net / p["capital_deployed"] * 100, 4) if p.get("capital_deployed") else None,
           "r_multiple": execution.r_multiple(p, exit_price), "holding_min": held_min,
           "exit_fill": fill, "ltp": exit_price}
    res = await store.coll(store.POSITIONS).find_one_and_update(
        {"_id": p["_id"], "status": {"$in": list(LIVE)}}, {"$set": upd})
    if res is None:
        return None
    await record_fill(p["_id"], "exit", {"strategy_id": p["strategy_id"], "symbol": p["symbol"],
                                         "side": "SELL" if p["side"] == "BUY" else "BUY", "qty": qty,
                                         "price": round(exit_price, 4), "reason": reason, "at": at, **{
                                             k: fill.get(k) for k in ("method", "ref_price", "effective_bp",
                                                                      "levels", "quote_source")}})
    invalidate()
    p.update(upd)
    return p


async def mark_exit_failed(p: dict, at: datetime, why: str) -> None:
    await store.coll(store.POSITIONS).update_one(
        {"_id": p["_id"], "status": "OPEN"},
        {"$set": {"status": "EXIT_FAILED", "exit_failed_at": at, "exit_failed_reason": why},
         "$push": {"alerts": {"at": at, "text": f"square-off failed: {why}"}}})
    invalidate()


async def set_halt(strategy_id: str, day: str, reason: str) -> None:
    await store.coll(store.ACCOUNTS).update_one({"_id": strategy_id}, {"$set": {f"halts.{day}": reason}})


# ── reading the record ──────────────────────────────────────────────────────────────

def _tstat(xs: list[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return round(m / math.sqrt(var / n), 3) if var > 0 else None


def _max_drawdown(points: list[float], base: float) -> tuple[float, float]:
    peak, dd, dd_pct = base, 0.0, 0.0
    eq = base
    for x in points:
        eq += x
        peak = max(peak, eq)
        if peak - eq > dd:
            dd = peak - eq
            dd_pct = dd / peak * 100 if peak else 0.0
    return round(dd, 2), round(dd_pct, 3)


async def closed_positions(query: dict | None = None, limit: int = 0, proj: dict | None = None) -> list[dict]:
    q = {"status": "CLOSED", **(query or {})}
    cur = store.coll(store.POSITIONS).find(q, proj).sort("closed_at", -1)
    if limit:
        cur = cur.limit(limit)
    return [d async for d in cur]


async def summary(now: datetime, ttl: float = 15.0) -> dict:
    """Per-strategy record for the leaderboard and the overview. Cached `ttl` seconds."""
    if _summary_cache["data"] is not None and time.monotonic() - _summary_cache["at"] < ttl:
        return _summary_cache["data"]
    from app.services.strategy_rank import MIN_TRADES
    sts = await states(now)
    proj = {"strategy_id": 1, "realized_pnl": 1, "gross_pnl": 1, "charges": 1, "side": 1, "closed_at": 1,
            "closed_on": 1, "news_score": 1, "tech_score": 1, "r_multiple": 1, "holding_min": 1, "symbol": 1,
            "capital_deployed": 1, "exit_reason": 1, "net_rr": 1}
    rows = await closed_positions(proj=proj)
    rows.sort(key=lambda r: r.get("closed_at") or datetime.min.replace(tzinfo=timezone.utc))
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r.get("strategy_id"), []).append(r)
    today = today_ist(now)
    out = []
    for s in config.STRATEGIES:
        sid = s["id"]
        st = sts[sid]
        tr = by.get(sid, [])
        nets = [float(r.get("realized_pnl") or 0) for r in tr]
        wins = [x for x in nets if x > 0]
        losses = [x for x in nets if x <= 0]
        gp, gl = sum(wins), -sum(losses)
        days: dict[str, float] = {}
        for r in tr:
            days[r.get("closed_on") or ""] = days.get(r.get("closed_on") or "", 0.0) + float(r.get("realized_pnl") or 0)
        dd, dd_pct = _max_drawdown(nets, st.initial)
        # current drawdown: from the highest closed-trade equity to equity now (open P&L included)
        peak, run_eq = st.initial, st.initial
        for x in nets:
            run_eq += x
            peak = max(peak, run_eq)
        cur_dd = max(0.0, peak - st.equity)
        deployed_sum = sum(float(r.get("capital_deployed") or 0) for r in tr)
        day_vals = [v for d, v in days.items() if d]
        tdays = len(day_vals)
        n = len(nets)
        warnings = []
        if n < MIN_TRADES:
            warnings.append(f"only {n} closed trades: not enough to judge (needs {MIN_TRADES})")
        if st.halted_today:
            warnings.append(f"daily loss limit reached today: {st.halt_reason}")
        if st.failed_exits:
            warnings.append(f"{st.failed_exits} failed exit(s) awaiting reconciliation")
        out.append({
            "strategy_id": sid, "name": s["name"], "short": s["short"], "sides": list(s["sides"]),
            "version": s["version"], "initial_capital": st.initial, "equity": round(st.equity, 2),
            "available_cash": round(st.available_cash, 2), "deployed": round(st.deployed, 2),
            "realized": round(st.realized, 2), "unrealized": round(st.unrealized, 2),
            "total_pnl": round(st.realized + st.unrealized, 2),
            "return_pct": round((st.realized + st.unrealized) / st.initial * 100, 4) if st.initial else 0.0,
            "today_realized": round(st.day_realized, 2), "today_unrealized": round(st.day_unrealized, 2),
            "today_pnl": round(st.day_pnl, 2), "open_positions": st.open_count, "trades_today": st.trades_today,
            "trades": n, "wins": len(wins), "losses": len(losses),
            "win_rate": round(len(wins) / n, 4) if n else None,
            "gross_pnl": round(sum(float(r.get("gross_pnl") or 0) for r in tr), 2),
            "charges": round(sum(float(r.get("charges") or 0) for r in tr), 2),
            "net_pnl": round(sum(nets), 2), "avg_trade": round(sum(nets) / n, 2) if n else None,
            "avg_win": round(gp / len(wins), 2) if wins else None,
            "avg_loss": round(-gl / len(losses), 2) if losses else None,
            "expectancy": round(sum(nets) / n, 2) if n else None,
            "profit_factor": round(gp / gl, 3) if gl > 0 else None,
            "max_drawdown": dd, "max_drawdown_pct": dd_pct, "t_stat": _tstat(nets),
            "best_trade": round(max(nets), 2) if nets else None, "worst_trade": round(min(nets), 2) if nets else None,
            "long_pnl": round(sum(float(r.get("realized_pnl") or 0) for r in tr if r.get("side") == "BUY"), 2),
            "short_pnl": round(sum(float(r.get("realized_pnl") or 0) for r in tr if r.get("side") == "SELL"), 2),
            "avg_news_score": _avg([r.get("news_score") for r in tr]),
            "avg_tech_score": _avg([r.get("tech_score") for r in tr]),
            "avg_r": _avg([r.get("r_multiple") for r in tr]), "avg_holding_min": _avg([r.get("holding_min") for r in tr]),
            "trading_days": tdays, "daily": sorted(([d, round(v, 2)] for d, v in days.items() if d)),
            "winning_days": sum(1 for v in day_vals if v > 0), "losing_days": sum(1 for v in day_vals if v < 0),
            "winning_days_pct": round(sum(1 for v in day_vals if v > 0) / tdays * 100, 2) if tdays else None,
            "avg_profit_per_day": round(sum(nets) / tdays, 2) if tdays else None,
            "avg_daily_return_pct": round(sum(nets) / st.initial / tdays * 100, 4) if tdays and st.initial else None,
            "return_on_deployed_pct": round(sum(nets) / deployed_sum * 100, 4) if deployed_sum else None,
            "current_drawdown": round(cur_dd, 2), "current_drawdown_pct": round(cur_dd / peak * 100, 3) if peak else 0.0,
            "avg_planned_rr": _avg([r.get("net_rr") for r in tr]),
            "day_today": round(days.get(today, 0.0), 2), "halted_today": st.halted_today,
            "loss_streak": st.loss_streak, "failed_exits": st.failed_exits, "warnings": warnings,
            "sample_ok": n >= MIN_TRADES, "min_trades": MIN_TRADES,
        })
    data = {"strategies": out, "at": now.isoformat()}
    _summary_cache.update(at=time.monotonic(), data=data)
    return data


def _avg(xs) -> float | None:
    v = [float(x) for x in xs if isinstance(x, (int, float))]
    return round(sum(v) / len(v), 3) if v else None


async def write_daily(day: str, now: datetime) -> int:
    """15:45: one daily-performance row and one equity point per strategy. Idempotent (upsert)."""
    sts = await states(now)
    c = store.coll(store.POSITIONS)
    rows: dict[str, list[dict]] = {}
    async for p in c.find({"closed_on": day, "status": "CLOSED"}, {"strategy_id": 1, "realized_pnl": 1,
                                                                   "gross_pnl": 1, "charges": 1, "side": 1}):
        rows.setdefault(p["strategy_id"], []).append(p)
    n = 0
    for s in config.STRATEGIES:
        sid = s["id"]
        st = sts[sid]
        tr = rows.get(sid, [])
        net = sum(float(r.get("realized_pnl") or 0) for r in tr)
        opening = st.opening_equity
        doc = {"_id": f"{sid}:{day}", "strategy_id": sid, "day": day, "trades": len(tr),
               "wins": sum(1 for r in tr if float(r.get("realized_pnl") or 0) > 0),
               "losses": sum(1 for r in tr if float(r.get("realized_pnl") or 0) <= 0),
               "gross": round(sum(float(r.get("gross_pnl") or 0) for r in tr), 2),
               "charges": round(sum(float(r.get("charges") or 0) for r in tr), 2), "net": round(net, 2),
               "long_net": round(sum(float(r.get("realized_pnl") or 0) for r in tr if r.get("side") == "BUY"), 2),
               "short_net": round(sum(float(r.get("realized_pnl") or 0) for r in tr if r.get("side") == "SELL"), 2),
               "opening_equity": round(opening, 2), "closing_equity": round(opening + net, 2),
               "return_pct": round(net / opening * 100, 4) if opening else None, "open_at_report": st.open_count,
               "failed_exits": st.failed_exits, "halted": st.halted_today, "written_at": now}
        await store.coll(store.DAILY).replace_one({"_id": doc["_id"]}, doc, upsert=True)
        await store.coll(store.EQUITY).replace_one({"_id": doc["_id"]}, {
            "_id": doc["_id"], "strategy_id": sid, "day": day, "equity": doc["closing_equity"], "net": doc["net"],
            "written_at": now}, upsert=True)
        n += 1
    return n
