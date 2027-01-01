"""Indian Market Option Live Trading > Best Backtested Strategies - PAPER MONEY ONLY.

Built 19-20 Dec 2026 at the owner's request: "now create a module, under Indian Market Option Live Trading module name it
as the best backtested strategies, there add this strategies and their backtested data, and they have to do paper trading
from money by 50 k for each strategies what i mentioned in this images" (23 result tables of the 19 Dec studies).

63 option-BUYING books, each with its own Rs 50,000 paper account, 1 lot a trade, always on: nothing to switch, size or
close. The three sellers of those tables (AT2-01, QI2-01, AT2-03 V20) are left out: this module only buys options, as the
live desk (the owner, 16 Dec 2026), and Rs 50,000 cannot carry a sold lot's margin.

Each book trades the way its backtest priced it (frontend/lib/bestBtData.ts holds those results):
  copy    the source desk's own trade. An option trade buys the same option; an index signal buys the at-the-money call
          (buy) or put (sell) of the nearest expiry, the next one on an expiry day (Bank Nifty: monthly), and a position
          held over its expiry rolls to the next one at 15:10 that day. In when the source opens, out when it closes.
          A copy of the Premium paper desk IS the desk's trade since 28 Dec 2026 (the owner: "same strategy is showing
          different wins in two modules"): its option, its price, its time - best_bt_desk.py says why and how.
  vrun    a version of a Premium (727) strategy: the source's trade with the version's filters (no new trade before /
          from a time, one direction, expiry days, India VIX, with the day's trend, the opening gap, yesterday's range,
          trades a day), its contract change (strike steps, the next expiry) and its exits (hold to 15:14 with a premium
          stop instead of the strategy's exit, a trailing premium stop, out after N minutes, out by a time; PNT-01 V8:
          a trailing stop on NIFTY one risk behind its best print). A version that holds past its source trade takes no
          new trade until it is out (the backtest's rule).
  scalp   a version of a NIFTY 50 Option Scalping strategy: the desk's fire with the version's filters and option, and
          the desk's exits on the version's own option: premium target / stop checked on the desk's 10-minute cycle
          (09:20, 09:30 ... 15:20), out at 15:15 (1-hour books), or after 5 days and at 15:15 on the expiry day (4-hour
          and daily books). A version that keeps the desk's option and exits simply sells when the desk sells.
  native  PNT-01 V14 (RSI 65 / 35 instead of 70 / 30): the desk's own PNT-01 rules run here on NIFTY's 5-minute candles
          from Angel - Supertrend (10, 3), RSI 14, Bollinger (20, 2) and yesterday's classic pivots; the option whose
          price is nearest 1% of NIFTY, out when the Supertrend flips, at a 50% premium fall, or at 15:14.
  AX-03   (native too, added 22 Dec 2026: the owner's "yes, add the top 15 as paper trades only") 15 versions of AX-03,
          the break of NIFTY's 9:30-10:00 range, the best of 500 tested on 23 Nov - 21 Dec 2026. Their rules
          (best_bt_ax03.py) run here on NIFTY's closed 1-minute candles, as their backtest did: the option is bought once
          the minute that broke the range has closed, and sold once a closed minute reached NIFTY's stop or target.
  RB      (native too, added 24 Dec 2026: the owner's "yes add these 10 as paper trading books") the break of ten other
          morning ranges, each with its own target, stop and day rule, two strikes in the money: the ten picks of a test of
          3.78 crore strategies on 3 Aug 2020 - 23 Dec 2026. The same rules file and the same step as AX-03's versions.
  SW      (native too, added 25 Dec 2026: the owner's "yes" to one book) table M: the 9:15-9:30 range with the stop and the
          target in each other's place, optimised. The same rules file and step again; it decides from 9:35 on.
  TP      (native too, added 24 Dec 2026: the owner's "yes do it" to five books that buy for the first 10 points) table L:
          the big candle, two versions of it, a Supertrend flip and the strong first candle, at the money, 2 LOTS a trade:
          one lot sold at +10, the other run. Rules, exits and their own faster loop: best_bt_ten.py.
  videos  (native too, added 22 Dec 2026: the owner's "add these strategies also") the 12 option-buying strategies of ten of
          the owner's YouTube videos. Their rules (best_bt_videos.py) run on NIFTY's and the options' closed 1-minute candles and one
          snapshot of the option chain a minute, as their backtest did. A resting stop order is filled at its level, as an
          exchange would fill it; every other fill is at the live offer or bid. Video 109 holds overnight and sells at 9:25.
NIFTY's closed minutes for AX-03, RB and SW come from the app's own price stream (angel_stream, in memory), and from Angel's candle
API for any minute the stream was not connected for: that API refuses most calls on a busy day, and a break seen five
minutes late is not taken. Yesterday's close comes from the app's own stored candles, else from Angel.
The filters' day facts are measured as the backtests did: yesterday's close and its 09:15-15:14 range from Angel's
1-minute NIFTY / Bank Nifty candles, today's open from the index quote, India VIX at the decision.

SOURCES (read only, never written): the Premium paper desk (premium_trades, V0 books), the NIFTY 50 Option Scalping desk
(nifty_scalp_positions) and the Index Option Buying Strategy Factory (factory_desk_positions, desk index-buying). Only a
trade the source opens after this desk is running is copied (within COPY_WINDOW_S of its entry; a plain copy of the Premium
desk holds every trade the desk has): books start at deploy.

PAPER FILLS on Angel's live quotes: bought at the best offer, sold to close at the best bid (the last price when that side
is empty), Angel's option charges on every close. A trade copied from the Premium desk in the desk's own option carries the
desk's price and time instead (best_bt_desk.py). A buy needs its premium in the account (Rs 50,000 + closed P&L - the
premium of open trades); when the account cannot pay, the entry is skipped and says so.

SEPARATE FROM EVERY OTHER DESK: its own collections (best_bt_positions, best_bt_state, best_bt_meta) and its own loop,
started by its own guarded hook in main.py. No order call is made or imported here - only Angel's quotes and candles.
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import numpy as np
from pymongo.errors import DuplicateKeyError

from app.core.db import db, nifty_scalp_positions_collection
from app.services import best_bt_ax03 as AX
from app.services import best_bt_desk as DESK
from app.services import best_bt_ten as TEN
from app.services import best_bt_videos as YT
from app.services import option_live_engine as LE      # read only: its contract lookup, quotes, symbols, charges, clock
from app.services.angel_client import angel_client

logger = logging.getLogger("best_bt")

ENABLED = os.getenv("BEST_BT_ENABLED", "1").strip().lower() not in ("0", "false", "off", "no")
TICK_S = float(os.getenv("BEST_BT_TICK_S", "15"))
DESK_PRICES = os.getenv("BEST_BT_DESK_PRICES", "1").strip().lower() not in ("0", "false", "off", "no")   # best_bt_desk.py
START_DELAY_S = 100.0                  # after the live desk (60 s) and its paper twin (90 s)
START_CASH = 50_000.0                  # the owner: "paper trading from money by 50 k for each strategy"
LOTS = 1                               # a trade, unless the book's spec says otherwise (table L: 2)
PART_ORDER_FEE = 23.6                  # one more sale order when a trade is sold in two parts
COPY_WINDOW_S = 1200.0                 # a source trade older than this is not copied (as the live desk)
MISSING_GRACE_S = 300.0                # a source trade gone from its desk this long counts as closed
ENTRY_CUTOFF = "15:25"
SESSION = ("09:15", "15:30")
HOLD_END = "15:14"                     # vrun "hold": out at 15:14 (the backtest's minute 359)
ROLL_AT = "15:10"                      # an index position held over its expiry rolls at 15:10 that day
EXPIRY_OUT = "15:20"                   # any other position still open on its contract's expiry day
NO_QUOTE_CLOSE = "15:25"               # an exit without a price by then is booked at the last price seen
NATIVE_END = "15:14"
SCALP_SQUARE_MIN = 915                 # the scalping desk's 15:15
SCALP_CUTOFF_MIN = 905
SWING_DAYS = 5
VIX_TOKEN = "99926017"
STEP = {"NIFTY": 50, "BANKNIFTY": 100}
INDEX_TOKEN = {u: LE.UNDERLYINGS[u]["index_token"] for u in STEP}
# 2025 quantiles the backtests' filters were fixed at (D:/tmp/bt727/v20/facts.pkl): the opening gap 33/67/90% and
# yesterday's range 33/67% (as a share of yesterday's close)
Q = {"NIFTY": {"gap": (0.001811565819571961, 0.003218468407989697, 0.004874491535853805),
               "rng": (0.005940651200066374, 0.008946348490423221)},
     "BANKNIFTY": {"gap": (0.002083051679604924, 0.003462516583144939, 0.006095505891298973),
                   "rng": (0.007558991696987205, 0.010367052502325298)}}
# the scalping desk's strategies this desk reads, by the name its positions must carry (a position under another name is
# a different rule now living under that id: never copied) and the desk's numbers for their timeframe
NS_NAMES = {"ns_1h_12": "RSI Divergence · 1 hour", "ns_1h_40": "Morning / Evening Star · 1 hour",
            "ns_4h_37": "Inside Bar Breakout · 4 hours", "ns_4h_48": "Fibonacci 61.8% Bounce · 4 hours",
            "ns_1d_47": "HH/HL Structure Shift · 1 day", "ns_1d_20": "MACD Divergence · 1 day",
            "ns_4h_16": "ROC Sign Flip · 4 hours"}
NS_TF = {"1h": ("intraday", 50.0, 28.0), "4h": ("swing", 60.0, 32.0), "1d": ("swing", 70.0, 35.0)}
FACTORY_DESK = "index-buying"
VRUN_EXITS = ("hold", "pstop", "trail", "maxhold", "texit", "itrail")

positions_coll = db["best_bt_positions"]    # _id "bb|<book>|<source trade id>" (a roll adds "|r<n>")
state_coll = db["best_bt_state"]            # _id "bb|<book>|<source trade id>": what was decided about it
meta_coll = db["best_bt_meta"]              # day facts, the native book's bar marks
scalp_coll = nifty_scalp_positions_collection


def _factory_coll():
    """The Strategy Factory desks' positions (the box's local MongoDB when FACTORY_MONGO_URL is set)."""
    from app.services import factory_desks
    return factory_desks.POSITIONS


# ── the books ─────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, eq=False)
class Book:
    id: str
    name: str
    group: str
    source: str                         # premium | scalp | factory | native
    family: str                         # copy | vrun | scalp | native
    spec: dict = field(default_factory=dict)
    acct: str = ""
    mkt: str = ""
    sid: str = ""
    tf: str = ""
    strategy: str = ""

    @property
    def src_key(self) -> str:
        if self.source == "premium":
            return f"{self.acct}|{self.mkt}"
        if self.source == "factory":
            return f"{self.sid}@{self.tf}"
        return self.sid or self.strategy

    @property
    def underlying(self) -> str:
        return "BANKNIFTY" if self.mkt == "BANKNIFTY" else "NIFTY"


BOOKS: tuple[Book, ...] = (
    Book("ns1h12-v2", "#14 V2", "A", "scalp", "scalp", {'expiry': 'next0'}, sid="ns_1h_12"),
    Book("ns1h40-v8", "#10 V8", "A", "scalp", "scalp", {'trend': 'open'}, sid="ns_1h_40"),
    Book("ns1h12-v8", "#14 V8", "A", "scalp", "scalp", {'trend': 'fade'}, sid="ns_1h_12"),
    Book("ioa01-niftyopt", "IOA-01", "B", "premium", "copy", {}, acct="IOA-01", mkt="NIFTY_OPT"),
    Book("pnt01-niftyopt", "PNT-01", "B", "premium", "copy", {}, acct="PNT-01", mkt="NIFTY_OPT"),
    Book("ddn08-niftyopt", "DDN-08", "B", "premium", "copy", {}, acct="DDN-08", mkt="NIFTY_OPT"),
    Book("ss05-nifty", "SS-05 NIFTY", "B", "premium", "copy", {}, acct="SS-05", mkt="NIFTY"),
    Book("ss01-niftyd", "SS-01 NIFTY daily", "B", "premium", "copy", {}, acct="SS-01", mkt="NIFTY_D"),
    Book("it01-banknifty", "IT-01 Bank Nifty", "B", "premium", "copy", {}, acct="IT-01", mkt="BANKNIFTY"),
    Book("g9007-banknifty", "G90-07 Bank Nifty", "B", "premium", "copy", {}, acct="G90-07", mkt="BANKNIFTY"),
    Book("g9805-nifty", "G98-05 NIFTY", "B", "premium", "copy", {}, acct="G98-05", mkt="NIFTY"),
    Book("th02-nifty", "TH-02 NIFTY", "B", "premium", "copy", {}, acct="TH-02", mkt="NIFTY"),
    Book("thu05-niftyopt", "THU-05", "B", "premium", "copy", {}, acct="THU-05", mkt="NIFTY_OPT"),
    Book("kra01-niftyopt", "KRA-01", "B", "premium", "copy", {}, acct="KRA-01", mkt="NIFTY_OPT"),
    Book("yt19-banknifty", "YT-19 Bank Nifty", "B", "premium", "copy", {}, acct="YT-19", mkt="BANKNIFTY"),
    Book("dhv01-niftyopt", "DHV-01", "B", "premium", "copy", {}, acct="DHV-01", mkt="NIFTY_OPT"),
    Book("sws02-niftyopt", "SWS-02", "B", "premium", "copy", {}, acct="SWS-02", mkt="NIFTY_OPT"),
    Book("spi01-niftyopt", "SPI-01", "B", "premium", "copy", {}, acct="SPI-01", mkt="NIFTY_OPT"),
    Book("tai01-niftyopt", "TAI-01", "B", "premium", "copy", {}, acct="TAI-01", mkt="NIFTY_OPT"),
    Book("hbh01-niftyopt", "HBH-01", "B", "premium", "copy", {}, acct="HBH-01", mkt="NIFTY_OPT"),
    Book("j2702-nifty", "J27-02 NIFTY", "B", "premium", "copy", {}, acct="J27-02", mkt="NIFTY"),
    Book("nj02-nifty", "NJ-02 NIFTY", "B", "premium", "copy", {}, acct="NJ-02", mkt="NIFTY"),
    Book("pnt01-v14", "PNT-01 V14", "C", "native", "native", {'rsi': 65.0}, strategy="PNT-01"),
    Book("ioa01-v3", "IOA-01 V3", "C", "premium", "vrun", {'strike': 2}, acct="IOA-01", mkt="NIFTY_OPT"),
    Book("ioa01-v10", "IOA-01 V10", "C", "premium", "vrun", {'vix': ('gt', 11.58)}, acct="IOA-01", mkt="NIFTY_OPT"),
    Book("pnt01-v8", "PNT-01 V8", "C", "premium", "vrun", {'itrail': 1.0}, acct="PNT-01", mkt="NIFTY_OPT"),
    Book("ddn08-v10", "DDN-08 V10", "C", "premium", "vrun", {'vix': ('gt', 11.58)}, acct="DDN-08", mkt="NIFTY_OPT"),
    Book("ioa01-v4", "IOA-01 V4", "C", "premium", "vrun", {'expiry': 'next0'}, acct="IOA-01", mkt="NIFTY_OPT"),
    Book("awc01-v20", "AWC-01 V20", "D", "premium", "vrun", {'hold': 0.3, 'maxhold': 60, 'prng': ('wide', 1)}, acct="AWC-01", mkt="NIFTY_OPT"),
    Book("awc01-v9", "AWC-01 V9", "D", "premium", "vrun", {'prng': ('wide', 1)}, acct="AWC-01", mkt="NIFTY_OPT"),
    Book("bjj05-v20", "BJJ-05 V20", "D", "premium", "vrun", {'expday': 'skip01', 'vix': ('lt', 12.01), 'hold': 0.3}, acct="BJJ-05", mkt="NIFTY_OPT"),
    Book("atn02-v20", "ATN-02 V20", "D", "premium", "vrun", {'trend': 'pc', 'vix': ('gt', 12.7112), 'gap': ('skip', 1)}, acct="ATN-02", mkt="NIFTY_OPT"),
    Book("adc01-v7", "ADC-01 V7", "D", "premium", "vrun", {'daycap': ('n', 1)}, acct="ADC-01", mkt="NIFTY_OPT"),
    Book("mc202-v9", "MC2-02 V9", "D", "premium", "vrun", {'prng': ('wide', 1)}, acct="MC2-02", mkt="NIFTY"),
    Book("tcm02-v19", "TCM-02 V19", "D", "premium", "vrun", {'hold': 0.5}, acct="TCM-02", mkt="NIFTY_OPT"),
    Book("yt19-v18", "YT-19 V18", "D", "premium", "vrun", {'maxhold': 60}, acct="YT-19", mkt="BANKNIFTY"),
    Book("pnt01-v15", "PNT-01 V15", "D", "premium", "vrun", {'trail': 0.15}, acct="PNT-01", mkt="NIFTY_OPT"),
    Book("ns4h37", "ns_4h_37", "F", "scalp", "copy", {}, sid="ns_4h_37"),
    Book("ns4h48", "ns_4h_48", "F", "scalp", "copy", {}, sid="ns_4h_48"),
    Book("ns1d47", "ns_1d_47", "F", "scalp", "copy", {}, sid="ns_1d_47"),
    Book("ns1d20", "ns_1d_20", "F", "scalp", "copy", {}, sid="ns_1d_20"),
    Book("ns4h16", "ns_4h_16", "F", "scalp", "copy", {}, sid="ns_4h_16"),
    Book("sf0430-1d", "SF0430@1d", "F", "factory", "copy", {}, sid="SF0430", tf="1d"),
    Book("sf0270-4h", "SF0270@4h", "F", "factory", "copy", {}, sid="SF0270", tf="4h"),
    Book("sf0421-4h", "SF0421@4h", "F", "factory", "copy", {}, sid="SF0421", tf="4h"),
    Book("sf0048-1d", "SF0048@1d", "F", "factory", "copy", {}, sid="SF0048", tf="1d"),
    Book("sf0429-4h", "SF0429@4h", "F", "factory", "copy", {}, sid="SF0429", tf="4h"),
    Book("awc01-v20-v25", "AWC-01 V25", "G", "premium", "vrun", {'hold': 0.3, 'maxhold': 60, 'prng': ('wide', 1), 'strike': 2}, acct="AWC-01", mkt="NIFTY_OPT"),
    Book("pnt01-v15-v44", "PNT-01 V44", "G", "premium", "vrun", {'trail': 0.15, 'texit': 870}, acct="PNT-01", mkt="NIFTY_OPT"),
    Book("yt19-v18-v25", "YT-19 V25", "G", "premium", "vrun", {'maxhold': 60, 'strike': 2}, acct="YT-19", mkt="BANKNIFTY"),
    Book("ns4h37-v5", "ns_4h_37 V5", "G", "scalp", "scalp", {'tgt': None}, sid="ns_4h_37"),
    Book("mc202-v9-v13", "MC2-02 V13", "G", "premium", "vrun", {'prng': ('wide', 1), 'trend': 'open'}, acct="MC2-02", mkt="NIFTY"),
    Book("awc01-v9-v49", "AWC-01 V49", "G", "premium", "vrun", {'prng': ('wide', 1), 'hold': 0.3}, acct="AWC-01", mkt="NIFTY_OPT"),
    Book("tcm02-v19-v25", "TCM-02 V25", "G", "premium", "vrun", {'hold': 0.5, 'strike': 2}, acct="TCM-02", mkt="NIFTY_OPT"),
    Book("ns4h48-v50", "ns_4h_48 V50", "G", "scalp", "scalp", {'strike': 1, 'stp': 40, 'last': 750}, sid="ns_4h_48"),
    Book("ns1d47-v46", "ns_1d_47 V46", "G", "scalp", "scalp", {'prng': ('narrow', 0)}, sid="ns_1d_47"),
    Book("dhn08-v49", "DHN-08 V49", "H", "premium", "vrun", {'hold': 0.3}, acct="DHN-08", mkt="NIFTY_OPT"),
    Book("yt09-v49", "YT-09 V49", "H", "premium", "vrun", {'hold': 0.3}, acct="YT-09", mkt="BANKNIFTY"),
    Book("g9805-v50", "G98-05 V50", "H", "premium", "vrun", {'prng': ('wide', 1), 'side': -1, 'vix': ('lt', 14.09)}, acct="G98-05", mkt="NIFTY"),
    Book("yt19-v50", "YT-19 V50", "H", "premium", "vrun", {'texit': 810, 'expday': 'skip01', 'expiry': 'next'}, acct="YT-19", mkt="BANKNIFTY"),
    Book("njo32-v49", "NJO-32 V49", "H", "premium", "vrun", {'hold': 0.3}, acct="NJO-32", mkt="NIFTY_OPT"),
    Book("j4001-v48", "J40-01 V48", "H", "premium", "vrun", {'hold': 0.5}, acct="J40-01", mkt="BANKNIFTY"),
    Book("ctr01-v49", "CTR-01 V49", "H", "premium", "vrun", {'hold': 0.3}, acct="CTR-01", mkt="NIFTY_OPT"),
    *(Book(i, name, "I", "native", "native", spec, strategy="AX-03") for i, name, spec in AX.VERSIONS),
    *(Book(i, name, "K", "native", "native", spec, strategy="RB") for i, name, spec in AX.RANGES),
    *(Book(i, name, "L", "native", "native", spec, strategy=TEN.KEY) for i, name, spec in TEN.BOOKS),
    *(Book(i, name, "M", "native", "native", spec, strategy="SW") for i, name, spec in AX.SWAPPED),
    *(Book(i, name, "J", "native", "native", spec, strategy="YT") for i, name, _rule, spec in YT.BOOKS),
)
BOOKS_BY_ID: dict[str, Book] = {b.id: b for b in BOOKS}
BOOKS_BY_SRC: dict[str, list[Book]] = {}
for _b in BOOKS:
    BOOKS_BY_SRC.setdefault(_b.src_key, []).append(_b)
PREMIUM_KEYS = sorted({b.src_key for b in BOOKS if b.source == "premium"})
SCALP_SIDS = sorted({b.sid for b in BOOKS if b.source == "scalp"})
FACTORY_KEYS = sorted({(b.sid, b.tf) for b in BOOKS if b.source == "factory"})
AX_BOOKS = tuple(b for b in BOOKS if b.strategy == "AX-03")
WAVES = {"AX-03": "wave|ax03", "RB": "wave|rb10", "SW": "wave|sw1"}          # books added later start on their own day: strategy -> its record in best_bt_meta
MINUTE_BOOKS = tuple(b for b in BOOKS if b.strategy in WAVES)      # those that run best_bt_ax03.py's rules on NIFTY's minutes
YT_BOOKS = tuple(b for b in BOOKS if b.strategy == "YT")
GROUPS = {
    "A": "NIFTY scalp 1-hour versions",
    "B": "727 originals: the best on real option prices",
    "C": "60 versions of IOA-01, PNT-01, DDN-08",
    "D": "20 versions of all 727: the best versions",
    "F": "NIFTY 50 best-10 (scalp desk + Strategy Factory)",
    "G": "50 versions of the 9-strategy table: best version each",
    "H": "50 versions of all 727: profitable in every window",
    "I": "AX-03: the 15 best of 500 versions last month",
    "K": "Range breakouts: ten optimised morning ranges",
    "L": "First 10 points: the big candle and the four best versions, 2 lots",
    "M": "9:15-9:30 range breakout, stop and target swapped",
    "J": "YouTube videos: 12 option-buying strategies",
}

_last: dict = {"at": None, "notes": []}
_decided: set[str] = set()                 # "<book>|<source id>" taken or refused this process; the database is the record
_FACTS: dict[tuple[str, str], dict] = {}   # (day, underlying) -> facts
_FACTS_TRY: dict[tuple[str, str], float] = {}
_N5: dict = {"at": None, "series": None, "tried": None}   # the 5-minute NIFTY series (fetched again once a bar)
_NATIVE: dict = {"last_bar": None, "day": None, "busy": None}   # PNT-01 V14: the last bar read, the side it is busy on
_START: dict = {"t": None}                 # the epoch second the desk first ran: its books start then (never earlier)
_N1: dict = {"day": None, "bars": {}, "tried": None}      # today's closed 1-minute NIFTY candles (tables I, K and M)
_AXF: dict = {"day": None, "closes": None, "closes_on": [], "closes_try": None, "vix": {}, "vix_try": {}, "started": None,
              "known": None, "pc": None}
_YT: dict = {"day": None}                 # the video strategies' day: their View and what it is made from (yt_step)


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────


def _iso(x) -> str | None:
    return LE._iso(x)


def _minute(t) -> int:
    """IST minute of the day of an epoch second or a datetime."""
    if isinstance(t, (int, float)):
        t = datetime.fromtimestamp(float(t), timezone.utc)
    t = LE._aware(t).astimezone(LE.IST)
    return t.hour * 60 + t.minute


def _hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _epoch(x) -> int:
    x = LE._aware(x)
    return int(x.timestamp()) if isinstance(x, datetime) else int(x or 0)


def _day(x) -> str:
    x = LE._aware(x)
    return x.astimezone(LE.IST).date().isoformat() if isinstance(x, datetime) else ""


def fill_price(side: str, q: dict | None) -> float | None:
    """A buy at the best offer, a sale at the best bid, the last price when that side is empty; None without a price."""
    q = q or {}
    want = q.get("ask") if side == "BUY" else q.get("bid")
    px = float(want or 0.0) or float(q.get("ltp") or 0.0)
    return round(px, 2) if px > 0 else None


def _ltp(q: dict | None) -> float | None:
    v = float((q or {}).get("ltp") or 0.0)
    return v if v > 0 else None


def unrealised(p: dict, q: dict | None) -> float | None:
    px = fill_price("SELL", q)
    return None if px is None else round((_blend(p, px) - float(p["entry_price"])) * int(p["qty"]), 2)


def _blend(p: dict, px: float) -> float:
    """The average sale price when a part of the position was sold before the rest at `px` (table L's first lot)."""
    part = p.get("part")
    if not part:
        return _with_half(p, px)
    k, qty = int(part["qty"]), int(p["qty"])
    return (float(part["price"]) * k + float(px) * (qty - k)) / qty


def _with_half(p: dict, px: float) -> float:
    """Video 04 books half at 1:1: one lot cannot be split, so its exit is the average of the two halves' prices."""
    return round((float(p["part_price"]) + float(px)) / 2, 2) if p.get("part_price") else float(px)


def _intraday(book: Book, sp: dict, style: str | None) -> bool:
    """A position this book must never hold overnight: its own exits end the day."""
    if book.family == "native":
        return not book.spec.get("overnight")        # video 109 is bought to be sold the next morning
    if book.family == "vrun":
        return any(k in sp for k in ("hold", "maxhold", "texit"))
    if book.family == "scalp":
        return style == "intraday"
    return False


# ── the day's facts (the filters' inputs) ─────────────────────────────────────────────────────────────────────────


def _last15(bars: list) -> tuple[float, float]:
    """The high and low of a session's last 15-minute candle (15:15; 15:00 when the closing auction froze the index)."""
    x: list = []
    for a in (915, 900):
        x = [b for b in bars if a <= b[0].hour * 60 + b[0].minute < a + 15]
        if len(x) >= 10 and max(b[1] for b in x) > min(b[2] for b in x):
            break
    x = x or bars[-15:]
    return max(b[1] for b in x), min(b[2] for b in x)


async def _prev_session(under: str, today: str) -> dict | None:
    """Yesterday's close and its 09:15-15:14 range from Angel's 1-minute candles (as the backtests measured it)."""
    from app.services import market_calendar
    prev = market_calendar.previous_trading_day(date.fromisoformat(today)).isoformat()
    rows = await angel_client.candles("NSE", INDEX_TOKEN[under], "1", f"{prev} 09:15", f"{prev} 15:30")
    bars = []
    for r in rows or []:
        try:
            ts = datetime.fromisoformat(str(r[0]))
            bars.append((ts.astimezone(LE.IST), float(r[2]), float(r[3]), float(r[4])))
        except (TypeError, ValueError, IndexError):
            continue
    bars = [b for b in bars if b[0].date().isoformat() == prev]
    if len(bars) < 300:
        return None
    m = lambda b: b[0].hour * 60 + b[0].minute  # noqa: E731
    closes = [b for b in bars if m(b) <= 929]
    session = [b for b in bars if m(b) < 915]                    # 09:15-15:14: the closing auction's prints left out
    pc = closes[-1][3]
    hi, lo = max(b[1] for b in session), min(b[2] for b in session)
    return {"prev_day": prev, "pc": pc, "rng": (hi - lo) / pc, "prev_high": max(b[1] for b in bars),
            "prev_low": min(b[2] for b in bars), "last15": _last15(bars)}


async def day_facts(under: str, today: str, quotes: dict) -> dict | None:
    """{open, pc, gap, rng, exp0, exp1} of the underlying today; None until yesterday's candles and today's open are in."""
    key = (today, under)
    f = _FACTS.get(key)
    if f is None:
        last = _FACTS_TRY.get(key)
        if last is not None and LE._mono() - last < 120:
            return None
        _FACTS_TRY[key] = LE._mono()
        try:
            prev = await _prev_session(under, today)
        except Exception as exc:  # noqa: BLE001 - the filters that need these wait; the rest trade
            logger.warning("[best_bt] %s yesterday's candles unavailable: %s", under, str(exc)[:160])
            prev = None
        if prev is None:
            return None
        from app.services import market_calendar
        exps = await LE._expiries(under)
        nxt = market_calendar.next_trading_day(date.fromisoformat(today)).isoformat()
        f = dict(prev, exp0=today in exps, exp1=nxt in exps, next_day=nxt, open=None, gap=None)
        _FACTS[key] = f
    if f.get("open") is None:
        q = quotes.get(INDEX_TOKEN[under]) or {}
        op = float(q.get("open") or 0.0)
        if op > 0:
            f["open"] = op
            f["gap"] = abs(op - f["pc"]) / f["pc"]
            try:
                await meta_coll.update_one({"_id": f"facts|{today}|{under}"}, {"$set": {
                    "day": today, "under": under, **{k: f[k] for k in ("prev_day", "pc", "rng", "open", "gap", "exp0", "exp1")},
                    "at": LE._now()}}, upsert=True)
            except Exception:  # noqa: BLE001 - the record is for the page; the facts are in memory
                logger.exception("[best_bt] could not save the day's facts")
    return f if f.get("open") is not None else None


def _vix(quotes: dict) -> float | None:
    return _ltp(quotes.get(VIX_TOKEN))


# ── the sources (read only) ───────────────────────────────────────────────────────────────────────────────────────


def _prem_view(t: dict) -> dict | None:
    mkt, acct = t.get("mkt"), t.get("acct")
    side = int(t.get("side") or 0)
    view = {"id": str(t["_id"]), "src": "premium", "key": f"{acct}|{mkt}", "side": side, "entry_t": int(t.get("entry_t") or 0),
            "entry": float(t.get("entry") or 0.0), "stop": float(t.get("stop") or 0.0), "unit": float(t.get("unit") or 0.0),
            "sym": t.get("sym"), "setup": t.get("setup"), "date": t.get("date")}
    if mkt == "NIFTY_OPT":
        parsed = LE.parse_paper_symbol(t.get("sym"))
        if parsed is None:
            return None
        view.update(kind="contract", under=parsed[0], contract=parsed, view=(1 if parsed[3] == "CE" else -1) * (side or 1),
                    spot=None)
    else:
        view.update(kind="index", under="BANKNIFTY" if mkt == "BANKNIFTY" else "NIFTY", contract=None, view=side,
                    spot=view["entry"])
    return view


def _scalp_view(p: dict) -> dict | None:
    opt = str(p.get("option_type") or "")
    try:
        exp = str(p.get("expiry") or "")[:10]
        date.fromisoformat(exp)
        k = float(p.get("strike"))
    except (TypeError, ValueError):
        return None
    if opt not in ("CE", "PE") or k <= 0 or not p.get("position_id"):
        return None
    return {"id": "ns:" + str(p["position_id"]), "src": "scalp", "key": p.get("strategy_id"), "kind": "contract",
            "under": "NIFTY", "side": 1, "view": 1 if opt == "CE" else -1, "entry_t": _epoch(p.get("opened_at")),
            "contract": ("NIFTY", exp, k, opt), "spot": float(p.get("entry_spot") or 0.0) or None,
            "entry": float(p.get("entry_premium") or 0.0), "sym": LE.scalp_symbol(p), "tf": p.get("timeframe"),
            "style": p.get("style"), "setup": p.get("strategy_name"), "date": p.get("opened_on")}


def _factory_view(p: dict) -> dict | None:
    legs = p.get("legs") or []
    if len(legs) != 1 or str(legs[0].get("side") or "BUY") != "BUY" or p.get("kind") != "option_buy":
        return None
    leg = legs[0]
    opt = str(leg.get("option_type") or "")
    try:
        exp = str(leg.get("expiry") or "")[:10]
        date.fromisoformat(exp)
        k = float(leg.get("strike"))
    except (TypeError, ValueError):
        return None
    if opt not in ("CE", "PE") or k <= 0 or not p.get("position_id"):
        return None
    return {"id": "sf:" + str(p["position_id"]), "src": "factory", "key": f"{p.get('strategy_id')}@{p.get('timeframe')}",
            "kind": "contract", "under": "NIFTY", "side": 1, "view": 1 if opt == "CE" else -1,
            "entry_t": _epoch(p.get("opened_at")), "contract": ("NIFTY", exp, k, opt),
            "spot": float(p.get("under_entry") or 0.0) or None, "entry": float(leg.get("entry") or 0.0),
            "sym": leg.get("tradingsymbol"), "setup": p.get("strategy_name"), "date": p.get("opened_on")}


async def _premium_entries(today: str, since_t: int) -> list[dict]:
    pdb = LE._paper_db()
    if pdb is None:
        raise RuntimeError("the Premium paper desk's database is not configured (FACTORY_MONGO_URL)")
    out = []
    accts = sorted({k.split("|", 1)[0] for k in PREMIUM_KEYS})
    q = {"acct": {"$in": accts}, "date": today, "qty": {"$gt": 0}, "entry_t": {"$gte": since_t}}
    if not DESK_PRICES:
        q["open"] = True
    async for t in pdb.premium_trades.find(q):
        if f"{t.get('acct')}|{t.get('mkt')}" not in BOOKS_BY_SRC or (t.get("variant") or "V0") != "V0":
            continue
        v = _prem_view(t)
        if v is not None:
            out.append({**v, "over": not t.get("open")})
    index = {f"{v['id']}{DESK.IXO}": v for v in out if v["kind"] == "index"} if DESK_PRICES else {}
    if index:                                # the option the desk itself holds for that index trade
        async for x in pdb.premium_trades.find({"_id": {"$in": list(index)}}, {"sym": 1, "no_quote": 1}):
            index[str(x["_id"])]["desk_option"] = None if x.get("no_quote") else LE.parse_paper_symbol(x.get("sym"))
    return out


async def _scalp_entries(today: str, since_t: int) -> list[dict]:
    out = []
    async for p in scalp_coll.find({"strategy_id": {"$in": SCALP_SIDS}, "status": "OPEN", "opened_on": today}):
        if p.get("strategy_name") != NS_NAMES.get(p.get("strategy_id")):
            continue                        # the desk's id now names another rule: never copied
        v = _scalp_view(p)
        if v is not None and v["entry_t"] >= since_t:
            out.append(v)
    return out


async def _factory_entries(today: str, since_t: int) -> list[dict]:
    out = []
    sids = sorted({s for s, _ in FACTORY_KEYS})
    async for p in _factory_coll().find({"desk": FACTORY_DESK, "strategy_id": {"$in": sids}, "status": "OPEN",
                                         "opened_on": today}):
        if (p.get("strategy_id"), p.get("timeframe")) not in FACTORY_KEYS:
            continue
        v = _factory_view(p)
        if v is not None and v["entry_t"] >= since_t:
            out.append(v)
    return out


SOURCE_NAMES = {"premium": "the Premium paper desk", "scalp": "the NIFTY 50 Option Scalping desk",
                "factory": "the Strategy Factory's Index Option Buying tab"}


async def _source_entries(today: str, since_t: int) -> tuple[list[dict], list[str]]:
    """(the source trades opened today, still open, from since_t, of every source key this desk reads; the desks that
    could not be read). Each desk is read on its own: one unreadable desk does not stop the others' trades."""
    out: list[dict] = []
    errors: list[str] = []
    for name, fn in (("premium", _premium_entries), ("scalp", _scalp_entries), ("factory", _factory_entries)):
        try:
            out += await fn(today, since_t)
        except Exception as exc:  # noqa: BLE001 - that desk's new trades wait for the next pass
            logger.warning("[best_bt] %s unreadable for entries: %s", SOURCE_NAMES[name], str(exc)[:160])
            errors.append(f"{SOURCE_NAMES[name]}: {str(exc)[:100]}")
    out.sort(key=lambda v: (v["entry_t"], v["id"]))
    return out, errors


async def _source_status(ids: list[str]) -> tuple[dict[str, str], set[str]]:
    """(closed source trades with their reason, every id its desk still has). A desk that cannot be read counts its
    ids as still there: a trade is never taken as gone because its desk was unreadable."""
    closed: dict[str, str] = {}
    seen: set[str] = set()
    prem = [i for i in ids if not i.startswith(("ns:", "sf:", "native:"))]
    scal = [i for i in ids if i.startswith("ns:")]
    fac = [i for i in ids if i.startswith("sf:")]

    async def premium():
        pdb = LE._paper_db()
        if pdb is None:
            raise RuntimeError("the Premium paper desk's database is not configured")
        async for t in pdb.premium_trades.find({"_id": {"$in": prem}}, {"open": 1, "reason": 1}):
            seen.add(str(t["_id"]))
            if not t.get("open"):
                closed[str(t["_id"])] = t.get("reason") or "closed"

    async def scalp():
        async for p in scalp_coll.find({"strategy_id": {"$in": SCALP_SIDS}, "position_id": {"$in": [i[3:] for i in scal]}},
                                       {"position_id": 1, "status": 1, "exit_reason": 1}):
            i = "ns:" + str(p["position_id"])
            seen.add(i)
            if p.get("status") != "OPEN":
                closed[i] = p.get("exit_reason") or "closed"

    async def factory():
        async for p in _factory_coll().find({"desk": FACTORY_DESK, "position_id": {"$in": [i[3:] for i in fac]}},
                                            {"position_id": 1, "status": 1, "exit_reason": 1}):
            i = "sf:" + str(p["position_id"])
            seen.add(i)
            if p.get("status") != "OPEN":
                closed[i] = p.get("exit_reason") or "closed"

    for name, group, fn in (("premium", prem, premium), ("scalp", scal, scalp), ("factory", fac, factory)):
        if not group:
            continue
        try:
            await fn()
        except Exception as exc:  # noqa: BLE001 - unreadable: its trades count as still there this pass
            logger.warning("[best_bt] %s unreadable for exits: %s", SOURCE_NAMES[name], str(exc)[:160])
            seen.update(group)
    return closed, seen


# ── the gates (filters) ───────────────────────────────────────────────────────────────────────────────────────────

WAIT = "WAIT"


def vrun_gate(book: Book, v: dict, facts: dict | None, vix: float | None, spot: float | None) -> str | None:
    """The 727-version filters on one source trade (the backtest's _passes); None = it passes, WAIT = not yet known."""
    sp = book.spec
    m = _minute(v["entry_t"])
    if "start" in sp and m < sp["start"]:
        return f"no new trade before {_hm(sp['start'])}"
    if "last" in sp and m >= sp["last"]:
        return f"no new trade from {_hm(sp['last'])}"
    if "side" in sp and v["view"] != sp["side"]:
        return "bullish trades only" if sp["side"] == 1 else "bearish trades only"
    if any(k in sp for k in ("expday", "trend", "gap", "prng")) and facts is None:
        return WAIT
    if "expday" in sp:
        x = sp["expday"]
        if x in ("skip0", "skip01") and facts["exp0"]:
            return "no trades on an expiry day"
        if x in ("skip1", "skip01") and facts["exp1"]:
            return "no trades the day before an expiry"
    if "vix" in sp and vix is not None:
        how, lv = sp["vix"]
        if (how == "lt" and not vix < lv) or (how == "gt" and not vix > lv):
            return f"India VIX {vix:.2f} is not {'below' if how == 'lt' else 'above'} {lv:g}"
    if "trend" in sp:
        if not spot:
            return WAIT
        tr = sp["trend"]
        if tr in ("open", "both") and not v["view"] * (spot - facts["open"]) > 0:
            return f"against the day: index {spot:,.2f} vs today's open {facts['open']:,.2f}"
        if tr in ("pc", "both") and not v["view"] * (spot - facts["pc"]) > 0:
            return f"against the day: index {spot:,.2f} vs yesterday's close {facts['pc']:,.2f}"
    q = Q[v["under"]]
    if "gap" in sp:
        how, j = sp["gap"]
        if (how == "skip" and facts["gap"] > q["gap"][j]) or (how == "only" and not facts["gap"] > q["gap"][j]):
            return f"opening gap {100 * facts['gap']:.2f}% ({'over' if how == 'skip' else 'not over'} {100 * q['gap'][j]:.2f}%)"
    if "prng" in sp:
        how, j = sp["prng"]
        if (how == "narrow" and facts["rng"] < q["rng"][j]) or (how == "wide" and facts["rng"] > q["rng"][j]):
            return f"yesterday's range {100 * facts['rng']:.2f}% ({'under' if how == 'narrow' else 'over'} {100 * q['rng'][j]:.2f}%)"
    return None


def scalp_gate(book: Book, v: dict, facts: dict | None) -> str | None:
    """A scalping-desk version's entry filters on the desk's fire (nsver / opt3); None = it passes, WAIT = not yet known."""
    sp = book.spec
    c = _minute(v["entry_t"])
    if "last" in sp and c >= sp["last"]:
        return f"no new trade from {_hm(sp['last'])}"
    if any(k in sp for k in ("trend", "prng")) and facts is None:
        return WAIT
    spot = v.get("spot")
    if "trend" in sp:
        if not spot:
            return "the desk's entry has no index price"
        d = v["view"] * (spot - facts["open"])
        if sp["trend"] == "open" and not d > 0:
            return f"against the day: index {spot:,.2f} vs today's open {facts['open']:,.2f}"
        if sp["trend"] == "fade" and not d < 0:
            return f"with the day (this version takes only fades): index {spot:,.2f} vs today's open {facts['open']:,.2f}"
    if "prng" in sp:
        how, j = sp["prng"]
        q = Q["NIFTY"]["rng"][j]
        if (how == "wide" and facts["rng"] > q) or (how == "narrow" and facts["rng"] < q):
            return f"yesterday's range {100 * facts['rng']:.2f}% ({'over' if how == 'wide' else 'under'} {100 * q:.2f}%)"
    return None


# ── the contract each book buys ───────────────────────────────────────────────────────────────────────────────────


async def _expiry_after(under: str, e: str) -> str | None:
    later = [x for x in await LE._expiries(under) if x > e]
    return later[0] if later else None


async def ix_expiry(under: str, today: str) -> str | None:
    """An index signal's option expiry: the nearest listed one, the next one on an expiry day (Bank Nifty: monthly)."""
    ahead = [e for e in await LE._expiries(under) if e >= today]
    if ahead and ahead[0] == today:
        ahead = ahead[1:]
    return ahead[0] if ahead else None


async def contract_for(book: Book, v: dict, quotes: dict, today: str) -> tuple[tuple | None, str | None]:
    """((under, expiry, strike, CE/PE) this book buys for source trade v, why not). (None, None) = wait for a price."""
    under = v["under"]
    if v["kind"] == "contract":
        _u, exp, k, opt = v["contract"]
    elif v.get("desk_option"):
        _u, exp, k, opt = v["desk_option"]
    else:
        spot = LE._index_ltp(quotes, under)
        if not spot:
            return None, None
        exp = await ix_expiry(under, today)
        if not exp:
            return None, f"no {under} option expiry on file"
        k, opt = LE.atm_strike(spot, STEP[under]), "CE" if v["side"] > 0 else "PE"
    sp = book.spec
    sign = 1 if opt == "CE" else -1
    if book.family == "vrun":
        if "expiry" in sp and (sp["expiry"] == "next" or (sp["expiry"] == "next0" and exp == today)):
            nxt = await _expiry_after(under, exp)
            if not nxt:
                return None, f"no {under} expiry after {exp} on file"
            exp = nxt
        if "strike" in sp:
            k = k - sign * STEP[under] * int(sp["strike"])
    elif book.family == "scalp":
        if sp.get("expiry") == "next0" and exp == today:
            nxt = await _expiry_after(under, exp)
            if not nxt:
                return None, f"no {under} expiry after {exp} on file"
            exp = nxt
        if "strike" in sp:
            k = k - sign * 50 * int(sp["strike"])
    return (under, exp, float(k), opt), None


def _exit_mode(book: Book, changed: bool) -> str:
    sp = book.spec
    if book.family == "native":
        return TEN.MODE if book.strategy == TEN.KEY else "yt" if book.strategy == "YT" else "ax03" if book.strategy in WAVES else "native"
    if book.family == "vrun":
        if "hold" in sp:
            return "own"                  # the strategy's exit is ignored: hold to 15:14 with a premium stop
        if any(k in sp for k in VRUN_EXITS):
            return "both"                 # its own exits, or the source's exit if that comes first
        return "source"
    if book.family == "scalp":
        return "scalp" if (changed or "tgt" in sp or "stp" in sp) else "source"
    return "source"


# ── the paper accounts ────────────────────────────────────────────────────────────────────────────────────────────


async def account_cash(book: str) -> float:
    """Rs 50,000 + the account's closed P&L - the premium of its open trades."""
    cash = START_CASH
    async for p in positions_coll.find({"book": book}, {"status": 1, "entry_price": 1, "qty": 1, "realized_pnl": 1}):
        if p.get("status") == "CLOSED":
            cash += float(p.get("realized_pnl") or 0.0)
        elif p.get("status") != DESK.REMOVED:
            cash -= float(p.get("entry_price") or 0.0) * int(p.get("qty") or 0)
    return round(cash, 2)


async def _decide(book: Book, v: dict, decision: str, **extra) -> None:
    key = f"{book.id}|{v['id']}"
    _decided.add(key)
    try:
        await state_coll.insert_one({
            "_id": f"bb|{key}", "at": LE._now(), "day": LE._today(), "book": book.id, "name": book.name,
            "group": book.group, "decision": decision, "src": v.get("src"), "src_key": v.get("key"), "src_id": v["id"],
            "src_sym": v.get("sym"), "src_side": v.get("side"), "src_entry_t": v.get("entry_t"), **extra})
    except DuplicateKeyError:
        pass


async def _seen_before(book: Book, src_id: str) -> bool:
    key = f"{book.id}|{src_id}"
    if key in _decided:
        return True
    if (await state_coll.find_one({"_id": f"bb|{key}"}, {"_id": 1})
            or await positions_coll.find_one({"_id": f"bb|{key}"}, {"_id": 1})):
        _decided.add(key)
        return True
    return False


async def _open_positions() -> list[dict]:
    return [p async for p in positions_coll.find({"status": "OPEN"})]


async def _close(p: dict, px: float, reason: str, q: dict | None = None, estimated: bool = False) -> dict:
    now = LE._now()
    if p.get("part_price"):                                  # video 04's two halves: the exit is their average
        px = _with_half({"part_price": p["part_price"]}, px)
    fin = LE._charges("BUY", float(p["entry_price"]), float(px) if p.get("part_price") else _blend(p, px), int(p["qty"]))
    if p.get("part"):                                        # a second sale order: Angel's Rs 20 and its GST
        fin.update(fees=round(fin["fees"] + PART_ORDER_FEE, 2), realized_pnl=round(fin["realized_pnl"] - PART_ORDER_FEE, 2))
    await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {
        "status": "CLOSED", "exit_price": round(float(px), 2), "exit_reason": reason, "exit_estimated": bool(estimated),
        "exit_quote": {k: (q or {}).get(k) for k in ("ltp", "bid", "ask")} if q else None,
        "closed_at": now, "closed_on": LE._ist().date().isoformat(), "updated_at": now, "unrealized_pnl": 0.0,
        "gross_pnl": fin["gross_pnl"], "fees": fin["fees"], "realized_pnl": fin["realized_pnl"]}})
    logger.info("[best_bt] %s closed %s at %.2f (%s): net %.2f", p["book"], p["contract"]["tradingsymbol"], float(px),
                reason, fin["realized_pnl"])
    return fin


