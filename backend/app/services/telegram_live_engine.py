"""Telegram Live Trading Indian Option - REAL MONEY: the option-buying calls of Telegram channels, bought and sold on Angel One.

Built 1 Jan 2027 at the owner's request ("add this telegram channels to live trading with the real money ... the trading
signals will come from this channels, then give lot configuration at each channel level ... tp, sl, entry all the things
will come from the channels"). Four public channels, each with its own On/Off switch and lots. All start OFF.

WHERE THE CALLS COME FROM. Each channel's public web page (t.me/s/<name>), read every few seconds in market hours.
telegram_live_reader turns a post into a call: contract, entry, targets, stop loss. It is strict: a post that is not
clear is shown on the page with the reason and never traded. Nothing of a call is invented here but one thing, on the
owner's word of 1 Jan 2027: a call without a stop loss gets one, DESK_STOP (30%) under the price it was really bought at.
When the channel edits a post, its new text counts: a waiting call follows it, an order that is
not filled yet is cancelled when another contract is meant now, and what is already bought stays, with a warning. A newer
post for the same contract takes the place of one that still waits; is the newer one deleted, or corrected to another
contract, the older one waits again. Nothing is bought while a post is missing on the page or shows other words than the
call was made of (three looks, LOOKS, and that is the channel's word), nor after a restart before the channel was read.
An answer ("SL-440", "book full profits") to a post that was only a repeat counts for the call that runs.

ONE CALL = ONE DOCUMENT in telegram_live_calls, "<channel>:<post id>", with a status:
  off      the channel was switched off (or the call is older than the switch-on): never traded, also not later
  refused  not clear, no such contract, a price that does not fit (a correction of the post within 30 minutes brings it
           back), a repeat of a call that is still running, or refused by Angel
  waiting  watched until its entry price comes (the same day, until ENTRY_CUTOFF_HHMM)
  ordered  an order was sent for it. This is written BEFORE the order, in one step that only one caller can win, so a
           call is never ordered twice: not by a second look, not by a restart
  missed   its price never came, or target 1 came first

ENTRY. L = the call's price. "above L": bought when the price is at L or higher; below it, it waits for the breakout.
"at L": bought at once in the first two minutes after the post (FIRST_LOOK_S; of a post from before 9:15 AM: after 9:15
AM), later only at L or cheaper. Never more than 5% above L and never more than half of the way from L to target 1
(MAX_ABOVE, entry_cap): the order's own limit stays under it. Only a book with a buyer and a seller gives a price.

EXIT. The lots are spread over the first targets (1 lot: target 1; 2 lots: targets 1 and 2; 5 lots, 3 targets: 2, 2, 1).
The stop loss of the call, or a newer one the channel posts as an answer to it, sells what is left; until there is one,
this desk's own at 30% under the buying price (the channel's takes its place, also when it is lower). So do the channel's
own "book profit / exit" message (when that switch is on), the owner's Close, and 3:12 PM (SQUARE_OFF_HHMM). All
positions are INTRADAY: Angel itself closes what is left at 3:20 PM.

ORDERS AND SAFETY are those of option_live_engine: LIMIT orders a little through the market; a position and its order's
tag are written before the order goes out, so an order whose reply was lost is found in Angel's order book and never sent
twice. Angel's own position book is read before every exit: what Angel no longer holds, all or a part, is booked at
Angel's fills without an order; what does not add up gets no automatic exit and a warning. A book that cannot be read
holds a sale back for 6 seconds (BLIND_S), and longer only when its last look showed too little. That book runs 1 to 3
seconds late: a sale by hand in the Angel app in the same seconds as this desk's own can still sell more than the account
holds. No question to Angel is waited for longer than 10 seconds (ASK_S). The Option Live desk may hold the same contract:
its quantity is counted in. No caps and no automatic switch-off (the owner's standing rules).

Collections: telegram_live_calls, telegram_live_positions, telegram_live_settings, telegram_live_events, telegram_live_state.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx

from app.core.db import db
from app.services import telegram_live_contracts as contracts
from app.services import telegram_live_reader as reader
from app.services.angel_client import AngelAPIError, angel_client

logger = logging.getLogger("telegram_live")

IST = timezone(timedelta(hours=5, minutes=30))
DESK = "telegram_live"                            # the Main Control key

positions_coll = db["telegram_live_positions"]
calls_coll = db["telegram_live_calls"]
settings_coll = db["telegram_live_settings"]
events_coll = db["telegram_live_events"]
state_coll = db["telegram_live_state"]
other_coll = db["option_live_positions"]          # the Option Live desk, read only: it may hold the same contract


class TelegramLiveError(RuntimeError):
    """A request this desk refuses, with a reason the page can show."""


@dataclass(frozen=True)
class Channel:
    key: str                                      # its public name: t.me/<key>
    title: str
    about: str
    stop_note: str | None = None


CHANNELS: tuple[Channel, ...] = (
    Channel("MARKET_STOCK_OPTION", "Stock Market Learning",
            "About one call a day: mostly SENSEX, some NIFTY and Bank Nifty options",
            "Most of its calls have no stop loss: those are sold 30% below the buying price."),
    Channel("SMOC_Trading", "SHARE MARKET OPTION CALLS",
            "Two or three calls a week: NIFTY, SENSEX and Bank Nifty options",
            "It keeps the stop loss for its paying members: its calls are sold 30% below the buying price."),
    Channel("Buls7", "STOCK EXPERT",
            "About one call a day, at 9:15 to 9:45 AM: options on single shares, with a stop loss"),
    Channel("OfficialHDFCSKY", "HDFC SKY",
            "About seven calls a day: NIFTY, SENSEX, Bank Nifty and share options, with a stop loss"),
)
BY_KEY: dict[str, Channel] = {c.key: c for c in CHANNELS}

# ── settings ───────────────────────────────────────────────────────────────────────────────────────────────────────

TICK_S = float(os.getenv("TELEGRAM_LIVE_TICK_S", "3"))        # while a call waits or a position is open
IDLE_S = 15.0                                     # else: a look at the books only
READ_ON_S = float(os.getenv("TELEGRAM_LIVE_READ_S", "4"))     # a channel that is on
READ_OFF_S = 30.0
READ_AGAIN_S = (1.0, 4.0, 8.0, 15.0)              # after the 1st, 2nd, 3rd and every further failed look in a row
FETCH_S = 6.0                                     # a page normally takes 0.3 s
START_DELAY_S = 45.0
SESSION = ("09:15", "15:45")                      # IST, options trade until 15:45 since 7 Dec 2026. No order after EXIT_LAST_HHMM
READ_HOURS = ("08:45", "15:30")
LIST_HOURS = ("08:05", "15:30")                   # Angel's contract list of the day is loaded in these hours
ENTRY_CUTOFF_HHMM = "15:00"
SQUARE_OFF_HHMM = "15:12"
EXIT_LAST_HHMM = "15:18"                          # no exit order after this: Angel squares F&O intraday off at 15:20
MAX_ABOVE = 0.05                                  # never more than this above the call's price
DESK_STOP = 0.30                                  # a call without a stop loss: sold this much below the buying price (the owner, 1 Jan 2027)
FIRST_LOOK_S = 120.0                              # an "at" call is taken at the market for this long after it was seen
EDIT_MAX_AGE_S = 1800.0                           # an unclear post that is corrected later than this stays refused
MAX_TRIES = 3                                     # entry orders for one call (each only after the last one did not fill)
MONEY_RETRY_S = 20.0
ENTRY_WAIT_S = 30.0
EXIT_WAIT_S = 8.0                                 # its limit is 3% under the best bid: not filled at once = the price fell away
CANCEL_RESEND_S = 15.0
UNKNOWN_GRACE_S = 120.0                           # a buy whose reply was lost, looked for in the order book this long
EXIT_UNKNOWN_S = 20.0                             # a sale: shorter, because Angel's position book is read before the next one
EXIT_RETRY_S = 20.0                               # after Angel rejects an exit
BROKER_CHECK_S = 30.0
ODD_CONFIRM_S = 5.0                               # Angel's position book runs a little late: a difference must last this long
PART_CONFIRM_S = 35.0                             # when it may be a sale of Option Live whose reply is not there yet (30 s at most)
BOOK_FRESH_S = 1.5                                # Angel answers about one position request a second: one this new is used again
BLIND_S = 6.0                                     # a sale waits this long for a position book that cannot be read, then goes out
BOOK_WAIT_S = 4.0                                 # one look at the position book takes no longer (half of it while a sale waits)
ASK_S = 10.0                                      # nor any other question to Angel: its client alone would wait 30 s
TWO_LOOKS_S = 2.0                                 # seen at two looks (one comes every TICK_S)
LOOKS = 3                                         # looks in a row until a missing post, or a text from before, counts
WIDE_BOOK = 1.15                                  # without a trade of today: an offer above this x the bid is no price
AVG_WAIT_S = 6.0                                  # an order can be complete in Angel's book before its average price is there
ENTRY_PAD = 0.02                                  # a buy's limit 2% above the best offer (never above the call's cap)
EXIT_PAD, EXIT_PAD_STEP, EXIT_PAD_MAX = 0.03, 0.02, 0.15
ORDER_TYPE = "LIMIT"                              # Angel One takes no market orders from programs since April 2026
PRODUCT = "INTRADAY"
MAX_LOTS = 20
FUNDS_TTL_S = 20.0

ORDER_PATH = "/rest/secure/angelbroking/order/v1/placeOrder"
CANCEL_PATH = "/rest/secure/angelbroking/order/v1/cancelOrder"

LIVE = ("PENDING", "OPEN")                        # positions this desk still manages
TERMINAL = ("complete", "rejected", "cancelled", "canceled")
NOT_SURE = ("something went wrong", "try after", "internal", "timeout", "timed out", "gateway", "server", "error: none")
CONTRACT_KEYS = ("underlying", "strike", "option_type", "expiry")
CALL_KEYS = ("underlying", "strike", "option_type", "expiry", "ek", "entry", "targets", "stop", "hero", "notes")

_lock = asyncio.Lock()                            # every order decision runs under it
_read_lock = asyncio.Lock()
_wake: asyncio.Event | None = None                # set when a post changes something: the order loop looks at once
_http: httpx.AsyncClient | None = None
_read: dict[str, dict] = {}                       # channel -> its last look, for the page
_seen: dict[str, dict[int, list[str]]] = {}       # channel -> today's posts this process has handled, every text of each
_gone: dict[str, int] = {}                        # waiting call -> looks in a row without its post
_back: dict[tuple, tuple] = {}                    # (channel, post) -> (a text from before, looks in a row with it)
_fails: dict[tuple, int] = {}
_last_id: dict[str, int] = {}
_broker_at = -1e9
_odd: dict[str, float] = {}                       # contract -> since when Angel's book shows less than this desk holds
_part: dict[str, float] = {}                      # contract -> since when it shows enough for this desk, but less than both desks hold
_book: dict = {"at": -1e9, "rows": None, "tried": -1e9, "bad_at": -1e9, "why": ""}    # Angel's position book as it was read last
_blind: dict[str, float] = {}                     # position -> since when its sale waits for a readable position book
_behind: dict[str, tuple] = {}                    # position -> (since when, which quantity) Angel shows while another sale of its contract is under way
_quiet_until = -1e9                               # Telegram asked for a pause
_funds_cache: dict = {"at": -1e9, "data": None}
_segments: dict = {"day": None, "at": -1e9, "data": None}
_last_tick: dict = {}
_paused_at: datetime | None = None                # the last time Main Control had this module switched off
_jobs: set = set()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ist() -> datetime:
    return datetime.now(IST)


def _mono() -> float:
    return time.monotonic()


def _today() -> str:
    return _ist().date().isoformat()


def _hhmm() -> str:
    return _ist().strftime("%H:%M")


def _aware(x):
    if isinstance(x, datetime) and x.tzinfo is None:
        return x.replace(tzinfo=timezone.utc)
    return x


def _iso(x) -> str | None:
    x = _aware(x)
    return x.isoformat() if isinstance(x, datetime) else None


def _when(t: str) -> datetime:
    """A post's own time; a time without an offset is Indian time."""
    x = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
    return x if x.tzinfo else x.replace(tzinfo=IST)


def _clock(x) -> str:
    """9:15 AM"""
    return _aware(x).astimezone(IST).strftime("%I:%M %p").lstrip("0")


def _opening() -> datetime:
    """9:15 AM of today"""
    h, m = SESSION[0].split(":")
    return _ist().replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def _rs(v: float) -> str:
    return f"Rs {v:,.2f}".replace(".00", "")


def _clamp_lots(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 1
    return min(MAX_LOTS, max(1, n))


def _poke() -> None:
    if _wake is not None:
        _wake.set()


# ── rules (pure) ─────────────────────────────────────────────────────────────────────────────────────────────────


def _tick_round(px: float, tick: float, up: bool) -> float:
    tick = tick if tick and tick > 0 else 0.05
    n = px / tick
    n = math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)
    return round(max(n, 1) * tick, 2)


def live_price(q: dict | None) -> float | None:
    """The price an order would meet now. The last trade of a thin contract can be hours old, so it counts only inside
    the best bid and offer."""
    if not q:
        return None
    ltp, bid, ask = (float(q.get(k) or 0.0) for k in ("ltp", "bid", "ask"))
    if bid > 0 and ask > 0 and bid <= ask:
        return min(max(ltp, bid), ask) if ltp > 0 else round((bid + ask) / 2, 2)
    return ltp if ltp > 0 else None


def entry_price(q: dict | None) -> float | None:
    """The price for a purchase, only from an order book with a buyer and a seller: in the first seconds of the day the
    book can be empty or one-sided, and then the last trade says nothing. Without a trade of today the two must be close
    together: the middle of a wide book is no price."""
    ltp, bid, ask = (float((q or {}).get(k) or 0.0) for k in ("ltp", "bid", "ask"))
    return live_price(q) if 0 < bid <= ask and (ltp > 0 or ask <= WIDE_BOOK * bid) else None


def _of_today(q: dict) -> dict:
    """A quote whose last trade was on an earlier day has no last price: only its bid and offer count."""
    try:
        day = datetime.strptime(str(q.get("trade_time") or "")[:11], "%d-%b-%Y").date()
    except ValueError:
        return q
    return q if day == _ist().date() else {**q, "ltp": 0.0}


def level(call: dict) -> float:
    return float(call["entry"][0] if call["ek"] == "above" else call["entry"][-1])


def entry_cap(call: dict) -> float:
    """The most this desk pays: 5% above the call's price, and never more than half of the way to target 1."""
    lv = level(call)
    return min(lv * (1 + MAX_ABOVE), lv + (float(call["targets"][0]) - lv) / 2)


def fits(call: dict, p: float, loose: bool) -> bool:
    """Is this the contract the channel means? A price far away from the call's is another contract or a typing mistake."""
    lo, hi = (0.8, 1.25) if loose else (1 / 3, 3.0 if call["ek"] == "above" else 1.8)
    return lo <= float(call["entry"][0]) / p <= hi


