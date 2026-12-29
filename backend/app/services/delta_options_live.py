"""Delta Options Trading: REAL money on Delta Exchange India's BTC and XAUT options (13 Dec 2026, the owner's ask).

THE ASK. "In this module [Delta Exchange Live Trading] create one more sub module, name it Delta Options Trading, same
like the existing futures trading module, use the same UI ... two desks, gold and crypto ... connect the same account
we are trading in the main desk, both crypto and gold ... add these strategies ... initial capital 1 lot, give the
configuration to add or decrease the lots, set leverage as 10x ... and the configuration to add strategies to this
options desk from Premium Strategies, as it already is for the futures desks." The strategies were eight of the
YouTube option books the Premium paper desk trades on Delta's real option quotes (premium-paper-service/dx_desk.py):
six bitcoin (DXB-04, DXB-16, DXB-17, DXB-07, DXB-06, DXB-73) and two gold (DXG-01, DXG-04). None is backtested (the
owner's rule for these lists); their paper records were a few days old when they were picked.

TWO DESKS, ONE ACCOUNT. opt_crypto trades BTC options (the paper market BTC_OPT), opt_gold XAUT options (XAUT_OPT).
Both trade the Delta account the Main Desk's bitcoin and gold desks trade (premium_live's original account, the
sub-account TradingAI7 since 5 Dec 2026), with the same key file. Option contracts are products of their own on Delta
(C-BTC-90000-161226 ...), so nothing here ever trades, nets with or counts against the futures desks' BTCUSD, ETHUSD
and XAUTUSD, and premium_live's account checks never look at them. The wallet is shared: margin held here is margin the
futures desks do not have, and the other way round.

WHAT IT DOES. It copies each picked book's paper option positions (premium_trades in the box's local MongoDB, with
qty > 0, as every real-money desk copies) into real orders, LEG BY LEG:
- one lot = one paper unit: `ratio` contracts of every leg (one contract is 0.001 BTC or 0.001 XAUT). A strategy's lots
  (1..LOTS_MAX, the owner's, default 1) multiply every leg; a copy keeps the lots it opened with;
- every pass (TICK_S) each copy's legs are brought to what its paper position holds now: a paper leg open = side x ratio
  x lots contracts wanted, a paper leg closed (stop, target, time exit, adjustment) or the paper trade closed = 0. The
  difference goes to Delta as ONE limit order, immediate-or-cancel, at the best quote with SLIP_FRAC to spare (inside
  Delta's price band): what does not fill is tried again next pass. Legs that buy go first (a spread's protective wing
  before its short leg, a short bought back before a long is sold), so a half-done entry or exit is never a naked short
  it need not be;
- it follows every open paper position, however late it is seen (the futures desks' follow_all): switching a desk or
  a strategy ON copies the positions open on paper now, at today's prices; one that cannot go in yet WAITS (the reason
  on the page) - a missing quote, a contract Delta has in post-only or cancel-only mode, a refused order (tried again
  after RETRY_S), leverage not confirmed, the account not matching the copies on that contract;
- no leg is opened within NO_OPEN_S of its contract's settlement (BTC 12:00 UTC, XAUT 16:00 UTC): a leg still held then
  is settled by Delta itself, and booked here at its settlement value (the contract's own settlement price from Delta
  when it gives one, else the paper leg's own settlement, else its intrinsic value at the last spot seen);
- LEVERAGE (10x, the owner's) is set on each option contract and read back before its first opening order (Delta's
  default on options is 100x); a contract whose leverage cannot be confirmed takes no new contracts;
- before any order on a contract, the account's netted position on it must equal the sum of the copies' contracts on it
  (Delta nets every contract into one position per account). When it does not (a hand trade, an order whose answer was
  lost), nothing more is sent on that contract and the page says so with the numbers - the desk stays ON (the owner's
  rule since 1 Dec: no automatic switch-off, the problem shown instead);
- the paper desk silent PAPER_STALE_S: no new copy; silent PAPER_DEAD_S: every copy is closed (nothing manages it), as
  the futures desks close theirs;
- a copy closes when every leg is back to zero: its P&L = what its fills received less what they paid, times the
  contract value, less Delta's commissions (from Delta's own fills; settlements estimated by Delta's settlement fee).

TWO SETTINGS OF 30 DEC 2026, both OFF until the owner switches them on, desk by desk (set_setting: the words REAL MONEY,
and the PIN when one is required; OFF needs neither). They are fields of the desk's state document, read with it once a
pass: a change counts from the next pass, without a restart, and anything but a known value counts as OFF.
- legs_together = on: the legs of one trade are sent at the same moment (those that buy still before those that sell),
  and a new trade goes in WHOLE or not at all. Before anything is sent every leg must be tradable, with its leverage, a
  quote and the account as the copies say, and the wallet's free money must cover the margin of all legs together. A
  leg that does not fill is quoted and sent again at once, PAIR_ROUNDS times in all; when it still is not in, or Delta
  refuses it, the legs that did fill are closed again at once (and on every pass until they are out). The trade is
  tried again RETRY_S later, PAIR_TRIES times in all, then it stays out. A copy that was already open with a leg
  missing when the setting came on is left as it is: never closed by this rule.
  = shadow: the desk trades as with the setting OFF; what ON would have sent, the margin of all legs together and
  whether the free money covered it are written on the copy (pair_shadow). It only reads.
  = off (or shadow) again: nothing more is sent by the rule. A trade that is in stays in; one that only waited (nothing
  of it was ever sent) goes in the old way, leg by leg; one that was sent and taken out again, or is still being taken
  out, is closed to the last contract and stays out until its paper trade closes.
- look_s = 2 (seconds; 0 = OFF): between two passes the paper rows of the desk are looked at this often, and the next
  pass (of both desks, as every pass) starts at once when the paper desk has written something new, instead of after
  TICK_S.

THE SWITCHES. Each desk: off (no new copy and no order that adds contracts; open copies still follow their paper
exits to the close) or live; going live needs the
words REAL MONEY (and the PIN when premium_live requires one). Each strategy: ON (default) or OFF, and its lots;
raising the lots or switching ON needs the words, lowering or OFF never does. Main Control's Delta Exchange Live Trading
switch (module delta_live) OFF = the same on both desks; a strategy OFF, the same for its copies. A strategy can be added from the Premium
Strategies page (add_pick: any Delta-options paper book of the desk's market, ON at its lots) and taken off it
(remove_pick: only one added there, and only with no copy of it open). Every change is the owner's: this code never
switches a desk or a strategy on, and never off.

Collections (box-local, beside premium_live's): live_opt_state (one document a desk) and live_opt_trades (one a copy).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import os
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from app.services import delta_rest as DR
from app.services.delta_rest import Delta, DeltaError, fmt_tick

logger = logging.getLogger("delta_options_live")

CONFIRM = "REAL MONEY"
IST = timezone(timedelta(hours=5, minutes=30))
LEVERAGE = int(os.getenv("DELTA_OPT_LEVERAGE", "10"))
TICK_S = int(os.getenv("DELTA_OPT_TICK_S", "20"))
LEGS_TOGETHER = ("off", "shadow", "on")    # the desk's setting legs_together; every step up needs the words
PAIR_ROUNDS = 3                 # ... on: a leg that did not fill is quoted and sent this often in one pass
PAIR_TRIES = 3                  # ... and a new trade that could not go in whole is tried this often, RETRY_S apart
MARGIN_SPARE = 0.01             # ... the margin of all its legs, and this much more, must be free
SHADOW_EVERY_S = 60             # ... shadow: a trade that could not have gone in is looked at again this often
SHADOW_WAIT_S = 2.0             # ... and a look never holds up the desk's own orders longer than this
LOOK_MIN_S = 1.0                # the desk's setting look_s: 0 = OFF, or from this to under TICK_S
LOTS_DEFAULT = 1
LOTS_MAX = int(os.getenv("DELTA_OPT_LOTS_MAX", "100"))     # the page's stepper; margin is what really bounds a size
SLIP_FRAC = float(os.getenv("DELTA_OPT_SLIP_FRAC", "0.03"))  # a limit this share past the best quote (at least a tick)
NO_OPEN_S = 900                 # no leg is opened this close to its contract's settlement
SETTLE_GRACE_S = 120            # a contract past settlement this long is settled on Delta: booked here, never traded
RETRY_S = 120                   # a leg whose order Delta refused waits this long before the next try
PAPER_STALE_S = 1200            # the paper desk's option books silent this long: no new copy
PAPER_DEAD_S = 3600             # ... this long: every copy is closed (nothing manages its exits)
MISSING_GRACE_S = 300           # a copy's paper trade gone this long counts as closed
PRODUCT_TTL_S = 600             # a contract's spec (status, settlement time) is read again after this
LEV_TTL_S = 6 * 3600            # a confirmed leverage is trusted this long before it is read again
WALLET_TTL_S = 60
MARK_TTL_S = 60                 # a held leg's mark (the page's open P&L) is read again after this
SPOT_TTL_S = 60
RECENT_N = 100                  # closed copies the page lists
PICK_LOG_N = 200
PAGE_ADDED_MAX = 300
PAGE_KEY_MAX = 80
CV = {"BTC": 0.001, "XAUT": 0.001}          # contract value (Delta India, 13 Dec 2026), when the product does not say
SETTLE_H = {"BTC": 12, "XAUT": 16}          # settlement hour, UTC (the product's settlement_time wins)
SPOT_SYMBOL = {"BTC": "BTCUSD", "XAUT": "XAUTUSD"}   # the perpetual whose mark stands in for the spot on the page
TAKER, PREMIUM_CAP, SETTLE_FEE, SETTLE_CAP, GST = 0.0001, 0.035, 0.00015, 0.05, 0.18
STATE, TRADES = "live_opt_state", "live_opt_trades"
MODULE = "delta_live"           # Main Control: the Delta Exchange Live Trading switch, which this module sits under
CID_PREFIX = "o5"               # every order this module sends: its client order id starts so ("p5" is premium_live's)


@dataclass(frozen=True)
class OptPick:
    acct: str
    mkt: str
    name: str
    picked_at: str
    added_at: str | None = None      # added from the Premium Strategies page (kept in the desk's state); None: listed here


@dataclass(frozen=True)
class OptDesk:
    key: str
    title: str
    und: str                         # BTC | XAUT
    mkt: str                         # the paper market: BTC_OPT | XAUT_OPT
    picks: tuple[OptPick, ...]


PICKED_AT = "2026-12-13T19:30:00+05:30"
DESKS: dict[str, OptDesk] = {
    "opt_crypto": OptDesk("opt_crypto", "Delta Options · Crypto Desk", "BTC", "BTC_OPT", (
        OptPick("DXB-04", "BTC_OPT", "BTC overnight strangle at 23:30 IST: sell the OTM15 call and put of the next "
                "day's expiry; each leg stopped at 50%; up to four re-cost re-entries per leg; out 17:15 IST next day",
                PICKED_AT),
        OptPick("DXB-16", "BTC_OPT", "BTC ATM straddle at 18:00 IST: sell the next day's ATM call and put; out when 50% "
                "of the credit is earned or the loss equals the credit; else held to expiry", PICKED_AT),
        OptPick("DXB-17", "BTC_OPT", "BTC 2-day strangle at 22:30 IST: on the expiry two days out sell the call and put "
                "1.8 times the ATM straddle's price away from ATM; each leg stopped at 100%; out 17:25 IST on the "
                "expiry day; a new one every night", PICKED_AT),
        OptPick("DXB-07", "BTC_OPT", "BTC weekly strangle: sell the call and put priced nearest $200 on the first "
                "Friday expiry at least 7 days out; when either leg's price doubles close both; book at 10% of the "
                "credit; open a new one at once after either", PICKED_AT),
        OptPick("DXB-06", "BTC_OPT", "BTC monthly strangle: sell next month's monthly call and put priced nearest "
                "$1000 each; when either leg's price doubles close both; book at 10% of the credit; open a new one at "
                "once after either", PICKED_AT),
        OptPick("DXB-73", "BTC_OPT", "BTC 0DTE 25-delta short strangle: every day at 11:00 IST on today's expiry sell "
                "the call and put nearest 25 delta; out when the pair costs 50% of the credit (target) or twice it "
                "(stop); else held to the 17:30 IST settlement", PICKED_AT),
    )),
    "opt_gold": OptDesk("opt_gold", "Delta Options · Gold Desk", "XAUT", "XAUT_OPT", (
        OptPick("DXG-01", "XAUT_OPT", "XAUT Friday call calendars at 12:30 IST: sell today's ATM call and buy "
                "tomorrow's same strike, and the same two strikes ($20) higher; no stop; the sold calls expire 21:30 "
                "IST, the bought ones are sold then", PICKED_AT),
        OptPick("DXG-04", "XAUT_OPT", "XAUT strangle at 16:30 IST: sell the OTM1 call and put; each leg out at a 75% "
                "target or a 30% stop; one re-cost re-entry per leg after a stop; everything out 23:00 IST; Monday to "
                "Friday", PICKED_AT),
    )),
}
MARKETS = {d.mkt: d.key for d in DESKS.values()}
for _d in DESKS.values():
    if len({(p.acct, p.mkt) for p in _d.picks}) != len(_d.picks) or any(p.mkt != _d.mkt for p in _d.picks):
        raise RuntimeError(f"the {_d.key} options desk lists a book twice or one of another market")

_LOCKS: dict[str, asyncio.Lock] = {k: asyncio.Lock() for k in DESKS}
_WAITING: dict[str, dict] = {k: {} for k in DESKS}      # desk -> {copy or paper id: why it waits}, from its last pass
_PRODUCTS: dict[str, tuple[float, dict]] = {}           # symbol -> (read at, spec)
_LEV: dict[int, float] = {}                             # product id -> when 10x was confirmed
_NEXT_TRY: dict[str, float] = {}                        # copy id|leg -> no order before this (after a refusal)
_CACHE: dict[str, tuple[float, object]] = {}            # wallet, spots
_LAST: dict = {"cycle_at": 0.0, "error": None}
_LOOK: dict[str, tuple[float, set]] = {}              # look_s: desk -> (seconds, the books it copies), at its last pass
_SEEN: dict[tuple, float] = {}                          # look_s: the paper rows and legs the looks have seen -> when
_CLIENT: Delta | None = None


def _client() -> Delta:
    """The original account's client (premium_live's account "": the Main Desk's), signing with its key file."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = Delta()
    return _CLIENT


