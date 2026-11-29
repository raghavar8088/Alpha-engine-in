"""Top-10 paper books on six more desks (2026-10-27).

The owner asked for Rs 2 lakh and Rs 10 lakh paper accounts on the top 10 of each strategy desk's
leaderboard, as was done for Intraday Stocks the day before (live_intraday_engine.TOP10_PICKS for the
Tournament, pattern_books_engine.TOP10_PICKS for Patterns). Those live in their own desks' modules.
These six share one engine:

    zero-hero      Zero Hero Trades                         expiry-day deep-OTM index options, bought
    nifty-scalp    NIFTY 50 Option Scalping                 near-expiry NIFTY options, bought
    prelive        Index Option Buying (NIFTY 50 tournament) ATM NIFTY options, bought
    stock-buying   Stock Pre-Live · Buying                  stock options, bought
    stock-selling  Stock Pre-Live · Selling                 stock option credit spreads, sold
    commodity      Commodity Trading                        MCX futures, both sides

Index Option Selling's two are books in selling_paper_books, whose structure and margin rules they
need. Gold Desk and Indian Index Intraday have none: Gold's board is its nine-template pre-registered
forward test (H1), and Index Intraday has no strategy running to copy.

THE SAME RULES AS THE INTRADAY STOCKS TOP-10 BOOKS
- The ten are FROZEN as ranked when picked (strategy_rank, the board the owner looked at); they are
  not re-picked as ranks move. Each keeps its rank, score, trades and net return a trade at the pick.
- The books COPY the desk's own trades of those ten - its entry and exit, at its prices - and never
  re-scan or call a broker. Signals from the desk's other strategies are not offered.
- One account per book: at most `max_open` positions (5; Zero Hero 10, its desk's own 10%-a-trade
  cap), each up to capital / max_open; WHOLE lots; never two positions in one contract (one stock /
  one commodity on the stock and MCX desks); a position ties up what a real account would: the
  premium for a bought option, the spread's maximum loss for a sold spread, the broker's measured
  margin for an MCX future.
- Costs are charged on the BOOK's quantity at Angel One's rate card (options; MCX).
- A book starts when it first runs and never backfills. Replay, sizing, slots and the rewind that
  keeps slots, cash and one-contract honest on the trades' own clock are live_intraday_mirror.plan_book.

The stock desks' books skip an entry made on its own contract's expiry day: the Stock Pre-Live audit
(2026-10-07) found the buying desk's record was mostly contracts bought and closed minutes apart on
their expiry day, and the selling books skip the same. Zero Hero is the opposite - it trades only on
expiry day, so nothing is skipped there.

PICKED BOOKS (2026-11-16). A desk may also carry books on strategies the OWNER picked by hand, beside
its two Top-10 books (PICKED_BOOKS). One is "Premium Strategy" on NIFTY 50 Option Scalping, in a
Rs 2 lakh and a Rs 50,000 account. Each runs the same copy and rules as above with its own roster,
capital and slots: one slot per strategy, each up to capital / slots.

RANK-BAND AND PAPER-BOOK TOP-4 ACCOUNTS (2026-11-17). Also on NIFTY 50 Option Scalping, as picked books:
twenty accounts on the desk's Rank bands 1-5 ... 46-50 (each band in a Rs 2 lakh and a Rs 10 lakh account,
five slots) and eight on the Paper book's top 4 (each strategy alone in a Rs 2 lakh and a Rs 10 lakh
account, one slot, sized all-in as the desk sizes a strategy). A picked book's `group` gathers them into
one overview (`accounts()`, GET /api/top10-books/{desk}/accounts?group=).

TOP 25, EACH ON ITS OWN Rs 2 LAKH (2026-11-18). Also on NIFTY 50 Option Scalping: the desk's Rank 1-25 as
the board stood at 22:59 IST on 18 Nov 2026, each strategy alone in a Rs 2 lakh account (one slot, sized
all-in as the desk sizes a strategy), shown in five sets of five (Top 1-5, 6-10 ... 21-25), group
"top25-each". The 17 Nov books keep their picks; a changed roster is a new book.

PRIME PREMIUM STRATEGIES (2026-11-18). The Paper book's top two by Rank (Round Number Break 5m, TTM Squeeze
Release 4h) together in a Rs 2 lakh and a Rs 10 lakh account (prime2L, prime10L): one account, a slot each,
each up to half of it - the same shape as the Premium Strategy books.

READY TO LIVE STRATEGIES (2026-11-29). Also on NIFTY 50 Option Scalping: fifteen strategies the owner picked off
this page's paper accounts, each trading Rs 50,000 of its own (ready1_50k ... ready15_50k, group "ready-live":
one strategy, one slot, up to Rs 50,000 a trade). The page shows the fifteen as one account, "Ready to live
strategies"; group_positions() lists the positions of all fifteen together.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from app.core.db import db
from app.services.book_reset import naive_utc
from app.services.live_intraday_mirror import pending_since, plan_book

logger = logging.getLogger("top10_books")

IST = timezone(timedelta(hours=5, minutes=30))
POSITIONS = db["top10_book_positions"]
SCORES = db["top10_book_scores"]
STATE = db["top10_book_state"]
EQUITY = db["top10_book_equity"]
SOURCE_TAG = "top10"
BOOK_CAPITAL: dict[str, float] = {
    "top2L": float(os.getenv("TOP10_CAPITAL_2L", "200000")),
    "top10L": float(os.getenv("TOP10_CAPITAL_10L", "1000000")),
}
BOOKS = list(BOOK_CAPITAL)
BOOK_LABEL = {"top2L": "Top 10 Paper Trade · ₹2 lakh", "top10L": "Top 10 Paper Trade · ₹10 lakh"}
SKIP_REASONS = ("full", "symbol_held", "price_above_cap", "no_cash", "expiry_day")
ENABLED = os.getenv("TOP10_BOOKS_ENABLED", "1").lower() not in ("0", "false", "")
# How far back a pass reads the desk. Every pass decides all it sees, so only a backend that was
# down this long could miss a trade; the window keeps a pass from re-reading weeks of trades.
LOOKBACK = timedelta(days=int(os.getenv("TOP10_LOOKBACK_DAYS", "10")))
PICKED_AT = "2026-10-27T00:10:00+05:30"      # every board read after the 26 Oct close


@dataclass
class Fees:
    total: float
    parts: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {**{k: round(v, 2) for k, v in self.parts.items()}, "total": round(self.total, 2)}


def _fees_of(fb) -> Fees:
    """angel_fees.FeeBreakdown or an option_fees dict -> Fees."""
    if isinstance(fb, dict):
        return Fees(float(fb.get("total") or 0.0), {k: float(v) for k, v in fb.items()
                                                    if k != "total" and isinstance(v, (int, float))})
    d = fb.as_dict() if hasattr(fb, "as_dict") else {}
    return Fees(float(getattr(fb, "total", d.get("total", 0.0)) or 0.0),
                {k: float(v) for k, v in d.items() if k not in ("total", "product") and isinstance(v, (int, float))})


@dataclass(frozen=True)
class Pick:
    key: str
    rank: int
    score: float | None       # its Rank score at the pick; None where the pick was not by Rank
    trades: int
    bp: float | None          # net return a trade, basis points of what it deployed
    name: str
    net: float | None = None  # its net P&L on the desk at the pick, in the desk's own sizing


@dataclass
class Desk:
    key: str
    label: str
    route: str
    instrument: str
    cost_basis: str
    picks: tuple[Pick, ...]
    load: Callable[[datetime, set, list], Awaitable[list[dict]]]
    pnl: Callable[[dict, int], tuple[float, Fees]]
    mark: Callable[[dict, int], float | None]
    max_open: int = 5
    skip_expiry_day: bool = False
    board: str = ""               # what the picks were ranked on
    notes: tuple[str, ...] = ()

    @property
    def roster(self) -> tuple[str, ...]:
        return tuple(p.key for p in self.picks)


# -- time ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(v) -> datetime | None:
    """Naive UTC from a datetime (naive = UTC, as Mongo returns them) or an ISO string."""
    if v is None:
        return None
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    return naive_utc(v)


def _ist_day(v) -> str | None:
    d = _dt(v)
    return (d + timedelta(hours=5, minutes=30)).date().isoformat() if d else None


def _f(v, default: float = 0.0) -> float:
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


# -- bought options (Zero Hero, NIFTY scalp, the NIFTY tournament, stock buying) ----------


def _option_parent(*, pid: str, key: str, name: str, symbol: str, label: str, lot_size: int,
                   entry: float, exit_px: float | None, ltp: float | None, opened_at, closed_at,
                   status: str, expiry: str | None, opened_on: str | None = None,
                   closed_on: str | None = None, exit_reason: str | None = None) -> dict:
    closed = status == "CLOSED" and exit_px is not None
    return {
        "position_id": pid, "key": key, "strategy_id": key, "strategy_name": name,
        "symbol": symbol, "label": label, "side": "BUY", "lot_size": int(lot_size or 1),
        "opened_at": _dt(opened_at), "closed_at": _dt(closed_at) if closed else None,
        "opened_on": opened_on or _ist_day(opened_at),
        "closed_on": (closed_on or _ist_day(closed_at)) if closed else None,
        "status": "CLOSED" if closed else "OPEN",
        "entry_price": round(entry * int(lot_size or 1), 4),     # what one lot costs the book
        "exit_price": exit_px if closed else None,
        "px_entry": entry, "px_exit": exit_px if closed else None, "px_ltp": ltp,
        "expiry": expiry, "exit_reason": exit_reason,
    }


def _on(day):
    """A stored ISO day as the date Angel's rate schedules take (None: today's rates)."""
    try:
        return datetime.fromisoformat(str(day)[:10]).date() if day else None
    except ValueError:
        return None


def _bought_option_pnl(p: dict, lots: int) -> tuple[float, Fees]:
    from app.services.angel_fees import option_round_trip
    gross = (p["px_exit"] - p["px_entry"]) * p["lot_size"] * lots
    fb = option_round_trip(p["px_entry"], max(p["px_exit"], 0.0), lots, p["lot_size"], on=_on(p.get("closed_on")))
    return round(gross, 2), _fees_of(fb)


def _bought_option_mark(p: dict, lots: int) -> float | None:
    if p.get("px_ltp") is None:
        return None
    return round((_f(p["px_ltp"]) - p["px_entry"]) * p["lot_size"] * lots, 2)


def _zero_hero_parent(p: dict) -> dict | None:
    if not p.get("entry_premium") or not p.get("lot_size"):
        return None
    return _option_parent(
            pid=p["position_id"], key=p["strategy_id"], name=p.get("strategy_name") or p["strategy_id"],
            symbol=str(p.get("token") or p.get("angel_tradingsymbol")), label=p.get("angel_tradingsymbol") or "",
            lot_size=int(p["lot_size"]), entry=_f(p["entry_premium"]),
            exit_px=None if p.get("exit_premium") is None else _f(p["exit_premium"]),
            ltp=p.get("ltp"), opened_at=p.get("opened_at"), closed_at=p.get("closed_at"),
            status=p.get("status") or "OPEN", expiry=p.get("expiry"), opened_on=p.get("session"),
            exit_reason=p.get("exit_reason"))


def _nifty_scalp_parent(p: dict) -> dict | None:
    if not p.get("entry_premium") or not p.get("lot_size"):
        return None
    return _option_parent(
            pid=p["position_id"], key=p["strategy_id"], name=p.get("strategy_name") or p["strategy_id"],
            symbol=str(p.get("angel_token") or p.get("symbol")), label=p.get("symbol") or "",
            lot_size=int(p["lot_size"]), entry=_f(p["entry_premium"]),
            exit_px=None if p.get("exit_premium") is None else _f(p["exit_premium"]),
            ltp=p.get("ltp"), opened_at=p.get("opened_at"), closed_at=p.get("closed_at"),
            status=p.get("status") or "OPEN", expiry=p.get("expiry"), opened_on=p.get("opened_on"),
            closed_on=p.get("closed_on"), exit_reason=p.get("exit_reason"))


def _by_strategy(coll_name: str, normalize):
    """A loader for a desk with one positions collection keyed by strategy_id."""
    async def load(since: datetime, keys: set, pointed: list) -> list[dict]:
        q = {"strategy_id": {"$in": list(keys)}, "$or": [{"opened_at": {"$gte": since}},
                                                           {"position_id": {"$in": pointed}}]}
        out = []
        async for p in db[coll_name].find(q):
            x = normalize(p)
            if x is not None:
                out.append(x)
        return out
    return load


def _prelive_prices(t: dict) -> tuple[float, float | None]:
    """The tournament's REAL-MONEY prices - what its Rank is computed on: bought at the ask, sold
    at the bid (from the order book; an estimated half-spread where the book was not recorded)."""
    from app.services import prelive_stats as ps
    hs = lambda p: max(0.05, p * ps.EST_HALF_SPREAD_PCT)  # noqa: E731
    e = _f(t.get("real_entry")) or _f(t.get("entry_ask")) or (_f(t.get("entry_premium")) + hs(_f(t.get("entry_premium"))))
    x = None
    if t.get("exit_premium") is not None or t.get("real_exit") is not None:
        x = _f(t.get("real_exit")) or _f(t.get("exit_bid")) or max(0.05, _f(t.get("exit_premium")) - hs(_f(t.get("exit_premium"))))
    return e, x


async def _load_prelive(since: datetime, keys: set, pointed: list) -> list[dict]:
    """Open positions from prelive_positions, closed ones from prelive_trades (one row per closed
    trade, written by the prelive-service daemon). The two are the same trade when key and entry
    time agree, so that pair is the parent's id."""
    from app.services import prelive_stats as ps
    out: dict[str, dict] = {}
    since_iso = since.replace(tzinfo=timezone.utc).isoformat()

    def build(t: dict, closed: bool) -> dict | None:
        key, ets = t.get("key"), _dt(t.get("entry_ts") or t.get("opened_at"))
        if not key or ets is None or not t.get("entry_premium"):
            return None
        # An open position keeps its entry time as an ISO string (microseconds), the closed trade as a
        # Mongo date (milliseconds): the id that pairs them is cut to the millisecond.
        ets = ets.replace(microsecond=(ets.microsecond // 1000) * 1000)
        e, x = _prelive_prices(t)
        lot = int(t.get("lot_size") or ps.LOT_NOW)
        ltp = t.get("mark") if t.get("mark") is not None else t.get("ltp")
        return _option_parent(
            pid=f"{key}|{ets.isoformat()}", key=key, name=key,
            symbol=str(t.get("security_id") or f"{t.get('strike')}{t.get('option_type')}"),
            label=f"NIFTY {int(_f(t.get('strike')))} {t.get('option_type') or ''} {t.get('expiry') or ''}".strip(),
            lot_size=lot, entry=e, exit_px=x if closed else None,
            ltp=None if ltp is None else _f(ltp), opened_at=ets,
            closed_at=t.get("exit_ts") if closed else None,
            status="CLOSED" if closed else "OPEN", expiry=t.get("expiry"),
            opened_on=t.get("session") or _ist_day(ets), exit_reason=t.get("exit_reason"))

    for coll, closed in ((db["prelive_trades"], True), (db["prelive_positions"], False)):
        q = {"key": {"$in": list(keys)}, "$or": [{"entry_ts": {"$gte": since}}, {"entry_ts": {"$gte": since_iso}}]}
        async for t in coll.find(q):
            p = build(t, closed)
            if p is not None and (closed or p["position_id"] not in out):
                out[p["position_id"]] = p
    if pointed:                                  # an open book row whose parent fell out of the window
        missing = [i for i in pointed if i not in out]
        for pid in missing:
            key, _, ets = pid.partition("|")
            t0 = _dt(ets)
            t = None
            if t0 is not None:
                t = await db["prelive_trades"].find_one(
                    {"key": key, "entry_ts": {"$gte": t0, "$lt": t0 + timedelta(milliseconds=1)}})
            t = t or await db["prelive_positions"].find_one({"key": key})
            if t:
                p = build(t, t.get("exit_ts") is not None)
                if p:
                    out[pid] = p
    return list(out.values())


def _stock_parent(p: dict) -> dict | None:
    side = p.get("side")
    if side not in ("buying", "selling"):
        return None
    lots, lot_size = int(p.get("lots") or 1), int(p.get("lot_size") or 0)
    if not lot_size or not p.get("entry_premium"):
        return None
    status = p.get("status") or "OPEN"
    x = None if p.get("exit_premium") is None else _f(p["exit_premium"])
    base = _option_parent(
        pid=p["position_id"], key=p["strategy_id"], name=p.get("strategy_name") or p["strategy_id"],
        # one stock at a time, as the Intraday Stocks books
        symbol=p.get("symbol") or str(p.get("short_token")), label=p.get("angel_tradingsymbol") or "",
        lot_size=lot_size, entry=_f(p["entry_premium"]), exit_px=x, ltp=p.get("ltp"),
        opened_at=p.get("opened_at"), closed_at=p.get("closed_at"), status=status,
        expiry=p.get("expiry"), opened_on=p.get("opened_on"), exit_reason=p.get("exit_reason"))
    if side == "selling":
        base["side"] = "SELL"
        base["label"] = f"{p.get('angel_tradingsymbol') or ''} · {p.get('structure') or ''}".strip(" ·")
        base["max_loss_per_lot"] = _f(p.get("capital_deployed")) / max(lots, 1)
        base["entry_price"] = round(base["max_loss_per_lot"], 4)      # the margin one lot reserves
        base["px_wing"] = _f(p.get("entry_wing_premium"))
    return base


def _stock_loader(side: str):
    async def load(since: datetime, keys: set, pointed: list) -> list[dict]:
        q = {"side": side, "strategy_id": {"$in": list(keys)},
             "$or": [{"opened_at": {"$gte": since}}, {"position_id": {"$in": pointed}}]}
        out = []
        async for p in db["stock_desk_positions"].find(q):
            x = _stock_parent(p)
            if x is not None:
                out.append(x)
        return out
    return load


def _sold_spread_pnl(p: dict, lots: int) -> tuple[float, Fees]:
    """The desk's own record counts only the SOLD leg's premium (it does not record the protective
    wing's exit), so the books do too; the wing's buy and its sale at zero are charged.

    Angel's option card is written buy-then-sell, so the short leg passes its buy-back as the buy
    and its sale as the sell (STT on the sale, stamp duty on the buy-back); a buy-back of nothing
    is floored at one tick so the leg is still charged."""
    from app.services.angel_fees import option_round_trip
    gross = (p["px_entry"] - p["px_exit"]) * p["lot_size"] * lots
    short = _fees_of(option_round_trip(max(p["px_exit"], 0.05), p["px_entry"], lots, p["lot_size"],
                                       on=_on(p.get("closed_on"))))
    wing = _fees_of(option_round_trip(p.get("px_wing") or 0.05, 0.0, lots, p["lot_size"],
                                      on=_on(p.get("closed_on")))) if (p.get("px_wing") or 0) > 0 else Fees(0.0)
    parts = {k: short.parts.get(k, 0.0) + wing.parts.get(k, 0.0) for k in set(short.parts) | set(wing.parts)}
    return round(gross, 2), Fees(short.total + wing.total, parts)


def _sold_spread_mark(p: dict, lots: int) -> float | None:
    if p.get("px_ltp") is None:
        return None
    return round((p["px_entry"] - _f(p["px_ltp"])) * p["lot_size"] * lots, 2)


# -- MCX futures (Commodity Trading) --------------------------------------------------------


def _commodity_parent(p: dict) -> dict | None:
    from app.services.commodity_positions import margin_pct_for, multiplier
    sym = p.get("symbol")
    entry = _f(p.get("entry_touch")) or _f(p.get("entry_price"))
    if not sym or entry <= 0:
        return None
    try:
        mult = int(multiplier(sym) or 0)
        margin_rate = float(margin_pct_for(sym))
    except Exception:  # noqa: BLE001 - a contract the shared specs do not know is skipped
        return None
    if mult <= 0 or margin_rate <= 0:
        return None
    real = p.get("real") or {}
    status = p.get("status") or "OPEN"
    x = _f(real.get("exit")) or (None if p.get("exit_price") is None else _f(p["exit_price"]))
    closed = status == "CLOSED" and x is not None
    inst = p.get("instrument") or {}
    return {
        "position_id": p["position_id"], "key": p["strategy_id"], "strategy_id": p["strategy_id"],
        "strategy_name": p.get("strategy_name") or p["strategy_id"],
        "symbol": sym,                              # one commodity at a time
        "label": inst.get("symbol") or p.get("display_name") or sym,
        "side": p.get("side") or "BUY", "lot_size": mult, "multiplier": mult,
        "opened_at": _dt(p.get("opened_at")), "closed_at": _dt(p.get("closed_at")) if closed else None,
        "opened_on": p.get("opened_on") or _ist_day(p.get("opened_at")),
        "closed_on": (p.get("closed_on") or _ist_day(p.get("closed_at"))) if closed else None,
        "status": "CLOSED" if closed else "OPEN",
        "entry_price": round(margin_rate * entry * mult, 2),   # the broker's margin for one lot
        "exit_price": x if closed else None,
        "px_entry": entry, "px_exit": x if closed else None, "px_ltp": p.get("ltp"),
        "expiry": inst.get("expiry"), "exit_reason": p.get("exit_reason"),
        "honest": p.get("honest"),
    }


def _futures_pnl(p: dict, lots: int) -> tuple[float, Fees]:
    """N lots of the trade's own contract, in at the touch, out at the desk's exit, Angel's MCX card."""
    from app.services.mcx_risk import real_trade
    on = None
    try:
        on = datetime.fromisoformat(p["closed_on"]).date() if p.get("closed_on") else None
    except ValueError:
        on = None
    r = real_trade(p["symbol"], p["side"], p["px_entry"], p["px_exit"], on=on, lots=lots)
    if not r:
        sign = 1 if p["side"] == "BUY" else -1
        return round(sign * (p["px_exit"] - p["px_entry"]) * p["multiplier"] * lots, 2), Fees(0.0)
    return float(r["gross"]), Fees(float(r["fees"]), {"mcx_charges": float(r["fees"])})


def _futures_mark(p: dict, lots: int) -> float | None:
    if p.get("px_ltp") is None:
        return None
    sign = 1 if p["side"] == "BUY" else -1
    return round(sign * (_f(p["px_ltp"]) - p["px_entry"]) * p["multiplier"] * lots, 2)


# -- Strategy Factory: its trades come from its own forward replay -----------------------------
# The Factory has no running paper engine, so app.services.strategy_factory.top10_replay runs its
# ten forward by the backtest's own rules; these adapt that replay's trades to a book.


async def _sf_load(since: datetime, keys: set, pointed: list) -> list[dict]:
    from app.services.strategy_factory import top10_replay as sft
    return await sft.load_parents(since, keys, pointed)


def _sf_pnl(p: dict, lots: int) -> tuple[float, Fees]:
    from app.services.strategy_factory import top10_replay as sft
    gross, fees, parts = sft.parent_pnl(p, lots)
    return gross, Fees(fees, parts)


def _sf_mark(p: dict, lots: int) -> float | None:
    from app.services.strategy_factory import top10_replay as sft
    return sft.parent_mark(p, lots)


# -- the desks and their frozen picks ---------------------------------------------------------


def _picks(rows: list[tuple]) -> tuple[Pick, ...]:
    return tuple(Pick(key=k, rank=r, score=s, trades=n, bp=bp, name=nm, net=net)
                 for k, r, s, n, bp, nm, net in rows)


DESKS: dict[str, Desk] = {
    "zero-hero": Desk(
        key="zero-hero", label="Zero Hero Trades", route="/zero-hero",
        instrument="expiry-day deep-OTM index options, bought",
        cost_basis="the premium paid (premium x lot size a lot)",
        board="the Zero Hero Rank (26 strategies with closed trades)",
        max_open=10,   # its desk caps one ticket at 10% of an account
        load=_by_strategy("zero_hero_positions", _zero_hero_parent), pnl=_bought_option_pnl, mark=_bought_option_mark,
        picks=_picks([
            ("zh_007", 1, 63.0, 12, 11776.54, "NIFTY 0.75% OTM ≤₹8 final momentum 4x", 140858.25),
            ("zh_003", 2, 62.2, 9, 24652.42, "NIFTY 1% OTM ≤₹5 late momentum 5x", 221617.50),
            ("zh_008", 3, 61.6, 8, 24571.87, "NIFTY 1% OTM ≤₹5 final momentum 5x", 195760.50),
            ("zh_006", 4, 61.6, 13, 7150.90, "NIFTY 0.5% OTM ≤₹10 final momentum 3x", 92602.25),
            ("zh_011", 5, 59.6, 9, 11025.07, "NIFTY 0.75% OTM ≤₹8 mid momentum 4x", 98143.50),
            ("zh_002", 6, 58.9, 10, 9918.47, "NIFTY 0.75% OTM ≤₹8 late momentum 4x", 97370.00),
            ("zh_001", 7, 56.8, 7, 6112.96, "NIFTY 0.5% OTM ≤₹10 late momentum 3x", 41795.00),
            ("zh_017", 8, 55.3, 12, 7448.53, "NIFTY 1% OTM ≤₹6 late both 5x", 89963.25),
            ("zh_009", 9, 55.1, 8, 3005.95, "NIFTY 1.5% OTM ≤₹3 final momentum 8x", 24063.00),
            ("zh_014", 10, 53.9, 6, 5601.19, "NIFTY 1.5% OTM ≤₹3 final breakout 8x", 33614.75),
        ]),
        notes=("Lottery tickets: most expire at zero. The ten led on 6-13 expiry-day trades each.",
               "Its desk charges no costs; these books pay Angel One's option charges on every round trip."),
    ),
    "nifty-scalp": Desk(
        key="nifty-scalp", label="NIFTY 50 Option Scalping", route="/nifty-scalp",
        instrument="near-expiry NIFTY options, bought",
        cost_basis="the premium paid (premium x lot size a lot)",
        board="the NIFTY 50 Option Scalping Rank (446 strategies with closed trades)",
        load=_by_strategy("nifty_scalp_positions", _nifty_scalp_parent), pnl=_bought_option_pnl, mark=_bought_option_mark,
        picks=_picks([
            ("ns_1m_03", 1, 81.8, 31, 987.84, "SMA Cross · 1 minute", 582019.42),
            ("ns_1h_14", 2, 79.9, 24, 1397.52, "CCI Zero Cross · 1 hour", 619681.58),
            ("ns_5m_38", 3, 78.1, 21, 1325.32, "Outside Bar Reversal · 5 minutes", 537857.63),
            ("ns_1h_12", 4, 77.8, 37, 807.61, "RSI Divergence · 1 hour", 570890.15),
            ("ns_10m_44", 5, 77.8, 25, 1202.08, "Prior Extreme Breakout · 10 minutes", 343871.75),
            ("ns_1h_40", 6, 77.7, 19, 2562.94, "Morning / Evening Star · 1 hour", 850777.44),
            ("ns_10m_31", 7, 76.6, 24, 1613.45, "Parabolic SAR Flip · 10 minutes", 743823.51),
            ("ns_5m_33", 8, 76.2, 39, 919.25, "Engulfing Candle · 5 minutes", 713694.15),
            ("ns_1d_46", 9, 75.7, 21, 2321.82, "Round Number Break · 1 day", 975190.60),
            ("ns_1h_38", 10, 75.7, 21, 1733.23, "Outside Bar Reversal · 1 hour", 479400.24),
        ]),
        notes=("Separate from the desk's existing Paper book · ₹2L, which runs its own hand-picked roster.",),
    ),
    "prelive": Desk(
        key="prelive", label="Index Option Buying · NIFTY 50", route="/prelive",
        instrument="ATM NIFTY options, bought",
        cost_basis="the premium paid at the ask (premium x lot size a lot)",
        board="the NIFTY 50 tournament's Rank on each trade's REAL-MONEY estimate (152 strategies)",
        load=_load_prelive, pnl=_bought_option_pnl, mark=_bought_option_mark,
        picks=_picks([
            ("ema_200_trend@15m", 1, 97.6, 30, 810.99, "ema_200_trend · 15m", None),
            ("intra_orb30@15m", 2, 91.6, 68, 747.44, "intra_orb30 · 15m", None),
            ("intra_adx_di@15m", 3, 89.9, 69, 443.23, "intra_adx_di · 15m", None),
            ("prt_directional_mirror@15m", 4, 89.7, 69, 442.06, "prt_directional_mirror · 15m", None),
            ("pta_trap@15m", 5, 89.7, 63, 725.84, "pta_trap · 15m", None),
            ("sl_trap_trading@15m", 6, 86.9, 60, 285.47, "sl_trap_trading · 15m", None),
            ("intra_pivot_break@15m", 7, 86.3, 50, 479.70, "intra_pivot_break · 15m", None),
            ("it_fake_breakout@15m", 8, 84.4, 56, 372.36, "it_fake_breakout · 15m", None),
            ("intra_ha_reversal@15m", 9, 84.1, 37, -127.79, "intra_ha_reversal · 15m", None),
            ("scalp_zscore_snap@5m", 10, 84.0, 96, 298.42, "scalp_zscore_snap · 5m", None),
        ]),
        notes=("Priced as the tournament's Rank is: bought at the ask, sold at the bid (its real-money "
               "estimate), not at the option LTP.",
               "The NIFTY BANK tab is a separate study with its own ten picks, already paper-traded there."),
    ),
    "stock-buying": Desk(
        key="stock-buying", label="Stock Pre-Live · Buying", route="/stock-prelive-buying",
        instrument="stock options, bought",
        cost_basis="the premium paid (premium x lot size a lot)",
        board="the stock buying desk's Rank (187 strategies with closed trades)",
        skip_expiry_day=True,
        load=_stock_loader("buying"), pnl=_bought_option_pnl, mark=_bought_option_mark,
        picks=_picks([
            ("intra_ma_envelope", 1, 83.1, 37, 1744.18, "Intraday: MA Envelope Break", 31836.25),
            ("anti_bb_volume_profile_poc", 2, 80.2, 29, 881.89, "ANTI Booming Bulls: Volume Profile / POC (D4)", 45153.75),
            ("intra_aroon", 3, 78.2, 32, 2594.97, "Intraday: Aroon Trend", 26775.00),
            ("intra_macd_trend", 4, 75.0, 60, -17.84, "Intraday: MACD Trend", 43882.50),
            ("intra_cpr_break", 5, 74.0, 55, 1461.37, "Intraday: CPR Break", 33685.00),
            ("intra_dema_cross", 6, 73.7, 57, 426.00, "Intraday: DEMA 10/30 Cross", 42992.50),
            ("anti_intra_rsi_regime", 7, 73.5, 36, 1379.29, "ANTI Intraday: RSI 55/45 Regime", 20013.75),
            ("intra_prev_day_hl", 8, 73.3, 32, 499.62, "Intraday: Prior-Day H/L Break", 26111.25),
            ("bb_ultimate_confluence", 9, 72.9, 19, 701.22, "Booming Bulls: Ultimate Nifty & Stock Strategy (D1)", 27937.50),
            ("anti_intra_first_hour_range", 10, 72.2, 43, 966.43, "ANTI Intraday: First-Hour Range Break", 35542.50),
        ]),
        notes=("The desk's own paper books are paused until the Stock Buying Lab admits a strategy; these "
               "two are not, but skip any entry on its contract's expiry day - the churn that made up most "
               "of the desk's record.",),
    ),
    "stock-selling": Desk(
        key="stock-selling", label="Stock Pre-Live · Selling", route="/stock-prelive-selling",
        instrument="stock option credit spreads, sold",
        cost_basis="the spread's maximum loss a lot (what the desk reserves for it)",
        board="the stock selling desk's Rank (279 strategies with closed trades; win rate left out, as for every selling desk)",
        skip_expiry_day=True,
        load=_stock_loader("selling"), pnl=_sold_spread_pnl, mark=_sold_spread_mark,
        picks=_picks([
            ("mirror_scalp_inside_break", 1, 89.9, 29, 1224.58, "Mirror: Scalp: Inside-Bar Break", 16920.00),
            ("mirror_swing_heikin", 2, 83.4, 37, 828.46, "Mirror: Swing: Heikin-Ashi Regime", 20921.25),
            ("mirror_swing_ibs", 3, 81.2, 29, 1045.25, "Mirror: Swing: Internal Bar Strength", 13436.25),
            ("mirror_intra_vwap_reject", 4, 77.1, 24, 541.94, "Mirror: Intraday: VWAP Rejection Wick", 14731.25),
            ("mirror_swing_ichimoku_kumo", 5, 76.0, 37, 719.08, "Mirror: Swing: Kumo Breakout", 17626.25),
            ("mirror_wt_btst", 6, 74.5, 61, 669.24, "Mirror: Wizard Trader: BTST Trade (H5)", 14326.25),
            ("mirror_scalp_vwap_band", 7, 73.9, 18, 867.42, "Mirror: Scalp: VWAP Band Fade", 13448.75),
            ("mirror_swing_fractal", 8, 73.1, 18, 807.15, "Mirror: Swing: Fractal Break", 15517.50),
            ("mirror_warrior_micro_pullback", 9, 73.0, 16, 1123.97, "Mirror: Ross Cameron (Warrior Trading): Micro Pullback", 12393.75),
            ("mirror_tfs_level_reversal", 10, 71.5, 21, 611.57, "Mirror: Trade For Sure: Level Reversal", 12090.00),
        ]),
        notes=("Like the desk, these books count only the SOLD leg's premium: the desk does not record the "
               "protective wing's exit, so its value is not marked; its buy and its sale are charged.",
               "Entries on the contract's own expiry day are skipped, as in the selling books."),
    ),
    "commodity": Desk(
        key="commodity", label="Commodity Trading", route="/commodity",
        instrument="MCX futures, both sides",
        cost_basis="the broker's margin for one lot (its measured rate x price x multiplier)",
        board="the Commodity Trading Rank on its honest record (300 strategies with closed trades)",
        load=_by_strategy("commodity_positions", _commodity_parent), pnl=_futures_pnl, mark=_futures_mark,
        picks=_picks([
            ("cmd_0149", 1, 88.7, 30, 42.69, "Inside Bar Breakout · 30m", 122004.36),
            ("cmd_0246", 2, 78.5, 25, 26.15, "Heikin Ashi Flip · 1h", 20848.38),
            ("cmd_0205", 3, 78.2, 32, 12.11, "Prior Session High/Low Break · 45m", 22100.76),
            ("cmd_0206", 4, 77.9, 41, 13.24, "Round Number Break · 45m", 52169.07),
            ("cmd_0195", 5, 77.8, 28, 18.61, "Inside Bar Breakout · 45m", 48634.12),
            ("cmd_0123", 6, 77.6, 58, 11.70, "Trend Pullback to EMA · 15m", 40603.68),
            ("cmd_0238", 7, 76.0, 29, 19.33, "Hammer / Shooting Star · 1h", 17796.14),
            ("cmd_0132", 8, 75.8, 27, 13.30, "Head & Shoulders · 30m", 22257.08),
            ("cmd_0022", 9, 75.1, 27, 25.48, "Pin Bar at Extreme · 1m", 69692.03),
            ("cmd_0016", 10, 74.8, 37, 17.21, "Doji Reversal · 1m", 37968.55),
        ]),
        notes=("Whole lots on margin: a ₹2 lakh book's ₹40,000 position cannot carry one lot of the big "
               "contracts (GOLD, SILVER, COPPER, ZINC); those signals are skipped and counted.",
               "Each copy is priced on its own contract, in at the touch and out at the desk's exit, with "
               "Angel One's MCX charges."),
    ),
    # The Factory's leaderboard grades a strategy on its best single symbol; across all their symbols
    # six of its top ten lost. These ten are the best COMBINED backtests over every stock and MCX
    # contract each was tested on (net P&L, >= 100 trades) - no Rank score, hence score None. Ids,
    # numbers and the reasoning: strategy_factory/top10_replay.py (PICKS), picked 27 Oct 23:35 IST.
    "strategy-factory": Desk(
        key="strategy-factory", label="Strategy Factory", route="/strategy-factory",
        instrument="NSE stocks (long only) and MCX futures (minis), both sides on MCX",
        cost_basis="a stock's price, whole shares; the broker's measured margin for one MCX lot",
        board=("the combined backtest over every stock and MCX contract each strategy was tested on "
               "(net P&L, at least 100 trades)"),
        load=_sf_load, pnl=_sf_pnl, mark=_sf_mark,
        picks=_picks([
            ("SF0006", 1, None, 187, None, "Head & Shoulders · 1h", 352997.0),
            ("SF0119", 2, None, 236, None, "Hammer / Shooting Star · 4h", 322344.0),
            ("SF0277", 3, None, 258, None, "EMA Ribbon Compression · 1h", 240029.0),
            ("SF0410", 4, None, 142, None, "ADX / DI Cross · 30m", 227103.0),
            ("SF0230", 5, None, 411, None, "Keltner Breakout · 1h", 220529.0),
            ("SF0420", 6, None, 123, None, "Supertrend Flip · 1h", 197268.0),
            ("SF0183", 7, None, 183, None, "Three Soldiers / Crows · 4h", 133901.0),
            ("SF0200", 8, None, 266, None, "Pin Bar at Extreme · 1d", 133455.0),
            ("SF0022", 9, None, 400, None, "Triple Top / Bottom · 1h", 112348.0),
            ("SF0298", 10, None, 192, None, "Break of Structure · 15m", 105556.0),
        ]),
        notes=("The Strategy Factory has no running paper engine, so these ten are run forward on every "
               "closed bar by the backtest's own rules - signal on the completed bar, fill at the next "
               "bar's open plus 5 bp, stop first, the backtest's maximum hold - checked trade for trade "
               "against the backtest on 20 series.",
               "Picked on all their symbols, not the leaderboard's best one: six of the board's top ten lost "
               "across all of theirs. Two that qualified were left out - in the backtest their "
               "higher-timeframe filter read a 4h bar before it had finished.",
               "Stocks: long only (a cash account cannot hold a short overnight), whole shares. Stock bars "
               "arrive once a day after the close, so stock trades appear after about 16:45 IST.",
               "MCX: through the mini where there is one (GOLDM, SILVERM, CRUDEOILM, NATGASMINI), whole "
               "lots on the broker's margin, one position per commodity, closed the day before its "
               "contract's exit window. COPPER and ZINC have no mini and their lots need more margin than "
               "a position here may use, so those signals are skipped and counted.",
               "Part of the MCX backtest evidence ran across contract joins the commodity store now "
               "refuses for decisions; weigh the MCX half of the pick with that in mind."),
    ),
}


# -- picked books: the owner's own picks on a desk, beside its Top-10 books ---------------------------


@dataclass(frozen=True)
class PickedBook:
    """One account on strategies the owner picked by hand. It is copied by the same rules as the
    Top-10 books, with its own roster, capital and slots."""
    key: str
    label: str
    capital: float
    picks: tuple[Pick, ...]
    max_open: int             # one slot per strategy: each strategy holds one position at a time on its desk
    picked_at: str
    pick_rule: str            # what the picks are and where each was picked from
    notes: tuple[str, ...] = ()
    group: str = ""           # accounts a page shows together ("rank-band", "paper-top4", "top25-each"); "" = its own tab
    source: str = ""          # where the owner saw it when picking it, shown beside it ("" = not recorded)


_PREMIUM_NS_PICKS = _picks([
    # (key, rank on the board it was picked from, that board's Rank score, trades there, no bp, name,
    #  net P&L there) - as on the owner's screenshots of 16 Nov 2026. The ids were checked by NAME
    #  against nifty_scalp_positions that evening, because an id is ns_<tf>_<template index>.
    ("ns_10m_44", 1, 60.7, 8, None, "Prior Extreme Breakout · 10 minutes", 266319.0),
    ("ns_5m_46", 1, 99.1, 40, None, "Round Number Break · 5 minutes", 36162.0),
    ("ns_1h_12", 2, 65.0, 30, None, "RSI Divergence · 1 hour", 16587.0),
])
_PREMIUM_NS_RULE = ("Prior Extreme Breakout · 10 minutes was #1 in this page's Top 10 Paper Trade · ₹10 lakh "
                    "account (8 trades, +₹2,66,319 there). Round Number Break · 5 minutes and RSI Divergence · "
                    "1 hour were #1 and #2 in its Paper book · ₹2L (40 trades and +₹36,162; 30 trades and "
                    "+₹16,587).")
_PREMIUM_NS_NOTES = (
    "One account with a slot for each of the three: at most three positions at once, each up to a third of "
    "the account, in whole lots of 65. The three sometimes want the same option at the same time (7 times "
    "in their last 30 days on the desk); the second is then skipped and counted, as in every book here.",
    "In their last 30 days on the desk these three paid ₹31-255 an option, so one lot cost ₹2,028-16,569: "
    "the ₹50,000 account (₹16,667 a slot) buys 1-8 lots a trade, and the ₹2 lakh account (₹66,667 a "
    "slot) 4-32. A lot that costs more than the slot is skipped and counted.",
    "Picked after the fact off boards where luck collects, on 8-40 trades each. On the desk itself, at "
    "₹2 lakh each, Round Number Break · 5 minutes is up 351% over 74 trades but RSI Divergence · 1 hour "
    "is down 79.6% over 51; the whole desk is down 8.8%.",
)


# -- Rank-band and Paper-book top-4 accounts (17 Nov 2026) ----------------------------------------
# The owner asked for Rs 2 lakh and Rs 10 lakh accounts on the desk's Rank bands 1-5, 6-10, ... 46-50,
# and for one Rs 2 lakh and one Rs 10 lakh account on EACH of the Paper book's top 4. Picks frozen from
# /api/strategy-rank/nifty-scalp (454 ranked) and /api/strategy-rank/nifty-scalp-paper
# (12 ranked) at 20:20 IST on 17 Nov 2026; names checked against the live leaderboard
# and roster, because an id is ns_<tf>_<template index>. Never re-pick these without the owner: a
# changed roster is a new book.

NS_PICKED_AT_1711 = "2026-11-17T20:20:00+05:30"

# (key, Rank on the desk board, Rank score, trades there, net return a trade in bp, name, net P&L there)
_NS_RANK_TOP50 = _picks([
    ("ns_5m_38", 1, 90.2, 29, 1039.76, "Outside Bar Reversal · 5 minutes", 580050.87),
    ("ns_5m_23", 2, 89.5, 30, 1141.79, "Bollinger %B Extreme · 5 minutes", 615644.92),
    ("ns_10m_48", 3, 88.1, 55, 1491.23, "Fibonacci 61.8% Bounce · 10 minutes", 1064835.92),
    ("ns_10m_22", 4, 87.4, 34, 1449.76, "Bollinger Mean Revert · 10 minutes", 506116.03),
    ("ns_10m_31", 5, 87.1, 30, 2012.85, "Parabolic SAR Flip · 10 minutes", 1175113.64),
    ("ns_10m_26", 6, 85.6, 50, 1082.99, "Donchian Slow Break · 10 minutes", 782224.0),
    ("ns_1d_46", 7, 83.8, 33, 2146.89, "Round Number Break · 1 day", 1399820.81),
    ("ns_1m_25", 8, 82.0, 65, 693.29, "Donchian Fast Break · 1 minute", 763804.48),
    ("ns_10m_40", 9, 81.9, 23, 1967.09, "Morning / Evening Star · 10 minutes", 849375.35),
    ("ns_1m_46", 10, 80.9, 33, 808.19, "Round Number Break · 1 minute", 518159.18),
    ("ns_10m_38", 11, 80.1, 26, 1470.66, "Outside Bar Reversal · 10 minutes", 700674.16),
    ("ns_5m_36", 12, 79.6, 32, 1019.64, "Marubozu Continuation · 5 minutes", 644430.31),
    ("ns_10m_44", 13, 78.4, 36, 1274.02, "Prior Extreme Breakout · 10 minutes", 645342.77),
    ("ns_1m_23", 14, 78.2, 27, 751.44, "Bollinger %B Extreme · 1 minute", 372322.74),
    ("ns_1m_39", 15, 76.8, 89, 813.2, "Three Soldiers / Crows · 1 minute", 1100567.71),
    ("ns_1h_40", 16, 76.0, 27, 1855.36, "Morning / Evening Star · 1 hour", 870644.68),
    ("ns_1d_47", 17, 75.9, 36, 1580.16, "HH/HL Structure Shift · 1 day", 1001065.57),
    ("ns_15m_48", 18, 75.7, 55, 818.78, "Fibonacci 61.8% Bounce · 15 minutes", 535531.34),
    ("ns_5m_20", 19, 74.3, 74, 453.98, "MACD Divergence · 5 minutes", 447429.36),
    ("ns_30m_38", 20, 73.3, 31, 834.21, "Outside Bar Reversal · 30 minutes", 486216.71),
    ("ns_1h_38", 21, 73.2, 29, 1180.58, "Outside Bar Reversal · 1 hour", 438768.91),
    ("ns_10m_15", 22, 73.1, 53, 801.02, "Williams %R Reversal · 10 minutes", 241373.12),
    ("ns_1m_13", 23, 71.3, 54, 391.0, "Stochastic Extreme Cross · 1 minute", 135345.23),
    ("ns_5m_46", 24, 71.1, 74, 485.0, "Round Number Break · 5 minutes", 702372.0),
    ("ns_15m_23", 25, 70.6, 38, 608.96, "Bollinger %B Extreme · 15 minutes", 279955.59),
    ("ns_10m_24", 26, 69.4, 14, 1490.84, "Keltner Breakout · 10 minutes", 382504.26),
    ("ns_1m_61", 27, 69.4, 16, 1091.47, "Rounding Top / Bottom · 1 minute", 340454.28),
    ("ns_1m_14", 28, 69.0, 66, 429.92, "CCI Zero Cross · 1 minute", 483339.33),
    ("ns_1h_14", 29, 68.7, 28, 952.51, "CCI Zero Cross · 1 hour", 483336.39),
    ("ns_10m_04", 30, 68.6, 33, 442.43, "Triple EMA Stack · 10 minutes", 207882.91),
    ("ns_15m_22", 31, 68.4, 25, 672.98, "Bollinger Mean Revert · 15 minutes", 309641.78),
    ("ns_4h_39", 32, 67.8, 24, 1871.21, "Three Soldiers / Crows · 4 hours", 226668.64),
    ("ns_5m_21", 33, 67.6, 18, 980.97, "Bollinger Squeeze Break · 5 minutes", 261729.25),
    ("ns_15m_33", 34, 67.0, 42, 358.01, "Engulfing Candle · 15 minutes", 103766.02),
    ("ns_10m_20", 35, 66.5, 64, 780.52, "MACD Divergence · 10 minutes", 965529.0),
    ("ns_15m_62", 36, 66.4, 18, 801.64, "Diamond · 15 minutes", 82108.67),
    ("ns_1d_44", 37, 66.3, 35, 1366.48, "Prior Extreme Breakout · 1 day", 814912.99),
    ("ns_5m_27", 38, 65.9, 21, 445.4, "ATR Expansion Thrust · 5 minutes", 21280.05),
    ("ns_1d_39", 39, 65.7, 15, 2463.12, "Three Soldiers / Crows · 1 day", 159582.24),
    ("ns_5m_24", 40, 65.6, 11, 1731.95, "Keltner Breakout · 5 minutes", 375311.41),
    ("ns_1h_07", 41, 65.6, 21, 1004.56, "WMA Cross · 1 hour", 198952.08),
    ("ns_5m_44", 42, 65.6, 31, 527.54, "Prior Extreme Breakout · 5 minutes", -49593.49),
    ("ns_1m_02", 43, 65.4, 25, 458.81, "EMA Slow Cross · 1 minute", 166994.87),
    ("ns_10m_30", 44, 65.1, 31, 568.85, "ADX + DI Cross · 10 minutes", -644.08),
    ("ns_1h_15", 45, 64.9, 36, 407.55, "Williams %R Reversal · 1 hour", 281727.58),
    ("ns_1m_31", 46, 64.9, 31, 440.89, "Parabolic SAR Flip · 1 minute", 227192.35),
    ("ns_1m_52", 47, 64.6, 17, 523.59, "Double Top / Bottom · 1 minute", 60627.4),
    ("ns_1h_32", 48, 64.5, 16, 1116.6, "Aroon Cross · 1 hour", 303207.42),
    ("ns_10m_53", 49, 64.5, 10, 1564.46, "Triple Top / Bottom · 10 minutes", 286911.25),
    ("ns_15m_24", 50, 64.5, 12, 1255.76, "Keltner Breakout · 15 minutes", 259046.85),
])

# (key, Rank among the Paper book's 12, Rank score there, trades there, bp there, name, net P&L there)
_NS_PAPER_TOP4 = _picks([
    ("ns_5m_46", 1, 93.6, 40, 760.15, "Round Number Break · 5 minutes", 36162.23),
    ("ns_4h_28", 2, 76.0, 22, 1001.18, "TTM Squeeze Release · 4 hours", 20578.2),
    ("ns_1h_13", 3, 67.5, 22, 50.89, "Stochastic Extreme Cross · 1 hour", 3262.86),
    ("ns_1h_12", 4, 58.6, 31, -114.16, "RSI Divergence · 1 hour", 6751.98),
])

_NS_BAND_NOTES = (
    "One account with a slot for each of its five strategies: at most five positions at once, each up to a "
    "fifth of the account (₹40,000 in the ₹2 lakh account, ₹2,00,000 in the ₹10 lakh one), in whole lots of "
    "65. A lot that costs more than the slot, or an option another of the five already holds, is skipped "
    "and counted, as in every book here.",
    "Picked after the fact off a board of 454 where luck collects, and the whole desk is "
    "down about 9%. The Rank blends seven factors, not P&L alone: #42 Prior Extreme Breakout · 5 minutes (-₹49,593) and #44 ADX + DI Cross · 10 minutes (-₹644) rank in the top 50 with a "
    "loss on the desk.",
)

_NS_PAPER4_NOTES = (
    "One strategy, one slot: every trade may use the whole account, exactly as the desk sizes each strategy "
    "on its own ₹2 lakh. The ₹10 lakh account is the same rule at five times the size, so a wrong run costs "
    "five times as much.",
    "Ranked inside the Paper book (a shared ₹2 lakh with 12 strategies), these copy the DESK's own trades of "
    "the same strategy - the same signals the Paper book takes. On the desk at ₹2 lakh each: " + "Round Number Break · 5 minutes +351.2% over 74 trades; TTM Squeeze Release · 4 hours +244.6% over 37 trades; Stochastic Extreme Cross · 1 hour -93.4% over 36 trades; RSI Divergence · 1 hour -92.0% over 52 trades" + ".",
)


def _ns_short(name: str) -> str:
    """'Round Number Break · 5 minutes' -> 'Round Number Break 5m'."""
    base, _, tf = name.partition(" · ")
    tf = (tf.replace(" minutes", "m").replace(" minute", "m").replace(" hours", "h")
          .replace(" hour", "h").replace(" day", "d"))
    return f"{base} {tf}".strip()


def _ns_more_books() -> dict[str, "PickedBook"]:
    """20 Rank-band accounts (10 bands x Rs 2 lakh / Rs 10 lakh) + 8 Paper-book top-4 accounts."""
    out: dict[str, PickedBook] = {}
    sizes = (("2L", 200000.0, "₹2 lakh"), ("10L", 1000000.0, "₹10 lakh"))
    for lo in range(1, 51, 5):
        hi = lo + 4
        picks = tuple(p for p in _NS_RANK_TOP50 if lo <= p.rank <= hi)
        rule = (f"Ranks {lo}-{hi} of this page's Strategy leaderboard by Rank (454 strategies with "
                f"closed trades), frozen at 20:20 IST on 17 Nov 2026: "
                + "; ".join(f"#{p.rank} {p.name}" for p in picks) + ".")
        for suffix, capital, cap_label in sizes:
            key = f"rank{lo}_{hi}_{suffix}"
            out[key] = PickedBook(key=key, label=f"Rank {lo}-{hi} · {cap_label}", capital=capital, picks=picks,
                                  max_open=5, picked_at=NS_PICKED_AT_1711, pick_rule=rule,
                                  notes=_NS_BAND_NOTES, group="rank-band")
    for p in _NS_PAPER_TOP4:
        rule = (f"#{p.rank} of the 12 strategies in this page's Paper book · ₹2L by their Rank there "
                f"({p.trades} trades, {'+' if (p.net or 0) >= 0 else ''}₹{p.net:,.0f} there), frozen at 20:20 IST on "
                f"17 Nov 2026. It copies the desk's own trades of {p.name}.")
        for suffix, capital, cap_label in sizes:
            key = f"pb{p.rank}_{suffix}"
            out[key] = PickedBook(key=key, label=f"Paper book #{p.rank} {_ns_short(p.name)} · {cap_label}",
                                  capital=capital, picks=(p,), max_open=1, picked_at=NS_PICKED_AT_1711,
                                  pick_rule=rule, notes=_NS_PAPER4_NOTES, group="paper-top4")
    return out


# -- Top 25, each on its own Rs 2 lakh (18 Nov 2026) ----------------------------------------------------
# The owner asked (18 Nov 2026, on the Strategy leaderboard · all 504) for a Rs 2 lakh paper account for
# each strategy, in sets: top 1-5, 5-10, 10-15, 15-20 and 20-25 (read as Rank 1-5, 6-10 ... 21-25, as for the
# 17 Nov bands). Picks frozen from /api/strategy-rank/nifty-scalp (454 ranked) at 22:59 IST on 18 Nov 2026;
# names, trades and net P&L from /api/nifty-scalp/leaderboard at the same time. Never re-pick these without
# the owner: a changed roster is a new book.

NS_PICKED_AT_1811 = "2026-11-18T22:59:00+05:30"

# (key, Rank on the desk board, Rank score, trades there, net return a trade in bp, name, net P&L there)
_NS_RANK_TOP25_1811 = _picks([
    ("ns_5m_23", 1, 90.0, 30, 1141.79, "Bollinger %B Extreme · 5 minutes", 615644.92),
    ("ns_10m_48", 2, 87.6, 56, 1419.29, "Fibonacci 61.8% Bounce · 10 minutes", 1015858.35),
    ("ns_10m_31", 3, 87.1, 30, 2012.85, "Parabolic SAR Flip · 10 minutes", 1175113.64),
    ("ns_5m_38", 4, 86.8, 29, 1039.76, "Outside Bar Reversal · 5 minutes", 580050.87),
    ("ns_10m_26", 5, 86.5, 50, 1082.99, "Donchian Slow Break · 10 minutes", 782224.0),
    ("ns_1d_46", 6, 84.6, 33, 2146.89, "Round Number Break · 1 day", 1399820.81),
    ("ns_10m_22", 7, 83.9, 34, 1449.76, "Bollinger Mean Revert · 10 minutes", 506116.03),
    ("ns_10m_40", 8, 82.0, 23, 1967.09, "Morning / Evening Star · 10 minutes", 849375.35),
    ("ns_1m_25", 9, 81.9, 65, 693.29, "Donchian Fast Break · 1 minute", 763804.48),
    ("ns_1m_46", 10, 81.1, 33, 808.19, "Round Number Break · 1 minute", 518159.18),
    ("ns_10m_38", 11, 80.1, 26, 1470.66, "Outside Bar Reversal · 10 minutes", 700674.16),
    ("ns_10m_44", 12, 78.7, 36, 1274.02, "Prior Extreme Breakout · 10 minutes", 645342.77),
    ("ns_1m_23", 13, 77.9, 27, 751.44, "Bollinger %B Extreme · 1 minute", 372322.74),
    ("ns_1d_47", 14, 76.9, 36, 1580.16, "HH/HL Structure Shift · 1 day", 1001065.57),
    ("ns_1m_39", 15, 76.8, 89, 813.2, "Three Soldiers / Crows · 1 minute", 1100567.71),
    ("ns_5m_36", 16, 76.2, 32, 1019.64, "Marubozu Continuation · 5 minutes", 644430.31),
    ("ns_1h_40", 17, 75.8, 27, 1855.36, "Morning / Evening Star · 1 hour", 870644.68),
    ("ns_15m_48", 18, 75.7, 55, 818.78, "Fibonacci 61.8% Bounce · 15 minutes", 535531.34),
    ("ns_5m_46", 19, 74.9, 75, 444.7, "Round Number Break · 5 minutes", 653394.43),
    ("ns_30m_38", 20, 73.4, 31, 834.21, "Outside Bar Reversal · 30 minutes", 486216.71),
    ("ns_1h_38", 21, 73.3, 29, 1180.58, "Outside Bar Reversal · 1 hour", 438768.91),
    ("ns_10m_15", 22, 72.7, 53, 801.02, "Williams %R Reversal · 10 minutes", 241373.12),
    ("ns_5m_21", 23, 72.0, 18, 980.97, "Bollinger Squeeze Break · 5 minutes", 261729.25),
    ("ns_15m_23", 24, 71.1, 38, 608.96, "Bollinger %B Extreme · 15 minutes", 279955.59),
    ("ns_10m_24", 25, 69.6, 14, 1490.84, "Keltner Breakout · 10 minutes", 382504.26),
])

_NS_EACH_NOTES = (
    "One strategy, one slot: every trade may use the whole ₹2 lakh, exactly as the desk sizes each strategy on "
    "its own ₹2 lakh - whole lots of 65, and a lot that costs more than the account's cash is skipped and "
    "counted.",
    "It copies the desk's own trades of its strategy from the moment it was picked (22:59 IST, 18 Nov 2026), "
    "so it starts at ₹2 lakh while the desk's record of the same strategy carries its whole history: this "
    "account is that strategy's out-of-sample record.",
    "Picked after the fact off a board of 454 where luck collects, and the whole desk is down about 9%. "
    "Eight of the 25 have fewer than 30 trades, so their Rank is pulled toward the middle and their record "
    "is thin.",
)


def _ns_each_books() -> dict[str, "PickedBook"]:
    """25 accounts: the desk's Rank 1-25 on 18 Nov, each strategy alone on Rs 2 lakh, in sets of five."""
    out: dict[str, PickedBook] = {}
    for p in _NS_RANK_TOP25_1811:
        lo = (p.rank - 1) // 5 * 5 + 1
        hi = lo + 4
        rule = (f"#{p.rank} of this page's Strategy leaderboard by Rank (454 strategies with closed trades), "
                f"frozen at 22:59 IST on 18 Nov 2026 - set Top {lo}-{hi} ({p.trades} trades, "
                f"{'+' if (p.net or 0) >= 0 else '-'}₹{abs(p.net or 0):,.0f} there). It copies the desk's own "
                f"trades of {p.name}.")
        key = f"each{p.rank}_2L"
        out[key] = PickedBook(key=key, label=f"#{p.rank} {_ns_short(p.name)} · ₹2 lakh", capital=200000.0,
                              picks=(p,), max_open=1, picked_at=NS_PICKED_AT_1811, pick_rule=rule,
                              notes=_NS_EACH_NOTES, group="top25-each")
    return out



# -- Prime Premium Strategies (18 Nov 2026) ---------------------------------------------------------
# The owner asked (18 Nov 2026, on the Paper book · ₹2L roster) for a Rs 2 lakh and a Rs 10 lakh paper account
# on its top two, named "Prime Premium Strategies". Read as the Premium Strategy books are built: one account
# holding both, a slot each. Picks frozen from /api/strategy-rank/nifty-scalp-paper and /api/nifty-scalp/paper/
# roster at 23:04 IST on 18 Nov 2026. Never re-pick these without the owner: a changed roster is a new book.

NS_PRIME_PICKED_AT = "2026-11-18T23:04:00+05:30"

# (key, Rank among the Paper book's 12, Rank score there, trades there, bp there, name, net P&L there)
_NS_PRIME_PICKS = _picks([
    ("ns_5m_46", 1, 93.6, 41, 678.3, "Round Number Break · 5 minutes", 33030.93),
    ("ns_4h_28", 2, 76.0, 22, 1001.18, "TTM Squeeze Release · 4 hours", 20578.2),
])

_NS_PRIME_RULE = (
    "The top two of this page's Paper book · ₹2L by their Rank there, frozen at 23:04 IST on 18 Nov 2026: "
    "#1 Round Number Break · 5 minutes (93.6; 41 trades, +₹33,031 on its ₹16,667 slice there; 75 trades, "
    "+326.7% on the desk) and #2 TTM Squeeze Release · 4 hours (76.0; 22 trades, +₹20,578 there; 37 trades, "
    "+244.6% on the desk). Each copies the desk's own trades of that strategy."
)

_NS_PRIME_NOTES = (
    "One account holding both, a slot each: at most two positions at once, each up to half the account "
    "(₹1,00,000 in the ₹2 lakh account, ₹5,00,000 in the ₹10 lakh one), in whole lots of 65. An option the "
    "other strategy already holds is skipped and counted, as in every book here.",
    "Both strategies are also in the 17 Nov Paper-book top-4 accounts, each alone there (Paper book #1 and #2); "
    "these accounts hold the pair together, so they differ from those only by the shared cash and the "
    "half-account slots.",
    "Picked after the fact: the top two of the Paper book's 12. TTM Squeeze Release has 22 trades there, so "
    "its Rank is pulled toward the middle and its record is thin.",
)


# -- Ready to live strategies (29 Nov 2026) -------------------------------------------------------------
# The owner sent thirteen screenshots of this page's paper accounts on 29 Nov 2026 - the strategies making money
# in them - and asked for one more tab holding one paper account, "Ready to live strategies", that gives each
# strategy Rs 50,000 of paper money to trade as this desk trades. Fifteen strategies (four were on two or three of
# the screenshots; each is in once), in the order of the screenshots.
# Built as fifteen one-strategy books of Rs 50,000 (group "ready-live") that the page shows as one account. Each
# strategy's money is its own: one strategy's losses never take another's cash, and two of them can hold the same
# option at once, each with its own money. One shared Rs 7.5 lakh book could not do that: its one-contract rule
# would skip the second strategy into an option the first already holds, which these fifteen buyers of the
# near-expiry option nearest the money would want often.
# Rank, score, trades, net return a trade and net P&L are the desk board's (/api/strategy-rank/nifty-scalp, 456
# ranked; /api/nifty-scalp/leaderboard) at 22:27 IST on 29 Nov 2026. Ids checked by NAME against that leaderboard,
# because an id is ns_<tf>_<template index>. Never re-pick these without the owner: a changed roster is a new book.

NS_READY_PICKED_AT = "2026-11-29T22:27:00+05:30"
NS_READY_CAPITAL = 50000.0
NS_READY_RANKED = 456        # strategies on the desk's Rank board at the pick

# ((key, Rank on the desk board, Rank score, trades there, net return a trade in bp, name, net P&L there on its
#   Rs 2 lakh), where the owner saw it: the account on the screenshot and its figure there)
_NS_READY = (
    (("ns_4h_28", 31, 71.7, 43, 1047.26, "TTM Squeeze Release · 4 hours", 718188.47),
     "Prime Premium Strategies · ₹2 lakh (+₹47,842 on 4 trades) and Paper book #2 · ₹2 lakh (₹3,01,860, +50.93%)"),
    (("ns_10m_48", 5, 85.3, 70, 1226.3, "Fibonacci 61.8% Bounce · 10 minutes", 1143136.48),
     "Top 25 #2 · ₹2 lakh (₹3,03,183, +51.59%)"),
    (("ns_10m_31", 4, 86.0, 39, 1751.91, "Parabolic SAR Flip · 10 minutes", 1330144.14),
     "Top 25 #3 · ₹2 lakh (₹4,10,189, +105.09%)"),
    (("ns_5m_38", 1, 90.3, 34, 1036.91, "Outside Bar Reversal · 5 minutes", 680206.32),
     "Top 25 #4 · ₹2 lakh (₹2,56,641, +28.32%)"),
    (("ns_10m_26", 14, 77.4, 64, 926.06, "Donchian Slow Break · 10 minutes", 888429.53),
     "Top 25 #5 · ₹2 lakh (₹2,78,258, +39.13%)"),
    (("ns_10m_40", 2, 90.1, 28, 1934.61, "Morning / Evening Star · 10 minutes", 1026737.89),
     "Top 25 #8 · ₹2 lakh (₹3,77,363, +88.68%)"),
    (("ns_1m_46", 10, 80.6, 44, 771.91, "Round Number Break · 1 minute", 663997.67),
     "Top 25 #10 · ₹2 lakh (₹2,92,359, +46.18%)"),
    (("ns_10m_38", 7, 83.3, 35, 1296.51, "Outside Bar Reversal · 10 minutes", 838721.79),
     "Top 25 #11 · ₹2 lakh (₹3,38,048, +69.02%)"),
    (("ns_10m_44", 9, 80.9, 47, 1123.3, "Prior Extreme Breakout · 10 minutes", 785409.87),
     "Top 25 #12 · ₹2 lakh (₹3,12,120, +56.06%), Top 10 Paper Trade · ₹10 lakh (+₹2,16,579 on 17 trades) and "
     "Top 10 Paper Trade · ₹2 lakh (+₹51,114 on 11 trades)"),
    (("ns_1h_40", 3, 86.2, 31, 2220.66, "Morning / Evening Star · 1 hour", 1235795.12),
     "Top 25 #17 · ₹2 lakh (₹4,47,561, +123.78%) and Rank 16-20 · ₹2 lakh (+₹42,919 on 3 trades)"),
    (("ns_15m_48", 13, 78.0, 65, 966.99, "Fibonacci 61.8% Bounce · 15 minutes", 887209.75),
     "Top 25 #18 · ₹2 lakh (₹5,38,836, +169.42%) and Rank 16-20 · ₹2 lakh (+₹46,217 on 6 trades)"),
    (("ns_30m_38", 20, 74.4, 38, 748.22, "Outside Bar Reversal · 30 minutes", 536362.83),
     "Top 25 #20 · ₹2 lakh (₹3,14,522, +57.26%)"),
    (("ns_1h_38", 22, 73.5, 34, 1123.84, "Outside Bar Reversal · 1 hour", 515253.13),
     "Top 25 #21 · ₹2 lakh (₹3,40,860, +70.43%)"),
    (("ns_1h_12", 199, 50.8, 58, -47.23, "RSI Divergence · 1 hour", -168417.75),
     "Paper book #4 · ₹2 lakh (₹3,46,535, +73.27%)"),
    (("ns_1m_14", 24, 73.2, 74, 603.57, "CCI Zero Cross · 1 minute", 803875.04),
     "Rank 26-30 · ₹2 lakh (+₹44,118 on 6 trades)"),
)
_NS_READY_PICKS = _picks([row for row, _ in _NS_READY])
_NS_READY_SEEN = {row[0]: seen for row, seen in _NS_READY}

_NS_READY_NOTES = (
    "Ready to live strategies is one account of fifteen strategies with ₹50,000 each, and each strategy trades only "
    "its own: one position at a time, up to ₹50,000 a trade in whole lots of 65 (its profit is kept, not staked "
    "again; after a loss it trades the cash it has left). One strategy's losses never take another's money, and two "
    "of them may hold the same option at once, each with its own. A lot that costs more than its cash is skipped "
    "and counted.",
    "It copies the desk's own trades of its strategy - the desk's entry and exit, on live Angel One prices - from "
    "the moment the account started, and pays Angel One's F&O charges on its own quantity. Nothing is backfilled, "
    "so every strategy starts at ₹50,000.",
    "Picked after the fact: each was making money in one of this page's paper accounts on 29 Nov 2026. Those "
    "accounts had traded since 20 Nov, with 3-17 trades a strategy - few enough for luck to explain. This account "
    "is the out-of-sample test before any of them trades real money.",
)


def _inr(v: float) -> str:
    """Rupees in Indian digit grouping, no paise, signed: -168417.75 -> '-₹1,68,418'."""
    s = str(abs(int(round(v))))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups_ = []
        while len(head) > 2:
            groups_.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + groups_) + "," + tail
    return ("-" if v < 0 else "+") + "₹" + s


def _ns_ready_books() -> dict[str, "PickedBook"]:
    """15 accounts of Rs 50,000, one strategy each, in the order of the owner's screenshots (29 Nov 2026)."""
    out: dict[str, PickedBook] = {}
    for n, p in enumerate(_NS_READY_PICKS, 1):
        seen = _NS_READY_SEEN[p.key]
        rule = (f"{p.name} is #{n} of the fifteen in Ready to live strategies. You picked it on 29 Nov 2026 from "
                f"this page's {seen}. On the desk itself at the pick: Rank {p.rank} of {NS_READY_RANKED} (score "
                f"{p.score:.1f}), {p.trades} trades, {_inr(p.net or 0)} ({(p.net or 0) / 2000:+.1f}%) on its own "
                f"₹2 lakh.")
        if (p.net or 0) < 0:
            rule += " It is the one of the fifteen that is down on the desk, though up in the account it came from."
        key = f"ready{n}_50k"
        out[key] = PickedBook(key=key, label=f"Ready to live · {_ns_short(p.name)} · ₹50k",
                              capital=NS_READY_CAPITAL, picks=(p,), max_open=1, picked_at=NS_READY_PICKED_AT,
                              pick_rule=rule, notes=_NS_READY_NOTES, group="ready-live", source=seen)
    return out


PICKED_BOOKS: dict[str, dict[str, PickedBook]] = {
    "nifty-scalp": {
        "prem2L": PickedBook(key="prem2L", label="Premium Strategy · ₹2 lakh", capital=200000.0,
                             picks=_PREMIUM_NS_PICKS, max_open=3, picked_at="2026-11-16T23:30:00+05:30",
                             pick_rule=_PREMIUM_NS_RULE, notes=_PREMIUM_NS_NOTES),
        "prem50k": PickedBook(key="prem50k", label="Premium Strategy · ₹50k", capital=50000.0,
                              picks=_PREMIUM_NS_PICKS, max_open=3, picked_at="2026-11-16T23:30:00+05:30",
                              pick_rule=_PREMIUM_NS_RULE, notes=_PREMIUM_NS_NOTES),
        **_ns_more_books(),
        **_ns_each_books(),
        "prime2L": PickedBook(key="prime2L", label="Prime Premium Strategies · ₹2 lakh", capital=200000.0,
                              picks=_NS_PRIME_PICKS, max_open=2, picked_at=NS_PRIME_PICKED_AT,
                              pick_rule=_NS_PRIME_RULE, notes=_NS_PRIME_NOTES),
        "prime10L": PickedBook(key="prime10L", label="Prime Premium Strategies · ₹10 lakh", capital=1000000.0,
                               picks=_NS_PRIME_PICKS, max_open=2, picked_at=NS_PRIME_PICKED_AT,
                               pick_rule=_NS_PRIME_RULE, notes=_NS_PRIME_NOTES),
        **_ns_ready_books(),
    },
}


def desk(key: str) -> Desk | None:
    return DESKS.get(key)


def picked_book(desk_key: str | None, book: str | None) -> PickedBook | None:
    return PICKED_BOOKS.get(desk_key or "", {}).get(book or "")


def book_keys(desk_key: str) -> list[str]:
    """Every book on a desk: the two Top-10 books, then its picked books."""
    return BOOKS + list(PICKED_BOOKS.get(desk_key, {}))


def book_capital(desk_key: str, book: str) -> float:
    pb = picked_book(desk_key, book)
    return pb.capital if pb else BOOK_CAPITAL[book]


def book_label(desk_key: str, book: str) -> str:
    pb = picked_book(desk_key, book)
    return pb.label if pb else BOOK_LABEL[book]


def book_desk(d: Desk, book: str) -> Desk:
    """The desk as one book trades it: a picked book has its own roster and slots."""
    pb = picked_book(d.key, book)
    if pb is None:
        return d
    return dataclasses.replace(d, picks=pb.picks, max_open=pb.max_open, notes=pb.notes)


def normalize_book(book: str | None, desk_key: str | None = None) -> str:
    if picked_book(desk_key, book):
        return book
    return book if book in BOOK_CAPITAL else BOOKS[0]


def position_cap(d: Desk, book: str) -> float:
    return book_capital(d.key, book) / max(book_desk(d, book).max_open, 1)


# -- state ------------------------------------------------------------------------------------


async def _start(d: str, book: str) -> datetime:
    key = f"start:{d}:{book}"
    doc = await STATE.find_one({"_id": key})
    if doc and doc.get("started_at"):
        return naive_utc(doc["started_at"])
    await STATE.update_one({"_id": key}, {"$setOnInsert": {"started_at": _now(), "desk": d, "book": book}},
                           upsert=True)
    doc = await STATE.find_one({"_id": key})
    return naive_utc(doc["started_at"])


def _skip_doc(d: str, book: str, day: str) -> str:
    return f"skipped:{d}:{book}:{day}"


async def _decided(d: str, book: str, parents: list[dict]) -> set[str]:
    ids = [p["position_id"] for p in parents]
    out: set[str] = set()
    async for r in POSITIONS.find({"desk": d, "book": book, "parent_position_id": {"$in": ids}},
                                  {"parent_position_id": 1}):
        out.add(r["parent_position_id"])
    days = sorted({p.get("opened_on") for p in parents if p.get("opened_on")})
    if days:
        async for s in STATE.find({"_id": {"$in": [_skip_doc(d, book, day) for day in days]}}, {"ids": 1}):
            out.update(s.get("ids") or [])
    return out


async def _totals(d: str, book: str) -> tuple[float, float]:
    realized = deployed = 0.0
    async for r in POSITIONS.find({"desk": d, "book": book}, {"status": 1, "realized_pnl": 1, "capital_deployed": 1}):
        if r.get("status") == "OPEN":
            deployed += r.get("capital_deployed") or 0.0
        else:
            realized += r.get("realized_pnl") or 0.0
    return realized, deployed


async def _closed_after(d: str, book: str, t0: datetime | None) -> list[dict]:
    if t0 is None:
        return []
    return [r async for r in POSITIONS.find(
        {"desk": d, "book": book, "status": "CLOSED", "closed_at": {"$gt": t0}},
        {"symbol": 1, "capital_deployed": 1, "realized_pnl": 1, "opened_at": 1, "closed_at": 1})]


# -- the copy ------------------------------------------------------------------------------------


def _row(d: Desk, book: str, p: dict, lots: int, spend: float) -> dict:
    pick = next((x for x in d.picks if x.key == p["key"]), None)
    return {
        "position_id": uuid4().hex[:12], "desk": d.key, "book": book, "source": SOURCE_TAG,
        "parent_position_id": p["position_id"], "key": p["key"], "strategy_id": p["strategy_id"],
        "strategy_name": pick.name if pick else p.get("strategy_name"),
        "symbol": p["symbol"], "label": p.get("label"), "side": p["side"],
        "lots": lots, "qty": lots, "lot_size": p.get("lot_size"), "units": lots * int(p.get("lot_size") or 1),
        "entry_px": p["px_entry"], "cost_per_lot": p["entry_price"], "entry_price": p["entry_price"],
        "capital_deployed": spend, "allocation": None, "ltp": p.get("px_ltp"), "unrealized_pnl": 0.0,
        "realized_pnl": None, "gross_pnl": None, "fees": None, "fee_breakdown": None,
        "exit_px": None, "exit_reason": None, "status": "OPEN", "expiry": p.get("expiry"),
        "opened_at": p["opened_at"], "opened_on": p.get("opened_on"),
        "closed_at": None, "closed_on": None, "updated_at": _now(),
    }


def _close_fields(p: dict, c: dict) -> dict:
    return {
        "status": "CLOSED", "exit_px": p["px_exit"], "exit_reason": p.get("exit_reason"),
        "gross_pnl": c["gross"], "fees": round(c["fb"].total, 2), "fee_breakdown": c["fb"].as_dict(),
        "realized_pnl": c["net"], "unrealized_pnl": 0.0, "ltp": p["px_exit"],
        "closed_at": p.get("closed_at") or naive_utc(_now()), "closed_on": p.get("closed_on"),
        "updated_at": _now(),
    }


def _net_fn(d: Desk):
    def net(row: dict, parent: dict):
        gross, fb = d.pnl(parent, int(row["qty"]))
        return gross, round(gross - fb.total, 2), fb
    return net


async def _sync_book(d: Desk, book: str, entries: bool) -> dict:
    capital = book_capital(d.key, book)
    d = book_desk(d, book)                       # a picked book trades its own roster and slots
    floor = max(await _start(d.key, book), naive_utc(_now()) - LOOKBACK)
    open_rows = [r async for r in POSITIONS.find({"desk": d.key, "book": book, "status": "OPEN"})]
    pointed = [r["parent_position_id"] for r in open_rows if r.get("parent_position_id")]
    parents = [p for p in await d.load(floor, set(d.roster), pointed)
               if p.get("opened_at") is not None and (p["opened_at"] >= floor or p["position_id"] in pointed)]
    parents.sort(key=lambda p: (p["opened_at"], p["position_id"]))
    realized, deployed = await _totals(d.key, book)
    decided = await _decided(d.key, book, parents) if entries else set()

    rule_skips = []
    if entries and d.skip_expiry_day:
        held = set(pointed)
        keep = []
        for p in parents:
            if (p["position_id"] not in decided and p["position_id"] not in held and p.get("expiry")
                    and p.get("opened_on") == p["expiry"]):
                rule_skips.append({"parent": p, "reason": "expiry_day"})
            else:
                keep.append(p)
        parents = keep

    t0 = pending_since(parents, decided, open_rows, SOURCE_TAG) if entries else None
    closed_rows = await _closed_after(d.key, book, t0) if entries else []
    plan = plan_book(capital=capital, realized=realized, deployed=deployed, open_rows=open_rows,
                     parents=parents, decided=decided, breaker_tripped=False, entries=entries,
                     max_open=d.max_open, net_fn=_net_fn(d), source_tag=SOURCE_TAG,
                     closed_rows=closed_rows)

    n = {"opened": 0, "closed": 0, "skipped": 0, "marked": 0}
    for c in plan["closes"]:
        res = await POSITIONS.update_one({"_id": c["row"]["_id"], "status": "OPEN"},
                                         {"$set": _close_fields(c["parent"], c)})
        n["closed"] += res.modified_count
    for o in plan["opens"]:
        p = o["parent"]
        doc = _row(d, book, p, o["qty"], o["spend"])
        if o["close"] is not None:
            doc.update(_close_fields(p, o["close"]))
        try:
            await POSITIONS.insert_one(doc)
        except DuplicateKeyError:
            continue
        n["opened"] += 1
        n["closed"] += 1 if o["close"] is not None else 0
    skips: dict[str, dict[str, int]] = {}
    ids_by_day: dict[str, list[str]] = {}
    for s in plan["skips"] + rule_skips:
        p = s["parent"]
        per = skips.setdefault(p["key"], {})
        per[s["reason"]] = per.get(s["reason"], 0) + 1
        ids_by_day.setdefault(p.get("opened_on") or "", []).append(p["position_id"])
        n["skipped"] += 1
    for day, ids in ids_by_day.items():
        await STATE.update_one({"_id": _skip_doc(d.key, book, day)},
                               {"$addToSet": {"ids": {"$each": ids}},
                                "$set": {"desk": d.key, "book": book, "day": day}}, upsert=True)
    for key, per in skips.items():
        await SCORES.update_one({"desk": d.key, "book": book, "key": key},
                                {"$inc": {f"skipped.{k}": v for k, v in per.items()},
                                 "$set": {"updated_at": _now()}}, upsert=True)

    by_id = {p["position_id"]: p for p in parents}
    closed_now = {c["row"]["_id"] for c in plan["closes"]}
    for r in open_rows:
        if r["_id"] in closed_now:
            continue
        p = by_id.get(r.get("parent_position_id"))
        if not p or p.get("status") != "OPEN":
            continue
        u = d.mark(p, int(r["qty"]))
        if u is None:
            continue
        await POSITIONS.update_one({"_id": r["_id"], "status": "OPEN"},
                                   {"$set": {"ltp": p.get("px_ltp"), "unrealized_pnl": u, "updated_at": _now()}})
        n["marked"] += 1
    return n


_lock = asyncio.Lock()
_indexed = False


async def sync(entries: bool = True, only: str | None = None) -> dict:
    """Copy every desk into each of its books once (both Top-10 books, then any picked books)."""
    global _indexed
    if not _indexed:
        _indexed = True
        await ensure_indexes()
    out: dict = {}
    async with _lock:
        for key, d in DESKS.items():
            if only and key != only:
                continue
            for book in book_keys(key):
                try:
                    out[f"{key}:{book}"] = await _sync_book(d, book, entries)
                except Exception as exc:  # noqa: BLE001 - one desk's bad row must not stop the rest
                    logger.warning("[top10_books] %s %s failed: %s", key, book, exc, exc_info=True)
                    out[f"{key}:{book}"] = {"error": str(exc)[:200]}
            for book in book_keys(key):
                try:
                    await _snapshot(d, book)
                except Exception:  # noqa: BLE001
                    logger.warning("[top10_books] snapshot %s %s failed", key, book, exc_info=True)
    return out


async def _snapshot(d: Desk, book: str) -> None:
    s = await summary(d.key, book)
    last = await EQUITY.find_one({"desk": d.key, "book": book}, sort=[("ts", -1)])
    stale = last is None or (naive_utc(_now()) - naive_utc(last["ts"])) > timedelta(minutes=30)
    if stale or abs((last or {}).get("equity", 0.0) - s["equity"]) > 0.005:
        await EQUITY.insert_one({"ts": _now(), "desk": d.key, "book": book, "equity": s["equity"],
                                 "realized": s["realized_pnl"], "unrealized": s["unrealized_pnl"],
                                 "open_positions": s["open_positions"]})


def _market_minutes() -> bool:
    t = datetime.now(IST)
    if t.weekday() >= 5:
        return False
    hm = t.hour * 60 + t.minute
    return 9 * 60 <= hm <= 23 * 60 + 59          # NSE day + MCX evening


async def loop() -> None:
    """Every minute in market hours (NSE, then MCX's evening), every ten minutes otherwise."""
    await asyncio.sleep(20)
    while True:
        if ENABLED:
            try:
                await sync(entries=True)
            except Exception:  # noqa: BLE001
                logger.warning("[top10_books] cycle failed", exc_info=True)
        await asyncio.sleep(60 if _market_minutes() else 600)


# -- read models ---------------------------------------------------------------------------------


async def summary(desk_key: str, book: str) -> dict:
    book = normalize_book(book, desk_key)
    d = book_desk(DESKS[desk_key], book)
    pb = picked_book(desk_key, book)
    cap = book_capital(desk_key, book)
    realized = unrealized = deployed = fees = gross = 0.0
    open_n = closed_n = wins = 0
    async for r in POSITIONS.find({"desk": d.key, "book": book}):
        if r.get("status") == "OPEN":
            open_n += 1
            deployed += r.get("capital_deployed") or 0.0
            unrealized += r.get("unrealized_pnl") or 0.0
        else:
            closed_n += 1
            v = r.get("realized_pnl") or 0.0
            realized += v
            wins += 1 if v > 0 else 0
            fees += r.get("fees") or 0.0
            gross += r.get("gross_pnl") or 0.0
    skipped = {k: 0 for k in SKIP_REASONS}
    async for s in SCORES.find({"desk": d.key, "book": book}, {"skipped": 1}):
        for k, v in (s.get("skipped") or {}).items():
            if k in skipped:
                skipped[k] += int(v or 0)
    start = await STATE.find_one({"_id": f"start:{d.key}:{book}"})
    started = start.get("started_at") if start else None
    equity = cap + realized + unrealized
    keys = book_keys(desk_key)
    return {
        "desk": d.key, "desk_label": d.label, "book": book, "books": keys, "label": book_label(desk_key, book),
        "book_labels": {k: book_label(desk_key, k) for k in keys}, "mode": "paper", "enabled": ENABLED,
        "instrument": d.instrument, "cost_basis": d.cost_basis, "board": d.board, "notes": list(d.notes),
        # a picked book: the owner's own picks, and where each came from (None on the Top-10 books)
        "picked": pb is not None, "pick_rule": pb.pick_rule if pb else None,
        "group": (pb.group or None) if pb else None,
        "picked_from": (pb.source or None) if pb else None,
        "picked_at": pb.picked_at if pb else PICKED_AT, "roster": list(d.roster), "strategies": len(d.picks),
        "pick_names": [p.name for p in d.picks],
        "max_open_positions": d.max_open, "position_cap": round(position_cap(d, book), 2),
        "skip_expiry_day": d.skip_expiry_day,
        "desk_capital": cap, "equity": round(equity, 2), "realized_pnl": round(realized, 2),
        "unrealized_pnl": round(unrealized, 2), "gross_pnl": round(gross, 2), "fees": round(fees, 2),
        "deployed": round(deployed, 2), "available_cash": round(cap + realized - deployed, 2),
        "open_positions": open_n, "closed_positions": closed_n, "wins": wins,
        "roi_pct": round((equity - cap) / cap * 100, 4) if cap else 0.0, "skipped": skipped,
        "copying_since": (naive_utc(started).replace(tzinfo=timezone.utc).isoformat() if started else None),
    }


async def leaderboard(desk_key: str, book: str) -> list[dict]:
    """The picks, in pick order, each with its record in this book and where it stood when picked."""
    book = normalize_book(book, desk_key)
    d = book_desk(DESKS[desk_key], book)
    cap = book_capital(desk_key, book)
    rec: dict[str, dict] = {p.key: {"trades": 0, "wins": 0, "net": 0.0, "gross": 0.0, "fees": 0.0, "open": 0}
                            for p in d.picks}
    async for r in POSITIONS.find({"desk": d.key, "book": book}):
        x = rec.get(r.get("key"))
        if x is None:
            continue
        if r.get("status") == "OPEN":
            x["open"] += 1
            continue
        v = r.get("realized_pnl") or 0.0
        x["trades"] += 1
        x["wins"] += 1 if v > 0 else 0
        x["net"] += v
        x["gross"] += r.get("gross_pnl") or 0.0
        x["fees"] += r.get("fees") or 0.0
    sk: dict[str, dict] = {}
    async for s in SCORES.find({"desk": d.key, "book": book}, {"key": 1, "skipped": 1}):
        sk[s["key"]] = {k: int((s.get("skipped") or {}).get(k, 0)) for k in SKIP_REASONS}
    rows = []
    for p in d.picks:
        x = rec[p.key]
        skipped = sk.get(p.key) or {k: 0 for k in SKIP_REASONS}
        rows.append({
            "key": p.key, "strategy_id": p.key, "name": p.name,
            "picked_rank": p.rank, "picked_score": p.score, "picked_trades": p.trades,
            "picked_bp": p.bp, "picked_net_pnl": p.net,
            "trades": x["trades"], "wins": x["wins"], "win_rate": round(x["wins"] / x["trades"], 4) if x["trades"] else 0.0,
            "net_pnl": round(x["net"], 2), "gross_pnl": round(x["gross"], 2), "fees": round(x["fees"], 2),
            "roi_pct": round(x["net"] / cap * 100, 4) if cap else 0.0, "open_positions": x["open"],
            "skipped": skipped, "skipped_total": sum(skipped.values()),
        })
    return rows


def groups(desk_key: str) -> dict[str, list[str]]:
    """A desk's picked books that are shown together, by group, in their defined order."""
    out: dict[str, list[str]] = {}
    for key, pb in PICKED_BOOKS.get(desk_key, {}).items():
        if pb.group:
            out.setdefault(pb.group, []).append(key)
    return out


async def accounts(desk_key: str, group: str) -> list[dict]:
    """Every account of one group on a desk, each with its summary - one call for an overview table."""
    keys = groups(desk_key).get(group, [])
    return list(await asyncio.gather(*(summary(desk_key, k) for k in keys)))


def _jsonable(doc: dict) -> dict:
    doc.pop("_id", None)
    for k, v in list(doc.items()):
        if isinstance(v, datetime):
            doc[k] = naive_utc(v).replace(tzinfo=timezone.utc).isoformat()
    return doc


async def positions(desk_key: str, book: str, status: str = "OPEN", limit: int = 200) -> list[dict]:
    book = normalize_book(book, desk_key)
    q: dict = {"desk": desk_key, "book": book}
    if status.upper() != "ALL":
        q["status"] = status.upper()
    sort_key = "opened_at" if status.upper() == "OPEN" else "closed_at"
    return [_jsonable(r) async for r in POSITIONS.find(q).sort(sort_key, -1).limit(limit)]


async def group_positions(desk_key: str, group: str, status: str = "OPEN", limit: int = 200) -> list[dict]:
    """The positions of every account in one group, newest first, each carrying its `book` (29 Nov 2026: the
    Ready to live strategies account, whose fifteen strategies each trade their own Rs 50,000)."""
    keys = groups(desk_key).get(group, [])
    if not keys:
        return []
    q: dict = {"desk": desk_key, "book": {"$in": keys}}
    if status.upper() != "ALL":
        q["status"] = status.upper()
    sort_key = "opened_at" if status.upper() == "OPEN" else "closed_at"
    return [_jsonable(r) async for r in POSITIONS.find(q).sort(sort_key, -1).limit(limit)]


async def ensure_indexes() -> None:
    """Best effort: an index failure must never stop the books."""
    try:
        await POSITIONS.create_index([("desk", 1), ("book", 1), ("parent_position_id", 1)],
                                     name="t10_parent_unique", unique=True)
        await POSITIONS.create_index([("desk", 1), ("book", 1), ("status", 1)], name="t10_desk_book_status")
        await SCORES.create_index([("desk", 1), ("book", 1), ("key", 1)], name="t10_score_key", unique=True)
        await EQUITY.create_index([("desk", 1), ("book", 1), ("ts", -1)], name="t10_equity_ts")
    except Exception:  # noqa: BLE001
        logger.warning("[top10_books] index creation skipped", exc_info=True)
