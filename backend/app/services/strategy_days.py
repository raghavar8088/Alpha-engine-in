"""Each strategy's days and trades, for every leaderboard's Daily performance (6 Dec 2026, the owner's ask: the Premium
Strategies leaderboard's Daily performance boxes, Win days, Loss days, Win/Loss % and View all details on every strategy
leaderboard in the app, with its table filters).

  GET /api/strategy-rank/{board}/days    every strategy's P&L per day, its open trades and its largest position
  GET /api/strategy-rank/{board}/trades  ?id=  one strategy's trades, newest first (View all details)

READ-ONLY. A board is one of the Rank column's (services/strategy_rank_desks.py) - the same collection, the same
closed-trade filter, the same P&L field and the same DAY its Rank counts, so a row's boxes are the sessions its Rank's
"days" counts - plus the Intraday Stocks Tournament (intraday_lab_positions, engine v2), whose Rank is computed inline.
A backtest board (Options Lab sweeps, Strategy Factory, Trending Stocks) has no trade record and is not served.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.db import db
from app.services.strategy_rank_desks import _SAFE, DESKS, PY_TRADES, SELLING_DESKS, TradeSource

# The Tournament's record: the v2 engine's trades that are no longer open (intraday_lab.py's _rank_inputs).
TOURNAMENT = TradeSource("intraday_lab_positions", {"engine": "v2", "status": {"$ne": "OPEN"}})
# Long-Horizon: a basket position is deleted from long_horizon_positions when it closes and its closed trade written to
# long_horizon_trades (long_horizon_engine._close_position), so its Rank board's source (long_horizon_positions, status
# CLOSED) never holds one; the days read the trades themselves.
LONG_HORIZON = TradeSource("long_horizon_trades", {}, pnl="net_pnl", deployed={"$multiply": ["$entry_price", "$qty"]})
BOARDS: dict[str, TradeSource] = {**DESKS, "long-horizon": LONG_HORIZON, "tournament": TOURNAMENT}

MAX_TRADES = 10000         # View all details lists at most this many closed trades (newest first); 4 Strategy
                           # Factory gold books held 3,000-3,400 on 6 Dec 2026, every other strategy under 700


def known(board: str) -> bool:
    return board in BOARDS or board in PY_TRADES


def clean_params(board: str, raw: dict[str, str | None]) -> dict[str, str]:
    """Only the params this board takes, and only plain short strings - they go into a query."""
    allowed = BOARDS[board].params if board in BOARDS else {}
    out = {}
    for name in allowed:
        v = raw.get(name)
        if v is None or v == "":
            continue
        if not _SAFE.match(v):
            raise ValueError(f"bad {name!r}")
        out[name] = v
    return out


def safe_id(sid: str) -> bool:
    return bool(_SAFE.match(sid or ""))


def _f(expr: Any) -> Any:
    return f"${expr}" if isinstance(expr, str) else expr


def _first(*fields: str) -> Any:
    """The first of these fields that is set (nested two-argument $ifNull: works on every Mongo version)."""
    out: Any = None
    for name in reversed(fields):
        out = f"${name}" if out is None else {"$ifNull": [f"${name}", out]}
    return out


def _day(src: TradeSource) -> Any:
    """The day a trade counts on - exactly position_stats' rule: `day` if the board names one, else closed_on, else the
    IST date of its close time."""
    if src.day is not None:
        return _f(src.day)
    return {"$ifNull": ["$closed_on", {"$dateToString": {"format": "%Y-%m-%d", "date": _f(src.ts),
                                                          "timezone": "Asia/Kolkata"}}]}


def _match(src: TradeSource, params: dict[str, str]) -> dict:
    m = dict(src.match)
    for name, value in params.items():
        m[src.params[name]] = value
    return m


def open_match(match: dict) -> dict | None:
    """The same board's OPEN trades, where its rows carry a status; None for a board that stores only closed trades."""
    st = match.get("status")
    if st == "CLOSED" or st == {"$ne": "OPEN"}:
        return {**match, "status": "OPEN"}
    return None


