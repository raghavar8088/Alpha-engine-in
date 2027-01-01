"""Indian Market Option Live Trading — REAL MONEY: Premium Strategies' Nifty and Bank Nifty books, copied into real
NFO option orders on Angel One.

Built 12 Dec 2026 at the owner's request ("create a module below the Delta Exchange Live Trading ... the Indian market
option live trading ... live trading from the Angel One live data with the real money in Angel One, same like the
Live Trading module"). The same day the owner chose its six strategies, each with its own On/Off switch and lots,
like the Delta Exchange desk:

    AX-03   NIFTY       9:30-10:00 range break, fixed 25-point scalp (AbhishekXTrades)
    FP-01   NIFTY       Spot touches the daily pivot, R1 or S1: 60-point bracket, ATM option proxy (FessorPro)
    G39-01  BANKNIFTY   Morning reversal candle at a level, 5-minute index, to 12:00 (PKR Trading)
    UP-01   NIFTY       The 9:15 open-price cross, out by 9:30, options with an index proxy (Upsurge Club)
    TS-02   NIFTY       First 1-hour range sweep fade on 1-hour candles (The Trading School)

None of them was tested for real money: the paper records are days to weeks long. Every strategy starts OFF and
takes a real trade only after the owner switches it on.

On 14 Dec 2026 the owner added two strategies of the NIFTY 50 Option Scalping desk (nifty_scalp_engine), after their
backtest on the recorded option chain ("add this strategies for the live trading with real money to this module"):

    ns_10m_40  NIFTY_SCALP  Morning / Evening Star · 10 minutes
    ns_1m_46   NIFTY_SCALP  Round Number Break · 1 minute

Their backtest made money only in some timings, after deep falls, and much of it on expiry-day options; they too
start OFF.

OPTION BUYING ONLY since 16 Dec 2026: the owner's sixth strategy, AT2-03 (NIFTY_OPTS, AlgoTest's VWAP straddle), SOLD an
at-the-money straddle; he had it taken off this desk ("remove this strategy from the live and paper trading in this
module") before it ever traded here. BUY_ONLY refuses any paper trade that would open by selling an option; the selling
code below (margin, a straddle's legs together) stays, tested, for if he ever asks for a seller again.

WHERE THE TRADES COME FROM. The Premium paper desk (premium-paper-service) writes each paper trade to `premium_trades`
in the box's own MongoDB (premium_paper._database). This desk copies the trades the paper account took (qty > 0) of a
switched-on book, entered today and still open. Its index group runs every 5 minutes, so a paper entry reaches this
desk up to about 5 minutes after it was made; COPY_WINDOW_S allows for that, and a trade the price has run away from
waits (more than MAX_DRIFT_R of its stop distance) or is skipped (beyond its stop, at its target).

The NIFTY_SCALP books read the NIFTY 50 Option Scalping desk instead: its OPEN positions in `nifty_scalp_positions`
(the backend's own database), of the switched-on strategy, opened inside COPY_WINDOW_S. That desk buys the option
nearest the money of the nearest expiry, the expiry day included, at its own cycle (every 3-10 minutes), and closes it
when its cycle sees the premium at its target or stop, at 15:15, or at its time stop. A position is copied only when its
strategy_name is the pick's own name: the desk's ids are ns_<timeframe>_<template index>, so a template inserted there
would repoint an id at another rule, and that is never copied.

WHAT IS BOUGHT OR SOLD
  * Index books (NIFTY, BANKNIFTY): the paper trades the index itself. A long buys the at-the-money CALL, a short the
    at-the-money PUT, of the nearest expiry (the next one on an expiry day: SKIP_EXPIRY_DAY). The position follows
    the paper trade's index stop and target on Angel's live index.
  * Contract books (NIFTY_OPT bought, NIFTY_OPTS sold): the same contract as the paper trade, bought or sold, held to
    the paper trade's premium stop and target on Angel's live option price. A straddle is two paper trades, one per
    leg; both are checked for margin together and sold together. Selling needs BUY_ONLY off: no strategy sells today.
  * NIFTY_SCALP books: the same contract the scalping desk bought, bought, and sold when the scalping desk sells it
    (no stop or target of this desk's own: MARKETS exit_levels False). That desk checks its premium target and stop only
    at each cycle, so its paper exits often pass them; following its close keeps the real trade the paper's trade, as
    the backtest the owner chose them on measured it.
  Every position also closes when its paper trade closes, when the paper trade disappears (MISSING_GRACE_S), at the
  desk's own square-off (SQUARE_OFF_HHMM), or on the owner's Close.

ORDERS. Angel One said in April 2026 that market orders are not allowed for API algos, so every order is a
marketable LIMIT (ORDER_TYPE): a buy a little above the best offer, a sell a little below the best bid, at the
contract's tick. An order not filled within its wait is cancelled; an entry is then given up (a partial fill is kept
at what filled) and an exit is sent again at a fresh price. Every order carries its own `ordertag`, so an order whose
reply was lost is found in Angel's order book rather than sent twice. Product INTRADAY: Angel squares F&O intraday
positions off itself at 15:20, and this desk sends no exit after EXIT_LAST_HHMM; what Angel closes is booked at
Angel's own fills (broker first, below).

SAFETY
  * Each strategy has its own switch and lots, saved in `option_live_settings`; all start OFF. Main Control's switch
    for the module stops new entries (open positions are still managed to their exits).
  * A claim per paper trade (`option_live_state`, "copy|<paper id>") is written BEFORE the order, so a paper trade is
    never ordered twice: not by a restart, not by a retry.
  * BROKER FIRST: Angel's own position book is read before exits. A contract Angel shows flat while the ledger holds
    it was closed by Angel (its 15:20 square-off, or a margin call): it is booked at Angel's own closing fills and no
    order is sent. Anything that does not add up is marked, and a marked position gets no automatic exit.
  * Charges on every close: Angel's option rate card (angel_fees.option_round_trip), the contract note is the final
    word.
  * Money: a buy needs its premium in Angel's available cash; a sale needs the margin Angel's own calculator quotes.
  * No daily loss stop and no automatic switch-off (the owner's standing rules). Warnings are shown instead.

ADDED FROM THE PREMIUM STRATEGIES PAGE (1 Jan 2027, the owner: "when I can add the strategies to the Indian Market Option
Live Trading module for the live trading, same like crypto and gold"). Every row of that page's Options & F&O boards has the
control of the Crypto and Gold boards (frontend DeltaAddPick.tsx); add_pick, remove_pick and page_picks are its server side.
  * An added strategy is a document of `option_live_settings` with page=True. It joins PICKS and PICKS_BY_BOOK at every read
    of the settings (so at every tick, and after a restart), and is then a strategy like the ones above: its own switch and
    lots, the same claims, orders, broker checks and square-off. Taking it off leaves its closed trades in the totals.
  * Offered: NIFTY and BANKNIFTY (index signals: the ATM option, or the strike the strategy's own rule names, OWN_STRIKE), and
    every paper market whose trades are bought Nifty options (market_of). Not offered: sellers (BUY_ONLY), trades held for
    days (this desk is flat every afternoon), a spread (NOT_ADDED, NOT_ADDED_BOOKS).
  * Many of those option buyers have no stop on the option itself (theirs is on the index, or it is a time), and some move it
    while the trade runs. So an added contract strategy has its own copy rule (page_check: at most PAGE_DRIFT away from the
    paper's price, and never more than half of the way to its stop), follows the stop and target its paper trade has NOW
    (_levels), and without them sells when the paper trade is closed.
  * A paper trade bought in several parts is several records, and each part is bought at the strategy's lots.
The strategies written in this file behave exactly as before.

Collections: option_live_positions, option_live_state, option_live_settings, option_live_events (an order log).
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from statistics import median
from uuid import uuid4

from app.core.db import db, instruments_collection, nifty_scalp_positions_collection
from app.services.angel_client import AngelAPIError, angel_client
from app.services.angel_fees import option_round_trip

logger = logging.getLogger("option_live")

IST = timezone(timedelta(hours=5, minutes=30))
DESK = "option_live"                      # the Main Control key

positions_coll = db["option_live_positions"]
state_coll = db["option_live_state"]
settings_coll = db["option_live_settings"]
events_coll = db["option_live_events"]
scalp_positions_coll = nifty_scalp_positions_collection     # the NIFTY 50 Option Scalping desk's positions (read only)
telegram_positions_coll = db["telegram_live_positions"]     # the Telegram live desk's positions (read only)
SCALP_ID = "ns:"                                            # a scalping-desk position's paper id here: "ns:<position_id>"


class OptionLiveError(RuntimeError):
    """A request this desk refuses, with a reason the page can show."""


# ── the strategies (the owner's 12 Dec 2026 list) ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Pick:
    acct: str            # the paper account (premium_trades.acct; for NIFTY_SCALP the scalping desk's strategy_id)
    mkt: str             # its paper book's market (premium_trades.mkt; NIFTY_SCALP for the scalping desk)
    name: str
    channel: str = ""
    added: str = "2026-12-12"
    page: bool = False   # added from the Premium Strategies page (add_pick), not written in this file

    @property
    def book(self) -> str:
        return f"{self.acct}|{self.mkt}"

    @property
    def kind(self) -> str:
        return market_of(self.mkt)["kind"]

    @property
    def underlying(self) -> str:
        return market_of(self.mkt)["underlying"]

    @property
    def scalp(self) -> bool:
        """A book of the NIFTY 50 Option Scalping desk (nifty_scalp_positions), not of the Premium paper desk."""
        return market_of(self.mkt).get("source") == "nifty_scalp"


# "exit_levels" (default True): the position also closes at the paper trade's stop and target on Angel's live price.
# False (NIFTY_SCALP): only when the paper trade closes, at the square-off or on the owner's Close.
MARKETS: dict[str, dict] = {
    "NIFTY": {"kind": "index", "underlying": "NIFTY",
              "label": "Nifty index signal: buys the ATM call (long) or put (short)"},
    "BANKNIFTY": {"kind": "index", "underlying": "BANKNIFTY",
                  "label": "Bank Nifty index signal: buys the ATM call (long) or put (short)"},
    "NIFTY_OPT": {"kind": "contract", "underlying": "NIFTY",
                  "label": "Nifty options bought: the paper trade's own contract"},
    "NIFTY_OPTS": {"kind": "contract", "underlying": "NIFTY",
                   "label": "Nifty options sold: the paper trade's own contracts (straddle legs sold together)"},
    "NIFTY_SCALP": {"kind": "contract", "underlying": "NIFTY", "source": "nifty_scalp", "exit_levels": False,
                    "label": "NIFTY 50 Option Scalping desk: buys the same option it buys (the one nearest the money, "
                             "nearest expiry, the expiry day included) and sells it when that desk sells"},
}

# The Premium paper desk keeps some option buyers under a market name of their own (NIFTY_S50, NIFTY_R41, ...: a name a
# set of strategies). Their trades are those of NIFTY_OPT: bought, each naming its own Nifty option. A set that comes later
# is read the same way; what this desk cannot trade is refused by name, and BUY_ONLY refuses any sale at the order.
OWN_NAME_MARKET = re.compile(r"NIFTY_[A-Z0-9]+")
NOT_ADDED: dict[str, str] = {
    "NIFTY_OPTS": "it sells options, and this desk only buys them",
    "NIFTY_D": "it holds its trades for days, and this desk closes everything the same afternoon",
    "NIFTY_SCALP": "it belongs to the NIFTY 50 Option Scalping desk, not to Premium Strategies",
    "NIFTY_IXO": "that is the option record of an index strategy; the strategy itself is added as NIFTY",
}
NOT_ADDED_BOOKS: dict[str, str] = {
    "FY-02|NIFTY": "its rule is a spread: it also sells an option, and this desk only buys them",
}
# The index strategies whose own rule names another strike than the one at the money: the paper desk's list
# (premium-paper-service/ix_options.OWN), so that the real option is the one their row shows.
OWN_STRIKE: dict[str, tuple[str, int]] = {
    "PR-09|NIFTY": ("itm", 200), "TR-01|BANKNIFTY": ("itm", 100), "TE-01|BANKNIFTY": ("itm", 100),
    "J08-05|NIFTY": ("otm", 100), "J08-05|BANKNIFTY": ("otm", 200), "UX-01|NIFTY": ("premium", 250),
}
PREMIUM_STRIKES = 20                              # "premium": the strikes at the money and deeper that are priced


def market_of(mkt: str) -> dict | None:
    """What this desk does with a paper market; None for one it cannot trade."""
    m = MARKETS.get(mkt)
    if m is None and mkt not in NOT_ADDED and OWN_NAME_MARKET.fullmatch(mkt or ""):
        return MARKETS["NIFTY_OPT"]
    return m


UNDERLYINGS: dict[str, dict] = {
    "NIFTY": {"index_token": "99926000", "step": 50},
    "BANKNIFTY": {"index_token": "99926009", "step": 100},
}

PICKS: tuple[Pick, ...] = (
    Pick("AX-03", "NIFTY", "9:30-10:00 range break, fixed 25-point scalp", "AbhishekXTrades"),
    Pick("FP-01", "NIFTY", "Spot touches the daily pivot, R1 or S1: 60-point OCO bracket (ATM option proxy), 1:1, "
         "one a day", "FessorPro"),
    Pick("G39-01", "BANKNIFTY", "Morning reversal candle at a level (5-minute index, to 12:00): previous close, the "
         "day's open or a 500-point level, confirmed by the next close; 40 points", "PKR Trading"),
    Pick("UP-01", "NIFTY", "The 9:15 open-price cross, out by 9:30 (options, index proxy)", "Upsurge Club"),
    Pick("TS-02", "NIFTY", "First 1-hour range sweep fade on 1-hour candles", "The Trading School"),
    # 14 Dec 2026 (the owner): two NIFTY 50 Option Scalping strategies. The name must be the scalping desk's own
    # strategy_name exactly - a position under another name is never copied (see _paper_entries).
    Pick("ns_10m_40", "NIFTY_SCALP", "Morning / Evening Star · 10 minutes", "NIFTY 50 Option Scalping",
         added="2026-12-14"),
    Pick("ns_1m_46", "NIFTY_SCALP", "Round Number Break · 1 minute", "NIFTY 50 Option Scalping",
         added="2026-12-14"),
)
PICKS_BY_BOOK: dict[str, Pick] = {p.book: p for p in PICKS}

# ── settings ───────────────────────────────────────────────────────────────────────────────────────────────────────

TICK_S = float(os.getenv("OPTION_LIVE_TICK_S", "10"))
START_DELAY_S = 60.0
SESSION = ("09:15", "15:30")                      # IST: the loop works only in these hours of a trading day
ENTRY_CUTOFF_HHMM = os.getenv("OPTION_LIVE_ENTRY_CUTOFF", "15:00")
SQUARE_OFF_HHMM = os.getenv("OPTION_LIVE_SQUARE_OFF", "15:12")
EXIT_LAST_HHMM = "15:18"                          # no exit order after this: Angel squares F&O intraday off at 15:20
COPY_WINDOW_S = float(os.getenv("OPTION_LIVE_COPY_WINDOW_S", "1200"))
MAX_DRIFT_R = 0.5
PAGE_DRIFT = 0.10                                 # added from the page, option contracts: at most 10% from the paper's price
MISSING_GRACE_S = 300.0
EARLY_GRACE_S = 1500.0                            # the same for an entry bought at the touch (option_live_fast), before the
#                                                   paper desk has written the trade: it takes one for up to 20 minutes
ENTRY_WAIT_S = float(os.getenv("OPTION_LIVE_ENTRY_WAIT_S", "30"))
EXIT_WAIT_S = float(os.getenv("OPTION_LIVE_EXIT_WAIT_S", "20"))
CANCEL_RESEND_S = 15.0
UNKNOWN_GRACE_S = 120.0                           # an order whose reply was lost, looked for in the order book this long
EXIT_RETRY_S = 30.0                               # after Angel rejects an exit
BROKER_CHECK_S = 30.0
BOOK_LATE_S = 20.0                       # so long after a purchase Angel's position book may still show the time before it
ENTRY_PAD = 0.02                                  # a buy's limit 2% above the best offer, a sale's 2% below the bid
EXIT_PAD, EXIT_PAD_STEP, EXIT_PAD_MAX = 0.03, 0.02, 0.15
ORDER_TYPE = os.getenv("OPTION_LIVE_ORDER_TYPE", "LIMIT").strip().upper()
PRODUCT = "INTRADAY"
MAX_LOTS = int(os.getenv("OPTION_LIVE_MAX_LOTS", "20"))      # the stepper's top: one order stays under the freeze qty
SKIP_EXPIRY_DAY = os.getenv("OPTION_LIVE_SKIP_EXPIRY_DAY", "on").strip().lower() not in ("off", "0", "false", "no")
BUY_ONLY = True                                   # the owner, 16 Dec 2026: no strategy here opens by selling an option
COSTS_TTL_S = 120.0
FUNDS_TTL_S = 20.0
PAPER_STATS_TTL_S = 300.0

ORDER_PATH = "/rest/secure/angelbroking/order/v1/placeOrder"
CANCEL_PATH = "/rest/secure/angelbroking/order/v1/cancelOrder"

LIVE = ("PENDING", "OPEN")                        # statuses this desk still manages
TERMINAL = ("complete", "rejected", "cancelled", "canceled")

_lock = asyncio.Lock()                            # every order decision runs under it: never two exits for one position
_broker_at = -1e9
_waiting: dict[str, str] = {}                     # paper trade id -> why its copy is still waiting (this process)
_expiry_cache: dict[str, tuple[float, list[str]]] = {}
_costs_cache: dict = {"at": -1e9, "data": None}
_funds_cache: dict = {"at": -1e9, "data": None}
_paper_cache: dict = {"at": -1e9, "data": None}
_last_tick: dict = {}
_levels: dict[str, tuple[float, float | None]] = {}          # open paper trade id -> (stop, target) it has now (page picks)
_reads = 0                                        # reads of the settings started, and the newest one joined (_join_page)
_joined = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ist() -> datetime:
    return datetime.now(IST)


def _mono() -> float:
    return time.monotonic()


def _today() -> str:
    return _ist().date().isoformat()


def _aware(x):
    if isinstance(x, datetime) and x.tzinfo is None:
        return x.replace(tzinfo=timezone.utc)
    return x


def _iso(x) -> str | None:
    x = _aware(x)
    return x.isoformat() if isinstance(x, datetime) else None


def _ist_day(x) -> str:
    x = _aware(x)
    return x.astimezone(IST).date().isoformat() if isinstance(x, datetime) else ""


def _clamp_lots(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 1
    return min(MAX_LOTS, max(1, n))


# ── contracts and prices ─────────────────────────────────────────────────────────────────────────────────────────

_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def angel_symbol(under: str, expiry: str, strike: float, opt: str) -> str:
    """Angel's NFO trading symbol: NIFTY + 15DEC26 + 25600 + CE."""
    d = date.fromisoformat(expiry)
    k = float(strike)
    ks = str(int(k)) if k.is_integer() else f"{k:g}"
    return f"{under}{d.day:02d}{_MONTHS[d.month - 1]}{d.year % 100:02d}{ks}{opt}"


