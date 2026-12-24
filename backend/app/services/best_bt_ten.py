"""Best Backtested Strategies, table L (PAPER MONEY): five option buyers that aim for the first 10 points of the NIFTY
at-the-money premium (24 Dec 2026, the owner's "yes do it" for the original big candle and the four best versions).

2 lots a trade. The first lot is sold 10 points above the buy; from then on the second lot cannot be sold below the buy + 1.5,
and runs with a trailing stop (Strong first candle V287: to +25 instead). Before the first 10 points both lots share one stop.
The rules are those of the study (D:/intraday_ai_data/ten_points): a signal at the close of a NIFTY 5- or 15-minute candle,
bought at once, one trade at a time in each book, several a day allowed, everything out by 15:13.

`signal` and `follow` are pure and are what the tests and the replay check. `step` and `loop` run them on the desk's own
helpers: best_bt_engine passes itself in, so nothing here imports it. No order is ever sent.
"""

import asyncio
import logging
from datetime import datetime

logger = logging.getLogger("best_bt")

KEY = "TP"                             # Book.strategy of these books
WAVE = "wave|ten"                      # best_bt_meta: when these books first ran
MODE = "ten"                           # their positions' exit_mode: only this file closes them during the day
POINTS = 10.0
FLOOR = 1.5                            # after the first lot is sold the second's stop is the buy + this, or higher
FIRST_END, LAST_END = 560, 895         # candles that close from 09:20 to 14:55 can buy
OUT = 913                              # 15:13: whatever is left is sold
LATE_S = 120.0                         # a signal seen later than this is not taken
READ_AFTER_S = 5.0                     # the price stream stores a candle about five seconds after it closes
FALLBACK_AFTER_S = 14.0                # Angel's candle API is asked only when the stream's candle is not there by then
HOLES = 2                              # earlier candles of today that may be missing: the averages hardly move, a late buy costs more
MIN_BEFORE = 300                       # 5-minute candles of earlier days (4 sessions) the averages need
FAST_S, IDLE_S = 2.0, 5.0

BOOKS = (
    ("tp-big", "Big candle (original)", {"lots": 2, "rule": "big", "mult": 3.0, "back": 20, "ema": 50, "stop": 40, "trail": 20, "hold": 120}),
    ("tp-big-v46", "Big candle V46", {"lots": 2, "rule": "big", "mult": 2.5, "back": 10, "ema": 50, "stop": 40, "trail": 35}),
    ("tp-big-v312", "Big candle V312", {"lots": 2, "rule": "big", "mult": 2.0, "back": 20, "ema": 50, "beyond": True, "stop": 30, "trail": 20, "hold": 120}),
    ("tp-st-v102", "Supertrend V102", {"lots": 2, "rule": "supertrend", "n": 14, "k": 3.0, "until": 690, "stop": 30, "trail": 20, "hold": 120}),
    ("tp-first-v287", "Strong first candle V287", {"lots": 2, "rule": "first", "body": 0.0018, "ema": 100, "stop": 40, "second": 25, "hold": 120}),
)


# ── the rules (pure). A candle is (day, minute it starts, open, high, low, close); lists are oldest first ───────────────


def ema(closes: list[float], n: int) -> float:
    """The study's n EMA of 5-minute candles ran on every minute (5n minutes long); this is its weight over five minutes."""
    a = 1 - (1 - 2 / (5 * n + 1)) ** 5
    e = closes[0]
    for c in closes:
        e += a * (c - e)
    return e


def fifteen(bars: list[tuple]) -> list[tuple]:
    out: list[list] = []
    for d, m, o, h, l, c in bars:
        s = 555 + (m - 555) // 15 * 15
        if out and out[-1][0] == d and out[-1][1] == s:
            b = out[-1]
            b[3], b[4], b[5] = max(b[3], h), min(b[4], l), c
        else:
            out.append([d, s, o, h, l, c])
    return [tuple(b) for b in out]


