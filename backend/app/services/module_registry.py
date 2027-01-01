"""What a "module" IS, and which HTTP traffic belongs to it.

`desk_switches` already stopped a module's SCHEDULER. That closed one of the two doors work
comes through. This file closes the other: the API. A desk does not only trade from its
background loop - every page also asks for quotes, runs scans on demand, and writes rows on
demand. Switching a module off while its endpoints still answered meant the loop went quiet
and the browser carried straight on pulling broker data and adding documents.

So: one registry, used by both gates, and every module names the API prefixes it owns.

WHAT OFF BLOCKS, AND WHAT IT DELIBERATELY DOES NOT
--------------------------------------------------
Blocked, because these spend something:
  * every write method (POST/PUT/PATCH/DELETE) - placing, running, resetting, saving
  * GETs that go and DO work rather than report - a quote, an option chain, a scan

Still served, on purpose:
  * plain read GETs of rows already stored
  * EXITS - a request whose path has an exit segment (close, flatten, kill, disarm, cancel,
    emergency...). Switching a module off must never stop you getting OUT of what it holds;
    every one of these reduces risk.

That middle line is the one worth arguing about, and the reason is practical: if OFF blocked
reads too, the module's page would show nothing but an error - you could not see the history
you already paid for, or even confirm the thing is off. Reading a document that already
exists costs one cheap query and fetches no market data. Blocking it would buy nothing and
cost the ability to look.

The consequence to be aware of: an OFF module's page still renders its last known numbers.
Once it has PAUSED they are frozen, not live; while it is STOPPING its open positions are
still being marked and exited (see desk_switches on the three states).

WHY A SEGMENT MATCH AND NOT A SUBSTRING
---------------------------------------
`/api/intraday-lab/runs` READS stored runs; `/api/screener/scan` GOES AND SCANS. A substring
test for "run" blocks both, and blocking `/runs` would hide history for no gain. So a path is
only "work" if one of its SEGMENTS is exactly a work word - "runs" is not "run", and that
distinction is the whole point.

FAIL OPEN, ALWAYS
-----------------
A prefix nobody claimed is ungated, and an unresolvable path is ungated. A control plane that
cannot decide must let traffic through: the alternative is a typo here silently bricking a
page. `/api/main-control` and `/api/modules` are never gated at all, because a switch you
cannot reach to turn back on is not a switch.
"""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Module:
    key: str
    label: str
    group: str
    href: str
    api_prefixes: tuple[str, ...] = ()
    # True where OTHER pages depend on this module's API, so OFF reaches further than its own
    # page. Surfaced in the UI as a warning rather than refused - it is the user's call, but
    # it should not be a surprise.
    shared: bool = False
    note: str = ""
    # False for the handful of keys that gate a background loop and own no endpoints.
    has_api: bool = True
    # Where its open positions live, for the STOPPING / PAUSED decision. Each entry is a
    # collection in the main database, or "pkg.module:ATTR" naming a collection (or an async
    # count function) the desk keeps elsewhere. "Open" means {"status": "OPEN"}.
    positions: tuple[str, ...] = ()
    # True when OFF DRAINS: the engine stops new entries but keeps managing what it holds
    # (it honours desk_switches.entries_blocked(), or takes its own entries flag). False keeps
    # the older behaviour - OFF pauses at once and an open book is left unmanaged.
    drains: bool = False
    # Other pages the module lives on, beyond `href` - used to put its switch in their header.
    hrefs: tuple[str, ...] = ()


def _m(key, label, group, href, prefixes=(), shared=False, note="") -> Module:
    return Module(key=key, label=label, group=group, href=href,
                  api_prefixes=tuple(prefixes), shared=shared, note=note,
                  has_api=bool(prefixes))


