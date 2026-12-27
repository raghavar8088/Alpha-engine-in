"""The tracker's shared pieces: IST time, exact money, the read-only Delta client and order attribution."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import httpx

from app.services import delta_rest as DR

logger = logging.getLogger("delta_tracker")

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc
IST_S = 19800                              # IST = UTC + 5:30
# This server's public address(es): learned at run time from the orders this app sent (their client order ids), or
# given in DELTA_TRACKER_BOX_IP. Held in memory only: never stored, never shown (an order from it reads "this server").
SERVER_IPS: set[str] = {s.strip() for s in os.getenv("DELTA_TRACKER_BOX_IP", "").split(",") if s.strip()}
SERVER_WORD = "this server"
ZERO = Decimal(0)


class TrackerError(RuntimeError):
    """A read the tracker could not make; the message says why (never a key or a signature)."""


# ── time ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def now() -> float:
    return time.time()


def us_of(v) -> int | None:
    """Delta's ISO time ("2026-12-05T12:25:49.472936Z") in exact integer microseconds; None when unreadable."""
    return DR._iso_us(v)


def ist_day(t: float) -> str:
    """The IST calendar day of an epoch time, "YYYY-MM-DD"."""
    return datetime.fromtimestamp(float(t), IST).date().isoformat()


def day_start(day: str) -> float:
    """Epoch seconds of 00:00 IST on `day`."""
    d = date.fromisoformat(day)
    return datetime(d.year, d.month, d.day, tzinfo=IST).timestamp()


def next_day(day: str, n: int = 1) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def ist_text(t: float | None, with_date: bool = True) -> str | None:
    if not t:
        return None
    return datetime.fromtimestamp(float(t), IST).strftime("%d %b %Y %H:%M:%S" if with_date else "%H:%M:%S")


def parse_day(v, default: str | None = None) -> str | None:
    """A "YYYY-MM-DD" query value, checked; `default` when absent or unreadable."""
    try:
        return date.fromisoformat(str(v)).isoformat() if v else default
    except ValueError:
        return default


# ── exact money ───────────────────────────────────────────────────────────────────────────────────────────────────


def dec(v) -> Decimal | None:
    """An exact decimal from Delta's quoted numbers (or a stored float, through its shortest repr); None if absent."""
    if v is None or v == "":
        return None
    try:
        d = Decimal(v if isinstance(v, str) else repr(v) if isinstance(v, float) else str(v))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return d if d.is_finite() else None


def dz(v) -> Decimal:
    d = dec(v)
    return ZERO if d is None else d


def fl(v, nd: int = 8) -> float | None:
    """A JSON number from a Decimal (or None), rounded to `nd` places."""
    if v is None:
        return None
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


def usd_text(v, nd: int | None = None) -> str:
    """$1,234.56 / -$0.0087 (the sign before the dollar); small amounts keep their digits; unknown: "unknown"."""
    d = dec(v)
    if d is None:
        return "unknown"
    a = abs(d)
    places = nd if nd is not None else (2 if a >= 1 or a == 0 else 4 if a >= Decimal("0.01") else 8)
    body = f"{a:,.{places}f}"
    if nd is None and places == 8:
        body = body.rstrip("0").rstrip(".") if "." in body else body
    return f"{'-' if d < 0 else ''}${body}"


def num(v, default: float = 0.0) -> float:
    return DR.num(v, default)


def is_app_cid(cid) -> bool:
    """Sent by this app: premium_live's client order ids start "p5", the options desks' (delta_options_live) "o5"."""
    return str(cid or "").startswith(("p5", "o5"))


def learn_server_ip(cid, ip) -> None:
    """An order this app sent (its client order id starts "p5", an option's "o5") came from this server: remember the
    address."""
    if ip and is_app_cid(cid):
        SERVER_IPS.add(str(ip).strip())


