"""News-Based Intraday Trading - constants, the strategy catalogue and the default settings.

PAPER ONLY. Nothing in this package imports an order-placement function or calls one: the
only broker calls it makes are READS (FULL quotes, 5- and 1-minute candles, the margin
calculator). `PAPER_ONLY` is a constant, not a setting, so no settings change can flip it.

Every threshold below is a DEFAULT. The live values are the versioned settings documents in
`news_intraday_settings` (settings.py); a change applies to entries decided after it, never to
a position already open, which keeps the settings version it opened under.
"""
from __future__ import annotations

import os
from datetime import timedelta, timezone

MODULE_KEY = "news_intraday"          # Main Control key
PAPER_ONLY = True                     # never configurable
IST = timezone(timedelta(hours=5, minutes=30))

# Its own database on the box's second MongoDB (FACTORY_MONGO_URL), never Atlas: Atlas is near
# its quota, and this module must not write a document into any other module's store.
MONGO_URL = os.getenv("FACTORY_MONGO_URL", "").strip()
MONGO_DB = os.getenv("NEWS_INTRADAY_MONGO_DB", "alpha_engine_news_intraday")
ENABLED = bool(MONGO_URL) and os.getenv("NEWS_INTRADAY", "1").strip().lower() not in ("0", "false", "no", "off")

INITIAL_CAPITAL = 1_000_000.0          # Rs 10 lakh per strategy, ring-fenced
TICK = 0.05                            # NSE equity tick

# ── schedule (IST, NSE trading days) ────────────────────────────────────────────────
SCHEDULE = {
    "overnight_collect": "08:30",      # the collector runs all day; at 08:30 the overnight set is frozen for the open
    "universe": "08:45",
    "premarket": "09:00",
    "monitor": "09:15",
    "first_scans": ("09:20", "09:25"),
    "or_complete": "09:30",
    "reassess": "09:40",
    "ranking": "09:45",
    "entry_cutoff": "14:30",
    "squareoff_start": "15:05",
    "squareoff_deadline": "15:10",
    "monitor_end": "15:30",
    "report": "15:45",
}
SESSION_OPEN = "09:15"
SESSION_CLOSE = "15:30"

# ── collector ───────────────────────────────────────────────────────────────────────
POLL_SESSION_S = int(os.getenv("NEWS_INTRADAY_POLL_S", "60"))        # 08:00-15:30 on trading days
POLL_OFF_HOURS_S = int(os.getenv("NEWS_INTRADAY_POLL_OFF_S", "600"))  # evenings, nights, closed days
POLL_BACKOFF_MAX_S = 900
TEXT_MAX = 2000

# ── AI (optional; never decides a trade) ────────────────────────────────────────────
AI_DAILY_MAX = int(os.getenv("NEWS_INTRADAY_AI_DAILY_MAX", "120"))
AI_AUTH_BACKOFF_S = 6 * 3600
AI_ERROR_BACKOFF_S = 900

# ── market data budget for stocks outside the streamed universe ─────────────────────
TIER_B_MAX = int(os.getenv("NEWS_INTRADAY_TIER_B_MAX", "8"))          # watched at once, by news score
QUOTE_MAX_AGE_S = 30.0                 # a quote older than this is not executable
BAR_GRACE_S = 8                        # wait this long after a 5-minute boundary for the bar to land

# ── news impact score (0-100) ───────────────────────────────────────────────────────
NEWS_WEIGHTS = {"source": 15, "materiality": 25, "freshness": 15, "clarity": 15,
                "unexpected": 10, "evidence": 10, "corroboration": 10}
NEWS_CLASSES = ((90, "Very High"), (80, "High"), (70, "Significant"), (60, "Moderate"), (0, "Low"))

# ── technical confirmation score (0-100) ────────────────────────────────────────────
TECH_WEIGHTS = {"trend": 20, "volume": 20, "price_action": 20, "momentum": 15,
                "sector_rs": 10, "market": 10, "liquidity": 5}

# Age buckets of a news item, by minutes since the exchange disseminated it.
AGE_BUCKETS = ((5, "0-5 min"), (15, "5-15 min"), (30, "15-30 min"), (60, "30-60 min"), (180, "1-3 hours"))

DIRECTIONS = ("Strong Bullish", "Bullish", "Neutral", "Bearish", "Strong Bearish", "Unclear")