async def _open(book: Book, v: dict, c: dict, q: dict, today: str, changed: bool, extra: dict | None = None,
                doc_id: str | None = None) -> dict | None:
    px = fill_price("BUY", q)
    if px is None:
        return None
    lots = int(book.spec.get("lots", LOTS))
    qty = int(c["lot_size"]) * lots
    now = LE._now()
    style = None
    if book.source == "scalp":
        style = NS_TF.get(v.get("tf") or "", ("swing",))[0]
    ltp = _ltp(q) or px
    doc = {
        "_id": doc_id or f"bb|{book.id}|{v['id']}", "book": book.id, "name": book.name, "group": book.group,
        "family": book.family, "spec": {k: (list(x) if isinstance(x, tuple) else x) for k, x in book.spec.items()},
        "src": v["src"], "src_key": v["key"], "src_id": v["id"], "src_sym": v.get("sym"), "src_side": v.get("side"),
        "src_entry": v.get("entry"), "src_entry_t": v.get("entry_t"), "src_setup": v.get("setup"), "src_closed": False,
        "view": v["view"], "underlying": c["underlying"], "basis": "index" if v["kind"] == "index" else "option",
        "contract": c, "contract_changed": bool(changed), "exit_mode": _exit_mode(book, changed),
        "intraday": _intraday(book, book.spec, style), "style": style, "leg": "BUY", "lots": lots, "qty": qty,
        "entry_price": px, "entry_ltp": ltp, "entry_quote": {k: q.get(k) for k in ("ltp", "bid", "ask")},
        "premium": round(px * qty, 2), "ltp": ltp, "best": px, "unrealized_pnl": 0.0, "status": "OPEN",
        "opened_at": now, "opened_on": today, "updated_at": now, "closed_at": None, "closed_on": None,
        "exit_price": None, "exit_reason": None, "gross_pnl": None, "fees": None, "realized_pnl": None, **(extra or {}),
    }
    if doc["exit_mode"] == "scalp":
        tf = NS_TF.get(v.get("tf") or "", ("swing", 60.0, 32.0))
        tgt = book.spec.get("tgt", tf[1])
        stp = book.spec.get("stp", tf[2])
        doc.update(tgt=None if tgt is None else round(ltp * (1 + tgt / 100), 2),
                   stp=None if stp is None else round(ltp * (1 - stp / 100), 2), last_slot=_slot(LE._ist()))
    try:
        await positions_coll.insert_one(doc)
    except DuplicateKeyError:
        return None
    logger.info("[best_bt] %s bought %d %s at %.2f", book.id, qty, c["tradingsymbol"], px)
    return doc


