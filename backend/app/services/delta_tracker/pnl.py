"""P&L for the Delta account and its strategies, the wallet ledger, and the analytics (5 Dec 2026).

ACCOUNT LEVEL (exchange-confirmed: Delta's own ledger and fills)
- realised trading P&L = Delta's `cashflow` transactions (what each reduction of a position realised);
- fees = `commission` transactions (GST included; the GST part from each one's meta); funding = `funding`;
- other trading charges and credits (liquidation fees, rebates, settlement ...) apart; deposits, withdrawals,
  transfers and bonuses are NOT P&L (they show in the ledger only);
- the day's unrealised change is marked to market: for each product, the cash of the day's fills plus the position at
  the day's end at the closing mark, less the position at its start at the opening mark (Delta's mark price at 00:00
  IST from a 30-minute MARK candle; for today, the live mark), less the day's realised P&L. Unrealised P&L made on
  earlier days is never counted again today. Net P&L of a day = realised + fees + funding + other trading charges +
  the unrealised change.
- returns: a day's return = its net P&L / the equity at its start (00:00 IST: the wallet balance then plus the open
  positions' unrealised P&L then, chained back from Delta's figure now). The total chains the days' returns
  (time-weighted), so deposits and withdrawals never count as profit.

STRATEGY LEVEL (the app's records joined to Delta's fills by client order id)
- a trade's exchange-confirmed P&L is the cash of its own fills (entry and exit) less their fees. A trade closed with
  no order of its own (booked here, closed outside, the safety stop) takes its exit from the record: "estimated";
- funding is charged on the netted position, never per trade: each trade is given an ESTIMATED share of every funding
  charge while it was open, in proportion to its signed contracts against the account's position then (exact if each
  trade were its own position); what the trades do not cover stays unallocated;
- an option position of the options desks has a row for each of its legs (Delta nets by contract) and counts as ONE
  trade of its strategy (`whole`); an expiry's price and fee are those of Delta's settlement fill;
- the app's own figure (the record's pnl_usd) is shown beside it. Account and strategy totals differ by the orders no
  trade owns (outside orders, the safety stop, page fixes), funding not allocated, and open trades.
"""

from __future__ import annotations

import asyncio
import logging
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.services.delta_tracker import core, options, recon
from app.services.delta_tracker.core import ZERO, dec, dz, fl, ist_day, now, day_start, next_day, side_word

logger = logging.getLogger("delta_tracker")

TX_KIND = {
    "cashflow": "realised", "commission": "fees", "funding": "funding",
    "liquidation_fee": "other_trading", "commission_rebate": "other_trading", "settlement": "other_trading",
    "fill_appropriation": "other_trading", "revert": "other_trading", "spot_trade": "other_trading",
    "trading_fee_credits_paid_liquidation_fee": "other_trading", "trading_credits_paid": "other_trading",
    "deposit": "flow", "withdrawal": "flow", "withdrawal_cancellation": "flow", "external_deposit": "flow",
    "sub_account_transfer": "flow", "fund_deposit": "flow", "fund_withdrawal": "flow", "fund_wallet_deposit": "flow",
    "fund_wallet_withdrawal": "flow", "conversion": "flow", "credit_line": "flow",
    "referral_bonus": "credit", "raf_bonus": "credit", "promo_credit": "credit", "trading_credits": "credit",
    "trading_credits_forfeited": "credit", "trading_credits_reverted": "credit", "interest_credit": "credit",
    "trading_competition": "credit", "fund_reward": "credit", "trade_farming_reward": "credit",
    "incident_compensation": "credit",
}
TX_WORDS = {"realised": "Realised P&L", "fees": "Trading fees (GST incl.)", "funding": "Funding",
            "other_trading": "Other trading charges", "flow": "Deposits, withdrawals, transfers",
            "credit": "Bonuses and credits", "unknown": "Unclassified"}
TRADING = ("realised", "fees", "funding", "other_trading")
LEVERAGE_DEFAULT = Decimal(10)
TX_FIELDS = {"_id": 1, "us": 1, "at": 1, "type": 1, "amount": 1, "balance": 1, "asset": 1, "product": 1, "gst": 1}
SETTLE_ASSETS = ("USD", "USDT")


def tx_kind(t: str) -> str:
    return TX_KIND.get(str(t or ""), "unknown")


# ── the history dataset (shared, cached) ─────────────────────────────────────────────────────────────────────────

_DS = {"at": 0.0, "data": None, "stamp": None}
_DS_LOCK = asyncio.Lock()
DS_TTL_S = 45.0


def live_marks(snap: dict) -> dict:
    return {s: dec(v.get("mark")) for s, v in (snap.get("tickers") or {}).items() if v.get("mark") is not None}


async def dataset(force: bool = False) -> dict:
    """recon.shared (fills, trades, their join, contract values, the account) plus the wallet ledger, the marks at each
    00:00 IST and the desks' switches; and, made once per load, every day's account P&L and every trade's row."""
    from app.services.delta_tracker import live
    async with _DS_LOCK:
        stamp = core.deletes_stamp()
        if not force and _DS["data"] is not None and now() - _DS["at"] < DS_TTL_S and _DS.get("stamp") == stamp:
            return _DS["data"]
        d = await recon.shared(force)
        database = d["database"]
        txs = [t async for t in database.dtk_tx.find({}, TX_FIELDS).sort("us", 1)]
        marks = [m async for m in database.dtk_marks.find({}, {"_id": 1, "sym": 1, "at": 1, "mark": 1})]
        states = await live.desk_states(database)
        at = now()
        ds = {**d, "txs": txs, "marks": marks, "states": states, "at": at}
        ds["days"] = await asyncio.to_thread(daily, txs, d["fills"], marks, d["cv"], d["snap"]["positions"],
                                             live_marks(d["snap"]), at)
        ds["fshare"], ds["funding_left"] = await asyncio.to_thread(funding_shares, d["join"], txs)
        ds["rows"] = await asyncio.to_thread(trade_rows, d["join"], d["cv"], ds["fshare"], live_marks(d["snap"]), at)
        # the deleted strategies' closed trades, as a day and an amount only: what the account made that no strategy
        # listed here did (tracker_strategies says how much, naming none)
        ds["gone"] = [{"day_closed": r["day_closed"], "net": r["net"]} for r in await asyncio.to_thread(
            trade_rows, d["join"], d["cv"], ds["fshare"], live_marks(d["snap"]), at, True) if r["status"] == "closed"]
        _DS.update(at=now(), data=ds, stamp=stamp)
        return ds


# ── the account, day by day ──────────────────────────────────────────────────────────────────────────────────────


def _series(fills: list[dict]) -> dict[str, dict]:
    """Per product: the times of its fills and the account's position after each, and the position before the first."""
    out: dict[str, dict] = {}
    by: dict[str, list] = defaultdict(list)
    for f in fills:
        if f.get("product"):
            by[f["product"]].append(f)
    for sym, fs in by.items():
        first = fs[0]
        start = (int(first["pos_after"]) - int(first["signed"])) if first.get("pos_after") is not None else None
        ts, ps, pos = [], [], start
        for f in fs:
            pos = int(f["pos_after"]) if f.get("pos_after") is not None else (None if pos is None else pos + int(f["signed"]))
            ts.append(f["at"])
            ps.append(pos)
        out[sym] = {"t": ts, "p": ps, "start": start}
    return out


