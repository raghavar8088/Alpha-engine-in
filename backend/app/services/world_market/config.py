"""World Market Info: every module-wide choice in one place."""

from __future__ import annotations

import os
from datetime import timezone

UTC = timezone.utc
SCHEMA_VERSION = 1

# The box's second MongoDB (the compose `mongodb` service), like the other research modules. MONGO_URL is the
# production Atlas and is never used here.
DB_URL = os.getenv("WMI_MONGO_URL", os.getenv("FACTORY_MONGO_URL", "")).strip()
DB_NAME = os.getenv("WMI_MONGO_DB", "alpha_engine_world_market")

# Assets. A document always carries its `asset`, so a second asset never mixes with the first.
ASSETS = {
    "BTC": {"name": "Bitcoin", "kind": "crypto", "venues": ["delta_india"],
            "instruments": {"delta_india:BTCUSD": {"venue": "delta_india", "symbol": "BTCUSD"}}},
}
DEFAULT_ASSET = "BTC"

# The configured trading venue: Delta Exchange India (api.india.delta.exchange), as every desk in this app uses.
VENUE = "delta_india"
VENUE_LABEL = "Delta Exchange India"
DELTA_BASE_URL = os.getenv("WMI_DELTA_URL", "https://api.india.delta.exchange").rstrip("/")

# ---- the knowledge taxonomy (the brief's A-J); coverage is counted against these ----------------------------------
CATEGORIES = {
    "foundations": "Bitcoin foundations",
    "market_structure": "Market structure",
    "price_behavior": "Price behaviour",
    "technical_analysis": "Technical analysis",
    "order_flow": "Liquidity and order flow",
    "derivatives": "Derivatives",
    "onchain": "On-chain analysis",
    "macro": "Macro and cross-market influences",
    "risk_process": "Trading process and risk",
    "delta_venue": "Delta-specific BTC trading",
}

# The brief's sub-topics per category. A knowledge article names the topics it covers (`topics`), so the page can
# show each topic as covered or as a gap. Expandable: a new topic is a new line here.
TOPICS = {
    "foundations": {"utxo_nodes_consensus": "Blockchain, transactions, UTXOs, nodes and consensus",
                    "pow_mining": "Proof of work, mining, difficulty and hash rate",
                    "supply_halvings": "Supply issuance, halvings and the supply cap",
                    "fees_mempool": "Transaction fees, mempool congestion and settlement",
                    "custody": "Custody, wallets, exchange custody and counterparty exposure",
                    "holding_vs_derivatives": "Holding BTC versus trading BTC derivatives"},
    "market_structure": {"instruments": "Spot, perpetual futures, dated futures and options",
                         "venues": "Centralised and decentralised venues",
                         "fragmentation": "Fragmented liquidity and venue-specific price discovery",
                         "participants": "Market makers, institutions, miners, hedgers, arbitrageurs, retail",
                         "microstructure": "Bid/ask spread, depth, market and limit orders, slippage",
                         "price_types": "Last traded price, index price and mark price",
                         "quote_settlement": "USD, USDT and other quote/settlement currencies"},
    "price_behavior": {"regimes": "Trends, ranges, transitions and volatility regimes",
                       "breakouts": "Breakouts, failed breakouts, pullbacks and reversals",
                       "momentum_reversion": "Momentum continuation and mean reversion",
                       "vol_tails": "Volatility clustering, jumps, drawdowns and tail events",
                       "squeezes": "Long/short squeezes and liquidation cascades",
                       "calendar": "Weekend, weekday, time-of-day and session effects",
                       "multi_timeframe": "Multi-timeframe relationships",
                       "breakdowns": "When normal relationships break down"},
    "technical_analysis": {"structure": "Candlesticks and objectively defined market structure",
                           "levels": "Support/resistance and prior highs/lows",
                           "indicators": "Moving averages, RSI, MACD, ATR, ADX and Bollinger Bands",
                           "vwap_profile": "VWAP, anchored VWAP and volume profile",
                           "donchian_compression": "Donchian channels and volatility compression",
                           "divergence_patterns": "Divergence, chart patterns and trend filters",
                           "pitfalls": "Indicator lag, repainting, hindsight bias and ambiguous rules"},
    "order_flow": {"book": "Order-book depth and imbalance",
                   "aggression": "Aggressive buying/selling and trade classification",
                   "cvd": "Volume delta and cumulative volume delta",
                   "absorption": "Absorption, exhaustion and liquidity replenishment",
                   "footprint_heatmap": "Footprints and heatmaps",
                   "book_limits": "Limits of visible order books",
                   "liquidations": "Estimated liquidation levels versus reported liquidation events",
                   "intent": "Why order-book observations do not prove intent"},
    "derivatives": {"funding": "Funding rates and payment mechanics",
                    "open_interest": "Open interest and its interpretation",
                    "basis": "Futures basis, carry and term structure",
                    "margin_liquidation": "Margin, leverage, liquidation, insurance funds and deleveraging",
                    "options": "Options pricing, implied/realised volatility, Greeks, skew and expiries",
                    "positioning_limits": "Limits of put/call ratios, max pain and inferred positioning"},
    "onchain": {"exchange_flows": "Exchange inflows/outflows and balance estimates",
                "realized_metrics": "Realised cap, realised price, MVRV and SOPR",
                "cohorts": "Holder cohorts, spending behaviour and coin age",
                "miners": "Miner activity and mining economics",
                "activity": "Active addresses, transactions and transfer volume",
                "entity_uncertainty": "Entity adjustment and wallet-label uncertainty",
                "revisions": "Publication delays, revisions and provider differences"},
    "macro": {"policy": "Interest rates, monetary policy, inflation and employment",
              "cross_assets": "US dollar, Treasury yields, equities, gold and liquidity",
              "etf": "ETF holdings/flows and institutional participation",
              "stablecoins": "Stablecoin supply and depegging",
              "shocks": "Regulation, exchange and security incidents, geopolitics",
              "correlations": "Rolling correlations and regime changes"},
    "risk_process": {"sizing": "Position sizing and risk per trade",
                     "stops": "Stop placement and invalidation",
                     "expectancy": "Risk/reward, win rate, expectancy, drawdown and risk of ruin",
                     "costs": "Fees, spreads, slippage, funding and charges",
                     "discipline": "Trade journaling and execution discipline",
                     "biases": "Overtrading, revenge trading, overfitting and survivorship bias",
                     "operational": "Operational risks, outages and stale data"},
    "delta_venue": {"venue": "Configured venue (Delta India)",
                    "contracts": "Product symbols, contract types, multipliers and minimum size",
                    "ticks_units": "Tick size, quantity increments and settlement currency",
                    "margin_rules": "Margin and liquidation rules",
                    "orders": "Supported order types and trigger-price behaviour",
                    "funding_fees": "Funding schedule and fees",
                    "api": "API limits, market-data channels and historical availability"},
}