# ── exits ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def _slot(now_ist: datetime) -> int | None:
    """The scalping desk's 10-minute cycle (09:20, 09:30 ... 15:20) the time is in; None before 09:20."""
    m = now_ist.hour * 60 + now_ist.minute
    return None if m < 560 else (m - 560) // 10


def own_exit(p: dict, q: dict | None, quotes: dict, now_ist: datetime) -> tuple[str | None, dict]:
    """A version's own exits this pass: (reason, fields to save). vrun on every pass; the scalping desk's on its cycle."""
    save: dict = {}
    mode, sp = p.get("exit_mode"), p.get("spec") or {}
    hhmm = now_ist.strftime("%H:%M")
    ltp = _ltp(q)
    if mode in ("own", "both"):
        pin = float(p["entry_price"])
        if ltp:
            if "hold" in sp and ltp <= pin * (1 - float(sp["hold"])):
                return "premium_stop", save
            if "pstop" in sp and ltp <= pin * (1 - float(sp["pstop"])):
                return "premium_stop", save
            if "trail" in sp:
                best = max(float(p.get("best") or pin), pin)
                if ltp <= best * (1 - float(sp["trail"])):
                    return "trailing_stop", save
                if ltp > best:
                    save["best"] = ltp
        m = now_ist.hour * 60 + now_ist.minute
        t0 = _minute(p["src_entry_t"]) if p.get("src_entry_t") else _minute(p["opened_at"])
        if "texit" in sp and t0 < int(sp["texit"]) <= m:
            return "time_exit", save
        if "maxhold" in sp and p.get("src_entry_t") and LE._now().timestamp() >= int(p["src_entry_t"]) + 60 * int(sp["maxhold"]):
            return "max_hold", save
        if "hold" in sp and hhmm >= HOLD_END:
            return "hold_end", save
        if "itrail" in sp and p.get("itrail"):
            x = LE._index_ltp(quotes, p["underlying"])
            it = dict(p["itrail"])
            if x:
                side = int(p["view"])
                lvl = it.get("level")
                if lvl is not None and side * (x - lvl) <= 0:
                    return "index_trail", save
                best = it.get("best") or x
                best = max(best, x) if side > 0 else min(best, x)
                it.update(best=best, level=best - side * float(sp["itrail"]) * float(it["risk"]))
                save["itrail"] = it
        return None, save
    if mode == "scalp":
        s = _slot(now_ist)
        if s is None or s <= (p.get("last_slot") if p.get("last_slot") is not None else -1):
            return None, save
        save["last_slot"] = s
        if not ltp:
            return None, save
        c_min = 560 + 10 * s
        eod = c_min >= SCALP_SQUARE_MIN
        today = now_ist.date()
        held = (today - date.fromisoformat(p["opened_on"])).days
        if p.get("tgt") is not None and ltp >= float(p["tgt"]):
            return "target", save
        if p.get("stp") is not None and ltp <= float(p["stp"]):
            return "stoploss", save
        if p["contract"]["expiry"] <= today.isoformat() and eod:
            return "expiry", save
        if p.get("style") == "intraday" and (eod or held >= 1):
            return "eod", save
        if p.get("style") != "intraday" and held >= SWING_DAYS:
            return "max_hold", save
        return None, save
    if mode == "ax03":                     # NIFTY's stop / target and the option's own: ax_step, on each closed minute
        return p.get("exit_due") or AX.clock_exit(p.get("ax") or {"em": 0}, now_ist.hour * 60 + now_ist.minute), save
    if mode == "yt":                       # the rules decide on each closed minute (yt_step); the clock is the safety net
        y, m = p.get("yt") or {}, now_ist.hour * 60 + now_ist.minute - 555
        if p.get("exit_due"):
            return str(p["exit_due"]), save
        if (p.get("opened_on") or "") < now_ist.date().isoformat():
            return ("next_morning" if m >= 12 else None), save
        return ("time_exit" if m >= int(y.get("end", YT.END + 2)) else None), save
    if mode == "native":
        if p.get("flip_pending"):
            return "supertrend_flip", save
        if ltp and ltp <= float(p["entry_price"]) * 0.5:
            return "premium_stop", save
        if hhmm >= NATIVE_END:
            return "session_end", save
    return None, save