def choose(call: dict, px: list[float | None]) -> int | None:
    """Which of the nearest two expiries the channel means: the nearest, unless its price is far off and the next one's
    fits much better. None = a price that is needed to tell is not there yet."""
    if not px or not px[0]:
        return None
    if len(px) > 1:
        far = [abs(math.log(p / float(call["entry"][-1]))) if p else None for p in px[:2]]
        if far[0] > 0.35:
            if far[1] is None:
                return None
            if far[1] < 0.6 * far[0]:
                return 1
    return 0


def entry_check(call: dict, p: float, first: bool) -> tuple[str, str | None]:
    """("buy" | "wait" | "missed", why) at price `p`. `first` = within FIRST_LOOK_S after the post was seen."""
    lv, t1, stop = level(call), float(call["targets"][0]), call.get("stop")
    if p >= t1:
        return "missed", f"the price was already at target 1 ({_rs(t1)}) before it could be bought"
    if call["ek"] == "above":
        if p < lv:
            return "wait", f"waits until the price is at {_rs(lv)} or above"
    else:
        if stop and p <= float(stop):
            return "missed", f"the price was already at the stop loss ({_rs(float(stop))}) before it could be bought"
        if not first and p > lv:
            return "wait", f"waits until the price is at {_rs(lv)} or below"
    cap = entry_cap(call)
    if p > cap:
        return "wait", f"the price is too far above the call: waits until it is at {_rs(round(cap, 2))} or below"
    return "buy", None


def split_lots(lots: int, targets: list[float]) -> list[dict]:
    """The lots over the first targets, the earlier ones first: 5 lots over 3 targets = 2, 2, 1."""
    k = min(lots, len(targets))
    base, extra = divmod(lots, k)
    return [{"target": float(targets[i]), "lots": base + (1 if i < extra else 0)} for i in range(k)]


def exit_limit(q: dict | None, tick: float, pad: float) -> float | None:
    """A sale's limit, `pad` below the best bid (else the last trade)."""
    ref = float((q or {}).get("bid") or (q or {}).get("ltp") or 0.0)
    return _tick_round(ref * (1 - pad), tick, up=False) if ref > 0 else None


# ── Angel ────────────────────────────────────────────────────────────────────────────────────────────────────────


async def _ask(answer, wait: float = ASK_S):
    """What Angel answers within `wait` seconds, else an error: while this desk waits, its stop losses wait too. Only for
    questions: an order is never given up like this."""
    try:
        return await asyncio.wait_for(answer, wait)
    except asyncio.TimeoutError:
        raise TelegramLiveError(f"no answer within {wait:.0f} seconds") from None


async def _event(kind: str, **kw) -> None:
    try:
        await events_coll.insert_one({"at": _now(), "kind": kind, **kw})
    except Exception:  # noqa: BLE001 - the log never stops an order decision
        logger.exception("[telegram_live] could not write the order log")


def _new_order(side: str, qty: int, limit: float, **kw) -> dict:
    return {"tag": "TL" + uuid4().hex[:10].upper(), "side": side, "qty": int(qty), "limit": limit, "placed_at": _now(),
            "order_id": None, "state": "sending", "status": None, "filled": 0, "avg": 0.0, "cancel_sent_at": None,
            "error": None, **kw}


async def _send(contract: dict, rec: dict, purpose: str, pos_id: str) -> dict:
    """Send ONE real order, `rec`, which is already written in its position. state: 'placed' (Angel gave an order id),
    'rejected' (Angel refused it: no order exists) or 'unknown' (the reply was lost: looked for by its tag)."""
    payload = {
        "variety": "NORMAL", "tradingsymbol": contract["tradingsymbol"], "symboltoken": str(contract["token"]),
        "transactiontype": rec["side"], "exchange": contract["exchange"], "ordertype": ORDER_TYPE,
        "producttype": PRODUCT, "duration": "DAY", "price": f"{rec['limit']:.2f}", "squareoff": "0", "stoploss": "0",
        "quantity": str(rec["qty"]), "ordertag": rec["tag"],
    }
    try:
        body = await angel_client._post(ORDER_PATH, payload)
    except AngelAPIError as exc:
        msg = str(exc)
        # "Angel error: ..." is Angel's own refusal: no order exists. A general failure, or anything else, may have
        # reached the exchange after all.
        sure = msg.startswith("Angel error:") and not any(w in msg.lower() for w in NOT_SURE)
        rec.update(state="rejected" if sure else "unknown", error=msg[:200])
    except Exception as exc:  # noqa: BLE001
        rec.update(state="unknown", error=f"{type(exc).__name__}: {exc}"[:200])
    else:
        oid = ((body or {}).get("data") or {}).get("orderid") if isinstance(body, dict) else None
        if oid:
            rec.update(state="placed", order_id=str(oid))
        else:
            rec.update(state="unknown", error=f"no order id in Angel's reply: {str(body)[:150]}")
    if rec["state"] == "unknown":
        rec["lost_at"] = _now()                   # looked for from now on: the wait for the reply itself can take 30 s
    _book["rows"] = None                          # Angel's positions of before this order are not used again
    await _event("order", purpose=purpose, position_id=pos_id, tradingsymbol=contract["tradingsymbol"],
                 exchange=contract["exchange"], side=rec["side"], qty=rec["qty"], limit=rec["limit"], state=rec["state"],
                 order_id=rec["order_id"], tag=rec["tag"], error=rec["error"])
    logger.log(logging.WARNING if rec["state"] == "placed" else logging.ERROR,
               "[telegram_live] REAL %s %s %s x%s @%s: %s %s", purpose, rec["side"], contract["tradingsymbol"],
               rec["qty"], rec["limit"], rec["state"], rec["order_id"] or rec["error"] or "")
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
    """Angel's money, read fresh before every entry (force) and cached briefly for the page."""
    if not force and _funds_cache["data"] and _mono() - _funds_cache["at"] < FUNDS_TTL_S:
        return _funds_cache["data"]
    try:
        f = await _ask(angel_client.funds())
        data = {"ok": True, "available": float(f.get("availablecash") or 0.0), "net": float(f.get("net") or 0.0),
                "utilised": float(f.get("utiliseddebits") or 0.0), "m2m_realized": float(f.get("m2mrealized") or 0.0),
                "m2m_unrealized": float(f.get("m2munrealized") or 0.0), "at": _iso(_now())}
    except Exception as exc:  # noqa: BLE001
        data = {"ok": False, "available": 0.0, "net": 0.0, "error": (str(exc) or type(exc).__name__)[:160],
                "at": _iso(_now())}
    _funds_cache.update(at=_mono(), data=data)
    return data


async def segments() -> dict:
    """Which option markets are switched on in the Angel account (NSE and BSE F&O). Read once a day."""
    d = _segments
    if d["data"] and (d["day"] == _today() and d["data"]["error"] is None or _mono() - d["at"] < 600):
        return d["data"]
    d.update(at=_mono(), day=_today())
    try:
        text = str((await asyncio.wait_for(angel_client.profile(), 10)).get("exchanges") or "").lower()
        if not text:
            raise TelegramLiveError("Angel's profile names no markets")
        d["data"] = {"nse_fo": "nse_fo" in text or "nfo" in text, "bse_fo": "bse_fo" in text or "bfo" in text,
                     "checked_at": _iso(_now()), "error": None}
    except Exception as exc:  # noqa: BLE001
        d["data"] = {"nse_fo": None, "bse_fo": None, "checked_at": _iso(_now()),
                     "error": (str(exc) or type(exc).__name__)[:160]}
    return d["data"]


def _qkey(c: dict) -> tuple[str, str]:
    return c["exchange"], str(c["token"])


async def _quotes(rows: list[dict]) -> tuple[dict[tuple[str, str], dict], str | None]:
    """Angel's full quotes for these contracts, per (exchange, token): a token number can exist in both markets. When one
    market does not answer, the prices of the other one still count; the second value says what is missing."""
    by: dict[str, set[str]] = {}
    for c in rows:
        by.setdefault(c["exchange"], set()).add(str(c["token"]))
    out: dict[tuple[str, str], dict] = {}
    bad: list[str] = []
    for ex, tokens in sorted(by.items()):
        try:
            got = await _ask(angel_client.full_quote({ex: sorted(tokens)})) or {}
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{ex}: {str(exc) or type(exc).__name__}")
            continue
        for t, q in got.items():
            out[(ex, str(t))] = _of_today(q)
    return out, "; ".join(bad)[:160] or None


# ── the channels: switches and lots ──────────────────────────────────────────────────────────────────────────────


async def settings_map() -> dict[str, dict]:
    out = {c.key: {"on": False, "lots": 1, "follow_exits": True, "on_since": None, "updated_at": None} for c in CHANNELS}
    async for s in settings_coll.find({"_id": {"$in": list(out)}}):
        if s["_id"] in out:
            out[s["_id"]].update(on=bool(s.get("on")), lots=_clamp_lots(s.get("lots", 1)),
                                 follow_exits=bool(s.get("follow_exits", True)), on_since=_aware(s.get("on_since")),
                                 updated_at=_aware(s.get("updated_at")))
    return out


def _setting_row(key: str, s: dict) -> dict:
    return {"channel": key, "on": s["on"], "lots": s["lots"], "follow_exits": s["follow_exits"],
            "on_since": _iso(s["on_since"]), "updated_at": _iso(s["updated_at"])}


async def set_channel(channel: str, on: bool | None = None, lots: int | None = None,
                      follow_exits: bool | None = None) -> dict:
    if channel not in BY_KEY:
        raise TelegramLiveError(f"{channel} is not one of this desk's channels")
    cur = (await settings_map())[channel]
    upd: dict = {"updated_at": _now()}
    if lots is not None:
        if int(lots) != lots or not 1 <= int(lots) <= MAX_LOTS:
            raise TelegramLiveError(f"lots must be a whole number from 1 to {MAX_LOTS}")
        upd["lots"] = int(lots)
    if follow_exits is not None:
        upd["follow_exits"] = bool(follow_exits)
    if on is not None:
        upd["on"] = bool(on)
        if on and not cur["on"]:
            upd["on_since"] = _now()
    await settings_coll.update_one({"_id": channel}, {"$set": upd}, upsert=True)
    await _event("setting", channel=channel, **{k: v for k, v in upd.items() if k in ("on", "lots", "follow_exits")})
    logger.warning("[telegram_live] %s: %s", channel, {k: v for k, v in upd.items() if k != "updated_at"})
    if on is False:
        await _drop_waiting("the channel was switched off before its price came", channel)
    return _setting_row(channel, (await settings_map())[channel])


# ── reading the channels ─────────────────────────────────────────────────────────────────────────────────────────


async def fetch_page(name: str, before: int | None = None) -> str:
    """A channel's public page: its last 20 posts, or the 20 before a post.

    The plain address gives a stored copy, up to a minute old. A `before` that nobody asked for yet gives a fresh one:
    measured on 1 Jan 2027, a post was seen 4 s after it was written instead of 9 to 60 s.
    """
    global _http, _quiet_until
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(base_url="https://t.me", timeout=FETCH_S, headers={"User-Agent": "Mozilla/5.0"})
    try:
        r = await asyncio.wait_for(_http.get(f"/s/{name}", params={"before": before or random.randrange(10**8, 10**9)}), FETCH_S)
    except (asyncio.TimeoutError, httpx.TimeoutException):
        raise TelegramLiveError(f"Telegram did not answer within {FETCH_S:.0f} seconds") from None
    if r.status_code == 429:
        wait = str(r.headers.get("retry-after") or "")
        _quiet_until = _mono() + min(120.0, max(10.0, float(wait) if wait.isdigit() else 30.0))
        raise TelegramLiveError("Telegram asks for a pause (429)")
    if r.status_code != 200:
        raise TelegramLiveError(f"Telegram answered {r.status_code}")
    return r.text


def _hash(post: dict) -> str:
    return hashlib.md5(f"{post.get('re')}|{post.get('text')}".encode()).hexdigest()[:12]


def _post_day(post: dict) -> str:
    return _when(post["t"]).astimezone(IST).date().isoformat()


async def _posts(ch: Channel) -> list[dict]:
    """The channel's latest posts; after a pause also the ones in between."""
    posts = reader.parse_page(await fetch_page(ch.key))
    if not posts:
        raise TelegramLiveError("its page shows no posts")
    if ch.key not in _last_id:
        s = await state_coll.find_one({"_id": f"read|{ch.key}"})
        _last_id[ch.key] = int((s or {}).get("last_id") or 0)
    last = _last_id[ch.key]
    for _ in range(5):
        if not last or posts[0]["id"] <= last + 1 or _post_day(posts[0]) != _today():
            break
        older = [p for p in reader.parse_page(await fetch_page(ch.key, posts[0]["id"])) if p["id"] < posts[0]["id"]]
        if not older:
            break
        posts = older + posts
    return posts


async def _read_one(ch: Channel, st: dict) -> int:
    r = _read.setdefault(ch.key, {"ok": None, "at": None, "error": None, "bad_since": None, "last_post_at": None})
    r["mono"] = _mono()
    try:
        posts = await _posts(ch)
    except Exception as exc:  # noqa: BLE001 - the other channels and the exits go on
        why = (str(exc) or type(exc).__name__)[:160]
        if r["bad_since"] is None:
            r["bad_since"] = _now()
            logger.warning("[telegram_live] %s could not be read: %s", ch.key, why)
        r.update(ok=False, error=why, bad=int(r.get("bad") or 0) + 1)
        return 0
    today = _today()
    if r.get("day") != today:
        r["day"] = today
        _seen[ch.key] = {}
    if not _seen.get(ch.key):                     # the first look of the day or after a restart: the texts that were seen before it
        _seen[ch.key] = {c["post_id"]: [*(c.get("was") or []), c["hash"]] async for c in calls_coll.find({"channel": ch.key, "day": today})}
    done = _seen[ch.key]
    n = 0
    for p in posts:
        h, known, k = _hash(p), done.get(p["id"]) or [], (ch.key, p["id"])
        if _post_day(p) != today:
            continue
        if known and known[-1] == h:              # nothing new
            _back.pop(k, None)
            continue
        if h in known:                            # a text from before: Telegram shows an older copy, or it was edited back
            was, looks = _back.get(k, (h, 0))
            _back[k] = (h, looks + 1 if was == h else 1)
            if _back[k][1] < LOOKS:
                continue
            known.remove(h)
        _back.pop(k, None)
        try:
            n += bool(await _take_post(ch, p, h, st, p["id"] in done))
        except Exception:  # noqa: BLE001 - one strange post never stops the others; it is looked at again a few times
            k = (ch.key, p["id"], h)
            _fails[k] = _fails.get(k, 0) + 1
            logger.exception("[telegram_live] post %s:%s failed (%d)", ch.key, p["id"], _fails[k])
            if _fails[k] < 5:
                continue
        done.setdefault(p["id"], []).append(h)
    for k in [k for k in _back if k[0] == ch.key and k[1] < posts[0]["id"]]:
        _back.pop(k)                              # not on the page any more
    n += await _drop_deleted(ch, posts)
    if posts[-1]["id"] > _last_id.get(ch.key, 0):
        _last_id[ch.key] = posts[-1]["id"]
        await state_coll.update_one({"_id": f"read|{ch.key}"}, {"$set": {"last_id": posts[-1]["id"], "at": _now()}},
                                    upsert=True)
    r.update(ok=True, at=_now(), error=None, bad=0, bad_since=None, last_post_at=posts[-1]["t"])
    return n