def parse_paper_symbol(sym: str) -> tuple[str, str, float, str] | None:
    """'NIFTY 15DEC26 25600 CE' -> ('NIFTY', '2026-12-15', 25600.0, 'CE'); None for anything else."""
    parts = str(sym or "").split()
    if len(parts) != 4 or parts[3] not in ("CE", "PE"):
        return None
    try:
        exp = datetime.strptime(parts[1].title(), "%d%b%y").date().isoformat()
        strike = float(parts[2])
    except ValueError:
        return None
    return parts[0], exp, strike, parts[3]


def atm_strike(spot: float, step: int) -> float:
    return float(math.floor(spot / step + 0.5) * step)


def tick_rupees(raw) -> float:
    """A contract's price step in RUPEES. The instrument master keeps it in PAISE (Dhan's SEM_TICK_SIZE: 5.0 is
    Rs 0.05; stock_options.py and commodity_positions.py read it the same way). Read as rupees, 5.0 put every limit
    on a Rs 5 step: a sale of an option bid under about Rs 5 was priced above its bid and could never fill (13 Dec
    2026). A value under 1 is taken as rupees already."""
    try:
        t = float(raw)
    except (TypeError, ValueError):
        return 0.05
    if not t > 0:
        return 0.05
    return round(t / 100.0, 4) if t >= 1 else t


def _tick_round(px: float, tick: float, up: bool) -> float:
    tick = tick if tick and tick > 0 else 0.05
    n = px / tick
    n = math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)
    return round(max(n, 1) * tick, 2)


def order_limit(side: str, q: dict | None, tick: float, pad: float) -> float | None:
    """A marketable limit: a buy `pad` above the best offer (else the last trade), a sale `pad` below the best bid."""
    if not q:
        return None
    if side == "BUY":
        ref = q.get("ask") or q.get("ltp")
        return _tick_round(float(ref) * (1 + pad), tick, up=True) if ref else None
    ref = q.get("bid") or q.get("ltp")
    return _tick_round(float(ref) * (1 - pad), tick, up=False) if ref else None


async def _expiries(under: str) -> list[str]:
    hit = _expiry_cache.get(under)
    if hit and _mono() - hit[0] < 600:
        return hit[1]
    vals = await instruments_collection.distinct(
        "expiry", {"asset_class": "INDEX_OPTION", "underlying_symbol": under})
    out = sorted(v for v in vals if isinstance(v, str))
    _expiry_cache[under] = (_mono(), out)
    return out


async def pick_expiry(under: str, today: str) -> str | None:
    """The nearest listed expiry; on an expiry day the next one (SKIP_EXPIRY_DAY)."""
    ahead = [e for e in await _expiries(under) if e >= today]
    if SKIP_EXPIRY_DAY and ahead and ahead[0] == today:
        ahead = ahead[1:]
    return ahead[0] if ahead else None


async def nearest_expiry(under: str, today: str) -> str | None:
    """The nearest listed expiry, the expiry day included: the one the NIFTY 50 Option Scalping desk buys."""
    ahead = [e for e in await _expiries(under) if e >= today]
    return ahead[0] if ahead else None


async def find_contract(under: str, expiry: str, strike: float, opt: str) -> tuple[dict | None, str | None]:
    """The contract record with its Angel token, or (None, why)."""
    doc = await instruments_collection.find_one({
        "asset_class": "INDEX_OPTION", "underlying_symbol": under, "expiry": expiry,
        "strike": float(strike), "option_type": opt})
    want = angel_symbol(under, expiry, strike, opt)
    if not doc:
        return None, f"no contract record for {want}"
    if not doc.get("angel_token"):
        return None, f"{want} has no Angel token yet (the instrument sync stamps it)"
    ts = str(doc.get("angel_tradingsymbol") or "")
    if ts and ts != want:
        # The record's token belongs to some other contract: ordering it would trade the wrong thing.
        return None, f"the contract record disagrees: wanted {want}, Angel's symbol on file is {ts}"
    lot = int(doc.get("lot_size") or 0)
    if lot <= 0:
        return None, f"{want} has no lot size on file"
    return {"tradingsymbol": want, "token": str(doc["angel_token"]),
            "exchange": doc.get("angel_exchange") or "NFO", "underlying": under, "expiry": expiry,
            "strike": float(strike), "option_type": opt, "lot_size": lot,
            "tick_size": tick_rupees(doc.get("tick_size"))}, None


async def _quotes(nfo_tokens=(), unders=()) -> dict[str, dict]:
    """Angel FULL quotes: {token: {ltp, bid, ask, ...}}; index tokens for the underlyings."""
    req: dict[str, list[str]] = {}
    nfo = sorted({str(t) for t in nfo_tokens if t})
    idx = sorted({UNDERLYINGS[u]["index_token"] for u in unders if u in UNDERLYINGS})
    if nfo:
        req["NFO"] = nfo
    if idx:
        req["NSE"] = idx
    if not req:
        return {}
    return await angel_client.full_quote(req) or {}


def _index_ltp(quotes: dict, under: str) -> float | None:
    q = quotes.get(UNDERLYINGS.get(under, {}).get("index_token", ""))
    v = float((q or {}).get("ltp") or 0.0)
    return v or None


# ── Angel calls ───────────────────────────────────────────────────────────────────────────────────────────────────


async def _event(kind: str, **kw) -> None:
    try:
        await events_coll.insert_one({"at": _now(), "kind": kind, **kw})
    except Exception:  # noqa: BLE001 - the log never stops an order decision
        logger.exception("[option_live] could not write the order log")


async def _send(contract: dict, side: str, qty: int, limit: float | None, purpose: str, pos_id: str) -> dict:
    """Send ONE real order. state: 'placed' (Angel gave an order id), 'rejected' (Angel refused the request: no order
    exists) or 'unknown' (the reply was lost: the order is looked for by its tag in Angel's order book)."""
    tag = "OL" + uuid4().hex[:10].upper()
    payload = {
        "variety": "NORMAL", "tradingsymbol": contract["tradingsymbol"], "symboltoken": str(contract["token"]),
        "transactiontype": side, "exchange": contract.get("exchange") or "NFO", "ordertype": ORDER_TYPE,
        "producttype": PRODUCT, "duration": "DAY",
        "price": f"{limit:.2f}" if ORDER_TYPE == "LIMIT" and limit else "0",
        "squareoff": "0", "stoploss": "0", "quantity": str(int(qty)), "ordertag": tag,
    }
    rec = {"tag": tag, "side": side, "qty": int(qty), "limit": limit, "placed_at": _now(), "order_id": None,
           "status": None, "filled": 0, "avg": 0.0, "cancel_sent_at": None, "error": None}
    try:
        body = await angel_client._post(ORDER_PATH, payload)
    except AngelAPIError as exc:
        msg = str(exc)
        # "Angel error: ..." is Angel's own status:false reply: the request was refused and no order exists. Anything
        # else (a non-JSON reply, a gateway error) may have reached Angel after all.
        rec.update(state="rejected" if msg.startswith("Angel error:") else "unknown", error=msg[:200])
    except Exception as exc:  # noqa: BLE001
        rec.update(state="unknown", error=f"{type(exc).__name__}: {exc}"[:200])
    else:
        oid = ((body or {}).get("data") or {}).get("orderid") if isinstance(body, dict) else None
        if oid:
            rec.update(state="placed", order_id=str(oid))
        else:
            rec.update(state="unknown", error=f"no order id in Angel's reply: {str(body)[:150]}")
    await _event("order", purpose=purpose, position_id=pos_id, tradingsymbol=contract["tradingsymbol"],
                 side=side, qty=int(qty), limit=limit, order_type=ORDER_TYPE, state=rec["state"],
                 order_id=rec["order_id"], tag=tag, error=rec["error"])
    level = logging.WARNING if rec["state"] == "placed" else logging.ERROR
    logger.log(level, "[option_live] REAL %s %s %s x%s @%s: %s %s", purpose, side, contract["tradingsymbol"], qty,
               limit, rec["state"], rec["order_id"] or rec["error"] or "")
    return rec