def _store(src: TradeSource):
    return (src.store() if src.store else db)[src.coll]


def epoch(v: Any) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v) / 1000.0 if v > 1e11 else float(v)
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).timestamp()
    return None


def side_of(v: Any, selling: bool = False) -> int:
    """+1 long / bought, -1 short / sold. A selling desk's trade is a sale whatever its legs say."""
    if selling:
        return -1
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return -1 if v < 0 else 1
    s = str(v or "").strip().upper()
    return -1 if s in {"SELL", "SHORT", "S", "BEAR", "BEARISH", "DOWN", "-1"} else 1


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def group_items(items: list[dict]) -> dict[str, dict]:
    """A Python-computed board's closed trades (key, pnl, day, deployed) as each strategy's days."""
    out: dict[str, dict] = {}
    for it in items:
        k, day = it.get("key"), str(it.get("day") or "")[:10]
        if k is None or not day:
            continue
        st = out.setdefault(str(k), {"days": {}, "capital": 0.0})
        p = float(it.get("pnl") or 0.0)
        d = st["days"].setdefault(day, [0.0, 0, 0])
        d[0] += p
        d[1] += 1
        d[2] += 1 if p > 0 else 0
        st["capital"] = max(st["capital"], float(it.get("deployed") or 0.0))
    return out


def _shape(per: dict[str, dict], opens: dict[str, tuple[int, float]]) -> dict[str, dict]:
    res = {}
    for sid in sorted(set(per) | set(opens)):
        st = per.get(sid) or {"days": {}, "capital": 0.0}
        n, u = opens.get(sid, (0, 0.0))
        res[sid] = {
            # [date, net P&L, trades, winning trades], oldest first
            "days": [[d, round(v[0], 2), v[1], v[2]] for d, v in sorted(st["days"].items())],
            "capital": round(st["capital"], 2) if st.get("capital") else None,
            "open": n, "open_pnl": round(u, 2),
        }
    return res


async def board_days(board: str, params: dict[str, str]) -> dict:
    """Every strategy of a board: its net P&L, trades and winners per day (the day its Rank counts), its largest single
    position (`capital`, the return basis when the page has none of its own) and its open trades now."""
    if board in PY_TRADES:
        per = group_items(await PY_TRADES[board].load())
        return {"board": board, "params": params, "has_open": False, "strategies": _shape(per, {})}

    src = BOARDS[board]
    coll = _store(src)
    match = _match(src, params)
    k = _f(src.key)
    p = {"$ifNull": [_f(src.pnl), 0]}
    dep = _f(src.deployed) if src.deployed is not None else {"$literal": None}
    per: dict[str, dict] = {}
    async for g in coll.aggregate([
            {"$match": match},
            {"$project": {"_id": 0, "k": k, "p": p, "day": _day(src), "d": dep}},
            {"$group": {"_id": {"k": "$k", "day": "$day"}, "net": {"$sum": "$p"}, "n": {"$sum": 1},
                        "w": {"$sum": {"$cond": [{"$gt": ["$p", 0]}, 1, 0]}}, "dmax": {"$max": "$d"}}}]):
        sid, day = g["_id"].get("k"), g["_id"].get("day")
        if sid is None or not day:
            continue
        st = per.setdefault(str(sid), {"days": {}, "capital": 0.0})
        st["days"][str(day)[:10]] = [float(g["net"] or 0.0), int(g["n"]), int(g["w"])]
        st["capital"] = max(st["capital"], _num(g.get("dmax")) or 0.0)

    opens: dict[str, tuple[int, float]] = {}
    om = open_match(match)
    if om is not None:
        async for g in coll.aggregate([
                {"$match": om},
                {"$project": {"_id": 0, "k": k, "u": {"$ifNull": ["$unrealized_pnl", 0]}}},
                {"$group": {"_id": "$k", "n": {"$sum": 1}, "u": {"$sum": "$u"}}}]):
            if g["_id"] is not None:
                opens[str(g["_id"])] = (int(g["n"]), float(g["u"] or 0.0))
    return {"board": board, "params": params, "has_open": om is not None, "strategies": _shape(per, opens)}