DELETED = "the channel deleted its post before the price came"
AGAIN = "the channel posted this contract again"
NEWER = f"{AGAIN}: its newer call counts"
REPEAT = "a repeat: the call"


def _lately(t) -> bool:
    """Not longer ago than a correction counts."""
    t = _aware(t)
    return bool(t) and (_now() - t).total_seconds() <= EDIT_MAX_AGE_S


def _alike(a: dict | None, b: dict | None) -> bool:
    """The same underlying, strike and side; the expiry is not looked at."""
    return bool(a and b) and all(a.get(k) == b.get(k) for k in ("underlying", "strike", "option_type"))


async def _bought_since(c: dict) -> bool:
    """Was the same contract ordered for another post of this channel after the call `c` was given up?"""
    return any([d["_id"] != c["_id"] and _alike(d.get("call"), c["call"]) and _aware(d["decided_at"]) >= _aware(c["decided_at"])
                async for d in calls_coll.find({"channel": c["channel"], "day": c["day"], "status": "ordered"})])


async def _drop_deleted(ch: Channel, posts: list[dict]) -> int:
    """A waiting call whose post the channel has deleted is not bought any more. Three looks in a row, because Telegram
    can show an older copy of the page, without the newest posts. Is the post there again within the next minutes, with
    the same text, the call waits again."""
    have, n = {p["id"]: _hash(p) for p in posts}, 0
    async for c in calls_coll.find({"channel": ch.key, "day": _today(), "status": {"$in": ["waiting", "missed"]}}):
        cid, text = c["_id"], have.get(c["post_id"])
        if c["status"] == "missed":
            if (c.get("reason") == DELETED and text == c["hash"] and (ch.key, c["post_id"]) not in _back and _lately(c["decided_at"])
                    and not await _bought_since(c) and await _room(ch.key, c["call"], cid, c["post_id"]) is None):
                _gone.pop(cid, None)
                n += await _wait_again(c)
        elif text == c["hash"] or c["post_id"] < posts[0]["id"]:
            _gone.pop(cid, None)
        elif text:                                # its post says something else: nothing is bought on the old words
            _gone[cid] = 1
        else:
            _gone[cid] = _gone.get(cid, 0) + 1
            if _gone[cid] >= LOOKS:
                await _finish(c, "missed", DELETED, again="clear")
                n += await _give_back(ch.key, c)
    return n


async def _wait_again(c: dict, **more) -> int:
    sl, lv = c["call"].get("answer_stop") or c.get("answer_stop"), level(c["call"])
    fits = bool(sl) and 0.3 * lv <= sl < lv       # also one that was answered while the call was given up
    res = await calls_coll.update_one({"_id": c["_id"], "status": "missed", "hash": c.get("hash")}, {"$set": {
        "status": "waiting", "reason": None, "decided_at": None, "again": None,
        "call.stop": sl if fits else c["call"].get("stop"), "answer_stop": sl, **more}})
    return int(res.modified_count)


async def _give_back(channel: str, gone: dict) -> int:
    """The newer call for a contract is `gone` (its post deleted, or it means another contract now): the older one whose
    place it took waits again, with a stop loss that was answered in the meantime. Nothing is bought for it before the
    next look has shown its post."""
    rows = [d async for d in calls_coll.find({"channel": channel, "day": _today(), "status": "missed", "by": gone["_id"]})]
    for d in sorted(rows, key=lambda d: -d["post_id"]):
        if not await _bought_since(d) and await _room(channel, d["call"], d["_id"], d["post_id"]) is None:
            sl = gone.get("answer_stop")
            if sl and d["call"]["entry"] == gone["call"]["entry"]:
                d["call"].update(stop=sl, answer_stop=sl)
            _gone[d["_id"]] = 1
            return await _wait_again(d)
    return 0


def _read_due(key: str, on: bool) -> bool:
    if _mono() < _quiet_until:
        return False
    r = _read.get(key)
    if r is None:
        return True
    gap = READ_OFF_S if not on else READ_AGAIN_S[min(r["bad"], len(READ_AGAIN_S)) - 1] if r.get("bad") else READ_ON_S
    return _mono() - r.get("mono", -1e9) >= gap - 0.3


async def read_channels(force: bool = False) -> dict:
    """One look at the channels that are due. New and changed posts become calls, new stop losses and exits."""
    async with _read_lock:
        if not force and not any(_read_due(c.key, True) for c in CHANNELS):
            return {"read": [], "changes": 0}
        st = await settings_map()
        due = [c for c in CHANNELS if force or _read_due(c.key, st[c.key]["on"])]
        res = await asyncio.gather(*(_read_one(c, st[c.key]) for c in due))
        if any(res):
            _poke()
        return {"read": [c.key for c in due], "changes": sum(res)}


async def _take_post(ch: Channel, post: dict, h: str, st: dict, changed: bool = False) -> bool:
    """True when the order loop has something new to look at. `changed`: this post was seen before with another text."""
    got = reader.read_post(ch.key, post)
    if got["kind"] in ("stop", "exit") and await calls_coll.find_one({"_id": f"{ch.key}:{post['id']}", "status": {"$in": ["waiting", "ordered"]}}):
        await _changed_call(ch, post, h, got, st)     # it was a call itself before: that one is over
    if got["kind"] == "stop":
        return await _channel_stop(ch, post, got)
    if got["kind"] == "exit":
        return await _channel_exit(ch, post, got, st)
    doc = await calls_coll.find_one({"_id": f"{ch.key}:{post['id']}"})
    if got["kind"] == "none" and (doc is None or doc["status"] not in ("waiting", "ordered")):
        return False
    if doc is not None:
        return await _changed_call(ch, post, h, got, st)
    if changed and got["kind"] == "call" and (_now() - _when(post["t"])).total_seconds() > EDIT_MAX_AGE_S:
        got = {**got, "kind": "refused", "why": "an older post was changed into a call: not traded"}
    return await _new_call(ch, post, h, got, st)


async def _first_status(ch: Channel, post: dict, got: dict, st: dict) -> tuple[str, str | None]:
    posted = _when(post["t"])
    if got["kind"] != "call":
        return "refused", got.get("why") or "the post is not clear"
    if not st["on"]:
        return "off", "the channel is switched off: no order"
    if st["on_since"] and posted < st["on_since"]:
        return "off", "posted before the channel was switched on: no order"
    if _paused_at and posted < _paused_at:
        return "off", "posted while the module was switched off in Main Control: no order"
    if posted.astimezone(IST).strftime("%H:%M") >= ENTRY_CUTOFF_HHMM:
        return "missed", f"posted after {ENTRY_CUTOFF_HHMM}: too late for a trade of today"
    why = await _room(ch.key, got, f"{ch.key}:{post['id']}", post["id"])
    return ("refused", why) if why else ("waiting", None)


def _how(why: str | None) -> str:
    """What may bring a refused call back: any correction; a repeat only when it means another contract then."""
    return "other" if str(why).startswith((REPEAT, AGAIN)) else "new"


async def _room(channel: str, call: dict, cid: str, post_id: int) -> str | None:
    """A channel has one running call for a contract. An older one that still waits for its price gives way to the
    channel's newer word; is one bought already, or its order out, the new one is a repeat. Returns why it is refused.
    A stop loss answered to the older post goes on for the same call posted again: into `call`, or into the newer call."""
    for _ in range(3):
        d = await _twin(channel, call, cid)
        if d is None:
            return None
        if d["status"] != "waiting":
            break
        if d["post_id"] > post_id:
            sl = call.get("answer_stop")
            if sl and not d["call"].get("stop") and d["call"]["entry"] == call["entry"]:
                await calls_coll.update_one(_still(d), {"$set": {"call.stop": sl, "answer_stop": sl}})
            return f"{AGAIN} at {_clock(d['posted_at'])}: the newer call counts"
        sl = d.get("answer_stop")
        if sl and not call.get("stop") and d["call"]["entry"] == call["entry"]:
            call.update(stop=sl, answer_stop=sl)
        await _finish(d, "missed", NEWER, again="other", by=cid)
    return f"{REPEAT} of {_clock(d['posted_at'])} for the same contract is still running"


def _expiry(call: dict, con: dict | None = None) -> str | None:
    """The expiry day a call surely means. None: it names none, or a day that is no expiry day of this underlying."""
    day = (con or {}).get("expiry") or (call.get("expiry") or {}).get("date")
    return None if day and not con and contracts.status()["ok"] and day not in contracts.expiries(call["underlying"]) else day


async def _twin(channel: str, call: dict, cid: str) -> dict | None:
    """Another call of this channel today for the same contract that still waits or is still held."""
    async for d in calls_coll.find({"channel": channel, "day": _today(), "status": {"$in": ["waiting", "ordered"]}}):
        c = d.get("call") or {}
        if d["_id"] == cid or any(c.get(k) != call.get(k) for k in ("underlying", "strike", "option_type")):
            continue
        mine, named = _expiry(c, d.get("contract") or d.get("shown")), _expiry(call)
        if mine and named and mine != named:
            continue                              # the same strike of another expiry
        if d["status"] == "waiting":
            return d
        p = await positions_coll.find_one({"_id": d.get("position_id")})
        if p is None or p["status"] in LIVE:      # None: its order is being written down right now
            return d
    return None


def _named_symbol(call: dict | None) -> dict | None:
    """The contract a call names, when today's list is there and only one expiry is possible."""
    try:
        if call and contracts.status()["ok"]:
            rows, _, loose = contracts.candidates(call, _today())
            if rows and not loose and (len(rows) == 1 or call.get("expiry")):
                return rows[0]
    except Exception:  # noqa: BLE001 - only for the page; the order loop looks again
        logger.exception("[telegram_live] contract lookup failed")
    return None


async def _new_call(ch: Channel, post: dict, h: str, got: dict, st: dict) -> bool:
    status, why = await _first_status(ch, post, got, st)
    call = {k: got.get(k) for k in CALL_KEYS} if got["kind"] == "call" else None
    now = _now()
    doc = {"channel": ch.key, "post_id": post["id"], "day": _today(), "posted_at": _when(post["t"]), "seen_at": now,
           "text": (post.get("text") or "")[:600], "hash": h, "kind": got["kind"], "call": call, "status": status,
           "reason": why, "contract": None, "loose": False, "last_price": None, "tries": 0, "next_try_at": None,
           "position_id": None, "decided_at": None if status == "waiting" else now, "again": _how(why) if status == "refused" else None,
           "shown": _named_symbol(call), "answer_stop": got.get("answer_stop")}
    res = await calls_coll.update_one({"_id": f"{ch.key}:{post['id']}"}, {"$setOnInsert": doc}, upsert=True)
    if res.upserted_id is None:
        return False
    await _event("call", channel=ch.key, post_id=post["id"], status=status, reason=why,
                 text=(post.get("text") or "")[:160])
    logger.warning("[telegram_live] %s post %s: %s%s", ch.key, post["id"], status, f" ({why})" if why else "")
    return status == "waiting"


def _same_contract(old: dict, call: dict, con: dict | None) -> bool:
    """Does a changed post still mean the contract `old`? An expiry that is only named now must be the one of `con`."""
    if any(old.get(k) != call.get(k) for k in ("underlying", "strike", "option_type")):
        return False
    if old.get("expiry") == call.get("expiry"):
        return True
    return bool(con) and (not call.get("expiry") or (_named_symbol(call) or {}).get("tradingsymbol") == con.get("tradingsymbol"))


def _comes_back(doc: dict, call: dict, same: bool) -> bool:
    """Does a changed post bring back a call that was given up? After "no clear call any more": yes. After the target or the stop
    loss came first: only when the new numbers would not have been too late at that price. Else when its numbers changed."""
    how, old = doc.get("again"), doc.get("call") or {}
    if how == "other":                            # a newer post for the contract took its place: it must mean another one now
        return not same
    if how == "price" and same:
        return entry_check(call, float(doc["missed_at"]), True)[0] != "missed"
    return bool(how) and (how == "clear" or not same or any(old.get(k) != call.get(k) for k in ("ek", "entry", "targets", "stop")))


async def _changed_call(ch: Channel, post: dict, h: str, got: dict, st: dict) -> bool:
    """The channel edited a post that is already in the books (or this process sees it for the first time). Under the
    lock: the order loop never works on a text that is being replaced."""
    async with _lock:
        doc = await calls_coll.find_one({"_id": f"{ch.key}:{post['id']}"})
        if not doc or doc.get("hash") == h:
            return False
        call = {k: got.get(k) for k in CALL_KEYS} if got["kind"] == "call" else None
        upd: dict = {"hash": h, "text": (post.get("text") or "")[:600], "edited_at": _now(),
                     "was": [x for x in [*(doc.get("was") or []), doc["hash"]] if x != h][-10:]}
        status = doc["status"]
        same = bool(call) and _same_contract(doc.get("call") or {}, call, doc.get("contract"))
        twin = bool(call) and not call.get("stop") and call["entry"] == (doc.get("call") or {}).get("entry")   # only the strike was wrong
        if call and (same or twin or not doc.get("contract") and (not doc.get("call") or _alike(doc["call"], call))):
            if doc.get("answer_stop") and doc["answer_stop"] < level(call):
                call["stop"] = doc["answer_stop"]
        elif call:
            upd["answer_stop"] = None             # it was the stop loss of another contract
        if status == "waiting" and not call:
            upd.update(status="missed", reason="the channel changed its post: it is no clear call any more", decided_at=_now(),
                       again="clear")
        elif status == "waiting":
            upd["call"] = call
            if not same:
                upd.update(contract=None, loose=False, shown=_named_symbol(call))
                why = await _room(ch.key, call, doc["_id"], post["id"])
                if why:
                    upd.update(status="refused", decided_at=_now(), again=_how(why), reason=why)
                elif call.get("answer_stop"):
                    upd["answer_stop"] = call.pop("answer_stop")
        elif status in ("refused", "missed") and not call:
            if doc.get("reason") == DELETED:
                upd["reason"] = "the channel deleted its post; it is no clear call any more"
        elif status in ("refused", "missed"):
            if _lately(doc["decided_at"] if doc.get("reason") == DELETED else doc["posted_at"]) and _comes_back(doc, call, same):
                got = {**got, "stop": call["stop"]}
                new, why = await _first_status(ch, post, got, st)
                if got.get("answer_stop"):
                    call["stop"] = upd["answer_stop"] = got["answer_stop"]
                upd.update(kind="call", call=call, status=new, reason=why, contract=None, loose=False,
                           again=_how(why) if new == "refused" else None, shown=_named_symbol(call),
                           decided_at=None if new == "waiting" else _now())
        elif status == "ordered":
            await _changed_order(doc, call, same, post["id"])
            upd.update({"call": call, "next_call": None} if same else {"next_call": call})
        res = await calls_coll.update_one({"_id": doc["_id"], "status": status, "hash": doc.get("hash")}, {"$set": upd})
        if status == "waiting" and call and not same:
            await _give_back(ch.key, doc)
        await _event("call_changed", channel=ch.key, post_id=post["id"], status=upd.get("status", status))
        return bool(res.modified_count)