def _pos_at(s: dict | None, b: float, live_size: int):
    """The account's position in one product at time b (after every fill before b)."""
    if s is None:
        return live_size
    i = bisect_left(s["t"], b)
    return s["p"][i - 1] if i else s["start"]


def daily(txs: list[dict], fills: list[dict], marks: list[dict], cv: dict, live_positions: list[dict],
          marks_now: dict, at: float, first_day: str | None = None) -> list[dict]:
    """One row per IST day (from the first day with data, or `first_day`, to today). Pure: the tests drive it.

    Positions at a boundary come from the copied fills (the account's position after each). Before the first copied
    fill they are known only when no trading transaction is older than it (else the history starts mid-way: those days
    keep their realised P&L, fees and funding, and their unrealised change and net are unavailable). Today's closing
    position is the one after the newest copied fill, so a fill not copied yet never counts without its cash."""
    txs = [t for t in txs if str(t.get("asset") or "USD").upper() in SETTLE_ASSETS]
    if not txs and not fills:
        return []
    today = ist_day(at)
    begin = min([ist_day(t["at"]) for t in txs[:1]] + [ist_day(f["at"]) for f in fills[:1]])
    if first_day and first_day > begin:
        begin = first_day
    if begin > today:
        return []
    days = []
    d = begin
    while d <= today:
        days.append(d)
        d = next_day(d)
    idx = {d: i for i, d in enumerate(days)}
    t_first_fill = fills[0]["at"] if fills else None
    trading_before = any(tx_kind(t["type"]) in TRADING and (t_first_fill is None or t["at"] < t_first_fill) for t in txs)
    known_from = (t_first_fill if t_first_fill is not None else float("inf")) if trading_before else float("-inf")

    def blank():
        return {"realised": ZERO, "fees": ZERO, "funding": ZERO, "other_trading": ZERO, "cash": ZERO, "volume": ZERO,
                "fills": 0}
    rows = [{"day": d, "realised": ZERO, "fees": ZERO, "gst": ZERO, "gst_known": True, "funding": ZERO,
             "funding_paid": ZERO, "funding_received": ZERO, "other_trading": ZERO, "flow_in": ZERO, "flow_out": ZERO,
             "credits": ZERO, "unknown": ZERO, "tx": 0, "fills": 0, "volume_usd": ZERO,
             "by_product": defaultdict(blank)} for d in days]
    bal_end: list[Decimal | None] = [None] * len(days)
    opening: Decimal | None = None
    seen_inside = False
    for t in txs:
        day = ist_day(t["at"])
        i = idx.get(day)
        if i is None:
            if day < begin and t.get("balance") is not None:
                opening = dz(t["balance"])                # the last balance before the first day shown
            continue
        r, amt, k = rows[i], dz(t["amount"]), tx_kind(t["type"])
        r["tx"] += 1
        if not seen_inside:
            seen_inside = True
            if opening is None and t.get("balance") is not None:
                opening = dz(t["balance"]) - amt          # the history's first balance, before its first transaction
        if t.get("balance") is not None:
            bal_end[i] = dz(t["balance"])
        p = t.get("product")
        if k == "realised":
            r["realised"] += amt
        elif k == "fees":
            r["fees"] += amt
            if t.get("gst") is not None:
                r["gst"] += dz(t["gst"])
            else:
                r["gst_known"] = False
        elif k == "funding":
            r["funding"] += amt
            if amt > 0:
                r["funding_received"] += amt
            else:
                r["funding_paid"] += amt
        elif k == "other_trading":
            r["other_trading"] += amt
        elif k == "flow":
            if amt > 0:
                r["flow_in"] += amt
            else:
                r["flow_out"] += amt
        elif k == "credit":
            r["credits"] += amt
        else:
            r["unknown"] += amt
        if p and k in TRADING:
            r["by_product"][p][k] += amt
    for f in fills:
        i = idx.get(ist_day(f["at"]))
        if i is None:
            continue
        r = rows[i]
        r["fills"] += 1
        c = cv.get(f["product"])
        bp = r["by_product"][f["product"]]
        bp["fills"] += 1
        if c is not None:
            n = Decimal(int(f["signed"])) * dz(f["price"]) * c
            bp["cash"] -= n
            bp["volume"] += abs(n)
            r["volume_usd"] += abs(n)
    ser = _series(fills)
    live_size = {p["product"]: int(p["size"]) for p in live_positions}
    mk = {(m["sym"], int(m["at"])): dec(m["mark"]) for m in marks if m.get("mark") is not None}
    products = sorted(set(ser) | set(live_size))
    for i, d in enumerate(days):
        r = rows[i]
        b0, b1 = day_start(d), day_start(next_day(d))
        is_today = d == today
        mtm, ok, why = ZERO, True, None
        if b0 < known_from:
            ok, why = False, "the copied fill history starts later: the positions at 00:00 IST are not known"
        for sym in products:
            s = ser.get(sym)
            p0 = _pos_at(s, b0, live_size.get(sym, 0))
            p1 = _pos_at(s, float("inf") if is_today else b1, live_size.get(sym, 0))
            if not (p0 or p1 or sym in r["by_product"]):
                continue
            bp = r["by_product"][sym]
            c = cv.get(sym)
            m0 = mk.get((sym, int(b0)))
            m1 = marks_now.get(sym) if is_today else mk.get((sym, int(b1)))
            miss = None
            if b0 < known_from:
                miss = "position at 00:00 IST not known"
            elif p0 is None or p1 is None:
                miss = "position not known"
            elif c is None:
                miss = "contract value not known"
            elif p0 and m0 is None:
                miss = "mark at 00:00 IST not read yet"
            elif p1 and m1 is None:
                miss = "closing mark not read yet"
            bp["pos_start"], bp["pos_end"] = p0, p1
            if miss:
                bp["mtm"] = bp["unreal_change"] = bp["net"] = None
                bp["missing"] = miss
                ok = False
                why = why or f"{sym}: {miss}"
                continue
            v = bp["cash"] + (Decimal(p1) * m1 * c if p1 else ZERO) - (Decimal(p0) * m0 * c if p0 else ZERO)
            bp["mtm"] = v
            bp["unreal_change"] = v - bp["realised"]
            bp["net"] = bp["realised"] + bp["fees"] + bp["funding"] + bp["other_trading"] + bp["unreal_change"]
            mtm += v
        r["mtm"] = mtm if ok else None
        r["unreal_change"] = (mtm - r["realised"]) if ok else None
        r["realised_net"] = r["realised"] + r["fees"] + r["funding"] + r["other_trading"]
        r["net"] = (r["realised_net"] + r["unreal_change"]) if ok else None
        r["gross"] = (r["realised"] + r["unreal_change"]) if ok else None
        r["why_missing"] = why
    last = opening
    for i in range(len(days)):
        rows[i]["balance_start"] = last
        if bal_end[i] is not None:
            last = bal_end[i]
        rows[i]["balance_end"] = last
    u_end: Decimal | None = sum((dz(p.get("upnl") if p.get("upnl") is not None else p.get("unrealised_usd"))
                                 for p in live_positions), ZERO)
    for i in range(len(days) - 1, -1, -1):
        r = rows[i]
        r["u_end"] = u_end
        r["u_start"] = None if (u_end is None or r["unreal_change"] is None) else u_end - r["unreal_change"]
        u_end = r["u_start"]
    for r in rows:
        r["equity_start"] = (r["balance_start"] + r["u_start"]) if (r["balance_start"] is not None and r["u_start"] is not None) else None
        r["equity_end"] = (r["balance_end"] + r["u_end"]) if (r["balance_end"] is not None and r["u_end"] is not None) else None
        base = r["equity_start"] if r["equity_start"] is not None else r["balance_start"]
        r["ret_basis"] = "equity at 00:00 IST" if r["equity_start"] is not None else "wallet balance at 00:00 IST"
        r["ret_pct"] = (r["net"] / base * 100) if (r["net"] is not None and base) else None
        r["by_product"] = dict(r["by_product"])
    return rows