async def _cancel(order_id: str, pos_id: str) -> bool:
    try:
        await angel_client._post(CANCEL_PATH, {"variety": "NORMAL", "orderid": str(order_id)})
        ok, err = True, None
    except Exception as exc:  # noqa: BLE001 - the order is looked at again on the next tick
        ok, err = False, str(exc)[:200]
    await _event("cancel", position_id=pos_id, order_id=str(order_id), ok=ok, error=err)
    return ok


async def account_funds(force: bool = False) -> dict:
    """Angel's RMS funds, read fresh before every entry (force) and cached briefly for the page."""
    if not force and _funds_cache["data"] and _mono() - _funds_cache["at"] < FUNDS_TTL_S:
        return _funds_cache["data"]
    err = None
    for attempt in range(2):
        try:
            f = await angel_client.funds()
            data = {"ok": True, "available": float(f.get("availablecash") or 0.0),
                    "net": float(f.get("net") or 0.0), "utilised": float(f.get("utiliseddebits") or 0.0),
                    "m2m_realized": float(f.get("m2mrealized") or 0.0),
                    "m2m_unrealized": float(f.get("m2munrealized") or 0.0), "at": _iso(_now())}
            break
        except Exception as exc:  # noqa: BLE001
            err = exc
            if attempt == 0:
                await asyncio.sleep(0.5)
    else:
        data = {"ok": False, "available": 0.0, "net": 0.0, "error": str(err)[:160], "at": _iso(_now())}
    _funds_cache.update(at=_mono(), data=data)
    return data


async def sell_margin(legs: list[tuple[dict, int]]) -> float | None:
    """Angel's own margin for selling these legs together ((contract, qty) pairs); None when it cannot be read."""
    positions = [{"exchange": c.get("exchange") or "NFO", "qty": int(q), "price": 0, "productType": PRODUCT,
                  "token": str(c["token"]), "tradeType": "SELL", "orderType": "MARKET"} for c, q in legs]
    try:
        got = float(await angel_client.margin_batch(positions))
    except Exception as exc:  # noqa: BLE001
        logger.warning("[option_live] Angel margin calculator failed: %s", exc)
        return None
    # A throttled calculator answers 0, which can never be true for a sold option.
    return got if got > 0 else None


# ── the paper desk ────────────────────────────────────────────────────────────────────────────────────────────────


def _paper_db():
    """The box's local MongoDB that holds the Premium paper desk; None when not configured."""
    from app.api.routes.premium_paper import _database
    return _database()


def _paper_view(t: dict) -> dict:
    return {"id": t["_id"], "acct": t.get("acct"), "mkt": t.get("mkt"), "sym": t.get("sym"),
            "side": int(t.get("side") or 0), "entry": float(t.get("entry") or 0.0),
            "stop": float(t.get("stop") or 0.0), "target": float(t.get("target") or 0.0) or None,
            "entry_t": int(t.get("entry_t") or 0), "setup": t.get("setup"), "date": t.get("date")}


def _epoch(x) -> int:
    x = _aware(x)
    return int(x.timestamp()) if isinstance(x, datetime) else 0


def scalp_symbol(p: dict) -> str | None:
    """A scalping-desk position's contract as a paper symbol, 'NIFTY 15DEC26 25600 CE'; None when unreadable."""
    try:
        d = date.fromisoformat(str(p.get("expiry") or "")[:10])
        k = float(p.get("strike"))
    except (TypeError, ValueError):
        return None
    opt = str(p.get("option_type") or "")
    if opt not in ("CE", "PE") or k <= 0:
        return None
    ks = str(int(k)) if k.is_integer() else f"{k:g}"
    return f"NIFTY {d.day:02d}{_MONTHS[d.month - 1]}{d.year % 100:02d} {ks} {opt}"


def _scalp_view(p: dict, pick: Pick) -> dict | None:
    """A scalping-desk position as this desk's paper trade: a long of its own contract, with its premium stop/target."""
    sym = scalp_symbol(p)
    entry = float(p.get("entry_premium") or 0.0)
    if not sym or entry <= 0 or not p.get("position_id"):
        return None
    return {"id": SCALP_ID + str(p["position_id"]), "acct": pick.acct, "mkt": pick.mkt, "sym": sym, "side": 1,
            "entry": entry, "stop": float(p.get("stop_premium") or 0.0),
            "target": float(p.get("target_premium") or 0.0) or None, "entry_t": _epoch(p.get("opened_at")),
            "setup": p.get("template"), "date": p.get("opened_on")}


_name_warned: set[str] = set()


async def _paper_entries(books: set[str], since_t: int) -> list[dict]:
    picks = [PICKS_BY_BOOK[b] for b in books if b in PICKS_BY_BOOK]
    prem = {p.book for p in picks if not p.scalp}
    scalp = {p.acct: p for p in picks if p.scalp}
    out: list[dict] = []
    if prem:
        pdb = _paper_db()
        if pdb is None:
            raise OptionLiveError("the Premium paper desk's database is not configured (FACTORY_MONGO_URL)")
        accts = sorted({b.split("|", 1)[0] for b in prem})
        q = {"acct": {"$in": accts}, "date": _today(), "open": True, "qty": {"$gt": 0}, "entry_t": {"$gte": since_t}}
        out += [_paper_view(t) async for t in pdb.premium_trades.find(q) if f"{t.get('acct')}|{t.get('mkt')}" in prem]
    if scalp:
        q = {"strategy_id": {"$in": sorted(scalp)}, "status": "OPEN", "opened_on": _today()}
        async for p in scalp_positions_coll.find(q):
            pick = scalp.get(p.get("strategy_id"))
            if pick is None:
                continue
            if p.get("strategy_name") != pick.name:
                # the desk's id now names another rule (a template was inserted there): never copied
                if p.get("position_id") not in _name_warned:
                    _name_warned.add(p.get("position_id"))
                    logger.warning("[option_live] %s position %s is '%s', not '%s': not copied", pick.acct,
                                   p.get("position_id"), p.get("strategy_name"), pick.name)
                continue
            v = _scalp_view(p, pick)
            if v is not None and v["entry_t"] >= since_t:
                out.append(v)
    out.sort(key=lambda t: (t["entry_t"], t["id"]))
    return out


async def _paper_status(ids: list[str]) -> tuple[dict[str, str], set[str]]:
    """(closed paper trades with their reason, every id the paper desk still has). Raises when unreadable."""
    closed: dict[str, str] = {}
    seen: set[str] = set()
    prem = [i for i in ids if not str(i).startswith(SCALP_ID)]
    scalp = [str(i)[len(SCALP_ID):] for i in ids if str(i).startswith(SCALP_ID)]
    if prem:
        pdb = _paper_db()
        if pdb is None:
            raise OptionLiveError("the Premium paper desk's database is not configured")
        now: dict[str, tuple[float, float | None]] = {}
        async for t in pdb.premium_trades.find({"_id": {"$in": list(prem)}},
                                               {"open": 1, "reason": 1, "stop": 1, "target": 1}):
            seen.add(t["_id"])
            if not t.get("open"):
                closed[t["_id"]] = t.get("reason") or "closed"
            else:
                now[t["_id"]] = (float(t.get("stop") or 0.0), float(t.get("target") or 0.0) or None)
        for i in prem:                                     # a trade the desk is writing anew just now keeps its last levels
            if i in now:
                _levels[i] = now[i]
            elif i in seen:
                _levels.pop(i, None)
    if scalp:
        sids = sorted({p.acct for p in PICKS if p.scalp})           # the (strategy_id, status) index, not a scan
        async for p in scalp_positions_coll.find({"strategy_id": {"$in": sids}, "position_id": {"$in": scalp}},
                                                 {"position_id": 1, "status": 1, "exit_reason": 1}):
            i = SCALP_ID + str(p["position_id"])
            seen.add(i)
            if p.get("status") != "OPEN":
                closed[i] = p.get("exit_reason") or "closed"
    return closed, seen


def copy_check(paper: dict, x: float | None, now_utc: datetime) -> tuple[str | None, bool]:
    """(why not, final) for copying a paper trade at live level `x` (the index for an index book, the option price for
    a contract book). (None, True) = copy it. A final reason is recorded once; a passing one is retried each tick while
    the paper entry is younger than COPY_WINDOW_S."""
    side, entry, stop, target = paper["side"], paper["entry"], paper["stop"], paper["target"]
    if side not in (1, -1) or entry <= 0 or stop <= 0 or entry == stop:
        return "the paper trade has no usable side, entry or stop", True
    age = now_utc.timestamp() - paper["entry_t"]
    if age > COPY_WINDOW_S:
        return f"the paper entry is more than {COPY_WINDOW_S / 60:.0f} minutes old", True
    if not x:
        return "no live price yet", False
    if side * (x - stop) <= 0:
        return "the price is already beyond the paper stop", True
    if target and side * (x - target) >= 0:
        return "the price is already at the paper target", True
    if abs(x - entry) > MAX_DRIFT_R * abs(entry - stop):
        return f"the price has moved more than {MAX_DRIFT_R:g} of the stop distance since the paper entry", False
    return None, True


def page_check(paper: dict, x: float | None, now_utc: datetime) -> tuple[str | None, bool]:
    """copy_check for an option contract of a strategy added from the page, at the option's live price `x`. Its paper trade
    may have no stop on the option, or one already moved to the entry or past it, so the distance to the stop cannot be the
    only measure: the price may be at most PAGE_DRIFT away from the paper's, and no further than MAX_DRIFT_R of the way to a
    stop below the entry. Such an option can be bought only."""
    side, entry, stop, target = paper["side"], paper["entry"], paper["stop"], paper["target"]
    if side != 1 or entry <= 0:
        return "the paper trade has no usable side or entry", True
    age = now_utc.timestamp() - paper["entry_t"]
    if age > COPY_WINDOW_S:
        return f"the paper entry is more than {COPY_WINDOW_S / 60:.0f} minutes old", True
    if not x:
        return "no live price yet", False
    if stop > 0 and x <= stop:
        return "the price is already beyond the paper stop", True
    if target and x >= target:
        return "the price is already at the paper target", True
    far = PAGE_DRIFT * entry
    if 0 < stop < entry:
        far = min(far, MAX_DRIFT_R * (entry - stop))
    if abs(x - entry) > far:
        return (f"the option is {abs(x / entry - 1) * 100:.0f}% {'above' if x > entry else 'below'} the paper's price "
                f"({far / entry * 100:.0f}% allowed)"), False
    return None, True


# ── settings (the page's switches and lots) ───────────────────────────────────────────────────────────────────────


def _join_page(rows: list[dict]) -> None:
    """PICKS and PICKS_BY_BOOK: the strategies written in this file, then those added from the page (not taken off since),
    the oldest first. Without an await inside, so no other part of the desk ever sees half of it."""
    global PICKS
    own = tuple(p for p in PICKS if not p.page)
    have = {p.book for p in own}
    added = []
    for s in sorted((s for s in rows if s.get("page") and not s.get("removed_at")),
                    key=lambda s: (_iso(s.get("added_at")) or "", str(s["_id"]))):
        acct, _, mkt = str(s["_id"]).partition("|")
        if not acct or market_of(mkt) is None or s["_id"] in have:
            continue
        added.append(Pick(acct, mkt, str(s.get("name") or acct), str(s.get("channel") or ""),
                          added=_ist_day(s.get("added_at")), page=True))
    if tuple(added) == tuple(p for p in PICKS if p.page):
        return
    PICKS = own + tuple(added)
    now = {p.book for p in added}
    PICKS_BY_BOOK.update({p.book: p for p in added})
    for b in [b for b, p in PICKS_BY_BOOK.items() if p.page and b not in now]:
        del PICKS_BY_BOOK[b]


async def settings_map() -> dict[str, dict]:
    """Every strategy's switch and lots. The strategies added from the page are read here, and join PICKS."""
    global _reads, _joined
    _reads += 1
    mine = _reads
    rows = [s async for s in settings_coll.find({})]
    if mine > _joined:                                     # an older read that ends after a newer one changes nothing
        _joined = mine
        _join_page(rows)
    out = {p.book: {"on": False, "lots": 1, "updated_at": None} for p in PICKS}
    for s in rows:
        cur = out.get(s["_id"])
        if cur is not None:
            cur.update(on=bool(s.get("on")), lots=_clamp_lots(s.get("lots", 1)), updated_at=_iso(s.get("updated_at")))
    return out


async def set_strategy(book: str, on: bool | None = None, lots: int | None = None) -> dict:
    if book not in PICKS_BY_BOOK:
        await settings_map()                               # added from the page, and not read yet since the start
    if book not in PICKS_BY_BOOK:
        raise OptionLiveError(f"{book} is not one of this desk's strategies")
    upd: dict = {"updated_at": _now()}
    if on is not None:
        upd["on"] = bool(on)
    if lots is not None:
        if int(lots) != lots or not 1 <= int(lots) <= MAX_LOTS:
            raise OptionLiveError(f"lots must be a whole number from 1 to {MAX_LOTS}")
        upd["lots"] = int(lots)
    await settings_coll.update_one({"_id": book}, {"$set": upd}, upsert=True)
    await _event("setting", book=book, on=upd.get("on"), lots=upd.get("lots"))
    logger.warning("[option_live] %s: %s", book, {k: v for k, v in upd.items() if k != "updated_at"})
    return (await settings_map())[book]