def supertrend(bars: list[tuple], n: int, k: float) -> list[int]:
    atr = up = dn = pc = None
    d, out = 1, []
    for _, _, _, h, l, c in bars:
        p = c if pc is None else pc
        tr = max(h - l, abs(h - p), abs(l - p))
        atr = tr if atr is None else atr + (tr - atr) / n
        u, b = (h + l) / 2 + k * atr, (h + l) / 2 - k * atr
        up = u if up is None or u < up or p > up else up
        dn = b if dn is None or b > dn or p < dn else dn
        d = -1 if d == 1 and c < dn else 1 if d == -1 and c > up else d
        out.append(d)
        pc = c
    return out


def signal(spec: dict, bars: list[tuple], expiry_day: bool) -> int:
    """+1 buy the call, -1 buy the put, 0 nothing, at the close of the last candle in `bars`."""
    day, m, o, h, l, c = bars[-1]
    end, col = m + 5, (c > o) - (c < o)
    if not FIRST_END <= end <= LAST_END:
        return 0
    if spec["rule"] == "supertrend":
        if end % 15 or end > spec["until"] or expiry_day:
            return 0
        s = supertrend(fifteen(bars), spec["n"], spec["k"])
        return s[-1] if len(s) > 1 and s[-1] != s[-2] else 0
    if not col:
        return 0
    if spec["rule"] == "first":
        if m != 555 or abs(c - o) < 0.6 * (h - l) or abs(c - o) < spec["body"] * o:
            return 0
    else:
        before = bars[-1 - spec["back"]:-1]
        if (len(before) < spec["back"] or abs(c - o) <= spec["mult"] * sum(b[3] - b[4] for b in before) / len(before)
                or (h - c if col > 0 else c - l) >= 0.3 * (h - l)):
            return 0
        if spec.get("beyond"):
            last = max((b[0] for b in bars if b[0] < day), default=None)
            y = [b for b in bars if b[0] == last and b[1] < 915]                 # yesterday 09:15-15:14
            if not y or not (c > max(b[3] for b in y) if col > 0 else c < min(b[4] for b in y)):
                return 0
    return col if (c - ema([b[5] for b in bars], spec["ema"])) * col > 0 else 0


def follow(t: dict, q: dict, minute: float) -> tuple[list[tuple[float, str]], dict]:
    """One look at an open trade. `t`: its plan and state (entry, stop, trail, second, hold_to, half, peak, seen_high, seen_low);
    `q`: the option's live quote; `minute`: minutes since midnight. Returns the sales - [] nothing, one (price, why) for
    everything still held or for the first lot alone (why "ten_first") - and the state to save. The stop is looked at first: between
    two looks nobody knows which came first. The day's high and low in the quote show a price touched between two looks."""
    ltp, bid = float(q.get("ltp") or 0.0), float(q.get("bid") or 0.0)
    now = bid or ltp
    if now <= 0:
        return [], {}
    dh, dl = float(q.get("high") or 0.0), float(q.get("low") or 0.0)
    hi = max(ltp, dh if dh > t["seen_high"] else 0.0)
    lo = min(ltp or now, dl if 0 < dl < t["seen_low"] else 1e9)
    save = {"seen_high": max(t["seen_high"], dh), "seen_low": min(t["seen_low"], dl) if dl > 0 else t["seen_low"]}
    en = t["entry"]
    if lo <= t["stop"]:
        return [(round(min(t["stop"], now), 2), "ten_floor" if t["half"] else "premium_stop")], save
    if not t["half"]:
        if hi >= en + POINTS + 0.05:
            peak = max(hi, en + POINTS)
            save.update(half=True, peak=peak, stop=round(max(en + FLOOR, peak - t["trail"]) if t["trail"] else en + FLOOR, 2))
            sales = [(round(en + POINTS, 2), "ten_first")]
            if minute >= OUT:
                sales.append((now, "time_exit"))
            return sales, save
        return ([(now, "time_exit")] if minute >= min(t["hold_to"], OUT) else []), save
    if t["second"] and hi >= en + t["second"] + 0.05:
        return [(round(en + t["second"], 2), "ten_second")], save
    peak = max(t["peak"], hi)
    save.update(peak=peak, stop=round(max(t["stop"], peak - t["trail"]), 2) if t["trail"] else t["stop"])
    return ([(now, "time_exit")] if minute >= OUT else []), save


