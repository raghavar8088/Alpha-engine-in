"""NIFTY and Bank Nifty option prices every SECOND, recorded beside the once-a-minute chain (option_chain_recorder.py).

Why (1 Jan 2027, the owner's fix list, point 3: "option stops are checked once a minute ... stream option prices every second;
record them beside the old ones first"). The paper desks look at an option once a minute, so a stop is often seen only after the
price has run past it: on NIFTY options up to Rs 2.45 lakh in 14 days. Before a desk may use second-by-second prices they are
recorded next to the old ones, so both ways can be compared on the same trades. Nothing reads these files yet; no rule changes.

WHAT. The contracts the minute recorder follows today (about 84 of NIFTY, 42 of Bank Nifty; one that was followed stays until the
close), from Angel's stream in SNAPQUOTE mode: last price, best bid and offer with their quantities, open interest; the two
indexes with them. DATA/optchain_1s/<day>.jsonl, compressed after the close:
  {"c": {"12": ["NIFTY", "2027-01-05", 25250, "C"], ...}}                      a contract's number, written once before its first use
  {"t": 1798778340, "i": {"NIFTY": 25263.8}, "r": [[12, ltp, bid, bid_qty, ask, ask_qty, oi], ...]}     what changed in that second
  {"t": ..., "k": 1, "i": {...}, "r": [...]}                                    once a minute: every contract, changed or not
  {"t": ..., "gap": "why"}                                                       no prices from here until the next "k" record

NEVER IN THE WAY OF REAL MONEY. Angel allows three connections a client and refuses a fourth (HTTP 429, measured 1 Jan 2027); the
app's price stream (angel_stream) and the index feed (index_intraday.feed: the real AX-03 reads it) hold two. This is the third.
If one of those two is down, this one closes at once (it looks five times a second), so there is always room for it to come back, and returns only after
both have been up for CALM_S. Should one of them fall within WATCH_S of this one connecting, twice in a day, it stays off until
the next day. Nothing here raises, and nothing but its own files is written."""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import os
import shutil
import struct
import time
from datetime import date, datetime, timedelta, timezone

from app.services import market_calendar

logger = logging.getLogger("option_second_recorder")

IST = timezone(timedelta(hours=5, minutes=30))
ENABLED = os.getenv("OPTION_SECOND_RECORDER_ENABLED", "1").strip().lower() not in ("0", "false", "off", "no")
DATA_DIR = os.path.join(os.getenv("INTRADAY_DATA_DIR", "/data/intraday"), "optchain_1s")
FROM, UNTIL = "09:10", "15:31"      # the first look of the minute recorder, just after 09:15, names the contracts
CALM_S = 60.0                  # both other streams up this long before this one connects (again)
WATCH_S = 120.0                # one of them down this soon after this one connected: a strike
STRIKES = 2
LOOK_S = 0.2                   # how often it looks whether both others are still connected
WRITE_S = 5.0
SILENCE_S = 45.0
HEARTBEAT_S = 10.0
MAX_CONTRACTS = 400            # Angel: 1,000 a connection
MODE_LTP, MODE_SNAP = 1, 3
EX_NSE, EX_NFO = 1, 2
INDEX = {"99926000": "NIFTY", "99926009": "BANKNIFTY"}
SNAP_LEN = 379
_HEAD = struct.Struct("<BB25sqqq")          # mode, exchange, token, number, exchange time in ms, last price in paise
_OI = struct.Struct("<q")                   # at 131
_LEVEL = struct.Struct("<HqqH")             # from 147, ten of them: 1 buy / 0 sell, quantity, price in paise, orders

status: dict = {"enabled": ENABLED, "connected": False, "why": "not started", "day": None, "contracts": 0, "messages": 0, "seconds": 0,
                "last_t": None, "delay_ms": None, "stepped_aside": 0, "strikes": 0, "errors": 0, "last_error": None}


def parse(buf: bytes) -> dict | None:
    """One packet: {token, ms, ltp} and, in SnapQuote mode, bid, bid_qty, ask, ask_qty, oi (None when a side is empty)."""
    if len(buf) < 51:
        return None
    mode, _ex, tok, _n, ms, ltp = _HEAD.unpack_from(buf, 0)
    out = {"token": tok.split(b"\x00", 1)[0].decode(errors="ignore"), "ms": ms, "ltp": ltp / 100.0}
    if mode == MODE_SNAP and len(buf) >= SNAP_LEN:
        bid = ask = None
        for i in range(10):
            flag, q, px, _orders = _LEVEL.unpack_from(buf, 147 + 20 * i)
            if px <= 0 or q <= 0:
                continue
            if flag == 1 and (bid is None or px > bid[0]):
                bid = (px, q)
            elif flag == 0 and (ask is None or px < ask[0]):
                ask = (px, q)
        out.update(bid=bid[0] / 100.0 if bid else None, bid_qty=bid[1] if bid else None, ask=ask[0] / 100.0 if ask else None,
                   ask_qty=ask[1] if ask else None, oi=_OI.unpack_from(buf, 131)[0])
    return out


