"""Market data for the module - READ ONLY, and nothing new subscribed or written to a shared store.

Tier A - the streamed universe (the ~200 most traded names) and the 19 indices: closed 5-minute
         bars from the shared 5-minute store (filled by the one Angel WebSocket every desk shares),
         minute bars and the last price from the same stream. No extra request at all.
Tier B - a stock outside it that has qualifying news: its 5-minute candles from Angel's candle
         API (a bounded number of names, `TIER_B_MAX`, one request per name per closed 5-minute
         bar) kept in THIS module's memory, never merged into the shared store.

Quotes for an entry or an exit: Angel FULL quotes (the five-level book), fetched after the
decision. A quote older than QUOTE_MAX_AGE_S is not executable.

Nothing here places, modifies or cancels an order.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from app.services.news_intraday import config

logger = logging.getLogger("news_intraday.data")
IST = config.IST

stats: dict = {"candle_calls": 0, "candle_errors": 0, "quote_calls": 0, "quote_errors": 0,
               "last_quote_error": None, "last_candle_error": None}

_members: dict = {"day": None, "by_symbol": {}}
_instr: dict[str, dict | None] = {}
_tier_b: dict[str, dict] = {}          # symbol -> {"rows": [...], "through": epoch, "history_day": iso}
_sector_map: dict = {"day": None, "map": {}, "names": {}}


# ── who is who ──────────────────────────────────────────────────────────────────────

async def universe() -> dict[str, dict]:
    """Today's streamed universe, symbol -> member (token, exchange, cas, turnover_cr)."""
    from app.services import intraday_universe
    day = datetime.now(IST).date().isoformat()
    if _members["day"] != day or not _members["by_symbol"]:
        try:
            mem = await intraday_universe.members()
            _members.update(day=day, by_symbol={m["symbol"]: m for m in mem})
        except Exception:  # noqa: BLE001
            logger.warning("news_intraday: universe unavailable", exc_info=True)
    return _members["by_symbol"]


async def instrument(symbol: str) -> dict | None:
    """An NSE equity's Angel token from the instrument master (read-only), cached per process."""
    if symbol in _instr:
        return _instr[symbol]
    doc = None
    try:
        from app.core.db import instruments_collection
        d = await instruments_collection.find_one(
            {"symbol": symbol.upper(), "asset_class": "EQUITY", "angel_token": {"$ne": None}},
            {"symbol": 1, "angel_token": 1, "angel_exchange": 1, "series": 1, "is_cas_enabled": 1, "name": 1})
        if d:
            doc = {"symbol": d["symbol"], "token": str(d["angel_token"]), "exchange": d.get("angel_exchange") or "NSE",
                   "series": d.get("series"), "cas": bool(d.get("is_cas_enabled")), "name": d.get("name")}
    except Exception:  # noqa: BLE001
        logger.warning("news_intraday: instrument lookup failed for %s", symbol, exc_info=True)
        return None
    _instr[symbol] = doc
    return doc


async def sectors(symbols: list[str]) -> tuple[dict[str, str | None], dict[str, str | None]]:
    """symbol -> niftyindices industry and company name, from the stock universe (read-only)."""
    day = datetime.now(IST).date().isoformat()
    if _sector_map["day"] != day:
        _sector_map.update(day=day, map={}, names={})
    want = [s for s in symbols if s not in _sector_map["map"]]
    if want:
        try:
            from app.core.db import stock_universe_collection
            async for d in stock_universe_collection.find({"symbol": {"$in": want}}, {"symbol": 1, "sector": 1,
                                                                                        "name": 1}):
                _sector_map["map"][d["symbol"]] = d.get("sector")
                _sector_map["names"][d["symbol"]] = d.get("name")
        except Exception:  # noqa: BLE001
            logger.warning("news_intraday: stock universe lookup failed", exc_info=True)
        for s in want:
            _sector_map["map"].setdefault(s, None)
    return ({s: _sector_map["map"].get(s) for s in symbols}, {s: _sector_map["names"].get(s) for s in symbols})