# Grouped the way the sidebar groups them, so Main Control reads like the app looks.
_MODULES: list[Module] = [
    # -- Trading ---------------------------------------------------------------------
    _m("market_data", "Market Data", "Trading", "/dashboard", ["/api/market-data"],
       shared=True,
       note="Other pages read quotes through this. OFF stops those quotes app-wide."),
    _m("ath_trading", "All Time High Trading", "Trading", "/all-time-high-trading",
       ["/api/ath"]),
    _m("screener", "Stock Screener", "Trading", "/stock-screener", ["/api/screener"]),
    # PAPER ONLY (8 Dec 2026): NSE announcements confirmed on the 5-minute chart; eight Rs 10 lakh paper accounts
    _m("news_intraday", "News-Based Intraday Trading", "Trading", "/news-intraday", ["/api/news-intraday"]),
    # its own page since 21 Nov 2026 (it was a Stock Screener tab); the longer prefix wins, so its switch is its own
    _m("stock_momentum", "Stock Momentum Trading", "Trading", "/stock-momentum", ["/api/screener/morning"]),
    _m("fundamentals", "Fundamental Rating", "Trading", "/fundamentals",
       ["/api/fundamentals"],
       note="OFF stops new screener.in lookups; ratings already stored still read back."),
    # a submodule of Fundamental Rating with its own switch; the longer prefix makes these paths its own
    _m("bull_run", "Fundamentally Strong Bull-Run Stocks", "Trading", "/bull-run-stocks",
       ["/api/fundamentals/bull-run"],
       note="OFF stops its daily scan and intraday prices; the table already built still reads back. "
            "Fundamental Rating's own switch is separate."),
    _m("swing_trading", "Swing Trading", "Trading", "/swing-trading",
       ["/api/swing", "/api/swing-signals"]),
    _m("live_trading", "Live Trading (REAL MONEY)", "Trading", "/live-trading",
       ["/api/live-trading"],
       note="Real orders. OFF blocks placing them through the API as well as the loop."),
    _m("paper_broker", "Stock + F&O Paper Trading", "Trading", "/stock-paper-trading",
       ["/api/paper-trading"]),
    _m("chart", "Chart", "Trading", "/chart", ["/api/chart"], shared=True,
       note="Chart data and the live stream. OFF stops charts wherever they appear."),
    _m("momentum_engine", "Momentum", "Trading", "/momentum", ["/api/momentum"]),
    _m("trending_stocks", "Trending Stocks", "Trading", "/trending-stocks",
       ["/api/trending-stocks"]),
    _m("nifty_scalp", "NIFTY 50 Option Scalping", "Trading", "/nifty-scalp",
       ["/api/nifty-scalp"]),
    _m("commodity", "Commodity Trading", "Trading", "/commodity", ["/api/commodity"]),
    _m("commodity_prelive", "Pre-Live Commodity Trading", "Trading", "/commodity-prelive",
       ["/api/commodity-prelive"]),
    _m("natgas_book", "Natural Gas Paper Trading", "Trading", "/commodity-prelive",
       ["/api/natgas-book"],
       note="Rs 2 lakh on two picked NATGASMINI strategies. Independent of the Pre-Live "
            "desk's switch — OFF here stops only this book's new entries."),
    _m("gold_desk", "Gold Desk (MCX + Delta)", "Trading", "/gold-desk", ["/api/gold-desk"],
       note="Two books on the same metal — MCX gold futures in rupees and Delta gold "
            "perpetuals in dollars. OFF stops new entries on BOTH; open positions are "
            "still managed to their target or stop."),
    _m("premium_strategies", "Premium Strategies", "Trading", "/premium-strategies",
       ["/api/premium-paper"],
       note="52 research strategies, each paper trading its own Rs 10 lakh in its own container "
            "(premium-paper). Paper only. OFF stops its cycles; a missed session is replayed "
            "when it is switched back on, as far as its bars still exist. The real-money Delta "
            "desks copy these books: with them OFF those desks open nothing new after 20 minutes "
            "and close their open trades at the market after an hour."),
    # Its API is the /live part of Premium Strategies' (the longer prefix wins), so each switch
    # gates only its own: Premium Strategies OFF no longer refuses this desk's controls.
    _m("delta_live", "Delta Exchange Live Trading (REAL MONEY)", "Trading", "/delta-live",
       ["/api/premium-paper/live"],
       note="Real orders on Delta Exchange India: the bitcoin and the gold desk. OFF stops new "
            "entries on both, whatever each desk's own off/shadow/live mode says; trades already "
            "open keep being managed to their close, with their stop and target orders on the "
            "venue. Flatten still works while OFF; changing a desk's mode or size does not."),
    _m("option_live", "Indian Market Option Live Trading (REAL MONEY)", "Trading", "/option-live-trading",
       ["/api/option-live"],
       note="Real NFO option orders on Angel One, copied from six Premium Strategies books (each with "
            "its own switch and lots). OFF stops new entries; open positions keep being managed to "
            "their exits. Close and Close all still work while OFF; switching a strategy on does not."),
    _m("telegram_live", "Telegram Live Trading Indian Option (REAL MONEY)", "Trading", "/telegram-live-trading",
       ["/api/telegram-live"],
       note="Real option orders on Angel One (NSE and BSE), from the option-buying calls of four Telegram channels "
            "(each with its own switch and lots). OFF stops new entries; open positions keep being managed to "
            "their exits. Close and Close all still work while OFF; switching a channel on does not."),
    _m("index_intraday", "Indian Index Intraday Trading", "Trading", "/index-intraday",
       ["/api/index-intraday"],
       note="Cash-market index intraday, paper only. OFF stops new paper entries, its Angel "
            "stream (unless a position is open) and the after-close history append; open "
            "positions still exit on their own rules and at the 15:12 square-off. While OFF "
            "the page's actions — including its emergency stop — are refused like any module's."),
    _m("commodity_positions", "Commodity Positions", "Trading", "/commodity-positions",
       ["/api/commodity-positions"]),
    _m("commodity_auto", "Commodity Auto Positions", "Trading", "/commodity-auto-positions",
       ["/api/commodity-auto"],
       note="220 paper accounts selling MCX mini option pairs at 22:00 IST. OFF stops new "
            "entries; open pairs are still managed to their stop and their exit."),
    _m("index_auto", "Indian Market Option Auto Selling", "Trading", "/index-option-auto-selling",
       ["/api/index-auto"],
       note="220 paper accounts selling NIFTY / BANK NIFTY / SENSEX / BANKEX option pairs at 15:15 IST. "
            "OFF stops new entries; open pairs are still managed to their stop and their exit."),
    _m("crypto_trading", "Crypto Trading", "Trading", "/crypto-trading", ["/api/crypto-trading"],
       note="The top ten cryptocurrencies paper traded on Delta's perpetuals, one $10,000 account per strategy and "
            "coin; only pairs graded 3+ on their crypto backtest trade. OFF stops new entries; open positions are "
            "still managed to their stop, target or exit."),
    _m("portfolio", "Portfolio", "Trading", "/portfolio", ["/api/portfolio"]),
    _m("broker_account", "Orders / Positions (broker account)", "Trading", "/orders",
       ["/api/broker"], shared=True,
       note="The broker session itself. OFF stops order and position reads everywhere."),
    _m("stocks_range", "Stocks Range", "Trading", "/stocks-range", ["/api/stocks-range"]),
    _m("bullish_stocks", "Bullish Stocks", "Trading", "/bullish-stocks",
       ["/api/bullish-stocks"]),
    _m("fno_positions", "F&O Positions", "Trading", "/fno-positions",
       ["/api/fno-positions", "/api/manual-positions"]),
    _m("angel_commodity", "Angel One Commodity Live Trading Data", "Trading", "/angel-commodity",
       ["/api/angel-commodity"],
       note="Read-only view of the real Angel One account (MCX). Off stops the polling."),
    _m("watchlist", "Watchlist", "Trading", "/watchlist", ["/api/watchlist"]),

    # -- Strategy Lab ----------------------------------------------------------------
    _m("strategy_factory", "Strategy Factory", "Strategy Lab", "/strategy-factory",
       ["/api/strategy-factory"]),
    _m("strategies", "Strategies", "Strategy Lab", "/strategies", ["/api/strategies"]),
    _m("zero_hero", "Zero Hero Trades", "Strategy Lab", "/zero-hero", ["/api/zero-hero"]),
    _m("backtesting", "Backtesting", "Strategy Lab", "/backtesting", ["/api/backtest"]),
    _m("stock_research", "Stock Research", "Strategy Lab", "/stock-research",
       ["/api/research"]),
    _m("live_paper", "Live Engine", "Strategy Lab", "/live",
       ["/api/live", "/api/live-paper"]),
    _m("prelive", "Index Option Buying", "Strategy Lab", "/prelive", ["/api/prelive"]),
    _m("prelive_selling", "Index Option Selling", "Strategy Lab", "/prelive-selling",
       ["/api/prelive-selling"]),
    _m("banknifty_desk", "Index Option Buying - NIFTY BANK", "Strategy Lab", "/prelive",
       ["/api/banknifty-desk"]),
    _m("stock_desk", "Stock Pre-Live (buying + selling)", "Strategy Lab",
       "/stock-prelive-buying", ["/api/stock-desk"]),
    _m("stock_books", "Stock Pre-Live - Paper Books (Rs 10L / Rs 2L)", "Strategy Lab",
       "/stock-prelive-buying", ["/api/stock-books"]),
    _m("selling_books", "Index Option Selling - Paper Trading 01 (Rs 10L)", "Strategy Lab",
       "/prelive-selling", ["/api/selling-books"]),
    _m("intraday_lab", "Intraday Stocks - Tournament", "Strategy Lab", "/intraday-stocks",
       ["/api/intraday-lab"]),
    _m("intraday_focus", "Intraday Stocks - Five-Strategy Paper Desk", "Strategy Lab",
       "/intraday-stocks/focus-five", ["/api/intraday-focus"],
       note="Five independent Rs 10 lakh paper accounts using real stock data. No broker orders. "
            "OFF stops new entries; exits continue. Requires the Intraday Stocks switch ON."),
    _m("live_intraday", "Intraday Stocks - Live Intraday books", "Strategy Lab",
       "/intraday-stocks", ["/api/live-intraday"]),
    _m("pattern", "Intraday Stocks - Patterns", "Strategy Lab", "/intraday-stocks",
       ["/api/pattern"]),
    _m("pattern_books", "Intraday Stocks - Paper Trade books", "Strategy Lab",
       "/intraday-stocks", ["/api/pattern-books"]),
    _m("stock_selection", "Today's Playbook", "Strategy Lab", "/todays-playbook",
       ["/api/selection"],
       note="The stock-selection layer: Scanner Board, pre-market brief, expected-move model. "
            "Places no orders. OFF stops its scheduled board snapshots, NIFTY gap forecasts and "
            "model retraining, and refuses a retrain from the page; the board still reads."),
    _m("long_horizon", "Long-Horizon Desk", "Strategy Lab", "/long-horizon",
       ["/api/long-horizon"]),

    # -- Analytics -------------------------------------------------------------------
    _m("options", "Options", "Analytics", "/options", ["/api/options"]),
    _m("risk", "Risk", "Analytics", "/risk", ["/api/risk"]),
    _m("ai_research", "AI Research", "Analytics", "/ai", ["/api/ai"]),

    # -- Shared services (no page of their own) --------------------------------------
    _m("desk_history", "Desk History (all desks)", "System", "/dashboard",
       ["/api/desk-history"], shared=True,
       note="Aggregates every desk. OFF empties the history strips on many pages."),
    _m("instrument_search", "Instrument Search (Cmd-K)", "System", "/dashboard",
       ["/api/search"], shared=True,
       note="The app-wide search bar. OFF disables it on every page."),
    _m("telegram_signals", "Telegram Signals", "System", "/dashboard",
       ["/api/telegram-signals"]),

    # -- Background loops that own no endpoints --------------------------------------
    _m("morning_momentum", "Morning Momentum (loop)", "System", "/momentum"),
    _m("fno_auto_roll", "F&O NIFTY Auto-Roll (loop)", "System", "/fno-positions"),
    _m("fno_stock_roll", "F&O Stock Auto-Roll (loop)", "System", "/fno-positions"),
]