# ---- evidence vocabulary ----------------------------------------------------------------------------------------
CLAIM_CLASSES = {
    "documented_fact": "Documented fact",
    "empirical_observation": "Empirical observation",
    "creator_claim": "Creator claim",
    "research_hypothesis": "Research hypothesis",
    "interpretation": "Interpretation",
    "disputed": "Disputed",
    "outdated": "Outdated",
    "insufficient_evidence": "Insufficient evidence",
}
# Three separate judgements, never collapsed into one number.
AUTHORITY = ("primary", "secondary", "tertiary", "promotional", "unassessed")   # who the source is, for this kind of claim
EXTRACTION = ("verbatim", "close_paraphrase", "summary", "inferred")     # how faithfully the claim was taken from it
STRENGTH = ("strong", "moderate", "weak", "none")                       # how well the evidence supports the claim
STANCES = ("supports", "contradicts", "context")
REVIEW = ("unreviewed", "reviewed", "needs_check", "rejected")
SOURCE_TYPES = ("protocol_doc", "exchange_doc", "vendor_methodology", "regulator", "central_bank", "statistics_agency",
                "academic", "education", "creator_video", "news", "internal_study", "dataset", "user_note",
                "unclassified")
ACCESS_STATUS = ("ok", "metadata_only", "blocked", "paywalled", "not_found", "failed", "unchecked", "changed",
                 "retracted")
STORAGE_RIGHTS = ("link_only", "summary_and_excerpts", "full_text_permitted")

# ---- strategy research cards ------------------------------------------------------------------------------------
RULE_LABELS = {
    "stated": "Explicitly stated by source",
    "inferred": "Inferred from evidence",
    "proposed": "Proposed by researcher",
    "unspecified": "Unspecified",
}
CARD_STATES = ("discovered", "extracted", "needs_clarification", "research_ready", "backtest_ready", "evaluated",
               "rejected", "paper_candidate")
EVIDENCE_LEVELS = ("educational", "anecdotal", "backtested", "forward_tested", "independently_reproducible")

# ---- jobs -------------------------------------------------------------------------------------------------------
JOB_STATES = ("discovered", "queued", "processing", "paused", "completed", "partial", "blocked", "failed", "cancelled")
JOB_ACTIVE = ("discovered", "queued", "processing", "paused")
JOB_KINDS = {
    # scheduled (the worker enqueues them, one per time slot)
    "market_snapshot": "Delta ticker snapshot (mark, index, last, bid/ask, open interest, funding)",
    "candles_update": "Delta candles (1m rolling, 1h from listing) and mark-price candles",
    "funding_update": "Delta funding-rate history (hourly series)",
    "instrument_meta": "Delta instrument metadata (dated versions)",
    "source_refresh": "Re-check stored web sources for changes (versions kept)",
    "analyses_run": "Recompute the market-behaviour analyses",
    "retention": "Apply the retention tiers",
    "kb_seed": "Import the curated knowledge base",
    # on request (write key)
    "source_import": "Import a web page or document by URL",
    "youtube_import": "Import a YouTube video, channel or playlist (metadata; transcripts as available)",
    "transcript_import": "Attach a user-supplied transcript to a stored video",
}
SCHEDULED = {   # kind -> seconds between runs (settings may override)
    "market_snapshot": 300,
    "candles_update": 900,
    "funding_update": 3600,
    "instrument_meta": 86400,
    "source_refresh": 7 * 86400,
    "analyses_run": 86400,
    "retention": 86400,
}
LEASE_S = 300                  # a job's lease; a worker that dies leaves it for the next one after this
MAX_ATTEMPTS = 4
BACKOFF_S = (60, 300, 1800, 7200)
MAX_QUEUED_REQUESTS = 200      # on-request jobs waiting at once (the queue is bounded)
MAX_REQUESTS_PER_HOUR = 40     # on-request jobs a key may create an hour
WORKER_IDLE_S = 5