# ── the tick: orders, broker, exits, entries ──────────────────────────────────────────────────────────────────────


async def open_count() -> int:
    """Main Control's probe: positions this desk still manages."""
    return int(await positions_coll.count_documents({"status": {"$in": list(LIVE)}}))


async def _live_positions() -> list[dict]:
    return [p async for p in positions_coll.find({"status": {"$in": list(LIVE)}})]


async def _save(pos: dict, **fields) -> None:
    fields["updated_at"] = _now()
    pos.update(fields)
    await positions_coll.update_one({"_id": pos["_id"]}, {"$set": fields})


def _find_order(rec: dict, by_id: dict, by_tag: dict, book: list, linked: set, tsym: str) -> dict | None:
    if rec.get("order_id"):
        return by_id.get(str(rec["order_id"]))
    o = by_tag.get(rec["tag"])
    if o:
        return o
    # The order book may not echo the tag: a lone order of ours in shape (contract, side, size, price), not
    # linked to any position, is taken as it.
    cands = [o for o in book
             if str(o.get("tradingsymbol") or "") == tsym
             and str(o.get("transactiontype") or "").upper() == rec["side"]
             and int(float(o.get("quantity") or 0)) == rec["qty"]
             and rec.get("limit") is not None and abs(float(o.get("price") or 0) - float(rec["limit"])) < 1e-6
             and str(o.get("orderid") or "") not in linked]
    return cands[0] if len(cands) == 1 else None


def _ob(o: dict) -> tuple[str, int, float, str]:
    st = str(o.get("status") or o.get("orderstatus") or "").strip().lower()
    filled = int(float(o.get("filledshares") or 0))
    if st == "complete" and filled <= 0:
        filled = int(float(o.get("quantity") or 0))
    return st, filled, float(o.get("averageprice") or 0.0), str(o.get("text") or "")[:160]


async def _sync_orders(live: list[dict]) -> dict:
    """Bring every working order of ours up to date from Angel's order book: fills, rejections, cancels, waits."""
    need = [p for p in live if p["status"] == "PENDING" or p.get("exit_working")]
    if not need:
        return {"checked": 0}
    try:
        book = list(await angel_client.order_book() or [])
    except Exception as exc:  # noqa: BLE001 - nothing is decided without the book; the next tick reads again
        return {"checked": len(need), "error": f"order book unavailable: {exc}"[:200]}
    by_id = {str(o.get("orderid")): o for o in book if o.get("orderid")}
    by_tag = {str(o.get("ordertag")): o for o in book if o.get("ordertag")}
    linked: set[str] = set()
    async for p in positions_coll.find({"opened_on": _today()}):
        for rec in [p.get("entry") or {}, *(p.get("exit_orders") or [])]:
            if rec.get("order_id"):
                linked.add(str(rec["order_id"]))
    out = {"checked": len(need), "filled": 0, "void": 0, "closed": 0, "cancels": 0}
    now = _now()
    for p in need:
        tsym = p["contract"]["tradingsymbol"]
        if p["status"] == "PENDING":
            e = dict(p["entry"])
            o = _find_order(e, by_id, by_tag, book, linked, tsym)
            if o is None:
                if not e.get("order_id") and (now - _aware(e["placed_at"])).total_seconds() >= UNKNOWN_GRACE_S:
                    await _void(p, e, f"no order with tag {e['tag']} reached Angel (its order book, "
                                      f"{UNKNOWN_GRACE_S:.0f} s after sending)")
                    out["void"] += 1
                continue
            st, filled, avg, text = _ob(o)
            e.update(order_id=str(o.get("orderid")), status=st, filled=filled, avg=avg, text=text)
            linked.add(e["order_id"])
            if st in TERMINAL:
                if filled > 0:
                    await _opened(p, e, filled, avg)
                    out["filled"] += 1
                else:
                    await _void(p, e, f"Angel {st} the entry order" + (f": {text}" if text else "")
                                + ("" if st == "rejected" else f" (not filled at the limit {e.get('limit')})"))
                    out["void"] += 1
                continue
            waited = (now - _aware(e["placed_at"])).total_seconds() >= ENTRY_WAIT_S
            if (waited or p.get("close_requested")) and _cancel_due(e, now):
                e["cancel_sent_at"] = now
                e["cancel_ok"] = await _cancel(e["order_id"], p["_id"])
                out["cancels"] += 1
            await _save(p, entry=e)
            continue
        # an exit order is working
        orders = [dict(x) for x in p.get("exit_orders") or []]
        x = orders[-1]
        o = _find_order(x, by_id, by_tag, book, linked, tsym)
        if o is None:
            if not x.get("order_id") and (now - _aware(x["placed_at"])).total_seconds() >= UNKNOWN_GRACE_S:
                x.update(status="not found", error=(x.get("error") or "") + " | not in Angel's order book")
                await _save(p, exit_orders=orders, exit_working=False)
            continue
        st, filled, avg, text = _ob(o)
        x.update(order_id=str(o.get("orderid")), status=st, filled=filled, avg=avg, text=text)
        linked.add(x["order_id"])
        if st in TERMINAL:
            fills = list(p.get("exit_fills") or [])
            if filled > 0:
                fills.append({"qty": filled, "price": avg, "order_id": x["order_id"]})
            qty_open = int(p["qty_open"]) - filled
            upd: dict = {"exit_orders": orders, "exit_fills": fills, "exit_working": False, "qty_open": qty_open}
            if st == "rejected":
                upd.update(exit_rejects=int(p.get("exit_rejects") or 0) + 1, last_exit_error=text or "rejected",
                           next_exit_at=now + timedelta(seconds=EXIT_RETRY_S))
            await _save(p, **upd)
            if qty_open <= 0:
                await _book_close(p, basis="Angel's fills of this desk's exit orders")
                out["closed"] += 1
            continue
        if (now - _aware(x["placed_at"])).total_seconds() >= EXIT_WAIT_S and _cancel_due(x, now):
            x["cancel_sent_at"] = now
            x["cancel_ok"] = await _cancel(x["order_id"], p["_id"])
            out["cancels"] += 1
        await _save(p, exit_orders=orders)
    return out


def _cancel_due(rec: dict, now: datetime) -> bool:
    sent = _aware(rec.get("cancel_sent_at"))
    return sent is None or (now - sent).total_seconds() >= CANCEL_RESEND_S


async def _opened(p: dict, e: dict, filled: int, avg: float) -> None:
    price = avg or float(e.get("limit") or 0.0)
    await _save(p, entry=e, status="OPEN", qty_open=int(filled), qty=int(filled), entry_price=round(price, 2),
                entry_basis="Angel's average fill" if avg else "the order's limit (Angel showed no average)",
                filled_at=_now(), premium=round(price * filled, 2))
    await _event("filled", position_id=p["_id"], qty=int(filled), price=round(price, 2), order_id=e.get("order_id"))


async def _void(p: dict, e: dict, why: str) -> None:
    await _save(p, entry=e, status="VOID", exit_reason="entry_not_filled", void_reason=why[:240], qty_open=0,
                realized_pnl=0.0, gross_pnl=0.0, fees=0.0, closed_at=_now(), closed_on=_today())
    await _decide(p.get("claim"), f"not opened: {why}"[:240])
    logger.error("[option_live] %s %s voided: %s", p.get("book"), p["contract"]["tradingsymbol"], why)


def _charges(leg: str, entry: float, exit_: float, qty: int) -> dict:
    """Gross, Angel's charges and net for one round trip; a sale's legs are the other way round (STT on the sale)."""
    sign = 1 if leg == "BUY" else -1
    gross = round(sign * (exit_ - entry) * qty, 2)
    buy_px, sell_px = (entry, exit_) if leg == "BUY" else (exit_, entry)
    fb = option_round_trip(buy_px, sell_px, lots=int(qty), lot_size=1)
    return {"gross_pnl": gross, "fees": round(fb.total, 2), "fee_breakdown": fb.as_dict(),
            "realized_pnl": round(gross - fb.total, 2), "charges_basis": "rate_card"}


async def _book_close(p: dict, basis: str, reason: str | None = None) -> None:
    fills = p.get("exit_fills") or []
    q = sum(int(f["qty"]) for f in fills)
    px = sum(float(f["price"]) * int(f["qty"]) for f in fills) / q if q else float(p.get("ltp") or 0.0)
    money = _charges(p["leg"], float(p["entry_price"]), px, int(p["qty"]))
    await _save(p, status="CLOSED", qty_open=0, exit_price=round(px, 2), exit_basis=basis,
                exit_reason=reason or p.get("exit_reason") or "closed", unrealized_pnl=0.0,
                closed_at=_now(), closed_on=_today(), **money)
    await _event("closed", position_id=p["_id"], price=round(px, 2), reason=p["exit_reason"],
                 net=money["realized_pnl"])
    logger.warning("[option_live] CLOSED %s %s x%s @%.2f (%s): net %.2f after %.2f charges", p.get("book"),
                   p["contract"]["tradingsymbol"], p["qty"], px, p["exit_reason"], money["realized_pnl"],
                   money["fees"])


async def _telegram_desk(symbols: set[str]) -> tuple[dict[str, int], dict[str, int], dict[str, int], set[str]]:
    """What the Telegram live desk (telegram_live_engine, the same Angel account) does today in these contracts: (quantity it
    holds, what Angel's position book may show on top of that for a moment, its sales of the last 12 seconds, its order ids).
    Angel's books show both desks together, the position book 1 to 3 seconds late. Only its own records are read; without an
    answer this desk decides alone, as before 1 Jan 2027."""
    qty: dict[str, int] = {}
    more: dict[str, int] = {}
    going: dict[str, int] = {}
    ids: set[str] = set()
    try:
        async for p in telegram_positions_coll.find({"opened_on": _today()}):
            ts = str((p.get("contract") or {}).get("tradingsymbol") or "")
            if ts not in symbols:
                continue
            buy, sales = p.get("entry") or {}, [r for r in p.get("exit_orders") or [] if r]
            ids |= {str(r["order_id"]) for r in (buy, *sales) if r.get("order_id")}
            if p.get("status") in ("PENDING", "OPEN"):
                qty[ts] = qty.get(ts, 0) + int(p.get("qty_open") or 0)
            if p.get("status") == "PENDING":
                more[ts] = more.get(ts, 0) + int(buy.get("qty") or 0)
            for r in sales:
                if r.get("state") != "rejected" and r.get("placed_at") and (_now() - _aware(r["placed_at"])).total_seconds() < 12:
                    n = int(r.get("filled" if str(r.get("status") or "") in ("cancelled", "canceled", "rejected") else "qty") or 0)
                    if n:                         # a cancelled sale takes out only what was filled
                        going[ts], more[ts] = going.get(ts, 0) + n, more.get(ts, 0) + n
    except Exception as exc:  # noqa: BLE001
        logger.warning("[option_live] the Telegram desk's positions could not be read: %s", str(exc)[:120])
        return {}, {}, {}, set()
    return qty, more, going, ids


async def _own_orders() -> set[str]:
    """Angel's order ids of everything this desk bought and sold today, its closed positions too."""
    return {str(r["order_id"]) async for p in positions_coll.find({"opened_on": _today()})
            for r in [p.get("entry") or {}, *(p.get("exit_orders") or [])] if r and r.get("order_id")}


def _closing_fills(trades: list[dict], ts: str, side: str, entry_ids: set[str], known: set[str]) -> list[dict]:
    """The fills that can have closed a position without this desk: not one of the `known` orders, and not from before the
    position's own purchase (`entry_ids`). Without that purchase in the trade book the book is older than it: none."""
    own = [str(t.get("filltime") or "") for t in trades if str(t.get("orderid") or "") in entry_ids]
    if not own:
        return []
    since = min(own)
    return [t for t in trades if str(t.get("tradingsymbol") or "") == ts
            and str(t.get("transactiontype") or "").upper() == side and str(t.get("orderid") or "") not in known
            and not (len(since) == len(str(t.get("filltime") or "")) == 8 and str(t["filltime"]) < since)]


def _all_gone(trades: list[dict], ts: str, side: str, entry_ids: set[str], known: set[str]) -> list[dict]:
    """The day's trades in this contract, our purchase among them, come to zero: nothing is held, whoever sold it (by hand
    before our purchase, for one, while the Telegram desk then sold as many as it had bought). The fills that give the price:
    those of no desk, otherwise all closing ones. [] when the trades do not come to zero."""
    day = [t for t in trades if str(t.get("tradingsymbol") or "") == ts
           and str(t.get("producttype") or "INTRADAY").upper() in ("INTRADAY", "MIS")]
    if not entry_ids & {str(t.get("orderid") or "") for t in day} or round(sum(
            float(t.get("fillsize") or 0) * (1 if str(t.get("transactiontype") or "").upper() == "BUY" else -1) for t in day)):
        return []
    closing = [t for t in day if str(t.get("transactiontype") or "").upper() == side]
    return [t for t in closing if str(t.get("orderid") or "") not in known] or closing


