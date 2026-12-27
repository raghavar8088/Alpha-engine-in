"""Where an export's trades come from. Read-only: every adapter only finds / aggregates.

Each adapter turns its records into the same TRADE shape (a dict with the keys of TRADE_KEYS; what a record does not
hold is None, shown as N/A). P&L is always the field the app's own leaderboard uses, never re-derived:

  rank     strategy_days' boards: the Rank's collection, closed-trade filter, P&L field and day rule (strategy_rank_desks)
  premium  premium_trades: `pnl` (net, rupees) on the trade's `date`, skipped trades left out - dailyPnl.ts' rules
  delta    premium_live's records: `pnl_usd` (net of Delta's fees) on `day_closed` - the desks' days() rules
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

TRADE_KEYS = (
    "strategy", "trade_id", "account", "book", "mode", "market", "exchange", "instrument", "symbol", "expiry", "strike",
    "option_type", "side", "order_type", "entry_t", "exit_t", "day", "entry", "exit", "last", "qty", "lots",
    "contract_size", "leverage", "value", "margin", "deployed", "stop", "final_stop", "trail_stop", "target",
    "planned_risk", "planned_reward", "planned_rr", "actual_r", "high", "low", "mfe", "mae", "gross", "fees",
    "fee_parts", "net", "unrealized", "reason", "entry_reason", "status", "order_id", "remarks", "currency",
    "price_currency", "fx_rate", "variant", "timeframe", "provisional", "signal_t", "placed_t", "filled_t",
    "latency_s", "expected_entry", "expected_exit", "slippage_pts", "slippage", "updated_t", "fills", "raw",
)

Progress = Callable[[str, int, "int | None"], None]


class ExportError(Exception):
    """A request that cannot be served (said to the user as it is)."""


@dataclass
class Dataset:
    module: str
    kind: str
    source_label: str
    mode: str                      # paper | live
    currency: str                  # the P&L currency
    annual_days: int = 252
    strategies: dict[str, dict] = field(default_factory=dict)
    trades: list[dict] = field(default_factory=list)      # closed, in the date range
    opens: list[dict] = field(default_factory=list)       # open now
    skipped: list[dict] = field(default_factory=list)     # missed / rejected / failed records (execution log)
    ranks: dict[str, dict] = field(default_factory=dict)  # the existing Rank, where the board has one
    equity_records: list[tuple[str, float, float]] = field(default_factory=list)   # stored (key, t, equity)
    change_log: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    missing: list[tuple[str, str]] = field(default_factory=list)                  # (field, why)
    pnl_rule: str = ""
    day_rule: str = ""
    capital_rule: str = ""
    collections: list[str] = field(default_factory=list)
    snapshot_at: float = field(default_factory=time.time)


# -- record helpers ------------------------------------------------------------------------------------------------

_SECRET_TOKENS = {"password", "passwd", "pwd", "secret", "token", "jwt", "pin", "otp", "totp", "cookie", "signature",
                  "credential", "credentials", "authorization", "apikey", "privatekey"}
_SECRET_NAMES = {"api_key", "private_key", "auth", "session", "session_id", "access_key", "refresh"}
_FEE_PART = re.compile(r"^(brokerage|stt|ctt|gst|igst|cgst|sgst|sebi(_fees?|_charges?)?|stamp(_duty)?|"
                       r"exchange_(fee|fees|charge|charges|txn|transaction_charges?)|txn_charges?|"
                       r"transaction_charges?|turnover_fees?|clearing_(fee|charges?)|ipft|dp_charges?|commission|"
                       r"entry_fee|exit_fee|funding(_fee|_paid|_cost|_usd)?|slippage(_cost)?|taxes?)$", re.I)
_FEE_TOTALS = ("total_charges", "total_costs", "total_fees", "charges", "costs", "cost", "fees", "fee")
_GROSS = ("gross_pnl", "pnl_gross", "gross", "gross_realized_pnl")


def is_secret(name: str) -> bool:
    low = str(name).lower()
    if low in _SECRET_NAMES:
        return True
    return any(t in _SECRET_TOKENS for t in re.split(r"[_\-.\s]+", low)) or "token" in low or "secret" in low \
        or "password" in low


def clean_raw(doc: dict, depth: int = 0, prefix: str = "") -> dict:
    """A record's own fields, flattened two levels ("plan.risk_usd"), credentials never included."""
    out: dict[str, Any] = {}
    for k, v in doc.items():
        if is_secret(k) or str(k).startswith("__"):
            continue
        name = f"{prefix}{k}"
        if isinstance(v, dict):
            if depth < 1:
                out.update(clean_raw(v, depth + 1, name + "."))
            else:
                out[name] = json.dumps({a: b for a, b in v.items() if not is_secret(a)}, default=str)[:2000]
        elif isinstance(v, (list, tuple)):
            out[name] = json.dumps(v, default=str)[:2000]
        elif isinstance(v, (str, int, float, bool, datetime)) or v is None:
            out[name] = v
        else:
            out[name] = str(v)
    return out