def day_out(r: dict) -> dict:
    keys = ("realised", "fees", "gst", "funding", "funding_paid", "funding_received", "other_trading", "flow_in",
            "flow_out", "credits", "unknown", "mtm", "unreal_change", "realised_net", "net", "gross", "balance_start",
            "balance_end", "u_start", "u_end", "equity_start", "equity_end", "ret_pct", "volume_usd")
    out = {"day": r["day"], "tx": r["tx"], "fills": r["fills"], "gst_known": r["gst_known"], "ret_basis": r["ret_basis"],
           "why_missing": r.get("why_missing"), **{k: fl(r.get(k), 8) for k in keys}}
    out["by_product"] = {s: {k: (fl(v, 8) if isinstance(v, Decimal) else v) for k, v in x.items()}
                         for s, x in r["by_product"].items()}
    return out


# ── each trade's own result ──────────────────────────────────────────────────────────────────────────────────────


def funding_shares(j: dict, txs: list[dict]) -> tuple[dict, dict]:
    """Each trade's ESTIMATED share of the funding charged while it was open, and what no trade covered, per product."""
    ser = _series(j["fills"])
    opens: dict[str, list] = defaultdict(list)
    for key, x in j["per"].items():
        if x["entered"] and x["q"] and x["t_open"]:
            end = x["t_close"] if x["t_close"] else (float("inf") if not x["closed"] else x["t_open"])
            opens[x["t"]["product"]].append((x["t_open"], end, x["q"], key))
    share: dict = defaultdict(lambda: ZERO)
    left: dict = defaultdict(lambda: ZERO)
    for t in txs:
        if t.get("type") != "funding" or not t.get("product"):
            continue
        sym, T, F = t["product"], t["at"], dz(t["amount"])
        s = ser.get(sym)
        n = None
        if s is not None:
            i = bisect_right(s["t"], T)
            n = s["p"][i - 1] if i else s["start"]
        if not n:
            left[sym] += F
            continue
        covered = ZERO
        for t0, t1, q, key in opens.get(sym, []):
            if t0 <= T < t1:
                v = F * Decimal(q) / Decimal(n)
                share[key] += v
                covered += v
        left[sym] += F - covered
    return dict(share), dict(left)


def _rr(t: dict, entry: Decimal | None) -> float | None:
    """The planned reward to risk: |target - entry| / |entry - stop| (from the record's own stop and target)."""
    st, tg = dec(t.get("stop")), dec(t.get("target"))
    if entry is None or st is None or tg is None or entry == st:
        return None
    return fl(abs(tg - entry) / abs(entry - st), 3)


def trade_row(key, x: dict, cv: dict, fshare: dict, marks: dict | None, at: float) -> dict:
    """One live trade, exchange-confirmed where Delta's fills allow, the app's own figure beside it."""
    t, q = x["t"], x["q"]
    sym = t.get("product")
    c = cv.get(sym)
    side = int(t["side"])
    contracts = abs(q)
    plan = t.get("plan") or {}
    e_px = x["entry_px"] if x["entry_px"] is not None else dec(t.get("fill"))
    x_px = x["exit_px"] if x["exit_px"] is not None else dec(t.get("exit_price"))
    fees = x["fees"] if x["own"] else dz(t.get("fees") if t.get("fees") is not None else t.get("entry_fee"))
    fund = fshare.get(key)
    if not x["closed"]:
        basis = "open"
    elif x["confirmed"]:
        basis = "confirmed"
    elif x["how"] in ("booked here", "outside", "safety stop"):
        basis = "estimated: " + x["how"]
    else:
        basis = "estimated"
    gross = x["gross"]
    if gross is None and x["closed"] and e_px is not None and x_px is not None and c is not None:
        gross = Decimal(side) * (x_px - e_px) * Decimal(contracts) * c
    net = None if gross is None else gross - fees
    unreal = None
    if not x["closed"] and e_px is not None and c is not None and marks and marks.get(sym) is not None:
        unreal = Decimal(side) * (marks[sym] - e_px) * Decimal(contracts) * c - fees
        if x.get("opt"):                          # a leg may be part closed: its fills' cash, and what is left at the mark
            unreal = (Decimal(x["E"] + x["X"]) * marks[sym]
                      - sum((Decimal(int(f["signed"])) * dz(f["price"]) for f, _k in x["own"]), ZERO)) * c - fees
    margin = dec(plan.get("margin_usd"))
    if (margin is None or margin == 0) and e_px is not None and c is not None:
        margin = e_px * Decimal(contracts) * c / LEVERAGE_DEFAULT
    plan_px = dec(plan.get("price"))
    slip_usd = slip_bps = None
    if plan_px and e_px is not None and x["entry"]:
        slip_bps = Decimal(side) * (e_px - plan_px) / plan_px * 10000
        if c is not None:
            slip_usd = Decimal(side) * (e_px - plan_px) * Decimal(contracts) * c
    app_net = dec(t.get("pnl_usd")) if x["closed"] else None
    t_open, t_close = x["t_open"], x["t_close"]
    held = (t_close - t_open) if (t_open and t_close) else ((at - t_open) if (t_open and not x["closed"]) else None)
    return {
        "kind": "app", "key": f"{key[0]}|{key[1]}", "id": str(t["_id"]), "desk": key[0], "desk_title": core.desk_title(key[0]),
        "strategy": t.get("acct"), "strategy_name": t.get("name"), "mkt": t.get("mkt"), "product": sym,
        "side": side, "direction": side_word(side), "contracts": contracts, "status": t.get("status"),
        "entry_px": fl(e_px, 8), "exit_px": fl(x_px, 8), "entry_at": t_open, "exit_at": t_close, "held_s": held,
        "exit_reason": t.get("close_reason"), "how": x["how"], "basis": basis,
        "source": "This app" if x["how"] in ("own order", "open") else f"This app · exit {x['how']}",
        "gross": fl(gross, 8),
        "entry_fee": fl(x["entry_fee"] if x["own"] else dz(t.get("entry_fee")), 8),
        "exit_fee": fl(x["exit_fee"] if x["own"] else dz(t.get("exit_fee")), 8),
        "gst": fl(x["gst"], 8), "fees": fl(fees, 8), "funding_est": fl(fund, 8),
        "costs": fl(fees - (fund or ZERO), 8), "net": fl(net, 8),
        "net_after_funding": fl(None if net is None else net + (fund or ZERO), 8),
        "app_net": fl(app_net, 8), "diff_vs_app": fl(None if (net is None or app_net is None) else net - app_net, 8),
        "unrealised": fl(unreal, 8), "margin": fl(margin, 8),
        "ret_pct": fl((net / margin * 100) if (net is not None and margin) else None, 4),
        "r": t.get("r"), "rr_planned": _rr(t, e_px), "stop": t.get("stop"), "target": t.get("target"),
        "slippage_usd": fl(slip_usd, 8), "slippage_bps": fl(slip_bps, 3), "plan_px": fl(plan_px, 8),
        "signal_at": t.get("paper_entry_t"), "decided_at": t.get("created_at"),
        "entry_order": (t.get("entry_order") or {}).get("id"), "mfe": None, "mae": None,
        "own_fills": len(x["own"]), "day_closed": ist_day(t_close) if t_close else None,
        "day_opened": ist_day(t_open) if t_open else None,
        **({k: t.get(k) for k in ("copy", "copy_open", "copy_margin", "leg")} if x.get("opt") else {})}