def _now() -> float:
    return time.time()


def _iso_now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _day(t: float) -> str:
    return datetime.fromtimestamp(t, IST).date().isoformat()


def _db():
    """The box's local MongoDB that holds the paper desk, through premium_live's own accessor (premium_paper._database):
    the same database, and the one a test of premium_live puts its fakes in."""
    from app.services import premium_live
    return premium_live._db()


def _num(v, default: float = 0.0) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return x if math.isfinite(x) else default


def _ts(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).timestamp()
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return None


# ── contracts ────────────────────────────────────────────────────────────────────────────────────────────────────────

def parse(sym: str) -> tuple[str, str, float, int] | None:
    """'C-BTC-90000-161226' -> ('C', 'BTC', 90000.0, settlement epoch); None when it is not an option symbol."""
    try:
        typ, und, k, d = sym.split("-")
        if typ not in ("C", "P") or len(d) != 6:
            return None
        t = datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2]), SETTLE_H.get(und, 12), tzinfo=timezone.utc)
        return typ, und, float(k), int(t.timestamp())
    except (ValueError, AttributeError):
        return None


def intrinsic(sym: str, spot: float) -> float:
    p = parse(sym)
    if p is None or spot <= 0:
        return 0.0
    typ, _, k, _ = p
    return max(spot - k, 0.0) if typ == "C" else max(k - spot, 0.0)


def fee_est(price: float, spot: float, cv: float, contracts: int) -> float:
    """Delta India's option fee a contract: min(0.01% of the underlying notional, 3.5% of the premium), plus GST."""
    return abs(contracts) * min(TAKER * spot * cv, PREMIUM_CAP * price * cv) * (1 + GST)


def settle_fee_est(value: float, spot: float, cv: float, contracts: int) -> float:
    if value <= 0:
        return 0.0
    return abs(contracts) * min(SETTLE_FEE * spot * cv, SETTLE_CAP * value * cv) * (1 + GST)


async def _product(sym: str) -> dict:
    """An option contract's spec from Delta's public API: id, contract value, tick, trading status, settlement time."""
    hit = _PRODUCTS.get(sym)
    if hit and _now() - hit[0] < PRODUCT_TTL_S:
        return hit[1]
    p = await _client().request("GET", f"/v2/products/{sym}", signed=False)
    ct = str((p or {}).get("contract_type") or "")
    if not p or not p.get("id") or ct not in ("call_options", "put_options"):
        raise DeltaError(f"{sym}: not an option contract on Delta ({ct or 'no spec'})")
    pr = parse(sym)
    spec = {"id": int(p["id"]), "symbol": str(p.get("symbol") or sym), "cv": _num(p.get("contract_value"), 0.001) or 0.001,
            "tick": _num(p.get("tick_size"), 0.1) or 0.1, "status": str(p.get("trading_status") or ""),
            "state": str(p.get("state") or ""), "settle_t": _ts(p.get("settlement_time")) or (pr[3] if pr else None),
            "settlement_price": _num(p.get("settlement_price"), 0.0) or None}
    _PRODUCTS[sym] = (_now(), spec)
    return spec


async def _quote(sym: str) -> dict:
    """Best bid / ask, mark, spot and Delta's price band for one contract (public ticker)."""
    t = await _client().request("GET", f"/v2/tickers/{sym}", signed=False)
    q = (t or {}).get("quotes") or {}
    band = (t or {}).get("price_band") or {}
    return {"bid": _num(q.get("best_bid")), "ask": _num(q.get("best_ask")), "mark": _num((t or {}).get("mark_price")),
            "spot": _num((t or {}).get("spot_price")), "lo": _num(band.get("lower_limit")),
            "hi": _num(band.get("upper_limit")), "at": _now()}


async def _spot(und: str) -> float | None:
    hit = _CACHE.get(f"spot:{und}")
    if hit and _now() - hit[0] < SPOT_TTL_S:
        return hit[1]  # type: ignore[return-value]
    try:
        t = await _client().request("GET", f"/v2/tickers/{SPOT_SYMBOL[und]}", signed=False)
        v = _num((t or {}).get("spot_price")) or _num((t or {}).get("mark_price")) or None
    except DeltaError:
        v = None
    _CACHE[f"spot:{und}"] = (_now(), v)
    return v


async def _leverage_ok(pid: int, change: bool = True) -> tuple[bool, str | None]:
    """LEVERAGE confirmed on the contract (set when it differs, then read back). `change` False: only read."""
    at = _LEV.get(pid)
    if at and _now() - at < LEV_TTL_S:
        return True, None
    D = _client()
    try:
        lev = await D.leverage(pid)
        if not change:
            return True, None
        if int(round(lev)) != LEVERAGE:
            await D.set_leverage(pid, LEVERAGE)
            lev = await D.leverage(pid)
    except DeltaError as exc:
        return False, f"its leverage could not be set to {LEVERAGE}x: {exc}"[:240]
    if int(round(lev)) != LEVERAGE:
        return False, f"Delta reads {lev:g}x on it after setting {LEVERAGE}x"
    _LEV[pid] = _now()
    return True, None


def _cid(copy_id: str, leg: int, n: int) -> str:
    return (CID_PREFIX + hashlib.sha1(f"{copy_id}|{leg}|{n}".encode()).hexdigest())[:32]