_INDUSTRY_WORDS = (
    (("bank", "financ", "nbfc", "insurance", "capital market", "broking", "asset management"), "FINNIFTY"),
    (("software", "information technology", "it -", "it services", "computers"), "NIFTYIT"),
    (("pharma", "health", "hospital", "diagnostic", "drug"), "NIFTYPHARMA"),
    (("auto", "tyre", "two wheel"), "NIFTYAUTO"),
    (("metal", "steel", "mining", "alumin", "copper", "zinc"), "NIFTYMETAL"),
    (("oil", "gas", "power", "energy", "refiner", "petro", "coal"), "NIFTYENERGY"),
    (("realty", "real estate"), "NIFTYREALTY"),
    (("media", "entertainment", "broadcast", "publishing"), "NIFTYMEDIA"),
    (("fmcg", "consumer goods", "food", "beverage", "tobacco", "personal care"), "NIFTYFMCG"),
    (("cement", "chemical", "fertili", "paper"), "NIFTYCOMMODITIES"),
    (("infra", "construction", "capital goods", "engineering", "telecom", "defence", "electrical equipment",
      "industrial"), "NIFTYINFRA"),
    (("durable", "textile", "retail", "apparel", "jewel", "hotel", "consumer services"), "NIFTYCONSUMPTION"),
)


def sector_index(industry: str | None, nse_industry: str | None = None) -> str:
    """The NSE sectoral index a stock is read against (NIFTY when nothing maps)."""
    from app.services import intraday_universe
    idx = intraday_universe.sector_index(industry)
    if idx != "NIFTY" or not nse_industry:
        return idx
    low = nse_industry.lower()
    for words, name in _INDUSTRY_WORDS:
        if any(w in low for w in words):
            return name
    return "NIFTY"


# ── bars ────────────────────────────────────────────────────────────────────────────

def stream_bars(symbol: str, now: datetime) -> list[tuple]:
    """Closed 5-minute bars of a streamed symbol (an index or a universe stock)."""
    from app.services.intraday_store import store5
    s = store5.series(symbol, "5m", None, now)
    return list(zip(s.epochs, s.o, s.h, s.l, s.c, s.v))


async def tier_b_bars(symbol: str, token: str, exchange: str, now: datetime) -> list[tuple]:
    """Closed 5-minute bars of a stock the stream does not carry, from Angel's candle API.

    Ten sessions of history once a day, then only the bars since the last one held. A failed
    call keeps what is held (the caller sees the last bar's time and decides it is stale)."""
    from app.services.angel_client import angel_client
    from app.services.intraday_store import rows_from_angel
    day = now.astimezone(IST).date().isoformat()
    st = _tier_b.setdefault(symbol, {"rows": [], "through": 0, "history_day": None})
    cutoff = int(now.timestamp()) - 300          # a bar starting at or before this has closed
    if st["history_day"] != day:
        frm = (now.astimezone(IST) - timedelta(days=16)).strftime("%Y-%m-%d 09:15")
    elif st["through"] >= cutoff - 300:
        return [r for r in st["rows"] if r[0] <= cutoff]
    else:
        frm = datetime.fromtimestamp(st["through"], IST).strftime("%Y-%m-%d %H:%M")
    to = now.astimezone(IST).strftime("%Y-%m-%d %H:%M")
    try:
        stats["candle_calls"] += 1
        raw = await angel_client.candles(exchange, token, "5", frm, to)
        # Angel also returns the bar still forming: keep only bars that had closed when asked,
        # or a half-built bar would be held as if it were final.
        rows = [r for r in rows_from_angel(raw, minutes=5) if r[0] + 300 <= int(now.timestamp())]
        merged = {r[0]: r for r in st["rows"]}
        for r in rows:
            merged[r[0]] = r
        st["rows"] = [merged[k] for k in sorted(merged)][-900:]
        st["through"] = st["rows"][-1][0] if st["rows"] else 0
        st["history_day"] = day
    except Exception as exc:  # noqa: BLE001
        stats["candle_errors"] += 1
        stats["last_candle_error"] = f"{type(exc).__name__}: {exc}"[:200]
        logger.info("news_intraday: tier-B candles for %s failed: %s", symbol, exc)
    return [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in st["rows"] if r[0] <= cutoff]


