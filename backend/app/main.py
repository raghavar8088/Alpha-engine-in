import asyncio
import base64
import json
import logging
from datetime import datetime
import os
import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import get_current_user
from app.api.routes import (
    ath_trading,
    diagnostics,
    gold_desk,
    index_intraday,
    natgas_book,
    fundamentals,
    pattern,
    pattern_books,
    book_resets,
    desk_history,
    swing_trading,
    nifty_scalp,
    ai,
    backtest,
    broker,
    bullish_stocks,
    chart_data,
    commodity,
    commodity_positions,
    commodity_prelive,
    fno_positions,
    angel_commodity,
    intraday_data,
    intraday_focus,
    intraday_lab,
    intraday_ops,
    live,
    live_intraday,
    live_trading,
    long_horizon,
    instrument_search,
    manual_positions,
    market_data,
    main_control,
    banknifty_desk,
    modules,
    momentum,
    options,
    paper_trading,
    portfolio,
    prelive,
    prelive_selling,
    research,
    risk,
    screener,
    selection,
    swing_signals,
    stock_desk,
    stock_desk_books,
    selling_paper_books,
    live_paper,
    zero_hero,
    stocks_range,
    strategy_factory,
    strategy_rank,
    strategies,
    telegram_signals,
    trending_stocks,
    watchlist,
)
from app.api.routes.broker import _get_dhan_client
from app.core.config import settings
from app.core.db import (
    live_watchlist_collection,
    market_data_snapshot_collection,
    strategy_runs_collection,
)
from app.services import chart_cache, chart_workspace
from app.ws import broker_manager
from app.ws.manager import manager

logger = logging.getLogger("dhan_totp_refresh")

app = FastAPI(title="TradingAI API")

# Dhan access tokens expire in 24h (SEBI-mandated, fixed regardless of auth method)
# and Dhan permits exactly ONE active token per account — minting a new one can pull
# the token out from under whoever else is holding it (prelive-service rotates its
# own). So this loop wakes often but mints rarely: it only logs in when the stored
# token is missing, unreadable, or nearly expired. Refreshing unconditionally on
# startup is what turned an ordinary container redeploy into a token tug-of-war.
DHAN_TOKEN_CHECK_INTERVAL_SECONDS = 60 * 60
DHAN_TOKEN_REFRESH_MARGIN_SECONDS = 2 * 60 * 60


def _token_seconds_remaining(access_token: str) -> float | None:
    """Seconds left on Dhan's JWT, or None if the claim can't be read.

    Unverified decode on purpose — Dhan validates the token on every call; all we
    need here is the `exp` claim to decide whether a refresh is due.
    """
    try:
        segment = access_token.split(".")[1]
        payload = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
        exp = payload.get("exp")
        return float(exp) - time.time() if exp else None
    except Exception:
        return None


async def _stored_token_seconds_remaining() -> float | None:
    """Life left on the token already in storage; None if there isn't a usable one."""
    try:
        user = await get_current_user()
        client = await _get_dhan_client(str(user["_id"]))
    except Exception:
        return None
    return _token_seconds_remaining(client.access_token)


async def _dhan_token_refresh_loop() -> None:
    from app.services import dhan_token

    while True:
        try:
            remaining = await _stored_token_seconds_remaining()
            if remaining is None or remaining <= DHAN_TOKEN_REFRESH_MARGIN_SECONDS:
                # Mint through dhan_token.refresh_locked — the SAME cross-process Redis
                # lock that _get_dhan_client and the manual /refresh-token route already
                # use. The old code called totp_login() + store_dhan_credentials() here
                # directly, which was a second, UNLOCKED minting path racing the locked
                # ones: exactly the "token tug-of-war" (one active Dhan token per account,
                # so every unsynchronised login invalidates the others) that dhan_token
                # was built to end. This loop keeps its proactive 2h margin — it just no
                # longer mints outside the lock.
                user = await get_current_user()
                minted = await dhan_token.refresh_locked(str(user["_id"]))
                if minted:
                    logger.info("Dhan access token refreshed via TOTP (under lock)")
                else:
                    logger.info("Dhan token refresh deferred — another owner minted, or auth in cooldown")
            else:
                logger.info("Dhan token still valid for %.1fh — leaving it alone", remaining / 3600)
        except Exception:
            logger.exception("Dhan TOTP auto-refresh failed — will retry next cycle")
        await asyncio.sleep(DHAN_TOKEN_CHECK_INTERVAL_SECONDS)


# Every desk writes an equity snapshot on each scheduler tick (~every 180s). Left alone
# that is a few hundred rows per desk per day, forever — and with a dozen desks it is what
# filled a 512MB Atlas tier and blocked ALL writes, taking the whole app down. These
# collections are for charting recent history, not a permanent record, so they expire.
# Same for the high-churn snapshot/log collections.
# Every desk filters positions on these; without them each summary is a collection scan
# that gets slower as history grows. Cheap to create, idempotent, safe to re-run.
DESK_INDEXES: dict[str, list] = {
    "nifty_scalp_positions": [[("status", 1)], [("strategy_id", 1), ("status", 1)], [("closed_on", 1)], [("timeframe", 1)]],
    "nifty_scalp_paper_positions": [[("status", 1)], [("strategy_id", 1), ("status", 1)], [("closed_on", 1)], [("opened_on", 1), ("status", 1)]],
    "nifty_scalp_paper_trades": [[("strategy_id", 1)], [("closed_at", -1)]],
    "live_intraday_positions": [[("book", 1), ("status", 1)], [("strategy_id", 1), ("book", 1), ("status", 1)], [("closed_on", 1)]],
    "intraday_lab_positions": [[("status", 1)], [("strategy_id", 1), ("status", 1)], [("closed_on", 1)]],
    "live_trading_positions": [[("status", 1)], [("strategy_id", 1), ("status", 1)]],
    "swing_positions": [[("status", 1)], [("closed_on", 1)]],
    "pattern_positions": [[("status", 1)], [("strategy_id", 1), ("status", 1)], [("closed_on", 1)], [("timeframe", 1)]],
    "swing_watchlist": [[("status", 1)], [("symbol", 1), ("status", 1)]],
    "zero_hero_positions": [[("status", 1)], [("closed_on", 1)]],
    "stock_desk_positions": [[("side", 1), ("status", 1)], [("closed_on", 1)]],
    "stock_book_positions": [[("book", 1), ("status", 1)],
                             [("book", 1), ("parent_position_id", 1)]],
    "stock_book_trades": [[("book", 1), ("closed_at", -1)]],
    # ts_* is deliberately ABSENT: trending_stocks.engine.ensure_indexes() owns every
    # one of those, with names and with uniqueness. This map creates keys WITHOUT
    # names, and Mongo rejects the same key under a second name — so a collection
    # listed in both places gets whichever ran first, plus a warning on every boot.
    "screener_momentum": [[("index", 1), ("date", -1)]],
    "screener_sectors": [[("index", 1), ("date", -1)]],
    "screener_patterns": [[("index", 1), ("date", -1)]],
    "screener_breadth": [[("date", -1)]],
    "screener_bhavcopy": [[("date", -1)]],
    "screener_paper_positions": [[("family", 1), ("status", 1)], [("symbol", 1), ("status", 1)]],
    # Paper broker. Every read is scoped by account, and usually by segment or status too.
    "pt_orders": [[("account_id", 1), ("status", 1)], [("account_id", 1), ("segment", 1)], [("placed_at", -1)]],
    "pt_positions": [[("account_id", 1), ("status", 1)], [("account_id", 1), ("token", 1), ("product", 1), ("status", 1)]],
    "pt_trades": [[("account_id", 1), ("traded_on", 1)], [("account_id", 1), ("segment", 1)]],
    "pt_holdings": [[("account_id", 1), ("token", 1)]],
    "pt_ledger": [[("account_id", 1), ("kind", 1)], [("ts", -1)]],
    "ath_positions": [[("status", 1)], [("symbol", 1), ("status", 1)]],
    "ath_trades": [[("closed_on", 1)], [("symbol", 1)]],
    "ath_signals": [[("date", 1)], [("taken", 1)]],
    "screener_paper_trades": [[("family", 1)], [("closed_on", 1)]],
}