async def _send(spec: dict, side: str, size: int, limit: float, cid: str) -> dict:
    """One immediate-or-cancel limit order; what filled. An answer lost in transit is looked up by its client id."""
    D = _client()
    body = {"product_id": spec["id"], "size": int(size), "side": side, "order_type": "limit_order",
            "limit_price": fmt_tick(limit, spec["tick"]), "time_in_force": "ioc", "client_order_id": cid}
    try:
        o = DR._order(await D.request("POST", "/v2/orders", body))
    except DeltaError as exc:
        if not exc.ambiguous:
            raise
        try:
            o = await D.order_by_client_id(cid)
        except DeltaError:
            raise exc from None
        if not o["id"]:
            raise exc from None
    if o["id"] and o["state"] in ("open", "pending"):      # an immediate-or-cancel order never rests; if one does,
        try:                                               # it is cancelled and read back
            o = await D.cancel_order(spec["id"], o["id"])
        except DeltaError:
            o = await D.order(o["id"])
    return {"id": o["id"], "filled": int(o["filled"]), "avg": float(o["avg_price"]), "fee": float(o["commission"]),
            "state": o["state"]}


# ── state ────────────────────────────────────────────────────────────────────────────────────────────────────────────

async def _state(db, desk: str) -> dict:
    st = await getattr(db, STATE).find_one({"_id": desk})
    if st is None:
        st = {"_id": desk, "mode": "off", "since": _now(), "pick_cfg": {}, "added_picks": [], "pick_log": []}
        await getattr(db, STATE).update_one({"_id": desk}, {"$setOnInsert": st}, upsert=True)
    return st


async def _set_state(db, desk: str, **fields) -> None:
    await getattr(db, STATE).update_one({"_id": desk}, {"$set": fields}, upsert=True)


def _picks(desk: OptDesk, st: dict) -> list[OptPick]:
    out = list(desk.picks)
    have = {(p.acct, p.mkt) for p in out}
    for x in st.get("added_picks") or []:
        if not isinstance(x, dict) or x.get("mkt") != desk.mkt or not x.get("acct"):
            continue
        if (x["acct"], x["mkt"]) in have:
            continue
        have.add((x["acct"], x["mkt"]))
        out.append(OptPick(str(x["acct"]), desk.mkt, str(x.get("name") or x["acct"]), str(x.get("picked_at") or ""),
                           str(x.get("added_at") or "") or None))
    return out


def _key(p: OptPick) -> str:
    return f"{p.acct}|{p.mkt}"


def _cfg(st: dict, key: str) -> dict:
    c = (st.get("pick_cfg") or {}).get(key) or {}
    lots = int(_num(c.get("lots"), LOTS_DEFAULT)) or LOTS_DEFAULT
    return {"lots": min(max(lots, 1), LOTS_MAX), "on": bool(c.get("on", True)), "at": c.get("at")}


def _settings(st: dict) -> dict:
    """The desk's two settings, from its state document. Missing, or anything but a known value: OFF."""
    how, look = st.get("legs_together"), st.get("look_s")
    good = isinstance(look, (int, float)) and not isinstance(look, bool) and LOOK_MIN_S <= look < TICK_S
    return {"legs_together": how if how in LEGS_TOGETHER else "off", "look_s": float(look) if good else 0.0}


# ── the paper side ───────────────────────────────────────────────────────────────────────────────────────────────────

async def _paper_age(db, picks: list[OptPick]) -> float:
    """Seconds since the paper desk last ran these books (premium_books signal_at, written every options cycle that
    read quotes): its chain recorder or its options group stopped = old."""
    ids = [_key(p) for p in picks]
    newest = None
    async for b in db.premium_books.find({"_id": {"$in": ids}}, {"signal_at": 1}):
        t = _ts(b.get("signal_at"))
        if t is not None and (newest is None or t > newest):
            newest = t
    return _now() - newest if newest is not None else float("inf")


async def _paper_docs(db, picks: list[OptPick], on_keys: set[str], ids: list[str]) -> dict[str, dict]:
    """The open sized paper positions of the strategies ON, and every paper trade an open copy points at."""
    out: dict[str, dict] = {}
    books = sorted(k for k in on_keys if k in {_key(p) for p in picks})
    ors: list[dict] = []
    if books:
        ors.append({"book": {"$in": books}, "open": True, "qty": {"$gt": 0}})
    if ids:
        ors.append({"_id": {"$in": ids}})
    if not ors:
        return out
    async for t in db.premium_trades.find({"$or": ors} if len(ors) > 1 else ors[0]):
        out[str(t["_id"])] = t
    return out


def _paper_legs(doc: dict | None) -> list[dict]:
    return [x for x in ((doc or {}).get("legs") or []) if isinstance(x, dict) and x.get("sym")]


# ── a copy ───────────────────────────────────────────────────────────────────────────────────────────────────────────

class Pass:
    """One cycle's view of the account, shared by both desks: Delta's positions (read once, when an order is due) and
    the copies' contracts by symbol, kept in step with every fill."""

    def __init__(self, expected: dict[str, int]):
        self.expected = expected
        self.positions: dict[int, dict] | None = None
        self.pos_error: str | None = None
        self.orders = 0

    async def held(self, pid: int) -> int | None:
        if self.positions is None and self.pos_error is None:
            try:
                self.positions = await _client().positions()
            except DeltaError as exc:
                self.pos_error = f"Delta's positions could not be read: {exc}"[:240]
        if self.positions is None:
            return None
        return int((self.positions.get(pid) or {}).get("size") or 0)

    def filled(self, pid: int, sym: str, signed: int) -> None:
        self.expected[sym] = self.expected.get(sym, 0) + signed
        if self.positions is not None:
            cur = self.positions.setdefault(pid, {"size": 0, "symbol": sym})
            cur["size"] = int(cur.get("size") or 0) + signed


async def _expected(db) -> dict[str, int]:
    out: dict[str, int] = {}
    async for c in getattr(db, TRADES).find({"status": "open"}, {"legs": 1}):
        for x in c.get("legs") or []:
            if int(x.get("held") or 0) and not x.get("settled"):
                out[x["sym"]] = out.get(x["sym"], 0) + int(x["held"])
    return out


def _new_copy(desk: OptDesk, pick: OptPick, doc: dict, lots: int) -> dict:
    now = _now()
    legs = []
    for i, x in enumerate(_paper_legs(doc)):
        legs.append(_leg_of(i, x))
    return {"_id": f"{desk.key}|{doc['_id']}", "desk": desk.key, "paper_id": str(doc["_id"]), "key": _key(pick),
            "acct": pick.acct, "mkt": pick.mkt, "name": pick.name, "lots": int(lots), "status": "open", "mode": "live",
            "created_at": now, "updated_at": now, "opened_at": None, "closed_at": None, "close_reason": None,
            "manual": False, "legs": legs, "paper": _paper_view(doc), "fees_usd": 0.0, "pnl_usd": None,
            "unrealised_usd": 0.0, "capital_usd": 0.0, "filled": False, "last_error": None, "missing_since": None,
            "entry_late_s": max(0.0, now - _num(doc.get("entry_t"), now))}


def _leg_of(i: int, x: dict) -> dict:
    p = parse(str(x["sym"]))
    return {"i": i, "sym": str(x["sym"]), "side": int(x.get("side") or 0), "ratio": int(x.get("ratio") or 1),
            "want": 0, "held": 0, "cash": 0.0, "fees": 0.0, "fills": [], "settle_t": p[3] if p else None,
            "settled": False, "settle_px": None, "settle_src": None, "mark": None, "spot": None, "note": None,
            "paper_exit": None}


def _paper_view(doc: dict) -> dict:
    return {"entry_t": doc.get("entry_t"), "setup": doc.get("setup"), "credit": doc.get("entry"), "sym": doc.get("sym"),
            "open": bool(doc.get("open")), "reason": doc.get("reason"), "exit_t": doc.get("exit_t")}


def _leg_pnl(x: dict, cv: float) -> float:
    held = int(x.get("held") or 0)
    px = x.get("settle_px") if x.get("settled") else x.get("mark")
    if held and px is None:
        px = (x["fills"][-1]["price"] if x.get("fills") else 0.0)
    return (float(x.get("cash") or 0.0) + held * float(px or 0.0)) * cv - float(x.get("fees") or 0.0)


def _capital(c: dict, cv: float, spot: float | None) -> float:
    """Margin the copy holds now, estimated: a long leg its premium, a short leg the premium plus 1/LEVERAGE of the
    underlying notional (Delta's isolated margin at the desk's leverage)."""
    tot = 0.0
    for x in c.get("legs") or []:
        h = int(x.get("held") or 0)
        if not h or x.get("settled"):
            continue
        px = float(x.get("mark") or 0.0)
        s = float(x.get("spot") or spot or 0.0)
        tot += abs(h) * cv * (px if h > 0 else px + s / LEVERAGE)
    return tot