def num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def pick(doc: dict, *names: str) -> Any:
    for n in names:
        v = doc.get(n)
        if v is not None and v != "":
            return v
    return None


def epoch(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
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
    if selling:
        return -1
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return -1 if v < 0 else 1
    s = str(v or "").strip().upper()
    return -1 if s in {"SELL", "SHORT", "S", "BEAR", "BEARISH", "DOWN", "-1"} else 1


def blank(**kw: Any) -> dict:
    t = dict.fromkeys(TRADE_KEYS)
    t["fee_parts"] = {}
    t["fills"] = []
    t.update(kw)
    return t


def _fees_of(doc: dict) -> tuple[float | None, dict[str, float]]:
    parts = {k: x for k, v in doc.items() if _FEE_PART.match(str(k)) and (x := num(v)) is not None}
    total = next((x for n in _FEE_TOTALS if (x := num(doc.get(n))) is not None), None)
    if total is None and parts:
        total = sum(v for k, v in parts.items() if not k.lower().startswith("funding"))
    return total, parts


def in_range(day: str | None, d_from: str | None, d_to: str | None) -> bool:
    if d_from is None:
        return True
    return bool(day) and d_from <= str(day)[:10] <= d_to


# -- rank: the 24 Rank-board tables ---------------------------------------------------------------------------------

LIVE_BOARDS = {"live-trading"}          # the Live Trading desk: real orders on Angel One


def _rank_trade(doc: dict, is_open: bool, selling: bool, currency: str, mode: str) -> dict:
    fees, parts = _fees_of(doc)
    qty = num(pick(doc, "qty", "quantity", "units"))
    entry = num(pick(doc, "entry_fill_price", "entry_px", "entry_price", "entry_premium", "entry", "credit"))
    lots = num(pick(doc, "lots", "lot_count"))
    csize = num(pick(doc, "lot_size", "lotsize", "contract_size", "multiplier"))
    value = num(pick(doc, "notional", "trade_value", "turnover"))
    if value is None and entry is not None and qty is not None:
        value = abs(entry * qty)
    t = blank(
        strategy=None if doc.get("__k") is None else str(doc.get("__k")),
        trade_id=str(pick(doc, "position_id", "trade_id", "key", "_id") or ""),
        account=pick(doc, "account", "book", "desk"), book=pick(doc, "book"), mode=mode,
        market=pick(doc, "market", "segment", "exchange", "venue"), exchange=pick(doc, "exchange", "venue"),
        instrument=pick(doc, "instrument", "underlying", "index", "structure"),
        symbol=pick(doc, "symbol", "angel_tradingsymbol", "tradingsymbol", "index", "underlying", "structure"),
        expiry=pick(doc, "expiry", "expiry_date"), strike=num(pick(doc, "strike", "strike_price")),
        option_type=pick(doc, "option_type", "opt_type", "right", "cp"),
        side=side_of(pick(doc, "side", "direction", "transaction_type"), selling),
        order_type=pick(doc, "order_type", "product_type", "product"),
        entry_t=epoch(pick(doc, "opened_at", "entry_ts", "entry_time", "entered_at", "signal_at", "created_at")),
        exit_t=None if is_open else epoch(doc.get("__ts")),
        day=None if is_open else (str(doc.get("__day"))[:10] if doc.get("__day") else None),
        entry=entry, exit=None if is_open else num(pick(doc, "exit_fill_price", "exit_price", "exit_premium",
                                                         "exit_px", "exit", "exit_cost")),
        last=num(pick(doc, "ltp", "mark", "last_price", "current_price")), qty=qty, lots=lots, contract_size=csize,
        leverage=num(pick(doc, "leverage", "mis_leverage")), value=value,
        margin=num(pick(doc, "margin", "margin_used", "margin_required", "margin_blocked")),
        deployed=num(doc.get("__dep")),
        stop=num(pick(doc, "initial_stop", "stop_loss", "sl", "stop", "stop_price")),
        final_stop=num(pick(doc, "current_stop", "stop", "stop_loss", "trail_stop")),
        trail_stop=num(pick(doc, "trail_stop", "trailing_stop", "trail")),
        target=num(pick(doc, "target", "target_price", "take_profit", "tp")),
        high=num(pick(doc, "max_price", "highest_price", "high_water", "high")),
        low=num(pick(doc, "min_price", "lowest_price", "low_water", "low")),
        mfe=num(pick(doc, "mfe", "max_favourable", "max_favorable")), mae=num(pick(doc, "mae", "max_adverse")),
        gross=None if is_open else num(pick(doc, *_GROSS)), fees=fees, fee_parts=parts,
        net=None if is_open else num(doc.get("__pnl")),
        unrealized=num(pick(doc, "unrealized_pnl", "unrealised_pnl", "mtm")) if is_open else None,
        reason=pick(doc, "exit_reason", "reason", "close_reason"),
        entry_reason=pick(doc, "entry_reason", "signal", "setup", "pattern", "trigger"),
        status=str(doc.get("status") or ("OPEN" if is_open else "CLOSED")),
        order_id=pick(doc, "order_id", "entry_order_id", "broker_order_id", "angel_order_id"),
        currency=str(doc.get("currency") or currency), timeframe=pick(doc, "timeframe", "tf", "interval"),
        variant=pick(doc, "variant", "mirror", "copy_of"),
        updated_t=epoch(pick(doc, "updated_at", "ltp_at", "marked_at")), raw=clean_raw(doc),
    )
    if t["stop"] is not None and t["target"] is not None and entry is not None and t["stop"] != entry:
        t["planned_rr"] = abs(t["target"] - entry) / abs(entry - t["stop"])
    return t


async def load_rank(req: dict, prog: Progress) -> Dataset:
    from app.services import strategy_days as SD
    from app.services.strategy_rank_desks import PY_TRADES, SELLING_DESKS, desk_ranks

    s = req["source"]
    board, params, cur = s["board"], s["params"], s["currency"]
    ids = req["select"]["ids"]
    d_from, d_to = req["range"]["from"], req["range"]["to"]
    mode = "live" if board in LIVE_BOARDS else "paper"
    ds = Dataset(req["module"], "rank", f"Rank board {board!r}" + (f" {params}" if params else ""), mode, cur)
    selling = board in SELLING_DESKS or params.get("side") == "selling"
    want = set(ids)

    if board in PY_TRADES:
        prog("Reading trades", 0, None)
        items = await PY_TRADES[board].load()
        for i, it in enumerate(items):
            k = None if it.get("key") is None else str(it.get("key"))
            if k is None or (want and k not in want):
                continue
            day = str(it.get("day") or "")[:10] or None
            if not in_range(day, d_from, d_to):
                continue
            ds.trades.append(blank(strategy=k, trade_id=f"{k}-{i + 1}", mode=mode, day=day, exit_t=epoch(it.get("ts")),
                                   net=num(it.get("pnl")) or 0.0, deployed=num(it.get("deployed")), currency=cur,
                                   status="CLOSED"))
        ds.collections.append(f"{board}: computed in Python from the desk's records (strategy_rank_desks.PY_TRADES)")
        ds.pnl_rule = PY_TRADES[board].note or "the P&L the board's Rank uses"
        ds.day_rule = "the trade's own day as the board computes it"
        ds.missing += [("prices, side, quantity, entry time, fees", "this board's trades are computed in Python from "
                        "its records; only the key, net P&L, day, close time and amount deployed come out of it"),
                       ("open positions", "this board keeps no open-trade record")]
        prog("Reading trades", len(ds.trades), len(ds.trades))
    else:
        src = SD.BOARDS[board]
        coll = SD._store(src)
        match = SD._match(src, params)
        dep = SD._f(src.deployed) if src.deployed is not None else {"$literal": None}
        add = {"__k": SD._f(src.key), "__pnl": {"$ifNull": [SD._f(src.pnl), 0]}, "__day": SD._day(src),
               "__dep": dep, "__ts": SD._f(src.ts)}
        key_field = src.key if isinstance(src.key, str) else None

        def stages(m: dict, dated: bool) -> list:
            pre = dict(m)
            if want and key_field:
                pre[key_field] = {"$in": sorted(want)}
            post: dict = {}
            if want and not key_field:
                post["__k"] = {"$in": sorted(want)}
            if dated and d_from:
                post["__day"] = {"$gte": d_from, "$lte": d_to}
            return [{"$match": pre}, {"$addFields": add}] + ([{"$match": post}] if post else [])

        pre_closed = stages(match, True)[0]["$match"]
        total = await coll.count_documents(pre_closed)
        prog("Reading closed trades", 0, total)
        n = 0
        async for doc in coll.aggregate(stages(match, True), batchSize=1000):
            ds.trades.append(_rank_trade(doc, False, selling, cur, mode))
            n += 1
            if n % 500 == 0:
                prog("Reading closed trades", n, total)
        prog("Reading closed trades", n, total)
        om = SD.open_match(match)
        if om is not None:
            async for doc in coll.aggregate(stages(om, False), batchSize=500):
                ds.opens.append(_rank_trade(doc, True, selling, cur, mode))
        else:
            ds.missing.append(("open positions", "this board stores only closed trades"))
        coll_name = src.coll + (" (the Strategy Factory database)" if src.store else "")
        ds.collections.append(f"{coll_name}, closed trades: {json.dumps(match, default=str)}")
        ds.pnl_rule = (src.note + ": " if src.note else "") + f"the record's {src.pnl!r} field (what the Rank and the " \
            "Daily performance columns use)"
        ds.day_rule = ("the record's own session day" if src.day is not None else
                       "the record's closed_on, else the IST date of its close time")

    try:
        r = await desk_ranks(board, params)
        ds.ranks = r.get("ranks") or {}
        if r.get("factors"):
            ds.notes.append("Existing rank: the board's own Rank (" + ", ".join(
                f"{f['label']} {f['weight']}%" for f in r["factors"]) + f"; at least {r.get('min_trades')} trades).")
    except Exception as exc:  # noqa: BLE001 - the export still has every trade; the rank column is then N/A
        ds.notes.append(f"The board's Rank could not be read ({type(exc).__name__}); its column is N/A.")
    ds.capital_rule = ("the page's own per-strategy capital where it shows one, else the strategy's largest single "
                       "position (the return basis the leaderboard's Daily performance uses)")
    ds.missing += [("MFE / MAE, highest / lowest price during a trade", "not stored on this board's records unless "
                    "the record has max/min price fields")]
    return ds


# -- premium: the Premium Strategies paper accounts ----------------------------------------------------------------

def _premium_db():
    url = os.getenv("FACTORY_MONGO_URL", "").strip()
    if not url:
        raise ExportError("the Premium Strategies database is not configured on this server")
    from motor.motor_asyncio import AsyncIOMotorClient
    return AsyncIOMotorClient(url, serverSelectionTimeoutMS=8000, maxPoolSize=2)[
        os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]


def _premium_trade(t: dict, key: str, is_open: bool) -> dict:
    pnl = num(t.get("pnl")) or 0.0
    unit, rn, rg, cr = (num(t.get(k)) for k in ("unit", "r_net", "r_gross", "cost_r"))
    gross = fees = None
    # gross and costs only where the stored figures reconcile with the stored net (pnl = r_net x unit)
    if unit and rn is not None and rg is not None and cr is not None and abs(pnl - rn * unit) <= max(0.05, abs(pnl) * 1e-3):
        gross, fees = rg * unit, cr * unit
    entry, stop, target = num(t.get("entry")), num(t.get("stop")), num(t.get("target"))
    qty = num(t.get("qty")) or num(t.get("paper_qty"))
    rr = abs(target - entry) / abs(entry - stop) if None not in (entry, stop, target) and entry != stop else None
    rate = num(t.get("rate"))
    return blank(
        strategy=key, trade_id=str(t.get("_id")), account=t.get("acct"), book=t.get("book"), mode="paper",
        market=t.get("mkt"), instrument=t.get("sym"), symbol=t.get("sym"), side=side_of(t.get("side")),
        entry_t=epoch(t.get("entry_t")), exit_t=None if is_open else epoch(t.get("exit_t")),
        day=None if is_open else (str(t.get("date") or "")[:10] or None),
        entry=entry, exit=None if is_open else num(t.get("exit")), last=num(t.get("last")), qty=qty,
        value=abs(entry * qty * (rate or 1.0)) if entry is not None and qty is not None else None,
        stop=stop, final_stop=stop, target=target, planned_risk=unit, planned_rr=rr,
        planned_reward=unit * rr if unit is not None and rr is not None else None, actual_r=rn,
        gross=None if is_open else gross, fees=None if is_open else fees,
        fee_parts={} if is_open or fees is None else {"modelled costs": fees},
        net=None if is_open else pnl, unrealized=pnl if is_open else None,
        reason=t.get("reason"), entry_reason=t.get("setup"), status="open" if is_open else "closed",
        currency="INR", fx_rate=rate, price_currency="USD" if rate and abs(rate - 1.0) > 1e-9 else None,
        variant=t.get("variant"), provisional=(t.get("sealed") is False) or None, raw=clean_raw(t),
    )


async def load_premium(req: dict, prog: Progress) -> Dataset:
    db = _premium_db()
    ds = Dataset(req["module"], "premium", "Premium Strategies paper desk", "paper", "INR")
    d_from, d_to = req["range"]["from"], req["range"]["to"]
    by_acct: dict[str, set | None] = {}
    for k in req["select"]["ids"]:
        acct, _, mkt = k.partition("|")
        if not mkt:
            by_acct[acct] = None
        elif acct not in by_acct or by_acct[acct] is not None:
            by_acct.setdefault(acct, set()).add(mkt)
    accts = sorted(by_acct)
    prog("Reading accounts", 0, len(accts))
    accounts = {d["_id"]: d async for d in db.premium_accounts.find({"_id": {"$in": accts}}, {"positions": 0})}
    total = await db.premium_trades.count_documents({"acct": {"$in": accts}})
    prog("Reading trades", 0, total)
    # 27 Dec 2026: an index strategy's trade also has an option record (market + "_IXO", premium-paper-service ix_options); the
    # pages show that one for the markets the desk has switched over, and so does the export. The index record is left out.
    as_option = set((await db.premium_meta.find_one({"_id": "status"}, {"as_option": 1}) or {}).get("as_option") or [])
    n = 0
    async for t in db.premium_trades.find({"acct": {"$in": accts}}).batch_size(1000):
        n += 1
        if n % 500 == 0:
            prog("Reading trades", n, total)
        acct, mk = t.get("acct"), str(t.get("mkt") or "")
        if mk.endswith("_IXO"):
            mk = mk[:-4]
            if mk not in as_option:
                continue
            t = {**t, "mkt": mk}
        elif mk in as_option:
            continue
        mkts = by_acct.get(acct, set())
        if mkts is not None and mk not in mkts:
            continue
        key = acct if mkts is None else f"{acct}|{mk}"
        is_open = bool(t.get("open"))
        tr = _premium_trade(t, key, is_open)
        if t.get("skip"):
            tr["status"] = "skipped"
            tr["remarks"] = f"not taken: {t.get('skip')}"
            ds.skipped.append(tr)
        elif is_open:
            ds.opens.append(tr)
        elif in_range(tr["day"], d_from, d_to):
            ds.trades.append(tr)
    prog("Reading trades", n, total)

    for k in req["select"]["ids"]:
        acct, _, mkt = k.partition("|")
        a = accounts.get(acct) or {}
        one = not mkt
        ds.strategies[k] = {
            "name": a.get("name"), "market": mkt or ", ".join(a.get("markets") or []) or None,
            "source": a.get("source"), "channel": a.get("channel"), "account": acct, "capital": num(a.get("capital")),
            "capital_group": acct,
            "equity": num(a.get("equity")) if one else None, "margin_used": num(a.get("margin_used")) if one else None,
            "available": num(a.get("available_margin")) if one else None, "leverage": num(a.get("leverage")),
            "sizing": (f"paper account of {a.get('capital'):,.0f} INR; margin rate {a.get('margin_rate')}"
                       if isinstance(a.get("capital"), (int, float)) else None),
            "variant": ", ".join(a.get("variants") or []) or None, "updated_t": epoch(a.get("updated_at")),
            "config": {k2: v for k2, v in clean_raw({x: a.get(x) for x in (
                "source", "channel", "markets", "variants", "capital", "leverage", "margin_rate", "buying_power",
                "equity_intraday_markets")}).items() if v is not None},
            "app": {"return_pct": num(a.get("return_pct")), "win_rate": num(a.get("win_rate")),
                    "profit_factor": num(a.get("profit_factor")), "max_dd_pct": num(a.get("max_dd_pct"))} if one else {},
        }
        if one:
            for p in a.get("curve") or []:
                if isinstance(p, (list, tuple)) and len(p) >= 2 and (tt := epoch(p[0])) is not None and num(p[1]) is not None:
                    ds.equity_records.append((k, tt, float(p[1])))
    ds.collections += ["premium_accounts (the box's own MongoDB, alpha_engine_premium)", "premium_trades"]
    ds.pnl_rule = "each trade's `pnl`: net of the desk's modelled costs, in rupees (the Premium leaderboard's figure)"
    ds.day_rule = "the trade's `date` (what the Premium leaderboard's Daily performance uses); skipped trades excluded"
    ds.capital_rule = "the paper account's own capital (Rs 10 lakh accounts); markets of one account share it"
    ds.notes.append("Paper trading: these are the desk's simulated fills on live market data, not broker orders.")
    ds.missing += [
        ("gross P&L and costs", "shown where the stored R figures reconcile with the stored net (pnl = r_net x unit); "
         "costs are the desk's cost model, not a broker's bill"),
        ("order ids, fills, latency, slippage", "a paper account sends no orders"),
        ("entry / exit rules, indicators", "the strategy's rules are on its card in the app, not in the trade records"),
        ("MFE / MAE, highest / lowest price", "not recorded per paper trade"),
    ]
    return ds


# -- delta: the Delta Exchange real-money desks ---------------------------------------------------------------------

def _delta_trade(t: dict, key: str, book: str, cv: float | None, kind: str) -> dict:
    plan = t.get("plan") or {}
    eo = t.get("entry_order") or {}
    side = side_of(t.get("side"))
    contracts = num(t.get("contracts"))
    fill, exit_px = num(t.get("fill")), num(t.get("exit_price"))
    if cv is None and num(plan.get("notional_usd")) and num(plan.get("contracts")) and num(plan.get("price")):
        cv = num(plan["notional_usd"]) / (num(plan["contracts"]) * num(plan["price"]))
    fees, fee_in, fee_out = num(t.get("fees")), num(t.get("entry_fee")), num(t.get("exit_fee"))
    net = num(t.get("pnl_usd")) if kind == "closed" else None
    paper = num(t.get("paper_entry"))
    slip_pts = (fill - paper) * side if fill is not None and paper is not None else None
    value = abs(fill * contracts * cv) if None not in (fill, contracts, cv) else num(plan.get("notional_usd"))
    margin = num(plan.get("margin_usd"))
    legs = t.get("legs") or {}
    fills = []
    if eo or fill is not None:
        fills.append({"leg": "entry", "order_id": eo.get("id"), "state": eo.get("state"), "filled": num(eo.get("filled")),
                      "price": num(eo.get("avg_price")) or fill, "commission": num(eo.get("commission")) or fee_in,
                      "time": epoch(t.get("opened_at"))})
    if kind == "closed" and exit_px is not None:
        fills.append({"leg": "exit", "order_id": legs.get("stop_id") if t.get("exit_basis") == "stop" else None,
                      "state": "filled", "filled": contracts, "price": exit_px, "commission": fee_out,
                      "time": epoch(t.get("closed_at")), "basis": t.get("exit_basis")})
    return blank(
        strategy=key, trade_id=str(t.get("_id")), account=t.get("acct"), book=book, mode="live",
        market=t.get("mkt"), exchange="Delta Exchange India", instrument=t.get("product"), symbol=t.get("product"),
        side=side, order_type="market", entry_t=epoch(t.get("opened_at")),
        exit_t=epoch(t.get("closed_at")) if kind == "closed" else None,
        day=(str(t.get("day_closed") or "")[:10] or None) if kind == "closed" else None,
        entry=fill, exit=exit_px if kind == "closed" else None, last=num(t.get("mark")), qty=contracts,
        lots=num(plan.get("lots")), contract_size=cv, value=value, margin=margin,
        leverage=(value / margin) if value and margin else None, deployed=margin,
        stop=num(t.get("stop")), final_stop=num(t.get("stop")), target=num(t.get("target")),
        planned_risk=num(plan.get("risk_usd")), actual_r=num(t.get("r")),
        planned_rr=(abs(num(t.get("target")) - fill) / abs(fill - num(t.get("stop")))
                    if None not in (fill, num(t.get("target")), num(t.get("stop"))) and fill != num(t.get("stop")) else None),
        gross=(net + fees) if net is not None and fees is not None else None, fees=fees if kind == "closed" else fee_in,
        fee_parts={k: v for k, v in (("entry commission", fee_in), ("exit commission", fee_out)) if v is not None},
        net=net, unrealized=num(t.get("unrealised_usd")) if kind == "open" else None,
        reason=t.get("close_reason") or t.get("reason"), entry_reason=t.get("setup"), status=t.get("status"),
        order_id=eo.get("id"), currency="USD", price_currency="USD",
        remarks="; ".join(x for x in (f"protection {t.get('protect')}" if t.get("protect") else "",
                                      f"exit basis {t.get('exit_basis')}" if t.get("exit_basis") else "",
                                      f"stop order {legs.get('stop_id')}" if legs.get("stop_id") else "",
                                      f"target order {legs.get('target_id')}" if legs.get("target_id") else "",
                                      f"desk {book}") if x),
        signal_t=epoch(t.get("paper_entry_t")), placed_t=epoch(t.get("created_at")), filled_t=epoch(t.get("opened_at")),
        latency_s=num(t.get("late_s")), expected_entry=paper, slippage_pts=slip_pts,
        slippage=(slip_pts * contracts * cv) if None not in (slip_pts, contracts, cv) else None,
        updated_t=epoch(t.get("updated_at")), fills=fills, raw=clean_raw(t),
    )


async def load_delta(req: dict, prog: Progress) -> Dataset:
    from app.services import premium_live as pl

    desk = req["source"]["desk"]
    D = pl.DESKS[desk]
    picks = {f"{p.acct}|{p.mkt}": p for p in D.picks}
    keys = [k for k in (req["select"]["ids"] or list(picks)) if k in picks]
    if not keys:
        raise ExportError("none of the chosen strategies is on this desk")
    d_from, d_to = req["range"]["from"], req["range"]["to"]
    ds = Dataset(req["module"], "delta", f"Delta Exchange desk {desk!r} ({D.title})", "live", "USD", annual_days=365)
    with pl._use(desk):
        db = pl._db()
        if db is None:
            raise ExportError("the Delta desks' database is not configured on this server")
        states = {}
        for k, d in pl.DESKS.items():
            if getattr(d, "account", "") != getattr(D, "account", ""):
                continue                # 8 Dec 2026: the desks on this desk's Delta account only, as its page counts
            if k == desk or set(keys) & {f"{p.acct}|{p.mkt}" for p in d.picks}:
                states[k] = await getattr(db, d.state_coll).find_one({"_id": "state"}) or {}
        n = 0
        for k, d in pl.DESKS.items():
            if k not in states:
                continue
            mine = set(keys) & {f"{p.acct}|{p.mkt}" for p in d.picks}
            if not mine:
                continue
            accts, mkts = sorted({x.split("|")[0] for x in mine}), sorted({x.split("|", 1)[1] for x in mine})
            prods = states[k].get("products") or {}
            async for t in getattr(db, d.trades_coll).find({"mode": "live", "acct": {"$in": accts},
                                                             "mkt": {"$in": mkts}}).batch_size(500):
                key = f"{t.get('acct')}|{t.get('mkt')}"
                if key not in mine:
                    continue
                n += 1
                if n % 200 == 0:
                    prog("Reading real trades", n, None)
                cv = num(((prods.get(t.get("product")) or {}).get("contract_value")))
                st = t.get("status")
                if st == "closed":
                    tr = _delta_trade(t, key, k, cv, "closed")
                    if in_range(tr["day"], d_from, d_to):
                        ds.trades.append(tr)
                elif st in pl.HELD:
                    ds.opens.append(_delta_trade(t, key, k, cv, "open"))
                else:
                    tr = _delta_trade(t, key, k, cv, "other")
                    tr["remarks"] = (f"{st}: {t.get('reason') or t.get('error') or ''}").strip(": ")
                    ds.skipped.append(tr)
        prog("Reading real trades", n, n)
        cfg = (states.get(desk) or {}).get("pick_cfg") or {}
        for entry in (states.get(desk) or {}).get("pick_log") or []:
            if isinstance(entry, dict) and entry.get("key") in keys:
                ds.change_log.append({k2: (json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)
                                      for k2, v in entry.items() if not is_secret(k2)})
    for k in keys:
        p = picks[k]
        c = cfg.get(k) or {}
        ds.strategies[k] = {
            "name": p.name, "market": p.mkt, "instrument": p.product, "account": p.acct, "capital": None,
            "capital_group": k, "status": "ON" if c.get("on") is not False else "OFF",
            "sizing": f"{c.get('contracts', 1)} contract(s) a trade (the owner's lot size)",
            "source": p.src, "activated": p.picked_at or D.picked_at,
            "config": {"desk": desk, "desk title": D.title, "product": p.product, "paper account": p.acct,
                       "paper market": p.mkt, "lot size (contracts)": c.get("contracts", 1),
                       "switch": "ON" if c.get("on") is not False else "OFF", "switch changed at": c.get("at"),
                       "picked at": p.picked_at or D.picked_at, "template": p.template,
                       "paper record at the pick": f"{p.trades} trades, net {p.sum_r} R, t {p.t}, {p.win}% won",
                       "own backtest": p.backtest, "desk risk a trade (USD)": D.risk_usd,
                       "desk daily stop (USD)": D.daily_stop_usd, "copies every paper trade": D.follow_all,
                       "max lag before a late entry is skipped (s)": D.max_lag_s},
        }
    ds.collections += [f"{pl.DESKS[k].trades_coll} (desk {k})" for k in states] + ["desk state: pick_cfg, pick_log"]
    ds.pnl_rule = "each real trade's `pnl_usd`: (exit - fill) x side x contracts x contract value - Delta's fees"
    ds.day_rule = "the IST day the real trade closed (`day_closed`), as the desk's days use"
    ds.capital_rule = ("no allocated capital: a desk trades a lot size; returns use the page's basis where it gives one "
                       "(the most margin held at one time), else N/A")
    ds.notes.append("Real money on Delta Exchange India. A strategy's trades come from every desk that lists it "
                    "(the desks' own rule since 5 Dec 2026); the Book column names the desk of each trade.")
    ds.missing += [("MFE / MAE, highest / lowest price", "the desk does not record prices during a trade"),
                   ("funding charges", "not booked per trade by the desk"),
                   ("liquidation price", "not stored on the desk's records")]
    return ds


async def load(req: dict, prog: Progress) -> Dataset:
    kind = req["source"]["kind"]
    if kind == "rank":
        ds = await load_rank(req, prog)
    elif kind == "premium":
        ds = await load_premium(req, prog)
    else:
        ds = await load_delta(req, prog)
    _apply_filters(ds, req["filters"])
    _merge_labels(ds, req)
    return ds


def _apply_filters(ds: Dataset, f: dict) -> None:
    if not f:
        return

    plain = ("", "original", "base", "none", "false", "0")

    def ok(t: dict) -> bool:
        if f.get("variant", "").lower() in ("original", "mirror"):
            # original: a trade with no mirror / copy / variant tag; mirror: one with such a tag
            tagged = str(t.get("variant") or "").strip().lower() not in plain
            if tagged != (f["variant"].lower() == "mirror"):
                return False
        for k in ("market", "symbol", "timeframe", "account", "variant"):
            if k == "variant" and f.get("variant", "").lower() in ("original", "mirror"):
                continue
            if k in f:
                vals = [t.get(k)] + ([t.get("instrument")] if k == "symbol" else []) + ([t.get("book")] if k == "account" else [])
                if not any(v is not None and str(v).lower() == f[k].lower() for v in vals):
                    return False
        if f.get("side") and (t.get("side") or 1) != (1 if f["side"] == "long" else -1):
            return False
        return True

    ds.trades = [t for t in ds.trades if ok(t)]
    ds.opens = [t for t in ds.opens if ok(t)]
    ds.skipped = [t for t in ds.skipped if ok(t)]


def _merge_labels(ds: Dataset, req: dict) -> None:
    labels = req["labels"]
    keys = list(dict.fromkeys(list(req["select"]["ids"]) + [t["strategy"] for t in ds.trades + ds.opens if t["strategy"]]))
    for k in keys:
        meta = ds.strategies.setdefault(k, {"capital_group": k})
        lab = labels.get(k) or {}
        if lab.get("name"):
            meta.setdefault("name", lab["name"])
            if not meta.get("name"):
                meta["name"] = lab["name"]
        if lab.get("capital") and ds.kind != "premium":
            meta["capital"] = lab["capital"]
            meta["capital_basis"] = "page"
        if lab.get("market") and not meta.get("market"):
            meta["market"] = lab["market"]
        meta.setdefault("name", None)