class Book:
    """The day's contracts, the newest quote of each, and the lines still to be written."""

    def __init__(self, day: date):
        self.day, self.no, self.meta = day, {}, {}          # token -> its number; number -> [index, expiry, strike, C/P]
        self.quote: dict[int, list] = {}
        self.index: dict[str, float] = {}
        self.changed: set[int] = set()
        self.index_changed = False
        self.lines: list[str] = []
        self.key_minute = None

    def add(self, contracts: list[tuple[str, list]]) -> list[str]:
        """[(token, [index, expiry, strike, C/P])]; the tokens that are new."""
        new = [(t, m) for t, m in contracts if t not in self.no][:max(0, MAX_CONTRACTS - len(self.no))]
        if new:
            head = {}
            for t, m in new:
                n = self.no[t] = len(self.no) + 1
                self.meta[n] = head[str(n)] = m
            self.lines.append(json.dumps({"c": head}, separators=(",", ":")))
        return [t for t, _ in new]

    def on(self, p: dict) -> None:
        und = INDEX.get(p["token"])
        if und:
            if p["ltp"] > 0 and self.index.get(und) != p["ltp"]:
                self.index[und], self.index_changed = p["ltp"], True
            return
        n = self.no.get(p["token"])
        if n is None or "bid" not in p:
            return
        row = [p["ltp"], p["bid"], p["bid_qty"], p["ask"], p["ask_qty"], p["oi"]]
        if self.quote.get(n) != row:
            self.quote[n] = row
            self.changed.add(n)

    def second(self, t: int) -> bool:
        """Close second t: one line with what changed in it; every contract at the first second of a minute."""
        key = t // 60 != self.key_minute and bool(self.quote)
        rows = sorted(self.quote) if key else sorted(self.changed)
        if not rows and not self.index_changed:
            return False
        rec = {"t": t, **({"k": 1} if key else {}), "i": dict(self.index), "r": [[n, *self.quote[n]] for n in rows]}
        self.lines.append(json.dumps(rec, separators=(",", ":")))
        self.changed.clear()
        self.index_changed = False
        if key:
            self.key_minute = t // 60
        return True

    def gap(self, t: int, why: str) -> None:
        """No prices from here on: what stood last is not carried over the hole."""
        if self.quote or self.index:
            self.lines.append(json.dumps({"t": t, "gap": why[:80]}, separators=(",", ":")))
        self.quote.clear(), self.index.clear(), self.changed.clear()
        self.index_changed, self.key_minute = False, None


def path(day: date, gz: bool = False) -> str:
    return os.path.join(DATA_DIR, f"{day.isoformat()}.jsonl" + (".gz" if gz else ""))


def _write(day: date, lines: list[str]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path(day), "a") as f:
        f.write("\n".join(lines) + "\n")


def _gzip_done(today: date) -> int:
    """Compress every finished day still in plain text (also one a restart left behind)."""
    n = 0
    for name in sorted(os.listdir(DATA_DIR)) if os.path.isdir(DATA_DIR) else []:
        if name.endswith(".jsonl") and name[:10] <= today.isoformat():
            src = os.path.join(DATA_DIR, name)
            with open(src, "rb") as a, gzip.open(src + ".gz", "ab", compresslevel=6) as b:
                shutil.copyfileobj(a, b)
            os.remove(src)
            n += 1
    return n


def load_day(day: date):
    """The day's records in order; a contract's number already replaced by its key (index, expiry, strike, C/P). After a restart of
    the app the numbers start anew: the latest "c" record counts."""
    meta: dict[int, tuple] = {}
    for p, opener in ((path(day, gz=True), gzip.open), (path(day), open)):
        if not os.path.exists(p):
            continue
        with opener(p, "rt") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue                       # a line cut off by a stop of the app
                if "c" in r:
                    if "1" in r["c"]:
                        meta = {}
                    meta.update({int(n): (m[0], m[1], float(m[2]), m[3]) for n, m in r["c"].items()})
                    continue
                if "r" in r:
                    r["r"] = {meta[x[0]]: x[1:] for x in r["r"] if x[0] in meta}
                yield r