EDITED = "the channel changed its post while the order was open"


async def _changed_order(doc: dict, call: dict | None, same: bool, post_id: int) -> None:
    """The channel edited a call that is already ordered (under the lock). Another contract, or no call any more: an order
    that is not filled yet is cancelled; what is already bought stays, with a warning on the page. Else the corrected
    targets and stop loss are taken over."""
    p = await positions_coll.find_one({"_id": doc.get("position_id")})
    if not p or p["status"] not in LIVE:
        return
    if not same:
        if p["status"] == "PENDING":
            await _save(p, call_gone=EDITED)
        elif call:
            await _save(p, desk_note=f"the channel changed this call to {call['underlying']} {call['strike']:g} "
                                     f"{call['option_type']} after it was bought. This position stays as it is")
        await _event("call_changed_after_order", position_id=p["_id"], status=p["status"])
        return
    upd: dict = {"call": {**p["call"], "targets": call["targets"], "stop": call["stop"]}}
    if p.get("call_gone") == EDITED:              # it was changed back
        upd["call_gone"] = None
    if call["stop"] != p["call"].get("stop") and call["stop"] and not (p.get("stop_post") or 0) > post_id:
        upd.update(stop=float(call["stop"]), stop_source="call")
    if call["targets"] != p["call"].get("targets") and p["status"] == "OPEN":
        upd["retarget"] = True
    await _save(p, **upd)
    await _retarget(p)
    await _event("call_edited", position_id=p["_id"], targets=call["targets"], stop=call["stop"])


async def _retarget(p: dict) -> None:
    """The corrected targets for what is not sold yet: those that are still ahead. Not while a part is being sold: then
    right after it."""
    if not p.get("retarget") or p["status"] != "OPEN" or p.get("exit_working"):
        return
    sold = [x for x in p["parts"] if x["sold_qty"] >= x["qty"]]
    if any(x["due"] or x["sold_qty"] for x in p["parts"] if x["sold_qty"] < x["qty"]):
        return
    above = max([float(p["entry_price"]), *(x["target"] for x in sold)])
    left = int(p["qty_open"]) // int(p["contract"]["lot_size"])
    ahead = [t for t in p["call"]["targets"] if t > above]
    await _save(p, retarget=False, **({"parts": sold + _parts(left, ahead, p["contract"]["lot_size"])} if left and ahead else {}))


async def _answered(ch: Channel, post_id, answer_id: int) -> dict | None:
    """The call that an answer of the channel is about. Was the answered post only a repeat, or has a newer post for the
    contract taken its place, then the call that runs; but never one that was posted after the answer."""
    doc = await calls_coll.find_one({"_id": f"{ch.key}:{post_id}"})
    if doc and doc.get("call") and doc["status"] in ("refused", "missed") and str(doc.get("reason")).startswith((REPEAT, AGAIN)):
        d = await _twin(ch.key, doc["call"], doc["_id"])
        return d if d and d["post_id"] < answer_id else doc
    return doc


async def _channel_stop(ch: Channel, post: dict, got: dict) -> bool:
    """A new stop loss, given as an answer to the call. Taken once, also over a restart: the call may have changed since."""
    async with _lock:
        cid, key, h = f"{ch.key}:{got.get('re')}", f"answers.{post['id']}", _hash(post)
        doc = await calls_coll.find_one({"_id": cid})
        if not doc or (doc.get("answers") or {}).get(str(post["id"])) == h:
            return False
        done = await _take_stop(ch, post, got)
        await calls_coll.update_one({"_id": cid}, {"$set": {key: h}})
        return done


async def _take_stop(ch: Channel, post: dict, got: dict) -> bool:
    doc = await _answered(ch, got.get("re"), post["id"])
    sl = float(got["stop"])
    if doc["status"] in ("refused", "missed"):
        lv = level(doc["call"]) if doc.get("call") else None
        if lv and doc.get("bad_stop") == post["id"] and 0.3 * lv <= sl < lv and _lately(doc["decided_at"]):
            if await _room(ch.key, doc["call"], doc["_id"], doc["post_id"]) is None:     # the answer that ended it is corrected
                return bool(await _wait_again(doc, **{"bad_stop": None, "call.stop": sl, "answer_stop": sl}))
        elif doc.get("again"):                # kept for the case that a correction brings the call back
            await calls_coll.update_one({"_id": doc["_id"]}, {"$set": {"answer_stop": sl}})
        return False
    if doc["status"] not in ("waiting", "ordered"):
        return False
    lv = level(doc["call"])
    in_call = {"$set": {"call.stop": sl, "answer_stop": sl}}
    above = f"the channel's new stop loss {_rs(sl)} is not below the entry price {_rs(lv)}"
    if doc["status"] == "waiting":
        if sl >= lv:                          # its members are in the trade since some time, or it is a typing mistake
            await _finish(doc, "missed", above)
            await calls_coll.update_one({"_id": doc["_id"], "status": "missed"}, {"$set": {"bad_stop": post["id"]}})
            return False
        if sl < 0.3 * lv:
            await _event("channel_stop_ignored", channel=ch.key, post_id=post["id"], stop=sl, price=lv)
            return False
        await calls_coll.update_one({"_id": doc["_id"], "status": "waiting"}, in_call)
        await _event("channel_stop", channel=ch.key, post_id=post["id"], stop=sl, note="the call still waits")
        return True
    p, nxt = await positions_coll.find_one({"_id": doc.get("position_id")}), doc.get("next_call")
    if nxt:                                   # it means the corrected call, which takes the place of this order when that is cancelled
        if not p or p["status"] != "PENDING" or sl == nxt["stop"] or not 0.3 * level(nxt) <= sl < level(nxt):
            return False
        await calls_coll.update_one({"_id": doc["_id"]}, {"$set": {"next_call.stop": sl, "answer_stop": sl}})
        await _event("channel_stop", position_id=p["_id"], stop=sl, post_id=post["id"], note="for the corrected call")
        return True
    h = _hash(post)
    if not p or p["status"] not in LIVE or (p.get("stop_post") or 0, p.get("stop_hash") == h) >= (post["id"], True):
        return False                          # a newer one counts, or this one is taken already
    ref = float(p.get("ltp") or p.get("entry_price") or lv)
    gone = {"call_gone": above} if p["status"] == "PENDING" and sl >= lv else {}
    if not gone and not 0.3 * lv <= sl <= 1.05 * ref:
        await _save(p, stop_post=post["id"], stop_hash=h, stop_note=f"the channel's new stop loss {_rs(sl)} does not fit the "
                                                                    f"price ({_rs(ref)}): not taken")
        await _event("channel_stop_ignored", position_id=p["_id"], stop=sl, price=ref)
        return False
    await _save(p, stop=sl, stop_source="channel", stop_post=post["id"], stop_hash=h, stop_note=None, **gone)
    await calls_coll.update_one({"_id": doc["_id"]}, in_call)     # also for a second try, when this order is not filled
    await _event("channel_stop", position_id=p["_id"], stop=sl, post_id=post["id"])
    return True


def _means(got: dict, post_id: int, d: dict) -> bool:
    """Is this "exit" message about the call `d`? An answer names its post. HDFC SKY names the contract, the day and the
    price of its call: with another price it is another call for the same contract."""
    if d["post_id"] > post_id:
        return False                              # a call made after this message
    if got.get("re") is not None:
        return d["post_id"] == got["re"]
    c, want = d.get("call") or {}, got.get("contract") or {}
    if not want or any(c.get(k) != want.get(k) for k in ("underlying", "strike", "option_type")):
        return False
    named = want.get("expiry")
    named = named.get("date") if isinstance(named, dict) else named
    mine = {x for x in ((d.get("contract") or {}).get("expiry"), (c.get("expiry") or {}).get("date")) if x}
    if named and mine and named not in mine:
        return False
    at = got.get("issued_price")
    return got.get("issued") in (None, _today()) and (at is None or any(abs(float(x) - float(at)) < 0.01 for x in c["entry"]))


async def _channel_exit(ch: Channel, post: dict, got: dict, st: dict) -> bool:
    """The channel says "book profit" or "exit" for one of its calls."""
    async with _lock:
        hit = False
        words = (got.get("words") or "")[:80]
        if got.get("re") is not None:
            got = {**got, "re": (await _answered(ch, got["re"], post["id"]) or {}).get("post_id", got["re"])}
        todo = [d async for d in calls_coll.find({"channel": ch.key, "day": _today(), "status": {"$in": ["waiting", "ordered"]}})]
        for d in todo:
            if not _means(got, post["id"], d) or post["id"] in (d.get("exits_ignored") or []):
                continue
            if not st["follow_exits"]:            # remembered: it does not count later either, when the switch is on
                await calls_coll.update_one({"_id": d["_id"]}, {"$set": {"exits_ignored": [*(d.get("exits_ignored") or []), post["id"]]}})
                await _event("channel_exit_ignored", channel=ch.key, post_id=post["id"], words=words)
                continue
            if d["status"] == "waiting":
                await _finish(d, "missed", f"the channel closed the call before its price came (\"{words}\")")
                continue
            p = await positions_coll.find_one({"_id": d.get("position_id")})
            if p and p["status"] in LIVE and not p.get("channel_exit"):
                await _save(p, channel_exit=True, channel_exit_words=words)
                await _event("channel_exit", position_id=p["_id"], post_id=post["id"], words=words)
                hit = True
        return hit


# ── calls ────────────────────────────────────────────────────────────────────────────────────────────────────────


def _still(c: dict) -> dict:
    """This waiting call, as it was read: when the channel corrected its post in the meantime, nothing is written and
    the next look decides on the new text."""
    return {"_id": c["_id"], "status": "waiting", "hash": c.get("hash")}


async def _finish(c: dict, status: str, why: str, again: str | None = None, price: float | None = None,
                  by: str | None = None) -> None:
    """The end of a waiting call. `again`: how a correction of the post within the next minutes may bring it back
    (_comes_back); `price`: what it cost when it was given up; `by`: the newer call that took its place."""
    res = await calls_coll.update_one(_still(c), {"$set": {"status": status, "reason": why[:240], "decided_at": _now(),
                                                          "again": again, "missed_at": price, "by": by}})
    if res.modified_count:
        await _event("call_done", channel=c["channel"], post_id=c["post_id"], status=status, reason=why[:240])
        logger.warning("[telegram_live] %s: %s (%s)", c["_id"], status, why)


async def _hold(c: dict, why: str, price: float | None = None, **more) -> None:
    """The call waits on: the reason and the price for the page, written only when they say something new."""
    last = _aware(c.get("price_at"))
    stale = price and (last is None or (_now() - last).total_seconds() >= 10)
    if c.get("reason") == why and not stale and not more:
        return
    upd = {"reason": why[:240], **more, **({"last_price": price, "price_at": _now()} if price else {})}
    c.update(upd)
    await calls_coll.update_one(_still(c), {"$set": upd})


async def _drop_waiting(why: str, channel: str | None = None) -> int:
    n = 0
    async for c in calls_coll.find({"status": "waiting", **({"channel": channel} if channel else {})}):
        await _finish(c, "off", why)
        n += 1
    return n


# ── the tick: orders, broker, exits, entries ─────────────────────────────────────────────────────────────────────


async def open_count() -> int:
    """Main Control's probe: positions this desk still manages."""
    return int(await positions_coll.count_documents({"status": {"$in": list(LIVE)}}))


def _whole(p: dict) -> bool:
    return all(p.get(k) for k in ("contract", "call", "call_id", "entry", "parts", "opened_on"))


async def _live_positions() -> list[dict]:
    """The positions this desk works on. A damaged record never stops the others: it is only shown, with a warning."""
    return [p async for p in positions_coll.find({"status": {"$in": list(LIVE)}}) if _whole(p)]


async def _save(pos: dict, **fields) -> None:
    fields["updated_at"] = _now()
    pos.update(fields)
    await positions_coll.update_one({"_id": pos["_id"]}, {"$set": fields})


def _order_ids(rows: list[dict]) -> set[str]:
    return {str(r["order_id"]) for p in rows for r in [p.get("entry") or {}, *(p.get("exit_orders") or [])]
            if r.get("order_id")}


async def _other_desk() -> tuple[dict[str, int], set[str], set[str]]:
    """What the Option Live desk holds: (contract -> net quantity, contracts it has an order working in, its order ids of
    today). Empty when it cannot be read: this desk then sees a difference and holds its exits back with a warning."""
    qty: dict[str, int] = {}
    busy: set[str] = set()
    ids: set[str] = set()
    try:
        async for p in other_coll.find({"status": {"$in": list(LIVE)}, "opened_on": _today()}):
            ts = p["contract"]["tradingsymbol"]
            qty[ts] = qty.get(ts, 0) + int(p.get("qty_open") or 0) * (1 if p.get("leg") == "BUY" else -1)
            if p["status"] == "PENDING" or p.get("exit_working"):
                busy.add(ts)
        ids = _order_ids([p async for p in other_coll.find({"opened_on": _today()})])
    except Exception:  # noqa: BLE001
        logger.exception("[telegram_live] the Option Live desk's positions could not be read")
    return qty, busy, ids


def _find_order(rec: dict, by_id: dict, by_tag: dict, book: list, linked: set, tsym: str) -> dict | None:
    if rec.get("order_id"):
        return by_id.get(str(rec["order_id"]))
    o = by_tag.get(rec["tag"])
    if o:
        return o
    # The order book may not repeat the tag: a lone order of the same contract, side, size and price that belongs to
    # no position of ours is taken as it.
    cands = [o for o in book
             if str(o.get("tradingsymbol") or "") == tsym
             and str(o.get("transactiontype") or "").upper() == rec["side"]
             and int(float(o.get("quantity") or 0)) == rec["qty"]
             and abs(float(o.get("price") or 0) - float(rec["limit"])) < 1e-6
             and not str(o.get("ordertag") or "").strip()
             and str(o.get("orderid") or "") not in linked]
    return cands[0] if len(cands) == 1 else None


def _ob(o: dict) -> tuple[str, int, float, str]:
    st = str(o.get("status") or o.get("orderstatus") or "").strip().lower()
    filled = int(float(o.get("filledshares") or 0))
    if st == "complete" and filled <= 0:
        filled = int(float(o.get("quantity") or 0))
    return st, filled, float(o.get("averageprice") or 0.0), str(o.get("text") or "")[:160]


