"""BTC Strategy Lab: every lab-wide choice in one place (venue facts, costs, risk defaults, collections, calendar)."""

from __future__ import annotations

import os

from .. import config as WC

LAB_VERSION = "btc-lab-1"

# ---- the instrument (Delta Exchange India, read from /v2/products/BTCUSD on 5 Dec 2026) ---------------------------
SYMBOL = "BTCUSD"
PRODUCT_ID = 27
CONTRACT_BTC = 0.001          # one contract = 0.001 BTC (clm.delta-btcusd-spec)
TICK = 0.5                    # USD
MAX_CONTRACTS = 125_000       # position_size_limit
INITIAL_MARGIN_MIN = 0.005    # 200x at the base tier
MAINT_MARGIN = 0.0025         # 0.25% (clm.delta-maintenance-margin)
PRICE_BAND = 0.05             # orders outside +-5% of mark are refused by the venue

REST_URL = WC.DELTA_BASE_URL                 # https://api.india.delta.exchange
WS_URL = os.getenv("WMI_LAB_WS_URL", "wss://public-socket.india.delta.exchange")   # the old address refuses the order book since 22 Dec 2026
REFERENCE_SYMBOLS = ("ETHUSD", "XAUTUSD")    # same-venue cross references (live tickers + 5m bars)

# ---- costs (clm.delta-fee-rates, clm.delta-cost-of-a-round-trip, clm.funding-no-venue-fee) ------------------------
TAKER_FEE = 0.0005            # of notional
MAKER_FEE = 0.0002
GST = 0.18                    # on the exchange fee only; funding is between traders and carries no fee or GST
FUNDING_HOURS_UTC = (0, 8, 16)   # 05:30, 13:30, 21:30 IST (clm.delta-funding-schedule)

# ---- data ----------------------------------------------------------------------------------------------------------
TF = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400}
TF_ORDER = list(TF)
KEEP_BARS = {"1m": 2880, "3m": 1200, "5m": 1440, "15m": 960, "30m": 720, "1h": 1440, "4h": 540}
BOOK_LEVELS = 60              # levels kept per side from each order-book snapshot (Delta's ob_l2 sends the best 15)
STALE_BOOK_S = 12             # an order book older than this blocks new entries
STALE_TRADE_S = 60            # no trade print for this long (BTCUSD prints many a second) = the trade feed is stale
WS_SILENCE_S = 30             # no message at all for this long: reconnect
BAR_SETTLE_S = 4              # a minute is read from REST this many seconds after it ends

# ---- the shared desk's defaults (the owner's brief, section 6); every one is changeable on the Settings tab -------
DEFAULT_SETTINGS = {
    "master_on": True,            # OFF: no new entries anywhere; open positions are still managed to their exits
    "records_on": True,           # each strategy's own forward record keeps trading its signals
    "capital_inr": 1_000_000.0,
    "risk_pct": 0.5,              # of current equity, per trade
    "daily_loss_pct": 2.0,        # of the day's opening equity (IST day)
    "max_positions": 3,
    "max_open_risk_pct": 1.5,
    "max_dd_pct": 10.0,           # from the equity peak: the desk stops opening until the owner resumes it
    "loss_streak": 3,             # consecutive losing trades of one strategy on the desk ...
    "cooldown_min": 240,          # ... pause that strategy's desk entries this long
    "desk_streak_pause_min": 60,  # the desk's own 3 losses in a row pause all new desk entries this long
    "max_same_direction": 2,      # correlated exposure: every position is BTC, so cap one-direction positions
    "leverage": 10.0,
    "max_cost_r": 0.35,           # skip a trade whose round-trip costs would exceed this share of its risk
    "max_spread_bp": 3.0,         # skip entries while the quoted spread is wider (median 0.08 bp: exp.spread_liquidity)
    "usd_inr_fixed": None,        # Delta India's fixed platform rate, if the owner enters it; else the market rate
    "event_blackout_min": 15,     # no new entries this long before/after a scheduled FOMC/CPI release (card.event-wait-rule)
    "desk_skip_flagged": True,    # the desk skips strategies whose own forward record is flagged as underperforming
}
# a strategy's forward record is flagged once it has this many trades and a profit factor below this (it keeps trading
# on its own record, so it can recover; the flag only keeps it off the shared desk while the setting above is on)
FLAG_MIN_TRADES = 30
FLAG_MAX_PF = 0.8
SETTING_LIMITS = {   # key -> (min, max) for numbers the page may set
    "capital_inr": (100_000.0, 100_000_000.0), "risk_pct": (0.05, 2.0), "daily_loss_pct": (0.5, 10.0),
    "max_positions": (1, 10), "max_open_risk_pct": (0.1, 6.0), "max_dd_pct": (2.0, 50.0), "loss_streak": (1, 20),
    "cooldown_min": (0, 7 * 1440), "desk_streak_pause_min": (0, 1440), "max_same_direction": (1, 10),
    "leverage": (1.0, 50.0), "max_cost_r": (0.05, 1.0), "max_spread_bp": (0.5, 50.0), "usd_inr_fixed": (50.0, 200.0),
    "event_blackout_min": (0, 120),
}
USD_INR_FALLBACK = 90.0       # used only until the first market read; every trade records the rate it used