# ---- fetching (urlguard) ----------------------------------------------------------------------------------------
FETCH_TIMEOUT_S = 20.0
FETCH_MAX_BYTES = 6 * 1024 * 1024
FETCH_MAX_REDIRECTS = 5
FETCH_PORTS = (80, 443)
FETCH_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "text/markdown", "application/pdf",
               "application/json", "application/xml", "text/xml", "application/atom+xml", "application/rss+xml")
HOST_MIN_INTERVAL_S = 3.0      # politeness: at most one request to a host this often
USER_AGENT = "TradingAI-WorldMarketInfo/1.0 (research; contact: site owner)"
EXCERPT_MAX_CHARS = 600        # a stored evidence excerpt (sources whose rights do not allow full text)
TEXT_SAMPLE_CHARS = 4000       # the text kept from a fetched page for review and search

# ---- market data ------------------------------------------------------------------------------------------------
DATASETS = {   # id -> what it is; every row keeps venue and instrument identity through its dataset
    "delta_india:BTCUSD:1h": {"asset": "BTC", "symbol": "BTCUSD", "series": "trade", "resolution": "1h", "seconds": 3600,
                              "backfill_from": "listing", "units": "USD per BTC; volume in contracts (0.001 BTC)",
                              "liquid_min_day_contracts": 100_000},
    # the 1-minute window covers only the last 30 days, long after the book became liquid: no liquidity threshold
    "delta_india:BTCUSD:1m": {"asset": "BTC", "symbol": "BTCUSD", "series": "trade", "resolution": "1m", "seconds": 60,
                              "backfill_days": 30, "units": "USD per BTC; volume in contracts (0.001 BTC)"},
    "delta_india:MARK:BTCUSD:1h": {"asset": "BTC", "symbol": "MARK:BTCUSD", "series": "mark", "resolution": "1h", "seconds": 3600,
                                   "backfill_from": "listing", "units": "USD per BTC (mark price)"},
    "delta_india:FUNDING:BTCUSD:1h": {"asset": "BTC", "symbol": "FUNDING:BTCUSD", "series": "funding", "resolution": "1h",
                                      "seconds": 3600, "backfill_from": "listing",
                                      "units": "funding rate, percent per 8-hour interval (Delta quotes a percent)"},
    "delta_india:OI:BTCUSD:1h": {"asset": "BTC", "symbol": "OI:BTCUSD", "series": "open_interest", "resolution": "1h", "seconds": 3600,
                                 "backfill_from": "listing", "units": "open interest in BTC (Delta's OI: candles)"},
    # a cross-market reference on the same venue: Delta's tokenised-gold perpetual (XAUT), NOT COMEX gold
    "delta_india:XAUTUSD:1h": {"asset": "BTC", "symbol": "XAUTUSD", "series": "trade", "resolution": "1h", "seconds": 3600,
                               "backfill_from": "listing", "reference": True,
                               "units": "USD per XAUT (one troy ounce of tokenised gold); a reference series",
                               # a minimal rule for the reference: every day must trade with a range (its contract
                               # size differs from BTCUSD's, so the BTC threshold does not apply)
                               "liquid_min_day_contracts": 1},
}
# Delta's BTCUSD book was nearly empty for weeks after its listing (quality.py): analyses of a traded series start on
# the first day of this many consecutive liquid days (thresholds per dataset: liquid_min_day_contracts).
LIQUID_RUN_DAYS = 30
SERIES_JOB = {"trade": "candles_update", "mark": "candles_update", "open_interest": "candles_update",
              "funding": "funding_update"}
LISTING_FALLBACK = "2023-12-18T13:10:39Z"        # Delta's launch_time for BTCUSD (read 28 Nov 2026); metadata wins
RETENTION_DAYS = {"delta_india:BTCUSD:1m": 45, "snapshots": 30}

# ---- AI (optional wording of Ask answers only) -------------------------------------------------------------------
AI_DAILY_USD = float(os.getenv("WMI_AI_DAILY_USD", "1.0"))
AI_MODEL = os.getenv("WMI_AI_MODEL", "claude-sonnet-5-5")
AI_PRICE_USD_PER_MTOK = {"in": 2.0, "out": 10.0}    # as the AI Final Gate prices claude-sonnet-5-5
AI_MAX_OUTPUT_TOKENS = 1200

# ---- the write key ----------------------------------------------------------------------------------------------
KEY_ITERATIONS = 240_000
KEY_FAILS_PER_15MIN = 6