def plan(spec: dict, entry: float, end: int, q: dict) -> dict:
    return {"entry": entry, "stop": round(entry - spec["stop"], 2), "trail": spec.get("trail", 0), "second": spec.get("second", 0),
            "hold_to": min(end + spec["hold"], OUT) if spec.get("hold") else OUT, "half": False, "peak": entry, "end": end,
            "seen_high": float(q.get("high") or 0.0) or 1e9, "seen_low": float(q.get("low") or 0.0)}


# ── NIFTY's closed 5-minute candles ─────────────────────────────────────────────────────────────────────────────────

_S: dict = {"day": None, "done": 0}     # the last candle (its closing minute) decided today


def _stored(now: datetime) -> dict[tuple, tuple]:
    """What the app's own price stream and its files hold: ten sessions, in memory."""
    from app.services.intraday_store import store5
    s = store5.series("NIFTY", "5m", now=now)
    out = {}
    for t, o, h, l, c in zip(s.epochs, s.o, s.h, s.l, s.c):
        x = datetime.fromtimestamp(int(t), now.tzinfo)
        out[(x.date().isoformat(), x.hour * 60 + x.minute)] = (float(o), float(h), float(l), float(c))
    return out


def _in_memory(E, now: datetime, today: str) -> dict[tuple, tuple]:
    """What the desk's other books have already read today, without a request. The stream leaves out every 5-minute candle in
    which it was cut off, a few times on most days: whole 5-minute candles made of the closed minutes, and the last candles Angel gave."""
    out: dict[tuple, tuple] = {}
    minutes = {**E._stream_minutes(now, today), **(E._N1["bars"] if E._N1["day"] == today else {})}
    for m in range(555, 930, 5):
        b = [minutes.get(x) for x in range(m, m + 5)]
        if all(b):
            out[(today, m)] = (b[0][0], max(x[1] for x in b), min(x[2] for x in b), b[-1][3])
    if E._N5["at"] and E._N5["at"][0] == today:
        out = {**_series(E._N5["series"]), **out}
    return out


def _series(s: dict | None) -> dict[tuple, tuple]:
    return {(t.date().isoformat(), t.hour * 60 + t.minute): (float(o), float(h), float(l), float(c))
            for t, o, h, l, c in zip(s["t"], s["o"], s["h"], s["l"], s["c"])} if s else {}


async def candles(E, now: datetime, today: str, end: int) -> tuple[list[tuple] | None, str]:
    """Every closed candle up to the one that ends at `end`, or (None, what is missing). The candle that just closed must be
    there (at a quarter hour all three of its 5-minute candles); up to HOLES earlier ones of today may be missing."""
    from app.services import market_calendar
    prev = market_calendar.previous_trading_day(now.date()).isoformat()
    last = [(today, m) for m in range(end - (15 if end % 15 == 0 else 5), end, 5)]
    before = [(today, m) for m in range(555, last[0][1], 5)]
    got: dict[tuple, tuple] = {}

    def lacks() -> str:
        if any(k not in got for k in last):
            return "the candle that just closed is not in"
        if sum(k not in got for k in before) > HOLES:
            return "NIFTY's 5-minute candles of today are not all in"
        if sum((prev, m) in got for m in range(555, 930, 5)) < 70:
            return "yesterday's NIFTY candles are not all in"
        return ""

    try:
        got = _stored(now)
    except Exception as exc:  # noqa: BLE001 - the sources below still serve
        logger.warning("[best_bt] table L: stored candles unreadable: %s", str(exc)[:120] or type(exc).__name__)
    if any(k not in got for k in before + last) or lacks():
        try:
            got = {**_in_memory(E, now, today), **got}
        except Exception as exc:  # noqa: BLE001 - Angel's candles below still serve
            logger.warning("[best_bt] table L: the desk's candles unreadable: %s", str(exc)[:120] or type(exc).__name__)
    if lacks() and (now.hour * 60 + now.minute - end) * 60 + now.second >= FALLBACK_AFTER_S:
        try:
            got = {**_series(await asyncio.wait_for(E.nifty_5m(now, today), 12)), **got}
        except Exception as exc:  # noqa: BLE001 - asked again on the next look
            logger.warning("[best_bt] table L: Angel's candles unavailable: %s", str(exc)[:120] or type(exc).__name__)
    why = lacks()
    if why:
        return None, why
    bars = [(d, m, *got[(d, m)]) for d, m in sorted(got) if d < today or (d == today and m < end)]
    if sum(b[0] < today for b in bars) < MIN_BEFORE:
        return None, "not enough earlier NIFTY candles for the averages"
    return bars, ""


