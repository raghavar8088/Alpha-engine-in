"""The paper ledger. Two layers:

  premium_trades    what each strategy did, per unit, exactly as the study's engine says (entry, exit, net of costs).
                    A trade is `sealed` once its bars are final and is never rewritten after that.
  premium_accounts  what that means for a Rs 10 lakh account: a pure function of the trades above, recomputed from the
                    first trade every cycle, so it cannot drift.

Sizing: 1% of current equity at risk per trade (0.25% in the NSE stock pools, as the VWAP study scaled to Rs 10 lakh,
with a value cap of 125% of equity a position at 5x intraday leverage and 20% margin since 2026-11-16 - it was 25%, 1x;
1% with a 10% cap in the daily stock pools), rounded down to whole lots or the market's smallest size, and never more
than the free margin allows. A lot-sized market still takes one lot if that risks at most 5% of equity.
Since 29 Nov 2026 a setup those limits refuse is still taken on paper (`paper_qty`, never `qty`): see OVER_LIMIT.
Dollar markets convert at the USD/INR rate of the entry date.
A multi-leg option position (the Delta-options books, 10 Dec 2026) carries `margin_unit`, the dollars one unit blocks
(the structure's maximum loss, or each sold leg's premium plus 1% of notional); every other trade has none and is sized
exactly as before.
An account may start with other money than Rs 10 lakh (catalog.ACCOUNT_CAPITAL), and a strategy that chooses its own size
puts it on the trade (`fixed_qty`): the daily-win scalps, 24 Dec 2026. Every other account and trade has neither.
The gold month's top 20 put the same rupees in every trade, ten times their first money (catalog.Money.value_inr, 25 Dec 2026).
The Bitcoin option buyers' 10x accounts buy the contracts that control ten times their first money (controls_inr, 25 Dec 2026).
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone

from pymongo import MongoClient, UpdateOne

import catalog as _catalog
from catalog import ACCOUNTS, BY_ID, LABEL, MONEY, ONE_LOT_MAX_RISK
from settings import BTC_START_T, CAPITAL, IST, MONGO_DB, MONGO_URL, PAPER_START

log = logging.getLogger("premium.ledger")


# Indian equity intraday leverage (2026-11-16), read off the market's own sizing rather than imported, so the ledger
# works with any catalog and never states a leverage the sizing does not use.
def _equity_intraday(mk: str) -> bool:
    """An NSE stock pool whose positions close in the session (NSED holds overnight; index/options are F&O)."""
    m = MONEY.get(mk)
    return m is not None and m.group == "stocks" and m.ccy == "INR" and not m.overnight


def _leverage(mk: str) -> float:
    """Buying power / money in this market: 1 / margin, and no more than the slots' value caps add up to."""
    m = MONEY[mk]
    lev = 1.0 / m.margin if m.margin else 1.0
    if m.notional_cap and m.max_open:
        lev = min(lev, m.notional_cap * m.max_open)
    return round(max(lev, 1.0), 4)


def database():
    if not MONGO_URL:
        raise RuntimeError("FACTORY_MONGO_URL is not set: the paper desk never writes to the main database")
    return MongoClient(MONGO_URL, serverSelectionTimeoutMS=8000, maxPoolSize=2)[MONGO_DB]


def ensure_indexes(db) -> None:
    try:
        db.premium_trades.create_index([("acct", 1), ("entry_t", -1)], name="acct_entry")
        db.premium_trades.create_index([("book", 1), ("sealed", 1)], name="book_sealed")
    except Exception:  # noqa: BLE001 - an index is a speed-up, never a precondition
        log.warning("index creation skipped", exc_info=True)


# ── per-book state and trades ────────────────────────────────────────────────────────

def sealed_through(db, acct: str, market: str) -> str | None:
    d = db.premium_books.find_one({"_id": f"{acct}|{market}"}, {"sealed_through": 1})
    return d.get("sealed_through") if d else None