def trade_rows(j: dict, cv: dict, fshare: dict, marks: dict, at: float, deleted: bool = False) -> list[dict]:
    """Every live trade that entered, one row each; those of deleted strategies apart (25 Dec 2026), only when asked for."""
    return [trade_row(key, x, cv, fshare, marks, at) for key, x in j["per"].items()
            if x["entered"] and x["q"] and bool(x["t"].get("deleted")) == deleted]


def whole(rows: list[dict]) -> list[dict]:
    """Rows to count and to rate: an option position of several legs is ONE trade of its strategy (options.whole), every
    other row a trade as it is."""
    out: list[dict] = []
    by_copy: dict[tuple, list] = {}
    for r in rows:
        if r.get("copy"):
            by_copy.setdefault((r["desk"], r["copy"]), []).append(r)
        else:
            out.append(r)
    return out + [options.whole(legs) for legs in by_copy.values()]


KIND_WORDS = {"outside": "Outside this app", "safety": "Safety stop (this app)", "fix": "Page fix (this app)",
              "unknown_app": "This app's id, no trade", "unlinked": "Order not read yet",
              "unattributed": "Order no longer served", "settlement": "Settled by Delta at expiry"}


def outside_rows(j: dict) -> list[dict]:
    """Orders no strategy owns (sent outside this app, this app's safety stop, the page's fixes), one row per order,
    for the trade history. Never assigned to a strategy. An expiry is one only for contracts no trade here held."""
    rows: dict[str, dict] = {}
    for f, k in zip(j["fills"], j["kinds"]):
        if k["kind"] == "app" or k["kind"] == "settlement" and not recon.unowned(j, f):
            continue
        o = rows.setdefault(f.get("order_id") or f["_id"], {
            "kind": k["kind"], "id": f.get("order_id") or f["_id"], "product": f["product"], "side": f["side"],
            "contracts": 0, "notional": ZERO, "fees": ZERO, "entry_at": f["at"], "exit_at": f["at"],
            "source": core.source_text(f.get("o_src") or f.get("src"), f.get("o_ip"), f.get("o_osrc")),
            "role": k.get("role"), "fills": 0, "pos_before": (f["pos_after"] - f["signed"]) if f.get("pos_after") is not None else None,
            "pos_after": f.get("pos_after")})
        o["contracts"] += int(f["size"])
        o["notional"] += Decimal(int(f["size"])) * dz(f["price"])
        o["fees"] += dz(f["fee"])
        o["exit_at"] = f["at"]
        o["fills"] += 1
        o["pos_after"] = f.get("pos_after")
    out = []
    for o in rows.values():
        px = o.pop("notional") / o["contracts"] if o["contracts"] else None
        out.append({**o, "price": fl(px, 8), "fees": fl(o["fees"], 8), "kind_text": KIND_WORDS.get(o["kind"], o["kind"]),
                    "direction": "Buy" if o["side"] == "buy" else "Sell"})
    return sorted(out, key=lambda o: -o["entry_at"])


# ── figures ──────────────────────────────────────────────────────────────────────────────────────────────────────


def _streaks(vals) -> tuple[int, int]:
    best_w = best_l = cur_w = cur_l = 0
    for v in vals:
        if v > 0:
            cur_w, cur_l = cur_w + 1, 0
        elif v < 0:
            cur_l, cur_w = cur_l + 1, 0
        else:
            cur_w = cur_l = 0
        best_w, best_l = max(best_w, cur_w), max(best_l, cur_l)
    return best_w, best_l