async def _reconcile_broker(force: bool = False) -> dict:
    """Bring OPEN positions in line with Angel's own position book. Never sends an order."""
    global _broker_at
    live = await _live_positions()
    rows = [p for p in live if p["status"] == "OPEN" and not p.get("exit_working") and int(p.get("qty_open") or 0) > 0]
    if not rows:
        return {"checked": 0}
    if not force and _mono() - _broker_at < BROKER_CHECK_S:
        return {"checked": 0, "throttled": True}
    _broker_at = _mono()
    busy = {p["contract"]["tradingsymbol"] for p in live if p["status"] == "PENDING" or p.get("exit_working")}
    try:
        book = list(await angel_client.broker_positions() or [])
    except Exception as exc:  # noqa: BLE001
        return {"checked": len(rows), "error": f"position book unavailable: {exc}"[:200]}
    if not book:
        return {"checked": len(rows), "note": "empty position book; nothing inferred"}
    net: dict[str, int] = {}
    for b in book:
        if str(b.get("producttype") or "").upper() not in ("INTRADAY", "MIS"):
            continue
        ts = str(b.get("tradingsymbol") or "")
        net[ts] = net.get(ts, 0) + int(float(b.get("netqty") or 0))
    ours: dict[str, list[dict]] = {}
    for p in rows:
        ours.setdefault(p["contract"]["tradingsymbol"], []).append(p)
    out = {"checked": len(rows), "closed_by_broker": 0, "mismatch": 0, "net": net}
    trades = None
    theirs, more, going, their_ids = await _telegram_desk(set(ours))
    for ts, group in ours.items():
        if ts in busy or ts not in net:
            continue
        legs = {p["leg"] for p in group}
        ledger = sum(int(p["qty_open"]) * (1 if p["leg"] == "BUY" else -1) for p in group)
        if ts in going and 0 < ledger and net[ts] - going[ts] < ledger:
            out.setdefault("wait", []).append(ts)                 # the book may not show the Telegram desk's sale yet: no exit now
            continue
        if ledger <= net[ts] <= ledger + theirs.get(ts, 0) + more.get(ts, 0):     # with the Telegram desk's part, or some of it
            for p in group:
                if p.get("reconcile_status") == "mismatch":
                    await _save(p, reconcile_status="ok", reconcile_note=None)
            continue
        if net[ts] == 0 and len(legs) == 1:
            close_side = "SELL" if ledger > 0 else "BUY"
            if trades is None:
                try:
                    trades = list(await angel_client.trade_book() or [])
                except Exception:  # noqa: BLE001
                    trades = []
            # A contract bought a second time on one day: the sale of the first time (this desk's own, or by hand) closes
            # nothing now, and right after the purchase the position book still shows the zero from before it (1 Jan 2027).
            entries = {str((p.get("entry") or {}).get("order_id") or "") for p in group} - {""}
            known = await _own_orders() | their_ids
            fills = _closing_fills(trades, ts, close_side, entries, known)
            qty = sum(float(t.get("fillsize") or 0) for t in fills)
            if qty < abs(ledger):
                last = max((_aware(p.get("filled_at")) for p in group if p.get("filled_at")), default=None)
                if last and (_now() - last).total_seconds() < BOOK_LATE_S:
                    out.setdefault("wait", []).append(ts)
                    continue
                gone = _all_gone(trades, ts, close_side, entries, known)
                if not gone:
                    for p in group:
                        await _save(p, reconcile_status="mismatch",
                                    reconcile_note="Angel is flat but its trade book shows " + (
                                        f"only {int(qty)} of {abs(ledger)} closed" if qty > 0 else "no closing fill"))
                        out["mismatch"] += 1
                    continue
                fills, qty = gone, sum(float(t.get("fillsize") or 0) for t in gone)
            px = sum(float(t.get("fillprice") or 0) * float(t.get("fillsize") or 0) for t in fills) / qty
            for p in group:
                fl = list(p.get("exit_fills") or [])
                fl.append({"qty": int(p["qty_open"]), "price": round(px, 2), "order_id": "broker"})
                await _save(p, exit_fills=fl)
                await _book_close(p, basis=f"Angel's own closing fills ({int(qty)} qty)", reason="broker_squared_off")
                out["closed_by_broker"] += 1
            continue
        why = f"Angel's net {net[ts]:+d} vs this desk's {ledger:+d} in {ts}"
        if theirs.get(ts):
            why += f" and the Telegram desk's {theirs[ts]:+d}"
        for p in group:
            if p.get("reconcile_status") != "mismatch":
                await _event("mismatch", position_id=p["_id"], note=why)
            await _save(p, reconcile_status="mismatch", reconcile_note=why)
            out["mismatch"] += 1
    return out


def _exit_reason(p: dict, quotes: dict, closed: dict, seen: set | None, now_ist: datetime) -> tuple[str | None, dict]:
    """(why this position must close now, fields to save)."""
    save: dict = {}
    if p.get("close_requested"):
        return "manual", save
    if now_ist.strftime("%H:%M") >= SQUARE_OFF_HHMM:
        return "square_off", save
    pid = p["paper_id"]
    if pid in closed:
        return f"paper_{closed[pid]}", save
    if seen is not None:
        if pid not in seen:
            since = _aware(p.get("paper_missing_since"))
            if since is None:
                save["paper_missing_since"] = _now()
            elif (_now() - since).total_seconds() >= (p.get("paper_grace_s") or MISSING_GRACE_S):
                return "paper_gone", save
        elif p.get("paper_missing_since"):
            save["paper_missing_since"] = None
    paper = p["paper"]
    if not MARKETS.get(p.get("mkt"), {}).get("exit_levels", True):
        return None, save                   # NIFTY_SCALP: it sells when the scalping desk sells (above), not before
    if p["basis"] == "index":
        x = _index_ltp(quotes, p["underlying"])
    else:
        x = float((quotes.get(p["contract"]["token"]) or {}).get("ltp") or 0.0) or None
    if x:
        side, stop, target = paper["side"], paper["stop"], paper["target"]
        if p.get("page"):                   # added from the page: as its paper trade stands now (a stop can move, or be none)
            stop, target = _levels.get(pid, (stop, target))
        if stop and side * (x - stop) <= 0:
            return "stop", save
        if target and side * (x - target) >= 0:
            return "target", save
    return None, save


async def _manage(quotes: dict) -> dict:
    live = await _live_positions()
    rows = [p for p in live if p["status"] == "OPEN" and not p.get("exit_working") and int(p.get("qty_open") or 0) > 0]
    out = {"exits_sent": 0, "held": []}
    if not rows:
        return out
    try:
        closed, seen = await _paper_status([p["paper_id"] for p in rows])
    except Exception as exc:  # noqa: BLE001 - without the paper desk a missing trade is never taken as gone
        logger.warning("[option_live] paper desk unreadable for exits: %s", exc)
        closed, seen = {}, None
    held = {p["paper_id"] for p in rows}
    for i in [i for i in _levels if i not in held]:
        del _levels[i]
    now_ist, now = _ist(), _now()
    due: list[dict] = []
    for p in rows:
        if p.get("reconcile_status") == "mismatch":
            out["held"].append(f"{p['contract']['tradingsymbol']}: disagrees with Angel's book; no automatic exit")
            continue
        reason = p.get("exit_reason")
        if not reason:
            reason, save = _exit_reason(p, quotes, closed, seen, now_ist)
            if save:
                await _save(p, **save)
            if not reason:
                continue
            await _save(p, exit_reason=reason, exit_decided_at=now)
            await _event("exit_decided", position_id=p["_id"], reason=reason)
        if now_ist.strftime("%H:%M") >= EXIT_LAST_HHMM:
            out["held"].append(f"{p['contract']['tradingsymbol']}: past {EXIT_LAST_HHMM}, Angel's 15:20 square-off "
                               "closes it")
            continue
        nxt = _aware(p.get("next_exit_at"))
        if nxt and now < nxt:
            continue
        due.append(p)
    if not due:
        return out
    # BROKER FIRST, fresh, before any exit order: a position Angel no longer holds (closed by hand in the Angel app,
    # or by Angel's own square-off) is booked at Angel's fills instead, and one that disagrees gets no order. On NFO
    # there is no reduce-only order: an exit for a position that is gone would open a new one.
    out["broker"] = await _reconcile_broker(force=True)
    fresh = {q["_id"]: q for q in await _live_positions()}
    for p in due:
        p = fresh.get(p["_id"])
        if (not p or p["status"] != "OPEN" or p.get("exit_working") or int(p.get("qty_open") or 0) <= 0
                or p.get("reconcile_status") == "mismatch"):
            continue
        if p["contract"]["tradingsymbol"] in out["broker"].get("wait", ()):
            out["held"].append(f"{p['contract']['tradingsymbol']}: Angel's position book may be a moment behind; looked at again at once")
            continue
        reason = p.get("exit_reason") or "exit"
        attempts = int(p.get("exit_attempts") or 0)
        side = "SELL" if p["leg"] == "BUY" else "BUY"
        pad = min(EXIT_PAD_MAX, EXIT_PAD + EXIT_PAD_STEP * attempts)
        limit = order_limit(side, quotes.get(p["contract"]["token"]), p["contract"]["tick_size"], pad)
        if limit is None and ORDER_TYPE == "LIMIT":
            out["held"].append(f"{p['contract']['tradingsymbol']}: no live price to set the exit's limit")
            continue
        rec = await _send(p["contract"], side, int(p["qty_open"]), limit, f"exit ({reason})", p["_id"])
        orders = [*(p.get("exit_orders") or []), rec]
        upd: dict = {"exit_orders": orders, "exit_attempts": attempts + 1,
                     "exit_working": rec["state"] in ("placed", "unknown")}
        if rec["state"] == "rejected":
            upd.update(exit_rejects=int(p.get("exit_rejects") or 0) + 1, last_exit_error=rec["error"],
                       next_exit_at=now + timedelta(seconds=EXIT_RETRY_S))
        await _save(p, **upd)
        out["exits_sent"] += 1
    return out


async def _mark(quotes: dict) -> None:
    """Live price and P&L on every open position, for the page."""
    for p in await _live_positions():
        if p["status"] != "OPEN" or not p.get("entry_price"):
            continue
        q = quotes.get(p["contract"]["token"]) or {}
        ltp = float(q.get("ltp") or 0.0)
        if ltp <= 0:
            continue
        sign = 1 if p["leg"] == "BUY" else -1
        upnl = round(sign * (ltp - float(p["entry_price"])) * int(p.get("qty_open") or 0), 2)
        idx = _index_ltp(quotes, p["underlying"])
        await _save(p, ltp=ltp, ltp_at=_now(), unrealized_pnl=upnl, index_ltp=idx)


async def _decide(claim: str | None, decision: str) -> None:
    if claim:
        await state_coll.update_one({"_id": claim}, {"$set": {"decision": decision[:240], "decided_at": _now()}})


async def _claim(claim: str, paper: dict, pick: Pick, decision: str, extra: dict | None = None) -> bool:
    """Write the claim BEFORE any order: False when this paper trade was decided before."""
    res = await state_coll.update_one({"_id": claim}, {"$setOnInsert": {
        "at": _now(), "book": pick.book, "acct": pick.acct, "mkt": pick.mkt, "strategy_name": pick.name,
        "paper_sym": paper["sym"], "side": paper["side"], "paper_entry": paper["entry"],
        "paper_entry_t": paper["entry_t"], "decision": decision[:240], **(extra or {})}}, upsert=True)
    return res.upserted_id is not None


def early_claim(t: dict) -> str:
    """The claim of a strategy's day by an entry bought at the touch (option_live_fast), whichever minute the paper desk
    then gives the trade. Written only by such an entry."""
    return f"early|{t['acct']}|{t['mkt']}|{t['date']}"


async def _own_strike(pick: Pick, spot: float, expiry: str, opt: str, quotes: dict
                      ) -> tuple[dict | None, str | None, bool]:
    """(contract, why not, final) for an index strategy whose own rule names the strike (OWN_STRIKE), as the paper desk
    picks it: so many points in or out of the money, or the option at the money or deeper whose offer is nearest a price."""
    u, sg = pick.underlying, 1 if opt == "CE" else -1
    how, v = OWN_STRIKE[pick.book]
    step = UNDERLYINGS[u]["step"]
    atm = atm_strike(spot, step)
    if how != "premium":
        c, why = await find_contract(u, expiry, atm - sg * v if how == "itm" else atm + sg * v, opt)
        return c, why, True
    found = []
    for n in range(PREMIUM_STRIKES + 1):
        c, _why = await find_contract(u, expiry, atm - sg * n * step, opt)
        if c:
            found.append(c)
    if not found:
        return None, f"no {u} {opt} contracts of {expiry} on file", True
    try:
        quotes.update(await _quotes([c["token"] for c in found]))
    except Exception as exc:  # noqa: BLE001
        return None, f"Angel option quotes unavailable: {str(exc)[:100]}", False
    priced = [(abs(float(q.get("ask") or q.get("ltp")) - v), c["strike"], c) for c in found
              for q in [quotes.get(c["token"]) or {}] if q.get("ask") or q.get("ltp")]
    if not priced:
        return None, f"no live {u} {opt} prices yet", False
    return min(priced, key=lambda x: x[:2])[2], None, True