async def _manage(db, ps: Pass, desk: OptDesk, c: dict, doc: dict | None, paper_age: float, waiting: dict,
                  allow_open: bool = True, together: str = "off") -> dict:
    """Bring one copy's legs to what its paper position holds now; record fills, settlements and its close.

    `allow_open` False (the desk OFF, Main Control OFF, the strategy OFF, or closing on the owner's ask): no order that
    adds contracts - only those that take them away - so a switch OFF never adds exposure, even a paper re-entry leg.
    `together`: the desk's setting legs_together, as this pass read it."""
    now = _now()
    cid = c["_id"]
    rep = {"orders": 0, "errors": 0}
    cv = CV.get(desk.und, 0.001)
    # its paper trade now: which legs are wanted
    reason = None
    if doc is None:
        c["missing_since"] = c.get("missing_since") or now
        if now - float(c["missing_since"]) >= MISSING_GRACE_S:
            reason = "its paper trade disappeared"
    else:
        c["missing_since"] = None
        c["paper"] = _paper_view(doc)
        legs_p = _paper_legs(doc)
        for i in range(len(c["legs"]), len(legs_p)):          # an adjustment added a leg
            c["legs"].append(_leg_of(i, legs_p[i]))
        if not doc.get("open"):
            reason = f"its paper trade closed ({doc.get('reason') or 'closed'})"
    if c.get("manual"):
        reason = c.get("close_reason") or "closed on the owner's ask"
    if reason is None and paper_age >= PAPER_DEAD_S:
        reason = f"the paper desk has been silent {int(paper_age // 60)} minutes: nothing manages its exits"
    # its paper trade briefly missing (the paper ledger rewrites an open trade every cycle): nothing changes until
    # MISSING_GRACE_S has passed - no order, no close
    hold = doc is None and reason is None
    legs_p = _paper_legs(doc)
    for x in c["legs"]:
        if hold:
            break
        pl = legs_p[x["i"]] if x["i"] < len(legs_p) else None
        if pl is not None:
            x["paper_exit"] = pl.get("exit")
        if reason is not None or pl is None or pl.get("exit_t") is not None or pl.get("entry_t") is None:
            x["want"] = 0
        else:
            x["want"] = int(pl.get("side") or 0) * int(pl.get("ratio") or 1) * int(c["lots"])
    running = not hold and reason is None                     # its paper trade is there and open
    if running and together == "on":
        _pair_wants(c, doc)
    left_out = running and together != "on" and _pair_left(c)
    # settled contracts: Delta settles a held leg itself; book it at its settlement value
    for x in c["legs"]:
        st_t = x.get("settle_t")
        if x.get("settled") or not int(x.get("held") or 0) or st_t is None or now < st_t + SETTLE_GRACE_S:
            continue
        px, src = None, None
        try:
            spec = await _product(x["sym"])
            # an expired OPTION's settlement_price is the option's own value, booked as it is - not the index price.
            # Fed to intrinsic() it booked P-BTC-46800-151226 (settled 1,400.35) at 46,800 - 1,400.35 = 45,399.65,
            # a -$44 loss Delta never took, and an in-the-money call at 0 (15 Dec 2026)
            if spec.get("settlement_price"):
                px, src = float(spec["settlement_price"]), "Delta's settlement price"
        except DeltaError:
            pass
        if px is None and x.get("paper_exit") is not None:
            px, src = float(x["paper_exit"]), "the paper leg's settlement"
        if px is None:
            sp = x.get("spot") or await _spot(desk.und) or 0.0
            px, src = intrinsic(x["sym"], float(sp)), "the last spot seen"
        h = int(x["held"])
        x["fees"] = float(x.get("fees") or 0.0) + settle_fee_est(px, float(x.get("spot") or px or 0.0), cv, h)
        x["cash"] = float(x.get("cash") or 0.0) + h * px
        x["settled"], x["settle_px"], x["settle_src"] = True, px, src
        x["fills"].append({"at": now, "qty": -h, "price": px, "fee": None, "id": None, "settle": True})
        ps.expected[x["sym"]] = ps.expected.get(x["sym"], 0) - h
        x["held"] = 0
        _CACHE.pop(f"pos:{desk.und}", None)
    # orders: the legs that buy first
    todo = [] if hold else [x for x in c["legs"] if not x.get("settled") and int(x["want"]) != int(x["held"])]
    todo.sort(key=lambda x: 0 if int(x["want"]) - int(x["held"]) > 0 else 1)

    async def send_leg(x: dict) -> None:
        """One leg's one order: every check, its quote, the order, what filled."""
        diff = int(x["want"]) - int(x["held"])
        w, h = int(x["want"]), int(x["held"])
        opening = w != 0 and (h == 0 or (w > 0) != (h > 0) or abs(w) > abs(h))
        k = f"{cid}|{x['i']}"
        if _NEXT_TRY.get(k, 0) > now:
            waiting[cid] = x.get("note") or "a refused order: tried again shortly"
            return
        if x.get("settle_t") is not None and now >= x["settle_t"] - (NO_OPEN_S if opening else 30):
            if opening:
                x["want"] = int(x["held"])          # too near settlement to open; what is held settles on Delta
                x["note"] = "too near its settlement to open"
            return
        try:
            spec = await _product(x["sym"])
        except DeltaError as exc:
            x["note"] = str(exc)[:200]
            waiting[cid] = x["note"]
            return
        if spec["status"] != "operational" or spec["state"] != "live":
            x["note"] = f"Delta has {x['sym']} {spec['status'] or spec['state'] or 'closed'}: no order now"
            waiting[cid] = x["note"]
            return
        held = await ps.held(spec["id"])
        if held is None:
            waiting[cid] = ps.pos_error or "Delta's positions could not be read"
            return
        if held != ps.expected.get(x["sym"], 0):
            x["note"] = (f"Delta holds {held:+d} {x['sym']}, the copies {ps.expected.get(x['sym'], 0):+d}: nothing is "
                         "sent on it until they match (the desk stays on)")
            waiting[cid] = x["note"]
            return
        if opening and not allow_open:
            x["note"] = "switched OFF: no new contracts; what is held follows its paper to the close"
            waiting[cid] = x["note"]
            return
        if opening:
            ok, why = await _leverage_ok(spec["id"])
            if not ok:
                x["note"] = why
                waiting[cid] = why
                return
        try:
            q = await _quote(x["sym"])
        except DeltaError as exc:
            x["note"] = f"no quote: {exc}"[:200]
            waiting[cid] = x["note"]
            return
        x["mark"], x["spot"], x["mark_at"] = (q["mark"] or x.get("mark")), (q["spot"] or x.get("spot")), now
        side = "buy" if diff > 0 else "sell"
        if side == "buy":
            if q["ask"] <= 0:
                x["note"] = "no seller on Delta now"
                waiting[cid] = x["note"]
                return
            limit = max(q["ask"] * (1 + SLIP_FRAC), q["ask"] + spec["tick"])
            if q["hi"] > 0:
                limit = min(limit, q["hi"])
        else:
            if q["bid"] <= 0:
                x["note"] = "no buyer on Delta now"
                waiting[cid] = x["note"]
                return
            limit = min(q["bid"] * (1 - SLIP_FRAC), q["bid"] - spec["tick"])
            if q["lo"] > 0:
                limit = max(limit, q["lo"])
            limit = max(limit, spec["tick"])
        n = len(x["fills"]) + int(x.get("tries") or 0)
        x["tries"] = int(x.get("tries") or 0) + 1
        try:
            r = await _send(spec, side, abs(diff), limit, _cid(cid, x["i"], n))
        except DeltaError as exc:
            x["note"] = f"Delta refused the order: {exc}"[:240]
            _NEXT_TRY[k] = now + RETRY_S
            waiting[cid] = x["note"]
            c["last_error"] = x["note"]
            rep["errors"] += 1
            return
        rep["orders"] += 1
        ps.orders += 1
        f = int(r["filled"])
        if f <= 0:
            x["note"] = f"nothing filled at {limit:g} (immediate-or-cancel): tried again next pass"
            waiting[cid] = x["note"]
            return
        signed = f if side == "buy" else -f
        px = float(r["avg"] or limit)
        fee = float(r["fee"]) if r.get("fee") else fee_est(px, float(x.get("spot") or 0.0), cv, f)
        x["held"] = int(x["held"]) + signed
        x["cash"] = float(x.get("cash") or 0.0) - signed * px
        x["fees"] = float(x.get("fees") or 0.0) + fee
        x["fills"].append({"at": _now(), "qty": signed, "price": px, "fee": fee, "id": r.get("id")})
        x["note"] = None if f == abs(diff) else f"{f} of {abs(diff)} filled: the rest next pass"
        ps.filled(spec["id"], x["sym"], signed)
        _CACHE.pop(f"pos:{desk.und}", None)          # the page's account read is stale now
        c["filled"] = True
        c["opened_at"] = c.get("opened_at") or _now()
        c["last_error"] = None

    if together == "on":
        await _together(ps, desk, c, todo, send_leg, waiting, rep, now, allow_open)
    else:
        if together == "shadow" and running:
            await _shadow(ps, desk, c, doc, now, allow_open)
        for x in todo:
            await send_leg(x)
        if left_out:
            c["pair"]["undo"] = any(int(x["held"]) for x in c["legs"])
            waiting.setdefault(cid, "its legs did not go in together and were closed again; legs_together is not on "
                                    "now, so it stays out until its paper trade closes")
    # marks of the legs held (read again at most every MARK_TTL_S)
    for x in c["legs"]:
        if int(x.get("held") or 0) and not x.get("settled") and now - float(x.get("mark_at") or 0) >= MARK_TTL_S:
            try:
                q = await _quote(x["sym"])
                x["mark"], x["spot"], x["mark_at"] = (q["mark"] or x.get("mark")), (q["spot"] or x.get("spot")), now
            except DeltaError:
                pass
    held_any = any(int(x.get("held") or 0) for x in c["legs"] if not x.get("settled"))
    want_any = any(int(x.get("want") or 0) for x in c["legs"] if not x.get("settled"))
    c["unrealised_usd"] = round(sum(_leg_pnl(x, cv) for x in c["legs"]), 6)
    c["fees_usd"] = round(sum(float(x.get("fees") or 0.0) for x in c["legs"]), 6)
    c["capital_usd"] = round(max(float(c.get("capital_usd") or 0.0), _capital(c, cv, await _spot(desk.und))), 6)
    c["updated_at"] = _now()
    if not hold and not held_any and (reason is not None or not want_any):
        if reason is not None or not doc.get("open"):
            c["status"] = "closed"
            c["closed_at"] = _now()
            c["close_reason"] = reason or "every leg closed"
            c["pnl_usd"] = round(sum(_leg_pnl(x, cv) for x in c["legs"]), 6)
            c["unrealised_usd"] = 0.0
            waiting.pop(cid, None)
    await getattr(db, TRADES).replace_one({"_id": cid}, c, upsert=True)
    return rep


# ── legs_together: a new trade goes in whole or not at all ───────────────────────────────────────────────────────────

def _first_legs(c: dict, doc: dict) -> list[dict]:
    """The legs its paper trade was opened with (later ones are re-entries and adjustments)."""
    legs_p = _paper_legs(doc)
    return [x for x in c["legs"] if x["i"] < len(legs_p) and legs_p[x["i"]].get("entry_t") == doc.get("entry_t")]