def _trade_projection(src: TradeSource) -> dict:
    return {
        "_id": 0, "pnl": {"$ifNull": [_f(src.pnl), 0]}, "day": _day(src), "ts": _f(src.ts),
        "status": "$status", "u": "$unrealized_pnl",
        "sym": _first("symbol", "angel_tradingsymbol", "index", "underlying", "structure", "key"),
        "side": _first("side", "direction"),
        "qty": _first("qty", "units", "lots"),
        # entry_px before entry_price: a Top-10 book's entry_price is not its fill (exit_px is the exit)
        "entry": _first("entry_fill_price", "entry_px", "entry_price", "entry_premium", "entry", "credit"),
        "exit": _first("exit_fill_price", "exit_price", "exit_premium", "exit_px", "exit", "exit_cost"),
        "last": _first("ltp", "mark"),
        "opened": _first("opened_at", "entry_ts", "signal_at"),
        "reason": _first("exit_reason", "reason"),
        "pid": _first("position_id", "key"),
    }


async def board_trades(board: str, params: dict[str, str], sid: str) -> dict:
    """One strategy's trades on a board, newest first, as View all details reads them: each closed one on its day with
    its net P&L; an open one with its P&L now (it counts in no day)."""
    if board in PY_TRADES:
        items = [it for it in await PY_TRADES[board].load() if str(it.get("key")) == sid]
        items.sort(key=lambda x: x.get("ts") or 0, reverse=True)
        trades = [{"id": f"{sid}-{i}", "open": False, "date": str(it.get("day") or "")[:10],
                   "pnl": round(float(it.get("pnl") or 0.0), 2), "sym": None, "side": 1, "qty": None, "entry": None,
                   "exit": None, "last": None, "entry_t": None, "exit_t": it.get("ts"), "reason": None}
                  for i, it in enumerate(items[:MAX_TRADES])]
        return {"board": board, "id": sid, "total": len(items), "trades": trades}

    src = BOARDS[board]
    coll = _store(src)
    match = _match(src, params)
    if isinstance(src.key, str):
        sel = {src.key: sid}
    else:
        sel = {"$expr": {"$eq": [src.key, sid]}}
    proj = _trade_projection(src)
    selling = board in SELLING_DESKS or params.get("side") == "selling"

    def shape(doc: dict, is_open: bool) -> dict:
        return {
            "id": str(doc.get("pid") or ""), "open": is_open,
            "date": "" if is_open else str(doc.get("day") or "")[:10],
            "pnl": round(float((doc.get("u") if is_open else doc.get("pnl")) or 0.0), 2),
            "sym": doc.get("sym") if isinstance(doc.get("sym"), str) else None,
            "side": side_of(doc.get("side"), selling),
            "qty": _num(doc.get("qty")), "entry": _num(doc.get("entry")), "exit": _num(doc.get("exit")),
            "last": _num(doc.get("last")), "entry_t": epoch(doc.get("opened")),
            "exit_t": None if is_open else epoch(doc.get("ts")),
            "reason": doc.get("reason") if isinstance(doc.get("reason"), str) else None,
        }

    closed_sel = {**match, **sel}
    total = await coll.count_documents(closed_sel)
    out = [shape(d, False) async for d in coll.aggregate([
        {"$match": closed_sel}, {"$sort": {src.ts: -1}}, {"$limit": MAX_TRADES}, {"$project": proj}])]
    om = open_match(match)
    if om is not None:
        out = [shape(d, True) async for d in coll.aggregate([
            {"$match": {**om, **sel}}, {"$limit": 200}, {"$project": proj}])] + out
    return {"board": board, "id": sid, "total": total, "trades": out}
