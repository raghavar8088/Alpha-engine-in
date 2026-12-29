"""Indian Market Option Live Trading: AX-03 bought at the touch, and the fast exit (30 Dec 2026).

ALL OF IT IS OFF UNTIL THE OWNER SWITCHES IT ON, strategy by strategy. While nothing is on, this module reads its
settings once after the start and then sleeps, and option_live_engine does exactly what it did before.

WHY. The desk buys when the paper desk has written its trade. In the eleven real AX-03 trades of 14-29 Dec 2026 that was
86 to 741 seconds after the start of the entry minute (median 353): the paper desk needs the finished minute, its index
pass runs every 5 minutes, and the engine looks every 10 seconds.

THE RULE NEEDS NO CANDLE CLOSE. AX-03's own code (zc_india.ax03, run by yc_engine) rests two stop orders from 10:00 to
14:29 at the high and the low of 9:30-9:59. The first minute that reaches one is the entry; a minute that reaches both
gives no trade that day; one trade a day. So the entry is known at the touch. The touch is read in the running minute of
the index feed (index_intraday.feed), the very minute the paper desk is given when it is over: a price the paper desk
will not see does not count here either, and its trade gets the same minute, side, entry, stop, target and id.

MODES, the field `fast` of a strategy in option_live_settings:
  off      (default) nothing happens.
  shadow   the touch is written down with what would be bought (contract, bid and offer, limit, lots, money, how long it
           took), then the option's price 1, 3 and 10 seconds later, the paper desk's own record when it comes, and what
           the real copy paid. No order and no claim: the desk copies the paper trade as always.
  on       the touch is bought by the engine's own _take_entries, with every check it has: Main Control, the strategy's
           switch, lots, contract, price, drift, money. Asked for with the words REAL MONEY, like the strategy's switch.
The field `fast_exit` (default False): an exit order that is not filled is cancelled and priced again after about
2 seconds instead of 20 to 34, and the desk looks at once when the live index stands at a position's stop or target.
Every new try goes 2% further under the bid (EXIT_PAD_STEP), so 15% is reached after about 12 seconds, not 3 minutes.
With either field on, a fill is seen after about a second instead of ten.

ONE SIGNAL IS BOUGHT ONCE. An entry at the touch carries the id the paper desk will give the trade, and before the order
two claims are written: "copy|<id>", the one the copy itself uses, and "early|<book>|<day>" for the case that the paper
desk ends up with another minute. A claim made by the copy first stops the entry here. A refusal here (no money, no
price) claims nothing, so the paper desk's record is still copied when it comes.

IT STANDS ASIDE, says why, and leaves the signal to the copy, when the index price is older than MAX_PRICE_AGE_S, when a
minute of the day's range or since 10:00 is missing, when the feed came back within the minute, when the level was reached
while nobody watched (a restart), and when both levels were reached in one minute. (On the exchange's own minutes that
last case is on none of the 2,683 days since 2016; after an interruption the feed's minutes can show it.)

EXITS. This module never sends an exit order. It cancels one that waits, and calls the engine's tick; the engine sends the
next one only when Angel's order book says the last is finished, for the quantity that is still open after its fills,
and after asking Angel's own position book, as for every exit. Angel's limits (its documentation, read 30 Dec 2026): 1
order book a second, 9 order requests a second and 1,000 an hour, hence LOOK_GAP_S and MAX_CANCELS.

Collection: option_live_fast, one document a strategy and day.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.core.db import db
from app.services import option_live_engine as engine

logger = logging.getLogger("option_live_fast")

fast_coll = db["option_live_fast"]
MODES = ("off", "shadow", "on")
RULES = {"AX-03|NIFTY": "NIFTY"}        # strategy -> the index it watches; only this rule is built

# AX-03's numbers, from its own code (zc_india.ax03 and ax03_x, yt_markets.COSTS). Minutes of the day, IST.
RANGE_FROM, ORDERS_FROM, ORDERS_TO = 9 * 60 + 30, 10 * 60, 14 * 60 + 30
SLIP, TARGET = 1.0, 25.0

START_DELAY_S = 20.0                    # the engine's own loop starts after 60 s
SETTINGS_EVERY_S = 60.0                 # while something is on; a change on the page is seen at once
POLL_S = 0.1
MAX_PRICE_AGE_S = 1.0                   # an older index price buys nothing
MAX_TOUCH_AGE_S = 5.0                   # nor does a touch seen longer ago
RANGE_SETTLE_S = 3.0                    # the feed closes the minute 9:59 within a second or so
BUY_TRIES, RETRY_S = 3, 0.7             # only while Angel's quotes or funds cannot be read; nothing is claimed then
AFTER_S = (1.0, 3.0, 10.0)
PAPER_EVERY_S = 5.0

LOOK_S = 0.6                            # an exit order's first look; nearly every order is filled by then
REPRICE_S = 1.2                         # still open: cancelled
SETTLE_S = 0.4                          # after a cancel, before the order is looked at again
LOOK_GAP_S = 1.05                       # between two looks
RECANCEL_S = 3.0                        # still open this long after a cancel: the cancel did not get through
MAX_CANCELS = 15                        # a position; after that the engine's own rhythm, so an exit can never be locked
#                                         out by Angel's 1,000 order requests an hour
MAX_LOOKS = 120
NO_CANCEL_FROM = "15:17"                # the engine sends no exit order from 15:18 on: the last one is left to work
ENTRY_LOOK_UNTIL_S = 10.0               # after this the engine's 10 s tick is as good

_modes: dict[str, dict] = {}            # strategy -> {"fast", "fast_exit"}; empty = all off
_modes_at = -1e9
_changed = asyncio.Event()
_watches: dict[str, "Watch"] = {}
_orders: dict[str, dict] = {}           # position -> what this module did about its orders
_rows: dict = {"at": -1e9, "rows": []}
_days: dict[str, bool] = {}
_said: dict[str, float] = {}
_TASKS: set = set()


# ── the rule ──────────────────────────────────────────────────────────────────────────────────────────────────────


def touched(o: float, h: float, l: float, c: float, hi: float, lo: float) -> int | None:  # noqa: E741
    """Which of the two resting orders a minute sets off: 1 the buy at `hi`, -1 the sale at `lo`, 0 both, None neither."""
    up, down = max(o, h, c) >= hi, min(o, l, c) <= lo
    if up and down:
        return 0
    return 1 if up else (-1 if down else None)


def read_minutes(closed: dict, day0: int, upto: int, running: int | None = None) -> dict:
    """The levels and the first touch on the finished minutes {start: (o, h, l, c, ...)} before `upto`. `running` = the
    start of a minute that is not finished and so not missing. `missing` counts the holes before the first touch."""
    rng = [closed.get(day0 + 60 * m) for m in range(RANGE_FROM, ORDERS_FROM)]
    out = {"hi": None, "lo": None, "range_missing": sum(1 for b in rng if b is None), "missing": 0, "first": None}
    if out["range_missing"]:
        return out
    out["hi"] = max(max(b[0], b[1], b[3]) for b in rng)
    out["lo"] = min(min(b[0], b[2], b[3]) for b in rng)
    for t in range(day0 + 60 * ORDERS_FROM, min(upto, day0 + 60 * ORDERS_TO), 60):
        if t == running:
            continue
        b = closed.get(t)
        if b is None:
            out["missing"] += 1
            continue
        side = touched(b[0], b[1], b[2], b[3], out["hi"], out["lo"])
        if side is not None:
            out["first"] = (t, side, b[0])
            break
    return out


def paper_trade(book: str, day: str, t: int, side: int, opened: float, hi: float, lo: float) -> dict:
    """The trade the paper desk will write for this touch, in the engine's own form (_paper_view)."""
    acct, mkt = book.split("|", 1)
    entry = max(hi, opened) + SLIP if side > 0 else min(lo, opened) - SLIP
    return {"id": f"{acct}|{mkt}|{RULES[book]}|{t}|{side}", "acct": acct, "mkt": mkt, "sym": RULES[book], "side": side,
            "entry": entry, "stop": lo if side > 0 else hi, "target": entry + side * TARGET, "entry_t": t,
            "setup": "AX03_RANGE_LONG" if side > 0 else "AX03_RANGE_SHORT", "date": day}