def _pair_wants(c: dict, doc: dict) -> None:
    """A copy's `pair` is there from its first pass when it began with nothing held and two or more legs to open:
    {tries, undo: being closed again, whole: every leg was in once, why}. Until it is whole, only the legs its paper
    trade was opened with are wanted, and none at all while it is being closed again, after PAIR_TRIES, or once the
    paper trade itself has lost one of them: it is never copied by halves."""
    first, pair = _first_legs(c, doc), c.get("pair")
    if pair is None:
        if len(first) < 2 or c.get("filled") or not all(int(x["want"]) for x in first):
            return
        pair = c["pair"] = {"tries": 0, "undo": False, "whole": False, "why": None}
    if pair["whole"]:
        return
    out = pair["undo"] or pair["tries"] >= PAIR_TRIES or not all(int(x["want"]) for x in first)
    for x in c["legs"]:
        if out or not any(x is y for y in first):
            x["want"] = 0


def _pair_left(c: dict) -> bool:
    """The setting is not ON (any more). A trade that is in whole is like any other. One that only waited, nothing of it
    ever sent, goes in the old way from here on. One that was sent and taken out again, or is still being taken out:
    wanted no more (True), so what is held of it is closed, and it stays out until its paper trade closes."""
    pair = c.get("pair")
    if not pair or pair["whole"]:
        return False
    if not pair["tries"]:
        del c["pair"]
        return False
    for x in c["legs"]:
        x["want"] = 0
    return True


def _takes(n: int, px: float, spot: float, cv: float) -> float:
    """What n contracts take from the free money: a bought leg its price, a sold leg 1/LEVERAGE of the underlying's
    value (its premium comes in and is held); and the fee."""
    return abs(n) * cv * (px if n > 0 else spot / LEVERAGE) + fee_est(px, spot, cv, n)


async def _pair_ready(ps: Pass, desk: OptDesk, legs: list[dict], allow_open: bool,
                      seen: dict | None = None) -> str | None:
    """Why these legs cannot all be opened now, or None. The orders make the same checks again; what one of them cannot
    see is the other legs, and the margin of all of them together against the wallet's free money.

    `seen` (the shadow's look): nothing is set at Delta, the legs count as if none of them were in, and what was found
    is written into it: each leg's price and need, the free money, and what the legs that are in hold of it (own)."""
    if not allow_open:
        return "switched OFF: no new contracts"
    cv = CV.get(desk.und, 0.001)
    await ps.held(0)                                     # the account, read once

    async def one(x: dict) -> tuple[str | None, float]:
        if x.get("settle_t") is not None and _now() >= x["settle_t"] - NO_OPEN_S:
            return f"{x['sym']} is too near its settlement to open", 0.0
        spec = await _product(x["sym"])
        if spec["status"] != "operational" or spec["state"] != "live":
            return f"Delta has {x['sym']} {spec['status'] or spec['state'] or 'closed'}: no order now", 0.0
        held, exp = await ps.held(spec["id"]), ps.expected.get(x["sym"], 0)
        if held is None:
            return ps.pos_error or "Delta's positions could not be read", 0.0
        if held != exp:
            return (f"Delta holds {held:+d} {x['sym']}, the copies {exp:+d}: nothing is sent on it until they match "
                    "(the desk stays on)"), 0.0
        ok, why = await _leverage_ok(spec["id"], change=seen is None)
        if not ok:
            return why, 0.0
        q = await _quote(x["sym"])
        n = int(x["want"]) - (int(x["held"]) if seen is None else 0)
        px = q["ask"] if n > 0 else q["bid"]
        if px <= 0 or q["spot"] <= 0:
            return f"no {'seller' if n > 0 else 'buyer'} of {x['sym']} on Delta now, or no spot price", 0.0
        need = _takes(n, px, q["spot"], cv)
        if seen is not None:
            next(r for r in seen["legs"] if r["i"] == x["i"]).update(price=px, need=round(need, 4))
            seen["own"] += _takes(int(x["held"]), px, q["spot"], cv)
        return None, need

    got = await asyncio.gather(*(one(x) for x in legs), _client().wallet(), return_exceptions=True)
    for r in got:
        if isinstance(r, BaseException):
            return f"not every leg could be checked: {r}"[:240]
    why = next((r[0] for r in got[:-1] if r[0]), None)
    need, free = sum(r[1] for r in got[:-1]) * (1 + MARGIN_SPARE), float(got[-1]["available"])
    if seen is not None:
        seen["free"] = round(free, 4)
        free += seen["own"]
        if not why:
            seen["need"], seen["covered"] = round(need, 4), need <= free
    if why:
        return why
    if need > free:
        return f"not enough free margin for all {len(legs)} legs together: ${need:.2f} needed, ${free:.2f} free"
    return None


async def _shadow(ps: Pass, desk: OptDesk, c: dict, doc: dict, now: float, allow_open: bool) -> None:
    """legs_together = shadow: what ON would have done with a new trade, just before the old way sends its legs. On the
    copy: pair_shadow = {looks, over, first, last}, a look being {at, ok, why, legs, need, free, own, covered}. It looks
    again every SHADOW_EVERY_S until it is ok, or until the paper trade has lost a leg. It sends nothing, sets nothing
    and says nothing on the page's waiting list; what goes wrong in it is written down and goes no further."""
    legs, rec = _first_legs(c, doc), c.get("pair_shadow")
    there = len(legs) > 1 and all(int(x["want"]) for x in legs)
    if rec and (rec["over"] or now - rec["last"]["at"] < SHADOW_EVERY_S):
        return
    if not rec and (not there or c.get("filled")):       # one leg only, or in already when the setting came on
        return
    seen = {"at": now, "ok": False, "why": None, "need": None, "free": None, "own": 0.0, "covered": None,
            "legs": [{"i": x["i"], "sym": x["sym"], "side": "buy" if int(x["want"]) > 0 else "sell",
                      "contracts": abs(int(x["want"])), "price": None, "need": None} for x in legs]}
    try:
        seen["why"] = "its paper trade has lost a leg: never copied by halves" if not there else await asyncio.wait_for(
            _pair_ready(ps, desk, legs, allow_open, seen), SHADOW_WAIT_S)
    except Exception as exc:  # noqa: BLE001 - a shadow never touches the trade
        seen["why"] = f"the look failed: {type(exc).__name__} {exc}".strip()[:240]
    seen["ok"], seen["own"] = seen["why"] is None, round(seen["own"], 4)
    rec = c["pair_shadow"] = {"looks": (rec["looks"] if rec else 0) + 1, "over": seen["ok"] or not there,
                              "first": rec["first"] if rec else seen, "last": seen}
    if rec["looks"] == 1 or rec["over"]:
        logger.warning("[delta options %s] shadow %s: %s", desk.key, c["_id"], seen["why"] or (
            f"all {len(legs)} legs together, ${seen['need']:.2f} needed, ${seen['free'] + seen['own']:.2f} free"))


async def _together(ps: Pass, desk: OptDesk, c: dict, todo: list[dict], send_leg, waiting: dict, rep: dict, now: float,
                    allow_open: bool) -> None:
    """The orders of one pass of one copy, side by side: first the legs that buy, then those that sell. A trade that is
    not in yet goes in whole, or what went in comes out again."""
    cid, pair = c["_id"], c.get("pair")

    def diff(x: dict) -> int:
        return int(x["want"]) - int(x["held"])

    async def volley(legs: list[dict]) -> None:
        for n in range(PAIR_ROUNDS):                     # a refused leg waits RETRY_S: send_leg says so, once
            left = [x for x in legs if diff(x) and (not n or _NEXT_TRY.get(f"{cid}|{x['i']}", 0) <= now)]
            sent = rep["orders"]
            if len(left) > 1 and len({x["sym"] for x in left}) == len(left):
                await ps.held(0)                         # the account read once, before the orders go out side by side
                for x, e in zip(left, await asyncio.gather(*(send_leg(x) for x in left), return_exceptions=True)):
                    if isinstance(e, BaseException):     # one leg's fault never loses what the others filled; its own
                        logger.error("[delta options %s] %s leg %s", desk.key, cid, x["i"], exc_info=e)
                        x["note"] = waiting[cid] = f"its order failed here: {e}"[:240]
                        _NEXT_TRY[f"{cid}|{x['i']}"] = now + RETRY_S     # order may have got through: not sent twice
                        rep["errors"] += 1
            else:
                for x in left:
                    await send_leg(x)
            if rep["orders"] == sent:                    # nothing (more) to send, or nothing could be: see the note
                return

    new = [x for x in todo if pair and not pair["whole"] and int(x["want"])]             # a trade that is not in yet
    rest = [x for x in todo if not any(x is y for y in new)]
    if new:
        why = pair["why"] if _NEXT_TRY.get(f"{cid}|pair", 0) > now else await _pair_ready(ps, desk, new, allow_open)
        if why:
            for x in new:
                x["note"] = why
            waiting[cid] = why
            new = []
    await volley([x for x in rest + new if diff(x) > 0])
    in_ = not any(diff(x) > 0 for x in new)              # a leg to buy is not in: nothing is sold against it
    await volley([x for x in rest + (new if in_ else []) if diff(x) < 0])
    if new and not any(diff(x) for x in new):
        pair["whole"] = True
    elif new:
        bad = next(x for x in new if diff(x))
        pair.update(tries=pair["tries"] + 1, undo=True)
        pair["why"] = (f"not in whole ({bad['sym']}: {bad.get('note') or 'not sent'}): what was in is closed again; "
                       + ("tried again shortly" if pair["tries"] < PAIR_TRIES else "it stays out"))[:300]
        _NEXT_TRY[f"{cid}|pair"] = now + RETRY_S
        for x in new:
            x["want"] = 0
            _NEXT_TRY.pop(f"{cid}|{x['i']}", None)
        await volley([x for x in new if diff(x) > 0])
        await volley([x for x in new if diff(x) < 0])
        waiting[cid] = pair["why"]
        logger.warning("[delta options %s] %s %s", desk.key, cid, pair["why"])
    if pair and not pair["whole"] and pair["tries"]:
        pair["undo"] = any(int(x["held"]) for x in c["legs"])
        waiting.setdefault(cid, pair["why"])


# ── look_s: the paper rows looked at between two passes ──────────────────────────────────────────────────────────────