# What switching OFF does to each module that holds positions: key -> (where its open
# positions live, whether OFF drains them). Kept as one table beside the list above so the
# whole "what happens to my open book" question can be read - and audited - in one place.
#
# drains=True rests on a code fact, not a wish: each of these engines checks
# desk_switches.entries_blocked() at its entry point (the first block), or already takes its
# own entries flag and manages exits whatever the switch says (the second block). Adding a
# key here without that check would let a "stopping" module keep opening trades.
_OFF_BEHAVIOUR: dict[str, tuple[tuple[str, ...], bool]] = {
    # gated() desks with an entries_blocked() guard
    "intraday_lab": (("intraday_lab_positions",), True),
    "live_intraday": (("live_intraday_positions",), True),
    "live_trading": (("live_trading_positions",), True),
    "stock_desk": (("stock_desk_positions",), True),
    "stock_books": (("stock_book_positions",), True),
    "selling_books": (("selling_book_positions",), True),
    "zero_hero": (("zero_hero_positions",), True),
    "live_paper": (("live_paper_positions",), True),
    "morning_momentum": (("app.services.morning_momentum:open_count",), True),
    "swing_trading": (("swing_positions",), True),
    "pattern": (("pattern_positions",), True),
    "pattern_books": (("pattern_book_positions",), True),
    "nifty_scalp": (("nifty_scalp_positions", "nifty_scalp_paper_positions"), True),
    "momentum_engine": (("momentum_positions",), True),
    "banknifty_desk": (("bn_desk_positions",), True),
    "ath_trading": (("ath_positions",), True),
    "trending_stocks": (("ts_positions",), True),
    # morning_desk.loop runs through gated() and tick() checks entries_blocked() before any entry
    "stock_momentum": (("app.services.screener.morning_desk:open_count",), True),
    # real money on Delta: premium_live.loop runs through gated() and _cycle_one checks
    # entries_blocked() before its entry pass; the count covers both desks (bitcoin + gold), and
    # (13 Dec 2026) the option positions of its Delta Options Trading desks, whose own loop opens
    # nothing new while this switch is OFF and always manages what is open
    "delta_live": (("app.services.premium_live:open_count", "app.services.delta_options_live:open_count"), True),
    # real money on Angel One NFO: option_live_engine.loop runs through gated() and _loop_tick takes no
    # entries while entries_blocked(); the count is its PENDING and OPEN positions
    "option_live": (("app.services.option_live_engine:open_count",), True),
    # real money on Angel One NFO and BFO: telegram_live_engine's order loop runs through gated() and takes no
    # entries while entries_blocked(); the count is its PENDING and OPEN positions
    "telegram_live": (("app.services.telegram_live_engine:open_count",), True),
    # entries here are only ever YOUR orders, which the API refuses while OFF; orders and
    # positions already placed keep being worked until flat
    "paper_broker": (("pt_positions",), True),
    # desks that take an entries flag and always manage their exits themselves
    "gold_desk": (("gold_desk_positions",), True),
    "index_intraday": (("app.services.index_intraday.paper:POS",), True),
    "commodity": (("commodity_positions",), True),
    "commodity_prelive": (("commodity_prelive_positions",), True),
    "natgas_book": (("natgas_book_positions",), True),
    "crypto_trading": (("app.services.crypto_trading.store:POSITIONS",), True),
    "commodity_auto": ((), True),
    "index_auto": ((), True),
    "intraday_focus": ((), True),
    # its own container (prelive-service/main.py) polls /api/main-control/status and sets the
    # engine's entries_paused; it squares off at 15:20 as always
    "prelive": (("prelive_positions",), True),
    # hold positions, but OFF still pauses at once (their cycle cannot mark a book without
    # doing the very work OFF is meant to stop) - listed so the open count is shown
    "screener": (("screener_paper_positions",), False),
    "long_horizon": (("long_horizon_positions",), False),
    "strategy_factory": (("sf_positions",), False),
    "commodity_positions": (("commodity_pos_positions",), False),
    "fno_positions": (("fno_positions", "manual_positions"), False),
    "fundamentals": (("fundamental_paper_positions",), False),
    # OFF drains: no new paper purchases (pending ones are cancelled); stops and targets keep working until flat
    "bull_run": (("bull_run_paper_positions",), True),
    # engine.cycle runs through gated() and checks entries_blocked() before news collection, scans and entries;
    # the count is OPEN + EXIT_FAILED, so an unresolved failed exit keeps the module draining until reconciled
    "news_intraday": (("app.services.news_intraday.ledger:open_count",), True),
}