def _hhmm(t: float) -> str:
    return datetime.fromtimestamp(t, engine.IST).strftime("%H:%M")


class Watch:
    """One strategy's entry on one day. look() is the whole decision and touches nothing outside this object, so the
    replay over past days runs this very code."""

    def __init__(self, book: str, day: str, day0: int):
        self.book, self.day, self.day0 = book, day, day0
        self.id = f"{day}|{book}"
        self.state, self.why, self.how = "new", None, None      # new, before, armed, holes, touched, done
        self.hi = self.lo = None
        self.touch: dict | None = None
        self.trade: dict | None = None
        self.polled: float | None = None
        self.slowest = 0.0                          # the longest time between two looks: the app was busy elsewhere
        self.key = self.table = None                # the feed's finished minutes, read again only when they changed
        self._closed = self._known = self._known_for = None
        # the index price: how often it comes and how old it is by the exchange's own clock
        self.prices, self.longest, self.gaps, self.ages, self.since, self._got = 0, 0.0, {}, {}, None, 0.0
        # after the touch
        self.position: str | None = None
        self.contract: dict | None = None
        self.after: list[float] = []
        self.after_rows: list[dict] = []
        self.following = self.minute_read = self.paper_seen = self.real_seen = False
        self.paper_at = -1e9
        self.noted: tuple | None = None
        self.recorded = False

    def finish(self, why: str | None, how: str = "aside") -> None:
        """how: "quiet" no level was reached, "both" in one minute, "aside" a touch left to the paper desk's copy."""
        self.state, self.why, self.how = "done", why, how

    def look(self, closed: dict, running: tuple | None, now: float, whole: bool = True) -> str:
        """closed: the finished minutes; running: (start, o, h, l, c) of the minute under way, or None; now: epoch s;
        whole: the feed was connected since the running minute began."""
        if self.state == "done":
            return self.state
        gap = None if self.polled is None else now - self.polled
        self.polled = now
        start, end = self.day0 + 60 * ORDERS_FROM, self.day0 + 60 * ORDERS_TO
        minute = int(now) // 60 * 60
        if running is not None and running[0] > minute:
            minute = running[0]                     # the exchange's clock is a moment ahead of ours
        if minute < start:
            self.state = "before"
            return self.state
        if gap is not None:
            self.slowest = max(self.slowest, gap)
        run_t = running[0] if running is not None else None
        if self._known is None or closed is not self._closed or (minute, run_t) != self._known_for:
            self._closed, self._known_for = closed, (minute, run_t)
            self._known = read_minutes(closed, self.day0, minute, run_t)
        k = self._known
        if k["range_missing"]:
            if now < start + RANGE_SETTLE_S and self.state in ("new", "before"):
                self.state = "before"
            elif minute >= end:
                self.finish(f"{k['range_missing']} of the 30 minutes of the range were missing all day")
            else:
                self.state, self.why = "holes", f"{k['range_missing']} of the 30 minutes of the range are missing"
            return self.state
        self.hi, self.lo = k["hi"], k["lo"]
        if self.hi <= self.lo:
            self.finish("the range has no width")
            return self.state
        if k["missing"]:
            if minute >= end:
                self.finish(f"{k['missing']} minutes after 10:00 stayed missing")
            else:
                self.state, self.why = "holes", f"{k['missing']} minutes after 10:00 are missing"
            return self.state
        if not whole:
            # After an interruption the feed stretches the first minute to the day's high and low, wherever they happened.
            self.state, self.why = "holes", "the index feed came back within this minute"
            return self.state
        hit = k["first"]
        if hit is None and running is not None and start <= run_t < end:
            side = touched(*running[1:5], self.hi, self.lo)
            hit = None if side is None else (run_t, side, running[1])
        if hit is None:
            if minute >= end:
                self.finish("no level was reached until 14:30", "quiet")
            else:
                self.state, self.why = "armed", None
            return self.state
        if hit[1] == 0:
            self.finish(f"both levels were reached in the minute {_hhmm(hit[0])}: the paper rule takes no trade that day",
                        "both")
            return self.state
        if self.state == "touched":
            return self.state                       # waiting for a fresh index price
        if self.state not in ("before", "armed") or gap is None or gap > MAX_TOUCH_AGE_S or hit[0] < minute - 60:
            self.finish(f"a level was reached at {_hhmm(hit[0])}, before this process was watching")
            return self.state
        self.touch = {"t": hit[0], "side": hit[1], "open": hit[2], "seen": now, "gap": gap}
        self.state = "touched"
        return self.state

    def price(self, received: float, exchange: float) -> None:
        """Count one look at the feed's last price (nothing decides on these numbers)."""
        if not received or received == self._got:
            return
        if self.since is None:
            self.since = received
        elif self._got:
            gap = received - self._got
            self.longest = max(self.longest, gap)
            self._count(self.gaps, gap, (0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0))
        self._count(self.ages, received - exchange, (0.5, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0))
        self.prices += 1
        self._got = received

    @staticmethod
    def _count(into: dict, x: float, steps: tuple) -> None:
        k = next((f"up to {s:g} s" for s in steps if x <= s), f"over {steps[-1]:g} s")
        into[k] = into.get(k, 0) + 1

    def stream(self) -> dict:
        span = (self._got - self.since) if self.since else 0.0
        return {"prices": self.prices, "a_minute": round(self.prices / span * 60, 1) if span > 0 else None,
                "between_two": dict(self.gaps), "longest_s": round(self.longest, 2), "age_by_exchange_clock":
                dict(self.ages), "slowest_look_s": round(self.slowest, 2)}