def metrics(days: list[dict], closed: list[dict]) -> dict:
    """The performance figures: account days (net P&L, exchange-confirmed) and closed trades (net of fees). Pure."""
    have = [r["net"] for r in days if r["net"] is not None]
    trading_days = [r for r in days if r["fills"] and r["net"] is not None]
    win_days = [r for r in trading_days if r["net"] > 0]
    loss_days = [r for r in trading_days if r["net"] < 0]
    cum = peak = mdd = ZERO
    for v in have:
        cum += v
        peak = max(peak, cum)
        mdd = min(mdd, cum - peak)
    tw = Decimal(1)
    rets = [r["ret_pct"] for r in days if r["ret_pct"] is not None]
    twr_peak, mdd_pct = Decimal(1), ZERO          # the drawdown in %: of the time-weighted index, so flows never count
    for x in rets:
        tw *= (1 + x / 100)
        twr_peak = max(twr_peak, tw)
        mdd_pct = min(mdd_pct, (tw / twr_peak - 1) * 100)
    tn = [dz(t["net"]) for t in sorted(closed, key=lambda t: t["exit_at"] or 0) if t.get("net") is not None]
    wins = [v for v in tn if v > 0]
    losses = [v for v in tn if v < 0]
    gw, gl = sum(wins, ZERO), sum(losses, ZERO)
    fees = sum((r["fees"] for r in days), ZERO)
    funding = sum((r["funding"] for r in days), ZERO)
    other = sum((r["other_trading"] for r in days), ZERO)
    gross_profit = sum((r["gross"] for r in days if r["gross"] is not None and r["gross"] > 0), ZERO)
    net_total = sum(have, ZERO)
    sw, sl = _streaks(tn)
    costs = -(fees + funding + other)
    eq0 = next((r["equity_start"] for r in days if r["equity_start"] is not None), None)
    return {
        "net_total": fl(net_total, 6), "realised_net": fl(sum((r["realised_net"] for r in days), ZERO), 6),
        "return_pct_twr": fl((tw - 1) * 100, 4) if rets else None, "days_with_returns": len(rets),
        "trading_days": len(trading_days), "profitable_days": len(win_days), "losing_days": len(loss_days),
        "daily_win_rate": fl(Decimal(len(win_days)) / len(trading_days) * 100, 2) if trading_days else None,
        "avg_day": fl(sum((r["net"] for r in trading_days), ZERO) / len(trading_days), 6) if trading_days else None,
        "avg_day_ret_pct": fl(sum(rets, ZERO) / len(rets), 4) if rets else None,
        "best_day": fl(max(have), 6) if have else None, "worst_day": fl(min(have), 6) if have else None,
        "trades": len(tn), "wins": len(wins), "losses": len(losses),
        "trade_win_rate": fl(Decimal(len(wins)) / len(tn) * 100, 2) if tn else None,
        "avg_win": fl(gw / len(wins), 6) if wins else None, "avg_loss": fl(gl / len(losses), 6) if losses else None,
        "largest_win": fl(max(wins), 6) if wins else None, "largest_loss": fl(min(losses), 6) if losses else None,
        "win_loss_ratio": fl((gw / len(wins)) / (-gl / len(losses)), 4) if (wins and losses) else None,
        "profit_factor": fl(gw / -gl, 4) if gl else None, "expectancy": fl(sum(tn, ZERO) / len(tn), 6) if tn else None,
        "max_dd": fl(mdd, 6), "max_dd_pct": fl(mdd_pct, 4) if rets else None,
        "current_dd": fl(cum - peak, 6), "recovery_factor": fl(net_total / -mdd, 4) if mdd else None,
        "max_win_streak": sw, "max_loss_streak": sl, "fees": fl(fees, 6), "funding": fl(funding, 6),
        "other_trading": fl(other, 6), "costs": fl(costs, 6), "gross_profit_days": fl(gross_profit, 6),
        "costs_pct_gross_profit": fl(costs / gross_profit * 100, 3) if gross_profit else None,
        "gst": fl(sum((r["gst"] for r in days), ZERO), 6), "gst_known": all(r["gst_known"] for r in days),
        "unavailable_days": sum(1 for r in days if r["net"] is None), "equity_start": fl(eq0, 6)}


METRIC_HELP = {
    "net_total": "Net P&L: realised P&L + fees + funding + other trading charges + the change in unrealised P&L, "
                 "summed over the days in the range (days whose net is unavailable are left out and counted).",
    "realised_net": "Realised P&L after fees, funding and charges (Delta's ledger), with no unrealised change.",
    "return_pct_twr": "Return: the days' returns chained (time-weighted). Each day's return = its net P&L / the equity "
                      "at 00:00 IST. Deposits and withdrawals never count as profit.",
    "trading_days": "Days with at least one fill on Delta.",
    "daily_win_rate": "Profitable trading days / trading days.",
    "avg_day": "Average net P&L of a trading day.",
    "avg_day_ret_pct": "Average of the daily returns.",
    "best_day": "The best day's net P&L.", "worst_day": "The worst day's net P&L.",
    "trades": "Closed real-money trades of this app's strategies in the range (orders not sent by this app are not "
              "trades of a strategy).",
    "trade_win_rate": "Winning closed trades / closed trades (net of fees).",
    "avg_win": "Average net P&L of a winning trade.", "avg_loss": "Average net P&L of a losing trade.",
    "largest_win": "The largest winning trade.", "largest_loss": "The largest losing trade.",
    "win_loss_ratio": "Average win / average loss.",
    "profit_factor": "Gross winning trades / gross losing trades (net of fees). Above 1 makes money.",
    "expectancy": "The average net P&L of a closed trade.",
    "max_dd": "Maximum drawdown: the largest fall of cumulative net P&L from its running peak, in the range.",
    "max_dd_pct": "Maximum drawdown in %: the largest fall of the daily returns chained (time-weighted) from their "
                  "running peak. Deposits and withdrawals never count.",
    "current_dd": "How far cumulative net P&L is below its peak now.",
    "recovery_factor": "Net P&L / maximum drawdown.",
    "max_win_streak": "Most winning trades in a row.", "max_loss_streak": "Most losing trades in a row.",
    "fees": "Delta's trading fees (GST included), from its ledger.",
    "funding": "Funding paid (negative) and received (positive), from Delta's ledger.",
    "costs": "Trading costs: fees + funding paid less received + other charges.",
    "costs_pct_gross_profit": "Trading costs as a share of the profitable days' gross P&L.",
    "gst": "The GST part of the fees (Delta's own figure on each fee).",
    "unavailable_days": "Days whose net P&L cannot be worked out (a position at 00:00 IST or a mark not known).",
}

METHOD = {
    "net": "Net P&L of a day = Delta's realised P&L (cashflow) + fees (commission, GST included) + funding + other "
           "trading charges + the day's change in unrealised P&L (marked to Delta's mark price at 00:00 IST and now).",
    "unrealised": "Unrealised change of a day = for each product, the cash of the day's fills + the position at the day's "
                  "end x its mark - the position at its start x its mark (x the contract value), less the day's realised "
                  "P&L. Unrealised P&L made on earlier days is never counted again.",
    "return": "Daily return = the day's net P&L / the equity at 00:00 IST (wallet balance + open unrealised P&L then; the "
              "wallet balance alone where the unrealised is not known). Total return chains the daily returns "
              "(time-weighted), so deposits and withdrawals never count as profit.",
    "strategy_return": "A strategy's return = its net P&L / the most margin its trades held at one time (the desks' own "
                       "convention); each trade's margin = entry x contracts x contract value / its leverage (10).",
    "confirmed": "Exchange-confirmed = from Delta's fills (prices, sizes, fees) and ledger. App-calculated = the trade "
                 "record's own figure. Estimated = a funding share, or an exit booked with no order.",
    "account_vs_strategy": "The account's P&L includes every order on Delta (outside orders, the safety stop, page fixes, "
                           "the trades of strategies since deleted) and all funding; the strategies' P&L only their own "
                           "trades' fills (funding as an estimated share). The two differ by exactly those.",
    "drawdown": "Drawdown = cumulative net P&L below its running peak, in dollars; in % it is the fall of the daily "
                "returns chained (time-weighted) from their running peak, so deposits and withdrawals never count.",
    "costs": "Trading costs = fees (GST included) + funding paid less received + other trading charges.",
}


# ── one range ────────────────────────────────────────────────────────────────────────────────────────────────────


def _sum(rows, k):
    return sum((r[k] for r in rows if r.get(k) is not None), ZERO)