def exit_reason(p: dict, quotes: dict, closed: dict, seen: set | None, now_ist: datetime) -> tuple[str | None, dict]:
    """(why this position closes now - or 'roll' - , fields to save)."""
    save: dict = {}
    today = now_ist.date().isoformat()
    hhmm = now_ist.strftime("%H:%M")
    sid = p.get("src_id")
    src_closed = bool(p.get("src_closed"))
    if sid in closed and not src_closed:
        src_closed = True
        save.update(src_closed=True, src_reason=closed[sid], src_closed_at=LE._now())
    elif seen is not None and sid and not sid.startswith("native:") and not src_closed:
        if sid not in seen:
            since = LE._aware(p.get("src_missing_since"))
            if since is None:
                save["src_missing_since"] = LE._now()
            elif (LE._now() - since).total_seconds() >= MISSING_GRACE_S:
                src_closed = True
                save.update(src_closed=True, src_reason="gone", src_closed_at=LE._now())
        elif p.get("src_missing_since"):
            save["src_missing_since"] = None
    exp = p["contract"]["expiry"]
    mode = p.get("exit_mode")
    if exp < today:
        return "expired", save
    if p.get("intraday") and (p.get("opened_on") or today) < today:
        return "missed_exit", save
    q = quotes.get(p["contract"]["token"])
    reason, more = own_exit(p, q, quotes, now_ist)
    save.update(more)
    if reason:
        return reason, save
    if mode in ("source", "both") and src_closed:
        return f"source_{closed.get(sid) or p.get('src_reason') or save.get('src_reason') or 'closed'}", save
    if exp == today:
        if mode == "source" and p.get("basis") == "index" and not src_closed and hhmm >= ROLL_AT:
            return "roll", save
        if hhmm >= EXPIRY_OUT and mode != "yt":      # video 19 buys today's expiry at 3 pm and has its own clock
            return "expiry", save
    return None, save


async def _roll(p: dict, quotes: dict, today: str) -> str:
    """An index position whose source trade goes on past today's expiry: sold, and the next expiry's ATM bought."""
    under = p["underlying"]
    spot = LE._index_ltp(quotes, under)
    q_old = quotes.get(p["contract"]["token"]) or {}
    px_old = fill_price("SELL", q_old)
    nxt = await _expiry_after(under, p["contract"]["expiry"])
    if not spot or px_old is None or not nxt:
        return "waiting to roll: no price or no next expiry yet"
    c, why = await LE.find_contract(under, nxt, LE.atm_strike(spot, STEP[under]), p["contract"]["option_type"])
    if why:
        return f"cannot roll: {why}"
    q_new = (await _quote_tokens([c["token"]])).get(c["token"]) or {}
    if fill_price("BUY", q_new) is None:
        return f"waiting to roll: no price for {c['tradingsymbol']}"
    await _close(p, px_old, "roll", q_old)
    n = int(p.get("rolls") or 0) + 1
    book = BOOKS_BY_ID[p["book"]]
    v = {"id": p["src_id"], "src": p["src"], "key": p["src_key"], "sym": p.get("src_sym"), "side": p.get("src_side"),
         "entry": p.get("src_entry"), "entry_t": p.get("src_entry_t"), "setup": p.get("src_setup"), "view": p["view"],
         "kind": "index", "tf": None}
    base = p.get("roll_base") or p["_id"]
    await _open(book, v, c, q_new, today, p.get("contract_changed", False),
                extra={"rolls": n, "rolled_from": p["_id"], "roll_base": base}, doc_id=f"{base}|r{n}")
    return f"{p['book']}: rolled {p['contract']['tradingsymbol']} to {c['tradingsymbol']}"


# ── quotes ────────────────────────────────────────────────────────────────────────────────────────────────────────


async def _quote_tokens(nfo=(), nse=()) -> dict:
    req: dict[str, list[str]] = {}
    a = sorted({str(t) for t in nfo if t})
    b = sorted({str(t) for t in nse if t})
    if a:
        req["NFO"] = a
    if b:
        req["NSE"] = b
    if not req:
        return {}
    return await angel_client.full_quote(req) or {}


# ── one pass ──────────────────────────────────────────────────────────────────────────────────────────────────────


async def _manage(opn: list[dict], quotes: dict, now_ist: datetime, today: str) -> tuple[int, list[str]]:
    if not opn:
        return 0, []
    ids = sorted({p["src_id"] for p in opn if p.get("src_id") and not str(p["src_id"]).startswith("native:")})
    try:
        closed, seen = await _source_status(ids) if ids else ({}, set())
    except Exception as exc:  # noqa: BLE001 - without the source desks, a missing trade is never taken as gone
        logger.warning("[best_bt] source desks unreadable for exits: %s", str(exc)[:160])
        closed, seen = {}, None
    n, notes = 0, []
    for p in opn:
        if DESK_PRICES and p.get("follows") and p["contract"]["expiry"] >= today:
            continue                                         # the desk's own trade: best_bt_desk.sync ends it when the desk does
        reason, save = exit_reason(p, quotes, closed, seen, now_ist)
        if save:
            await positions_coll.update_one({"_id": p["_id"]}, {"$set": save})
            p.update(save)
        if not reason:
            continue
        if reason == "roll":
            notes.append(await _roll(p, quotes, today))
            continue
        q = quotes.get(p["contract"]["token"]) or {}
        px = fill_price("SELL", q)
        if reason in ("expired", "missed_exit"):
            await _close(p, float(px or p.get("ltp") or p["entry_price"]), reason, q if px else None, estimated=True)
        elif px is None:
            if now_ist.strftime("%H:%M") < NO_QUOTE_CLOSE:
                continue
            await _close(p, float(p.get("ltp") or p["entry_price"]), reason, estimated=True)
        else:
            await _close(p, px, reason, q)
        n += 1
    return n, notes


async def _mark(opn: list[dict], quotes: dict) -> None:
    now = LE._now()
    for p in opn:
        q = quotes.get(p["contract"]["token"]) or {}
        u = unrealised(p, q)
        if u is None:
            continue
        await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {
            "ltp": float(q.get("ltp") or p.get("ltp") or 0.0), "unrealized_pnl": u,
            "index_ltp": LE._index_ltp(quotes, p["underlying"]), "updated_at": now}})


async def _book_state(book: Book, today: str, opn: list[dict]) -> dict:
    """What the gates need of a book: its open positions, today's entries and today's losing closes."""
    mine = [p for p in opn if p.get("book") == book.id and p.get("status") == "OPEN"]
    n_today, losses = 0, 0
    async for p in positions_coll.find({"book": book.id, "opened_on": today}, {"status": 1, "realized_pnl": 1, "rolled_from": 1}):
        if p.get("rolled_from") or p.get("status") == DESK.REMOVED:
            continue
        n_today += 1
        if p.get("status") == "CLOSED" and float(p.get("realized_pnl") or 0.0) < 0:
            losses += 1
    return {"open": mine, "n_today": n_today, "losses": losses}


async def _enter(views: list[dict], quotes: dict, opn: list[dict], now_ist: datetime, today: str) -> list[str]:
    notes: list[str] = []
    vix = _vix(quotes)
    facts = {u: await day_facts(u, today, quotes) for u in sorted({v["under"] for v in views})}
    want: list[tuple] = []
    for v in views:
        for book in BOOKS_BY_SRC.get(v["key"], []):
            if book.family == "native" or await _seen_before(book, v["id"]):
                continue
            label = f"{book.name} ({v.get('sym') or v['key']})"
            age = LE._now().timestamp() - v["entry_t"]
            if age > COPY_WINDOW_S:
                await _decide(book, v, f"the source trade is more than {COPY_WINDOW_S / 60:.0f} minutes old")
                continue
            if v.get("over") and not DESK.same_option(book) and _exit_mode(book, True) != "own":
                await _decide(book, v, "skipped: the desk was out again before this module saw the trade")
                continue
            if v["kind"] == "contract" and v["side"] <= 0:
                await _decide(book, v, "it opens by SELLING an option; this desk only buys options")
                continue
            f = facts.get(v["under"])
            st = await _book_state(book, today, opn)
            why = None
            if book.family == "vrun":
                spot = v["spot"] if v["kind"] == "index" else LE._index_ltp(quotes, v["under"])
                why = vrun_gate(book, v, f, vix, spot)
                if why is None and "hold" in book.spec and any(p.get("src_closed") for p in st["open"]):
                    why = "still holding a trade past its source's exit (the version takes no new trade until it is out)"
                if why is None and "daycap" in book.spec:
                    how, k = book.spec["daycap"]
                    if how == "n" and st["n_today"] >= int(k):
                        why = f"already {st['n_today']} trade{'s' if st['n_today'] > 1 else ''} today (at most {k})"
                    if how == "loss" and st["losses"] >= int(k):
                        why = f"{st['losses']} losing trade{'s' if st['losses'] > 1 else ''} today (stops after {k})"
            elif book.family == "scalp":
                why = scalp_gate(book, v, f)
                if why is None and st["open"]:
                    why = "the version is still in its last trade"
            elif book.source in ("scalp", "factory") and st["open"]:
                why = "still in its last trade"
            if why == WAIT:
                notes.append(f"Waiting: {label}: today's facts (open, yesterday's close and range) are not in yet.")
                continue
            if why:
                await _decide(book, v, f"skipped: {why}")
                notes.append(f"Skipped: {label}: {why}.")
                continue
            key, why = await contract_for(book, v, quotes, today)
            if why:
                await _decide(book, v, why)
                notes.append(f"Skipped: {label}: {why}.")
                continue
            if key is None:
                notes.append(f"Waiting: {label}: no live index price yet.")
                continue
            c, why = await LE.find_contract(*key)
            if why:
                await _decide(book, v, why)
                notes.append(f"Skipped: {label}: {why}.")
                continue
            want.append((book, v, c, label))
    need = [c["token"] for _, _, c, _ in want if c["token"] not in quotes]
    if need:
        quotes.update(await _quote_tokens(need))
    for book, v, c, label in want:
        q = quotes.get(c["token"]) or {}
        px = fill_price("BUY", q)
        if px is None:
            notes.append(f"Waiting: {label}: no live price for {c['tradingsymbol']}.")
            continue
        qty = int(c["lot_size"]) * LOTS
        cash = await account_cash(book.id)
        if px * qty > cash:
            why = f"needs Rs {px * qty:,.0f} of premium; the paper account has Rs {cash:,.0f}"
            await _decide(book, v, why)
            notes.append(f"Skipped: {label}: {why}.")
            continue
        changed = v["kind"] == "contract" and tuple(v["contract"][1:]) != (c["expiry"], float(c["strike"]), c["option_type"])
        extra: dict = {"index_at_entry": LE._index_ltp(quotes, c["underlying"])}
        if "itrail" in book.spec:
            extra["itrail"] = await _itrail_start(v, quotes)
        doc = await _open(book, v, c, q, today, changed, extra)
        if doc is None:
            await _decide(book, v, "taken")
            continue
        opn.append(doc)
        await _decide(book, v, "taken", tradingsymbol=c["tradingsymbol"], price=doc["entry_price"])
        at = "" if DESK_PRICES and v["src"] == "premium" and not changed else f" at {doc['entry_price']:g}"      # the desk's: see sync
        notes.append(f"Paper buy {qty} {c['tradingsymbol']}{at} ({label}).")
    return notes