# ── risk (per strategy; every value is a setting) ───────────────────────────────────
DEFAULT_RISK = {
    "risk_per_trade_pct": 0.5,        # of current equity: Rs 5,000 on Rs 10 lakh
    "daily_loss_pct": 2.0,            # of the day's opening equity, realized + unrealized + charges
    "max_open": 5,
    "max_trades_day": 10,
    "max_position_pct": 25.0,         # position value as % of equity
    "max_open_risk_pct": 1.5,         # all open positions' risk to their stops, as % of equity
    "loss_streak": 3,                 # consecutive losing trades ...
    "cooldown_min": 30,               # ... pause entries this long
    "min_rr": 1.5,
    "leverage": 1.0,                  # > 1 only after Angel's margin calculator verifies the instrument
    "liquidity_pct": 2.0,             # qty at most this % of the stock's average 5-minute volume
    "max_entries_per_event": 1,       # per strategy, per news event, per session: no re-entry loops
    # exit management - both OFF by default. A position keeps the rules it opened with.
    "breakeven_r": 0.0,               # > 0: once the trade has run this many R, the stop moves to entry + charges
    "trail_r": 0.0,                   # > 0: once the trade has run this many R, the stop trails the best price ...
    "trail_atr": 1.0,                 # ... by this many ATR(14) of 5-minute bars (only ever tightens)
}
LEVERAGE_MAX = 5.0

# ── shared entry gates (also settings) ──────────────────────────────────────────────
DEFAULT_GATES = {
    "min_news_score": 70,
    "min_tech_score": 70,
    "min_turnover_cr": 25.0,          # 20-session average traded value, Rs crore/day
    "max_spread_bp": 25.0,            # when a FULL quote shows the book
    "circuit_buffer_pct": 1.0,        # no entry within this % of the price band in the trade's direction
    "overnight_entry_until": "11:00", # overnight news: entries from 09:30 until this time
    "intraday_window_min": 90,        # in-session news: eligible this long after dissemination
    "max_move_from_open_pct": 7.0,    # a stock already this far from its open is over-extended
    "stop_buffer_atr": 0.10,          # stop buffer beyond the structure, in ATR(14) of 5-minute bars
    "target_r": 2.0,
    # narrowing filters - the defaults change nothing
    "entry_start": "09:15",           # this strategy's own entry window, inside the module's 09:15-14:30
    "entry_end": "14:30",
    "allow_long": True,
    "allow_short": True,
    "allowed_categories": None,       # None: every category the strategy trades; a list keeps only those
}

# ── the eight strategies ────────────────────────────────────────────────────────────
# `params` are strategy-specific thresholds. Every one is editable in Strategy Settings and
# versioned there; `version` here is the RULE version (the code), bumped when a rule changes.
STRATEGIES: list[dict] = [
    {"id": "NEWS-01", "name": "Positive News Opening Range Breakout", "short": "Positive ORB",
     "sides": ("LONG",), "timeframe": "5m", "version": "1.0.0",
     "summary": "Overnight positive news (score >= 75): long on a 5-minute close above the first 15 minutes' "
                "high, above VWAP, EMA9 > EMA20, RSI > 55, relative volume >= 1.5, beating NIFTY or its sector.",
     "params": {"min_news": 75, "rsi_min": 55.0, "rvol_min": 1.5, "max_ext_atr": 0.6}},
    {"id": "NEWS-02", "name": "Negative News Opening Range Breakdown", "short": "Negative ORB",
     "sides": ("SHORT",), "timeframe": "5m", "version": "1.0.0",
     "summary": "Overnight negative news (score >= 75): short on a 5-minute close below the first 15 minutes' "
                "low, below VWAP, EMA9 < EMA20, RSI < 45, relative volume >= 1.5, lagging NIFTY or its sector. "
                "Short-eligible stocks only.",
     "params": {"min_news": 75, "rsi_max": 45.0, "rvol_min": 1.5, "max_ext_atr": 0.6}},
    {"id": "NEWS-03", "name": "High-Impact News Momentum", "short": "Momentum",
     "sides": ("LONG", "SHORT"), "timeframe": "5m", "version": "1.0.0",
     "summary": "In-session news (score >= 80, at most 30 minutes old): the first strong 5-minute candle with "
                "relative volume >= 2 that closes beyond the range of the 3 candles before the news, on the "
                "right side of VWAP with momentum. Stop at the candle's opposite extreme.",
     "params": {"min_news": 80, "max_age_min": 30, "rvol_min": 2.0, "body_min": 0.55, "max_ext_atr": 1.0,
                "target_r": 2.0}},
    {"id": "NEWS-04", "name": "News VWAP Pullback", "short": "VWAP pullback",
     "sides": ("LONG", "SHORT"), "timeframe": "5m", "version": "1.0.0",
     "summary": "After a news move with volume, a pullback to VWAP or EMA20 on lighter volume, a rejection "
                "candle, then a break of that candle on renewed volume. Stop beyond the pullback swing.",
     "params": {"min_news": 70, "impulse_atr": 0.5, "impulse_rvol": 1.5, "touch_atr": 0.25,
                "pullback_vol_ratio": 0.8, "max_bars_after_impulse": 12}},
    {"id": "NEWS-05", "name": "Quarterly Results Reaction", "short": "Results",
     "sides": ("LONG", "SHORT"), "timeframe": "5m", "version": "1.0.0",
     "summary": "Confirmed quarterly results with a clear year-on-year change (operating profit, sales, margin; "
                "net profit reported but never scored alone). After 15 minutes of price discovery, a breakout "
                "in the results' direction with relative volume >= 1.5 on the right side of VWAP. Ambiguous "
                "results are skipped.",
     "params": {"min_news": 70, "rvol_min": 1.5, "max_ext_atr": 0.8}},
    {"id": "NEWS-06", "name": "Large Order / Contract Win", "short": "Order win",
     "sides": ("LONG",), "timeframe": "5m", "version": "1.0.0",
     "summary": "A verified order or contract award worth a meaningful share of annual revenue (not an "
                "expression of interest, L1 status or MoU): long on a consolidation breakout with relative "
                "volume >= 2, above VWAP, EMA9 > EMA20, not extended.",
     "params": {"min_news": 70, "min_order_pct_revenue": 5.0, "rvol_min": 2.0, "consol_bars": 4,
                "consol_max_atr": 1.5, "max_ext_atr": 0.6}},
    {"id": "NEWS-07", "name": "News + Sector Strength", "short": "Sector strength",
     "sides": ("LONG", "SHORT"), "timeframe": "5m", "version": "1.0.0",
     "summary": "Positive news in a top-3 sector (sector beating NIFTY, stock beating its sector) - or negative "
                "news in a bottom-3 sector, mirrored: above/below VWAP, EMA alignment, relative volume >= 1.5, "
                "a break of the previous 3 candles.",
     "params": {"min_news": 70, "rvol_min": 1.5, "top_n": 3, "max_ext_atr": 0.8}},
    {"id": "NEWS-08", "name": "News Gap Continuation", "short": "Gap continuation",
     "sides": ("LONG", "SHORT"), "timeframe": "5m", "version": "1.0.0",
     "summary": "Overnight news and a 1%-5% gap in its direction that the first 15 minutes hold: an opening "
                "range breakout with the gap intact, on the right side of VWAP, relative volume >= 1.5. "
                "Circuit-locked stocks are avoided.",
     "params": {"min_news": 70, "gap_min_pct": 1.0, "gap_max_pct": 5.0, "rvol_min": 1.5, "max_ext_atr": 0.8}},
]
STRATEGY_IDS = tuple(s["id"] for s in STRATEGIES)
BY_ID = {s["id"]: s for s in STRATEGIES}