# ── settings ──────────────────────────────────────────────────────────────────────────────────────────────────────


async def read_modes() -> dict[str, dict]:
    out = {b: {"fast": "off", "fast_exit": False} for b in engine.PICKS_BY_BOOK}
    async for s in engine.settings_coll.find({"_id": {"$in": list(out)}}):
        if s["_id"] in RULES and s.get("fast") in MODES:
            out[s["_id"]]["fast"] = s["fast"]
        out[s["_id"]]["fast_exit"] = s.get("fast_exit") is True
    return out


async def refresh() -> bool:
    global _modes, _modes_at
    try:
        _modes = await read_modes()
    except Exception as exc:  # noqa: BLE001 - what was read last stays; nothing read yet = all off
        _say("settings", f"settings unreadable: {exc}")
        return False
    _modes_at = engine._mono()
    return True


async def set_fast(book: str, fast: str | None = None, fast_exit: bool | None = None) -> dict:
    """The one way these fields are written: the desk's own API, which asks for the words REAL MONEY for "on"."""
    global _changed
    if book not in engine.PICKS_BY_BOOK:
        raise engine.OptionLiveError(f"{book} is not one of this desk's strategies")
    upd: dict = {}
    if fast is not None:
        if fast not in MODES:
            raise engine.OptionLiveError("fast is off, shadow or on")
        if fast != "off" and book not in RULES:
            raise engine.OptionLiveError(f"{book} has no entry at the touch; only {', '.join(RULES)} has one")
        upd["fast"] = fast
    if fast_exit is not None:
        upd["fast_exit"] = bool(fast_exit)
    if upd:
        await engine.settings_coll.update_one({"_id": book}, {"$set": {**upd, "fast_updated_at": engine._now()}},
                                              upsert=True)
        await engine._event("setting", book=book, **upd)
        logger.warning("[option_live_fast] %s: %s", book, upd)
    await refresh()
    old, _changed = _changed, asyncio.Event()
    old.set()
    return dict((await read_modes())[book])