async def tick() -> dict:
    """One pass: positions marked and exited (rolls included), new source trades taken, the native book's bar."""
    now_ist = LE._ist()
    today = now_ist.date().isoformat()
    hhmm = now_ist.strftime("%H:%M")
    opn = await _open_positions()
    notes: list[str] = []
    views: list[dict] = []
    if SESSION[0] <= hhmm < ENTRY_CUTOFF:
        since = max(int((LE._now() - timedelta(seconds=COPY_WINDOW_S + 4 * TICK_S)).timestamp()), await _started_t())
        views, errors = await _source_entries(today, since)
        notes += [f"Could not read {e}; its new trades wait for the next pass." for e in errors]
    nfo = {p["contract"]["token"] for p in opn}
    unders = {"NIFTY"} | {p["underlying"] for p in opn} | {v["under"] for v in views}
    quotes: dict = {}
    try:
        quotes = dict(await _quote_tokens(nfo, [INDEX_TOKEN[u] for u in unders] + [VIX_TOKEN]))
    except Exception as exc:  # noqa: BLE001 - exits that need no price still run; entries wait
        logger.warning("[best_bt] quotes unavailable: %s", str(exc)[:160])
    await _mark(opn, quotes)
    closed_n, more = await _manage(opn, quotes, now_ist, today)
    notes += [m for m in more if m]
    try:                                   # first: the steps below may wait for Angel's candles, these books' minutes are in memory
        notes += await ax_step(now_ist, today, quotes)
    except Exception as exc:  # noqa: BLE001 - the books of tables I, K and M try again next pass
        logger.warning("[best_bt] the step of tables I, K and M failed: %s", str(exc)[:160])
    opn = [p for p in await _open_positions()]
    held = len(opn)
    if views and quotes:
        try:
            notes += await _enter(views, quotes, opn, now_ist, today)
        except Exception as exc:  # noqa: BLE001 - the entries not taken yet are tried again next pass
            logger.warning("[best_bt] entries stopped this pass: %s", str(exc)[:160])
            notes.append(f"Entries stopped this pass: {str(exc)[:120]}; tried again next pass.")
    if DESK_PRICES:
        try:
            notes += await DESK.sync(sys.modules[__name__], now_ist, quotes, opn=opn, force=closed_n > 0 or bool(more) or len(opn) > held)
        except Exception as exc:  # noqa: BLE001 - the live prices taken above stand until the next pass
            logger.warning("[best_bt] the desk's prices could not be taken this pass: %s", str(exc)[:160])
    try:
        notes += await native_step(now_ist, today, quotes)
    except Exception as exc:  # noqa: BLE001 - the native book waits for the next bar
        logger.warning("[best_bt] PNT-01 V14 step failed: %s", str(exc)[:160])
    try:
        await ax_early(now_ist, today, quotes)
    except Exception as exc:  # noqa: BLE001 - asked again on a later pass
        logger.warning("[best_bt] the early facts of tables I and K failed: %s", str(exc)[:160])
    try:                                   # last: it may wait for Angel's candles, and no other book waits behind it
        notes += await yt_step(now_ist, today, quotes)
    except Exception as exc:  # noqa: BLE001 - the video strategies try again next pass
        logger.warning("[best_bt] video step failed: %s", str(exc)[:160] or type(exc).__name__)
    _last.update(at=LE._now(), notes=notes[-15:])
    return {"closed": closed_n, "notes": notes}


async def _started_t() -> int:
    """When the desk first ran (kept in best_bt_meta): no source trade opened before it is copied - the books start at
    deploy. After a restart the copy window alone applies."""
    if _START["t"] is None:
        got = await meta_coll.find_one({"_id": "desk"})
        if not (got and got.get("started_at")):
            try:
                await meta_coll.insert_one({"_id": "desk", "started_at": LE._now(), "start_cash": START_CASH,
                                            "books": len(BOOKS)})
            except DuplicateKeyError:
                pass
            got = await meta_coll.find_one({"_id": "desk"})
        _START["t"] = _epoch(got["started_at"])
    return _START["t"]


async def loop() -> None:
    """Every TICK_S seconds in the session of a trading day. Started by its own hook in main.py."""
    from app.services import market_calendar
    await asyncio.sleep(START_DELAY_S)
    logger.info("[best_bt] loop started: %d paper accounts of Rs %.0f, ticks every %.0f s", len(BOOKS), START_CASH, TICK_S)
    ten = asyncio.create_task(TEN.loop(sys.modules[__name__]))      # table L's own pace; the name keeps the task alive  # noqa: F841
    wide = -1e9
    while True:
        try:
            now = LE._ist()
            if market_calendar.is_trading_day(now) and SESSION[0] <= now.strftime("%H:%M") <= SESSION[1]:
                await tick()
        except Exception:  # noqa: BLE001 - the loop survives any one bad pass
            logger.exception("[best_bt] pass failed")
        if DESK_PRICES and LE._mono() - wide >= DESK.WIDE_S:         # day and night: the desk works its day out again at 17:40
            wide = LE._mono()
            try:
                await DESK.sync(sys.modules[__name__], LE._ist(), wide=True)
            except Exception:  # noqa: BLE001
                logger.exception("[best_bt] the look back at the Premium desk's trades failed")
        await asyncio.sleep(TICK_S)


async def ensure_indexes() -> None:
    try:
        await positions_coll.create_index([("status", 1)])
        await positions_coll.create_index([("book", 1), ("status", 1)])
        await positions_coll.create_index([("book", 1), ("opened_on", 1)])
        await positions_coll.create_index([("src_entry_t", 1)])
        await state_coll.create_index([("at", -1)])
    except Exception:  # noqa: BLE001 - a startup hook never raises
        logger.exception("[best_bt] could not create indexes")


# ── the native book: PNT-01 V14 (the desk's PNT-01 with RSI 65 / 35) ──────────────────────────────────────────────
# The indicators are the desk's own (backend/research/youtube_top20_2026_11/yt_ind.py, booming_bulls_2026_11/bb_markets.py):
# Wilder RMA ATR Supertrend, RSI on an exponential average from the first bar, Bollinger on the population deviation.

NATIVE_ID = "pnt01-v14"
PNT_LAST_ENTRY = 900                   # entries on 5-minute bars that close by 15:00
PNT_AIM = 0.01                         # the option priced nearest 1% of NIFTY
NATIVE_LAST_MIN = 915                  # no bar is read from 15:15: the session end (15:14) has closed the trade


def _rma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty(len(x))
    a = 1.0 / n
    s = float(np.nanmean(x[:n])) if len(x) >= n else float(x[0])
    for i, v in enumerate(x):
        if i < n:
            out[i] = np.nan if i < n - 1 else s
            continue
        s = s + a * (v - s)
        out[i] = s
    return out


def supertrend(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int = 10, mult: float = 3.0):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, pc) - np.minimum(l, pc)
    a = _rma(tr, n)
    hl2 = (h + l) / 2
    up, dn = hl2 - mult * a, hl2 + mult * a
    fu, fd = up.copy(), dn.copy()
    dirn = np.ones(len(hl2), int)
    line = np.full(len(hl2), np.nan)
    for i in range(1, len(hl2)):
        if np.isnan(a[i]):
            continue
        fu[i] = max(up[i], fu[i - 1]) if c[i - 1] > fu[i - 1] and not np.isnan(fu[i - 1]) else up[i]
        fd[i] = min(dn[i], fd[i - 1]) if c[i - 1] < fd[i - 1] and not np.isnan(fd[i - 1]) else dn[i]
        if dirn[i - 1] == 1:
            dirn[i] = -1 if c[i] < fu[i] else 1
        else:
            dirn[i] = 1 if c[i] > fd[i] else -1
        line[i] = fu[i] if dirn[i] == 1 else fd[i]
    return line, dirn


def rsi(x: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(x, prepend=x[0])
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    a = 1.0 / n
    ru, rd = np.empty_like(x, dtype=float), np.empty_like(x, dtype=float)
    su = sd = 0.0
    for i in range(len(x)):
        su = (1 - a) * su + a * up[i]
        sd = (1 - a) * sd + a * dn[i]
        ru[i], rd[i] = su, sd
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100 - 100 / (1 + ru / rd)
    return np.where(rd == 0, 100.0, r)


def bollinger(c: np.ndarray, n: int = 20, k: float = 2.0):
    cs = np.cumsum(np.r_[0.0, c])
    mid = np.full(len(c), np.nan)
    mid[n - 1:] = (cs[n:] - cs[:-n]) / n
    sd = np.full(len(c), np.nan)
    for i in range(n - 1, len(c)):
        sd[i] = c[i - n + 1:i + 1].std()
    return mid, mid + k * sd, mid - k * sd


def _newest_today(s: dict | None) -> datetime | None:
    if not s:
        return None
    ts = [t for t, off in zip(s["t"], s["off"]) if off == 0]
    return ts[-1] if ts else None


async def nifty_5m(now_ist: datetime, today: str) -> dict | None:
    """The previous session's and today's CLOSED 5-minute NIFTY bars (Angel's candle API includes the forming bar).
    Fetched again only when the bar that closed last is not in hand yet, and then at most every 20 seconds."""
    m = now_ist.hour * 60 + now_ist.minute
    want = now_ist.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=(m // 5) * 5 - 5)
    have = _newest_today(_N5["series"]) if _N5["at"] and _N5["at"][0] == today else None
    if have is not None and (have >= want or m >= 930):
        return _N5["series"]
    if _N5.get("tried") is not None and LE._mono() - _N5["tried"] < 20:
        return _N5["series"] if _N5["at"] and _N5["at"][0] == today else None
    _N5["tried"] = LE._mono()
    from app.services import market_calendar
    prev = market_calendar.previous_trading_day(date.fromisoformat(today)).isoformat()
    rows = await angel_client.candles("NSE", INDEX_TOKEN["NIFTY"], "5", f"{prev} 09:15", now_ist.strftime("%Y-%m-%d %H:%M"))
    bars = []
    for r in rows or []:
        try:
            ts = datetime.fromisoformat(str(r[0])).astimezone(LE.IST)
            bars.append((ts, float(r[1]), float(r[2]), float(r[3]), float(r[4])))
        except (TypeError, ValueError, IndexError):
            continue
    bars = [b for b in bars if b[0].date().isoformat() in (prev, today) and b[0] + timedelta(minutes=5) <= now_ist]
    bars.sort(key=lambda b: b[0])
    if not bars:
        return None
    prev_bars = [b for b in bars if b[0].date().isoformat() == prev]
    s = {"t": [b[0] for b in bars], "o": np.array([b[1] for b in bars]), "h": np.array([b[2] for b in bars]),
         "l": np.array([b[3] for b in bars]), "c": np.array([b[4] for b in bars]),
         "off": np.array([0 if b[0].date().isoformat() == today else -1 for b in bars]),
         "prev_hlc": (max(b[2] for b in prev_bars), min(b[3] for b in prev_bars), prev_bars[-1][4]) if prev_bars else None}
    _N5.update(at=(today, m), series=s)
    return s


def pnt_signals(s: dict, rsi_level: float) -> dict:
    """Per closed bar of today: the PNT-01 side (+1 call, -1 put, 0 none), the Supertrend direction and line."""
    c, h, l = s["c"], s["h"], s["l"]
    st, dirn = supertrend(h, l, c, 10, 3.0)
    r = rsi(c, 14)
    _, up, lo = bollinger(c, 20, 2.0)
    H, L, C = s["prev_hlc"]
    P = (H + L + C) / 3.0
    R1, S1 = 2 * P - L, 2 * P - H
    rh, rl = float(rsi_level), 100.0 - float(rsi_level)
    side = np.zeros(len(c), int)
    for j in range(len(c)):
        if not all(np.isfinite(v) for v in (st[j], r[j], up[j], lo[j])):
            continue
        if dirn[j] == 1 and r[j] > rh and c[j] > R1 and c[j] > up[j]:
            side[j] = 1
        elif dirn[j] == -1 and r[j] < rl and c[j] < S1 and c[j] < lo[j]:
            side[j] = -1
    return {"side": side, "dir": dirn, "st": st, "R1": R1, "S1": S1}


async def _itrail_start(v: dict, quotes: dict) -> dict:
    """PNT-01 V8's index trail: one risk (|close - Supertrend| on the signal bar) behind NIFTY's best print."""
    x = LE._index_ltp(quotes, "NIFTY")
    risk, basis = None, None
    try:
        s = await nifty_5m(LE._ist(), LE._today())
        if s is not None and s["prev_hlc"] and int((s["off"] < 0).sum()) >= 40:
            st, _ = supertrend(s["h"], s["l"], s["c"], 10, 3.0)
            ent = datetime.fromtimestamp(v["entry_t"], timezone.utc).astimezone(LE.IST)
            js = [j for j, t in enumerate(s["t"]) if t + timedelta(minutes=5) <= ent + timedelta(seconds=30)]
            if js and np.isfinite(st[js[-1]]):
                risk, basis = abs(float(s["c"][js[-1]]) - float(st[js[-1]])), "supertrend"
    except Exception as exc:  # noqa: BLE001 - the paper trade's own risk unit stands in
        logger.warning("[best_bt] PNT-01 V8 risk from candles failed: %s", str(exc)[:120])
    if not risk:
        risk, basis = 2.0 * float(v.get("unit") or 0.0) or 40.0, "paper risk unit x2"
    return {"risk": round(risk, 2), "basis": basis, "best": x, "level": None if x is None else
            x - int(v["view"]) * risk}


async def _pick_premium_strike(spot: float, side: int, today: str) -> tuple[dict | None, dict, str | None]:
    """The current expiry's call (side +1) or put whose mid is nearest 1% of NIFTY, among ATM +-12 strikes."""
    exp = await LE.nearest_expiry("NIFTY", today)
    if not exp:
        return None, {}, "no NIFTY expiry on file"
    opt = "CE" if side > 0 else "PE"
    atm = LE.atm_strike(spot, 50)
    found = []
    for i in range(-12, 13):
        c, why = await LE.find_contract("NIFTY", exp, atm + 50 * i, opt)
        if c:
            found.append(c)
    if not found:
        return None, {}, "no NIFTY option records near the money"
    qs = await _quote_tokens([c["token"] for c in found])
    aim, best, bd = PNT_AIM * spot, None, math.inf
    for c in found:
        q = qs.get(c["token"]) or {}
        b, a = float(q.get("bid") or 0.0), float(q.get("ask") or 0.0)
        mid = (a + b) / 2 if a > 0 and b > 0 else float(q.get("ltp") or 0.0)
        if mid > 0 and abs(mid - aim) < bd:
            best, bd = c, abs(mid - aim)
    return best, qs, None if best else "no live prices near the money"


async def _native_save(today: str, book: Book) -> None:
    await meta_coll.update_one({"_id": f"native|{NATIVE_ID}|{today}"}, {"$set": {
        "day": today, "last_bar": _NATIVE["last_bar"], "busy": _NATIVE["busy"], "at": LE._now(),
        "rsi": float(book.spec.get("rsi", 70.0))}}, upsert=True)


async def native_step(now_ist: datetime, today: str, quotes: dict) -> list[str]:
    """PNT-01 V14 on each newly closed 5-minute bar, as its backtest ran it (iv_b3._pnt01_ctx): one trade at a time; a
    trade keeps the book busy until a closed bar's Supertrend points the other way - its exit, and the book stays busy
    to that bar even when the premium stop or the session end closed it first; no new entry on that bar; entries on
    bars that close by 15:00."""
    book = BOOKS_BY_ID.get(NATIVE_ID)
    if book is None:
        return []
    m = now_ist.hour * 60 + now_ist.minute
    if m < 560 or m >= NATIVE_LAST_MIN or (now_ist.minute % 5 == 0 and now_ist.second < 10):
        return []                                            # the first bar closes at 09:20; a closed bar gets 10 s
    if _NATIVE["day"] != today:
        _NATIVE.update(day=today, last_bar=None, busy=None)
        got = await meta_coll.find_one({"_id": f"native|{NATIVE_ID}|{today}"})
        if got:
            _NATIVE.update(last_bar=got.get("last_bar"), busy=got.get("busy"))
    s = await nifty_5m(now_ist, today)
    if s is None or s["prev_hlc"] is None or int((s["off"] < 0).sum()) < 40:
        return []
    today_js = [j for j in range(len(s["c"])) if s["off"][j] == 0]
    if not today_js:
        return []
    j = today_js[-1]
    want = now_ist.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=(m // 5) * 5 - 5)
    if s["t"][j] < want:
        return []                                            # the bar just closed is not in the candles yet
    bar = s["t"][j].isoformat()
    if _NATIVE["last_bar"] == bar:
        return []
    sig = pnt_signals(s, float(book.spec.get("rsi", 70.0)))
    d = int(sig["dir"][j])
    notes: list[str] = []
    mine = [p async for p in positions_coll.find({"book": NATIVE_ID, "status": "OPEN"})]
    flipped = False
    if _NATIVE["busy"] is not None and d != int(_NATIVE["busy"]):
        flipped = True
        _NATIVE["busy"] = None
    for p in mine:
        if bar > str(p.get("entry_bar") or "") and d != int(p["view"]):
            await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"flip_pending": True}})
            q = (await _quote_tokens([p["contract"]["token"]])).get(p["contract"]["token"]) or {}
            px = fill_price("SELL", q)
            if px is not None:
                await _close(p, px, "supertrend_flip", q)
                notes.append(f"{book.name}: out of {p['contract']['tradingsymbol']} at {px:g} (Supertrend flipped).")
    _NATIVE["last_bar"] = bar
    side = int(sig["side"][j])
    start_min = s["t"][j].hour * 60 + s["t"][j].minute
    if mine or flipped or _NATIVE["busy"] is not None or not side or start_min + 5 > PNT_LAST_ENTRY:
        await _native_save(today, book)
        return notes
    spot = float(s["c"][j])
    v = {"id": f"native:{NATIVE_ID}|{bar}", "src": "native", "key": "PNT-01", "kind": "contract", "under": "NIFTY",
         "side": 1, "view": side, "entry_t": int(LE._now().timestamp()), "entry": spot, "sym": f"PNT-01 V14 {bar[11:16]}",
         "setup": "PNT01_CE" if side > 0 else "PNT01_PE", "spot": spot}
    if await _seen_before(book, v["id"]):
        await _native_save(today, book)
        return notes
    c, qs, why = await _pick_premium_strike(spot, side, today)
    if why:
        await _decide(book, v, why)
        await _native_save(today, book)
        return notes + [f"Skipped: {book.name}: {why}."]
    _NATIVE["busy"] = side                                   # the backtest's trade is on from here, paid for or not
    q = qs.get(c["token"]) or {}
    px = fill_price("BUY", q)
    cash = await account_cash(book.id)
    if px is None:
        why = f"no live price for {c['tradingsymbol']}"
    elif px * int(c["lot_size"]) * LOTS > cash:
        why = f"needs Rs {px * int(c['lot_size']) * LOTS:,.0f} of premium; the paper account has Rs {cash:,.0f}"
    if why:
        await _decide(book, v, why)
        await _native_save(today, book)
        return notes + [f"Skipped: {book.name}: {why}."]
    doc = await _open(book, v, c, q, today, False, {"entry_bar": bar, "signal": {
        "close": spot, "supertrend": round(float(sig["st"][j]), 2), "rsi": round(float(rsi(s["c"], 14)[j]), 2),
        "R1": round(sig["R1"], 2), "S1": round(sig["S1"], 2)}, "index_at_entry": LE._index_ltp(quotes, "NIFTY")})
    await _native_save(today, book)
    if doc:
        await _decide(book, v, "taken", tradingsymbol=c["tradingsymbol"], price=doc["entry_price"])
        notes.append(f"Paper buy {doc['qty']} {c['tradingsymbol']} at {doc['entry_price']:g} ({book.name}, signal bar {bar[11:16]}).")
    return notes