def _cancel_due(rec: dict, now: datetime) -> bool:
    sent = _aware(rec.get("cancel_sent_at"))
    return sent is None or (now - sent).total_seconds() >= CANCEL_RESEND_S


def _age(rec: dict, now: datetime, lost: bool = False) -> float:
    """Seconds since the order was sent; `lost`: since its reply was given up, when there was none."""
    return (now - _aware(lost and rec.get("lost_at") or rec["placed_at"])).total_seconds()


def _no_average_yet(rec: dict, now: datetime) -> bool:
    return rec["status"] in TERMINAL and rec["filled"] > 0 and rec["avg"] <= 0 and (
        now - _aware(rec.setdefault("no_avg_at", now))).total_seconds() < AVG_WAIT_S


async def _sync_orders(live: list[dict]) -> dict:
    """Bring every working order up to date from Angel's order book: fills, rejections, cancels, waits."""
    need = [p for p in live if p["status"] == "PENDING" or p.get("exit_working")]
    if not need:
        return {"checked": 0}
    out = {"checked": len(need), "filled": 0, "void": 0, "closed": 0, "cancels": 0}
    try:
        book = list(await _ask(angel_client.order_book()) or [])
    except Exception as exc:  # noqa: BLE001
        out["error"], book = f"order book unavailable: {exc}"[:200], []
    shown = {str(o.get("orderid")) for o in book}
    book += await _filled_orders([p for p in need if str(_working(p).get("order_id") or "-") not in shown])
    by_id = {str(o.get("orderid")): o for o in book if o.get("orderid")}
    by_tag = {str(o.get("ordertag")): o for o in book if o.get("ordertag")}
    linked = _order_ids([p async for p in positions_coll.find({"opened_on": _today()})]) | (await _other_desk())[2]
    now = _now()
    for p in need:
        try:
            o = _find_order(_working(p), by_id, by_tag, book, linked, p["contract"]["tradingsymbol"])
            if o:
                linked.add(str(o.get("orderid")))
            elif out.get("error"):
                continue
            await (_sync_entry if p["status"] == "PENDING" else _sync_exit)(p, o, out, now)
        except Exception:  # noqa: BLE001 - one position never stops the others
            logger.exception("[telegram_live] the order of %s could not be worked on", p.get("_id"))
            out["failed"] = out.get("failed", 0) + 1
    return out


def _working(p: dict) -> dict:
    """The order of this position that Angel has now."""
    return p["entry"] if p["status"] == "PENDING" else p["exit_orders"][-1]


async def _filled_orders(need: list[dict]) -> list[dict]:
    """For orders that Angel's order book does not show: those that its trade book shows as filled completely, in the form of
    the order book."""
    need = [p for p in need if _working(p).get("order_id")]
    if not need:
        return []
    try:
        trades = list(await _ask(angel_client.trade_book()) or [])
    except Exception:  # noqa: BLE001 - then the next tick looks again
        return []
    rows = []
    for p in need:
        rec = _working(p)
        mine = [t for t in trades if str(t.get("orderid") or "") == str(rec["order_id"])]
        qty = sum(int(float(t.get("fillsize") or 0)) for t in mine)
        if qty and qty >= int(rec["qty"]):
            rows.append({"orderid": rec["order_id"], "status": "complete", "filledshares": qty,
                         "averageprice": sum(float(t.get("fillprice") or 0) * int(float(t.get("fillsize") or 0)) for t in mine) / qty})
    return rows


async def _sync_entry(p: dict, o: dict | None, out: dict, now: datetime) -> None:
    e = dict(p["entry"])
    if o is None:
        if not e.get("order_id") and _age(e, now, lost=True) >= UNKNOWN_GRACE_S:
            await _void(p, e, f"no order with the tag {e['tag']} is in Angel's order book", final=True)
            out["void"] += 1
        return
    st, filled, avg, text = _ob(o)
    e.update(order_id=str(o.get("orderid")), status=st, filled=filled, avg=avg, text=text)
    if st not in TERMINAL or _no_average_yet(e, now):
        hurry = p.get("close_requested") or p.get("channel_exit") or p.get("call_gone")
        if st not in TERMINAL and (_age(e, now) >= ENTRY_WAIT_S or hurry) and _cancel_due(e, now):
            e["cancel_sent_at"] = now
            e["cancel_ok"] = await _cancel(e["order_id"], p["_id"])
            out["cancels"] += 1
        await _save(p, entry=e)
    elif filled > 0:
        await _opened(p, e, filled, avg)
        out["filled"] += 1
    elif st == "rejected":
        await _void(p, e, f"Angel rejected the order{': ' + text if text else ''}", final=True)
        out["void"] += 1
    else:
        await _void(p, e, f"the order was not filled at the limit {_rs(e['limit'])}", final=False)
        out["void"] += 1


async def _sync_exit(p: dict, o: dict | None, out: dict, now: datetime) -> None:
    orders = [dict(x) for x in p.get("exit_orders") or []]
    x = orders[-1]
    if o is None:
        if _age(x, now, lost=True) >= (UNKNOWN_GRACE_S if x.get("order_id") else EXIT_UNKNOWN_S):
            x.update(status="not found", error=(x.get("error") or "") + " | not in Angel's order book")
            await _save(p, exit_orders=orders, exit_working=False)
        return
    st, filled, avg, text = _ob(o)
    x.update(order_id=str(o.get("orderid")), status=st, filled=filled, avg=avg, text=text)
    if st in TERMINAL and not _no_average_yet(x, now):
        await _exit_done(p, orders, x, st, filled, avg or float(x["limit"]), text, now)
        out["closed"] += p["status"] == "CLOSED"
        return
    if st not in TERMINAL and _age(x, now) >= EXIT_WAIT_S and _cancel_due(x, now):
        x["cancel_sent_at"] = now
        x["cancel_ok"] = await _cancel(x["order_id"], p["_id"])
        out["cancels"] += 1
    await _save(p, exit_orders=orders)


def _parts(lots: int, targets: list[float], lot_size: int) -> list[dict]:
    return [{**x, "qty": x["lots"] * int(lot_size), "sold_qty": 0, "price": None, "due": False}
            for x in split_lots(lots, targets)]


def _sell_parts(parts: list[dict], idx: list[int], qty: int, price: float) -> list[dict]:
    """Book a sale of `qty` on these parts, in their order."""
    parts = [dict(x) for x in parts]
    for i in [*idx, *(i for i in range(len(parts)) if i not in idx)]:
        k = min(qty, parts[i]["qty"] - parts[i]["sold_qty"])
        if k <= 0:
            continue
        was = parts[i]["sold_qty"]
        parts[i]["price"] = round(((parts[i]["price"] or 0.0) * was + price * k) / (was + k), 2)
        parts[i]["sold_qty"] = was + k
        qty -= k
    return parts


def _booked(p: dict) -> float:
    """The gain or loss of what is already sold, before charges."""
    return round(sum((float(f["price"]) - float(p["entry_price"])) * int(f["qty"]) for f in p.get("exit_fills") or []), 2)


async def _exit_done(p: dict, orders: list, x: dict, st: str, filled: int, price: float, text: str, now: datetime) -> None:
    fills = list(p.get("exit_fills") or [])
    filled = min(filled, int(p["qty_open"]))
    upd: dict = {"exit_orders": orders, "exit_working": False,
                 "exit_misses": 0 if filled >= x["qty"] else int(p.get("exit_misses") or 0) + 1}
    if filled > 0:
        fills.append({"qty": filled, "price": round(price, 2), "order_id": x["order_id"], "at": now, "reason": x.get("reason")})
        left = int(p["qty_open"]) - filled
        upd.update(exit_fills=fills, qty_open=left, parts=_sell_parts(p["parts"], x.get("parts") or [], filled, price),
                   booked_pnl=_booked({**p, "exit_fills": fills}),
                   unrealized_pnl=round((float(p.get("ltp") or price) - float(p["entry_price"])) * left, 2))
    if st == "rejected":
        upd.update(exit_rejects=int(p.get("exit_rejects") or 0) + 1, last_exit_error=text or "rejected",
                   next_exit_at=now + timedelta(seconds=EXIT_RETRY_S))
    await _save(p, **upd)
    if filled > 0:
        await _event("sold", position_id=p["_id"], qty=filled, price=round(price, 2), reason=x.get("reason"))
    if int(p["qty_open"]) <= 0:
        await _book_close(p, basis="Angel's fills of this desk's exit orders", reason=x.get("reason"))
    else:
        await _retarget(p)