def persist(db, acct: str, market: str, docs: list[dict], replay_from: str, final_day: str, overnight: bool) -> int:
    """Replace the book's unsealed trades with this replay's, and seal whatever has become final."""
    key = f"{acct}|{market}"
    T = db.premium_trades
    sealed_ids = {d["_id"] for d in T.find({"book": key, "sealed": True}, {"_id": 1})}
    T.delete_many({"book": key, "sealed": False})
    new = []
    for d in docs:
        if d["_id"] in sealed_ids:
            continue
        d["sealed"] = (not d["open"]) and d["exit_date"] <= final_day
        new.append(d)
    if new:
        T.insert_many(new, ordered=False)
    if not overnight and final_day >= replay_from:
        db.premium_books.update_one({"_id": key}, {"$set": {"sealed_through": final_day}}, upsert=True)
    return len(new)


# ── the money ────────────────────────────────────────────────────────────────────────

def vwap_net(side: int, qty: float, entry: float, exit_: float, s: float) -> float:
    """The VWAP study's trade_pnl (lib_bt.py): real NSE intraday charges plus tiered slippage, in rupees."""
    long = side > 0
    buy = (entry if long else exit_) * (1 + s)
    sell = (exit_ if long else entry) * (1 - s)
    bv, sv = qty * buy, qty * sell
    brok = min(20.0, 0.0003 * bv) + min(20.0, 0.0003 * sv)
    stt = 0.00025 * sv
    exch = 0.0000297 * (bv + sv)
    sebi = 1e-6 * (bv + sv)
    stamp = 3e-5 * bv
    gst = 0.18 * (brok + exch + sebi)
    return (sv - bv) - (brok + stt + exch + sebi + stamp + gst)


def _money(d: dict):
    """How this trade is sized: its account's own rule where the catalog gives one (catalog.ACCOUNT_MONEY: the history
    test's top 10, sized as their backtest), else its market's."""
    own = getattr(_catalog, "ACCOUNT_MONEY", {}).get(d.get("acct"))
    return own if own is not None else MONEY[d["mkt"]]