# ── AX-03's versions (22 Dec 2026), the ten ranges (24 Dec) and the swapped one (25 Dec): best_bt_ax03.py's rules on NIFTY's
#    closed 1-minute candles ──

AX_FACTS, AX_FACTS_END = 560, 600      # the earlier sessions' closes are asked for from 09:20 (every two minutes until they come)
AX_FIRST = 570                         # no book's range ends before 09:30
AX_LAST = 930
AX_LATE = 5                            # a signal the desk sees this many minutes late or more is not taken
AX_CANDLE_WAIT_S = 12.0                # the shared candle queue never holds the other books' pass longer than this
STREAM_FRESH_S = 15.0                  # the stream's minutes are read only while its last NIFTY price is this young


def _stream_minutes(now_ist: datetime, today: str) -> dict[int, tuple]:
    """NIFTY's closed minutes of today as the app's own price stream built them (angel_stream): in memory, no request. Only
    minutes it was connected for in full - and for the minute after, since a dying connection is silent before it drops."""
    from app.services.angel_stream import stream
    st = stream.states.get("NIFTY")
    if (st is None or st.joined_at is None or not stream.connected or str(st.day) != today
            or LE._now().timestamp() - st.last_tick > STREAM_FRESH_S):
        return {}
    d0 = int(datetime.combine(now_ist.date(), datetime.min.time(), LE.IST).timestamp())
    first = max((int(st.joined_at) - d0) // 60 + 1, 555) if st.joined_at >= d0 + 556 * 60 else 555      # joined by 09:15: from the open
    out = {}
    for t, *bar in zip(st.mt, st.mo, st.mh, st.ml, st.mc):
        m = (int(t) - d0) // 60
        if m >= first and all(v > 0 for v in bar) and stream._covered(int(t), int(t) + 120):
            out[m] = tuple(float(v) for v in bar)
    return out


async def nifty_1m(now_ist: datetime, today: str) -> dict[int, tuple]:
    """Today's CLOSED 1-minute NIFTY candles by minute of the day. From 5 seconds after a minute's end: the stream's, minute
    after minute from the last one in hand; where it has a gap, Angel's candle API (which includes the forming one), asked
    every 10 seconds."""
    if _N1["day"] != today:
        _N1.update(day=today, bars={}, tried=None)
    want = min(now_ist.hour * 60 + now_ist.minute, AX_LAST) - 1
    if max(_N1["bars"], default=0) >= want or now_ist.second < 5:
        return _N1["bars"]
    try:
        got, m = _stream_minutes(now_ist, today), max(_N1["bars"], default=554) + 1
        while m <= want and m in got:
            _N1["bars"][m] = got[m]
            m += 1
    except Exception as exc:  # noqa: BLE001 - the candle API below still serves
        logger.warning("[best_bt] the stream's NIFTY minutes unavailable: %s", str(exc)[:120] or type(exc).__name__)
    if max(_N1["bars"], default=0) >= want:
        return _N1["bars"]
    if _N1["tried"] is not None and LE._mono() - _N1["tried"] < 10:
        return _N1["bars"]
    _N1["tried"] = LE._mono()
    rows = await asyncio.wait_for(angel_client.candles(
        "NSE", INDEX_TOKEN["NIFTY"], "1", f"{today} 09:15", now_ist.strftime("%Y-%m-%d %H:%M")), AX_CANDLE_WAIT_S)
    bars = {}
    for r in rows or []:
        try:
            ts = datetime.fromisoformat(str(r[0])).astimezone(LE.IST)
            bar = (float(r[1]), float(r[2]), float(r[3]), float(r[4]))
        except (TypeError, ValueError, IndexError):
            continue
        if ts.date().isoformat() == today and ts + timedelta(minutes=1) <= now_ist and all(v > 0 for v in bar):
            bars[ts.hour * 60 + ts.minute] = bar
    if bars:
        _N1["bars"] = {**_N1["bars"], **bars}               # Angel's candles are the record; the stream's later minutes stay
    return _N1["bars"]


async def _ax_closes(today: str) -> list[float] | None:
    """NIFTY's last price of each earlier session, oldest first (the close of its last 15-minute candle), or None."""
    if _AXF["closes"] is None:
        if _AXF["closes_try"] is not None and LE._mono() - _AXF["closes_try"] < 120:
            return None
        _AXF["closes_try"] = LE._mono()
        d0 = (date.fromisoformat(today) - timedelta(days=45)).isoformat()
        d1 = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        rows = await asyncio.wait_for(angel_client.candles("NSE", INDEX_TOKEN["NIFTY"], "15", f"{d0} 09:15", f"{d1} 15:30"),
                                      AX_CANDLE_WAIT_S)
        days: dict[str, list[float]] = {}
        for r in rows or []:
            try:
                ts = datetime.fromisoformat(str(r[0])).astimezone(LE.IST)
                if 555 <= ts.hour * 60 + ts.minute < 930:
                    days.setdefault(ts.date().isoformat(), []).append(float(r[4]))
            except (TypeError, ValueError, IndexError):
                continue
        on = [d for d in sorted(days) if d < today and len(days[d]) >= 20]                 # a one-hour session is not a day
        _AXF.update(closes=[days[d][-1] for d in on] if len(on) >= 20 else None, closes_on=on)
    return _AXF["closes"]


async def _ax_vix(end: int, now_ist: datetime, today: str, quotes: dict) -> float | None:
    """India VIX when a range ended (minute `end`): the live value right after it, else its last 1-minute candle by then."""
    if _AXF["vix"].get(end) is None:
        m = now_ist.hour * 60 + now_ist.minute
        if m <= end + 1:
            _AXF["vix"][end] = _vix(quotes)
        elif _AXF["vix_try"].get(end) is None or LE._mono() - _AXF["vix_try"][end] >= 120:
            _AXF["vix_try"][end] = LE._mono()
            rows = await asyncio.wait_for(angel_client.candles("NSE", VIX_TOKEN, "1", f"{today} 09:15", f"{today} {_hm(end - 1)}"),
                                          AX_CANDLE_WAIT_S)
            _AXF["vix"][end] = next((float(r[4]) for r in reversed(rows or []) if float(r[4]) > 0), None)
    return _AXF["vix"].get(end)


def _stored_close(now_ist: datetime, today: str) -> float | None:
    """Yesterday's last NIFTY price from the app's own 5-minute candles (the 15:25 one): in memory, no request. Table M decides at
    09:35, when Angel refuses most candle calls."""
    if _AXF["pc"] is None:
        from app.services import market_calendar
        try:
            prev = market_calendar.previous_trading_day(date.fromisoformat(today)).isoformat()
            got = TEN._stored(now_ist).get((prev, 925))
            _AXF["pc"] = got[3] if got and got[3] > 0 else None
        except Exception as exc:  # noqa: BLE001 - Angel's candles serve
            logger.warning("[best_bt] stored candles unreadable: %s", str(exc)[:120] or type(exc).__name__)
    return _AXF["pc"]


async def _ax_facts(c: dict, now_ist: datetime, today: str, quotes: dict) -> dict:
    """The facts a version's gates read; None where one is not in yet (its version waits)."""
    f: dict = {"weekday": now_ist.weekday(), "tte": None, "pc": None, "ppc": None, "sma20": None, "vix": None}
    need = AX.needs(c)
    exp = await ix_expiry("NIFTY", today)
    f["tte"] = int(np.busday_count(today, exp)) if exp else 99
    try:
        if "pc" in need:
            f["pc"] = _stored_close(now_ist, today)
            if f["pc"] is None:
                day = await day_facts("NIFTY", today, quotes)
                f["pc"] = day["pc"] if day else None
        if "sma20" in need:
            closes = await _ax_closes(today)
            f["sma20"] = sum(closes[-20:]) / 20 if closes else None
        if "ppc" in need and f["pc"] is not None and (closes := await _ax_closes(today)):
            from app.services import market_calendar
            prev = market_calendar.previous_trading_day(date.fromisoformat(today)).isoformat()
            before = [x for d, x in zip(_AXF["closes_on"], closes) if d < prev]
            f["ppc"] = before[-1] if before else None
        if "vix" in need:
            f["vix"] = await _ax_vix(c["win"][1], now_ist, today, quotes)
    except Exception as exc:  # noqa: BLE001 - asked again on a later pass; the version waits for it
        logger.warning("[best_bt] today's facts not in yet: %s", str(exc)[:120] or type(exc).__name__)
    return f


async def _ax_started() -> None:
    """Keep in best_bt_meta when each later set of books first ran: they start there, not with the desk's first 63."""
    if _AXF["started"] is None:
        for key, wave in WAVES.items():
            got = await meta_coll.find_one({"_id": wave})
            if not (got and got.get("started_at")):
                try:
                    await meta_coll.insert_one({"_id": wave, "started_at": LE._now(), "books": sum(b.strategy == key for b in BOOKS)})
                except DuplicateKeyError:
                    pass
        _AXF["started"] = True


async def _ax_exits(opn: list[dict], bars: dict, quotes: dict, minute: int) -> list[str]:
    """NIFTY's stop and target, and the option's own, on every minute that closed since the last look. While the candles
    are more than two minutes behind, NIFTY's live price stands in: a position is never left without its stop."""
    notes = []
    last, live = max(bars, default=0), LE._index_ltp(quotes, "NIFTY")
    behind = bool(live) and last < minute - 3
    for p in opn:
        ax = dict(p.get("ax") or {})
        if not ax or p.get("exit_due"):
            continue
        fresh = last > int(ax["seen"])
        if not fresh and not behind:
            continue
        q, side = quotes.get(p["contract"]["token"]) or {}, int(p["view"])
        hit = AX.index_exit(ax, side, bars)
        if hit is None and behind:
            hit = AX.index_exit({**ax, "seen": 0}, side, {minute: (live,) * 4})
        reason = hit[1] if hit else AX.option_exit(ax, float(p["entry_price"]), _ltp(q))
        ax["seen"] = max(last, int(ax["seen"]))
        save: dict = {"ax": ax}
        px = fill_price("SELL", q) if reason else None
        if reason and px is None:
            save["exit_due"] = reason                        # no price this pass: sold on the next one that has it
        await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": save})
        if reason and px is not None:
            await _close(p, px, reason, q)
            notes.append(f"{p['name']}: out of {p['contract']['tradingsymbol']} at {px:g} ({reason.replace('_', ' ')}).")
    return notes


async def ax_early(now_ist: datetime, today: str, quotes: dict) -> None:
    """From 09:20 to 10:00, last in a pass: the facts the ranges after 10:00 need. Angel refuses many calls then, and one can wait long."""
    if AX_FACTS <= now_ist.hour * 60 + now_ist.minute < AX_FACTS_END:
        await day_facts("NIFTY", today, quotes)              # the other tables' filters and the page read them too
        await _ax_facts(AX.rules({"trend": "prevday"}), now_ist, today, quotes)


async def ax_step(now_ist: datetime, today: str, quotes: dict) -> list[str]:
    """Tables I, K and M: the open ones' exits, then each book whose range is over and that has not decided today."""
    m = now_ist.hour * 60 + now_ist.minute
    if _AXF["day"] != today:
        _AXF.update(day=today, closes=None, closes_on=[], closes_try=None, vix={}, vix_try={}, pc=None)
    if m < 555 or m >= AX_LAST:
        return []
    await _ax_started()
    if m < AX_FIRST:
        return []
    if _AXF["known"] != today:                               # what these books decided today before a restart
        ids = [f"bb|{b.id}|native:{b.id}|{today}" for b in MINUTE_BOOKS]
        for coll in (state_coll, positions_coll):
            async for d in coll.find({"_id": {"$in": ids}}, {"_id": 1}):
                _decided.add(str(d["_id"])[3:])
        _AXF["known"] = today
    opn = [p async for p in positions_coll.find({"status": "OPEN", "exit_mode": "ax03"})]
    todo = [b for b in MINUTE_BOOKS if m >= AX.rules(b.spec)["win"][1] and f"{b.id}|native:{b.id}|{today}" not in _decided]
    if not opn and not todo:
        return []
    try:
        bars = await nifty_1m(now_ist, today)
    except Exception as exc:  # noqa: BLE001 - the candles in hand still serve; asked again next pass
        logger.warning("[best_bt] NIFTY's 1-minute candles unavailable: %s", str(exc)[:120] or type(exc).__name__)
        bars = _N1["bars"]
    miss = [p["contract"]["token"] for p in opn if p["contract"]["token"] not in quotes]
    if miss:
        quotes.update(await _quote_tokens(miss))
    notes = await _ax_exits(opn, bars, quotes, m)
    for book in todo:
        c = AX.rules(book.spec)
        if max(bars, default=0) < c["win"][1] - 1:
            continue
        s = AX.signal(c, bars, await _ax_facts(c, now_ist, today, quotes))
        side = s.get("side")
        v = {"id": f"native:{book.id}|{today}", "src": "native", "key": book.strategy, "kind": "index", "under": "NIFTY", "side": side,
             "view": side, "entry_t": int(LE._now().timestamp()), "entry": s.get("px"), "spot": s.get("spot"), "tf": None,
             "sym": f"{book.name} {_hm(s['em'])}" if side else book.name, "setup": f"{book.strategy.replace('-', '')}_{'CE' if side > 0 else 'PE'}" if side else None}
        if s["kind"] == AX.WAIT:
            if m >= AX.BASE["until"] and s.get("why"):
                await _decide(book, v, f"skipped: {s['why']}")
            continue
        if s["kind"] in (AX.SKIP, AX.NONE):
            await _decide(book, v, f"skipped: {s['why']}" if s["kind"] == AX.SKIP else s["why"])
            continue
        late = m - 1 - s["em"]
        if late >= AX_LATE or AX.over(c, s, bars, m):
            await _decide(book, v, f"missed: NIFTY broke the range at {_hm(s['em'])}, seen {late} minutes late")
            notes.append(f"Missed: {book.name}: the {_hm(s['em'])} break was seen {late} minutes late.")
            continue
        exp = await ix_expiry("NIFTY", today)
        opt, k = "CE" if side > 0 else "PE", LE.atm_strike(float(s["spot"]), 50) - side * 50 * int(c["strike"])
        con, why = await LE.find_contract("NIFTY", exp, k, opt) if exp else (None, "no NIFTY option expiry on file")
        if why:
            await _decide(book, v, why)
            notes.append(f"Skipped: {book.name}: {why}.")
            continue
        q = quotes.get(con["token"]) or (await _quote_tokens([con["token"]])).get(con["token"]) or {}
        quotes[con["token"]] = q
        px = fill_price("BUY", q)
        if px is None:
            notes.append(f"Waiting: {book.name}: no live price for {con['tradingsymbol']}.")
            continue
        qty, cash = int(con["lot_size"]) * LOTS, await account_cash(book.id)
        if px * qty > cash:
            why = f"needs Rs {px * qty:,.0f} of premium; the paper account has Rs {cash:,.0f}"
            await _decide(book, v, why)
            notes.append(f"Skipped: {book.name}: {why}.")
            continue
        doc = await _open(book, v, con, q, today, False, {"ax": AX.trade_plan(c, s), "index_at_entry": LE._index_ltp(quotes, "NIFTY")})
        if doc:
            await _decide(book, v, "taken", tradingsymbol=con["tradingsymbol"], price=doc["entry_price"])
            notes.append(f"Paper buy {qty} {con['tradingsymbol']} at {doc['entry_price']:g} ({book.name}, the {_hm(s['em'])} break).")
    return notes


# ── the YouTube strategies (22 Dec 2026): best_bt_videos.py's rules on the day so far ──────────────────────────────────

YT_WIDE = 10                           # strikes on each side of the money in the chain's snapshot
YT_FETCH = 4                           # option candles asked for in one pass, at most (the candle queue is shared)
YT_LATE = 5                            # a market entry seen this many minutes late or more is not taken; a level fill, 7
YT_BUSY_END = 31                       # to 9:46 the options in play are read every minute, later every five or when near a level


def _yt_new(today: str) -> dict:
    return {"day": today, "V": YT.View(today), "con": {}, "exp": None, "snap": -1, "at": {}, "facts": False, "facts_try": None,
            "loaded": False, "oi": {}, "started": _YT.get("started"), "said": set(), "hl": {}}


async def _yt_started() -> None:
    if _YT.get("started") is None:
        got = await meta_coll.find_one({"_id": "wave|yt"})
        if not got:
            try:
                await meta_coll.insert_one({"_id": "wave|yt", "started_at": LE._now(), "books": len(YT_BOOKS)})
            except DuplicateKeyError:
                pass
        _YT["started"] = True


async def _yt_contract(near: bool, s: int, k: int) -> dict | None:
    """The option's record with its Angel token (None = not on file), read once a day."""
    key = (near, s, int(k))
    if key not in _YT["con"]:
        exp = _YT["exp"][0 if near else 1] if _YT["exp"] else None
        c, _why = await LE.find_contract("NIFTY", exp, float(k), "CE" if s > 0 else "PE") if exp else (None, "no expiry")
        _YT["con"][key] = c
    return _YT["con"][key]


async def _yt_load(today: str) -> None:
    """Today's two expiries, and what this day had already settled before a restart."""
    V = _YT["V"]
    ahead = [e for e in await LE._expiries("NIFTY") if e >= today]
    if len(ahead) < 2:
        return
    from app.services import market_calendar
    _YT["exp"] = ahead[:2]
    V.isexp, V.before = ahead[0] == today, ahead[0] == market_calendar.next_trading_day(date.fromisoformat(today)).isoformat()
    got = await meta_coll.find_one({"_id": f"yt|{today}"}) or {}
    if got.get("picks"):
        V.picks = {"r": got["picks"]["r"], 1: got["picks"]["C"], -1: got["picks"]["P"]}
    if got.get("marks") is not None:
        V.marks = {s: (int(got["marks"][n][0]), float(got["marks"][n][1])) for s, n in ((1, "C"), (-1, "P")) if got["marks"].get(n)}
    for e, row in (got.get("oi") or {}).items():
        for k, two in row.items():
            for s, v in zip((1, -1), two):
                V.oi.setdefault((s, int(k)), YT.blank())[int(e)] = float(v)
    _YT["oi"] = dict(got.get("oi") or {})
    async for d in state_coll.find({"day": today, "src_key": "YT"}, {"_id": 1}):
        _decided.add(str(d["_id"])[3:])
    _YT["loaded"] = True


async def _yt_facts(today: str, quotes: dict) -> None:
    """Once a day: yesterday's high, low and last 15-minute candle, and video 106's 30-minute trend."""
    V = _YT["V"]
    if _YT["facts"] or (_YT["facts_try"] is not None and LE._mono() - _YT["facts_try"] < 60):
        return
    _YT["facts_try"] = LE._mono()
    await day_facts("NIFTY", today, quotes)
    f = _FACTS.get((today, "NIFTY"))
    if f:
        V.PH, V.PL, V.last15 = f["prev_high"], f["prev_low"], tuple(f["last15"])
    if V.trend30 is None:
        d0, d1 = ((date.fromisoformat(today) - timedelta(days=n)).isoformat() for n in (60, 1))
        rows = await asyncio.wait_for(angel_client.candles("NSE", INDEX_TOKEN["NIFTY"], "30", f"{d0} 09:15", f"{d1} 15:30"),
                                      AX_CANDLE_WAIT_S)
        got = []
        for r in rows or []:
            t = datetime.fromisoformat(str(r[0])).astimezone(LE.IST)
            if t.date().isoformat() < today and 555 <= t.hour * 60 + t.minute < 915:      # 15:15 is the closing auction's
                got.append((float(r[2]), float(r[3])))
        if len(got) >= 60:
            V.trend30 = YT.downtrend30(got)
    _YT["facts"] = bool(f) and V.trend30 is not None


async def _yt_snapshot(e: int, today: str, quotes: dict) -> None:
    """The chain as minute e ends: price and open interest of the 10 strikes on each side of the money, and of every option the
    rules follow; at 9:20 video 109 marks its two options."""
    V, spot = _YT["V"], LE._index_ltp(quotes, "NIFTY")
    if not spot:
        return
    atm = int(LE.atm_strike(spot, 50))
    want = [(True, s, atm + 50 * i) for i in range(-YT_WIDE, YT_WIDE + 1) for s in (1, -1)]
    mark = V.marks is None and e == 4
    if mark:
        want += [(not V.isexp, s, atm + s * 50 * i) for i in range(-2, 17) for s in (1, -1)]
    want = sorted(set(want) | set(V.need), key=str)
    con = dict(zip(want, await asyncio.gather(*(_yt_contract(*k) for k in want))))
    qs = await _quote_tokens([c["token"] for c in con.values() if c])
    quotes.update(qs)
    price: dict = {}
    for k, c in con.items():
        q = qs.get(c["token"]) if c else None
        if not q or not _ltp(q):
            continue
        near, s, K = k
        price[k] = float(q["ltp"])
        _YT["hl"][k] = (float(q.get("high") or 0.0), float(q.get("low") or 0.0))        # the day's high and low so far
        if near:
            V.close.setdefault((s, K), YT.blank())[e] = float(q["ltp"])
            if float(q.get("oi") or 0) > 0:
                V.oi.setdefault((s, K), YT.blank())[e] = float(q["oi"])
    if not price:
        return
    _YT["snap"] = e
    save: dict = {}
    if mark:
        V.marks = YT.mark109({(s, K): v for (near, s, K), v in price.items() if near is not V.isexp}, float(spot))
        save["marks"] = {n: list(V.marks[s]) for s, n in ((1, "C"), (-1, "P")) if s in V.marks}
    if e == 0 or (e + 1) % 5 == 0:                           # video 151 decides on these; kept for a restart
        at = YT.r100(spot)
        _YT["oi"][str(e)] = {str(K): [float(V.oi[(s, K)][e]) for s in (1, -1)] for K in range(at - 500, at + 501, 100)
                             if all((s, K) in V.oi and np.isfinite(V.oi[(s, K)][e]) for s in (1, -1))}
        save["oi"] = _YT["oi"]
    if save:
        await meta_coll.update_one({"_id": f"yt|{today}"}, {"$set": {"kind": "yt", "on": today, "at": LE._now(), **save}}, upsert=True)


async def _yt_candles(token: str, today: str, now_ist: datetime) -> tuple:
    """One option's closed 1-minute candles today as open, high, low, close by minute (a minute without a trade stays empty;
    the close keeps the last price)."""
    rows = await asyncio.wait_for(angel_client.candles("NFO", token, "1", f"{today} 09:15", now_ist.strftime("%Y-%m-%d %H:%M")),
                                  AX_CANDLE_WAIT_S)
    a = [YT.blank() for _ in range(4)]
    for r in rows or []:
        try:
            ts = datetime.fromisoformat(str(r[0])).astimezone(LE.IST)
            i, v = ts.hour * 60 + ts.minute - 555, [float(x) for x in r[1:5]]
        except (TypeError, ValueError, IndexError):
            continue
        if ts.date().isoformat() == today and 0 <= i < 375 and ts + timedelta(minutes=1) <= now_ist and all(x > 0 for x in v):
            for x, y in zip(a, v):
                x[i] = y
    last = float("nan")
    for i in range(375):
        last = a[3][i] if np.isfinite(a[3][i]) else last
        a[3][i] = last
    return tuple(a)


async def _yt_fetch(opn: list[dict], today: str, now_ist: datetime) -> bool:
    """The candles the rules still wait for: those of the short trades and of options near their level or stop every minute,
    the others every minute until 9:46 and every five after it (a level fills at its own price whenever it is read). True when
    something new came."""
    V, due = _YT["V"], []
    held = {(bool(p["yt"]["near"]), int(p["view"]), int(p["contract"]["strike"])) for p in opn
            if (p.get("yt") or {}).get("k") and p.get("opened_on") == today and p.get("book") != "yt109-btst"}
    for k in V.need:
        have = _YT["at"].get(k, 0)
        if have >= V.n:
            continue
        lvl, stp, (dh, dl) = V.watch.get(k), V.guard.get(k), _YT["hl"].get(k, (0.0, 0.0))
        if (k not in V.bare and k not in held and (lvl is not None or stp is not None) and dh > 0 and dl > 0
                and (lvl is None or dh < lvl) and (stp is None or dl > stp)):
            continue                                         # the day's high is under its level and its low over its stop: nothing to see
        a = V.close.get(k[1:]) if k[0] else None
        px = float(a[V.n - 1]) if a is not None and np.isfinite(a[V.n - 1]) else 0.0
        hot = k in held or px >= 0.97 * V.watch.get(k, float("inf")) or 0 < px <= 1.05 * V.guard.get(k, 0.0)
        if hot or V.n <= YT_BUSY_END or V.n - have >= 5:
            due.append((0 if hot else 1, have, str(k), k))
    new = False
    for _rank, _have, _name, k in sorted(due)[:YT_FETCH]:
        c = await _yt_contract(*k)
        if not c:
            _YT["at"][k] = 10 ** 6                           # no such contract on file: its rule simply does not trade
            continue
        try:
            V.candle[k] = await _yt_candles(c["token"], today, now_ist)
            _YT["at"][k], new = V.n, True
        except Exception as exc:  # noqa: BLE001 - asked again next pass
            logger.warning("[best_bt] candles of %s not in: %s", c["tradingsymbol"], str(exc)[:100] or type(exc).__name__)
            break
    return new


def _yt_plans(known: dict) -> dict[str, list[dict]]:
    V, out = _YT["V"], {}
    V.need, V.watch, V.guard, V.bare, V.want_pick = set(), {}, {}, set(), None
    for b in YT_BOOKS:
        fn = YT.RULES[b.id]
        if fn is None:
            continue
        try:
            out[b.id] = fn(V, known.get(b.id))
        except Exception:  # noqa: BLE001 - one rule's fault never stops the others
            logger.exception("[best_bt] the rule of %s failed", b.id)
    return out


def _yt_view(book: Book, today: str, k: str, s: int, minute: int, spot: float | None) -> dict:
    return {"id": f"native:{book.id}|{today}|{k}", "src": "native", "key": "YT", "kind": "index", "under": "NIFTY", "side": s,
            "view": s, "entry_t": int(LE._now().timestamp()), "entry": spot, "spot": spot, "tf": None,
            "sym": f"{book.name.split(':')[0]} {YT.hm(minute)}", "setup": {1: "YT_CE", -1: "YT_PE"}.get(s)}


async def _yt_buy(book: Book, v: dict, near: bool, s: int, K: int, quotes: dict, today: str, yt: dict,
                  fill: float | None) -> tuple[dict | None, str | None]:
    """(the position, a note). (None, None) = no live price yet: tried again next pass."""
    con = await _yt_contract(near, s, K)
    if not con:
        await _decide(book, v, f"no contract on file for NIFTY {K} {'CE' if s > 0 else 'PE'}")
        return None, f"Skipped: {book.name}: no contract on file."
    q = quotes.get(con["token"]) or (await _quote_tokens([con["token"]])).get(con["token"]) or {}
    quotes[con["token"]] = q
    if fill is not None:                                     # a resting buy-stop, filled at its level
        q = {**q, "ltp": q.get("ltp") or fill, "ask": round(fill + YT.SLIP, 2)}
    px = fill_price("BUY", q)
    if px is None:
        return None, None
    qty, cash = int(con["lot_size"]) * LOTS, await account_cash(book.id)
    if px * qty > cash:
        why = f"needs Rs {px * qty:,.0f} of premium; the paper account has Rs {cash:,.0f}"
        await _decide(book, v, why)
        return None, f"Skipped: {book.name}: {why}."
    doc = await _open(book, v, con, q, today, False, {"yt": {**yt, "near": near}, "fill": "level" if fill is not None else "market",
                                                      "index_at_entry": LE._index_ltp(quotes, "NIFTY")})
    await _decide(book, v, "taken", tradingsymbol=con["tradingsymbol"], price=(doc or {}).get("entry_price"))
    return doc, f"Paper buy {qty} {con['tradingsymbol']} at {px:g} ({v['sym']})." if doc else None


async def _yt_sell(p: dict, ex: tuple, quotes: dict) -> str | None:
    """ex = (the exit's minute, a level's fill or None for the market, why)."""
    x, level, why = ex
    token = p["contract"]["token"]
    q = quotes.get(token) or (await _quote_tokens([token])).get(token) or {}
    px = max(round(float(level), 2), 0.05) if level is not None else fill_price("SELL", q)
    y = {**(p.get("yt") or {}), "x": x}
    if px is None:
        await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"exit_due": why, "yt": y}})
        p["exit_due"] = why
        return None
    await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"yt": y}})
    await _close(p, px, why, q)
    p["status"], p["yt"] = "CLOSED", y
    return f"{p['name']}: out of {p['contract']['tradingsymbol']} at {px:g} ({why.replace('_', ' ')})."