def _week(day: str) -> str:
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def _agg(ts: list[dict]) -> dict:
    nets = [dz(t["net"]) for t in ts if t.get("net") is not None]
    w = [v for v in nets if v > 0]
    lo = [v for v in nets if v < 0]
    return {"trades": len(ts), "net": fl(sum(nets, ZERO), 6), "wins": len(w), "losses": len(lo),
            "win_pct": fl(Decimal(len(w)) / len(nets) * 100, 2) if nets else None,
            "gross": fl(sum((dz(t["gross"]) for t in ts if t.get("gross") is not None), ZERO), 6),
            "fees": fl(sum((dz(t["fees"]) for t in ts), ZERO), 6),
            "funding_est": fl(sum((dz(t["funding_est"]) for t in ts if t.get("funding_est") is not None), ZERO), 6),
            "app_net": fl(sum((dz(t["app_net"]) for t in ts if t.get("app_net") is not None), ZERO), 6),
            "estimated": sum(1 for t in ts if t["basis"] != "confirmed")}


def analytics(ds: dict, from_day: str, to_day: str) -> dict:
    """Every chart and figure of the P&L Analytics tab for [from_day, to_day] (IST). Pure on the dataset."""
    days = [r for r in ds["days"] if from_day <= r["day"] <= to_day]
    closed = [t for t in whole(ds["rows"]) if t["status"] == "closed" and t["day_closed"]
              and from_day <= t["day_closed"] <= to_day]
    cum, peak, series = ZERO, ZERO, []
    tw, tw_peak = Decimal(1), Decimal(1)              # the time-weighted index: its fall is the drawdown in %
    for r in days:
        v = r["net"] if r["net"] is not None else ZERO
        cum += v
        peak = max(peak, cum)
        if r["ret_pct"] is not None:
            tw *= (1 + r["ret_pct"] / 100)
            tw_peak = max(tw_peak, tw)
        series.append({"day": r["day"], "net": fl(r["net"], 6), "cum": fl(cum, 6), "dd": fl(cum - peak, 6),
                       "dd_pct": fl((tw / tw_peak - 1) * 100, 4), "twr_pct": fl((tw - 1) * 100, 4),
                       "ret_pct": fl(r["ret_pct"], 4), "realised_net": fl(r["realised_net"], 6),
                       "realised": fl(r["realised"], 6), "unreal_change": fl(r["unreal_change"], 6),
                       "gross": fl(r["gross"], 6), "fees": fl(r["fees"], 6), "funding": fl(r["funding"], 6),
                       "other": fl(r["other_trading"], 6), "equity_end": fl(r["equity_end"], 6),
                       "balance_end": fl(r["balance_end"], 6), "fills": r["fills"], "available": r["net"] is not None,
                       "why_missing": r.get("why_missing")})
    weeks, months = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    wk_n, mo_n = defaultdict(int), defaultdict(int)
    for r in days:
        if r["net"] is None:
            continue
        weeks[_week(r["day"])] += r["net"]
        months[r["day"][:7]] += r["net"]
        wk_n[_week(r["day"])] += 1
        mo_n[r["day"][:7]] += 1
    by_prod = defaultdict(lambda: {"realised": ZERO, "fees": ZERO, "funding": ZERO, "other_trading": ZERO,
                                   "unreal_change": ZERO, "known": True, "volume": ZERO, "fills": 0})
    for r in days:
        for s, x in r["by_product"].items():
            b = by_prod[s]
            for k in ("realised", "fees", "funding", "other_trading", "volume"):
                b[k] += x.get(k, ZERO)
            b["fills"] += x.get("fills", 0)
            if x.get("missing"):
                b["known"] = False
            else:
                b["unreal_change"] += x.get("unreal_change") or ZERO
    prod_rows = []
    for s, b in sorted(by_prod.items()):
        rnet = b["realised"] + b["fees"] + b["funding"] + b["other_trading"]
        prod_rows.append({"product": s, "realised": fl(b["realised"], 6), "fees": fl(b["fees"], 6),
                          "funding": fl(b["funding"], 6), "other": fl(b["other_trading"], 6),
                          "unreal_change": fl(b["unreal_change"], 6) if b["known"] else None,
                          "net": fl(rnet + b["unreal_change"], 6) if b["known"] else None, "realised_net": fl(rnet, 6),
                          "volume": fl(b["volume"], 2), "fills": b["fills"]})
    grp = {"strategy": defaultdict(list), "desk": defaultdict(list), "side": defaultdict(list),
           "hour": defaultdict(list), "weekday": defaultdict(list)}
    for t in closed:
        grp["strategy"][(t["desk"], t["strategy"], t["product"])].append(t)
        grp["desk"][t["desk"]].append(t)
        grp["side"][t["direction"]].append(t)
        if t["entry_at"]:
            dt = datetime.fromtimestamp(t["entry_at"], core.IST)
            grp["hour"][dt.hour].append(t)
            grp["weekday"][dt.weekday()].append(t)
    day_week = defaultdict(list)
    for r in days:
        if r["net"] is not None and r["fills"]:
            day_week[date.fromisoformat(r["day"]).weekday()].append(r["net"])
    open_now = sum((dz(p.get("unrealised_usd")) for p in ds["snap"]["positions"]), ZERO)
    return {
        "from": from_day, "to": to_day, "at": ds["at"], "days": [day_out(r) for r in days], "series": series,
        "metrics": metrics(days, closed), "help": METRIC_HELP, "method": METHOD,
        "weeks": [{"week": k, "net": fl(v, 6), "days": wk_n[k]} for k, v in sorted(weeks.items())],
        "months": [{"month": k, "net": fl(v, 6), "days": mo_n[k]} for k, v in sorted(months.items())],
        "by_product": prod_rows,
        "by_strategy": sorted([{"desk": k[0], "desk_title": core.desk_title(k[0]), "strategy": k[1], "product": k[2],
                                **_agg(v)} for k, v in grp["strategy"].items()], key=lambda r: -(r["net"] or 0)),
        "by_desk": [{"desk": k, "desk_title": core.desk_title(k), **_agg(v)} for k, v in sorted(grp["desk"].items())],
        "by_side": [{"side": k, **_agg(v)} for k, v in sorted(grp["side"].items())],
        "by_hour": [{"hour": h, **_agg(grp["hour"].get(h, []))} for h in range(24)],
        "by_weekday_trades": [{"weekday": w, **_agg(grp["weekday"].get(w, []))} for w in range(7)],
        "by_weekday_days": [{"weekday": w, "days": len(day_week.get(w, [])),
                             "net": fl(sum(day_week.get(w, []), ZERO), 6),
                             "avg": fl(sum(day_week[w], ZERO) / len(day_week[w]), 6) if day_week.get(w) else None}
                            for w in range(7)],
        "realised_vs_unrealised": {"realised_net": fl(_sum(days, "realised_net"), 6),
                                   "unreal_change": fl(_sum(days, "unreal_change"), 6), "open_now": fl(open_now, 6)},
        "gross_vs_net": {"gross": fl(_sum(days, "gross"), 6), "net": fl(_sum(days, "net"), 6),
                         "trades_gross": fl(sum((dz(t["gross"]) for t in closed if t.get("gross") is not None), ZERO), 6),
                         "trades_net": fl(sum((dz(t["net"]) for t in closed if t.get("net") is not None), ZERO), 6)},
        "costs": {"fees": fl(_sum(days, "fees"), 6), "gst": fl(_sum(days, "gst"), 6),
                  "fees_ex_gst": fl(_sum(days, "fees") - _sum(days, "gst"), 6),
                  "funding_paid": fl(_sum(days, "funding_paid"), 6),
                  "funding_received": fl(_sum(days, "funding_received"), 6),
                  "other_trading": fl(_sum(days, "other_trading"), 6)},
        "closed_trades": len(closed),
        "coverage": {"first_day": ds["days"][0]["day"] if ds["days"] else None,
                     "days_unavailable": [{"day": r["day"], "why": r.get("why_missing")} for r in days if r["net"] is None]}}