# Pages a module also lives on, beyond its own href.
_EXTRA_HREFS: dict[str, tuple[str, ...]] = {
    "stock_desk": ("/stock-prelive-selling",),
    "stock_books": ("/stock-prelive-selling",),
    "fno_positions": ("/positions",),
    # the gold desk's own switches are also on Premium Strategies' "Real money" tab
    # its Delta Options Trading sub-module (13 Dec 2026): the option desks follow this switch
    "delta_live": ("/premium-strategies", "/delta-options"),
}

REGISTRY: dict[str, Module] = {
    m.key: replace(m,
                   positions=_OFF_BEHAVIOUR.get(m.key, ((), False))[0],
                   drains=_OFF_BEHAVIOUR.get(m.key, ((), False))[1],
                   hrefs=_EXTRA_HREFS.get(m.key, ()))
    for m in _MODULES
}

GROUP_ORDER = ("Trading", "Strategy Lab", "Analytics", "System")

# Never gated. The control plane has to stay reachable with everything switched off, and the
# health probe has to answer or the container is declared dead.
UNGATED_PREFIXES: tuple[str, ...] = (
    "/api/main-control", "/api/modules",
    "/api/auth", "/api/users", "/api/settings",
    "/health", "/docs", "/redoc", "/openapi.json",
)