async def _yt_carry(opn: list[dict], m: int, today: str, now_ist: datetime, quotes: dict) -> list[str]:
    """Video 109's options bought the day before: the stop until 9:25, then sold."""
    notes = []
    for p in opn:
        if (p.get("opened_on") or today) >= today or p.get("exit_due"):
            continue
        y, token = p.get("yt") or {}, p["contract"]["token"]
        if int(y.get("seen", 0)) >= min(m, 10):
            continue
        o = None
        try:
            o = await _yt_candles(token, today, now_ist)
        except Exception as exc:  # noqa: BLE001 - before 9:25 asked again next pass; from then on it is sold anyway
            logger.warning("[best_bt] candles of %s not in: %s", p["contract"]["tradingsymbol"], str(exc)[:100] or type(exc).__name__)
            if m < 10:
                continue
        ex = YT.carry109(float(y.get("stop") or 0.0), o, m)
        if ex:
            notes.append(await _yt_sell(p, ex, quotes))
        else:
            await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"yt": {**y, "seen": m}}})
    return notes


async def _yt_hero(book: Book, m: int, quotes: dict, today: str) -> list[str | None]:
    """Video 19: the strike NIFTY has just stood on, its call and put at Rs 5-10, held 15 minutes."""
    V, notes = _YT["V"], []
    K = YT.touch19(V) if V.n == m else None
    if K is None or any(f"{book.id}|native:{book.id}|{today}|{k}" in _decided for k in "CP"):
        return notes
    for s, k in ((1, "C"), (-1, "P")):
        con = await _yt_contract(True, s, K)
        q = (quotes.get(con["token"]) or (await _quote_tokens([con["token"]])).get(con["token"]) or {}) if con else {}
        if con and _ltp(q) and 5 <= float(q["ltp"]) <= 10:
            quotes[con["token"]] = q
            _doc, note = await _yt_buy(book, _yt_view(book, today, k, s, m, V.cf(m - 1)), True, s, K, quotes, today,
                                       {"k": k, "m": m, "end": min(m + 15, 375)}, None)
            notes.append(note)
    return notes