# Validation ranges for the settings editor: (min, max). Anything outside is refused.
PARAM_RANGES = {
    "min_news": (50, 100), "rsi_min": (40, 80), "rsi_max": (20, 60), "rvol_min": (1.0, 10.0),
    "max_ext_atr": (0.1, 3.0), "max_age_min": (5, 120), "body_min": (0.3, 0.95), "target_r": (1.5, 4.0),
    "impulse_atr": (0.2, 3.0), "impulse_rvol": (1.0, 10.0), "touch_atr": (0.05, 1.0),
    "pullback_vol_ratio": (0.3, 1.0), "max_bars_after_impulse": (3, 40), "min_order_pct_revenue": (0.5, 100.0),
    "consol_bars": (3, 12), "consol_max_atr": (0.5, 4.0), "top_n": (1, 6), "gap_min_pct": (0.5, 5.0),
    "gap_max_pct": (1.0, 10.0),
    "risk_per_trade_pct": (0.05, 2.0), "daily_loss_pct": (0.25, 5.0), "max_open": (1, 10),
    "max_trades_day": (1, 30), "max_position_pct": (2.0, 50.0), "max_open_risk_pct": (0.25, 5.0),
    "loss_streak": (2, 10), "cooldown_min": (5, 240), "min_rr": (1.0, 5.0), "leverage": (1.0, LEVERAGE_MAX),
    "liquidity_pct": (0.1, 10.0), "max_entries_per_event": (1, 3),
    "min_news_score": (50, 100), "min_tech_score": (50, 100), "min_turnover_cr": (1.0, 1000.0),
    "max_spread_bp": (2.0, 200.0), "circuit_buffer_pct": (0.25, 5.0), "intraday_window_min": (15, 240),
    "max_move_from_open_pct": (2.0, 20.0), "stop_buffer_atr": (0.0, 1.0),
    "breakeven_r": (0.0, 5.0), "trail_r": (0.0, 10.0), "trail_atr": (0.25, 5.0),
}
# HH:MM settings and the window each must stay inside
TIME_KEYS = {"overnight_entry_until": ("09:30", "14:30"), "entry_start": ("09:15", "14:30"),
             "entry_end": ("09:15", "14:30")}
BOOL_KEYS = {"allow_long", "allow_short"}
LIST_KEYS = {"allowed_categories"}


def news_class(score: float | None) -> str:
    s = float(score or 0)
    for floor, label in NEWS_CLASSES:
        if s >= floor:
            return label
    return "Low"


def age_bucket(minutes: float | None) -> str:
    if minutes is None:
        return "unknown"
    for upto, label in AGE_BUCKETS:
        if minutes < upto:
            return label
    return "older than 3 hours"