def wanted(today: str) -> list[tuple[str, list]]:
    """The contracts the minute recorder follows right now, both indexes. Empty until its first look of the day."""
    from app.services import option_chain_recorder as rec
    out = []
    for und, st, box in (("NIFTY", rec.status, rec._contracts), ("BANKNIFTY", rec.bn_status, rec._bn)):
        if not str(st.get("last_t") or "").startswith(today):
            continue
        exps = list(box["expiries"])
        out += [(r["tok"], [und, exps[r["e"]], r["k"], r["c"]]) for r in box["rows"] if r["ex"] == "NFO" and r["e"] < len(exps)]
    return out


_wanted = {"at": None, "v": True}          # the index feed's own switch, asked at most every 30 s


def both_up() -> bool:
    """Are the app's own two price streams connected? No waiting, no database: looked at five times a second."""
    from app.services import angel_stream
    from app.services.index_intraday.feed import feed
    return (angel_stream.stream.connected or not angel_stream.ENABLED) and feed.connected


async def others_down() -> str | None:
    """Which of the two is down though it should be up; None when there is room for this one."""
    from app.services import angel_stream
    from app.services.index_intraday.feed import feed
    if angel_stream.ENABLED and not angel_stream.stream.connected:
        return "the app's price stream is down"
    if not feed.connected:
        if _wanted["at"] is None or time.monotonic() - _wanted["at"] > 30:
            _wanted.update(at=time.monotonic(), v=bool(await feed._is_wanted()))
        if _wanted["v"]:
            return "the index feed is down"
    return None