# ---- collections (the module's database, alpha_engine_world_market) ------------------------------------------------
COLL = {
    "settings": "wmi_lab_settings",       # one doc: the owner's settings + strategy switches
    "engine": "wmi_lab_engine",           # the engine's heartbeat, feed health, live quotes, risk state
    "strategies": "wmi_lab_strategies",   # one doc per strategy VERSION (id@vN): rules, evidence, verification
    "signals": "wmi_lab_signals",         # every signal and what each book did with it
    "positions": "wmi_lab_positions",     # open (and pending-limit) positions of every book
    "trades": "wmi_lab_trades",           # closed trades of every book (records and the desk)
    "orders": "wmi_lab_orders",           # the desk's paper order lifecycle
    "equity": "wmi_lab_equity",           # desk equity every 5 minutes
    "logs": "wmi_lab_logs",               # execution log (14 days)
    "market": "wmi_lab_market",           # market-intelligence snapshots (now + 5-minute history)
    "board": "wmi_lab_board",             # computed leaderboard / analytics documents
    "research": "wmi_lab_research",       # research analysis, processed-item ledger, candidates
    "commands": "wmi_lab_commands",       # owner commands for the engine (emergency close, resume)
}
LOG_TTL_DAYS = 14
MARKET_HISTORY_DAYS = 30
DESK = "desk"
REC = "rec"

# ---- scheduled macro releases (times in US Eastern; verified Dec 2026) ---------------------------------------------
# FOMC statements at 14:00 ET on the meeting's second day: 2026 from clm.fomc-2026-calendar; 2027 from the Fed's
# revised calendar of 12 Nov 2026 (the 26-27 Oct 2027 meeting makes no policy decision, so it is not a release).
# CPI at 08:30 ET: evt.cpi-2026-12-10 and the BLS 2027 schedule. Curated future events in the knowledge base
# (wmi_events, kinds fomc/cpi) are added at run time, so new research extends this list.
MACRO_EVENTS = [
    ("fomc", "2026-12-09", "14:00"),
    ("cpi", "2026-12-10", "08:30"),
    ("cpi", "2027-01-13", "08:30"), ("fomc", "2027-01-27", "14:00"),
    ("cpi", "2027-02-11", "08:30"),
    ("cpi", "2027-03-10", "08:30"), ("fomc", "2027-03-17", "14:00"),
    ("cpi", "2027-04-13", "08:30"), ("fomc", "2027-04-28", "14:00"),
    ("cpi", "2027-05-12", "08:30"),
    ("fomc", "2027-06-09", "14:00"), ("cpi", "2027-06-10", "08:30"),
    ("cpi", "2027-07-14", "08:30"), ("fomc", "2027-07-28", "14:00"),
    ("cpi", "2027-08-11", "08:30"),
    ("cpi", "2027-09-14", "08:30"), ("fomc", "2027-09-15", "14:00"),
    ("cpi", "2027-10-14", "08:30"),
    ("cpi", "2027-11-10", "08:30"), ("fomc", "2027-11-17", "14:00"),
    ("cpi", "2027-12-10", "08:30"),
]
EVENT_TIME_ET = {"fomc": "14:00", "cpi": "08:30"}

# ---- outside reference data (all public, no key) ------------------------------------------------------------------
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
NASDAQ_SYMBOL = "NQ=F"        # Nasdaq-100 futures (CME): the equity risk reference (clm.btc-equity-correlation-rose)
USDINR_SYMBOL = "USDINR=X"
COINMETRICS = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
ONCHAIN_METRICS = ("CapMVRVCur", "FlowInExNtv", "FlowOutExNtv", "SplyExNtv", "AdrActCnt", "TxCnt", "HashRate")
MEMPOOL = "https://mempool.space/api/v1"
HTTP_UA = "TradingAI-BTCLab/1.0 (paper research)"