async def ensure_desk_indexes() -> None:
    from app.core.db import db as _db
    made = 0
    for coll, keys in DESK_INDEXES.items():
        for key in keys:
            try:
                await _db[coll].create_index(key, background=True)
                made += 1
            except Exception:  # noqa: BLE001 - a missing collection is not an error here
                pass
    logger.info("desk indexes ensured (%s)", made)


async def warm_mongo_pool() -> None:
    """Open the minimum pool before the first user request instead of during it."""
    from app.core.db import client as _client
    import asyncio as _asyncio
    try:
        await _asyncio.gather(*[_client.admin.command("ping") for _ in range(8)])
        logger.info("mongo pool warmed")
    except Exception:  # noqa: BLE001
        logger.warning("could not warm the mongo pool", exc_info=True)


EXPIRING_COLLECTIONS = {
    "pattern_equity": 60,
    "pattern_book_equity": 60,
    "swing_equity": 120,
    "nifty_scalp_equity": 30,
    "natgas_book_equity": 30,
    "selling_book_equity": 30,
    "gold_desk_equity": 30,
    "nifty_scalp_paper_equity": 30,
    "nifty_scalp_signals": 30,
    "stock_desk_equity": 14,
    "stock_book_equity": 14,
    "zero_hero_equity": 14,
    "live_paper_equity": 14,
    "live_trading_equity": 30,
    "intraday_lab_equity": 14,
    "prelive_equity": 30,
    "prelive_selling_equity": 30,
    "market_data_history": 7,
    "fno_stock_roll_log": 30,
    "zero_hero_signals": 30,
    # Strategy Factory: 546 strategies writing an equity point per cycle is the
    # highest-churn source in the app, so it expires soonest.
    "sf_equity": 14,
    "sf_signals": 30,
    # Trending Stocks. `ts_rejections` is by far the highest-churn row in the
    # module — one aggregated document per scan cycle, every few minutes — and it
    # exists to answer "why did nothing trade TODAY", so a week is all it needs.
    "ts_equity": 14,
    "ts_signals": 30,
    "ts_rejections": 7,
    "ts_evidence": 180,
    # Stock Screener snapshots. Every one of these is DERIVED from `bars` +
    # `stock_universe` and can be recomputed at any time, so they expire freely.
    # Sector rotation is kept longest: the whole point of the board is how a
    # sector's RANK moves over months, which needs the history behind it.
    "screener_momentum": 90,
    # The bhavcopy is a cache of a public archive; 120 days is enough for the rolling
    # delivery averages and it re-downloads on demand.
    "screener_bhavcopy": 120,
    "screener_paper_equity": 30,
    # Equity snapshots are for charting; the ATH desk's TRADES are the record and never expire.
    "ath_equity": 60,
    "ath_signals": 90,
    "screener_patterns": 90,
    "screener_breadth": 365,
    "screener_sectors": 365,
}


@app.on_event("startup")
async def ensure_ttl_indexes() -> None:
    """Give the high-churn snapshot collections a TTL so they cannot grow without bound.

    Mongo expires on a DATE field, and these collections do not agree on its name — most
    write `ts`, market_data_history writes `recorded_at`. The previous version assumed `ts`
    everywhere, so it built an index on a field that collection does not have; that expires
    nothing, and it grew to 37 days against a 7-day policy until it filled the cluster. So
    the field is now DETECTED from a real document, and a collection with no date field is
    reported rather than given an index that silently does nothing."""
    from app.core.db import db

    candidates = ("ts", "recorded_at", "created_at", "closed_at", "opened_at", "date")
    for name, days in EXPIRING_COLLECTIONS.items():
        try:
            doc = await db[name].find_one({}, {c: 1 for c in candidates})
            if not doc:
                continue                      # empty collection; nothing to expire yet
            field = next((c for c in candidates
                          if isinstance(doc.get(c), datetime)), None)
            if field is None:
                logger.warning("TTL on %s skipped: no date field among %s",
                               name, ", ".join(candidates))
                continue
            await db[name].create_index(field, expireAfterSeconds=days * 24 * 3600,
                                        name=f"{name}_ttl")
        except Exception as exc:  # a conflicting index or a blocked cluster must not stop boot
            logger.warning("TTL index on %s skipped (%s)", name, str(exc)[:140])


@app.on_event("startup")
async def startup_warm_and_index() -> None:
    """Pay the Atlas handshake and the index creation here, not inside the first request
    a user makes. Both are idempotent and neither may block the app from starting."""
    try:
        await warm_mongo_pool()
        await ensure_desk_indexes()
    except Exception:  # noqa: BLE001
        logger.warning("startup warm/index step failed; serving anyway", exc_info=True)


@app.on_event("startup")
async def start_memory_hygiene() -> None:
    """Keep the heap from ratcheting, and stop paying for 40 idle threads.

    The container thrashes at its 800 MB cap long before it runs out of real work — see
    app/core/memory.py for the measurements. Two things happen here.

    First, the thread pool. Starlette sizes its default worker pool at 40 threads and this
    app is almost entirely async: the pool exists for the handful of sync calls that still
    block. Each thread is a stack plus, under glibc, a claim on its own allocator arena —
    which is the thing that ratchets. Eight is more than this app has ever needed at once,
    and it is a ceiling rather than a reservation, so nothing is slower for having fewer.

    Second, the trim timer, which hands freed pages back to the kernel instead of leaving
    them on a free list the container is still being charged for."""
    try:
        import anyio.to_thread

        limiter = anyio.to_thread.current_default_thread_limiter()
        before = limiter.total_tokens
        limiter.total_tokens = int(os.getenv("APP_THREAD_POOL", "8"))
        logger.info("thread pool capped at %s (was %s)", limiter.total_tokens, before)
    except Exception:  # noqa: BLE001
        # A tuning knob must never be the reason the app does not boot.
        logger.warning("could not cap the thread pool", exc_info=True)

    from app.core.memory import TRIM_INTERVAL_S, trim, trim_loop

    s = trim()
    logger.info("malloc_trim %s — RSS %s MB, trimming every %ss",
                "available" if s.get("available") else "NOT AVAILABLE (no-op)",
                s.get("last_rss_mb"), TRIM_INTERVAL_S)
    asyncio.create_task(trim_loop())