async def _take_entries(early: list[dict] | None = None, dry: bool = False) -> dict:
    """New entries: the paper desk's open trades of the strategies that are on. `early` (option_live_fast) = trades seen
    live, before the paper desk has written them: every check below is the same, but a refusal is not claimed, so the
    paper desk's record is still looked at when it comes. `dry`: stop before the claim and the order, return the plan."""
    hhmm = _ist().strftime("%H:%M")
    if not SESSION[0] <= hhmm < ENTRY_CUTOFF_HHMM:
        return {"opened": 0, "notes": [f"No new entries outside {SESSION[0]}-{ENTRY_CUTOFF_HHMM} IST."]}
    st = await settings_map()
    active = {b: PICKS_BY_BOOK[b] for b, s in st.items() if s["on"] and b in PICKS_BY_BOOK}
    if not active:
        return {"opened": 0, "notes": ["No strategy is switched on."]}
    since = int((_now() - timedelta(seconds=COPY_WINDOW_S + 4 * TICK_S)).timestamp())
    try:
        papers = (await _paper_entries(set(active), since) if early is None
                  else [t for t in early if f"{t['acct']}|{t['mkt']}" in active])
    except Exception as exc:  # noqa: BLE001 - nothing copied this tick; the next one reads again
        return {"opened": 0, "notes": [f"The paper desk could not be read: {str(exc)[:120]}"]}
    todo = []
    for t in papers:
        if not await state_coll.find_one({"_id": {"$in": [f"copy|{t['id']}", early_claim(t)]}}, {"_id": 1}):
            todo.append(t)
    if not todo:
        return {"opened": 0, "notes": []}
    notes: list[str] = []
    opened = 0
    today = _today()
    # 1) live levels: the index for index books, each paper contract for contract books
    plan: list[dict] = []
    for t in todo:
        pick = active[f"{t['acct']}|{t['mkt']}"]
        item = {"t": t, "pick": pick, "claim": f"copy|{t['id']}", "why": None, "final": True, "contract": None}
        if pick.kind == "contract":
            parsed = parse_paper_symbol(t["sym"])
            item["leg"] = "BUY" if t["side"] > 0 else "SELL"
            if BUY_ONLY and item["leg"] == "SELL":
                item["why"] = "it opens by SELLING an option; this desk only buys options"
            elif parsed is None:
                item["why"] = f"cannot read the paper contract '{t['sym']}'"
            else:
                item["contract"], item["why"] = await find_contract(*parsed)
        else:
            item["leg"] = "BUY"
        plan.append(item)
    try:
        quotes = await _quotes([i["contract"]["token"] for i in plan if i["contract"]],
                               [i["pick"].underlying for i in plan])
    except Exception as exc:  # noqa: BLE001
        return {"opened": 0, "notes": [f"Angel quotes unavailable: {str(exc)[:120]}"]}
    # 2) index books: the at-the-money call or put of the chosen expiry
    for i in plan:
        if i["pick"].kind != "index" or i["why"]:
            continue
        spot = _index_ltp(quotes, i["pick"].underlying)
        i["level"] = spot
        if not spot:
            i["why"], i["final"] = "no live index price yet", False
            continue
        exp = await pick_expiry(i["pick"].underlying, today)
        if not exp:
            i["why"] = f"no {i['pick'].underlying} option expiry on file"
            continue
        opt = "CE" if i["t"]["side"] > 0 else "PE"
        if i["pick"].page and i["pick"].book in OWN_STRIKE:
            i["contract"], i["why"], i["final"] = await _own_strike(i["pick"], spot, exp, opt, quotes)
            continue
        i["contract"], i["why"] = await find_contract(i["pick"].underlying, exp,
                                                      atm_strike(spot, UNDERLYINGS[i["pick"].underlying]["step"]), opt)
    need = [i["contract"]["token"] for i in plan if i["contract"] and i["contract"]["token"] not in quotes]
    if need:
        try:
            quotes.update(await _quotes(need))
        except Exception as exc:  # noqa: BLE001
            return {"opened": 0, "notes": [f"Angel option quotes unavailable: {str(exc)[:120]}"]}
    # 3) the copy rules, the size and the limit price
    now = _now()
    st_lots = {b: s["lots"] for b, s in st.items()}
    for i in plan:
        if i["why"]:
            continue
        c, t = i["contract"], i["t"]
        q = quotes.get(c["token"]) or {}
        level = i.get("level") if i["pick"].kind == "index" else (float(q.get("ltp") or 0.0) or None)
        i["why"], i["final"] = (page_check if i["pick"].page and i["pick"].kind == "contract" else copy_check)(t, level, now)
        if i["why"]:
            continue
        i["qty"] = st_lots[i["pick"].book] * c["lot_size"]
        i["lots"] = st_lots[i["pick"].book]
        i["limit"] = order_limit(i["leg"], q, c["tick_size"], ENTRY_PAD)
        i["quote"] = {k: q.get(k) for k in ("ltp", "bid", "ask", "bid_qty", "ask_qty")}
        if ORDER_TYPE == "LIMIT" and not i["limit"]:
            i["why"], i["final"] = f"no live {'offer' if i['leg'] == 'BUY' else 'bid'} for {c['tradingsymbol']}", False
    # 4) money: a purchase from available cash, a sale from Angel's margin (a straddle's legs together)
    groups: dict[tuple, list[dict]] = {}
    for i in plan:
        if not i["why"]:
            i["group"] = (i["pick"].book, i["t"]["entry_t"], i["leg"])
            groups.setdefault(i["group"], []).append(i)
    committed = 0.0                      # premium or margin the groups before this one will use, this same tick
    for n, ((_book, _et, leg), items) in enumerate(groups.items()):
        funds = await account_funds(force=n == 0)        # no order goes out between these reads: one is enough (FUNDS_TTL_S)
        if not funds["ok"]:
            for i in items:
                i["why"], i["final"] = "Angel's funds could not be read", False
            continue
        free = funds["available"] - committed
        if leg == "BUY":
            for i in items:
                cost = float(i["limit"] or i["quote"].get("ltp") or 0.0) * i["qty"]
                i["money"] = {"premium": round(cost, 2), "available": round(free, 2)}
                if cost > free:
                    i["why"] = f"needs about Rs {cost:,.0f} of premium; Angel shows Rs {free:,.0f} available"
                else:
                    committed += cost
                    free -= cost
            continue
        margin = await sell_margin([(i["contract"], i["qty"]) for i in items])
        if margin is None:
            for i in items:
                i["why"], i["final"] = "Angel's margin calculator could not be read", False
            continue
        for i in items:
            i["money"] = {"margin": round(margin, 2), "legs": len(items), "available": round(free, 2)}
            if margin > free:
                i["why"] = (f"needs Rs {margin:,.0f} of margin for {len(items)} leg(s); Angel shows "
                            f"Rs {free:,.0f} available")
        if margin <= free:
            committed += margin
    if dry:
        return {"opened": 0, "notes": notes, "plan": plan}
    # 5) claim, then order. When Angel refuses one leg of a sold group, the legs after it are not sent: one sold leg
    # without its pair is a different trade from the paper's.
    refused: set[tuple] = set()
    for i in plan:
        t, pick, claim = i["t"], i["pick"], i["claim"]
        if not i["why"] and i.get("group") in refused:
            i["why"] = "not sent: Angel refused another leg of the same entry"
        label = f"{pick.acct} {'long' if t['side'] > 0 else 'short'} {t['sym']}"
        if early is not None:
            if i["why"]:
                notes.append(f"Not bought at the touch: {label}: {i['why']}.")
                continue
            if not await _claim(early_claim(t), t, pick, "bought at the touch", {"paper_id": t["id"]}):
                continue
        if i["why"] and not i["final"]:
            _waiting[t["id"]] = i["why"]
            notes.append(f"Waiting: {label}: {i['why']}.")
            continue
        why = i["why"]
        if why and t["id"] in _waiting:
            why = f"{why} (last wait: {_waiting[t['id']]})"
        _waiting.pop(t["id"], None)
        if not await _claim(claim, t, pick, why or "ordering",
                            {"tradingsymbol": (i["contract"] or {}).get("tradingsymbol")}):
            continue
        if why:
            notes.append(f"Not copied: {label}: {why}.")
            continue
        if not ((await settings_map()).get(pick.book) or {}).get("on"):
            await _decide(claim, "switched off just before the order")
            continue
        c = i["contract"]
        pos_id = "OL-" + uuid4().hex[:12]
        rec = await _send(c, i["leg"], i["qty"], i["limit"], "entry", pos_id)
        pos = {
            "_id": pos_id, "book": pick.book, "acct": pick.acct, "mkt": pick.mkt, "strategy_name": pick.name,
            "claim": claim, "paper_id": t["id"], "paper": t, "basis": "index" if pick.kind == "index" else "option",
            "underlying": pick.underlying, "contract": c, "leg": i["leg"], "lots": i["lots"], "qty": i["qty"],
            "qty_open": 0, "entry": rec, "entry_quote": i["quote"], "money_check": i.get("money"),
            "status": "PENDING" if rec["state"] in ("placed", "unknown") else "VOID",
            "opened_on": today, "opened_at": now, "updated_at": now,
            **({"fast": True, "paper_grace_s": EARLY_GRACE_S} if early is not None else {}),
            **({"page": True} if pick.page else {}),
        }
        if rec["state"] == "rejected":
            pos.update(void_reason=f"Angel refused the order: {rec['error']}", exit_reason="entry_not_filled",
                       realized_pnl=0.0, gross_pnl=0.0, fees=0.0, closed_at=now, closed_on=today)
        await positions_coll.insert_one(pos)
        if rec["state"] == "rejected":
            if i["leg"] == "SELL":
                refused.add(i["group"])
            await _decide(claim, f"Angel refused the order: {rec['error']}")
            notes.append(f"Angel refused {label}: {rec['error']}.")
            continue
        await _decide(claim, "ordered" if rec["state"] == "placed" else "ordered; Angel's reply was lost, "
                      "looking for it by its tag")
        opened += 1
        notes.append(f"REAL {i['leg']} {i['qty']} {c['tradingsymbol']} at limit {i['limit']} ({label}).")
    return {"opened": opened, "notes": notes, **({"plan": plan} if early is not None else {})}


async def _close_stale() -> int:
    """Positions this desk still has from an EARLIER day. Every order here is INTRADAY, which Angel squares off at 15:20
    the same day, so such a position no longer exists at Angel: an automatic exit for it would OPEN a new one (a sale
    of an option the account does not hold is a fresh short). They are closed in the ledger, never sent an order: at
    the last price this desk saw, marked for the contract note. An entry order still unresolved is voided."""
    today = _today()
    n = 0
    for p in await _live_positions():
        day = p.get("opened_on")
        if not day or day >= today:
            continue
        n += 1
        if p["status"] == "PENDING":
            await _void(p, dict(p.get("entry") or {}), f"its entry order was still unresolved at the end of {day}")
            continue
        last = float(p.get("ltp") or p.get("entry_price") or 0.0)
        fl = [*(p.get("exit_fills") or []), {"qty": int(p.get("qty_open") or 0), "price": round(last, 2),
                                            "order_id": "estimate"}]
        await _save(p, exit_fills=fl, reconcile_status="needs_contract_note",
                    reconcile_note=f"still open in this desk's records after {day}: Angel squares INTRADAY positions off "
                                   "at 15:20, so it was closed at Angel; priced at the last price this desk saw, check "
                                   "Angel's contract note")
        await _book_close(p, basis="estimated: the last price this desk saw (no order sent)", reason="broker_squared_off")
        await _event("stale_closed", position_id=p["_id"], day=day, price=round(last, 2))
    return n


async def tick(entries: bool = True, note: str | None = None) -> dict:
    """One pass: working orders first, then Angel's position book, live prices, exits, and new entries."""
    async with _lock:
        out: dict = {"at": _iso(_now())}
        stale = await _close_stale()
        if stale:
            out["stale_closed"] = stale
        live = await _live_positions()
        if live:
            out["orders"] = await _sync_orders(live)
            out["broker"] = await _reconcile_broker()
        live = await _live_positions()
        opn = [p for p in live if p["status"] == "OPEN"]
        quotes: dict = {}
        if opn:
            try:
                quotes = await _quotes([p["contract"]["token"] for p in opn], [p["underlying"] for p in opn])
            except Exception as exc:  # noqa: BLE001 - exits that need no price (paper closed) still go out
                out["quotes_error"] = str(exc)[:160]
            await _mark(quotes)
            out["manage"] = await _manage(quotes)
        out["entries"] = await _take_entries() if entries else {"opened": 0, "notes": [note] if note else []}
        if entries or note:
            _last_tick.clear()
            _last_tick.update(out)
        return out


async def _loop_tick() -> dict:
    from app.services.desk_switches import entries_blocked
    blocked = entries_blocked()
    return await tick(entries=not blocked, note="Main Control has this module OFF: open positions are managed to "
                                                "their exits; no new entries." if blocked else None)


async def loop() -> None:
    """Every TICK_S seconds in the session of a trading day, through Main Control's gate (OFF with open positions:
    exits only). Started from main.py."""
    from app.services import market_calendar
    from app.services.desk_switches import gated
    await asyncio.sleep(START_DELAY_S)
    logger.info("[option_live] loop started: %d strategies, ticks every %.0f s", len(PICKS), TICK_S)
    while True:
        try:
            now = _ist()
            if market_calendar.is_trading_day(now) and SESSION[0] <= now.strftime("%H:%M") <= SESSION[1]:
                await gated(DESK, _loop_tick)
        except Exception:  # noqa: BLE001 - the loop must survive any one bad tick
            logger.exception("[option_live] tick failed")
        await asyncio.sleep(TICK_S)