# A path SEGMENT equal to one of these means the request goes and does work: it calls the
# broker, walks the universe, or writes what it finds. Exact segments only - see the module
# docstring on "runs" vs "run".
WORK_SEGMENTS: frozenset[str] = frozenset({
    "run", "scan", "rescan", "refresh", "resync", "sync", "backfill", "seed", "rebuild",
    "reload", "ingest", "warm", "tick", "fetch", "import",
    "quote", "quotes", "ltp", "candle", "candles", "chain", "delivery", "expiry",
})

# A path SEGMENT equal to one of these gets a module OUT of something it holds or has armed.
# Served even while the module is OFF: a switch must never trap you in a position. Exact
# segments, so "reset-halt" (which re-enables trading) is NOT one of them.
EXIT_SEGMENTS: frozenset[str] = frozenset({
    "exit", "close", "close-all", "flatten", "square-off", "squareoff", "kill", "kill-switch",
    "panic-close-all", "disarm", "cancel", "stop", "emergency",
})

# Methods that change something. GET and HEAD are the only ones that should not.
WRITE_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# prefix -> key, longest first so "/api/live-intraday" wins over "/api/live".
_PREFIX_MAP: list[tuple[str, str]] = sorted(
    ((p, m.key) for m in _MODULES for p in m.api_prefixes),
    key=lambda t: len(t[0]), reverse=True)


