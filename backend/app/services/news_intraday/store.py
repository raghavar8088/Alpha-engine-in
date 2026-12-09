"""The module's own database: every record it keeps, and nothing of any other module's.

Database `alpha_engine_news_intraday` on the box's second MongoDB (FACTORY_MONGO_URL). Without
that URL the module is OFF (`config.ENABLED`): it never falls back to Atlas.

  news_intraday_events             one document per exchange announcement (its classification and scores)
  news_intraday_candidates         a stock under watch for a session because of an event group
  news_intraday_signals            a strategy's confirmed setup - unique by its entry identity
  news_intraday_accounts           the eight Rs 10 lakh accounts (capital events, halts, cool-downs)
  news_intraday_positions          THE ledger: every paper position, OPEN / CLOSED / EXIT_FAILED
  news_intraday_trades             the fills behind those positions (entry, exit) - the audit trail
  news_intraday_daily_performance  one row per strategy per session, written at 15:45
  news_intraday_equity_curve       one closing-equity point per strategy per session
  news_intraday_settings           versioned settings (strategy params, risk, module controls)
  news_intraday_rejections         setups that triggered and were refused, with the reason
  news_intraday_reactions          how a stock moved 5/15/30/60 minutes and to the close after news -
                                   measured after the session, never read by an entry decision
  news_intraday_fundamentals       its own copy of the screener.in figures it judged news against
  news_intraday_health             heartbeats, counters, the leader lease, recent errors

Account balances are DERIVED from the positions (and the account's capital events) every time
they are read, so there is no second balance that can drift from the ledger or double-count.
"""
from __future__ import annotations

import logging

from app.services.news_intraday import config

logger = logging.getLogger("news_intraday.store")

EVENTS = "news_intraday_events"
CANDIDATES = "news_intraday_candidates"
SIGNALS = "news_intraday_signals"
ACCOUNTS = "news_intraday_accounts"
POSITIONS = "news_intraday_positions"
TRADES = "news_intraday_trades"
DAILY = "news_intraday_daily_performance"
EQUITY = "news_intraday_equity_curve"
SETTINGS = "news_intraday_settings"
REJECTIONS = "news_intraday_rejections"
REACTIONS = "news_intraday_reactions"
FUNDAMENTALS = "news_intraday_fundamentals"
HEALTH = "news_intraday_health"

ALL = (EVENTS, CANDIDATES, SIGNALS, ACCOUNTS, POSITIONS, TRADES, DAILY, EQUITY, SETTINGS,
       REJECTIONS, REACTIONS, FUNDAMENTALS, HEALTH)

_handle = None
_override = None          # tests: a mongomock_motor database
_indexed = False


def use(database) -> None:
    """Point the module at another database handle (the verification script's in-memory one)."""
    global _override, _indexed
    _override, _indexed = database, False


def db():
    global _handle
    if _override is not None:
        return _override
    if _handle is None:
        from motor.motor_asyncio import AsyncIOMotorClient
        # tz_aware: every datetime read back is UTC-aware, so it compares with `now` directly.
        _handle = AsyncIOMotorClient(config.MONGO_URL, serverSelectionTimeoutMS=5000,
                                     maxPoolSize=6, tz_aware=True)[config.MONGO_DB]
    return _handle


def available() -> bool:
    return _override is not None or config.ENABLED


def coll(name: str):
    return db()[name]


async def ensure_indexes() -> bool:
    """Create the indexes once. Never raises: a failure is logged and retried on the next call."""
    global _indexed
    if _indexed or not available():
        return _indexed
    try:
        d = db()
        await d[EVENTS].create_index([("symbol", 1), ("disseminated_at", -1)], name="sym_time")
        await d[EVENTS].create_index([("session_day", 1), ("status", 1)], name="session_status")
        await d[EVENTS].create_index([("first_received_at", -1)], name="received")
        await d[EVENTS].create_index([("group_id", 1)], name="group")
        await d[EVENTS].create_index([("fingerprint", 1)], name="fingerprint")
        # Low-value events (routine compliance, duplicates) carry purge_at and expire; anything a
        # strategy looked at never gets the field and is kept.
        await d[EVENTS].create_index("purge_at", expireAfterSeconds=0, name="purge")
        await d[CANDIDATES].create_index([("session", 1), ("symbol", 1)], name="session_symbol")
        await d[SIGNALS].create_index([("session", 1), ("strategy_id", 1)], name="session_strategy")
        await d[POSITIONS].create_index("entry_key", unique=True, name="entry_identity")
        await d[POSITIONS].create_index([("strategy_id", 1), ("status", 1)], name="strategy_status")
        await d[POSITIONS].create_index([("status", 1)], name="status")
        await d[POSITIONS].create_index([("opened_on", 1), ("strategy_id", 1)], name="session_strategy")
        await d[POSITIONS].create_index([("closed_at", -1)], name="closed")
        await d[TRADES].create_index([("position_id", 1)], name="position")
        await d[DAILY].create_index([("day", 1)], name="day")
        await d[EQUITY].create_index([("strategy_id", 1), ("day", 1)], name="strategy_day")
        await d[SETTINGS].create_index([("kind", 1), ("strategy_id", 1), ("version", -1)], name="current")
        await d[REJECTIONS].create_index([("session", 1), ("strategy_id", 1)], name="session_strategy")
        await d[REJECTIONS].create_index("purge_at", expireAfterSeconds=0, name="purge")
        await d[REACTIONS].create_index([("session", 1)], name="session")
        _indexed = True
    except Exception:  # noqa: BLE001 - a missing index costs speed, never the app's start-up
        logger.warning("news_intraday: index creation failed; retried later", exc_info=True)
    return _indexed