class Recorder:
    def __init__(self) -> None:
        self.book: Book | None = None
        self.calm_since: float | None = None
        self.connected_at = 0.0
        self.delays: list[float] = []

    def _session(self, now: datetime) -> bool:
        return market_calendar.is_trading_day(now) and FROM <= now.strftime("%H:%M") < UNTIL

    async def _room(self) -> bool:
        """Both other streams up, without a break, for CALM_S."""
        why = await others_down()
        if why:
            self.calm_since = None
            status["why"] = f"waiting: {why}"
            return False
        self.calm_since = self.calm_since or time.monotonic()
        if time.monotonic() - self.calm_since < CALM_S:
            status["why"] = "waiting: both other streams must be up for a minute first"
            return False
        return True

    async def _subscribe(self, ws, tokens: list[str], mode: int, exchange: int) -> None:
        for i in range(0, len(tokens), 50):
            await ws.send(json.dumps({"correlationID": f"os{i // 50}", "action": 1, "params": {
                "mode": mode, "tokenList": [{"exchangeType": exchange, "tokens": tokens[i:i + 50]}]}}))

    async def _clock(self, ws, stop: dict) -> None:
        """Every second: step aside if another stream is down, close the second, follow new contracts, write every WRITE_S."""
        book, sent, wrote, beat = self.book, set(), time.monotonic(), time.monotonic()
        t = int(time.time())
        while True:
            why = None
            while why is None and (left := t + 1 - time.time()) > 0:
                await asyncio.sleep(min(LOOK_S, left))
                if not both_up():
                    why = await others_down()
            why = why or (None if both_up() else await others_down())
            if why or not self._session(datetime.now(IST)):
                stop["why"] = why or "the session is over"
                await ws.close()
                return
            if book.second(t):
                status.update(seconds=status["seconds"] + 1, last_t=datetime.fromtimestamp(t, IST).isoformat())
            t = max(t + 1, int(time.time()))
            book.add(wanted(book.day.isoformat()))
            new = [x for x in book.no if x not in sent]
            if new:
                await self._subscribe(ws, new, MODE_SNAP, EX_NFO)
                sent.update(new)
                status["contracts"] = len(book.no)
            now = time.monotonic()
            if now - beat >= HEARTBEAT_S:
                beat = now
                await ws.send("ping")
            if now - wrote >= WRITE_S:
                wrote = now
                await self.flush()

    async def flush(self) -> None:
        book = self.book
        if book is not None and book.lines:
            lines, book.lines = book.lines, []
            await asyncio.to_thread(_write, book.day, lines)
        if self.delays:
            d = sorted(self.delays)
            status["delay_ms"] = round(d[len(d) // 2])
            self.delays.clear()

    async def _connect_once(self) -> str:
        """One connection, until something ends it; why it ended."""
        import websockets

        from app.services.angel_client import angel_client
        from app.services.angel_stream import WS_URL
        jwt = await angel_client._session()
        feed_token = angel_client.feed_token
        creds = angel_client.creds
        headers = {"Authorization": f"Bearer {jwt}", "x-api-key": creds.api_key, "x-client-code": creds.client_code,
                   "x-feed-token": feed_token or ""}
        stop: dict = {}
        async with websockets.connect(WS_URL, additional_headers=headers, ping_interval=None, open_timeout=15, close_timeout=2,
                                      max_queue=4096) as ws:
            self.connected_at = time.monotonic()
            status.update(connected=True, why="recording")
            await self._subscribe(ws, list(INDEX), MODE_LTP, EX_NSE)
            clock = asyncio.create_task(self._clock(ws, stop))
            try:
                while not clock.done():
                    msg = await asyncio.wait_for(ws.recv(), timeout=SILENCE_S)
                    if isinstance(msg, (bytes, bytearray)):
                        p = parse(bytes(msg))
                        if p is not None:
                            status["messages"] += 1
                            if len(self.delays) < 20_000:
                                self.delays.append(time.time() * 1000 - p["ms"])
                            self.book.on(p)
                    elif msg != "pong":
                        logger.warning("option seconds: Angel says %s", str(msg)[:200])
            except Exception as exc:  # noqa: BLE001 - a closed connection is how the clock ends it too
                if not stop:
                    stop["why"] = f"{type(exc).__name__}: {exc}"[:200]
                    stop["error"] = True
            finally:
                clock.cancel()
                status["connected"] = False
                try:
                    await clock
                except asyncio.CancelledError:
                    pass
                except Exception as exc:  # noqa: BLE001
                    stop.setdefault("why", f"{type(exc).__name__}: {exc}"[:200])
                    stop.setdefault("error", True)
        if stop.get("error"):
            status["errors"] += 1
            status["last_error"] = stop["why"]
        return stop.get("why") or "closed"

    async def run(self) -> None:
        backoff, zipped = 5.0, None
        while True:
            try:
                now = datetime.now(IST)
                if not self._session(now):
                    self.calm_since = None
                    if self.book is not None:
                        await self.flush()
                        self.book = None
                    status["why"] = "outside the session"
                    if zipped != now.date() and not ("09:00" <= now.strftime("%H:%M") < "15:36" and market_calendar.is_trading_day(now)):
                        zipped = now.date()
                        await asyncio.to_thread(_gzip_done, now.date())
                    await asyncio.sleep(5)
                    continue
                if self.book is None or self.book.day != now.date():
                    self.book = Book(now.date())
                    status.update(day=now.date().isoformat(), contracts=0, messages=0, seconds=0, stepped_aside=0, strikes=0, errors=0,
                                  last_error=None, delay_ms=None)
                    backoff = 5.0
                if status["strikes"] >= STRIKES:
                    status["why"] = "off for today: another stream fell right after this one connected, twice"
                    await asyncio.sleep(30)
                    continue
                if not wanted(now.date().isoformat()):
                    status["why"] = "waiting for the minute recorder's contracts"
                    await self._room()
                    await asyncio.sleep(1)
                    continue
                if not await self._room():
                    await asyncio.sleep(1)
                    continue
                why = await self._connect_once()
                self.calm_since = None
                self.book.gap(int(time.time()), why)
                await self.flush()
                if why.endswith("is down"):                   # one of the other two
                    status["stepped_aside"] += 1
                    if time.monotonic() - self.connected_at < WATCH_S:
                        status["strikes"] += 1
                    logger.warning("option seconds: stepped aside, %s", why)
                    backoff = 5.0
                elif self._session(datetime.now(IST)):
                    status["why"] = f"down: {why}"
                    logger.warning("option seconds dropped (%s): again in %.0f s", why, backoff)
                    await asyncio.sleep(backoff)
                    backoff = min(300.0, backoff * 2) if time.monotonic() - self.connected_at < 300 else 5.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a recorder never stops the app; it waits and tries again
                status.update(connected=False, errors=status["errors"] + 1, last_error=f"{type(exc).__name__}: {exc}"[:200])
                logger.warning("option seconds: %s; again in %.0f s", status["last_error"], backoff)
                await asyncio.sleep(backoff)
                backoff = min(300.0, backoff * 2)


recorder = Recorder()


def coverage() -> dict:
    if not os.path.isdir(DATA_DIR):
        return {"days": 0}
    files = sorted(f for f in os.listdir(DATA_DIR) if f.endswith((".jsonl", ".jsonl.gz")))
    return {"days": len({f[:10] for f in files}), "first": files[0][:10] if files else None, "last": files[-1][:10] if files else None,
            "bytes": sum(os.path.getsize(os.path.join(DATA_DIR, f)) for f in files)}


async def loop() -> None:
    if not ENABLED:
        logger.info("option seconds: off (OPTION_SECOND_RECORDER_ENABLED=0)")
        return
    logger.info("option seconds: NIFTY and Bank Nifty option prices every second -> %s", DATA_DIR)
    await recorder.run()