async def yt_step(now_ist: datetime, today: str, quotes: dict) -> list[str]:
    """The video strategies, once a minute: what closed, the chain, the rules, then entries and exits."""
    m = now_ist.hour * 60 + now_ist.minute - 555             # the minutes closed so far
    if m < 0 or m > 375:
        return []
    if _YT.get("day") != today:
        _YT.update(_yt_new(today))
    await _yt_started()
    if not _YT["loaded"]:
        await _yt_load(today)
        if not _YT["loaded"]:
            return []
    try:
        await _yt_facts(today, quotes)
    except Exception as exc:  # noqa: BLE001 - asked again in a minute; the rules that need them wait
        logger.warning("[best_bt] the video strategies' facts are not in: %s", str(exc)[:120] or type(exc).__name__)
    if m < 1:
        return []
    V, book_of = _YT["V"], {b.id: b for b in YT_BOOKS}
    opn = [p async for p in positions_coll.find({"status": "OPEN", "exit_mode": "yt"})]
    notes = await _yt_carry(opn, m, today, now_ist, quotes)
    try:
        bars = await nifty_1m(now_ist, today)
    except Exception as exc:  # noqa: BLE001 - the candles in hand still serve
        logger.warning("[best_bt] NIFTY's 1-minute candles unavailable: %s", str(exc)[:120] or type(exc).__name__)
        bars = _N1["bars"] if _N1["day"] == today else {}
    for k, v in bars.items():
        if 555 <= k < 930:
            V.O[k - 555], V.H[k - 555], V.L[k - 555], V.C[k - 555] = v
    real, live = min(max(bars, default=554) - 554, 375), LE._index_ltp(quotes, "NIFTY")
    V.n = max(V.n, real, m if m > YT.END + 1 else 0)         # after 15:15 no rule reads NIFTY: the clock alone moves on
    if real < m - 2 and live and any(p.get("opened_on") == today for p in opn):
        V.O[m - 1] = V.H[m - 1] = V.L[m - 1] = V.C[m - 1] = live      # the candles stopped coming: a stop is still watched
        V.n = m
    if _YT["snap"] < m - 1:
        await _yt_snapshot(m - 1, today, quotes)
    if V.n < 1:
        return [n for n in notes if n]
    mine: dict[str, dict] = {}
    known: dict[str, dict] = {}
    async for p in positions_coll.find({"exit_mode": "yt", "opened_on": today}):
        y = p.get("yt") or {}
        mine[f"{p['book']}|{y.get('k')}"] = p
        if p.get("status") == "CLOSED" and y.get("x") is not None:
            known.setdefault(p["book"], {})[str(y["k"])] = int(y["x"])
    plans = _yt_plans(known)
    if V.want_pick is not None and V.picks is None:
        r = V.want_pick
        e = next((x for x in (r, r + 1, r + 2) if any(np.isfinite(a[x]) for a in V.close.values())), None)
        if e is not None or V.n > r + 3:
            V.picks = YT.pick40(V, r, e) if e is not None else {"r": r, 1: None, -1: None}
            await meta_coll.update_one({"_id": f"yt|{today}"}, {"$set": {"kind": "yt", "on": today, "picks": {
                "r": r, "C": V.picks[1], "P": V.picks[-1]}}}, upsert=True)
            plans = _yt_plans(known)
    if await _yt_fetch(opn, today, now_ist):
        plans = _yt_plans(known)
    spot = LE._index_ltp(quotes, "NIFTY")
    for bid, todo in plans.items():
        for t in todo:
            notes += await _yt_trade(book_of[bid], t, mine, m, spot, today, quotes)
    notes += await _yt_hero(book_of["yt19-3pm"], m, quotes, today)
    for b in YT_BOOKS:                                       # a day without a trade says why, once
        if b.id in _YT["said"]:
            continue
        if any(k.startswith(f"{b.id}|native:{b.id}|{today}|") for k in _decided):
            _YT["said"].add(b.id)
            continue
        why = YT.quiet(b.id, V)
        if why:
            await _decide(b, _yt_view(b, today, "quiet", 0, m, spot), why)
            _YT["said"].add(b.id)
    return [n for n in notes if n]


async def _yt_trade(book: Book, t: dict, mine: dict, m: int, spot: float | None, today: str, quotes: dict) -> list[str | None]:
    """One plan: bought if it is new, half booked, sold when its exit has happened."""
    key, notes = f"{book.id}|{t['k']}", []
    p, v = mine.get(key), _yt_view(book, today, t["k"], t["s"], t["m"], spot)
    if p is None:
        if f"{book.id}|{v['id']}" in _decided:
            return notes
        late = m - t["at"]
        if late >= YT_LATE + (2 if t["fill"] is not None else 0) or (t["x"] is not None and t["fill"] is None):
            await _decide(book, v, f"missed: the {YT.hm(t['m'])} signal was seen {late} minutes late")
            return notes
        if book.id not in YT.SIDES and any(q["book"] == book.id and q["status"] == "OPEN" for q in mine.values()):
            return notes                                     # one trade at a time: the open one first
        yt = {"k": t["k"], "m": t["m"], "end": YT.clock_end(book.id, t["m"])}
        if book.spec.get("overnight"):
            yt.update(stop=t["fill"] / 2, end=10 ** 6)
        p, note = await _yt_buy(book, v, t["near"], t["s"], t["K"], quotes, today, yt, t["fill"])
        notes.append(note)
        if p is None:
            return notes
        mine[key] = p
    if p.get("status") != "OPEN" or p.get("exit_due"):
        return notes
    if t["part"] is not None and not p.get("part_price"):
        token = p["contract"]["token"]
        half = fill_price("SELL", quotes.get(token) or (await _quote_tokens([token])).get(token))
        if half is not None:
            p["part_price"] = half
            await positions_coll.update_one({"_id": p["_id"], "status": "OPEN"}, {"$set": {"part_price": half, "part_at": LE._now()}})
            notes.append(f"{p['name']}: half of {p['contract']['tradingsymbol']} booked at {half:g} (1:1).")
    if t["x"] is not None:
        notes.append(await _yt_sell(p, (t["x"], t["xfill"], t["why"]), quotes))
    return notes


# ── the page ──────────────────────────────────────────────────────────────────────────────────────────────────────


def _row(p: dict) -> dict:
    c = p.get("contract") or {}
    return {
        "id": p["_id"], "book": p.get("book"), "name": p.get("name"), "status": p.get("status"),
        "tradingsymbol": c.get("tradingsymbol"), "underlying": p.get("underlying"), "expiry": c.get("expiry"),
        "strike": c.get("strike"), "option_type": c.get("option_type"), "lots": p.get("lots"), "qty": p.get("qty"),
        "entry_price": p.get("entry_price"), "exit_price": p.get("exit_price"), "ltp": p.get("ltp"),
        "index_ltp": p.get("index_ltp"), "premium": p.get("premium"), "unrealized_pnl": p.get("unrealized_pnl"),
        "gross_pnl": p.get("gross_pnl"), "fees": p.get("fees"), "realized_pnl": p.get("realized_pnl"),
        "exit_reason": p.get("exit_reason"), "exit_estimated": p.get("exit_estimated"), "exit_mode": p.get("exit_mode"),
        "src": p.get("src"), "src_key": p.get("src_key"), "src_sym": p.get("src_sym"), "src_closed": p.get("src_closed"),
        "contract_changed": p.get("contract_changed"), "rolls": p.get("rolls"), "desk_price": bool(p.get("desk")),
        "part_price": (p.get("part") or {}).get("price") or p.get("part_price"), "part_qty": (p.get("part") or {}).get("qty"),
        "opened_at": _iso(p.get("opened_at")), "closed_at": _iso(p.get("closed_at")), "opened_on": p.get("opened_on"),
        "closed_on": p.get("closed_on"),
    }


async def positions(status: str | None = None, book: str | None = None, limit: int = 200) -> list[dict]:
    q: dict = {"status": {"$ne": DESK.REMOVED}}
    if status in ("OPEN", "CLOSED"):
        q["status"] = status
    if book:
        q["book"] = book
    key = "closed_at" if status == "CLOSED" else "opened_at"
    return [_row(p) async for p in positions_coll.find(q).sort(key, -1).limit(max(1, min(int(limit), 2000)))]


async def summary() -> dict:
    today = LE._today()
    acc: dict[str, dict] = {b.id: {"closed_net": 0.0, "unrealized": 0.0, "deployed": 0.0, "trades": 0, "wins": 0,
                                   "fees": 0.0, "open": 0, "today_net": 0.0, "today_trades": 0, "by_day": {}}
                            for b in BOOKS}
    async for p in positions_coll.find({}):
        a = acc.get(p.get("book"))
        if a is None or p.get("status") == DESK.REMOVED:
            continue
        if p.get("status") == "CLOSED":
            net = float(p.get("realized_pnl") or 0.0)
            a["closed_net"] += net
            a["fees"] += float(p.get("fees") or 0.0)
            if p.get("exit_reason") != "roll":
                a["trades"] += 1
                a["wins"] += 1 if net > 0 else 0
            day = p.get("closed_on") or _day(p.get("closed_at"))
            if day:
                a["by_day"][day] = a["by_day"].get(day, 0.0) + net
            if day == today:
                a["today_net"] += net
                a["today_trades"] += 1 if p.get("exit_reason") != "roll" else 0
        else:
            a["open"] += 1
            a["unrealized"] += float(p.get("unrealized_pnl") or 0.0)
            a["deployed"] += float(p.get("entry_price") or 0.0) * int(p.get("qty") or 0)
    began = {i: ((await meta_coll.find_one({"_id": i})) or {}).get("started_at") for i in ("desk", *WAVES.values(), TEN.WAVE, "wave|yt")}
    rows, tot = [], {"start": 0.0, "equity": 0.0, "net_pnl": 0.0, "unrealized": 0.0, "today_net": 0.0, "trades": 0,
                     "wins": 0, "open": 0, "fees": 0.0}
    for b in BOOKS:
        a = acc[b.id]
        equity = START_CASH + a["closed_net"] + a["unrealized"]
        rows.append({
            "book": b.id, "name": b.name, "group": b.group, "source": b.source, "family": b.family, "src_key": b.src_key,
            "spec": {k: (list(x) if isinstance(x, tuple) else x) for k, x in b.spec.items()},
            "start_cash": START_CASH, "lots": int(b.spec.get("lots", LOTS)), "equity": round(equity, 2),
            "started_at": _iso(began[TEN.WAVE if b.strategy == TEN.KEY else "wave|yt" if b.strategy == "YT" else WAVES.get(b.strategy, "desk")]),
            "cash": round(START_CASH + a["closed_net"] - a["deployed"], 2), "net_pnl": round(a["closed_net"], 2),
            "unrealized": round(a["unrealized"], 2), "return_pct": round((equity / START_CASH - 1) * 100, 2),
            "trades": a["trades"], "wins": a["wins"],
            "win_rate": round(100 * a["wins"] / a["trades"], 1) if a["trades"] else None, "fees": round(a["fees"], 2),
            "days": len(a["by_day"]), "today_net": round(a["today_net"], 2), "today_trades": a["today_trades"],
            "open": a["open"], "by_day": [{"date": d, "pnl": round(x, 2)} for d, x in sorted(a["by_day"].items())],
        })
        tot["start"] += START_CASH
        tot["equity"] += equity
        for k, src in (("net_pnl", "closed_net"), ("unrealized", "unrealized"), ("today_net", "today_net"),
                       ("trades", "trades"), ("wins", "wins"), ("open", "open"), ("fees", "fees")):
            tot[k] += a[src]
    for k in ("equity", "net_pnl", "unrealized", "today_net", "fees", "start"):
        tot[k] = round(tot[k], 2)
    tot["return_pct"] = round((tot["equity"] / tot["start"] - 1) * 100, 2) if tot["start"] else None
    tot["win_rate"] = round(100 * tot["wins"] / tot["trades"], 1) if tot["trades"] else None
    start = datetime.combine(LE._ist().date(), datetime.min.time(), LE.IST).astimezone(timezone.utc)
    decisions = []
    async for d in state_coll.find({"at": {"$gte": start}}).sort("at", 1).limit(800):
        decisions.append({"at": _iso(d.get("at")), "book": d.get("book"), "name": d.get("name"),
                          "decision": d.get("decision"), "src_key": d.get("src_key"), "src_sym": d.get("src_sym"),
                          "tradingsymbol": d.get("tradingsymbol"), "price": d.get("price")})
    facts = []
    async for f in meta_coll.find({"day": today, "under": {"$in": list(STEP)}}):
        facts.append({k: f.get(k) for k in ("under", "prev_day", "pc", "rng", "open", "gap", "exp0", "exp1")})
    from app.services import market_calendar
    now = LE._ist()
    return {
        "desk": {"paper_only": True, "enabled": ENABLED, "start_cash": START_CASH, "lots": LOTS, "tick_s": TICK_S,
                 "books": len(BOOKS), "session": list(SESSION), "copy_window_min": int(COPY_WINDOW_S // 60),
                 "in_session": bool(market_calendar.is_trading_day(now) and SESSION[0] <= now.strftime("%H:%M") <= SESSION[1]),
                 "last_tick": _iso(_last["at"]), "last_notes": _last["notes"], "desk_sync": _iso(DESK.last["at"]),
                 "started_at": _iso(began["desk"])},
        "groups": GROUPS, "totals": tot, "books": rows, "decisions": decisions, "facts": facts,
        "open_positions": await positions("OPEN", limit=500),
    }