# ── the entry ─────────────────────────────────────────────────────────────────────────────────────────────────────


def _feed():
    from app.services.index_intraday.feed import feed
    return feed


def _say(key: str, text: str, exc: bool = False) -> None:
    """A fault is logged once, then at most every five minutes: some of these passes run ten times a second."""
    now = engine._mono()
    if now - _said.get(key, -1e9) >= 300:
        _said[key] = now
        logger.error("[option_live_fast] %s", text, exc_info=exc)


async def _write(w: Watch, **fields) -> None:
    try:
        await fast_coll.update_one({"_id": w.id}, {"$set": {"book": w.book, "day": w.day, "at": engine._now(), **fields}},
                                   upsert=True)
    except Exception as exc:  # noqa: BLE001 - the record never stops a decision
        _say("record", f"could not write the record: {exc}")


def _trading_day(now_ist: datetime) -> bool:
    from app.services import market_calendar
    k = now_ist.strftime("%Y-%m-%d %H:%M")          # asked once a minute, not ten times a second
    if k not in _days:
        _days.clear()
        _days[k] = bool(market_calendar.is_trading_day(now_ist))
    return _days[k]


async def _start(book: str, now_ist: datetime) -> Watch:
    """The day's watch; after a restart it goes on where the records say the last process stopped."""
    day0 = int(now_ist.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    w = Watch(book, now_ist.date().isoformat(), day0)
    doc = await fast_coll.find_one({"_id": w.id}) or {}
    pos = await engine.positions_coll.find_one({"book": book, "opened_on": w.day, "fast": True})
    if pos:
        w.finish("bought at the touch")
        w.trade, w.position = dict(pos["paper"]), pos["_id"]
        w.following = pos.get("status") in engine.LIVE and bool(pos.get("paper_grace_s"))
    elif doc.get("state") in ("shadow", "aside", "quiet", "both"):
        w.finish(doc.get("why"), doc["state"])
        w.trade = doc.get("trade")
        w.following = doc["state"] == "shadow" and bool(w.trade) and not doc.get("followed")
    w.recorded = w.state == "done"
    return w


async def entry_pass() -> float:
    """One look at every strategy whose `fast` is not off; returns the seconds until the next."""
    now_ist = engine._ist()
    minute = now_ist.hour * 60 + now_ist.minute
    if minute < ORDERS_FROM - 1:
        return min(60.0, (ORDERS_FROM - 1 - minute) * 60.0 - now_ist.second + 0.5)
    if minute > 15 * 60 + 30 or not _trading_day(now_ist):
        return 60.0
    pause = 60.0
    for book in [b for b, m in _modes.items() if m["fast"] != "off"]:
        w = _watches.get(book)
        if w is None or w.day != now_ist.date().isoformat():
            w = _watches[book] = await _start(book, now_ist)
        if w.state != "done":
            await _step(w)
            pause = min(pause, 1.0 if w.state == "holes" else POLL_S)
        if w.state == "done" and w.following:
            pause = min(pause, await _follow(w))
    return pause


async def _step(w: Watch) -> None:
    feed, sym, now_ist = _feed(), RULES[w.book], engine._ist()
    st, now = feed.states[sym], engine._now().timestamp()
    key = (st.day, len(st.mt), feed.candle_day, len(feed.candles[sym]), feed.last_backfill.get(sym), int(now) // 60)
    if key != w.key:
        w.key, w.table = key, feed.today(sym, now_ist)
    running = tuple(st.cur) if st.cur is not None and st.day == now_ist.date() else None
    had_range = w.hi is not None
    w.look(w.table, running, now, float(feed.connected_since or 0.0) <= (running[0] if running else int(now) // 60 * 60))
    if now >= w.day0 + 60 * ORDERS_FROM:
        w.price(float(st.last_price_received_at or 0.0), float(st.last_price_exchange_at or 0.0))
    if w.hi is not None and not had_range:
        await _write(w, mode=_modes[w.book]["fast"], range={"high": w.hi, "low": w.lo, "known_at": engine._now()},
                     state="armed", why=None)
    if w.state == "touched":
        age = now - float(st.last_price_received_at or 0.0)
        if age <= MAX_PRICE_AGE_S:
            await _fire(w, st, now, age)
        elif now - w.touch["seen"] > MAX_TOUCH_AGE_S:
            w.finish(f"the index price was {age:.1f} s old at the touch of {_hhmm(w.touch['t'])}: nothing done")
    if w.state == "done" and not w.recorded:
        w.recorded = True
        await _write(w, mode=_modes[w.book]["fast"], state=w.how, why=w.why, stream=w.stream())
        logger.warning("[option_live_fast] %s, nothing bought at the touch today: %s", w.book, w.why)
    elif w.state == "holes" and w.noted != (w.state, w.why):
        w.noted = (w.state, w.why)
        await _write(w, mode=_modes[w.book]["fast"], state="holes", why=w.why)


async def _fire(w: Watch, st, now: float, age: float) -> None:
    """The touch: bought ("on") or written down ("shadow")."""
    mode, x = _modes[w.book]["fast"], w.touch
    w.trade = paper_trade(w.book, w.day, x["t"], x["side"], x["open"], w.hi, w.lo)
    began = engine._mono()
    if mode == "on":
        res = await _buy(w)
    else:
        res = await engine._take_entries(early=[dict(w.trade)], dry=True)
    took = engine._mono() - began
    i = (res.get("plan") or [{}])[0]
    c, q, money = i.get("contract") or {}, i.get("quote") or {}, i.get("money") or {}
    why = i.get("why") or (None if c else " ".join(res.get("notes") or []) or "The strategy's switch is off.")
    pos = await engine.positions_coll.find_one({"paper_id": w.trade["id"], "fast": True}) if mode == "on" else None
    if mode == "on" and pos is None:
        state = "aside"
        why = why or " ".join(res.get("notes") or []) or "not bought"
        w.finish(f"{why.rstrip('.')}. Left to the paper desk's copy.")
    else:
        state = "ordered" if mode == "on" else "shadow"
        w.finish("bought at the touch" if mode == "on" else "written down, nothing sent")
        w.position = (pos or {}).get("_id")
        w.contract = c or None
        w.after = list(AFTER_S) if mode == "shadow" and c else []
        w.following = True
    w.recorded = True
    await _write(
        w, mode=mode, state=state, why=w.why if state == "aside" else why, trade=w.trade, stream=w.stream(),
        touch={"minute": _hhmm(x["t"]), "side": "long" if x["side"] > 0 else "short",
               "level": w.hi if x["side"] > 0 else w.lo, "seen_at": datetime.fromtimestamp(now, timezone.utc),
               "index": st.last_ltp, "price_age_s": round(age, 3), "look_gap_s": round(x["gap"], 3),
               "age_by_exchange_clock_s": round(now - float(st.last_price_exchange_at or 0.0), 1)},
        plan={"tradingsymbol": c.get("tradingsymbol"), "expiry": c.get("expiry"), "strike": c.get("strike"),
              "option_type": c.get("option_type"), "lots": i.get("lots"), "qty": i.get("qty"), "bid": q.get("bid"),
              "ask": q.get("ask"), "bid_qty": q.get("bid_qty"), "ask_qty": q.get("ask_qty"), "ltp": q.get("ltp"),
              "limit": i.get("limit"), "index_quote": i.get("level"), "premium": money.get("premium"),
              "available": money.get("available"), "took_s": round(took, 3)},
        order=None if pos is None else {"position_id": pos["_id"], "status": pos["status"], "tag": pos["entry"]["tag"],
                                        "sent_at": pos["entry"]["placed_at"], "answer": pos["entry"]["state"]})
    logger.warning("[option_live_fast] %s %s at the touch of %s: %s", w.book, state, _hhmm(x["t"]),
                   c.get("tradingsymbol") or w.why)


async def _buy(w: Watch) -> dict:
    """The engine's own entry, now instead of minutes later. Tried again only while Angel's quotes or funds cannot be
    read: such a try has claimed and sent nothing."""
    from app.services.desk_switches import entries_blocked, gated
    off = {"opened": 0, "notes": ["Main Control has this module OFF."], "stop": True}

    async def go() -> dict:
        if entries_blocked():
            return off
        async with engine._lock:                    # the copy runs under it too: never both at the same moment
            if (await read_modes())[w.book]["fast"] != "on":
                return {"opened": 0, "notes": ["Switched off a moment before the order."], "stop": True}
            if await engine.state_coll.find_one({"book": w.book, "paper_entry_t": {"$gte": w.day0}}, {"_id": 1}):
                return {"opened": 0, "notes": ["The paper desk's copy had the day's signal first."], "stop": True}
            if await engine.positions_coll.find_one({"book": w.book, "status": {"$in": list(engine.LIVE)}}, {"_id": 1}):
                return {"opened": 0, "notes": ["This strategy still holds a position."], "stop": True}
            return await engine._take_entries(early=[dict(w.trade)])

    res: dict = off
    for n in range(BUY_TRIES):
        if n:
            await asyncio.sleep(RETRY_S)
        res = await gated(engine.DESK, go) or off
        plan = res.get("plan") or []
        if res.get("opened") or res.get("stop") or any(i["final"] or not i["why"] for i in plan):
            break
    return res


# ── after the touch ───────────────────────────────────────────────────────────────────────────────────────────────


async def _follow(w: Watch) -> float:
    """What came of it: the option's price a little later (shadow), whether the finished minute confirms the touch, the
    paper desk's own record, and what the real copy paid (shadow)."""
    now, t = engine._now(), w.trade
    since_seen = now.timestamp() - (w.touch["seen"] if w.touch else t["entry_t"])
    since_minute = now.timestamp() - t["entry_t"]
    if w.after and since_seen >= w.after[0]:
        s, tok = w.after.pop(0), w.contract["token"]
        try:
            q = await engine._quotes([tok], [engine.PICKS_BY_BOOK[w.book].underlying])
            w.after_rows.append({"after_s": s, "bid": (q.get(tok) or {}).get("bid"), "ask": (q.get(tok) or {}).get("ask"),
                                 "index": engine._index_ltp(q, engine.PICKS_BY_BOOK[w.book].underlying)})
        except Exception as exc:  # noqa: BLE001
            w.after_rows.append({"after_s": s, "error": str(exc)[:120]})
        await _write(w, after=list(w.after_rows))
    if not w.minute_read and since_minute >= 60 + RANGE_SETTLE_S:
        w.minute_read = await _confirm(w)
    if not w.paper_seen and engine._mono() - w.paper_at >= PAPER_EVERY_S:
        w.paper_at = engine._mono()
        await _paper(w, since_seen)
    if not w.position and w.paper_seen and not w.real_seen:
        await _real(w, since_seen)
    settled = w.paper_seen and w.minute_read and not w.after and (w.position or w.real_seen)
    if settled or since_minute > engine.EARLY_GRACE_S:
        w.following = False
        if not w.paper_seen:
            await _write(w, paper={"id": None, "note": "the paper desk never wrote a trade for this touch"})
        await _write(w, followed=True)
        return 60.0
    return 0.2 if w.after else 2.0


async def _confirm(w: Watch) -> bool:
    """The finished minute, as the paper desk will read it. The touch came from the same minute while it ran, so this can
    differ only when Angel's own candles replaced the feed's minute, or when the other level was reached after it. False:
    it cannot be told yet (after a restart the feed has to fetch the morning again)."""
    t = w.trade
    k = read_minutes(_feed().today(RULES[w.book], engine._ist()), w.day0, t["entry_t"] + 60)
    got = k["first"]
    if k["range_missing"] or k["missing"]:
        return False
    ok = got is not None and got[0] == t["entry_t"] and got[1] == t["side"]
    note = None if ok else ("both levels in one minute" if got and got[1] == 0 else "the finished minute does not reach it")
    await _write(w, minute={"confirmed": ok, "note": note})
    if not ok:
        logger.error("[option_live_fast] %s: %s", t["id"], note)
        if w.position:                              # back to the engine's rule for a paper trade that is not there
            async with engine._lock:
                pos = await engine.positions_coll.find_one({"_id": w.position})
                if pos:
                    await engine._save(pos, paper_grace_s=None)
    return True


async def _paper(w: Watch, since_seen: float) -> None:
    """The paper desk's trade of this strategy and day: the same one, another minute, or the other side."""
    t, pdb = w.trade, engine._paper_db()
    if pdb is None:
        return
    q = {"acct": t["acct"], "entry_t": {"$gte": w.day0}}        # as the paper desk's index is made
    rows = [r async for r in pdb.premium_trades.find(q) if r.get("mkt") == t["mkt"]]
    if not rows:
        return
    r = next((x for x in rows if x["_id"] == t["id"]), rows[0])
    v, same = engine._paper_view(r), r["_id"] == t["id"]
    w.paper_seen = True
    differs = {k: [t[k], v[k]] for k in ("entry", "stop", "target") if abs((t[k] or 0) - (v[k] or 0)) > 0.005}
    await _write(w, paper={"id": r["_id"], "same": same, "seen_after_s": round(since_seen, 1), "qty": r.get("qty"),
                           "open": bool(r.get("open")), "differs": differs or None})
    if not w.position:
        return
    turned = False
    async with engine._lock:
        pos = await engine.positions_coll.find_one({"_id": w.position})
        if not pos:
            return
        if not same:                                # one signal a day: this record is not copied on top of it
            await engine._claim(f"copy|{v['id']}", v, engine.PICKS_BY_BOOK[w.book],
                                f"not copied: the day's signal was bought at the touch as {t['id']}")
        if pos.get("status") in engine.LIVE and (same or v["side"] == t["side"]):
            await engine._save(pos, paper_id=v["id"], paper=v, paper_grace_s=None)
        elif pos.get("status") in engine.LIVE and not pos.get("exit_reason"):
            await engine._save(pos, exit_reason="paper_other_side", exit_decided_at=engine._now(), paper_grace_s=None)
            await engine._event("exit_decided", position_id=pos["_id"], reason="paper_other_side")
            turned = True
    if turned:
        logger.error("[option_live_fast] %s: the paper desk went the other way (%s); closing", t["id"], v["id"])
        await engine.tick(entries=False)


async def _real(w: Watch, since_seen: float) -> None:
    """Shadow only: what the copy, minutes later, really paid."""
    p = await engine.positions_coll.find_one({"book": w.book, "opened_on": w.day, "entry_price": {"$gt": 0}})
    if p:
        w.real_seen = True
        await _write(w, real={"tradingsymbol": p["contract"]["tradingsymbol"], "entry_price": p["entry_price"],
                              "qty": p.get("qty"), "filled_at": p.get("filled_at"), "seen_after_s": round(since_seen, 1)})


# ── orders that wait ──────────────────────────────────────────────────────────────────────────────────────────────


def _age(at, now: datetime) -> float:
    at = engine._aware(at)
    return (now - at).total_seconds() if isinstance(at, datetime) else 1e9


def _at_level(p: dict, now: datetime) -> bool:
    """Does the live index, not older than a second, stand at this position's stop or target?"""
    if p.get("basis") != "index" or not engine.MARKETS.get(p.get("mkt"), {}).get("exit_levels", True):
        return False
    st = _feed().states.get(p["underlying"])
    if st is None or not st.last_ltp or now.timestamp() - float(st.last_price_received_at or 0.0) > MAX_PRICE_AGE_S:
        return False
    x, k = float(st.last_ltp), p["paper"]
    return k["side"] * (x - k["stop"]) <= 0 or bool(k["target"]) and k["side"] * (x - k["target"]) >= 0


def what_next(p: dict, s: dict, now: datetime, mono: float, hhmm: str) -> str | None:
    """"cancel" the exit order that waits, "look" (one tick of the engine), or None: nothing yet."""
    may_look = mono - s["looked"] >= LOOK_GAP_S and s["looks"] < MAX_LOOKS
    if p["status"] == "PENDING":
        return "look" if may_look and LOOK_S <= _age(p["entry"]["placed_at"], now) <= ENTRY_LOOK_UNTIL_S else None
    if p.get("exit_working"):
        x = p["exit_orders"][-1]
        sent = x.get("cancel_sent_at")
        wait = _age(x["placed_at"], now) if sent is None else _age(sent, now)
        if wait >= (REPRICE_S if sent is None else RECANCEL_S):
            if x.get("order_id") and s["cancels"] < MAX_CANCELS and hhmm < NO_CANCEL_FROM:
                return "cancel"
        return "look" if may_look and wait >= (LOOK_S if sent is None else SETTLE_S) else None
    if p.get("exit_reason") or p.get("close_requested"):    # decided, and no order is working: not for longer than needed
        if hhmm >= engine.EXIT_LAST_HHMM or (p.get("next_exit_at") and now < engine._aware(p["next_exit_at"])):
            return None
        return "look" if may_look else None
    return "look" if may_look and _at_level(p, now) else None


async def order_pass() -> float:
    """One look at this desk's orders that wait; returns the seconds until the next."""
    now_ist, now, mono = engine._ist(), engine._now(), engine._mono()
    hhmm = now_ist.strftime("%H:%M")
    if not engine.SESSION[0] <= hhmm < "15:20" or not _trading_day(now_ist):
        _orders.clear()
        _rows.update(at=-1e9, rows=[])
        return 20.0
    busy = any(p.get("exit_working") or p.get("exit_reason") or p["status"] == "PENDING" for p in _rows["rows"])
    if mono - _rows["at"] >= (0.15 if busy else 1.0):
        rows = [p for p in await engine._live_positions()
                if _modes.get(p.get("book"), {}).get("fast_exit") or (p.get("fast") and p["status"] == "PENDING")]
        _rows.update(at=mono, rows=rows)
        for k in [k for k in _orders if k not in {p["_id"] for p in rows}]:
            _orders.pop(k)
    if not _rows["rows"]:
        return 2.0
    if engine._lock.locked():                       # the engine's own pass is under way and reads the same books
        return 0.1
    look = []
    for p in _rows["rows"]:
        s = _orders.setdefault(p["_id"], {"cancels": 0, "looks": 0, "looked": -1e9})
        todo = what_next(p, s, now, mono, hhmm)
        if todo == "cancel":
            await _cancel_waiting(p["_id"], s, hhmm)
            _rows["at"] = -1e9
        elif todo == "look":
            look.append(p)
    if look:
        for p in _rows["rows"]:                     # one read of the order book serves them all
            s = _orders[p["_id"]]
            s["looked"] = mono
            s["looks"] += 1 if p in look else 0
        if any(p.get("reconcile_status") == "mismatch" and p.get("exit_reason") for p in look):
            async with engine._lock:                # Angel's position book may show a fill a moment after the order book
                await engine._reconcile_broker(force=True)
        await engine.tick(entries=False)
        _rows["at"] = -1e9
    return 0.15


async def _cancel_waiting(pos_id: str, s: dict, hhmm: str) -> None:
    """Cancel an exit order that waits. Read again under the engine's lock: it may just have been filled or replaced."""
    async with engine._lock:
        p = await engine.positions_coll.find_one({"_id": pos_id})
        if not p or p.get("status") != "OPEN" or not p.get("exit_working"):
            return
        if what_next(p, s, engine._now(), engine._mono(), hhmm) != "cancel":
            return
        orders = [dict(x) for x in p["exit_orders"]]
        x = orders[-1]
        x["cancel_sent_at"] = engine._now()
        x["cancel_ok"] = await engine._cancel(x["order_id"], p["_id"])
        s["cancels"] += 1
        await engine._save(p, exit_orders=orders)
    if s["cancels"] == MAX_CANCELS:
        logger.error("[option_live_fast] %s: %d exit orders cancelled unfilled; back to the engine's own rhythm", pos_id,
                     MAX_CANCELS)


# ── running, and the page ─────────────────────────────────────────────────────────────────────────────────────────


async def _pause(seconds: float | None) -> None:
    if seconds is not None and seconds <= 1.0:
        await asyncio.sleep(seconds)
        return
    try:
        await asyncio.wait_for(_changed.wait(), seconds)
    except asyncio.TimeoutError:
        pass


async def _run(name: str, one_pass, wanted) -> None:
    while True:
        if not wanted():
            await _pause(None)                      # nothing is on: asleep until a setting changes
            continue
        try:
            if engine._mono() - _modes_at >= SETTINGS_EVERY_S:
                await refresh()
            pause = await one_pass()
        except Exception as exc:  # noqa: BLE001 - the loop must survive any one bad pass
            _say(name, f"{name} pass failed: {type(exc).__name__}: {exc}", exc=True)
            pause = 2.0
        await _pause(pause)


async def loop() -> None:
    await asyncio.sleep(START_DELAY_S)
    while not await refresh():
        await asyncio.sleep(SETTINGS_EVERY_S)
    on = {b: m for b, m in _modes.items() if m["fast"] != "off" or m["fast_exit"]}
    logger.info("[option_live_fast] %s", on or "everything off")
    await asyncio.gather(
        _run("entry", entry_pass, lambda: any(m["fast"] != "off" for m in _modes.values())),
        _run("orders", order_pass, lambda: any(m["fast"] == "on" or m["fast_exit"] for m in _modes.values())))


def start() -> None:
    task = asyncio.create_task(loop())
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def _plain(x):
    if isinstance(x, datetime):
        return engine._iso(x)
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    return [_plain(v) for v in x] if isinstance(x, (list, tuple)) else x


async def view(days: int = 15) -> dict:
    """The settings, what is being watched now, and the last days' records."""
    rows = [_plain(d) async for d in fast_coll.find({}).sort("_id", -1).limit(int(days))]
    return {"settings": await read_modes(), "strategies_with_a_touch_rule": list(RULES),
            "watching": [{"book": w.book, "day": w.day, "state": w.state, "why": w.why, "high": w.hi, "low": w.lo,
                          "stream": w.stream()} for w in _watches.values()],
            "days": rows}