# ── the paper trades ────────────────────────────────────────────────────────────────────────────────────────────────


async def exits(E, now: datetime, opn: list[dict]) -> list[str]:
    notes: list[str] = []
    if not opn:
        return notes
    quotes = await E._quote_tokens([p["contract"]["token"] for p in opn])
    minute = now.hour * 60 + now.minute
    for p in opn:
        q = quotes.get(p["contract"]["token"]) or {}
        sales, save = follow(p["ten"], q, minute)
        t = {**p["ten"], **save}
        if sales and sales[0][1] == "ten_first":
            first = {"price": sales[0][0], "qty": int(p["qty"]) // 2, "at": E.LE._now()}
            await E.positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"ten": t, "part": first}})
            p.update(ten=t, part=first)
            notes.append(f"Paper sale: {p['name']}: the first lot of {p['contract']['tradingsymbol']} at {first['price']:g}, +10.")
            sales = sales[1:]
        elif save and t != p["ten"]:
            await E.positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"ten": t}})
            p["ten"] = t
        if sales:
            await E._close(p, sales[0][0], sales[0][1], q)
            p["status"] = "CLOSED"
            notes.append(f"Paper sale: {p['name']}: {p['contract']['tradingsymbol']} at {sales[0][0]:g}.")
        elif q:
            await E._mark([p], quotes)
    return notes