# ── strategies ───────────────────────────────────────────────────────────────────────────────────────────────────


def _peak_margin(ts: list[dict]) -> Decimal:
    ev = []
    for t in ts:
        m = dz(t.get("margin"))
        if t.get("entry_at"):
            ev.append((t["entry_at"], m))
            ev.append((t["exit_at"] if t.get("exit_at") else float("inf"), -m))
    cur = peak = ZERO
    for _t, m in sorted(ev, key=lambda e: (e[0], e[1])):
        cur += m
        peak = max(peak, cur)
    return peak


def worst_sync(statuses) -> str | None:
    """The worst of several contracts' app-against-Delta statuses (None: none open)."""
    order = ("mismatch", "stale", "partial", "pending", "matched")
    return min((s for s in statuses if s in order), key=order.index, default=None)


def strategies(ds: dict, from_day: str | None, to_day: str | None) -> list[dict]:
    """The real-money leaderboard: one row per strategy per desk (the same strategy on two desks is two rows)."""
    from app.services.delta_tracker.live import pick_on
    j, rows, states = ds["join"], whole(ds["rows"]), ds.get("states") or {}
    live_status = {r["product"]: r["status"] for r in ds["snap"].get("recon") or []}
    attempts = defaultdict(lambda: {"sent": 0, "filled": 0, "rejected": 0, "skipped": 0})
    for (desk, _tid), x in j["per"].items():
        t = x["t"]
        if t.get("deleted"):
            continue
        k = (desk, t.get("acct"), t.get("mkt"))
        st = t.get("status")
        reason = str(t.get("reason") or "")
        if st == "skipped":
            attempts[k]["skipped"] += 1
            if "did not fill" in reason or "not filled" in reason:
                attempts[k]["sent"] += 1
        elif st == "error":
            attempts[k]["sent"] += 1
            attempts[k]["rejected"] += 1
        elif t.get("fill") is not None:
            attempts[k]["sent"] += 1
            attempts[k]["filled"] += 1
    groups = defaultdict(list)
    for r in rows:
        groups[(r["desk"], r["strategy"], r["mkt"])].append(r)
    picks = {}
    for dk, d in core.desks().items():
        for p in d.picks:
            picks[(dk, p.acct, p.mkt)] = p
    for dk, st in states.items():                     # an options desk's: listed in its module or added from the page
        for acct, mkt, name in st.get("picks") or []:
            picks[(dk, acct, mkt)] = SimpleNamespace(acct=acct, mkt=mkt, name=name, product=options.word(dk))
    out = []
    for k in set(groups) | set(attempts) | set(picks):
        desk, acct, mkt = k
        ts = groups.get(k, [])
        in_range = [t for t in ts if (from_day is None or (t["day_closed"] or "9999") >= from_day)
                    and (to_day is None or (t["day_opened"] or "") <= to_day)]
        closed = [t for t in in_range if t["status"] == "closed" and t.get("net") is not None and t["day_closed"]
                  and (from_day is None or t["day_closed"] >= from_day) and (to_day is None or t["day_closed"] <= to_day)]
        opens = [t for t in ts if t["status"] != "closed"]
        nets = [dz(t["net"]) for t in sorted(closed, key=lambda t: t["exit_at"] or 0)]
        w = [v for v in nets if v > 0]
        lo = [v for v in nets if v < 0]
        cum = peak = mdd = ZERO
        for v in nets:
            cum += v
            peak = max(peak, cum)
            mdd = min(mdd, cum - peak)
        per_day = defaultdict(lambda: ZERO)
        for t in closed:
            per_day[t["day_closed"]] += dz(t["net"])
        pm = _peak_margin(in_range)
        st = states.get(desk) or {}
        p = picks.get(k)
        product = (p.product if p else None) or (ts[0]["product"] if ts else None)
        a = attempts.get(k, {"sent": 0, "filled": 0, "rejected": 0, "skipped": 0})
        slips = [dz(t["slippage_bps"]) for t in in_range if t.get("slippage_bps") is not None]
        fund = sum((dz(t["funding_est"]) for t in closed if t.get("funding_est") is not None), ZERO)
        net = sum(nets, ZERO)
        unreal = sum((dz(t["unrealised"]) for t in opens if t.get("unrealised") is not None), ZERO)
        if p is None:
            status = "removed"
        elif st.get("mode") != "live":
            status = "desk off"
        else:
            status = "on" if pick_on(st, acct, mkt) else "off"
        out.append({
            "key": f"{desk}|{acct}|{mkt}", "desk": desk, "desk_title": core.desk_title(desk), "strategy": acct,
            "strategy_name": (p.name if p else None) or (ts[0]["strategy_name"] if ts else None), "mkt": mkt,
            "product": product, "picked": p is not None, "status": status, "desk_mode": st.get("mode"),
            "contracts_open": sum(t.get("contracts_held", t["side"] * t["contracts"]) for t in opens),
            "contracts_traded": sum(t["contracts"] for t in in_range),
            "margin_open": fl(sum((dz(t["margin"]) for t in opens), ZERO), 6), "margin_peak": fl(pm, 6),
            "trades": len(in_range), "open": len(opens), "closed": len(closed), "wins": len(w), "losses": len(lo),
            "win_pct": fl(Decimal(len(w)) / len(nets) * 100, 2) if nets else None,
            "gross": fl(sum((dz(t["gross"]) for t in closed if t.get("gross") is not None), ZERO), 6),
            "fees": fl(sum((dz(t["fees"]) for t in closed), ZERO), 6), "funding_est": fl(fund, 6),
            "net": fl(net, 6), "net_after_funding": fl(net + fund, 6), "unrealised": fl(unreal, 6),
            "total": fl(net + fund + unreal, 6),
            "app_net": fl(sum((dz(t["app_net"]) for t in closed if t.get("app_net") is not None), ZERO), 6),
            "ret_pct": fl(net / pm * 100, 4) if pm else None, "days": len(per_day),
            "avg_day": fl(net / len(per_day), 6) if per_day else None,
            "avg_day_ret_pct": fl(net / len(per_day) / pm * 100, 4) if (per_day and pm) else None,
            "pf": fl(sum(w, ZERO) / -sum(lo, ZERO), 4) if lo else None, "max_dd": fl(mdd, 6),
            "exec_rate": fl(Decimal(a["filled"]) / a["sent"] * 100, 2) if a["sent"] else None,
            "sent": a["sent"], "filled": a["filled"], "rejected": a["rejected"], "skipped": a["skipped"],
            "slippage_bps": fl(sum(slips, ZERO) / len(slips), 3) if slips else None,
            "estimated": sum(1 for t in closed if t["basis"] != "confirmed"),
            "recon": worst_sync(live_status.get(s) for t in opens for s in t["products_open"]) if st.get("opt")
            else live_status.get(product) if product else None})
    out.sort(key=lambda r: (-(r["net"] or 0), r["desk"], r["strategy"] or ""))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