async def _opened(p: dict, e: dict, filled: int, avg: float) -> None:
    price = avg or float(e["limit"])
    lot = int(p["contract"]["lot_size"])
    targets = [t for t in p["call"]["targets"] if t > price] or [p["call"]["targets"][-1]]
    lots = max(1, filled // lot)
    parts = _parts(lots, targets, lot)
    parts[-1]["qty"] += filled - lots * lot       # never a quantity that no part sells
    own = {} if p.get("stop") else {"stop": _tick_round(price * (1 - DESK_STOP), p["contract"]["tick_size"], up=True), "stop_source": "desk"}
    await _save(p, entry=e, status="OPEN", qty_open=int(filled), qty=int(filled), lots=lots, entry_price=round(price, 2),
                entry_basis="Angel's average fill" if avg else "the order's limit (Angel showed no average)",
                filled_at=_now(), premium=round(price * filled, 2), parts=parts, **own,
                **({"desk_note": f"bought although {p['call_gone']}: the order was filled before it could be cancelled"}
                   if p.get("call_gone") else {}))
    await _event("filled", position_id=p["_id"], qty=int(filled), price=round(price, 2), order_id=e.get("order_id"))
    if own:
        await _event("desk_stop", position_id=p["_id"], stop=own["stop"])


async def _void(p: dict, e: dict, why: str, final: bool) -> None:
    """No position came of this order. Not filled in time (not `final`): the call waits for its price again."""
    await _save(p, entry=e, status="VOID", exit_reason="entry_not_filled", void_reason=why[:240], qty_open=0,
                realized_pnl=0.0, gross_pnl=0.0, fees=0.0, closed_at=_now(), closed_on=_today())
    c = await calls_coll.find_one({"_id": p["call_id"]}) or {}
    more, nxt = int(c.get("tries") or 0) < MAX_TRIES, c.get("next_call")
    wait = {"status": "waiting", "position_id": None, "decided_at": None, "next_try_at": _now() + timedelta(seconds=TICK_S - 1)}
    upd: dict = {"status": "refused", "reason": why[:240], "decided_at": _now()}
    if p.get("close_requested"):
        upd.update(status="missed", reason="closed by hand before the order was filled")
    elif p.get("channel_exit"):
        upd.update(status="missed", reason="the channel closed the call before the order was filled")
    elif p.get("call_gone") and nxt and more:     # the corrected call takes its place
        repeat = await _room(p["channel"], nxt, p["call_id"], p["post_id"])
        upd = {**({**wait, "reason": "the channel corrected its call"} if not repeat else {**upd, "reason": repeat}),
               "call": nxt, "next_call": None, "contract": None, "loose": False, "shown": _named_symbol(nxt)}
    elif p.get("call_gone"):
        upd.update(status="missed", reason=p["call_gone"][:240])
    elif not final and more:
        repeat = await _room(p["channel"], c["call"], p["call_id"], p["post_id"])
        upd = {**wait, "reason": f"{why}: waits for its price again"} if not repeat else {**upd, "reason": repeat, "again": "other"}
    elif not final:
        upd.update(status="missed", reason=f"{MAX_TRIES} orders were not filled")
    await calls_coll.update_one({"_id": p["call_id"], "status": "ordered", "position_id": p["_id"]}, {"$set": upd})
    if "next_call" in upd:
        await _give_back(p["channel"], c)
    await _event("void", position_id=p["_id"], reason=why[:240], call_status=upd["status"])
    logger.error("[telegram_live] %s %s: no position: %s", p["call_id"], p["contract"]["tradingsymbol"], why)


async def _book_close(p: dict, basis: str, reason: str | None = None) -> None:
    fills = p.get("exit_fills") or []
    q = sum(int(f["qty"]) for f in fills)
    px = sum(float(f["price"]) * int(f["qty"]) for f in fills) / q if q else float(p.get("ltp") or 0.0)
    entry, qty = float(p["entry_price"]), int(p["qty"])
    gross = round((px - entry) * qty, 2)
    try:
        ch = contracts.charges(p["contract"]["exchange"], entry, [(float(f["price"]), int(f["qty"])) for f in fills], qty)
    except Exception:  # noqa: BLE001 - the trade is booked in any case
        logger.exception("[telegram_live] charges failed")
        ch = {"total": 0.0, "breakdown": {"error": "could not be worked out"}}
    net = round(gross - float(ch["total"]), 2)
    await _save(p, status="CLOSED", qty_open=0, exit_price=round(px, 2), exit_basis=basis,
                exit_reason=reason or p.get("exit_reason") or "closed", unrealized_pnl=0.0, booked_pnl=gross,
                gross_pnl=gross, fees=round(float(ch["total"]), 2), fee_breakdown=ch.get("breakdown"), realized_pnl=net,
                closed_at=_now(), closed_on=_today())
    await _event("closed", position_id=p["_id"], price=round(px, 2), reason=p["exit_reason"], net=net)
    logger.warning("[telegram_live] CLOSED %s %s x%s @%.2f (%s): net %.2f", p["channel"], p["contract"]["tradingsymbol"],
                   qty, px, p["exit_reason"], net)


async def _position_book() -> list[dict]:
    if _book["rows"] is not None and _mono() - _book["at"] < BOOK_FRESH_S:
        return _book["rows"]
    if _mono() - _book["bad_at"] < BOOK_FRESH_S:  # it did not answer a moment ago: not asked twice in one tick
        raise TelegramLiveError(_book["why"])
    _book["tried"] = _mono()
    try:
        rows = list(await _ask(angel_client.broker_positions(), BOOK_WAIT_S / 2 if _blind else BOOK_WAIT_S) or [])
        if not rows:
            raise TelegramLiveError("it came back empty")
    except Exception as exc:
        _book.update(bad_at=_mono(), why=(str(exc) or type(exc).__name__)[:160])
        raise
    _book.update(at=_mono(), rows=rows)
    return rows


def _sold_elsewhere(trades: list[dict], ts: str, known: set[str], booked: dict[str, int], after: str) -> list[dict]:
    """The day's sales of a contract that no desk of the app sent, from the time `after` on (HH:MM:SS, Indian time), the
    newest first: order id, price, and the quantity that this desk has not `booked` for it yet."""
    rows, booked = [], dict(booked)
    for t in trades:
        oid, at = str(t.get("orderid") or ""), str(t.get("filltime") or "")
        if (str(t.get("tradingsymbol") or "") == ts and str(t.get("transactiontype") or "").upper() == "SELL" and oid not in known
                and not (len(at) == 8 and at < after)):
            rows.append({"id": oid, "at": at, "qty": int(float(t.get("fillsize") or 0)), "price": float(t.get("fillprice") or 0)})
    rows.sort(key=lambda r: r["at"])
    for r in rows:                                # what is booked already comes off the oldest fills of its order
        k = min(r["qty"], booked.get(r["id"], 0))
        r["qty"] -= k
        booked[r["id"]] = booked.get(r["id"], 0) - k
    return [r for r in reversed(rows) if r["qty"] > 0]


async def _book_elsewhere(group: list[dict], sales: list[dict], take: int, out: dict) -> None:
    """`take` of these positions was sold outside this desk: booked at the newest of those sales, the oldest position first."""
    for p in sorted(group, key=lambda p: (_aware(p["opened_at"]), p["_id"])):
        k = min(take, int(p["qty_open"]))
        if k <= 0:
            break
        take, rest, of, value = take - k, k, [], 0.0
        for r in sales:
            n = min(rest, r["qty"])
            if n:
                r["qty"], rest, value = r["qty"] - n, rest - n, value + n * r["price"]
                of.append({"id": r["id"], "qty": n})
        px = round(value / k, 2)
        fills = [*(p.get("exit_fills") or []), {"qty": k, "price": px, "order_id": "broker", "of": of, "at": _now(),
                                                "reason": "broker_squared_off"}]
        await _save(p, exit_fills=fills, qty_open=int(p["qty_open"]) - k,
                    parts=_sell_parts(p["parts"], list(range(len(p["parts"])))[::-1], k, px),
                    booked_pnl=_booked({**p, "exit_fills": fills}), reconcile_status="ok", reconcile_note=None)
        await _event("sold_elsewhere", position_id=p["_id"], qty=k, price=px)
        if int(p["qty_open"]) <= 0:
            await _book_close(p, basis=f"Angel's own closing fills ({k} qty)", reason="broker_squared_off")
            out["closed_by_broker"] += 1


async def _reconcile_broker(force: bool = False) -> dict:
    """Bring OPEN positions in line with Angel's own position book. Never sends an order.

    `odd`: contracts where the last readable book shows less than this desk holds; no sale goes out for them. `reserved`:
    for contracts with a working order, what other sales of them may still take out of the account; `free`: what the
    desks hold without the orders that are working."""
    global _broker_at
    live = await _live_positions()
    rows = [p for p in live if p["status"] == "OPEN" and not p.get("exit_working") and int(p.get("qty_open") or 0) > 0]
    if not rows:
        _odd.clear()
        _part.clear()
        return {"checked": 0}
    look = force or _odd or any(_mono() - t >= PART_CONFIRM_S for t in _part.values())
    if not look and _mono() - _broker_at < BROKER_CHECK_S:
        return {"checked": 0, "throttled": True}
    out: dict = {"checked": len(rows), "closed_by_broker": 0, "mismatch": 0, "odd": []}
    try:
        book = await _position_book()
    except Exception as exc:  # noqa: BLE001 - what the last good look showed still counts
        if not force:
            _broker_at = _mono()
        return {**out, "odd": list(_odd), "error": f"position book unavailable: {exc}"[:200]}
    _broker_at = _mono()
    _blind.clear()
    theirs, busy, their_ids = await _other_desk()
    reserved = {ts: max(theirs.get(ts, 0), 0) for ts in busy}
    free = {ts: max(q, 0) for ts, q in theirs.items() if ts not in busy}
    for p in live:
        ts = p["contract"]["tradingsymbol"]
        if p["status"] == "PENDING" or p.get("exit_working"):
            x = (p.get("exit_orders") or [{}])[-1] if p.get("exit_working") else {}
            reserved[ts] = reserved.get(ts, max(theirs.get(ts, 0), 0)) + int(x.get("qty") or 0) - int(x.get("filled") or 0)
        else:
            free[ts] = free.get(ts, 0) + int(p.get("qty_open") or 0)
    net: dict[str, int] = {}
    for b in book:
        if str(b.get("producttype") or "").upper() in ("INTRADAY", "MIS"):
            ts = str(b.get("tradingsymbol") or "")
            net[ts] = net.get(ts, 0) + int(float(b.get("netqty") or 0))
    out.update(net=net, reserved=reserved, free=free)
    ours: dict[str, list[dict]] = {}
    for p in rows:
        ours.setdefault(p["contract"]["tradingsymbol"], []).append(p)
    for since in (_odd, _part):
        for ts in [k for k in since if k not in ours]:
            since.pop(ts)
    trades = None
    for ts, group in ours.items():
        if ts in reserved:                        # an order is working in it: looked at again when that is done
            _odd.pop(ts, None)
            _part.pop(ts, None)
            continue
        if ts not in net:
            continue
        have, mine, other = net[ts], sum(int(p["qty_open"]) for p in group), theirs.get(ts, 0)
        # What of this desk's lots was sold outside the app, by hand or by Angel itself? Whose lots it was nobody can say. As long
        # as Option Live's are all there, they were this desk's. Else this desk keeps what is left: Option Live does not sell then.
        gone, less = mine + other - have if have >= other else mine - have, have < mine
        if gone > 0:
            (_part if less else _odd).pop(ts, None)
            lasts = _mono() - (_odd if less else _part).setdefault(ts, _mono())
            if less and lasts < ODD_CONFIRM_S and not any(p.get("reconcile_status") == "mismatch" for p in group):
                out["odd"].append(ts)             # Angel's book may only be late: looked at again on the next tick
                continue
            if not less and lasts < PART_CONFIRM_S:
                continue                          # there is enough for this desk: its sales go on meanwhile
            if trades is None:
                try:
                    trades = list(await _ask(angel_client.trade_book()) or [])
                except Exception:  # noqa: BLE001
                    trades = []
            today = [p async for p in positions_coll.find({"opened_on": _today()})]
            booked: dict[str, int] = {}
            for o in [o for p in today for f in p.get("exit_fills") or [] for o in f.get("of") or []]:
                booked[o["id"]] = booked.get(o["id"], 0) + int(o["qty"])
            first = min(_aware(p["entry"]["placed_at"]) for p in group).astimezone(IST).strftime("%H:%M:%S")
            sales = _sold_elsewhere(trades, ts, _order_ids(today) | their_ids, booked, first)
            if sum(r["qty"] for r in sales) >= gone:
                await _book_elsewhere(group, sales, gone, out)
                _odd.pop(ts, None)
                _part.pop(ts, None)
                continue
            if less:
                why = (f"Angel shows {have:+d}, this desk {mine:+d}" + (f", Option Live {other:+d}" if other else "")
                       + f" in {ts}; its trade book shows no sale for it")
                for p in group:
                    if p.get("reconcile_status") != "mismatch":
                        await _event("mismatch", position_id=p["_id"], note=why)
                    await _save(p, reconcile_status="mismatch", reconcile_note=why)
                    out["mismatch"] += 1
                continue
            _part[ts] = _mono()                   # no such sale: looked for again after a while
        else:
            _part.pop(ts, None)
        _odd.pop(ts, None)                        # there is enough for this desk
        more = have - mine - other
        note = f"the account holds {more} more in {ts} than the app's desks: bought by hand?" if more > 0 else None
        for p in group:
            if p.get("reconcile_status") == "mismatch" or p.get("reconcile_note") != note:
                await _save(p, reconcile_status="ok", reconcile_note=note)
    return out


def full_exit(p: dict, price: float | None, hhmm: str) -> str | None:
    """Why everything that is left must be sold now."""
    if p.get("close_requested"):
        return "manual"
    if p.get("channel_exit"):
        return "channel_exit"
    if hhmm >= SQUARE_OFF_HHMM:
        return "square_off"
    if price and p.get("stop") and price <= float(p["stop"]):
        return "stop"
    return None


async def _manage(quotes: dict) -> dict:
    """The exits. A target that was touched, and a reason to sell everything, stay decided until it is sold."""
    out: dict = {"exits_sent": 0, "held": []}
    due: list[str] = []
    for p in await _live_positions():
        try:
            if p["status"] == "OPEN" and not p.get("exit_working") and int(p.get("qty_open") or 0) > 0 and await _exit_due(p, quotes, out):
                due.append(p["_id"])
        except Exception:  # noqa: BLE001 - one position never stops the others
            logger.exception("[telegram_live] the exit of %s could not be worked out", p.get("_id"))
            out["held"].append(f"{p.get('_id')}: its record is damaged; close it in the Angel app")
    for since in (_blind, _behind):
        for k in [k for k in since if k not in due]:
            since.pop(k)
    if not due:
        return out
    # Angel's own book first, before any sale: selling an option the account no longer holds would open a short.
    out["broker"] = await _reconcile_broker(force=True)
    fresh = {q["_id"]: q for q in await _live_positions()}
    for pid in due:
        p = fresh.get(pid)
        if (not p or p["status"] != "OPEN" or p.get("exit_working") or int(p.get("qty_open") or 0) <= 0
                or p.get("reconcile_status") == "mismatch"):
            continue
        try:
            await _sell(p, quotes, out)
        except Exception:  # noqa: BLE001
            logger.exception("[telegram_live] the sale of %s failed", pid)
            out["held"].append(f"{p['contract']['tradingsymbol']}: its sale failed; tried again at once")
    return out


async def _exit_due(p: dict, quotes: dict, out: dict) -> bool:
    """Writes down what is decided for this position, and says whether something of it is to be sold now."""
    now, hhmm, ts = _now(), _hhmm(), p["contract"]["tradingsymbol"]
    if p.get("reconcile_status") == "mismatch":
        out["held"].append(f"{ts}: does not agree with Angel's position book; no automatic exit")
        return False
    price = live_price(quotes.get(_qkey(p["contract"])))
    if not p.get("exit_all"):
        why = full_exit(p, price, hhmm)
        if why:
            await _save(p, exit_all=why, exit_decided_at=now)
            await _event("exit_decided", position_id=p["_id"], reason=why, price=price)
        elif price:
            hit = [i for i, x in enumerate(p["parts"]) if not x["due"] and x["sold_qty"] < x["qty"] and price >= x["target"]]
            if hit:
                parts = [{**x, "due": x["due"] or i in hit} for i, x in enumerate(p["parts"])]
                await _save(p, parts=parts)
                await _event("target_touched", position_id=p["_id"], price=price, targets=[parts[i]["target"] for i in hit])
    if not p.get("exit_all") and not any(x["due"] and x["sold_qty"] < x["qty"] for x in p["parts"]):
        return False
    if hhmm >= EXIT_LAST_HHMM:
        out["held"].append(f"{ts}: after {EXIT_LAST_HHMM}, Angel's own 15:20 square-off closes it")
        return False
    nxt = _aware(p.get("next_exit_at"))
    return not (nxt and now < nxt)


async def _open_sale(ts: str) -> int | None:
    """How much of this contract the open orders in Angel's order book still sell. None when it cannot be read: then the
    position book alone counts."""
    try:
        book = list(await _ask(angel_client.order_book(), BOOK_WAIT_S) or [])
    except Exception:  # noqa: BLE001
        return None
    return sum(int(float(o.get("quantity") or 0)) - _ob(o)[1] for o in book if str(o.get("tradingsymbol") or "") == ts
               and str(o.get("transactiontype") or "").upper() == "SELL" and _ob(o)[0] not in TERMINAL)


async def _sell(p: dict, quotes: dict, out: dict) -> None:
    """One exit order, when Angel's position book allows it."""
    ts, tick_size, broker = p["contract"]["tradingsymbol"], p["contract"]["tick_size"], out["broker"]
    if ts in broker["odd"]:
        out["held"].append(f"{ts}: Angel's position book shows less than this desk holds; looked at again at once")
        return
    if broker.get("error") and _mono() - _blind.setdefault(p["_id"], _book["tried"]) < BLIND_S:
        out["held"].append(f"{ts}: Angel's position book cannot be read; tried again at once")
        return
    open_qty = int(p["qty_open"])
    idx = [i for i, x in enumerate(p["parts"]) if x["due"] and x["sold_qty"] < x["qty"]]
    qty = open_qty if p.get("exit_all") else min(open_qty, sum(p["parts"][i]["qty"] - p["parts"][i]["sold_qty"] for i in idx))
    have, reserved, free = (broker.get("net") or {}).get(ts), broker.setdefault("reserved", {}), broker.setdefault("free", {})
    if ts in reserved and have is not None and have < qty + reserved[ts]:
        # Another sale of this contract is under way. Is all of it accounted for? Then Angel shows, at two looks, exactly the free
        # part and what the open orders still sell.
        less, (since, was) = have < free.get(ts, 0), _behind.get(p["_id"], (0.0, None))
        if less:
            _behind.pop(p["_id"], None)
            _odd.setdefault(ts, _mono())          # no sale either when the next look at the book fails
        elif was != have:
            _behind[p["_id"]] = (_mono(), have)
        elif _mono() - since >= TWO_LOOKS_S:
            left = await _open_sale(ts)
            if left is None or have == free.get(ts, 0) + left:
                have = None
        if have is not None:
            out["held"].append(f"{ts}: another sale of it is still open, and Angel holds {have}; looked at again at once")
            return
    _behind.pop(p["_id"], None)
    reason = p.get("exit_all") or "target"
    pad = min(EXIT_PAD_MAX, EXIT_PAD + EXIT_PAD_STEP * int(p.get("exit_misses") or 0))
    limit = exit_limit(quotes.get(_qkey(p["contract"])), tick_size, pad)
    if limit is None:                             # no price now: the last one this desk saw, and a little lower
        limit = exit_limit({"ltp": p.get("ltp") or p["entry_price"]}, tick_size, min(EXIT_PAD_MAX, pad + 0.05))
    rec = _new_order("SELL", qty, limit, reason=reason, parts=idx)
    before = list(p.get("exit_orders") or [])
    mine = {"exit_orders": [*before, rec], "exit_working": True, "exit_reason": reason, "updated_at": _now(),
            "exit_attempts": int(p.get("exit_attempts") or 0) + 1}
    res = await positions_coll.update_one(        # written first, then sent; only one caller can win this
        {"_id": p["_id"], "status": "OPEN", "qty_open": open_qty, "exit_working": {"$ne": True}}, {"$set": mine})
    if res.modified_count != 1:
        return
    p.update(mine)
    reserved[ts] = reserved.get(ts, 0) + qty
    rec = await _send(p["contract"], dict(rec), f"exit ({reason})", p["_id"])
    upd: dict = {"exit_orders": [*before, rec], "exit_working": rec["state"] != "rejected"}
    if rec["state"] == "rejected":
        upd.update(exit_rejects=int(p.get("exit_rejects") or 0) + 1, last_exit_error=rec["error"],
                   exit_misses=int(p.get("exit_misses") or 0) + 1, next_exit_at=_now() + timedelta(seconds=EXIT_RETRY_S))
    await _save(p, **upd)
    out["exits_sent"] += 1


async def _mark(rows: list[dict], quotes: dict) -> None:
    """Live price and P&L on every open position, for the page."""
    for p in rows:
        price = live_price(quotes.get(_qkey(p["contract"])))
        if not price:
            continue
        at = _aware(p.get("ltp_at"))
        if p.get("ltp") == price and at and (_now() - at).total_seconds() < 10:
            continue
        await _save(p, ltp=price, ltp_at=_now(), booked_pnl=_booked(p),
                    unrealized_pnl=round((price - float(p["entry_price"])) * int(p["qty_open"]), 2))


async def _prepare(st: dict) -> list[dict]:
    """The waiting calls that may be bought now, each with the contracts to look at."""
    today, hhmm = _today(), _hhmm()
    plan = []
    for c in sorted([c async for c in calls_coll.find({"status": "waiting"})], key=lambda c: (_aware(c["posted_at"]), c["_id"])):
        if c["day"] != today:
            await _finish(c, "missed", "its price did not come on its own day")
        elif not st[c["channel"]]["on"]:
            await _finish(c, "off", "the channel was switched off before its price came")
        elif st[c["channel"]]["on_since"] and _aware(c["posted_at"]) < st[c["channel"]]["on_since"]:
            await _finish(c, "off", "posted before the channel was switched on: no order")
        elif hhmm >= ENTRY_CUTOFF_HHMM:
            await _finish(c, "missed", f"its price did not come until 3:00 PM ({c['reason']})" if c.get("reason")
                          else "its price did not come until 3:00 PM")
        elif hhmm < SESSION[0]:
            await _hold(c, "waits for the market to open at 9:15 AM")
        elif not (_read.get(c["channel"]) or {}).get("at"):
            await _hold(c, "the channel was not read yet since the app's start")
        elif _gone.get(c["_id"]) or (c["channel"], c["post_id"]) in _back:
            await _hold(c, "its post is missing or shown with an earlier text right now: looked at again at once")
        elif c.get("contract"):
            plan.append({"c": c, "rows": [c["contract"]]})
        elif not contracts.status()["ok"]:
            await _hold(c, "Angel's contract list of today is not loaded yet")
        else:
            rows, why, loose = contracts.candidates(c["call"], today)
            if rows:
                c["loose"] = loose
                plan.append({"c": c, "rows": rows})
            else:
                await _finish(c, "refused", why or "no such contract", again="new")
                await _give_back(c["channel"], c)
    return plan


async def _take_entries(plan: list[dict], quotes: dict, st: dict) -> dict:
    out: dict = {"opened": 0, "notes": [], "spent": 0.0}
    for it in plan:
        try:
            await _take_entry(it, quotes, st[it["c"]["channel"]]["lots"], out)
        except Exception:  # noqa: BLE001 - one call never stops the others
            logger.exception("[telegram_live] the call %s could not be worked on", it["c"]["_id"])
    return out


async def _take_entry(it: dict, quotes: dict, lots: int, out: dict) -> None:
    c, call = it["c"], it["c"]["call"]
    name = f"{BY_KEY[c['channel']].title}: {call['underlying']} {call['strike']:g} {call['option_type']}"
    px = [entry_price(quotes.get(_qkey(k))) for k in it["rows"]]
    k = choose(call, px)
    if k is None:
        await _hold(c, "its price is far from the call's; waits for the price of the next expiry" if px[0]
                    else "no live price from Angel yet: no trade today and no close buyer and seller in its order book")
        return
    con, p = it["rows"][k], float(px[k])
    q = quotes[_qkey(con)]
    if not c.get("contract"):
        if not fits(call, p, c.get("loose")):
            await _finish(c, "refused", f"{con['tradingsymbol']} costs {_rs(p)} now, the call says {_rs(level(call))}: "
                                        "another contract is meant, or it is a typing mistake", again="new")
            await _give_back(c["channel"], c)
            return
        c.update(contract=con)
        await calls_coll.update_one(_still(c), {"$set": {"contract": con, "shown": con, "loose": bool(c.get("loose")),
                                                        "first_price": p}})
    first = (_now() - max(_aware(c["posted_at"]), _opening())).total_seconds() <= FIRST_LOOK_S
    do, why = entry_check(call, p, first)
    if do == "missed":
        await _finish(c, "missed", why, again="price", price=p)
        return
    if do == "wait":
        await _hold(c, why, p)
        return
    cap, ask = entry_cap(call), float(q["ask"])
    if ask > cap:
        await _hold(c, f"the offer is above {_rs(round(cap, 2))}: waits", p)
        return
    limit = _tick_round(min(ask * (1 + ENTRY_PAD), cap), con["tick_size"], up=False)
    qty = lots * int(con["lot_size"])
    if con.get("freeze_qty") and qty > int(con["freeze_qty"]):
        await _finish(c, "refused", f"{lots} lots are more than the exchange takes in one order ({con['freeze_qty']})")
        return
    nxt = _aware(c.get("next_try_at"))
    if nxt and _now() < nxt:
        return
    exact = {**call, "expiry": {"date": con["expiry"]}, "answer_stop": c.get("answer_stop")}
    repeat = await _room(c["channel"], exact, c["_id"], c["post_id"])
    if repeat:                                    # once more with the contract itself: two posts can name one contract in two ways
        await _finish(c, "refused", repeat, again="other")
        return
    now = await calls_coll.find_one(_still(c))
    if now is None:
        return
    call["stop"] = exact.get("stop") or now["call"].get("stop")
    funds = await account_funds(force=True)
    cost = round(limit * qty, 2)
    free = funds["available"] - out["spent"]      # less the orders sent before this one in the same tick
    if not funds["ok"] or cost > free:
        why = (f"needs about Rs {cost:,.0f} for {lots} lot{'s' if lots > 1 else ''}, Angel shows Rs {free:,.0f} free"
               if funds["ok"] else "Angel's funds could not be read")
        await _hold(c, why, p, next_try_at=_now() + timedelta(seconds=MONEY_RETRY_S if funds["ok"] else TICK_S))
        out["notes"].append(f"Waiting: {name}: {why}.")
        return
    if await _buy(c, con, q, limit, lots, qty, {"premium": cost, "available": round(free, 2)}):
        out["spent"] += cost
        out["opened"] += 1
        out["notes"].append(f"REAL BUY {qty} {con['tradingsymbol']} at limit {limit} ({name}).")


async def _buy(c: dict, con: dict, q: dict, limit: float, lots: int, qty: int, money: dict) -> bool:
    """Claim the call, write the position with its order's tag, then send the order. In this order, always."""
    pos_id, now = "TL-" + uuid4().hex[:12], _now()
    res = await calls_coll.update_one(_still(c), {"$set": {
        "status": "ordered", "position_id": pos_id, "reason": None, "decided_at": now, "tries": int(c.get("tries") or 0) + 1}})
    if res.modified_count != 1:
        return False
    mine = {"_id": c["_id"], "position_id": pos_id}
    try:
        s, stop = (await settings_map())[c["channel"]], None       # the last look before the order
        if not s["on"] or s["on_since"] and _aware(c["posted_at"]) < s["on_since"]:
            stop = {"status": "off", "reason": "the channel was switched off just before the order"}
        elif _hhmm() >= ENTRY_CUTOFF_HHMM:
            stop = {"status": "missed", "reason": "its price came at 3:00 PM: too late for a trade of today"}
        if stop:
            await calls_coll.update_one(mine, {"$set": {**stop, "position_id": None}})
            return False
        call = c["call"]
        rec = _new_order("BUY", qty, limit)
        pos = {
            "_id": pos_id, "channel": c["channel"], "call_id": c["_id"], "post_id": c["post_id"],
            "posted_at": c["posted_at"], "seen_at": c["seen_at"], "underlying": con["underlying"], "contract": con,
            "call": {"ek": call["ek"], "entry": call["entry"], "targets": call["targets"], "stop": call.get("stop"),
                     "text": c.get("text")},
            "stop": call.get("stop"), "stop_source": "call" if call.get("stop") else None, "stop_post": 0,
            "leg": "BUY", "lots": lots, "qty": qty, "qty_open": 0, "parts": _parts(lots, call["targets"], con["lot_size"]),
            "entry": rec, "entry_quote": {k: q.get(k) for k in ("ltp", "bid", "ask", "bid_qty", "ask_qty")},
            "money_check": money, "exit_orders": [], "exit_fills": [], "exit_working": False, "exit_attempts": 0,
            "exit_misses": 0, "status": "PENDING", "opened_on": _today(), "opened_at": now, "updated_at": now,
        }
        await positions_coll.insert_one(pos)
    except Exception:  # noqa: BLE001 - nothing was sent: the call is given up rather than ordered without a record
        logger.exception("[telegram_live] the position could not be written: no order sent")
        await calls_coll.update_one(mine, {"$set": {"status": "refused", "position_id": None,
                                                   "reason": "the position could not be written down: no order was sent"}})
        return False
    rec = await _send(con, dict(rec), "entry", pos_id)
    if rec["state"] == "rejected":
        await _void(pos, rec, f"Angel refused the order: {rec['error']}", final=True)
        return False
    await _save(pos, entry=rec)
    return True


async def _close_stale() -> int:
    """Positions of an EARLIER day. Angel squared them off at 15:20 that day, so an exit order now would open a new short.
    They are closed in the books only, at the last price this desk saw, marked for the contract note."""
    today, n = _today(), 0
    for p in await _live_positions():
        if not p.get("opened_on") or p["opened_on"] >= today:
            continue
        n += 1
        if p["status"] == "PENDING":
            await _void(p, dict(p["entry"]), f"its order was still open at the end of {p['opened_on']}", final=True)
            continue
        last, left = float(p.get("ltp") or p["entry_price"]), int(p.get("qty_open") or 0)
        await _save(p, exit_fills=[*(p.get("exit_fills") or []), {"qty": left, "price": round(last, 2), "order_id": "estimate",
                                                                 "at": _now(), "reason": "broker_squared_off"}],
                    parts=_sell_parts(p["parts"], [], left, last), exit_working=False, reconcile_status="needs_contract_note",
                    reconcile_note=f"still open in this desk's books after {p['opened_on']}: Angel closes INTRADAY positions "
                                   "at 15:20 itself. Priced at the last price this desk saw; check Angel's contract note")
        await _book_close(p, basis="estimated: the last price this desk saw (no order sent)", reason="broker_squared_off")
    return n


async def tick(entries: bool = True, note: str | None = None) -> dict:
    """One pass: working orders, Angel's position book, live prices, exits, then new entries."""
    async with _lock:
        out: dict = {"at": _iso(_now())}
        for p in await _live_positions():
            if p["status"] == "OPEN" and int(p.get("qty_open") or 0) <= 0 and not p.get("exit_working"):
                # all sold, but the process ended before the trade was booked
                await _book_close(p, basis="Angel's fills of this desk's exit orders", reason=(p.get("exit_fills") or [{}])[-1].get("reason"))
        stale = await _close_stale()
        if stale:
            out["stale_closed"] = stale
        live = await _live_positions()
        if live:
            out["orders"] = await _sync_orders(live)
            out["broker"] = await _reconcile_broker()
            live = await _live_positions()
        st = await settings_map()
        entries = entries and SESSION[0] <= _hhmm() <= SESSION[1]
        plan = await _prepare(st) if entries else []
        opn = [p for p in live if p["status"] == "OPEN"]
        rows = [p["contract"] for p in opn] + [k for i in plan for k in i["rows"]]
        quotes: dict = {}
        if rows:
            quotes, missing = await _quotes(rows)
            if missing:
                out["quotes_error"] = missing
        if opn:
            await _mark(opn, quotes)
            out["manage"] = await _manage(quotes)
        out["entries"] = await _take_entries(plan, quotes, st) if plan else {"opened": 0, "notes": []}
        if note:
            out["entries"]["notes"].append(note)
        if out.get("quotes_error"):
            out["entries"]["notes"].append(f"Angel's prices could not be read: {out['quotes_error']}")
        _last_tick.clear()
        _last_tick.update(out)
        return out


async def _loop_tick() -> dict:
    from app.services.desk_switches import entries_blocked
    if not entries_blocked():
        return await tick()
    await _drop_waiting("Main Control has this module switched off")
    return await tick(entries=False, note="Main Control has this module OFF: open positions are managed to their exits; "
                                          "no new entries.")


def _load_list() -> None:
    """Angel's contract list of the day, in the background: reading the channels does not wait for it."""
    if _jobs:
        return
    job = asyncio.create_task(contracts.refresh())
    _jobs.add(job)
    job.add_done_callback(_jobs.discard)


async def _read_loop() -> None:
    global _paused_at
    from app.services import desk_switches, market_calendar
    try:
        await contracts.ensure()
    except Exception:  # noqa: BLE001 - the list is loaded again in the morning
        logger.exception("[telegram_live] the stored contract list could not be read")
    kept = -1e9                                   # when a Main Control pause was written down last
    while True:
        try:
            now = _ist()
            hm = now.strftime("%H:%M")
            if _paused_at is None:                # after a restart: a pause before it still counts
                _paused_at = _aware((await state_coll.find_one({"_id": "paused"}) or {}).get("at")) or datetime.fromtimestamp(0, timezone.utc)
            if not contracts.status()["count"]:
                _load_list()                      # the first start: shows at once whether the list can be loaded here
            if market_calendar.is_trading_day(now):
                if LIST_HOURS[0] <= hm <= LIST_HOURS[1] and not contracts.status()["ok"]:
                    _load_list()
                if READ_HOURS[0] <= hm <= READ_HOURS[1]:
                    if await desk_switches.is_on(DESK):
                        await read_channels()
                    else:
                        _paused_at = _now()
                        if _mono() - kept > 15:
                            kept = _mono()
                            await state_coll.update_one({"_id": "paused"}, {"$set": {"at": _paused_at}}, upsert=True)
                        await _drop_waiting("Main Control has this module switched off")
                        if await open_count():
                            await read_channels()     # the channel's stop losses and exits still count
        except Exception:  # noqa: BLE001 - the loop must survive any one bad pass
            logger.exception("[telegram_live] reading failed")
            await asyncio.sleep(10)
        await asyncio.sleep(1)


async def _trade_loop() -> None:
    from app.services import market_calendar
    from app.services.desk_switches import gated
    while True:
        busy = False
        try:
            now = _ist()
            if market_calendar.is_trading_day(now) and SESSION[0] <= now.strftime("%H:%M") <= SESSION[1]:
                busy = bool(await open_count() or await calls_coll.count_documents({"status": "waiting"}))
                if busy:
                    await gated(DESK, _loop_tick)
        except Exception:  # noqa: BLE001
            logger.exception("[telegram_live] tick failed")
            await asyncio.sleep(5)
        try:
            await asyncio.wait_for(_wake.wait(), TICK_S if busy else IDLE_S)
        except asyncio.TimeoutError:
            pass
        _wake.clear()


async def loop() -> None:
    """Started from main.py: one task reads the channels, one trades. Main Control's gate is in both."""
    global _wake
    await asyncio.sleep(START_DELAY_S)
    _wake = asyncio.Event()
    logger.info("[telegram_live] loop started: %d channels", len(CHANNELS))
    await asyncio.gather(_read_loop(), _trade_loop())


async def ensure_indexes() -> None:
    try:
        await positions_coll.create_index([("status", 1), ("opened_on", 1)])
        await calls_coll.create_index([("status", 1)])
        await calls_coll.create_index([("day", -1), ("channel", 1)])
        await events_coll.create_index([("at", -1)])
    except Exception:  # noqa: BLE001 - a startup hook never raises
        logger.exception("[telegram_live] could not create indexes")


# ── the owner's controls ─────────────────────────────────────────────────────────────────────────────────────────


async def request_close(position_id: str) -> dict:
    async with _lock:
        p = await positions_coll.find_one({"_id": position_id}) or {}
        if p.get("status") == "VOID":             # its purchase was cancelled a moment ago: the call is not tried again
            c = await calls_coll.find_one({"_id": p.get("call_id")}) or {}
            if c.get("status") == "waiting":
                await _finish(c, "missed", "closed by hand before the order was filled")
                p = {"status": "done"}
            elif c.get("status") == "ordered":    # it is being tried again already
                p = await positions_coll.find_one({"_id": c.get("position_id")}) or {}
        if p.get("status") in LIVE:
            await _save(p, close_requested=True)
        elif p.get("status") != "done":
            raise TelegramLiveError("no open position with that id")
    await _event("close_requested", position_id=position_id)
    return await _act_now()


async def close_all(switch_off: bool = True) -> dict:
    """The owner's stop: every channel OFF (when asked) and every open position closed."""
    if switch_off:
        for c in CHANNELS:
            await settings_coll.update_one({"_id": c.key}, {"$set": {"on": False, "updated_at": _now()}}, upsert=True)
        await _drop_waiting("all channels were switched off")
    async with _lock:                             # a purchase that is on its way right now is in the books after this
        rows = await _live_positions()
        for p in rows:
            await _save(p, close_requested=True)
    n = len(rows)
    await _event("close_all", positions=n, switch_off=switch_off)
    return {**await _act_now(), "positions": n}


async def _act_now() -> dict:
    """Run the exits at once (in session), rather than on the next tick. Never takes entries."""
    if not SESSION[0] <= _hhmm() <= SESSION[1]:
        return {"ran": False, "note": "the market is closed"}
    res = await tick(entries=False)
    _poke()
    return {"ran": True, "manage": res.get("manage"), "orders": res.get("orders")}


# ── for the page ─────────────────────────────────────────────────────────────────────────────────────────────────


def _url(channel: str, post_id) -> str:
    return f"https://t.me/{channel}/{post_id}"


def _row(p: dict) -> dict:
    c, e = p.get("contract") or {}, p.get("entry") or {}
    ch = BY_KEY.get(p.get("channel"))
    return {
        "id": p["_id"], "channel": p.get("channel"), "channel_title": ch.title if ch else p.get("channel"),
        "post_id": p.get("post_id"), "post_url": _url(p.get("channel"), p.get("post_id")), "status": p.get("status"),
        "leg": "BUY", "tradingsymbol": c.get("tradingsymbol"), "exchange": c.get("exchange"),
        "underlying": p.get("underlying"), "expiry": c.get("expiry"), "strike": c.get("strike"),
        "option_type": c.get("option_type"), "lots": p.get("lots"), "lot_size": c.get("lot_size"), "qty": p.get("qty"),
        "qty_open": p.get("qty_open"), "call": p.get("call"), "stop": p.get("stop"), "stop_source": p.get("stop_source"),
        "stop_note": p.get("stop_note"),
        "parts": [{"target": x["target"], "lots": x["lots"], "qty": x["qty"], "sold": x["sold_qty"] >= x["qty"],
                   "price": x["price"]} for x in p.get("parts") or []],
        "entry_price": p.get("entry_price"), "entry_limit": e.get("limit"), "entry_order_id": e.get("order_id"),
        "entry_state": e.get("state"), "entry_status": e.get("status"), "exit_price": p.get("exit_price"),
        "exit_reason": p.get("exit_reason"), "exit_working": bool(p.get("exit_working")),
        "exit_attempts": p.get("exit_attempts") or 0, "last_exit_error": p.get("last_exit_error"),
        "exits": [{"at": _iso(f.get("at")), "qty": f["qty"], "price": f["price"], "reason": f.get("reason")}
                  for f in p.get("exit_fills") or []],
        "ltp": p.get("ltp"), "ltp_at": _iso(p.get("ltp_at")), "unrealized_pnl": p.get("unrealized_pnl"),
        "booked_pnl": p.get("booked_pnl"), "gross_pnl": p.get("gross_pnl"), "fees": p.get("fees"),
        "realized_pnl": p.get("realized_pnl"), "premium": p.get("premium"), "money_check": p.get("money_check"),
        "void_reason": p.get("void_reason"), "reconcile_status": p.get("reconcile_status"),
        "reconcile_note": p.get("reconcile_note"), "desk_note": p.get("desk_note"), "close_requested": bool(p.get("close_requested")),
        "posted_at": _iso(p.get("posted_at")), "seen_at": _iso(p.get("seen_at")), "opened_at": _iso(p.get("opened_at")),
        "filled_at": _iso(p.get("filled_at")), "closed_at": _iso(p.get("closed_at")), "opened_on": p.get("opened_on"),
        "closed_on": p.get("closed_on"),
    }


def _call_row(c: dict) -> dict:
    k, con = c.get("call") or {}, c.get("contract") or c.get("shown") or {}
    ch = BY_KEY.get(c.get("channel"))
    exp = k.get("expiry")
    return {
        "id": c["_id"], "channel": c.get("channel"), "channel_title": ch.title if ch else c.get("channel"),
        "post_id": c.get("post_id"), "post_url": _url(c.get("channel"), c.get("post_id")),
        "posted_at": _iso(c.get("posted_at")), "seen_at": _iso(c.get("seen_at")), "text": c.get("text"),
        "status": c.get("status"), "reason": c.get("reason"), "underlying": k.get("underlying"), "strike": k.get("strike"),
        "option_type": k.get("option_type"),
        "expiry": con.get("expiry") or (exp.get("date") or exp.get("month") if isinstance(exp, dict) else None),
        "tradingsymbol": con.get("tradingsymbol"), "ek": k.get("ek"), "entry": k.get("entry") or [],
        "targets": k.get("targets") or [], "stop": k.get("stop"), "notes": k.get("notes") or [],
        "last_price": c.get("last_price") or c.get("first_price"), "position_id": c.get("position_id"),
    }


async def positions(status: str | None = None, limit: int = 200) -> list[dict]:
    q: dict = {"open": {"status": {"$in": list(LIVE)}}, "closed": {"status": "CLOSED"},
               "void": {"status": "VOID"}}.get(status or "", {})
    return [_row(p) async for p in positions_coll.find(q).sort("opened_at", -1).limit(int(limit))]


async def calls(channel: str | None = None, limit: int = 100) -> list[dict]:
    q = {"channel": channel} if channel else {}
    return [_call_row(c) async for c in calls_coll.find(q).sort("posted_at", -1).limit(int(limit))]


async def daily(limit: int = 120) -> list[dict]:
    """Net P&L per day a real position closed, newest first, with each channel's share."""
    days: dict[str, dict] = {}
    async for p in positions_coll.find({"status": "CLOSED"}):
        d = p.get("closed_on")
        if not d:
            continue
        r = days.setdefault(d, {"date": d, "trades": 0, "wins": 0, "net_pnl": 0.0, "fees": 0.0, "by_channel": {}})
        net = float(p.get("realized_pnl") or 0.0)
        r["trades"] += 1
        r["wins"] += net > 0
        r["net_pnl"] = round(r["net_pnl"] + net, 2)
        r["fees"] = round(r["fees"] + float(p.get("fees") or 0.0), 2)
        r["by_channel"][str(p.get("channel"))] = round(r["by_channel"].get(str(p.get("channel")), 0.0) + net, 2)
    return sorted(days.values(), key=lambda r: r["date"], reverse=True)[:limit]


async def order_log(limit: int = 100) -> list[dict]:
    rows = []
    async for e in events_coll.find({}).sort("at", -1).limit(int(limit)):
        e.pop("_id", None)
        rows.append({k: _iso(v) if isinstance(v, datetime) else v for k, v in e.items()})
    return rows


async def _paper() -> dict:
    """Each channel's paper record in the Telegram signals module, to compare. {} when it is not there."""
    try:
        from app.services import telegram_live_paper
        return await telegram_live_paper.records()
    except Exception:  # noqa: BLE001
        logger.exception("[telegram_live] paper records unavailable")
        return {}


def _warn_position(p: dict) -> list[str]:
    name = f"{(p.get('contract') or {}).get('tradingsymbol')} ({BY_KEY[p['channel']].title})" if p.get("channel") in BY_KEY else p["_id"]
    out = [f"{name}: {p['desk_note']}."] if p.get("desk_note") else []
    if not _whole(p):
        return [f"{name}: its record is damaged, so this desk does not sell it: look at it in the Angel app."]
    if p.get("reconcile_status") == "mismatch":
        out.append(f"{name}: {p.get('reconcile_note')}. No automatic exit is sent for it: look at it in the Angel app.")
    if p["status"] == "PENDING" and p.get("entry") and _age(p["entry"], _now()) > ENTRY_WAIT_S + 90:
        out.append(f"{name}: its buy order has no answer from Angel for {_age(p['entry'], _now()) / 60:.0f} minutes.")
    if int(p.get("exit_rejects") or 0) >= 3:
        out.append(f"{name}: Angel rejected its sale {p['exit_rejects']} times ({p.get('last_exit_error')}). Tried again every "
                   f"{EXIT_RETRY_S:.0f} seconds; Angel closes it itself at 3:20 PM.")
    return out


async def summary() -> dict:
    from app.services import market_calendar
    from app.services.desk_switches import is_on
    st, today, now = await settings_map(), _today(), _ist()
    real = {c.key: {"trades": 0, "wins": 0, "net_pnl": 0.0, "fees": 0.0, "capital": 0.0, "days": set(), "today_net": 0.0,
                    "today_trades": 0, "open": 0, "unrealized": 0.0} for c in CHANNELS}
    open_rows, warnings = [], []
    async for p in positions_coll.find({"status": {"$in": ["CLOSED", *LIVE]}}):
        r = real.get(p.get("channel"))
        if p["status"] in LIVE:
            open_rows.append(_row(p))
            warnings += _warn_position(p)
        if r is None:
            continue
        r["capital"] += float(p.get("premium") or 0.0)
        if p["status"] in LIVE:
            r["open"] += 1
            r["unrealized"] += float(p.get("unrealized_pnl") or 0.0) + float(p.get("booked_pnl") or 0.0)
            continue
        net = float(p.get("realized_pnl") or 0.0)
        r["trades"] += 1
        r["wins"] += net > 0
        r["net_pnl"] += net
        r["fees"] += float(p.get("fees") or 0.0)
        r["days"].add(p.get("closed_on"))
        if p.get("closed_on") == today:
            r["today_net"] += net
            r["today_trades"] += 1
    todays = [_call_row(c) async for c in calls_coll.find({"day": today}).sort("posted_at", -1).limit(200)]
    account, seg, lst, paper = await account_funds(), await segments(), contracts.status(), await _paper()
    trading_day = bool(market_calendar.is_trading_day(now))
    hhmm = now.strftime("%H:%M")
    rows = []
    for c in CHANNELS:
        s, r, look = st[c.key], real[c.key], _read.get(c.key) or {}
        for k in ("net_pnl", "fees", "capital", "today_net", "unrealized"):
            r[k] = round(r[k], 2)
        r["days"] = len(r["days"])
        r["win_rate"] = round(r["wins"] / r["trades"] * 100, 1) if r["trades"] else None
        r["return_pct"] = round(r["net_pnl"] / r["capital"] * 100, 2) if r["capital"] else None
        rows.append({
            "channel": c.key, "title": c.title, "url": f"https://t.me/s/{c.key}", "about": c.about, "stop_note": c.stop_note,
            "on": s["on"], "lots": s["lots"], "max_lots": MAX_LOTS, "follow_exits": s["follow_exits"],
            "on_since": _iso(s["on_since"]), "setting_updated_at": _iso(s["updated_at"]),
            "read": {"ok": look.get("ok"), "at": _iso(look.get("at")), "error": look.get("error"),
                     "last_post_at": look.get("last_post_at"), "posts_today": len(_seen.get(c.key) or {}) if look.get("day") == today else 0,
                     "calls_today": sum(1 for x in todays if x["channel"] == c.key and x["entry"])},
            "real": r, "paper": paper.get(c.key),
        })
        bad = _aware(look.get("bad_since"))
        if s["on"] and bad and (_now() - bad).total_seconds() > 60:
            warnings.append(f"{c.title}: its Telegram page could not be read for {(_now() - bad).total_seconds() / 60:.0f} "
                            f"minutes ({look.get('error')}). New calls are not seen.")
    on = [x for x in rows if x["on"]]
    if on and trading_day and "08:30" <= hhmm <= ENTRY_CUTOFF_HHMM and not lst["ok"]:
        warnings.append(f"Angel's contract list of today is not loaded ({lst.get('error') or 'still loading'}): no call can be bought.")
    if on and seg["bse_fo"] is False:
        warnings.append("BSE F&O is not switched on in your Angel One account: SENSEX calls will be refused by Angel.")
    if on and not account["ok"]:
        warnings.append(f"Angel's funds could not be read ({account.get('error')}): nothing is bought until they can.")
    try:
        mc_on = await is_on(DESK)
    except Exception:  # noqa: BLE001
        mc_on = None
    totals = {k: round(sum(x["real"][f] for x in rows), 2) for k, f in
              (("net_pnl", "net_pnl"), ("today_net", "today_net"), ("trades", "trades"), ("wins", "wins"), ("unrealized", "unrealized"))}
    return {
        "desk": {"main_control_on": mc_on, "now_ist": now.isoformat(), "session": list(SESSION),
                 "in_session": trading_day and SESSION[0] <= hhmm <= SESSION[1], "trading_day": trading_day,
                 "entry_cutoff": ENTRY_CUTOFF_HHMM, "square_off": SQUARE_OFF_HHMM, "exit_last": EXIT_LAST_HHMM,
                 "order_type": ORDER_TYPE, "product": PRODUCT, "max_lots": MAX_LOTS, "max_above_pct": round(MAX_ABOVE * 100), "desk_stop_pct": round(DESK_STOP * 100),
                 "tick_s": TICK_S, "read_on_s": READ_ON_S, "read_off_s": READ_OFF_S,
                 "angel_configured": angel_client.configured(), "last_tick": _last_tick.get("at"),
                 "last_notes": (_last_tick.get("entries") or {}).get("notes") or [],
                 "held": (_last_tick.get("manage") or {}).get("held") or []},
        "account": account, "segments": seg, "contracts": lst, "channels": rows, "open_positions": open_rows,
        "calls": todays, "totals": {**totals, "open": len(open_rows), "on": len(on)}, "warnings": warnings,
    }