async def entries(E, now: datetime, today: str, end: int, opn: list[dict]) -> list[str] | None:
    """The candle that closed at minute `end`, for each book. None: not all in yet, look again."""
    LE, notes = E.LE, []
    age = (now - now.replace(hour=end // 60, minute=end % 60, second=0, microsecond=0)).total_seconds()
    bars, why = await candles(E, now, today, end)
    if bars is None:
        if age < LATE_S:
            return None
        note = f"Missed: table L could not read the {end // 60:02d}:{end % 60:02d} candle: {why}."
        logger.warning("[best_bt] %s", note)
        return [note]
    exp = await LE.nearest_expiry("NIFTY", today)
    wait = False
    for book in (b for b in E.BOOKS if b.strategy == KEY):
        side = signal(book.spec, bars, exp == today)
        vid = f"native:{book.id}|{today}T{end // 60:02d}:{end % 60:02d}"
        if not side or await E._seen_before(book, vid):
            continue
        spot = bars[-1][5]
        v = {"id": vid, "src": "native", "key": KEY, "kind": "index", "under": "NIFTY", "side": side, "view": side,
             "entry_t": int(LE._now().timestamp()), "entry": None, "spot": spot, "tf": "5m",
             "sym": f"{book.name} {end // 60:02d}:{end % 60:02d}", "setup": "TP_CE" if side > 0 else "TP_PE"}
        why = con = None
        if any(p["book"] == book.id and p["status"] == "OPEN" for p in opn):
            why = "skipped: still in its last trade"
        elif age > LATE_S:
            why = f"missed: the signal was seen {age / 60:.0f} minutes late"
        elif not exp:
            why = "no NIFTY option expiry on file"
        else:
            con, why = await LE.find_contract("NIFTY", exp, LE.atm_strike(spot, 50), "CE" if side > 0 else "PE")
        if why:
            await E._decide(book, v, why)
            notes.append(f"{book.name}: {why}.")
            continue
        q = (await E._quote_tokens([con["token"]])).get(con["token"]) or {}
        px = E.fill_price("BUY", q)
        if px is None:
            wait = True
            continue
        qty, cash = int(con["lot_size"]) * int(book.spec["lots"]), await E.account_cash(book.id)
        if px <= 5:
            why = f"skipped: the option costs only Rs {px:g}"
        elif px * qty > cash:
            why = f"needs Rs {px * qty:,.0f} of premium; the paper account has Rs {cash:,.0f}"
        if why:
            await E._decide(book, v, why)
            notes.append(f"{book.name}: {why}.")
            continue
        doc = await E._open(book, v, con, q, today, False, {"ten": plan(book.spec, px, end, q), "index_at_entry": spot})
        if doc:
            opn.append(doc)
            await E._decide(book, v, "taken", tradingsymbol=con["tradingsymbol"], price=px)
            notes.append(f"Paper buy {qty} {con['tradingsymbol']} at {px:g} ({v['sym']}).")
    return None if wait and age < LATE_S else notes


async def _started(E) -> None:
    """Keep when these books first ran: the page counts their days from there."""
    got = await E.meta_coll.find_one({"_id": WAVE})
    if not (got and got.get("started_at")):
        try:
            await E.meta_coll.insert_one({"_id": WAVE, "started_at": E.LE._now(), "books": len(BOOKS)})
        except E.DuplicateKeyError:
            pass
    _S["started"] = True


async def step(E) -> list[str]:
    now = E.LE._ist()
    if not _S.get("started"):
        await _started(E)
    today, minute = now.date().isoformat(), now.hour * 60 + now.minute
    if _S["day"] != today:
        _S.update(day=today, done=0)
    opn = [p async for p in E.positions_coll.find({"status": "OPEN", "exit_mode": MODE, "opened_on": today})]
    notes: list[str] = []
    try:
        notes += await exits(E, now, opn)
    except Exception as exc:  # noqa: BLE001 - looked at again in seconds; a new signal is still read
        logger.warning("[best_bt] table L exits: %s", str(exc)[:160] or type(exc).__name__)
    end = minute // 5 * 5
    if FIRST_END <= end <= LAST_END and _S["done"] < end and (minute - end) * 60 + now.second >= READ_AFTER_S:
        got = await entries(E, now, today, end, opn)
        if got is not None:
            _S["done"] = end
            notes += got
    if notes:
        E._last["notes"] = (E._last.get("notes") or [])[-10:] + notes
    return notes


def _pause(now: datetime) -> float:
    """Two seconds while a candle is awaited, else five; without an open trade a look reads memory and one small query."""
    end = (now.hour * 60 + now.minute) // 5 * 5
    return FAST_S if FIRST_END <= end <= LAST_END and _S["done"] < end else IDLE_S


async def loop(E) -> None:
    """Started by best_bt_engine.loop. Its own pace: the first 10 points come and go between that desk's 15-second passes."""
    from app.services import market_calendar
    logger.info("[best_bt] table L loop started: %d paper accounts, 2 lots a trade", len(BOOKS))
    while True:
        wait = 20.0
        try:
            now = E.LE._ist()
            if market_calendar.is_trading_day(now) and 555 <= now.hour * 60 + now.minute < 930:
                await step(E)
                wait = _pause(E.LE._ist())
        except Exception:  # noqa: BLE001 - the loop survives any one bad pass
            logger.exception("[best_bt] table L pass failed")
            wait = IDLE_S
        await asyncio.sleep(wait)