def cached_bars(symbol: str, now: datetime) -> list[tuple]:
    """Closed bars already held - this module's memory for an unstreamed name, else the shared
    5-minute store. Never a request (the page's charts use this)."""
    cutoff = int(now.timestamp()) - 300
    held = _tier_b.get(symbol)
    if held and held.get("rows"):
        return [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in held["rows"] if r[0] <= cutoff]
    try:
        return stream_bars(symbol, now)
    except Exception:  # noqa: BLE001 - not streamed: nothing to draw
        return []


def drop_tier_b(keep: set[str]) -> None:
    for sym in list(_tier_b):
        if sym not in keep:
            _tier_b.pop(sym, None)


def tier_b_symbols() -> list[str]:
    return sorted(_tier_b)


# ── quotes ──────────────────────────────────────────────────────────────────────────

def stream_quote(symbol: str, now: datetime) -> dict | None:
    """The stream's last price when both its exchange time and its receipt are fresh."""
    from app.services.angel_stream import stream
    st = stream.states.get(symbol)
    if st is None or not stream.connected or st.last_ltp is None:
        return None
    received = float(getattr(st, "last_price_received_at", 0) or 0)
    exch = float(getattr(st, "last_price_exchange_at", 0) or 0)
    ts = now.timestamp()
    if ts - received > config.QUOTE_MAX_AGE_S or ts - exch > config.QUOTE_MAX_AGE_S:
        return None
    return {"ltp": float(st.last_ltp), "received_at": received, "exchange_at": exch, "source": "stream",
            "day_high": st.day_high, "day_low": st.day_low, "prev_close": st.prev_close, "day_open": st.day_open}


def stream_minutes(symbol: str, since: int) -> list[tuple]:
    from app.services.intraday_fills import stream_minutes as sm
    return sm(symbol, since)


def stream_day(symbol: str) -> dict | None:
    from app.services.angel_stream import stream
    return stream.day_stats(symbol)


def _parse_trade_time(s) -> float | None:
    if not s:
        return None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(s).strip()[:20], fmt).replace(tzinfo=IST).timestamp()
        except ValueError:
            continue
    return None


async def full_quotes(instruments: list[dict]) -> dict[str, dict]:
    """token -> FULL quote (ltp, bid/ask, five-level depth, day OHLC, trade time) with
    `received_at` (when this process got it) and `trade_at` (the exchange's last trade time).
    One paced request per 50 tokens. Never raises: a failure returns what it has."""
    from app.services.angel_client import angel_client
    by_ex: dict[str, list[str]] = {}
    for ins in instruments:
        if ins.get("token"):
            by_ex.setdefault(ins.get("exchange") or "NSE", []).append(str(ins["token"]))
    if not by_ex:
        return {}
    try:
        if not angel_client.configured():
            return {}
    except Exception:  # noqa: BLE001
        return {}
    out: dict[str, dict] = {}
    try:
        stats["quote_calls"] += 1
        got = await angel_client.full_quote(by_ex)
        now = time.time()
        for tok, q in (got or {}).items():
            q = dict(q)
            q["received_at"] = now
            q["trade_at"] = _parse_trade_time(q.get("trade_time"))
            q["source"] = "angel_full"
            out[str(tok)] = q
    except Exception as exc:  # noqa: BLE001
        stats["quote_errors"] += 1
        stats["last_quote_error"] = f"{type(exc).__name__}: {exc}"[:200]
        logger.info("news_intraday: FULL quote failed: %s", exc)
    return out


def executable(q: dict | None, now: datetime, after: datetime | None = None) -> tuple[bool, str]:
    """Is this quote good enough to fill against? It must have been RECEIVED after the decision
    (`after`) and be fresh; a FULL quote must also show a recent last trade."""
    if not q or not q.get("ltp"):
        return False, "no quote"
    rec = float(q.get("received_at") or 0)
    if after is not None and rec < after.timestamp():
        return False, "quote received before the decision"
    if now.timestamp() - rec > config.QUOTE_MAX_AGE_S:
        return False, "quote too old"
    if q.get("source") == "angel_full":
        ta = q.get("trade_at")
        if ta is not None and now.timestamp() - ta > 180:
            return False, "no trade in the last 3 minutes"
    if q.get("source") == "stream":
        ex = float(q.get("exchange_at") or 0)
        if now.timestamp() - ex > config.QUOTE_MAX_AGE_S:
            return False, "exchange time too old"
    return True, "ok"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