async def ensure_indexes() -> None:
    try:
        await positions_coll.create_index([("status", 1), ("opened_on", 1)])
        await positions_coll.create_index([("book", 1), ("closed_on", 1)])
        await state_coll.create_index([("at", 1)])
        await events_coll.create_index([("at", -1)])
    except Exception:  # noqa: BLE001 - a startup hook never raises
        logger.exception("[option_live] could not create indexes")


# ── the owner's controls ──────────────────────────────────────────────────────────────────────────────────────────


async def request_close(position_id: str) -> dict:
    p = await positions_coll.find_one({"_id": position_id})
    if not p or p.get("status") not in LIVE:
        raise OptionLiveError("no open position with that id")
    await positions_coll.update_one({"_id": position_id}, {"$set": {"close_requested": True, "updated_at": _now()}})
    await _event("close_requested", position_id=position_id)
    return await _act_now()


async def close_all(switch_off: bool = True) -> dict:
    """The owner's stop: every strategy OFF (when asked) and every open position closed."""
    if switch_off:
        await settings_map()                               # with the strategies added from the page
        for p in PICKS:
            await settings_coll.update_one({"_id": p.book}, {"$set": {"on": False, "updated_at": _now()}}, upsert=True)
    n = 0
    for p in await _live_positions():
        await positions_coll.update_one({"_id": p["_id"]}, {"$set": {"close_requested": True, "updated_at": _now()}})
        n += 1
    await _event("close_all", positions=n, switch_off=switch_off)
    out = await _act_now()
    out["positions"] = n
    return out


async def _act_now() -> dict:
    """Run the exits at once (in session), rather than on the next tick. Never takes entries."""
    hhmm = _ist().strftime("%H:%M")
    if not SESSION[0] <= hhmm <= SESSION[1]:
        return {"ran": False, "note": "the market is closed: open positions close at the next session's first tick"}
    res = await tick(entries=False)
    return {"ran": True, "manage": res.get("manage"), "orders": res.get("orders")}


# ── strategies added from the Premium Strategies page (1 Jan 2027) ────────────────────────────────────────────────

PAGE_DESK = "option_live"                         # this desk's key in the page's control (DeltaAddPick.tsx)
LOOK_TRADES = 80


async def look(key: str) -> dict:
    """Can this strategy of the Premium paper desk trade here, and what does one of its trades buy? Read only; the page's
    control shows it before the owner confirms, and add_pick asks it again. `ok` False comes with `why`."""
    book = str(key or "").strip()
    acct, _, mkt = book.partition("|")
    out: dict = {"ok": False, "book": book, "why": None}
    m = market_of(mkt)
    why = NOT_ADDED.get(mkt) or NOT_ADDED_BOOKS.get(book) or (None if acct and m and m.get("source") is None else
                                                              "this desk trades only Nifty and Bank Nifty options")
    if why:
        return {**out, "why": why}
    pdb = _paper_db()
    if pdb is None:
        return {**out, "why": "the Premium paper desk's database is not configured on this server"}
    a = await pdb.premium_accounts.find_one({"_id": acct}, {"name": 1, "channel": 1})
    if a is None:
        return {**out, "why": f"the Premium paper desk has no account {acct}"}
    rows = [t async for t in pdb.premium_trades.find({"acct": acct}, {"mkt": 1, "sym": 1, "side": 1, "entry": 1, "entry_t": 1})
            .sort("entry_t", -1).limit(LOOK_TRADES) if t.get("mkt") == mkt]
    out.update(name=a.get("name") or acct, channel=a.get("channel") or "", kind=m["kind"], underlying=m["underlying"],
               trades=len(rows), last_t=max((int(t.get("entry_t") or 0) for t in rows), default=None))
    if m["kind"] == "contract":
        if any(int(t.get("side") or 0) < 0 for t in rows):
            return {**out, "why": NOT_ADDED["NIFTY_OPTS"]}
        if any(parse_paper_symbol(t.get("sym")) is None or not str(t["sym"]).startswith(f"{m['underlying']} ") for t in rows):
            return {**out, "why": f"its paper trades are not {m['underlying']} options this desk can read"}
    each: dict[tuple, int] = {}
    for t in rows:
        k = (t.get("entry_t"), int(t.get("side") or 0))
        each[k] = each.get(k, 0) + 1
    out["parts"] = max(each.values(), default=1)           # records of one entry: each part is bought at the strategy's lots
    px = [float(t["entry"]) for t in rows if t.get("entry")]
    try:
        books = (await lot_costs())["books"]
        near = next((c for b, c in books.items() if (p := PICKS_BY_BOOK.get(b)) and p.kind == "index" and not p.page
                     and c["underlying"] == m["underlying"]), None)
        out["lot_size"] = near["lot_size"] if near else None
        if near:
            out["per_lot"] = (round(median(px) * near["lot_size"], 2) if m["kind"] == "contract" and px
                              else near["premium_per_lot"])
        funds = await account_funds()
        out["available"] = funds["available"] if funds["ok"] else None
    except Exception as exc:  # noqa: BLE001 - the numbers help the owner; the strategy can be added without them
        logger.info("[option_live] no cost for %s: %s", book, str(exc)[:120])
    return {**out, "ok": True}


async def add_pick(key: str, lots: int | None = None, name: str | None = None) -> dict:
    """The owner's tick on a Premium Strategies row: the strategy joins this desk, ON, at `lots` (else 1). REAL MONEY: the
    route asks for the words first. From the next tick on, its new paper trades (and one that is open and young enough to
    copy) are real orders. A strategy that is here already is switched ON."""
    book = str(key or "").strip()
    if lots is not None and (int(lots) != lots or not 1 <= int(lots) <= MAX_LOTS):
        raise OptionLiveError(f"lots must be a whole number from 1 to {MAX_LOTS}")
    await settings_map()
    if book in PICKS_BY_BOOK:
        return {"ok": True, "book": book, "already": True, **await set_strategy(book, on=True, lots=lots)}
    seen = await look(book)
    if not seen["ok"]:
        return {"ok": False, "book": book, "why": seen["why"]}
    now, n = _now(), int(lots or 1)
    await settings_coll.update_one({"_id": book}, {"$set": {
        "page": True, "name": str(seen["name"] or name or book)[:200], "channel": str(seen["channel"])[:120], "on": True,
        "lots": n, "added_at": now, "removed_at": None, "updated_at": now}}, upsert=True)
    await _event("added", book=book, on=True, lots=n, note="from the Premium Strategies page")
    logger.warning("[option_live] %s added from the Premium Strategies page: ON at %d lot(s)", book, n)
    _paper_cache["at"] = _costs_cache["at"] = -1e9        # its figures show at the page's next read
    st = (await settings_map()).get(book) or {}
    return {"ok": bool(st.get("on")), "book": book, "parts": seen.get("parts"), **st,
            **({} if st.get("on") else {"why": "it was saved, but the desk does not list it yet: look at the desk's page"})}


async def remove_pick(key: str) -> dict:
    """Take a strategy that was added from the page off this desk. Refused (`open`) while a trade of it is open or ordered:
    switched OFF, that trade is still managed to its exit. Its closed trades stay in the desk's results."""
    book = str(key or "").strip()
    await settings_map()
    pick = PICKS_BY_BOOK.get(book)
    if pick is None:
        return {"ok": False, "book": book, "why": "it is not on this desk"}
    if not pick.page:
        return {"ok": False, "book": book, "why": "it is one of the desk's own strategies: it can be switched OFF, not taken off"}
    async with _lock:                                      # never between an entry decision and its order
        if any(p.get("book") == book for p in await _live_positions()):
            return {"ok": False, "book": book, "open": True, "why": "a real trade of it is open: switch it OFF, and take it off "
                                                                    "once that trade has closed"}
        now = _now()
        await settings_coll.update_one({"_id": book}, {"$set": {"on": False, "removed_at": now, "updated_at": now}})
        await _event("removed", book=book, on=False, note="from the Premium Strategies page")
        logger.warning("[option_live] %s taken off the desk", book)
        await settings_map()
    return {"ok": True, "book": book}


async def page_picks() -> dict:
    """What this desk lists, for the control on the Premium Strategies rows (the same answer the Delta desks give)."""
    from app.services.desk_switches import is_on
    st = await settings_map()
    try:
        live = bool(await is_on(DESK)) and angel_client.configured()
    except Exception:  # noqa: BLE001 - Main Control cannot be read: it fails open, as everywhere
        live = angel_client.configured()
    picks = {p.book: {"contracts": st[p.book]["lots"], "on": st[p.book]["on"], "added_at": p.added if p.page else None,
                      "src": "premium" if p.page else None} for p in PICKS if not p.scalp and p.book in st}
    unders = list(UNDERLYINGS)
    return {"ok": True,
            "desks": {PAGE_DESK: {"title": "Indian Market Option Live Trading", "account": "Angel One",
                                  "mode": "live" if live else "off", "switched_off": None, "products": unders, "picks": picks}},
            "markets": {k: v["underlying"] for k, v in MARKETS.items() if k not in NOT_ADDED},
            "not_added": NOT_ADDED, "not_added_books": NOT_ADDED_BOOKS,
            "lots_max": {u: MAX_LOTS for u in unders}, "lots_default": 1, "pin_required": False, "confirm": "REAL MONEY"}


# ── read models for the page ──────────────────────────────────────────────────────────────────────────────────────


async def lot_costs(force: bool = False) -> dict:
    """What one lot of each strategy costs now: the ATM premium for the index books, the premium and Angel's margin
    for the straddle. Cached COSTS_TTL_S; never raises."""
    if not force and _costs_cache["data"] is not None and _mono() - _costs_cache["at"] < COSTS_TTL_S:
        return _costs_cache["data"]
    out: dict = {"at": _iso(_now()), "books": {}, "error": None}
    try:
        today = _today()
        unders = sorted({p.underlying for p in PICKS})
        q = await _quotes((), unders)
        atm: dict[tuple[str, bool], dict] = {}
        # (underlying, scalp): the index books' expiry skips an expiry day; the scalping desk's does not
        for u, scalp in sorted({(p.underlying, p.scalp) for p in PICKS}):
            spot = _index_ltp(q, u)
            exp = await (nearest_expiry(u, today) if scalp else pick_expiry(u, today))
            if not spot or not exp:
                continue
            k = atm_strike(spot, UNDERLYINGS[u]["step"])
            ce, _ = await find_contract(u, exp, k, "CE")
            pe, _ = await find_contract(u, exp, k, "PE")
            if ce and pe:
                atm[(u, scalp)] = {"spot": spot, "expiry": exp, "strike": k, "ce": ce, "pe": pe}
        oq = await _quotes([c[x]["token"] for c in atm.values() for x in ("ce", "pe")])
        for p in PICKS:
            a = atm.get((p.underlying, p.scalp))
            if not a:
                continue
            lot = a["ce"]["lot_size"]
            ce_q, pe_q = oq.get(a["ce"]["token"]) or {}, oq.get(a["pe"]["token"]) or {}
            ce_px = float(ce_q.get("ask") or ce_q.get("ltp") or 0.0)
            pe_px = float(pe_q.get("ask") or pe_q.get("ltp") or 0.0)
            row = {"lot_size": lot, "underlying": p.underlying, "spot": a["spot"], "expiry": a["expiry"],
                   "strike": a["strike"], "ce": a["ce"]["tradingsymbol"], "pe": a["pe"]["tradingsymbol"],
                   "ce_price": ce_px or None, "pe_price": pe_px or None}
            if p.mkt == "NIFTY_OPTS":
                bid = float(ce_q.get("bid") or ce_q.get("ltp") or 0.0) + float(pe_q.get("bid") or pe_q.get("ltp") or 0.0)
                row["premium_per_lot"] = round(bid * lot, 2) if bid else None
                row["margin_per_lot"] = await sell_margin([(a["ce"], lot), (a["pe"], lot)])
                row["what"] = "ATM straddle sold: premium received and Angel's margin for one lot of each leg"
            else:
                px = [v for v in (ce_px, pe_px) if v]
                row["premium_per_lot"] = round(sum(px) / len(px) * lot, 2) if px else None
                row["what"] = ("the scalping desk's own option (nearest the money, nearest expiry): about this much "
                               "premium a lot (the call and put average)" if p.scalp else
                               "ATM option bought: about this much premium a lot (the call and put average)")
            out["books"][p.book] = row
    except Exception as exc:  # noqa: BLE001 - the page shows the error; nothing else depends on this
        out["error"] = str(exc)[:200]
    _costs_cache.update(at=_mono(), data=out)
    return out