def _seg_prefix(path: str, prefix: str) -> bool:
    """True if `path` is `prefix` or a child of it - on a SEGMENT boundary.

    Without the boundary check "/api/live" would claim "/api/live-trading", and Live Trading
    would be switched off by the Live Engine's toggle."""
    return path == prefix or path.startswith(prefix + "/")


def is_ungated(path: str) -> bool:
    return any(_seg_prefix(path, p) for p in UNGATED_PREFIXES)


def resolve(path: str) -> str | None:
    """Which module owns this request path, or None if nobody claims it."""
    if is_ungated(path):
        return None
    for prefix, key in _PREFIX_MAP:
        if _seg_prefix(path, prefix):
            return key
    return None


def is_work(method: str, path: str) -> bool:
    """Would serving this spend a broker call or add/change a document?"""
    if (method or "").upper() in WRITE_METHODS:
        return True
    return any(seg.lower() in WORK_SEGMENTS for seg in path.split("/") if seg)


def is_exit(method: str, path: str) -> bool:
    """A write that only reduces what a module holds - allowed while the module is OFF."""
    if (method or "").upper() not in WRITE_METHODS:
        return False
    return any(seg.lower() in EXIT_SEGMENTS for seg in path.split("/") if seg)


def pages_for(path: str) -> list[str]:
    """Module keys whose page is this browser path (exact or a sub-page of it)."""
    out = []
    for m in REGISTRY.values():
        for h in (m.href, *m.hrefs):
            if path == h or path.startswith(h.rstrip("/") + "/"):
                out.append(m.key)
                break
    return out


def owned_prefixes() -> list[str]:
    return [p for p, _ in _PREFIX_MAP]