async def _news(db) -> bool:
    """Has the paper desk written a position, a leg or an exit, for a desk with look_s, that no look has seen? A row
    that is missing for a moment (the ledger writes the open ones anew every cycle) is no news."""
    if not _LOOK:
        return False
    ids = [c["paper_id"] async for c in getattr(db, TRADES).find({"status": "open", "desk": {"$in": sorted(_LOOK)}},
                                                                 {"paper_id": 1})]
    books = sorted(set().union(*(b for _, b in _LOOK.values())))
    ors = ([{"book": {"$in": books}, "open": True, "qty": {"$gt": 0}}] if books else []) + (
        [{"_id": {"$in": ids}}] if ids else [])
    new, now = False, _now()
    if ors:
        async for t in db.premium_trades.find({"$or": ors}, {"open": 1, "legs.entry_t": 1, "legs.exit_t": 1}):
            legs = [x for x in t.get("legs") or [] if isinstance(x, dict)]
            k = (str(t["_id"]), bool(t.get("open")), tuple((x.get("entry_t"), x.get("exit_t")) for x in legs))
            new = new or k not in _SEEN
            _SEEN[k] = now
    for k in [k for k, at in _SEEN.items() if now - at > 3600]:
        del _SEEN[k]
    return new


async def _rest() -> None:
    """Until the next pass: TICK_S. With look_s, less as soon as the paper desk has written something new."""
    look = min((s for s, _ in _LOOK.values()), default=0.0)
    if look <= 0:
        await asyncio.sleep(TICK_S)
        return
    left = float(TICK_S)
    while left > 0:
        await asyncio.sleep(min(look, left))
        left -= look
        try:
            db = _db()
            if db is not None and await _news(db):
                return
        except Exception:  # noqa: BLE001 - then the pass comes after TICK_S, as without the looks
            logger.warning("[delta options] a look at the paper rows failed", exc_info=True)
            await asyncio.sleep(max(0.0, left))
            return


async def _desk_pass(db, ps: Pass, desk: OptDesk, gate_on: bool) -> dict:
    _LOOK.pop(desk.key, None)                       # a state that cannot be read: no looks
    st = await _state(db, desk.key)
    sets = _settings(st)
    picks = _picks(desk, st)
    cfg = {_key(p): _cfg(st, _key(p)) for p in picks}
    live = st.get("mode") == "live"
    copies = [c async for c in getattr(db, TRADES).find({"desk": desk.key, "status": "open"})]
    if not live and not copies:
        _WAITING[desk.key] = {}
        return {"idle": True}
    paper_age = await _paper_age(db, picks)
    on_keys = {k for k, v in cfg.items() if v["on"]} if live and gate_on else set()
    if sets["look_s"]:
        _LOOK[desk.key] = (sets["look_s"], on_keys)
    docs = await _paper_docs(db, picks, on_keys, [c["paper_id"] for c in copies])
    waiting: dict = {}
    rep = {"orders": 0, "errors": 0, "copied": 0, "closed": 0}
    for c in copies:
        try:
            pc = cfg.get(str(c.get("key") or ""))
            r = await _manage(db, ps, desk, c, docs.get(c["paper_id"]), paper_age, waiting,
                              allow_open=bool(live and gate_on and pc and pc["on"]), together=sets["legs_together"])
        except DeltaError as exc:
            r = {"orders": 0, "errors": 1}
            waiting[c["_id"]] = f"Delta: {exc}"[:240]
        rep["orders"] += r["orders"]
        rep["errors"] += r["errors"]
        if c.get("status") == "closed":
            rep["closed"] += 1
    if on_keys:
        if paper_age >= PAPER_STALE_S:
            waiting["paper"] = f"the paper desk's option books have been silent {int(paper_age // 60)} minutes: no new copy"
        elif not DR.configured():
            waiting["keys"] = "Delta's API keys are not set on this server"
        else:
            byk = {_key(p): p for p in picks}
            new = [d for i, d in docs.items() if d.get("open") and f"{d.get('acct')}|{d.get('mkt')}" in on_keys
                   and not any(c["paper_id"] == i for c in copies)]
            if new:
                done = {x["paper_id"] async for x in getattr(db, TRADES).find(
                    {"_id": {"$in": [f"{desk.key}|{d['_id']}" for d in new]}}, {"paper_id": 1})}
                for d in sorted(new, key=lambda d: _num(d.get("entry_t"))):
                    if str(d["_id"]) in done:
                        continue                    # copied once already: never again
                    k = f"{d.get('acct')}|{d.get('mkt')}"
                    c = _new_copy(desk, byk[k], d, cfg[k]["lots"])
                    if not any(int(x.get("side") or 0) for x in _paper_legs(d) if x.get("exit_t") is None):
                        continue
                    try:
                        r = await _manage(db, ps, desk, c, d, paper_age, waiting, together=sets["legs_together"])
                    except DeltaError as exc:
                        r = {"orders": 0, "errors": 1}
                        waiting[c["_id"]] = f"Delta: {exc}"[:240]
                        await getattr(db, TRADES).replace_one({"_id": c["_id"]}, c, upsert=True)
                    rep["copied"] += 1
                    rep["orders"] += r["orders"]
                    rep["errors"] += r["errors"]
    _WAITING[desk.key] = waiting
    upd = {"last_cycle_at": _now(), "paper_age_s": None if math.isinf(paper_age) else round(paper_age, 1)}
    if rep["errors"]:
        upd.update(errors_in_row=int(st.get("errors_in_row") or 0) + 1, last_error_at=_now(),
                   last_error=next((v for v in waiting.values() if "refused" in str(v) or "Delta" in str(v)), None))
    elif rep["orders"]:
        upd["errors_in_row"] = 0
    await _set_state(db, desk.key, **upd)
    return rep


async def open_count() -> int:
    """Option positions still open on either desk: Main Control's probe (with premium_live's) for its Delta Exchange Live
    Trading switch, STOPPING while any is open. Raises when the database cannot answer (read as "may hold something")."""
    db = _db()
    coll = getattr(db, TRADES, None) if db is not None else None
    if coll is None:        # not configured, or a test's stand-in database without this desk's collection
        return 0
    return int(await coll.count_documents({"status": "open"}))


async def _gate_on() -> bool:
    try:
        from app.services import desk_switches
        return bool(await desk_switches.is_on(MODULE))
    except Exception:  # noqa: BLE001 - a switch that cannot be read counts as ON (as premium_live's gate fails open)
        return True


async def cycle() -> dict:
    """One pass of both desks (each under its lock: a page change never lands inside a pass)."""
    db = _db()
    if db is None:
        return {}
    gate_on = await _gate_on()
    ps = Pass(await _expected(db))
    out = {}
    for key, desk in DESKS.items():
        async with _LOCKS[key]:
            try:
                out[key] = await _desk_pass(db, ps, desk, gate_on)
            except Exception as exc:  # noqa: BLE001 - one desk's fault never stops the other
                logger.exception("[delta options %s] pass failed", key)
                out[key] = {"error": str(exc)[:200]}
                await _set_state(db, key, last_error=f"the pass failed: {exc}"[:240], last_error_at=_now())
    if ps.positions is not None:                     # the pass's own account read (kept in step with its fills)
        for d in DESKS.values():
            _CACHE[f"pos:{d.und}"] = (_now(), _opt_rows(ps.positions, d.und))
    _LAST["cycle_at"] = _now()
    return out


async def loop() -> None:
    """Every TICK_S seconds (look_s: sooner after news), around the clock (started by the premium routes' startup
    hook)."""
    await asyncio.sleep(75)
    while True:
        try:
            r = await cycle()
            for k, v in r.items():
                if v.get("orders") or v.get("copied") or v.get("error"):
                    logger.warning("[delta options %s] %s", k, v)
        except Exception:  # noqa: BLE001 - the loop outlives any bad pass
            logger.warning("[delta options] cycle failed", exc_info=True)
        await _rest()


# ── the owner's controls ─────────────────────────────────────────────────────────────────────────────────────────────

def _pin_required() -> bool:
    try:
        from app.services import premium_live as PL
        return bool(PL.REQUIRE_PIN)
    except Exception:  # noqa: BLE001
        return False


def _pin_why(pin) -> str | None:
    if not _pin_required():
        return None
    from app.services import premium_live as PL
    ok = PL._pin_ok(pin)
    if ok is None:
        return "no PIN is set on the server"
    return None if ok else "wrong PIN"


def _words_ok(confirm) -> bool:
    return str(confirm or "").strip().upper() == CONFIRM


def _log(st: dict, entry: dict) -> list:
    return [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):] + [entry]