def mask_ip(ip) -> str | None:
    """An order's address, as evidence: "this server" for this server's own (a program here), any other masked to its
    first two parts (enough to tell two sources apart). No address is ever shown in full, this server's included."""
    if not ip:
        return None
    s = str(ip).strip()
    if s == SERVER_WORD or s in SERVER_IPS:
        return SERVER_WORD
    parts = s.split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.x.x"
    return s[: max(4, len(s) // 3)] + "…"


SOURCE_WORDS = {"api": "API", "mobile_app": "Delta mobile app", "web": "Delta website", "web_app": "Delta website",
                "tradingview": "TradingView", "close_all": "Close all"}


def source_text(src, ip=None, order_source=None) -> str:
    """Where an order came from, from Delta's own order record (meta_data.source / ip / order_source)."""
    s = SOURCE_WORDS.get(str(src or "").lower(), str(src or "unknown"))
    if order_source:
        s += f" · {SOURCE_WORDS.get(str(order_source).lower(), str(order_source))}"
    m = mask_ip(ip)
    if m and str(src or "").lower() == "api":
        s += f" from {m}"
    return s


# ── the read-only Delta client ────────────────────────────────────────────────────────────────────────────────────


class ReadOnlyDelta:
    """GET requests to Delta Exchange India, and nothing else: `get` takes no method argument, so this client cannot
    place, change or cancel anything. Signed with the desks' keys (delta_rest.secrets), sent on its own connection
    pool. History reads are paced (`paced=True`: at most one every SYNC_GAP_S); a 429 makes every read wait out Delta's
    X-RATE-LIMIT-RESET before trying again, so the tracker steps aside for the desks' own requests."""

    SYNC_GAP_S = float(os.getenv("DELTA_TRACKER_SYNC_GAP_S", "1.2"))
    TIMEOUT_S = float(os.getenv("DELTA_TRACKER_TIMEOUT_S", "12"))
    KEEP = 6000

    def __init__(self, client: httpx.AsyncClient | None = None):
        self._http = client
        self._pace = asyncio.Lock()
        self._last_paced = 0.0
        self.cool_until = 0.0
        # one length for both, and more than five busy minutes: at 300 and 100 the health tab could never say more than
        # "100 of 300 failed", whatever had really failed (28 Dec 2026)
        self.lat: deque = deque(maxlen=self.KEEP)      # (at, ms, kind)
        self.fails: deque = deque(maxlen=self.KEEP)    # (at, kind, what)
        self.stats = {"ok": 0, "failed": 0, "rate_limited": 0, "last_ok_at": None, "last_fail_at": None,
                      "last_fail": None, "auth_ok": None, "auth_at": None, "last_429_at": None, "since": now()}

    async def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self.TIMEOUT_S, headers=dict(DR.UA))
        return self._http

    def _fail(self, kind: str, what: str) -> None:
        self.stats["failed"] += 1
        self.stats["last_fail_at"] = now()
        self.stats["last_fail"] = what[:240]
        self.fails.append((now(), kind, what[:240]))

    async def get(self, path: str, signed: bool = True, paced: bool = False) -> tuple[object, dict]:
        """(result, meta) of one GET. Raises TrackerError, whose text never holds a key or signature."""
        if not isinstance(path, str) or not path.startswith("/v2/"):
            raise TrackerError("not a Delta API path")
        kind = path.split("?")[0]
        if now() < self.cool_until:
            raise TrackerError(f"Delta's rate limit: waiting {self.cool_until - now():.0f} s more")
        if paced:
            async with self._pace:
                gap = self.SYNC_GAP_S - (time.monotonic() - self._last_paced)
                if gap > 0:
                    await asyncio.sleep(gap)
                self._last_paced = time.monotonic()
        headers = {}
        if signed:
            s = DR.secrets()
            if not (s.get("DELTA_API_KEY") and s.get("DELTA_API_SECRET")):
                raise TrackerError("Delta API keys are not configured on this server")
            ts = str(int(time.time()))
            headers = {"api-key": s["DELTA_API_KEY"], "timestamp": ts,
                       "signature": DR.sign(s["DELTA_API_SECRET"], "GET", ts, path, "")}
        http = await self._client()
        t0 = time.monotonic()
        try:
            r = await http.get((DR.BASE_URL if signed else DR.PUBLIC_URL) + path, headers=headers)
        except httpx.HTTPError as exc:
            self._fail(kind, f"{kind}: no answer ({exc.__class__.__name__})")
            raise TrackerError(f"{kind}: no answer from Delta ({exc.__class__.__name__})") from None
        ms = (time.monotonic() - t0) * 1000.0
        self.lat.append((now(), round(ms, 1), kind))
        if r.status_code == 429:
            try:
                wait_s = max(1.0, float(r.headers.get("X-RATE-LIMIT-RESET") or 0) / 1000.0)
            except ValueError:
                wait_s = 30.0
            self.cool_until = now() + min(wait_s, 300.0)
            self.stats["rate_limited"] += 1
            self.stats["last_429_at"] = now()
            self._fail(kind, f"{kind}: rate limited (429), waiting {wait_s:.0f} s")
            raise TrackerError(f"Delta's rate limit reached: waiting {wait_s:.0f} s")
        try:
            data = r.json()
        except ValueError:
            data = None
        if r.status_code != 200 or not isinstance(data, dict) or data.get("success") is False:
            err = data.get("error") if isinstance(data, dict) else None
            code = (err or {}).get("code") if isinstance(err, dict) else err
            if signed and r.status_code in (401, 403):
                self.stats["auth_ok"] = False
                self.stats["auth_at"] = now()
            self._fail(kind, f"{kind}: HTTP {r.status_code} {str(code or '')[:80]}")
            raise TrackerError(f"{kind}: Delta answered HTTP {r.status_code} {str(code or '')[:80]}".strip())
        self.stats["ok"] += 1
        self.stats["last_ok_at"] = now()
        if signed:
            self.stats["auth_ok"] = True
            self.stats["auth_at"] = now()
        return data.get("result"), (data.get("meta") or {})


C = ReadOnlyDelta()


# ── the app's records ─────────────────────────────────────────────────────────────────────────────────────────────


def db():
    """The desks' database (premium_paper._database: the box's second MongoDB); None when not configured."""
    from app.api.routes.premium_paper import _database
    return _database()


def pl():
    """premium_live, read only: its desk registry and in-memory watcher state."""
    from app.services import premium_live
    return premium_live


def desks() -> dict:
    """Every real-money desk premium_live runs now (a desk added later is picked up with no change here) on the account
    this tracker reads. 8 Dec 2026: a desk on a Delta sub-account of its own (Desk.account) is left out - the tracker
    signs with the original account's keys (delta_rest.secrets) and reads that account only. The two options desks on the
    same account have a module and records of their own: options.desks()."""
    return {k: d for k, d in pl().DESKS.items() if not getattr(d, "account", "")}


# 25 Dec 2026, the owner: a strategy deleted from a desk (premium_live.delete_picks) leaves this tracker too. Delta's own
# history still holds its orders and fills, so they are still READ and joined here - else they would look like orders sent
# outside this app, and the account would seem to differ from the records - but each such trade is marked `deleted`, and
# no tab shows it: no trade, order, fill, event, alert or strategy row. The account's own figures (the wallet, its ledger,
# each day's P&L) are Delta's and stay whole.


def _deleted_coll(database):
    return getattr(database, getattr(pl(), "DELETED_COLL", "live_deleted_strategies"), None)


def deletes_stamp() -> tuple:
    """Changes with every delete (premium_live counts them in memory): what this tracker keeps is then read again at once,
    not a minute later."""
    return tuple(sorted((getattr(pl(), "_DELETES", None) or {}).items()))


async def deleted_trades(database, desk: str) -> list[dict]:
    """The live trades of the strategies deleted from a desk, as they were recorded, each marked `deleted`."""
    coll = _deleted_coll(database)
    if coll is None:
        return []
    return [{**x["doc"], "deleted": True} async for x in coll.find({"kind": "trade", "desk": desk, "mode": "live"}, {"doc": 1})
            if isinstance(x.get("doc"), dict)]


_WORD = re.compile(r"[A-Za-z0-9][\w-]*")


class Gone:
    """The strategies deleted from the desks, and when: which stored alerts and events are about one of them. One added
    back to its desk since keeps what came after the delete; the same strategy on another desk keeps its own."""

    def __init__(self, rows: list[dict]):
        listed = {(k, f"{p.acct}|{p.mkt}") for k, d in desks().items() for p in d.picks}
        self.by: dict[tuple[str, str], list] = {}
        for x in rows:
            desk, key = str(x.get("desk")), str(x.get("key") or "|")
            sym = (x.get("pick") or {}).get("product")
            self.by.setdefault((desk, key.split("|")[0]), []).append(
                (sym, float(x.get("deleted_at") or 0), (desk, key) in listed))

    def hides(self, desk, at, strategy=None, product=None, text=None) -> bool:
        """Is this about a deleted strategy? By its strategy or, where it names none, the words of its title."""
        if not self.by or not desk:
            return False
        for name in {strategy} if strategy else set(_WORD.findall(str(text or ""))):
            for sym, t, back in self.by.get((desk, name), ()):
                if (not product or not sym or product == sym) and (not back or float(at or 0) <= t):
                    return True
        return False


async def gone(database) -> Gone:
    coll = _deleted_coll(database)
    if coll is None:
        return Gone([])
    return Gone([x async for x in coll.find({"kind": "strategy"}, {"desk": 1, "key": 1, "deleted_at": 1, "pick": 1})])


# the names the desks' page shows (two books are both titled "Premium Strategies Set 01": the coin tells them apart)
DESK_NAMES = {"crypto": "Bitcoin desk", "gold": "Gold desk", "premium_btc": "Premium 7 Strategies",
              "premium_gold": "Premium Gold Strategies", "premium_set01": "Premium Strategies Set 01 (bitcoin)",
              "premium_gold_set01": "Premium Strategies Set 01 (gold)"}


def desk_title(key: str | None) -> str:
    if key in DESK_NAMES:
        return DESK_NAMES[key]
    d = desks().get(key or "") or _options().desks().get(key or "")
    return d.title if d else (key or "—")


def _options():
    """The options desks' records (options.py; imported when needed, as it uses this module)."""
    from app.services.delta_tracker import options
    return options


def all_products() -> list[str]:
    return sorted({p for d in desks().values() for p in d.products})


# ── which desk, trade and role an order belongs to ────────────────────────────────────────────────────────────────

CID_LEN = 30
ROLE1 = {"x": "close", "f": "offset", "s": "stop", "t": "target"}
ROLE_WORDS = {"entry": "Entry", "close": "Close (market)", "offset": "Offset of an extra leg fill",
              "stop": "Stop-loss", "target": "Take-profit", "stop2": "Stop-loss (replaced)",
              "target2": "Take-profit (replaced)", "stop_rotated": "Stop-loss (put back on Delta)",
              "safety": "Safety stop (whole position)", "fix_close": "Close unmanaged (page)", "fix_match": "Match (page)",
              "settlement": "Settled by Delta at expiry", "unknown": "This app's id, role unknown"}
_TAIL = re.compile(r"^(r|z)(\d+)$")


def cid_base(salt: str, trade_id: str) -> str:
    """premium_live._cid's hash before its suffix: "p5" + sha1(salt + trade id)."""
    return "p5" + hashlib.sha1((salt + str(trade_id)).encode()).hexdigest()


def role_of(cid: str, base: str) -> str:
    """The role of one of a trade's orders from its client order id (premium_live._cid's suffixes)."""
    if cid == base[:CID_LEN]:
        return "entry"
    for n in (1, 2, 3, 4, 5, 6):
        if cid[: CID_LEN - n] != base[: CID_LEN - n]:
            continue
        tail = cid[CID_LEN - n:]
        if n == 1 and tail in ROLE1:
            return ROLE1[tail]
        if tail == "s2":
            return "stop2"
        if tail == "t2":
            return "target2"
        m = _TAIL.match(tail)
        if m:
            return "stop_rotated" if m.group(1) == "r" else "safety"
    return "unknown"


EXIT_ROLES = frozenset({"close", "stop", "target", "stop2", "target2", "stop_rotated"})
STOP_ROLES = frozenset({"stop", "stop2", "stop_rotated"})
TARGET_ROLES = frozenset({"target", "target2"})


class CidMap:
    """Client order id -> (desk, trade, role), for every live trade of every desk, each product's safety stop, the page's
    fixes and (28 Dec 2026) every leg of the options desks. Rebuilt at most every TTL_S (about 4,000 hashes and one
    indexed read a desk, and an id for each try of an option leg)."""

    TTL_S = 60.0

    def __init__(self):
        self.at = 0.0
        self.by24: dict[str, tuple[str, str, str]] = {}     # cid[:24] -> (desk | "safety", trade id | product, base)
        self.gone: set[str] = set()                         # the cid[:24] of deleted strategies' trades (25 Dec 2026)
        self.stamp: tuple = ()
        self.fixes: dict[str, dict] = {}
        self.opt: dict[str, tuple[str, str, int]] = {}      # an option order's id -> (desk, leg, the leg's side)
        self._lock = asyncio.Lock()

    async def refresh(self, database=None, force: bool = False) -> None:
        stamp = deletes_stamp()
        if not force and now() - self.at < self.TTL_S and self.stamp == stamp:
            return
        async with self._lock:
            if not force and now() - self.at < self.TTL_S and self.stamp == stamp:
                return
            database = database if database is not None else db()
            if database is None:
                return
            m: dict[str, tuple[str, str, str]] = {}
            dead: set[str] = set()
            old = _deleted_coll(database)
            for k, d in desks().items():
                async for t in getattr(database, d.trades_coll).find({"mode": "live"}, {"_id": 1}):
                    b = cid_base(d.cid_salt, t["_id"])
                    m[b[:24]] = (k, str(t["_id"]), b)
                if old is not None:
                    async for t in old.find({"kind": "trade", "desk": k, "mode": "live"}, {"trade_id": 1}):
                        b = cid_base(d.cid_salt, t["trade_id"])
                        if b[:24] not in m:             # a delete cut short leaves the trade on its desk too: still its own
                            m[b[:24]] = (k, str(t["trade_id"]), b)
                            dead.add(b[:24])
            salts = sorted({d.cid_salt for d in desks().values()})
            for sym in all_products():
                for salt in salts:
                    b = cid_base(salt, f"safety|{sym}")
                    m[b[:24]] = ("safety", sym, b)
            fixes = {}
            coll = getattr(database, "live_books_fixes", None)
            if coll is not None:
                async for f in coll.find({}, {"cid": 1, "kind": 1, "product": 1, "at": 1}):
                    if f.get("cid"):
                        fixes[str(f["cid"])] = f
            opt = await _options().cid_map(database)
            self.by24, self.gone, self.fixes, self.opt, self.stamp, self.at = m, dead, fixes, opt, stamp, now()

    def who(self, cid, side=None) -> dict:
        """{"kind": app | safety | fix | outside | unknown_app, "desk", "trade_id", "role"} for one client order id; and
        "deleted" for an order of a deleted strategy's trade (known here, shown nowhere). `side` (the order's: buy or
        sell) tells an option leg's entry from its close, whose ids say only which leg they are of."""
        c = str(cid or "")
        if c.startswith("o5"):
            leg = self.opt.get(c)
            if leg is None:
                return {"kind": "unknown_app", "desk": None, "trade_id": None, "role": "unknown"}
            closing = side in ("buy", "sell") and (1 if side == "buy" else -1) != leg[2]
            return {"kind": "app", "desk": leg[0], "trade_id": leg[1], "role": "close" if closing else "entry", "opt": True}
        if not c.startswith("p5"):
            return {"kind": "outside", "desk": None, "trade_id": None, "role": None}
        f = self.fixes.get(c)
        if f is not None:
            return {"kind": "fix", "desk": None, "trade_id": None,
                    "role": "fix_match" if f.get("kind", "").startswith("match") else "fix_close"}
        hit = self.by24.get(c[:24])
        if hit is None:
            tail = c[-1:]
            role = "fix_close" if tail == "u" else "fix_match" if tail == "m" else "unknown"
            return {"kind": "fix" if role != "unknown" else "unknown_app", "desk": None, "trade_id": None, "role": role}
        desk, tid, base = hit
        if desk == "safety":
            return {"kind": "safety", "desk": None, "trade_id": None, "role": "safety", "product": tid}
        out = {"kind": "app", "desk": desk, "trade_id": tid, "role": role_of(c, base)}
        if c[:24] in self.gone:
            out["deleted"] = True
        return out


CIDS = CidMap()


def side_word(side) -> str:
    return "Long" if (side or 0) > 0 else "Short" if (side or 0) < 0 else "Flat"


def sgn(v) -> int:
    return (v > 0) - (v < 0)