# ── the wallet ledger ────────────────────────────────────────────────────────────────────────────────────────────


def ledger_summary(txs: list[dict], from_ts: float, to_ts: float, asset: str = "USD") -> dict:
    """For [from_ts, to_ts): the opening and closing balance, credits, debits, totals per type and per kind, and the
    balance chain checked transaction by transaction (each balance = the one before + its amount). Pure."""
    mine = [t for t in txs if str(t.get("asset") or asset).upper() == asset]
    before = [t for t in mine if t["at"] < from_ts and t.get("balance") is not None]
    inside = [t for t in mine if from_ts <= t["at"] < to_ts]
    if before:
        opening = dz(before[-1]["balance"])
    elif inside and inside[0].get("balance") is not None:
        opening = dz(inside[0]["balance"]) - dz(inside[0]["amount"])
    else:
        opening = None
    breaks, prev = [], opening
    for t in inside:
        b, a = dec(t.get("balance")), dz(t["amount"])
        if prev is not None and b is not None and abs(prev + a - b) > Decimal("0.00000001"):
            breaks.append({"at": t["at"], "id": t["_id"], "type": t["type"], "expected": fl(prev + a),
                           "balance": fl(b), "gap": fl(b - prev - a)})
        if b is not None:
            prev = b
    per = defaultdict(lambda: {"credits": ZERO, "debits": ZERO, "n": 0})
    by_kind = defaultdict(lambda: ZERO)
    credits = debits = ZERO
    for t in inside:
        a = dz(t["amount"])
        x = per[t["type"]]
        x["n"] += 1
        if a > 0:
            x["credits"] += a
            credits += a
        else:
            x["debits"] += a
            debits += a
        by_kind[tx_kind(t["type"])] += a
    total = credits + debits
    closing = prev if inside else opening
    trading = sum((by_kind.get(k, ZERO) for k in TRADING), ZERO)
    excluded = by_kind.get("flow", ZERO) + by_kind.get("credit", ZERO) + by_kind.get("unknown", ZERO)
    return {
        "asset": asset, "opening": fl(opening), "closing": fl(closing), "credits": fl(credits), "debits": fl(debits),
        "net": fl(total), "n": len(inside),
        "checks": {"opening_plus_net": fl(opening + total) if opening is not None else None,
                   "matches_closing": (opening is not None and closing is not None
                                       and abs(opening + total - closing) < Decimal("0.0000001")),
                   "chain_breaks": breaks[:50], "chain_breaks_n": len(breaks),
                   "trading_plus_excluded": fl(trading + excluded),
                   "equals_net": abs(trading + excluded - total) < Decimal("0.0000001")},
        "by_type": [{"type": k, "kind": tx_kind(k), "credits": fl(v["credits"]), "debits": fl(v["debits"]),
                     "net": fl(v["credits"] + v["debits"]), "n": v["n"]} for k, v in sorted(per.items())],
        "by_kind": [{"kind": k, "label": TX_WORDS.get(k, k), "amount": fl(v), "in_pnl": k in TRADING}
                    for k, v in sorted(by_kind.items())],
        "trading_pnl": fl(trading), "excluded_from_pnl": fl(excluded),
        "first_tx_at": mine[0]["at"] if mine else None, "last_tx_at": mine[-1]["at"] if mine else None}


def tx_out(t: dict) -> dict:
    return {"id": t["_id"], "at": t["at"], "type": t["type"], "kind": tx_kind(t["type"]),
            "kind_text": TX_WORDS.get(tx_kind(t["type"])), "amount": t.get("amount"), "balance": t.get("balance"),
            "asset": t.get("asset"), "product": t.get("product"), "fill": t.get("fill"), "gst": t.get("gst"),
            "ex_gst": t.get("ex_gst"), "entry_px": t.get("entry_px"), "exit_px": t.get("exit_px"), "pos": t.get("pos"),
            "meta": t.get("meta"), "in_pnl": tx_kind(t["type"]) in TRADING}


# ── the overview's money figures ─────────────────────────────────────────────────────────────────────────────────


def period_sums(days: list[dict], today: str) -> dict:
    """Today, yesterday, this week (Monday on), this month, lifetime: net P&L and its parts. A period with a day whose
    net is unavailable says so (net_partial, days_unavailable)."""
    d0 = date.fromisoformat(today)
    spans = {"today": (today, today), "yesterday": ((d0 - timedelta(days=1)).isoformat(),) * 2,
             "week": ((d0 - timedelta(days=d0.weekday())).isoformat(), today),
             "month": (d0.replace(day=1).isoformat(), today), "lifetime": ("0000-00-00", today)}
    out = {}
    for name, (a, b) in spans.items():
        rs = [r for r in days if a <= r["day"] <= b]
        miss = [r["day"] for r in rs if r["net"] is None]
        net = _sum(rs, "net")
        rets = [r["ret_pct"] for r in rs if r["ret_pct"] is not None]
        tw = Decimal(1)
        for x in rets:
            tw *= (1 + x / 100)
        out[name] = {"from": a if name != "lifetime" else (days[0]["day"] if days else None), "to": b,
                     "net": None if (miss and len(miss) == len(rs)) else fl(net, 6),
                     "net_partial": bool(miss), "days_unavailable": len(miss),
                     "realised": fl(_sum(rs, "realised"), 6), "fees": fl(_sum(rs, "fees"), 6),
                     "gst": fl(_sum(rs, "gst"), 6), "funding": fl(_sum(rs, "funding"), 6),
                     "funding_paid": fl(_sum(rs, "funding_paid"), 6),
                     "funding_received": fl(_sum(rs, "funding_received"), 6),
                     "other": fl(_sum(rs, "other_trading"), 6),
                     "unreal_change": None if miss and len(miss) == len(rs) else fl(_sum(rs, "unreal_change"), 6),
                     "realised_net": fl(_sum(rs, "realised_net"), 6),
                     "flows": fl(_sum(rs, "flow_in") + _sum(rs, "flow_out"), 6),
                     "ret_pct": fl((tw - 1) * 100, 4) if rets else None,
                     "ret_basis": (rs[0]["ret_basis"] if len(rs) == 1 else "daily returns chained (time-weighted)")
                     if rets else None}
    return out