async def set_mode(desk: str, mode: str, confirm=None, pin=None) -> dict:
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    if mode not in ("off", "live"):
        return {"ok": False, "why": "mode is off or live"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    if mode == "live":
        if not _words_ok(confirm):
            return {"ok": False, "why": f"going live needs the words {CONFIRM}"}
        why = _pin_why(pin)
        if why:
            return {"ok": False, "why": why}
        if not DR.configured():
            return {"ok": False, "why": "Delta's API keys are not set on this server"}
    async with _LOCKS[desk]:
        st = await _state(db, desk)
        if st.get("mode") != mode:
            await _set_state(db, desk, mode=mode, since=_now(), errors_in_row=0)
            logger.warning("[delta options %s] mode %s -> %s (the owner)", desk, st.get("mode"), mode)
    return {"ok": True, "desk": desk, "mode": mode}


async def set_setting(desk: str, name: str, value, confirm=None, pin=None) -> dict:
    """legs_together off | shadow | on, or look_s 0 (OFF) | seconds, of one desk, from its next pass on. A step up (to
    shadow, to on, to looks or to more of them) needs the words, and the PIN when one is required; a step down never."""
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    v = str(value).strip().lower()
    off = v in ("off", "false") or _num(v, 1.0) == 0
    if name == "legs_together":
        new = "off" if off else v
        if new not in LEGS_TOGETHER:
            return {"ok": False, "why": "legs_together is off, shadow or on"}
    elif name == "look_s":
        new = 0.0 if off else _num(v, -1.0)
        if new and not LOOK_MIN_S <= new < TICK_S:
            return {"ok": False, "why": f"look_s is 0 (OFF) or from {LOOK_MIN_S:g} to under {TICK_S} seconds"}
    else:
        return {"ok": False, "why": "the settings are legs_together and look_s"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    async with _LOCKS[desk]:
        st = await _state(db, desk)
        sets = _settings(st)
        cur = sets[name]
        if name == "legs_together":
            up = LEGS_TOGETHER.index(new) > LEGS_TOGETHER.index(cur)
        else:
            up = new > 0 and (cur == 0 or new < cur)
        if up:
            if not _words_ok(confirm):
                return {"ok": False, "why": f"switching {name} on needs the words {CONFIRM}"}
            why = _pin_why(pin)
            if why:
                return {"ok": False, "why": why}
        if st.get(name, cur) != new:
            log = [x for x in (st.get("settings_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):]
            log.append({"name": name, "at": _now(), "from": cur, "to": new})
            await _set_state(db, desk, **{name: new, "settings_log": log})
            logger.warning("[delta options %s] %s %s -> %s (the owner)", desk, name, cur, new)
    return {"ok": True, "desk": desk, "settings": {**sets, name: new}}


async def set_pick(desk: str, key, lots=None, on=None, confirm=None, pin=None) -> dict:
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    k = str(key or "")[:PAGE_KEY_MAX]
    n = None
    if lots is not None and str(lots).strip() != "":
        x = _num(lots, float("nan"))
        if not (math.isfinite(x) and x == int(x) and 1 <= x <= LOTS_MAX):
            return {"ok": False, "why": f"lots must be a whole number from 1 to {LOTS_MAX}"}
        n = int(x)
    async with _LOCKS[desk]:
        st = await _state(db, desk)
        if k not in {_key(p) for p in _picks(DESKS[desk], st)}:
            return {"ok": False, "why": f"{k} is not on the {DESKS[desk].title}"}
        cur = _cfg(st, k)
        new = {"lots": cur["lots"] if n is None else n, "on": cur["on"] if on is None else bool(on)}
        raises = new["lots"] > cur["lots"] or (new["on"] and not cur["on"])
        if raises:
            if not _words_ok(confirm):
                return {"ok": False, "why": f"raising the lots or switching a strategy ON needs the words {CONFIRM}"}
            why = _pin_why(pin)
            if why:
                return {"ok": False, "why": why}
        if new != {"lots": cur["lots"], "on": cur["on"]}:
            entry = {"key": k, "at": _now(), "from": {"contracts": cur["lots"], "on": cur["on"]},
                     "to": {"contracts": new["lots"], "on": new["on"]}}
            await _set_state(db, desk, **{f"pick_cfg.{k}": {**new, "at": _now()}, "pick_log": _log(st, entry)})
    return {"ok": True, "desk": desk, "key": k, "contracts": new["lots"], "lots": new["lots"], "on": new["on"]}


async def add_pick(desk: str, key, contracts=None, confirm=None, pin=None, name=None) -> dict:
    """A Delta-options paper book of the desk's market added from the Premium Strategies page: ON at its lots."""
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    k = str(key or "")[:PAGE_KEY_MAX]
    acct, _, mkt = k.partition("|")
    d = DESKS[desk]
    if mkt != d.mkt or not acct:
        return {"ok": False, "why": f"the {d.title} takes {d.mkt} paper books only"}
    n = LOTS_DEFAULT
    if contracts is not None and str(contracts).strip() != "":
        x = _num(contracts, float("nan"))
        if not (math.isfinite(x) and x == int(x) and 1 <= x <= LOTS_MAX):
            return {"ok": False, "why": f"lots must be a whole number from 1 to {LOTS_MAX}"}
        n = int(x)
    if not _words_ok(confirm):
        return {"ok": False, "why": f"adding a strategy to a real-money desk needs the words {CONFIRM}"}
    why = _pin_why(pin)
    if why:
        return {"ok": False, "why": why}
    acc = await db.premium_accounts.find_one({"_id": acct}, {"name": 1})
    if acc is None:
        return {"ok": False, "why": f"no Premium paper account {acct!r} on this server"}
    async with _LOCKS[desk]:
        st = await _state(db, desk)
        if k in {_key(p) for p in _picks(d, st)}:
            return {"ok": False, "already": True, "why": f"{k} is already on the {d.title}"}
        rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict)]
        if len(rows) >= PAGE_ADDED_MAX:
            return {"ok": False, "why": f"the {d.title} already holds {PAGE_ADDED_MAX} strategies added from the page"}
        at = _iso_now()
        nm = str(acc.get("name") or "").strip() or str(name or "").strip()[:240] or acct
        rows.append(asdict(OptPick(acct, mkt, nm, at, at)))
        entry = {"key": k, "at": _now(), "from": {"contracts": n, "on": False}, "to": {"contracts": n, "on": True},
                 "via": "added from the Premium Strategies page"}
        await _set_state(db, desk, **{"added_picks": rows, f"pick_cfg.{k}": {"lots": n, "on": True, "at": _now()},
                                      "pick_log": _log(st, entry)})
    logger.warning("[delta options %s] %s added from the Premium Strategies page at %d lots", desk, k, n)
    return {"ok": True, "desk": desk, "key": k, "contracts": n, "lots": n, "on": True, "added_at": at}


async def remove_pick(desk: str, key) -> dict:
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    k = str(key or "")[:PAGE_KEY_MAX]
    async with _LOCKS[desk]:
        st = await _state(db, desk)
        rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict)]
        mine = [x for x in rows if f"{x.get('acct')}|{x.get('mkt')}" == k]
        if not mine:
            return {"ok": False, "why": f"{k} was not added from the page: switch it OFF instead"}
        if await getattr(db, TRADES).find_one({"desk": desk, "key": k, "status": "open"}):
            return {"ok": False, "open": True, "why": f"a copy of {k} is open on the {DESKS[desk].title}: switch it OFF, "
                                                      "and remove it once that copy has closed"}
        await _set_state(db, desk, added_picks=[x for x in rows if x not in mine])
    return {"ok": True, "desk": desk, "key": k}


async def close_copy(desk: str, copy_id: str, confirm=None) -> dict:
    """Close one copy now on the owner's ask: every leg back to zero at the market (its paper trade carries on)."""
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    if not _words_ok(confirm):
        return {"ok": False, "why": f"closing a real position needs the words {CONFIRM}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    async with _LOCKS[desk]:
        c = await getattr(db, TRADES).find_one({"_id": str(copy_id), "desk": desk})
        if c is None or c.get("status") != "open":
            return {"ok": False, "why": "no such open position on this desk"}
        c["manual"] = True
        c["close_reason"] = "closed on the owner's ask"
        ps = Pass(await _expected(db))
        st = await _state(db, desk)
        doc = await db.premium_trades.find_one({"_id": c["paper_id"]})
        waiting: dict = {}
        await _manage(db, ps, DESKS[desk], c, doc, await _paper_age(db, _picks(DESKS[desk], st)), waiting,
                      allow_open=False, together=_settings(st)["legs_together"])
    return {"ok": True, "desk": desk, "id": copy_id, "status": c.get("status"),
            "waiting": waiting.get(c["_id"]), "pnl_usd": c.get("pnl_usd")}


# ── the page ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def _copy_view(c: dict) -> dict:
    d = DESKS.get(str(c.get("desk") or ""))
    cv = CV.get(d.und if d else "BTC", 0.001)
    legs = []
    for x in c.get("legs") or []:
        n = sum(1 for f in x.get("fills") or [] if not f.get("settle"))
        buys = [f for f in x.get("fills") or [] if f.get("qty", 0) > 0 and not f.get("settle")]
        sells = [f for f in x.get("fills") or [] if f.get("qty", 0) < 0 and not f.get("settle")]
        avg = (lambda fs: round(sum(abs(f["qty"]) * f["price"] for f in fs) / sum(abs(f["qty"]) for f in fs), 6)
               if fs else None)
        legs.append({"i": x["i"], "sym": x["sym"], "side": x["side"], "ratio": x["ratio"], "want": x["want"],
                     "held": x["held"], "avg_buy": avg(buys), "avg_sell": avg(sells), "orders": n,
                     "mark": x.get("mark"), "settled": x.get("settled"), "settle_px": x.get("settle_px"),
                     "settle_src": x.get("settle_src"), "fees": round(float(x.get("fees") or 0.0), 6),
                     "note": x.get("note"), "settle_t": x.get("settle_t"), "pnl_usd": round(_leg_pnl(x, cv), 6)})
    return {"id": c["_id"], "paper_id": c.get("paper_id"), "key": c.get("key"), "acct": c.get("acct"),
            "name": c.get("name"), "lots": c.get("lots"), "status": c.get("status"), "created_at": c.get("created_at"),
            "opened_at": c.get("opened_at"), "closed_at": c.get("closed_at"), "close_reason": c.get("close_reason"),
            "pnl_usd": c.get("pnl_usd"), "unrealised_usd": c.get("unrealised_usd"), "fees_usd": c.get("fees_usd"),
            "capital_usd": c.get("capital_usd"), "filled": c.get("filled"), "paper": c.get("paper"),
            "entry_late_s": c.get("entry_late_s"), "last_error": c.get("last_error"), "legs": legs,
            **{k: c[k] for k in ("pair", "pair_shadow") if c.get(k)}}


def _results(rows: list[dict]) -> dict:
    """Real-money results of copies (only those with a fill): closed ones' P&L, open ones' P&L now."""
    closed = [c for c in rows if c.get("status") == "closed" and c.get("filled")]
    opens = [c for c in rows if c.get("status") == "open" and c.get("filled")]
    pnl = [float(c.get("pnl_usd") or 0.0) for c in closed]
    wins = sum(1 for p in pnl if p > 0)
    won, lost = sum(p for p in pnl if p > 0), -sum(p for p in pnl if p < 0)
    by: dict[str, dict] = {}
    for c in closed:
        d = _day(float(c.get("closed_at") or c.get("updated_at") or _now()))
        x = by.setdefault(d, {"date": d, "pnl": 0.0, "trades": 0, "wins": 0})
        x["pnl"] += float(c.get("pnl_usd") or 0.0)
        x["trades"] += 1
        x["wins"] += 1 if float(c.get("pnl_usd") or 0.0) > 0 else 0
    cap = max([float(c.get("capital_usd") or 0.0) for c in closed + opens] or [0.0])
    net = sum(pnl)
    open_usd = sum(float(c.get("unrealised_usd") or 0.0) for c in opens)
    first = min([float(c.get("opened_at") or c.get("created_at") or 0) for c in closed + opens] or [0]) or None
    return {"trades": len(closed), "wins": wins, "open": len(opens), "win_pct": round(100 * wins / len(closed), 1)
            if closed else None, "net_usd": round(net, 6), "fees_usd": round(sum(float(c.get("fees_usd") or 0.0)
            for c in closed + opens), 6), "won_usd": round(won, 6), "lost_usd": round(lost, 6),
            "pf": round(won / lost, 3) if lost > 0 else None, "open_usd": round(open_usd, 6),
            "returns_usd": round(net + open_usd, 6), "capital_usd": round(cap, 6),
            "return_pct": round(100 * (net + open_usd) / cap, 3) if cap > 0 else None, "days": len(by),
            "green_days": sum(1 for x in by.values() if x["pnl"] > 0),
            "by_day": [dict(x, pnl=round(x["pnl"], 6)) for x in sorted(by.values(), key=lambda x: x["date"])],
            "first_at": first}


async def _paper_record(db, key: str) -> dict:
    """The book's paper record per lot (one unit): closed sized trades, wins, net dollars, its days, its open position."""
    acct, _, mkt = key.partition("|")
    rows = [t async for t in db.premium_trades.find({"acct": acct, "mkt": mkt, "qty": {"$gt": 0}},
                                                    {"open": 1, "net_usd_unit": 1, "exit_t": 1, "entry_t": 1,
                                                     "legs": 1, "margin_unit": 1, "reason": 1, "sym": 1, "entry": 1})]
    closed = [t for t in rows if not t.get("open")]
    by: dict[str, dict] = {}
    for t in closed:
        d = _day(_num(t.get("exit_t"), _num(t.get("entry_t"))))
        x = by.setdefault(d, {"date": d, "pnl": 0.0, "trades": 0, "wins": 0})
        x["pnl"] += _num(t.get("net_usd_unit"))
        x["trades"] += 1
        x["wins"] += 1 if _num(t.get("net_usd_unit")) > 0 else 0
    opens = [{"id": str(t["_id"]), "entry_t": t.get("entry_t"), "sym": t.get("sym"), "credit": t.get("entry"),
              "net_usd_unit": t.get("net_usd_unit"),
              "legs": [{"sym": x.get("sym"), "side": x.get("side"), "ratio": x.get("ratio"), "entry": x.get("entry"),
                        "exit": x.get("exit")} for x in _paper_legs(t)]} for t in rows if t.get("open")]
    last = max(rows, key=lambda t: _num(t.get("entry_t")), default=None)
    return {"trades": len(closed), "wins": sum(1 for t in closed if _num(t.get("net_usd_unit")) > 0),
            "net_usd": round(sum(_num(t.get("net_usd_unit")) for t in closed), 6),
            "days": [dict(x, pnl=round(x["pnl"], 6)) for x in sorted(by.values(), key=lambda x: x["date"])],
            "open": opens, "last_t": last.get("entry_t") if last else None,
            "legs_last": [{"sym": x.get("sym"), "side": x.get("side"), "ratio": x.get("ratio"), "entry": x.get("entry")}
                          for x in _paper_legs(last)] if last else []}


def _lot_capital(legs: list[dict], spot: float | None, cv: float) -> float | None:
    """One lot's margin at the desk's leverage, estimated from a paper position's legs (the latest)."""
    if not legs or not spot:
        return None
    tot = 0.0
    for x in legs:
        px = _num(x.get("entry"))
        r = int(x.get("ratio") or 1)
        tot += r * cv * (px if int(x.get("side") or 0) > 0 else px + spot / LEVERAGE)
    return round(tot, 6)


async def _wallet() -> dict | None:
    hit = _CACHE.get("wallet")
    if hit and _now() - hit[0] < WALLET_TTL_S:
        return hit[1]  # type: ignore[return-value]
    if not DR.configured():
        return None
    try:
        w = await _client().wallet()
    except DeltaError as exc:
        w = {"error": str(exc)[:200]}
    _CACHE["wallet"] = (_now(), w)
    return w


def _opt_rows(pos: dict, und: str) -> list[dict]:
    return [{"symbol": v.get("symbol"), "size": v.get("size"), "entry": v.get("entry"), "mark": v.get("mark"),
             "unrealised": v.get("unrealised"), "margin": v.get("margin")}
            for v in pos.values() if int(v.get("size") or 0) and (parse(str(v.get("symbol") or "")) or ("", "", 0, 0))[1] == und]


async def _account_options(und: str) -> list[dict] | None:
    """What the account holds in this desk's options (read at most every minute)."""
    hit = _CACHE.get(f"pos:{und}")
    if hit and _now() - hit[0] < WALLET_TTL_S:
        return hit[1]  # type: ignore[return-value]
    if not DR.configured():
        return None
    try:
        out = _opt_rows(await _client().positions(), und)
    except DeltaError:
        out = None
    _CACHE[f"pos:{und}"] = (_now(), out)
    return out


async def status(desk: str) -> dict:
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    d = DESKS[desk]
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    st = await _state(db, desk)
    picks = _picks(d, st)
    rows = [c async for c in getattr(db, TRADES).find({"desk": desk})]
    rows.sort(key=lambda c: float(c.get("closed_at") or c.get("created_at") or 0), reverse=True)
    spot = await _spot(d.und)
    cv = CV.get(d.und, 0.001)
    names = {}
    async for a in db.premium_accounts.find({"_id": {"$in": [p.acct for p in picks]}}, {"name": 1}):
        names[a["_id"]] = a.get("name")
    out_picks = []
    for p in picks:
        k = _key(p)
        mine = [c for c in rows if c.get("key") == k]
        paper = await _paper_record(db, k)
        out_picks.append({"key": k, "acct": p.acct, "mkt": p.mkt, "name": names.get(p.acct) or p.name,
                          "picked_at": p.picked_at, "added_at": p.added_at, "cfg": _cfg(st, k), "paper": paper,
                          "lot_capital_usd": _lot_capital(paper["legs_last"], spot, cv), "results": _results(mine),
                          "open_copies": sum(1 for c in mine if c.get("status") == "open")})
    wallet = await _wallet()
    acct = await _account_options(d.und)
    expected: dict[str, int] = {}
    for c in rows:
        if c.get("status") == "open":
            for x in c.get("legs") or []:
                if int(x.get("held") or 0) and not x.get("settled"):
                    expected[x["sym"]] = expected.get(x["sym"], 0) + int(x["held"])
    mismatch = []
    if acct is not None:
        have = {str(a["symbol"]): int(a.get("size") or 0) for a in acct if a.get("symbol")}
        for sym in sorted(set(have) | set(expected)):
            if have.get(sym, 0) != expected.get(sym, 0):
                mismatch.append({"symbol": sym, "account": have.get(sym, 0), "copies": expected.get(sym, 0)})
    return {"ok": True, "desk": desk, "title": d.title, "und": d.und, "mkt": d.mkt, "mode": st.get("mode", "off"),
            "since": st.get("since"), "main_control_on": await _gate_on(), "keys": DR.configured(),
            "last_cycle_at": st.get("last_cycle_at"), "paper_age_s": st.get("paper_age_s"),
            "last_error": st.get("last_error"), "last_error_at": st.get("last_error_at"),
            "errors_in_row": st.get("errors_in_row") or 0, "settings": _settings(st),
            "limits": {"leverage": LEVERAGE, "lots_default": LOTS_DEFAULT, "lots_max": LOTS_MAX, "tick_s": TICK_S,
                       "slip_frac": SLIP_FRAC, "no_open_s": NO_OPEN_S, "paper_stale_s": PAPER_STALE_S,
                       "paper_dead_s": PAPER_DEAD_S, "cv": cv},
            "confirm": CONFIRM, "pin_required": _pin_required(), "spot": spot, "wallet": wallet, "account": acct,
            "mismatch": mismatch, "picked_at": PICKED_AT, "picks": out_picks,
            "open": [_copy_view(c) for c in rows if c.get("status") == "open"],
            "recent": [_copy_view(c) for c in rows if c.get("status") == "closed" and c.get("filled")][:RECENT_N],
            "waiting": dict(_WAITING.get(desk) or {}), "results": _results(rows),
            "pick_log": (st.get("pick_log") or [])[-50:], "now": _now()}


async def trades(desk: str, key) -> dict:
    """Every real trade of one strategy on the desk (copies with a fill), newest first: its View all details. Read only."""
    if desk not in DESKS:
        return {"ok": False, "why": f"no options desk {desk!r}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    k = str(key or "")[:PAGE_KEY_MAX]
    rows = [c async for c in getattr(db, TRADES).find({"desk": desk, "key": k}) if c.get("filled")]
    rows.sort(key=lambda c: float(c.get("closed_at") or c.get("created_at") or 0), reverse=True)
    return {"ok": True, "desk": desk, "key": k, "trades": [_copy_view(c) for c in rows]}


async def page_picks() -> dict:
    """What the two options desks list, for the Premium Strategies rows' desk checkboxes (DeltaAddPick)."""
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    desks = {}
    for k, d in DESKS.items():
        st = await _state(db, k)
        desks[k] = {"title": d.title, "account": "", "mode": st.get("mode", "off"), "switched_off": None,
                    "products": [d.mkt],
                    "picks": {_key(p): {"contracts": _cfg(st, _key(p))["lots"], "on": _cfg(st, _key(p))["on"],
                                        "added_at": p.added_at, "src": "premium"} for p in _picks(d, st)}}
    return {"ok": True, "desks": desks, "markets": {m: m for m in MARKETS},
            "lots_max": {m: LOTS_MAX for m in MARKETS}, "lots_default": LOTS_DEFAULT,
            "pin_required": _pin_required(), "confirm": CONFIRM}