@app.on_event("startup")
async def ensure_indexes() -> None:
    """No ODM here, so indexes aren't declarative — ensure the Phase 5 ones each
    startup (idempotent; init-mongo.js also declares them for a fresh install)."""
    async def _try(label, coro):
        # A blocked or full cluster refuses index writes. That must degrade, not crash:
        # every index below is an optimisation over data that already exists.
        try:
            await coro
        except Exception as exc:  # noqa: BLE001
            logger.warning("index %s skipped (%s)", label, str(exc)[:140])

    await _try("strategy_runs.run_id",
               strategy_runs_collection.create_index("run_id", unique=True))
    await _try("strategy_runs.started_at",
               strategy_runs_collection.create_index("started_at"))
    await _try("live_watchlist.symbol_timeframe",
               live_watchlist_collection.create_index([("symbol", 1), ("timeframe", 1)],
                                                      unique=True))
    await _try("chart_cache", chart_cache.ensure_indexes())
    await _try("chart_workspace", chart_workspace.ensure_indexes())
    from app.services.strategy_factory.engine import ensure_indexes as sf_ensure_indexes
    await sf_ensure_indexes()
    from app.services.trending_stocks.engine import ensure_indexes as ts_ensure_indexes
    await ts_ensure_indexes()
    # commodity_positions reached 29,192 rows with only _id_ indexed — a bare count took
    # 21s and the per-script endpoint timed out, taking the page with it.
    from app.services.commodity_engine import ensure_indexes as cmd_ensure_indexes
    await _try("commodity_engine", cmd_ensure_indexes())
    from app.services.commodity_positions import ensure_indexes as cmp_ensure_indexes
    await cmp_ensure_indexes()
    from app.services.commodity_instruments import ensure_indexes as cmi_ensure_indexes
    await cmi_ensure_indexes()
    from app.services.commodity_prelive import ensure_indexes as cmpl_ensure_indexes
    await _try("commodity_prelive", cmpl_ensure_indexes())
    from app.services.commodity_bars import ensure_indexes as cmb_ensure_indexes
    await _try("commodity_bars", cmb_ensure_indexes())
    from app.services.mcx_market import ensure_indexes as mcx_ensure_indexes
    await _try("mcx_market", mcx_ensure_indexes())
    from app.services.pattern_books_engine import ensure_indexes as pb_ensure_indexes
    await _try("pattern_books", pb_ensure_indexes())
    from app.services.selling_paper_books import ensure_indexes as sb_ensure_indexes
    await _try("selling_books", sb_ensure_indexes())
    from app.services.gold_desk import ensure_indexes as gold_ensure_indexes
    await _try("gold_desk", gold_ensure_indexes())


@app.on_event("startup")
async def start_dhan_auto_refresh() -> None:
    if settings.dhan_client_id and settings.dhan_pin and settings.dhan_totp_secret:
        asyncio.create_task(_dhan_token_refresh_loop())
        logger.info(
            "Dhan TOTP auto-refresh enabled (checks every %ss, mints only within %sh of expiry)",
            DHAN_TOKEN_CHECK_INTERVAL_SECONDS, DHAN_TOKEN_REFRESH_MARGIN_SECONDS // 3600,
        )
    else:
        logger.info("Dhan TOTP auto-refresh disabled — DHAN_CLIENT_ID/DHAN_PIN/DHAN_TOTP_SECRET not fully set")


@app.on_event("startup")
async def start_screener_pattern_warm() -> None:
    """Keep the screener's pattern board hot — see patterns.warm_loop for why."""
    from app.services.screener.patterns import WARM_ENABLED, WARM_EVERY, warm_loop

    if WARM_ENABLED:
        asyncio.create_task(warm_loop())
        logger.info("Screener pattern warm enabled (every %.0f min)", WARM_EVERY / 60)
    else:
        logger.info("Screener pattern warm disabled (SCREENER_PATTERN_WARM=0)")


@app.on_event("startup")
async def start_intraday_closeout_loop() -> None:
    """The intraday square-off, on its own task.

    It used to happen only inside each desk's manage cycle, which only ran if the shared
    intraday loop got a tick into the minutes before its 15:30 stop. On 2026-10-01 it did
    not, and every intraday position in the house was carried overnight. This loop does
    nothing but close what is due, every few seconds, from 15:00 to 15:45 IST, on every
    equity intraday desk — and records an alarm if anything is still open past its time.
    Must not raise: a startup hook that raises takes the whole backend down."""
    try:
        from app.services.intraday_session import describe, squareoff_loop

        if os.getenv("INTRADAY_CLOSEOUT_ENABLED", "1") != "0":
            asyncio.create_task(squareoff_loop())
            logger.info("Intraday close-out loop enabled — %s", describe())
        else:
            logger.warning("Intraday close-out loop DISABLED (INTRADAY_CLOSEOUT_ENABLED=0) — "
                           "intraday positions rely on each desk's own manage cycle alone")
    except Exception:  # noqa: BLE001
        logger.exception("could not start the intraday close-out loop")