async def paper_stats(force: bool = False) -> dict:
    """Each book's own paper record (closed trades the paper account took), for comparison on the page."""
    if not force and _paper_cache["data"] is not None and _mono() - _paper_cache["at"] < PAPER_STATS_TTL_S:
        return _paper_cache["data"]
    out: dict[str, dict] = {}
    prices: dict[str, list[float]] = {}
    try:
        # the NIFTY 50 Option Scalping books: that desk's own closed positions of the strategy (its Rs 2 lakh account)
        scalp = {p.acct: p for p in PICKS if p.scalp}
        if scalp:
            async for t in scalp_positions_coll.find(
                    {"strategy_id": {"$in": sorted(scalp)}, "status": {"$ne": "OPEN"}},
                    {"strategy_id": 1, "strategy_name": 1, "realized_pnl": 1, "closed_on": 1, "opened_on": 1}):
                pick = scalp.get(t.get("strategy_id"))
                if pick is None or t.get("strategy_name") != pick.name:
                    continue
                r = out.setdefault(pick.book, {"trades": 0, "wins": 0, "net_pnl": 0.0, "days": set()})
                pnl = float(t.get("realized_pnl") or 0.0)
                r["trades"] += 1
                r["wins"] += 1 if pnl > 0 else 0
                r["net_pnl"] += pnl
                day = t.get("closed_on") or t.get("opened_on")
                if day:
                    r["days"].add(day)
        pdb = _paper_db()
        if pdb is not None:
            books = {p.book for p in PICKS if not p.scalp}
            async for t in pdb.premium_trades.find(
                    {"acct": {"$in": sorted({p.acct for p in PICKS if not p.scalp})}, "open": False, "qty": {"$gt": 0}},
                    {"acct": 1, "mkt": 1, "pnl": 1, "date": 1, "entry": 1}):
                b = f"{t.get('acct')}|{t.get('mkt')}"
                if b not in books:
                    continue
                r = out.setdefault(b, {"trades": 0, "wins": 0, "net_pnl": 0.0, "days": set()})
                pnl = float(t.get("pnl") or 0.0)
                r["trades"] += 1
                r["wins"] += 1 if pnl > 0 else 0
                r["net_pnl"] += pnl
                if t.get("date"):
                    r["days"].add(t["date"])
                pick = PICKS_BY_BOOK.get(b)
                if pick and pick.page and pick.kind == "contract" and t.get("entry"):
                    prices.setdefault(b, []).append(float(t["entry"]))
        for b, px in prices.items():
            out[b]["typical_entry"] = round(median(px), 2)
        for r in out.values():
            r["net_pnl"] = round(r["net_pnl"], 2)
            r["win_rate"] = round(r["wins"] / r["trades"] * 100, 1) if r["trades"] else None
            r["days"] = len(r["days"])
    except Exception:  # noqa: BLE001
        logger.exception("[option_live] paper stats unavailable")
    _paper_cache.update(at=_mono(), data=out)
    return out


def _row(p: dict) -> dict:
    c = p.get("contract") or {}
    e = p.get("entry") or {}
    paper = {k: (p.get("paper") or {}).get(k) for k in ("sym", "side", "entry", "stop", "target", "setup")}
    if p.get("page") and p.get("status") in LIVE and p.get("paper_id") in _levels:
        paper["stop"], paper["target"] = _levels[p["paper_id"]]                 # the ones its exits go by
    return {
        "id": p["_id"], "book": p.get("book"), "acct": p.get("acct"), "mkt": p.get("mkt"),
        "strategy_name": p.get("strategy_name"), "status": p.get("status"), "leg": p.get("leg"),
        "tradingsymbol": c.get("tradingsymbol"), "underlying": p.get("underlying"), "expiry": c.get("expiry"),
        "strike": c.get("strike"), "option_type": c.get("option_type"), "lots": p.get("lots"),
        "lot_size": c.get("lot_size"), "qty": p.get("qty"), "qty_open": p.get("qty_open"),
        "entry_price": p.get("entry_price"), "entry_limit": e.get("limit"), "entry_order_id": e.get("order_id"),
        "entry_state": e.get("state"), "entry_status": e.get("status"), "exit_price": p.get("exit_price"),
        "exit_reason": p.get("exit_reason"), "exit_working": bool(p.get("exit_working")),
        "exit_attempts": p.get("exit_attempts") or 0, "last_exit_error": p.get("last_exit_error"),
        "ltp": p.get("ltp"), "index_ltp": p.get("index_ltp"), "unrealized_pnl": p.get("unrealized_pnl"),
        "gross_pnl": p.get("gross_pnl"), "fees": p.get("fees"), "realized_pnl": p.get("realized_pnl"),
        "premium": p.get("premium"), "money_check": p.get("money_check"),
        "paper": paper,
        "paper_id": p.get("paper_id"), "void_reason": p.get("void_reason"),
        "reconcile_status": p.get("reconcile_status"), "reconcile_note": p.get("reconcile_note"),
        "close_requested": bool(p.get("close_requested")), "page": bool(p.get("page")),
        "opened_at": _iso(p.get("opened_at")), "filled_at": _iso(p.get("filled_at")),
        "closed_at": _iso(p.get("closed_at")), "opened_on": p.get("opened_on"), "closed_on": p.get("closed_on"),
    }


async def positions(status: str | None = None, limit: int = 200) -> list[dict]:
    q: dict = {}
    if status == "open":
        q = {"status": {"$in": list(LIVE)}}
    elif status == "closed":
        q = {"status": "CLOSED"}
    elif status == "void":
        q = {"status": "VOID"}
    rows = [_row(p) async for p in positions_coll.find(q).sort("opened_at", -1).limit(int(limit))]
    return rows


async def daily(limit: int = 120) -> list[dict]:
    """Net P&L per IST day a real position closed, newest first, with each strategy's share."""
    days: dict[str, dict] = {}
    async for p in positions_coll.find({"status": "CLOSED"}, {"closed_on": 1, "realized_pnl": 1, "fees": 1,
                                                                "book": 1, "premium": 1, "money_check": 1}):
        d = p.get("closed_on")
        if not d:
            continue
        r = days.setdefault(d, {"date": d, "trades": 0, "wins": 0, "net_pnl": 0.0, "fees": 0.0, "by_book": {}})
        net = float(p.get("realized_pnl") or 0.0)
        r["trades"] += 1
        r["wins"] += 1 if net > 0 else 0
        r["net_pnl"] += net
        r["fees"] += float(p.get("fees") or 0.0)
        r["by_book"][p.get("book")] = round(r["by_book"].get(p.get("book"), 0.0) + net, 2)
    rows = sorted(days.values(), key=lambda r: r["date"], reverse=True)[:limit]
    for r in rows:
        r["net_pnl"] = round(r["net_pnl"], 2)
        r["fees"] = round(r["fees"], 2)
    return rows


def _capital(p: dict) -> float:
    """What a position tied up: its premium (bought) or the margin Angel quoted for it (sold)."""
    if p.get("leg") == "SELL":
        m = p.get("money_check") or {}
        legs = int(m.get("legs") or 1)
        return float(m.get("margin") or 0.0) / max(legs, 1)
    return float(p.get("premium") or 0.0)


def _own_cost(pick: Pick, cost: dict | None, paper: dict | None) -> dict | None:
    """What a lot costs. An added option buyer picks its own contracts, often not those at the money: the middle price its
    paper trades paid says more than today's option at the money."""
    typical = (paper or {}).get("typical_entry")
    if not cost or not typical:
        return cost
    return {**cost, "premium_per_lot": round(typical * cost["lot_size"], 2),
            "what": "option bought: about this much premium a lot (the middle price its paper trades paid)"}


async def summary() -> dict:
    from app.services.desk_switches import is_on
    st = await settings_map()
    picks = PICKS                              # one list for the whole answer, whatever the page adds or takes off meanwhile
    today = _today()

    def blank() -> dict:
        return {"trades": 0, "wins": 0, "net_pnl": 0.0, "fees": 0.0, "capital": 0.0, "days": set(), "today_net": 0.0,
                "today_trades": 0, "open": 0, "unrealized": 0.0}

    real: dict[str, dict] = {p.book: blank() for p in picks}
    gone: dict[str, dict] = {}                 # added from the page and taken off since: its real money stays in the totals
    open_rows, warnings = [], []
    async for p in positions_coll.find({"status": {"$in": ["CLOSED", *LIVE]}}):
        r = real.get(p.get("book"))
        if r is None and p.get("page"):
            g = gone.setdefault(p["book"], {"book": p["book"], "acct": p.get("acct"), "mkt": p.get("mkt"),
                                            "name": p.get("strategy_name"), "real": blank()})
            r = g["real"]
        if p["status"] in LIVE:
            open_rows.append(_row(p))
            if r is not None:
                r["open"] += 1
                r["unrealized"] += float(p.get("unrealized_pnl") or 0.0)
                r["capital"] += _capital(p)
            if p.get("reconcile_status") == "mismatch":
                warnings.append(f"{p['contract']['tradingsymbol']} ({p.get('acct')}): {p.get('reconcile_note')}. "
                                "No automatic exit is sent for it: check the Angel app.")
            placed = _aware((p.get("entry") or {}).get("placed_at"))
            if p["status"] == "PENDING" and placed and (_now() - placed).total_seconds() > ENTRY_WAIT_S + 90:
                warnings.append(f"{p['contract']['tradingsymbol']} ({p.get('acct')}): its entry order has not resolved "
                                f"in Angel's order book for {(_now() - placed).total_seconds() / 60:.0f} minutes.")
            if int(p.get("exit_rejects") or 0) >= 3:
                warnings.append(f"{p['contract']['tradingsymbol']} ({p.get('acct')}): Angel rejected its exit "
                                f"{p['exit_rejects']} times ({p.get('last_exit_error')}). Retried every "
                                f"{EXIT_RETRY_S:.0f} s; Angel squares it off at 15:20.")
            continue
        if r is None:
            continue
        net = float(p.get("realized_pnl") or 0.0)
        r["trades"] += 1
        r["wins"] += 1 if net > 0 else 0
        r["net_pnl"] += net
        r["fees"] += float(p.get("fees") or 0.0)
        r["capital"] += _capital(p)
        if p.get("closed_on"):
            r["days"].add(p["closed_on"])
        if p.get("closed_on") == today:
            r["today_net"] += net
            r["today_trades"] += 1
    costs = await lot_costs()
    paper = await paper_stats()
    for r in [*real.values(), *(g["real"] for g in gone.values())]:
        r["days"] = len(r["days"])
        for k in ("net_pnl", "fees", "capital", "today_net", "unrealized"):
            r[k] = round(r[k], 2)
        r["win_rate"] = round(r["wins"] / r["trades"] * 100, 1) if r["trades"] else None
        r["return_pct"] = round(r["net_pnl"] / r["capital"] * 100, 2) if r["capital"] else None
    strategies = []
    for p in picks:
        r = real[p.book]
        strategies.append({
            "book": p.book, "acct": p.acct, "mkt": p.mkt, "name": p.name, "channel": p.channel, "added": p.added,
            "page": p.page,
            "kind": p.kind, "underlying": p.underlying, "market_label": market_of(p.mkt)["label"],
            "on": st[p.book]["on"], "lots": st[p.book]["lots"], "max_lots": MAX_LOTS,
            "setting_updated_at": st[p.book]["updated_at"], "real": r, "paper": paper.get(p.book),
            "paper_source": ("NIFTY 50 Option Scalping desk, its Rs 2 lakh paper account" if p.scalp
                             else "Premium Strategies paper account"),
            "cost": _own_cost(p, (costs.get("books") or {}).get(p.book), paper.get(p.book)),
        })
    decisions = []
    start = datetime.combine(_ist().date(), datetime.min.time(), IST).astimezone(timezone.utc)
    async for d in state_coll.find({"at": {"$gte": start}}).sort("at", 1):
        if str(d.get("_id", "")).startswith("copy|"):
            decisions.append({"at": _iso(d.get("at")), "book": d.get("book"), "acct": d.get("acct"),
                              "paper_sym": d.get("paper_sym"), "side": d.get("side"),
                              "tradingsymbol": d.get("tradingsymbol"), "decision": d.get("decision")})
    try:
        mc_on = await is_on(DESK)
    except Exception:  # noqa: BLE001
        mc_on = None
    now = _ist()
    hhmm = now.strftime("%H:%M")
    counted = [*(s["real"] for s in strategies), *(g["real"] for g in gone.values())]
    totals = {
        "net_pnl": round(sum(r["net_pnl"] for r in counted), 2),
        "today_net": round(sum(r["today_net"] for r in counted), 2),
        "trades": sum(r["trades"] for r in counted),
        "wins": sum(r["wins"] for r in counted),
        "open": len(open_rows), "unrealized": round(sum(float(r.get("unrealized_pnl") or 0) for r in open_rows), 2),
        "on": sum(1 for s in strategies if s["on"]),
    }
    return {
        "desk": {"main_control_on": mc_on, "now_ist": now.isoformat(), "session": list(SESSION),
                 "in_session": SESSION[0] <= hhmm <= SESSION[1] and now.weekday() < 5,
                 "entry_cutoff": ENTRY_CUTOFF_HHMM, "square_off": SQUARE_OFF_HHMM, "exit_last": EXIT_LAST_HHMM,
                 "order_type": ORDER_TYPE, "product": PRODUCT, "skip_expiry_day": SKIP_EXPIRY_DAY,
                 "copy_window_min": round(COPY_WINDOW_S / 60), "max_lots": MAX_LOTS,
                 "angel_configured": angel_client.configured(), "last_tick": _last_tick.get("at"),
                 "last_notes": (_last_tick.get("entries") or {}).get("notes") or [],
                 "held": (_last_tick.get("manage") or {}).get("held") or []},
        "account": await account_funds(),
        "strategies": strategies, "removed": sorted(gone.values(), key=lambda g: g["book"]),
        "open_positions": open_rows, "decisions": decisions,
        "totals": totals, "warnings": warnings, "costs_at": costs.get("at"), "costs_error": costs.get("error"),
    }


async def order_log(limit: int = 100) -> list[dict]:
    rows = []
    async for e in events_coll.find({}).sort("at", -1).limit(int(limit)):
        e.pop("_id", None)
        e["at"] = _iso(e.get("at"))
        rows.append(e)
    return rows