def _size(d: dict, cash: float, used_margin: float, rate: float) -> tuple[float, float, str | None]:
    """(quantity, margin, why skipped)."""
    cfg = _money(d)
    if cash <= 0:
        return 0.0, 0.0, "account empty"
    entry, unit = d["entry"] * rate, (d.get("unit") or 0.0) * rate
    if entry <= 0 or unit <= 0:
        return 0.0, 0.0, "no risk unit"
    if d.get("fixed_qty"):                # the strategy chose its own size from this account's money (dw_scalps.trades_of)
        q = float(d["fixed_qty"])
        if d.get("margin_inr") is not None:      # positions with sold options state what the whole position blocks (yt592)
            return q, float(d["margin_inr"]), None
        return q, q * entry * cfg.margin, None
    free = max(cash - used_margin, 0.0)
    if cfg.fixed_inr:                     # accumulation: a fixed amount a buy, while the cash lasts
        q = math.floor(min(cfg.fixed_inr, free) / entry / cfg.step + 1e-9) * cfg.step
        if q <= 0:
            return 0.0, 0.0, "no cash left"
        return q, q * entry * cfg.margin, None
    if getattr(cfg, "value_inr", 0.0):     # the same value in every trade while the account has money, whatever it has made or lost
        q = math.floor(cfg.value_inr / entry / cfg.step + 1e-9) * cfg.step
        return q, q * entry * cfg.margin, None
    if getattr(cfg, "controls_inr", 0.0):  # the same rupees of bitcoin in every trade; what it costs is paid in full, as far as the money goes
        q = min(cfg.controls_inr / (d["under_unit"] * rate), free / (d["pay_unit"] * rate), d.get("vol_cap") or math.inf)
        q = math.floor(q / cfg.step + 1e-9) * cfg.step
        if q <= 0:
            return 0.0, 0.0, "no cash left"
        return q, q * d["margin_unit"] * rate, None
    if getattr(cfg, "notional_pct", 0.0):  # a fixed share of the money as the position's value (the history test's top 10)
        q = min(cfg.notional_pct * (d.get("size_x") or 1.0) * cash / entry, free / (cfg.margin * entry))      # size_x: a rule's own bigger trade (BYT)
        q = math.floor(q / cfg.step + 1e-9) * cfg.step
        if q <= 0:
            return 0.0, 0.0, "below minimum size"
        return q, q * entry * cfg.margin, None
    budget = cfg.risk_pct * cash
    if cfg.lot:
        per_lot = unit * cfg.lot
        lots = int(budget // per_lot)
        if lots == 0 and per_lot <= ONE_LOT_MAX_RISK * cash:
            lots = 1
        lots = min(lots, int(free // (cfg.margin * entry * cfg.lot)))
        if lots <= 0:
            return 0.0, 0.0, "below one lot"
        q = float(lots * cfg.lot)
    else:
        q = budget / unit
        if cfg.notional_cap:
            q = min(q, cfg.notional_cap * cash / entry)
        if d.get("vol_cap") is not None:
            q = min(q, d["vol_cap"])
        mu = d.get("margin_unit")         # a multi-leg option position states its own margin per unit (dollars)
        q = min(q, free / (mu * rate)) if mu else min(q, free / (cfg.margin * entry))
        q = math.floor(q / cfg.step + 1e-9) * cfg.step
        if q <= 0:
            return 0.0, 0.0, "below minimum size"
        if mu:
            return q, q * mu * rate, None
    return q, q * entry * cfg.margin, None


# 29 Nov 2026, the owner: "all the strategies should do the paper trading without miss". A setup the sizing rule refused
# for the margin already in use or the one-lot limit ("below one lot", "below minimum size") is taken on paper anyway:
# sized by the same rule as if no other position were open, and at least one lot or one smallest step. Its size is
# kept OUT of `qty` (it is written as `paper_qty`, with `over_limit` = the refusal it overrode): both real-money desks
# copy only trades with qty > 0 (premium_live._paper, live_trading_engine._paper_entries), so this paper-only rule
# cannot add a single real order. The account's money counts it like any other trade.
OVER_LIMIT = ("below one lot", "below minimum size")


def _size_past_limits(d: dict, cash: float, rate: float) -> tuple[float, float]:
    """(quantity, margin) for a setup the limits refused: the rule alone, then one lot / one step at least."""
    q, margin, why = _size(d, cash, 0.0, rate)
    if why is None and q > 0:
        return q, margin
    cfg = _money(d)
    q = float(cfg.lot) if cfg.lot else float(cfg.step)
    if d.get("margin_unit"):
        return q, q * d["margin_unit"] * rate
    return q, q * d["entry"] * rate * cfg.margin


def _pnl(d: dict, qty: float, rate: float) -> float:
    if d.get("vwap_costs"):
        return vwap_net(d["side"], qty, d["entry"], d["exit"], d["slip"])
    return qty * (d.get("r_net") or 0.0) * (d.get("unit") or 0.0) * rate


def _rate(rates: dict, date: str, fallback: float) -> float:
    if date in rates:
        return rates[date]
    earlier = [k for k in rates if k <= date]
    return rates[max(earlier)] if earlier else fallback


def walk(trades: list[dict], rates: dict, today: str, capital: float = CAPITAL) -> dict:
    """Replay the account from its first rupee (`capital`: Rs 10 lakh). Returns the summary and the per-trade money fields."""
    fallback = (rates[max(rates)] if rates else 94.0)
    tr = sorted(trades, key=lambda d: (d["entry_t"], d.get("rank") if d.get("rank") is not None else 1e9, d["_id"]))
    cash = capital
    live: list[dict] = []
    by_day: dict[str, float] = {}
    by_market: dict[str, dict] = {}
    fields: dict[str, dict] = {}
    n_closed = wins = 0
    gross_win = gross_loss = 0.0
    skipped: dict[str, int] = {}
    over_limit: dict[str, int] = {}
    today_pnl = 0.0

    def realise(p):
        nonlocal cash, n_closed, wins, gross_win, gross_loss, today_pnl
        cash += p["pnl"]
        by_day[p["exit_date"]] = by_day.get(p["exit_date"], 0.0) + p["pnl"]
        n_closed += 1
        wins += p["pnl"] > 0
        gross_win += max(p["pnl"], 0.0)
        gross_loss += max(-p["pnl"], 0.0)
        if p["exit_date"] == today:
            today_pnl += p["pnl"]

    for d in tr:
        keep = []
        for p in live:
            if p["exit_t"] is not None and p["exit_t"] <= d["entry_t"]:
                realise(p)
            else:
                keep.append(p)
        live = keep
        cfg = _money(d)
        rate = _rate(rates, d["date"], fallback) if cfg.ccy == "USD" else 1.0
        q, margin, why = _size(d, cash, sum(p["margin"] for p in live), rate)
        over = None
        if why in OVER_LIMIT:
            q, margin = _size_past_limits(d, cash, rate)
            over, why = why, None
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            fields[d["_id"]] = {"qty": 0, "pnl": 0.0, "skip": why, "rate": rate, "paper_qty": None, "over_limit": None}
            continue
        pnl = round(_pnl(d, q, rate), 2)
        if over:
            over_limit[over] = over_limit.get(over, 0) + 1
            fields[d["_id"]] = {"qty": 0, "pnl": pnl, "skip": None, "rate": rate, "paper_qty": q, "over_limit": over}
        else:
            fields[d["_id"]] = {"qty": q, "pnl": pnl, "skip": None, "rate": rate, "paper_qty": None, "over_limit": None}
        bm = by_market.setdefault(d["mkt"], {"market": LABEL.get(d["mkt"], d["mkt"]), "trades": 0, "pnl": 0.0})
        bm["trades"] += 1
        bm["pnl"] = round(bm["pnl"] + pnl, 2)
        live.append({**d, "pnl": pnl, "qty": q, "margin": margin, "rate": rate})

    unrealised, positions = 0.0, []
    margin_used = exposure = 0.0          # of the positions still open (5x intraday leverage, 2026-11-16)
    for p in sorted(live, key=lambda x: x["entry_t"]):
        if p["exit_t"] is None:
            unrealised += p["pnl"]
            margin_used += p["margin"]
            exposure += p["qty"] * p["entry"] * p["rate"]
            positions.append({"sym": p["sym"], "mkt": LABEL.get(p["mkt"], p["mkt"]), "side": p["side"], "qty": p["qty"], "entry": p["entry"],
                              "stop": p["stop"], "target": p["target"], "last": p["last"], "pnl": p["pnl"], "entry_t": p["entry_t"],
                              "setup": p["setup"], "ccy": MONEY[p["mkt"]].ccy,
                              "value": round(p["qty"] * p["entry"] * p["rate"], 2), "margin": round(p["margin"], 2)})
        else:
            realise(p)
    equity = cash + unrealised
    curve, peak, dd, eq = [], capital, 0.0, capital
    for day in sorted(by_day):
        eq += by_day[day]
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak if peak > 0 else 0.0)
        curve.append([day, round(eq, 2)])
    return {
        "summary": {
            "capital": capital, "equity": round(equity, 2), "realised": round(cash - capital, 2), "unrealised": round(unrealised, 2),
            "return_pct": round(100 * (equity / capital - 1), 3), "closed": n_closed, "open": len(positions), "wins": wins,
            "win_rate": round(100 * wins / n_closed, 1) if n_closed else None,
            "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
            "max_dd_pct": round(100 * dd, 2), "today_pnl": round(today_pnl + unrealised, 2), "skipped": skipped,
            "over_limit": over_limit,
            "by_market": sorted(by_market.values(), key=lambda x: -x["trades"]), "last_trade_t": tr[-1]["entry_t"] if tr else None,
            # The margin account: what the open positions block and are worth, and what is left (realised money).
            "margin_used": round(margin_used, 2), "exposure": round(exposure, 2),
            "available_margin": round(cash - margin_used, 2),
        },
        "positions": positions, "curve": curve, "fields": fields,
    }


def _as_option() -> set:
    """The index markets shown on the real option now (ix_options). A fault there leaves every account as it always was."""
    try:
        import ix_options
        return set(ix_options.markets())
    except Exception:  # noqa: BLE001
        log.exception("index strategies on options")
        return set()


def with_options(trades: list[dict], rates: dict, today: str, capital: float, as_option: set) -> dict:
    """An account with index strategies (ix_options). Two walks: first the records the desk has always kept, at the size they
    have always had - other desks copy those, so nothing about them may change; then the account as it is shown: the option
    records instead of the index ones, and every other trade at the size the first walk gave it. The options' size is written
    as `paper_qty` with `qty` 0, so no real-money desk can ever copy one."""
    opt = [d for d in trades if str(d["mkt"]).endswith("_IXO")]
    first = walk([d for d in trades if not str(d["mkt"]).endswith("_IXO")], rates, today, capital)
    if not as_option:
        return first
    rest = []
    for d in trades:
        f = first["fields"].get(d["_id"])
        q = f and (f["qty"] or f["paper_qty"])
        if q and d["mkt"] not in as_option:
            rest.append({**d, "fixed_qty": q})
    res = walk(rest + [d for d in opt if d["mkt"][:-4] in as_option], rates, today, capital)
    fields = dict(first["fields"])
    for d in opt:
        f = res["fields"].get(d["_id"])
        if f:
            fields[d["_id"]] = {**f, "qty": 0, "paper_qty": f["qty"] or f["paper_qty"], "over_limit": None, "skip": d.get("no_quote") or f["skip"]}
    return {**res, "fields": fields}


def update_accounts(db, ids: list[str] | None = None) -> None:
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    today = datetime.now(IST).date().isoformat()
    T = db.premium_trades
    stamp = datetime.now(timezone.utc)
    as_option = _as_option()
    for a in ([BY_ID[i] for i in ids] if ids else ACCOUNTS):
        trades = list(T.find({"acct": a.id}))
        capital = getattr(_catalog, "ACCOUNT_CAPITAL", {}).get(a.id, CAPITAL)
        if any(d["mkt"] in as_option or str(d["mkt"]).endswith("_IXO") for d in trades):
            res = with_options(trades, rates, today, capital, as_option)
        else:
            res = walk(trades, rates, today, capital)
        ops = []
        for d in trades:
            f = res["fields"].get(d["_id"])
            if f and any(d.get(k) != f[k] for k in f):
                ops.append(UpdateOne({"_id": d["_id"]}, {"$set": f}))
        if ops:
            T.bulk_write(ops, ordered=False)
        doc = {"source": a.source, "name": a.name, "channel": a.channel,
               "markets": [LABEL.get(m, m) for m, _ in a.books], "variants": [v for _, v in a.books], **res["summary"],
               "positions": res["positions"], "curve": res["curve"], "updated_at": stamp}
        elig = [m for m, _ in a.books if _equity_intraday(m)]
        if elig:
            # Indian equity intraday at 5x (2026-11-16): buying power is 5 x the account's realised money, which is
            # what the pools size on; a mixed account's futures and options keep their own margin inside the same money.
            s = res["summary"]
            money = s["capital"] + s["realised"]
            lev = max(_leverage(m) for m in elig)
            doc.update({"leverage": lev, "margin_rate": round(1.0 / lev, 4),
                        "buying_power": round(money * lev, 2),
                        "available_buying_power": round(max(s["available_margin"], 0.0) * lev, 2),
                        "equity_intraday_markets": [LABEL.get(m, m) for m in elig]})
        db.premium_accounts.replace_one({"_id": a.id}, doc, upsert=True)


def note_cycle(db, group: str, ok: bool, seconds: float, info: dict, error: str | None = None) -> None:
    s = {"at": datetime.now(timezone.utc), "ok": ok, "seconds": round(seconds, 1), "info": info, "error": error}
    db.premium_meta.update_one({"_id": "status"}, {"$set": {f"groups.{group}": s, "paper_start": PAPER_START.isoformat(), "capital": CAPITAL,
                                                            "btc_start": datetime.fromtimestamp(BTC_START_T, timezone.utc).isoformat()}},
                               upsert=True)


def signature(db, group: str) -> str | None:
    return (db.premium_meta.find_one({"_id": f"sig_{group}"}) or {}).get("sig")


def set_signature(db, group: str, sig: str) -> None:
    db.premium_meta.update_one({"_id": f"sig_{group}"}, {"$set": {"sig": sig, "t": time.time()}}, upsert=True)