@app.on_event("startup")
async def start_option_research_desk() -> None:
    """The Pre-Live upgrade (2026-10-02 plan): the option-chain recorder (real NIFTY bid/ask
    every minute), the volatility desk that incubates the pre-registered H1/H1b on paper,
    the hypothesis registry, and a one-off repair of the daily records the buying desk
    missed. Must not raise."""
    try:
        from app.services.option_hypotheses import preregister
        logger.info("option hypotheses: %s", await preregister())
    except Exception:  # noqa: BLE001
        logger.exception("option hypothesis registration failed")
    try:
        from app.services.prelive_stats import repair_missing_daily_docs
        fixed = await repair_missing_daily_docs()
        if fixed:
            logger.info("Pre-Live daily records rebuilt from trades for %s", fixed)
    except Exception:  # noqa: BLE001
        logger.exception("Pre-Live daily record repair failed")
    try:
        from app.services.option_chain_recorder import ENABLED as REC_ON, recorder_loop
        if REC_ON:
            asyncio.create_task(recorder_loop())
        from app.services.vol_desk import ENABLED as VOL_ON, vol_desk_loop
        if VOL_ON:
            asyncio.create_task(vol_desk_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the option recorder / volatility desk")
    try:
        # Index Option Buying > NIFTY BANK: the paper desk over the 2026-10 BANKNIFTY research
        from app.services.banknifty_desk import banknifty_desk_loop
        asyncio.create_task(banknifty_desk_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the NIFTY BANK desk")
    try:
        # Angel One Commodity Live Trading Data: READ-ONLY polling of the real MCX account
        from app.services.angel_commodity_ledger import angel_commodity_loop
        asyncio.create_task(angel_commodity_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the Angel commodity ledger")
    try:
        # Top-10 paper books (2026-10-27): Rs 2 lakh / Rs 10 lakh accounts copying the top 10 of
        # Zero Hero, NIFTY scalping, Index Option Buying, both stock desks and Commodity Trading.
        from app.services.top10_books import loop as top10_books_loop
        asyncio.create_task(top10_books_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the top-10 books")
    try:
        # Index Option Selling, Rs 10 lakh for EACH strategy (2026-11-13): the top 10 of the Strategy Factory · 546
        # tab and the desk's top 10, copying their parents' trades (app.services.selling_each_books).
        from app.services.selling_each_books import loop as selling_each_loop
        asyncio.create_task(selling_each_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the selling each-strategy accounts")
    try:
        # Commodity Trading rank-band books (2026-11-12): Top 5 / 5-10 / 10-15 / 15-20, Rs 10 lakh a strategy,
        # copying the desk's own trades of five frozen picks each (app.services.rank_band_books).
        from app.services.rank_band_books import loop as rank_band_books_loop
        asyncio.create_task(rank_band_books_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the rank-band books")
    try:
        # Strategy Factory · Top 10 (2026-10-27): the Factory has no running paper engine, so its
        # ten are replayed forward by the backtest's own rules; the top-10 books copy that record.
        from app.services.strategy_factory.top10_replay import loop as sf_top10_loop
        asyncio.create_task(sf_top10_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the Strategy Factory top-10 replay")
    try:
        # Strategy Factory tabs (2026-10-27): the Factory's 546 strategies on six modules' own
        # instruments - NIFTY options bought / sold, stock options, momentum stocks, Delta gold.
        from app.services.factory_desks import loop as factory_desks_loop
        asyncio.create_task(factory_desks_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start the Strategy Factory tabs")
    try:
        # Commodity Auto Positions (2026-10-30): 220 paper accounts selling an MCX option call + put
        # pair on the four minis every evening at 22:00 IST.
        from app.services.commodity_auto import loop as commodity_auto_loop
        asyncio.create_task(commodity_auto_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start Commodity Auto Positions")
    try:
        # Indian Market Option Auto Selling (2026-10-30): the same 220-account rule set on index options
        # (NIFTY 50, BANK NIFTY, SENSEX, BANKEX), 15:15 IST to 15:15 the next trading day.
        from app.services.index_auto import loop as index_auto_loop
        asyncio.create_task(index_auto_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start Indian Market Option Auto Selling")
    try:
        # Crypto Trading (2026-11-01): the top ten cryptocurrencies paper traded on Delta's perpetuals by
        # the Strategy Factory's and the Strategies module's strategies - every eligible pair, live.
        from app.services.crypto_trading.engine import loop as crypto_trading_loop
        asyncio.create_task(crypto_trading_loop())
    except Exception:  # noqa: BLE001
        logger.exception("could not start Crypto Trading")


@app.on_event("startup")
async def start_intraday_data() -> None:
    """Intraday data plumbing (Phase 1): the liquid universe, the Angel WebSocket stream that
    builds live 15-minute bars, gap-fill, the nightly reconcile against Angel's candles and
    the history backfill. Two tasks; both idle on days the exchange is shut. Must not
    raise: a startup hook that raises takes the whole backend down."""
    try:
        from app.services.angel_stream import ENABLED as STREAM_ON, stream_loop
        from app.services.intraday_data_scheduler import ENABLED as DATA_ON, intraday_data_loop
        from app.services.intraday_store import store

        if DATA_ON:
            asyncio.create_task(intraday_data_loop())
        if STREAM_ON:
            asyncio.create_task(stream_loop())
        from app.services.intraday_ops import monitor_loop
        asyncio.create_task(monitor_loop())
        from app.services.intraday_lab_engine import V2 as TOURNAMENT_V2
        if TOURNAMENT_V2 and os.getenv("INTRADAY_LAB_ENABLED", "1").lower() not in ("0", "false"):
            from app.services.intraday_v2_engine import describe as v2_describe, v2_loop
            asyncio.create_task(v2_loop())
            logger.info("Intraday tournament v2 engine started — %s",
                        {k: v2_describe()[k] for k in ("strategies", "slots_per_strategy",
                                                       "slot_notional", "paused")})
        logger.info("Intraday data: loop %s, stream %s, bar store %s (writable=%s)",
                    "on" if DATA_ON else "OFF", "on" if STREAM_ON else "OFF",
                    store.coverage([])["dir"], store.writable)
    except Exception:  # noqa: BLE001
        logger.exception("intraday data startup failed — the desks still run without it")


@app.on_event("startup")
async def start_intraday_focus() -> None:
    """Five isolated paper accounts; shares the existing real equity data feed."""
    try:
        from app.services.intraday_focus import focus_loop
        # The loop always manages existing paper positions, even with entries disabled.
        asyncio.create_task(focus_loop())
        logger.info("Intraday Focus Five paper desk started; broker orders are unavailable")
    except Exception:
        logger.exception("Intraday Focus Five startup failed")


@app.on_event("startup")
async def start_fundamental_watchlist_loop() -> None:
    """Marks the Fundamental Rating paper books and writes their daily series."""
    from app.services.fundamental_watchlist import loop as fundamental_book_loop

    if os.getenv("FUNDAMENTAL_BOOKS_ENABLED", "1") != "0":
        asyncio.create_task(fundamental_book_loop())
        logger.info("Fundamental paper books enabled — marked every 300s during the "
                    "session, daily snapshot after 15:35 IST (paper, Rs1,00,000 a name)")
    else:
        logger.info("Fundamental paper books disabled (FUNDAMENTAL_BOOKS_ENABLED=0)")


@app.on_event("startup")
async def start_intraday_lab_scheduler() -> None:
    from app.services.intraday_lab_scheduler import INTRADAY_LAB_ENABLED, TICK_SECONDS, intraday_lab_loop

    if INTRADAY_LAB_ENABLED:
        asyncio.create_task(intraday_lab_loop())
        logger.info("Intraday Strategy Lab auto-scan enabled (every %ss, market hours)", TICK_SECONDS)
    else:
        logger.info("Intraday Strategy Lab auto-scan disabled (INTRADAY_LAB_ENABLED=0)")


@app.on_event("startup")
async def start_commodity_scheduler() -> None:
    from app.services.commodity_patterns import COMMODITY_CATALOG
    from app.services.commodity_scheduler import (
        BARS_TICK_SECONDS, DESK_TICK_SECONDS, ENABLED as COMMODITY_ON,
        commodity_bars_loop, commodity_desk_loop, commodity_relabel_once, commodity_research_loop,
    )

    # The record labels (honest / stale / void / repriced) are needed whether or not the
    # desk trades, so they run even when the loops are disabled.
    asyncio.create_task(commodity_relabel_once())
    # The MCX curve recorder (every listed expiry, 3x a trading day) feeds future carry
    # research; it needs nothing from the desk and runs on its own switch.
    if os.getenv("MCX_CURVE_RECORDER", "1").lower() not in ("0", "false", "no"):
        from app.services.mcx_curve_recorder import ensure_indexes as curve_indexes, mcx_curve_loop
        await curve_indexes()
        asyncio.create_task(mcx_curve_loop())
    if COMMODITY_ON:
        asyncio.create_task(commodity_bars_loop())
        asyncio.create_task(commodity_desk_loop())
        # C4/C5: the HC1 trend book, daily hypothesis evaluation, the weekly Lab job.
        asyncio.create_task(commodity_research_loop())
        logger.info(
            "Commodity Trading desk enabled — %d pattern strategies on MCX front-month "
            "futures (bars every %ss, desk every %ss, 09:00-23:30 IST, paper)",
            len(COMMODITY_CATALOG), BARS_TICK_SECONDS, DESK_TICK_SECONDS,
        )
    else:
        logger.info("Commodity Trading desk disabled (COMMODITY_ENABLED=0)")


@app.on_event("startup")
async def start_commodity_prelive_scheduler() -> None:
    """The graduation desk above the pattern desk. Its loop starts regardless of the
    engine switch: the switch gates ENTRIES, while the loop must keep managing whatever is
    already open."""
    from app.services.commodity_prelive import SCRIPT_CAPITAL
    from app.services.commodity_prelive_scheduler import (
        ENABLED as PRELIVE_ON, TICK_SECONDS as PRELIVE_TICK, commodity_prelive_loop,
    )

    if PRELIVE_ON:
        asyncio.create_task(commodity_prelive_loop())
        logger.info(
            "Pre-Live Commodity desk loop enabled (every %ss while MCX is open) — "
            "Rs %s per contract, whole MCX lots on margin, engine ships OFF",
            PRELIVE_TICK, f"{SCRIPT_CAPITAL:,.0f}",
        )
    else:
        logger.info("Pre-Live Commodity desk loop disabled (COMMODITY_PRELIVE_SCHEDULER=0)")


@app.on_event("startup")
async def start_gold_desk_scheduler() -> None:
    """The Gold Desk's two loops — MCX while the exchange is open, Delta around the clock.

    Three tasks, not two: the Delta leg owns its own bar poller because nothing else in
    this app fetches Delta candles, while the MCX leg reads the commodity store that is
    already filled for GOLD and GOLDM. Both legs start regardless of the desk switch,
    which gates ENTRIES — an open position is exposure and still has a stop."""
    from app.services.gold_desk import VENUES
    from app.services.gold_scheduler import (
        DELTA_BARS_TICK_SECONDS, DELTA_TICK_SECONDS, ENABLED as GOLD_ON, MCX_TICK_SECONDS,
        gold_delta_bars_loop, gold_delta_loop, gold_mcx_loop,
    )

    if not GOLD_ON:
        logger.info("Gold Desk loops disabled (GOLD_DESK_SCHEDULER=0)")
        return
    asyncio.create_task(gold_mcx_loop())
    asyncio.create_task(gold_delta_bars_loop())
    asyncio.create_task(gold_delta_loop())
    logger.info(
        "Gold Desk enabled - MCX %s on Rs %s every %ss while MCX is open; Delta %s on $%s "
        "every %ss round the clock (bars every %ss). Paper, ships OFF.",
        "/".join(VENUES["mcx"].symbols), f"{VENUES['mcx'].capital:,.0f}", MCX_TICK_SECONDS,
        "/".join(VENUES["delta"].symbols), f"{VENUES['delta'].capital:,.0f}",
        DELTA_TICK_SECONDS, DELTA_BARS_TICK_SECONDS,
    )


@app.on_event("startup")
async def start_index_intraday() -> None:
    """Indian Index Intraday Trading: its own Angel stream, the minute paper engine, the
    after-close history append and daily report. Paper only — it never places an order. Main
    Control's switch gates new entries (exits and the 15:12 square-off always run). Must not
    raise: a startup hook that raises takes the whole backend down."""
    try:
        from app.services.index_intraday import paper as ii_paper
        from app.services.index_intraday import scheduler as ii_scheduler

        await ii_paper.ensure_indexes()
        ii_scheduler.start()
    except Exception:  # noqa: BLE001
        logger.exception("Index intraday startup failed — the rest of the app still runs")


@app.on_event("startup")
async def start_fno_auto_roll_scheduler() -> None:
    from app.services.fno_auto_roll import (
        ACCOUNT_NAME, ENABLED as ROLL_ENABLED, LOTS, ROLL_HHMM, SYMBOL, fno_auto_roll_loop,
    )

    if ROLL_ENABLED:
        asyncio.create_task(fno_auto_roll_loop())
        logger.info(
            "F&O auto-roll enabled — %r rolls its %s %d-lot ATM straddle daily at %s IST (paper)",
            ACCOUNT_NAME, SYMBOL, LOTS, ROLL_HHMM,
        )
    else:
        logger.info("F&O auto-roll disabled (FNO_AUTO_ROLL_ENABLED=0)")


@app.on_event("startup")
async def seed_screener_bhavcopy() -> None:
    """Delivery data for the Screener. The rolling delivery average needs history, so this
    backfills roughly a month once, then tops up daily. Background and paced — the NSE
    archive may block this host entirely, in which case delivery columns read n/a."""
    async def _run() -> None:
        await asyncio.sleep(240)  # after the universe seed and the bars backfill
        while True:
            try:
                from app.services.screener import bhavcopy

                result = await bhavcopy.backfill()
                logger.info("Screener bhavcopy: %s", result)
            except Exception:
                logger.exception("Screener bhavcopy backfill failed — delivery reads n/a")
            await asyncio.sleep(12 * 3600)

    asyncio.create_task(_run())


@app.on_event("startup")
async def start_ath_trading() -> None:
    """All Time High Trading: buys Rs1,00,000 of any NSE stock above Rs1,000cr market cap
    the day it prints a new all-time high, then holds to +20% or -20% and nothing else."""
    from app.services.ath_trading import (
        ENABLED as ATH_ON, MIN_MARKET_CAP, PER_POSITION,
        STOP_PCT, TARGET_PCT,
    )
    from app.services.ath_scheduler import SCAN_SECONDS, ath_scan_loop, ath_seed_loop

    if ATH_ON:
        asyncio.create_task(ath_scan_loop())
        asyncio.create_task(ath_seed_loop())
        logger.info(
            "All Time High Trading enabled — Rs%s per position, +%g%%/-%g%% exits only, "
            "market cap above Rs%scr, scan every %ss during market hours (paper)",
            f"{PER_POSITION:,.0f}", TARGET_PCT, STOP_PCT,
            f"{MIN_MARKET_CAP / 1e7:,.0f}", SCAN_SECONDS,
        )
    else:
        logger.info("All Time High Trading disabled (ATH_ENABLED=0)")


@app.on_event("startup")
async def start_paper_broker() -> None:
    """Stock Paper Trading + F&O Paper Trading. Ticks only while the market is open (plus a
    short grace window so the square-off and expiry passes actually run), so it costs no
    Angel quota overnight."""
    from app.services.paper_broker.scheduler import TICK_SECONDS as PT_TICK
    from app.services.paper_broker.scheduler import enabled as pt_enabled
    from app.services.paper_broker.scheduler import paper_broker_loop

    if pt_enabled():
        asyncio.create_task(paper_broker_loop())
        logger.info(
            "Paper Broker enabled — Stock + F&O paper trading on live Angel One prices "
            "(tick every %ss during market hours; NO orders reach the broker)", PT_TICK)
    else:
        logger.info("Paper Broker disabled (PT_ENABLED=0)")


@app.on_event("startup")
async def start_screener_scheduler() -> None:
    from app.services.screener_scheduler import (
        ENABLED as SCREENER_ON, EOD_HHMM, TICK_SECONDS, screener_loop,
    )

    if SCREENER_ON:
        asyncio.create_task(screener_loop())
        from app.services.screener.morning_desk import loop as morning_equity_loop
        asyncio.create_task(morning_equity_loop())
        logger.info(
            "Stock Screener enabled — snapshot refresh every %ss during the session, "
            "full recompute + persist at %s IST (momentum, sectors, daily/weekly patterns)",
            TICK_SECONDS, EOD_HHMM,
        )
    else:
        logger.info("Stock Screener scheduler disabled (SCREENER_ENABLED=0)")


@app.on_event("startup")
async def sync_mcx_instruments() -> None:
    """Pull the whole MCX board into the instrument master, in the background.

    Measured 2026-08-22: the master held 8 of MCX's 28 underlyings and `lot_size: 1` on
    every contract, so the mini crude and mini natural-gas ladders — 1,396 option
    contracts between them — did not exist as far as this app was concerned. The upstream
    loader is a separate service run by hand, so the Commodity Positions desk closes the
    gap itself, from the same scrip master the token mapper already downloads."""
    async def _sync() -> None:
        try:
            from app.services.commodity_instruments import sync
            stats = await sync()
            logger.info("MCX instruments synced — %d contracts across %d underlyings "
                        "(%d futures, %d options)", stats["mcx_contracts"],
                        stats["underlyings"], stats["futures"], stats["options"])
            from app.services.commodity_positions import prime_lotsizes
            await prime_lotsizes()
        except Exception:  # noqa: BLE001 — the desk degrades, the app still serves
            logger.warning("MCX instrument sync failed; the board may be incomplete",
                           exc_info=True)

    asyncio.create_task(_sync())


@app.on_event("startup")
async def warm_instrument_search_index() -> None:
    """Build the search index in the BACKGROUND, never in the first keystroke.

    It is a few hundred kilobytes over ~2,500 instruments, but it reads four collections
    to assemble them. Doing that lazily would put the whole cost on whoever types the
    first character of the day, which is the one moment search must feel instant."""
    async def _warm() -> None:
        try:
            from app.services.instrument_search.enrich import ensure_snapshot
            from app.services.instrument_search.index import ensure_index
            idx = await ensure_index(force=True)
            snap = await ensure_snapshot(force=True)
            logger.info("Instrument search index warm — %d instruments, %d aliases, "
                        "screener snapshot %s (%d symbols)",
                        idx.size, len(idx.aliases), snap.get("date"), snap.get("symbols", 0))
        except Exception:  # noqa: BLE001 — search degrades, the app still serves
            logger.warning("Instrument search index could not be warmed; it will build "
                           "on first use", exc_info=True)

    asyncio.create_task(_warm())


@app.on_event("startup")
async def start_trending_stocks_scheduler() -> None:
    """Trending Stocks: session loop, nightly sweep, and the RSS ingest nothing scheduled
    before now (research-service has always had the function; only a button called it)."""
    from app.services.trending_stocks.catalog import LONG_CATALOG
    from app.services.trending_stocks.scheduler import (
        ENABLED as TRENDING_ON, EOD_HHMM as TS_EOD, NEWS_ENABLED, NEWS_INTERVAL_SECONDS,
        TICK_SECONDS as TS_TICK, news_ingest_loop, trending_eod_loop,
        trending_session_loop,
    )

    if TRENDING_ON:
        asyncio.create_task(trending_session_loop())
        asyncio.create_task(trending_eod_loop())
        logger.info(
            "Trending Stocks desk enabled — %d LONG-ONLY strategies on the user's basket "
            "at Rs10,00,000 paper each (scan every %ss during the session, sweep + "
            "walk-forward at %s IST, 1:6 R:R gate, 7-pillar research gate)",
            len(LONG_CATALOG), TS_TICK, TS_EOD,
        )
        if NEWS_ENABLED:
            asyncio.create_task(news_ingest_loop())
            logger.info("RSS news ingest enabled (every %ss) — feeds the Trending Stocks "
                        "news pillar", NEWS_INTERVAL_SECONDS)
    else:
        logger.info("Trending Stocks desk disabled (TRENDING_STOCKS_ENABLED=0)")


@app.on_event("startup")
async def start_long_horizon_scheduler() -> None:
    from app.services.long_horizon_scheduler import LONG_HORIZON_ENABLED, RUN_AFTER_HHMM, long_horizon_loop

    if LONG_HORIZON_ENABLED:
        asyncio.create_task(long_horizon_loop())
        logger.info("Long-Horizon factor desk auto-rebalance enabled (once daily, after %s IST)",
                    RUN_AFTER_HHMM)
    else:
        logger.info("Long-Horizon factor desk auto-rebalance disabled (LONG_HORIZON_ENABLED=0)")


@app.on_event("startup")
async def refresh_angel_equity_tokens() -> None:
    """Stamp Angel `symboltoken`s onto our instrument docs so every desk can quote off
    Angel One. Idempotent; runs in the background (a slow scrip-master download never
    blocks startup) and then re-runs DAILY, so as weekly option expiries roll and new
    strikes list, the option chain stays fully mapped without a redeploy. No-op unless
    Angel is configured."""
    from app.services.angel_client import angel_client

    if not angel_client.configured():
        logger.info("Angel token-map refresh skipped — Angel One not configured")
        return

    interval = int(os.getenv("ANGEL_TOKEN_REFRESH_HOURS", "12")) * 3600

    async def _run() -> None:
        while True:
            try:
                # New index weeklies first (from Dhan's scrip master), so the token map below
                # covers them: without this the master froze at July's weeklies and the desks
                # that pick "the nearest NIFTY expiry" traded monthlies (2026-10-02 audit).
                from app.services.index_derivatives import sync as sync_index_derivatives
                await sync_index_derivatives()
            except Exception:  # noqa: BLE001 - the token refresh still runs
                logger.exception("index derivative sync failed")
            try:
                from app.services.angel_instruments import refresh_angel_tokens

                result = await refresh_angel_tokens()
                logger.info("Angel token map refreshed: %s", result)
            except Exception:
                logger.exception("Angel token-map refresh failed — desks fall back to Dhan")
            await asyncio.sleep(interval)

    asyncio.create_task(_run())


@app.on_event("startup")
async def seed_stock_universe() -> None:
    """Load the Nifty 50/100/250/500 constituents (with sector) for the Stocks Range
    module from niftyindices.com. Background on startup, then weekly — the indices only
    rebalance quarterly."""
    async def _run() -> None:
        while True:
            try:
                from app.services.stocks_range import refresh_stock_universe

                result = await refresh_stock_universe()
                logger.info("Stocks Range universe seeded: %s", result)
            except Exception:
                logger.exception("Stock universe seed failed")
            await asyncio.sleep(7 * 24 * 3600)

    asyncio.create_task(_run())


@app.on_event("startup")
async def backfill_stock_bars() -> None:
    """Keep bars_collection topped up with recent daily candles for the whole Stocks Range
    universe, so the 1-week change and stock/sector trend columns fill in for every stock —
    not just the ~200 that carried bars from an old load. Runs shortly after startup (the
    universe seed + Angel token map are both already persisted), then daily. Paced; never
    blocks startup."""
    async def _run() -> None:
        await asyncio.sleep(90)  # let seed_stock_universe run first
        while True:
            try:
                from app.services.stocks_range import backfill_universe_bars

                result = await backfill_universe_bars()
                logger.info("Stocks Range bars backfill: %s", result)
            except Exception:
                logger.exception("Stocks Range bars backfill failed")
            await asyncio.sleep(24 * 3600)

    asyncio.create_task(_run())


@app.on_event("startup")
async def seed_all_time_highs() -> None:
    """Bullish Stocks needs a genuine all-time high, which no window of bars_collection can
    give. Walk each symbol's full Angel history ONCE into stock_highs (only_missing, so this
    is a no-op after the first run and only picks up newly-added constituents), then keep it
    current daily from the bars the Stocks Range backfill already stores."""
    async def _run() -> None:
        await asyncio.sleep(180)  # after the universe seed and the bars backfill
        while True:
            try:
                from app.services.stock_highs import backfill_all_time_highs, bump_from_bars

                seeded = await backfill_all_time_highs(only_missing=True)
                bumped = await bump_from_bars()
                logger.info("All-time highs: seeded=%s bumped=%s", seeded, bumped)
            except Exception:
                logger.exception("All-time-high backfill failed")
            await asyncio.sleep(24 * 3600)

    asyncio.create_task(_run())


@app.on_event("startup")
async def refresh_stock_fundamentals() -> None:
    """Daily Yahoo fundamentals for the Bullish Stocks screen (growth, margins, debt, ROE,
    institutional holding). Stale-only by default, paced, and entirely optional — if Yahoo
    or yfinance is unavailable the screen still runs and simply reports stocks as ungraded."""
    async def _run() -> None:
        await asyncio.sleep(300)  # last in the queue; nothing else depends on it
        while True:
            try:
                from app.services.stock_fundamentals import refresh_fundamentals

                result = await refresh_fundamentals()
                logger.info("Stock fundamentals refresh: %s", result)
            except Exception:
                logger.exception("Stock fundamentals refresh failed")
            await asyncio.sleep(24 * 3600)

    asyncio.create_task(_run())


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


from app.services.api_cache import APICacheMiddleware

# Serve any GET under /api/ from memory for a few seconds. The database is an
# Atlas M0 that stalls for seconds on arbitrary queries, so the only real lever
# is asking it less often. ?fresh=true bypasses; the Refresh button sends it.
#
# Registered BEFORE require_shared_secret on purpose. Starlette applies middleware in
# reverse order of registration, so whatever is added LAST runs first — with the cache
# added last it sat OUTSIDE the auth gate and would have served cached bodies to a
# request that never presented the shared secret. app_shared_secret is empty in this
# deployment so nothing was exposed, but the ordering would have become a hole the day
# it was set. The cache now runs inside the gate.
app.add_middleware(APICacheMiddleware)


from app.services.module_gate import ModuleGateMiddleware

# Main Control's API half: a module switched OFF stops answering requests that would spend a
# broker call or write a document. Its background loop is stopped separately, by
# desk_switches.gated() inside each scheduler; this closes the other door.
#
# Registered here on purpose, which puts it INSIDE require_shared_secret and OUTSIDE the
# response cache:
#     require_shared_secret -> ModuleGate -> APICache -> routes
# Inside auth, so an unauthenticated caller is told it is unauthenticated rather than which
# modules we run. Outside the cache, because a 423 must not be stored and then replayed for
# 20s after the module is switched back on.
app.add_middleware(ModuleGateMiddleware)


@app.middleware("http")
async def require_shared_secret(request: Request, call_next):
    """Cloud Run must allow unauthenticated calls for the Firebase Hosting rewrite
    to reach it, so this is the only gate stopping random internet traffic from
    hitting a backend whose get_current_user has no real login. No-op locally
    where app_shared_secret is unset."""
    if settings.app_shared_secret and request.url.path not in ("/health",):
        if request.headers.get("x-app-secret") != settings.app_shared_secret:
            return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return await call_next(request)


# App login (30 Dec 2026): calls from outside the server need a signed-in browser, the server's own jobs and containers
# pass. Added last on purpose: whatever is added last runs first, so nothing is reached without it, not even the
# response cache, the websocket routes or /docs. See app/core/app_login.py.
from app.core.app_login import AppLoginMiddleware  # noqa: E402

app.add_middleware(AppLoginMiddleware)

app.include_router(market_data.router)
app.include_router(broker.router)
app.include_router(strategies.router)
app.include_router(backtest.router)
app.include_router(portfolio.router)
app.include_router(risk.router)
app.include_router(options.router)
app.include_router(ai.router)
app.include_router(research.router)
app.include_router(prelive.router)
app.include_router(prelive_selling.router)
app.include_router(watchlist.router)
app.include_router(manual_positions.router)
app.include_router(fno_positions.router)
app.include_router(angel_commodity.router)
app.include_router(intraday_lab.router)
app.include_router(intraday_focus.router)
app.include_router(live_intraday.router)
app.include_router(live_trading.router)
app.include_router(momentum.router)
app.include_router(commodity.router)
app.include_router(commodity_positions.router)
app.include_router(commodity_prelive.router)
app.include_router(strategy_factory.router)
app.include_router(strategy_rank.router)
app.include_router(stock_desk.router)
app.include_router(stock_desk_books.router)
app.include_router(selling_paper_books.router)
app.include_router(zero_hero.router)
app.include_router(live_paper.router)
app.include_router(trending_stocks.router)
app.include_router(instrument_search.router)
app.include_router(nifty_scalp.router)
app.include_router(swing_trading.router)
app.include_router(desk_history.router)
app.include_router(pattern.router)
app.include_router(pattern_books.router)
# Top-10 paper books on six desks (2026-10-27); a failure here must not stop the app.
try:
    from app.api.routes import top10_books as _top10_books_routes
    app.include_router(_top10_books_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the top-10 books API")
# Index Option Buying picked-strategy books (2026-11-12): Best Strategies of Top 10 (Rs 2 lakh) and the
# Strategy Factory tab's Rank 1-10 / 11-20 (Rs 10 lakh each). Its router starts the copy loop.
try:
    from app.api.routes import prelive_pick_books as _prelive_pick_books_routes
    app.include_router(_prelive_pick_books_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Index Option Buying pick books API")
# Commodity Trading rank-band books (2026-11-12), read only; a failure here must not stop the app.
try:
    from app.api.routes import rank_band_books as _rank_band_books_routes
    app.include_router(_rank_band_books_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the rank-band books API")
# Strategy Factory tabs on six modules (2026-10-27); a failure here must not stop the app.
try:
    from app.api.routes import factory_desks as _factory_desks_routes
    app.include_router(_factory_desks_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Strategy Factory tabs API")
# Commodity Auto Positions (2026-10-30); a failure here must not stop the app.
try:
    from app.api.routes import commodity_auto as _commodity_auto_routes
    app.include_router(_commodity_auto_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Commodity Auto Positions API")
# Indian Market Option Auto Selling (2026-10-30); a failure here must not stop the app.
try:
    from app.api.routes import index_auto as _index_auto_routes
    app.include_router(_index_auto_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Indian Market Option Auto Selling API")
# Crypto Trading (2026-11-01); a failure here must not stop the app.
try:
    from app.api.routes import crypto_trading as _crypto_trading_routes
    app.include_router(_crypto_trading_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Crypto Trading API")
# Premium Strategies paper desk, read-only (2026-11-07); a failure here must not stop the app.
try:
    from app.api.routes import premium_paper as _premium_paper_routes
    app.include_router(_premium_paper_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Premium Strategies paper API")
# Premium Strategies -> Premium Intraday Strategies (2026-11-22): read-only feed for its own container and its
# dashboard's reads; it starts nothing in this process. A failure here must not stop the app.
try:
    from app.api.routes import premium_intraday as _premium_intraday_routes
    app.include_router(_premium_intraday_routes.router)
except Exception:  # noqa: BLE001
    logger.exception("could not mount the Premium Intraday Strategies API")
# AI final gate (2026-11-10): Claude reviews every new position of Intraday Stocks, Commodity Trading, Gold Desk and
# Premium Strategies; approvals become separate AI positions (an A/B test: no module's own positions change).
# app/services/ai_gate.py. A failure here must not stop the app.
try:
    from app.api.routes import ai_gate as _ai_gate_routes
    app.include_router(_ai_gate_routes.router)

    @app.on_event("startup")
    async def start_ai_gate() -> None:
        from app.services import ai_gate as _ai_gate
        if _ai_gate.ENABLED:
            asyncio.create_task(_ai_gate.loop())
            logger.info("AI final gate started: %s, key configured %s", _ai_gate.MODEL, _ai_gate.configured())
except Exception:  # noqa: BLE001
    logger.exception("could not mount the AI final gate")
# Live Trading (REAL MONEY) copies the Intraday Stocks tournament's Selected ORB 15-min into Angel One orders
# (2026-11-10, the owner's decision; since 11 Nov up to five Rs 30,000 positions at once): a 10-second loop copies each new
# paper entry within seconds and follows
# its exits; it acts only while the desk is ARMED or holds a real position, and obeys Main Control.
# app/services/live_trading_engine.py. A failure here must not stop the app.
try:
    @app.on_event("startup")
    async def start_live_trading_copy() -> None:
        from app.services import live_trading_engine as _lt
        if _lt.COPY_LOOP_ON:
            asyncio.create_task(_lt.copy_loop())
            logger.info("Live Trading copy loop started: %s, about Rs %.0f a position, up to %d at once",
                        _lt.COPY_SOURCE, _lt.COPY_NOTIONAL, _lt.MAX_OPEN_POSITIONS)
except Exception:  # noqa: BLE001
    logger.exception("could not start the Live Trading copy loop")
# Reset buttons for the Intraday Stocks paper books, under each desk's own prefix
app.include_router(book_resets.pattern_books_router)
app.include_router(book_resets.live_intraday_router)
app.include_router(modules.router)
app.include_router(main_control.router)
app.include_router(banknifty_desk.router)
app.include_router(stocks_range.router)
app.include_router(bullish_stocks.router)
app.include_router(screener.router)
app.include_router(swing_signals.router)
app.include_router(paper_trading.router)
app.include_router(ath_trading.router)
app.include_router(long_horizon.router)
app.include_router(chart_data.router)
app.include_router(telegram_signals.router)
app.include_router(fundamentals.router)
app.include_router(natgas_book.router)
app.include_router(gold_desk.router)
app.include_router(index_intraday.router)
app.include_router(diagnostics.router)
app.include_router(intraday_data.router)
app.include_router(intraday_ops.router)
app.include_router(selection.router)
# World Market Info (BTC research and knowledge, 28 Nov 2026; /api/wmi, a child of Delta Exchange Live Trading):
# research only - it reads its own database (FACTORY_MONGO_URL), fetches nothing inside a request (its worker runs in
# its own container) and imports no trading code. A failure here must not stop the app.
try:
    from app.api.routes.world_market import router as world_market_router
    app.include_router(world_market_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the World Market Info router")

# News-Based Intraday Trading (8 Dec 2026; /api/news-intraday): PAPER ONLY - NSE announcements confirmed on the
# 5-minute chart, eight strategies each with its own Rs 10 lakh paper account in the module's own database
# (FACTORY_MONGO_URL). It has no order client. A failure here must not stop the app.
try:
    from app.api.routes.news_intraday import router as news_intraday_router
    app.include_router(news_intraday_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the News-Based Intraday Trading router")


# Indian Market Option Live Trading (12 Dec 2026; /api/option-live): REAL MONEY - six Premium Strategies Nifty and Bank
# Nifty books copied into NFO option orders on Angel One, each with its own switch and lots (all start OFF). Its loop
# obeys Main Control (key option_live). app/services/option_live_engine.py. A failure here must not stop the app.
try:
    from app.api.routes.option_live import router as option_live_router
    app.include_router(option_live_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the Indian Market Option Live Trading router")


@app.on_event("startup")
async def start_option_live() -> None:
    try:
        from app.services import option_live_engine as _ol
        await _ol.ensure_indexes()
        asyncio.create_task(_ol.loop())
        logger.info("Indian Market Option Live Trading loop started: %d strategies", len(_ol.PICKS))
    except Exception:  # noqa: BLE001 - a startup hook never stops the app
        logger.exception("Indian Market Option Live Trading loop did not start")
    try:                # its entry at the touch and its fast exit (30 Dec 2026): asleep until a strategy's setting says so
        from app.services import option_live_fast as _olf
        _olf.start()
    except Exception:  # noqa: BLE001
        logger.exception("Indian Market Option Live Trading: the fast path did not start")


# Telegram Live Trading Indian Option (1 Jan 2027; /api/telegram-live): REAL MONEY - the option-buying calls of four
# Telegram channels as real option orders on Angel One, each channel with its own switch and lots (all start OFF). Its
# loop obeys Main Control (key telegram_live). app/services/telegram_live_engine.py. A failure here must not stop the app.
try:
    from app.api.routes.telegram_live import router as telegram_live_router
    app.include_router(telegram_live_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the Telegram Live Trading router")


@app.on_event("startup")
async def start_telegram_live() -> None:
    try:
        from app.services import telegram_live_engine as _tl
        await _tl.ensure_indexes()
        app.state.telegram_live_task = asyncio.create_task(_tl.loop())
        logger.info("Telegram Live Trading loop started: %d channels", len(_tl.CHANNELS))
    except Exception:  # noqa: BLE001 - a startup hook never stops the app
        logger.exception("Telegram Live Trading loop did not start")


# Indian Market Option Live Trading > Paper Trades (16 Dec 2026; /api/option-paper): PAPER MONEY ONLY - every strategy of
# that desk that BUYS options, on its own Rs 50,000 paper account, 1 lot a trade, always on. Its own engine, collections and loop: it never
# sends an order and never writes the live desk's records. app/services/option_paper_engine.py. A failure here must not
# stop the app or the live desk.
try:
    from app.api.routes.option_paper import router as option_paper_router
    app.include_router(option_paper_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the Option Paper Trades router")


@app.on_event("startup")
async def start_option_paper() -> None:
    try:
        from app.services import option_paper_engine as _op
        if _op.ENABLED:
            await _op.ensure_indexes()
            asyncio.create_task(_op.loop())
            logger.info("Option Paper Trades loop started: %d paper accounts", len(_op.PICKS))
    except Exception:  # noqa: BLE001 - a startup hook never stops the app
        logger.exception("Option Paper Trades loop did not start")


# Indian Market Option Live Trading > Best Backtested Strategies (20 Dec 2026; /api/best-bt): PAPER MONEY ONLY - the 63
# option-buying strategies of the owner's 19 Dec backtest tables, each on its own Rs 50,000 paper account, 1 lot a trade,
# always on. Its own engine, collections and loop: it never sends an order and only reads the desks it copies.
# app/services/best_bt_engine.py. A failure here must not stop the app or any other desk.
try:
    from app.api.routes.best_bt import router as best_bt_router
    app.include_router(best_bt_router)
except Exception:  # noqa: BLE001
    logger.exception("could not load the Best Backtested Strategies router")


@app.on_event("startup")
async def start_best_bt() -> None:
    try:
        from app.services import best_bt_engine as _bb
        if _bb.ENABLED:
            await _bb.ensure_indexes()
            asyncio.create_task(_bb.loop())
            logger.info("Best Backtested Strategies loop started: %d paper accounts", len(_bb.BOOKS))
    except Exception:  # noqa: BLE001 - a startup hook never stops the app
        logger.exception("Best Backtested Strategies loop did not start")


@app.on_event("startup")
async def start_news_intraday() -> None:
    """The News-Based Intraday Trading engine (Main Control key news_intraday); off without its database."""
    try:
        from app.services.news_intraday import config as news_intraday_config
        from app.services.news_intraday.engine import loop as news_intraday_loop
        if news_intraday_config.ENABLED:
            asyncio.create_task(news_intraday_loop())
    except Exception:  # noqa: BLE001 - a startup hook never stops the app
        logger.exception("News-Based Intraday Trading engine did not start")


if settings.enable_live_trading:
    app.include_router(live.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.websocket("/ws/market-data")
async def market_data_ws(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        cursor = market_data_snapshot_collection.find().sort("symbol", 1)
        snapshot = [
            {
                "symbol": doc["symbol"],
                "price": float(doc["price"]),
                "change": float(doc["change"]) if doc.get("change") is not None else None,
                "pct_change": float(doc["pct_change"]) if doc.get("pct_change") is not None else None,
                "volume": doc.get("volume"),
                "updated_at": doc["updated_at"].isoformat(),
            }
            async for doc in cursor
        ]
        await manager.send_snapshot(websocket, snapshot)

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.websocket("/ws/broker/orders")
async def broker_orders_ws(websocket: WebSocket):
    user = await get_current_user()
    user_id = str(user["_id"])

    await broker_manager.manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        broker_manager.manager.disconnect(user_id, websocket)

# Last, after every route exists: answer default-JSON routes through one C-encoder pass
# instead of FastAPI's pure-Python jsonable_encoder walk. Same bytes; it frees the shared
# event loop sooner on the big list endpoints. Never raises - see app/core/fast_json.py.
from app.core.fast_json import install as _install_fast_json  # noqa: E402

_install_fast_json(app)
