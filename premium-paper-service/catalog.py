"""Every paper account: one per strategy, Rs 10 lakh each, trading the variant and markets the research chose.

The chosen variants are copied from the studies' results (backend/research/*/results/summary.json): each was picked
on development + validation data before the hold-out was opened. They are frozen here and must never be re-tuned on
paper results. A strategy on several markets trades them all from its one account.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from btc200.rows import ROWS as _YV_ROWS
from btc_youtube_rows import BEST50 as _BYT_BEST, CHANGED as _BYT_CHANGED, NAMES as _BYT_NAMES, TAUGHT as _BYT_TAUGHT
from gold_futures_rows import NAMES as _GF_NAMES, ROWS as _GF_ROWS, WINNERS as _GF_WINNERS
from gold_tuned_rows import NAMES as _TUNED_NAMES, ROWS as _TUNED_ROWS, TEN as _TUNED_TEN

BB, YT, VW = "booming_bulls", "youtube_top20", "vwap"


@dataclass(frozen=True)
class Money:
    """How a position is sized in this market."""
    group: str                  # the cycle that runs it: index, stocks, global, daily
    ccy: str = "INR"
    risk_pct: float = 0.01      # of current equity
    margin: float = 0.05        # fraction of notional held as margin
    lot: int = 0                # whole lots (0 = use step)
    step: float = 1.0           # smallest size
    notional_cap: float = 0.0   # fraction of equity one position may reach (0 = no cap beyond margin)
    max_open: int = 0           # pools of many stocks: positions open at once (first come, ties to the more liquid)
    overnight: bool = False
    fixed_inr: float = 0.0      # a fixed rupee amount per buy (accumulation) instead of risk sizing
    notional_pct: float = 0.0   # a fixed share of equity as each position's value instead of risk sizing (ACCOUNT_MONEY)
    value_inr: float = 0.0      # every position worth this many rupees while the account has money, nothing reinvested (GOLD20)
    controls_inr: float = 0.0   # every bought option controls this many rupees of its underlying, nothing reinvested (BOV's -10X)


# 5x INTRADAY LEVERAGE (2026-11-16, the owner: "if the account and the strategies are in Indian equity intraday, do
# the same" as the Intraday Stocks accounts). An NSE intraday position (the stock pools: every one closes by the end
# of the session) may be worth up to 5 x its slot - 1.25 of equity across 4 slots, it was 0.25 (1x) - and blocks 20%
# of its value as margin, so the 4 slots together can use the whole account as margin: buying power 5 x equity, and
# the ledger never lets the margin of everything open pass the money. The 0.25%-of-equity risk rule still sizes every
# trade; leverage lifts the value cap it used to hit (77% of the pools' trades at 1x). P&L is the per-unit result on
# the quantity held. The ledger re-states every account from its first trade, so the record is at 5x too. The daily
# pool (NSED, held overnight = delivery, full value), index futures (12%) and options (premium paid) keep their own.
MIS_LEVERAGE = 5.0
NSE_POOL = dict(group="stocks", risk_pct=0.0025, margin=1.0 / MIS_LEVERAGE, step=1, notional_cap=MIS_LEVERAGE / 4, max_open=4)
MONEY = {
    "NIFTY": Money("index", margin=0.12, lot=65),
    "BANKNIFTY": Money("index", margin=0.12, lot=30),
    "XAUUSD": Money("global", "USD", step=1.0),
    "EURUSD": Money("global", "USD", step=1000.0),
    "GBPUSD": Money("global", "USD", step=1000.0),
    "NAS100": Money("global", "USD", step=0.1),
    "AAPL": Money("global", "USD", margin=0.20, step=1.0),
    "SPX500_D": Money("daily", "USD", step=0.1, overnight=True),
    "NAS100_D": Money("daily", "USD", step=0.1, overnight=True),
    "NIFTY_D": Money("daily", margin=0.12, lot=65, overnight=True),
    "NSE15": Money(**NSE_POOL),
    "NSE5": Money(**NSE_POOL),
    "NSED": Money("daily", risk_pct=0.01, margin=1.0, step=1, notional_cap=0.10, max_open=10, overnight=True),
    "VWAP": Money(**NSE_POOL),
}
ONE_LOT_MAX_RISK = 0.05         # a lot-sized market still takes 1 lot when that risks at most 5% of equity
LABEL = {"NIFTY": "Nifty", "BANKNIFTY": "Bank Nifty", "XAUUSD": "Gold (Delta XAUTUSD)", "EURUSD": "EUR/USD", "GBPUSD": "GBP/USD",
         "NAS100": "Nasdaq 100", "AAPL": "Apple", "SPX500_D": "S&P 500 daily", "NAS100_D": "Nasdaq 100 daily",
         "NIFTY_D": "Nifty daily", "NSE15": "NSE stocks 15m", "NSE5": "NSE stocks 5m", "NSED": "NSE stocks daily",
         "VWAP": "NSE stocks 5m"}


@dataclass(frozen=True)
class Account:
    id: str
    source: str
    name: str
    channel: str
    books: tuple = field(default_factory=tuple)      # (market, variant)


def _a(id_, source, name, channel, *books):
    return Account(id_, source, name, channel, tuple(books))


_BBC = "Booming Bulls"
ACCOUNTS: list[Account] = [
    _a("VWAP-A", VW, "Original A: VWAP retest", _BBC, ("VWAP", "A")),
    _a("VWAP-B", VW, "Original B: sweep to VWAP", _BBC, ("VWAP", "B")),
    _a("VWAP-U1", VW, "U1: in-play retest", "Upgrade of the VWAP video", ("VWAP", "U1")),
    _a("VWAP-U2", VW, "U2: trend ride", "Upgrade of the VWAP video", ("VWAP", "U2")),
    _a("VWAP-U3", VW, "U3: capitulation reversal", "Upgrade of the VWAP video", ("VWAP", "U3")),
    _a("VWAP-U4", VW, "U4: first-hour trend", "Upgrade of the VWAP video", ("VWAP", "U4")),

    _a("BB-01", BB, "Previous-day high/low: breakout, trap, gap fill, retest", _BBC, ("NIFTY", "R1")),
    _a("BB-02", BB, "15-minute opening-range breakout, 5-minute close", _BBC, ("NIFTY", "S2")),
    _a("BB-03", BB, "Nifty + Bank Nifty synchronised level break", _BBC, ("NIFTY", "V0")),
    _a("BB-04", BB, "Zone trap with RSI divergence (15m)", _BBC, ("NIFTY", "R1")),
    _a("BB-05", BB, "SMC structure break into an order block", _BBC, ("BANKNIFTY", "S1")),
    _a("BB-06", BB, "Gap day + first candle through the 15m 200 MA", _BBC, ("NIFTY", "V0")),
    _a("BB-07", BB, "Liquidity sweep of previous-day high/low", _BBC, ("XAUUSD", "S1"), ("NAS100", "V0")),
    _a("BB-08", BB, "Previous-day high/low trap after 10:00 IST", _BBC, ("XAUUSD", "V0"), ("EURUSD", "S3"), ("GBPUSD", "S3")),
    _a("BB-09", BB, "Value-area (volume profile) trap", _BBC, ("XAUUSD", "R2")),
    _a("BB-10", BB, "Gold 11:30-12:30 IST range sweep", _BBC, ("XAUUSD", "V0")),
    _a("BB-11", BB, "Forex 10:00 IST range trap", _BBC, ("EURUSD", "S1"), ("GBPUSD", "R1"), ("XAUUSD", "R1")),
    _a("BB-12", BB, "400 EMA trap (15m)", _BBC, ("XAUUSD", "V0")),
    _a("BB-13", BB, "'Prop-firm' inside-body breakout", _BBC, ("NAS100", "R1"), ("XAUUSD", "R1")),
    _a("BB-14", BB, "Inside candle with the poke filter", _BBC, ("NAS100", "R1")),
    _a("BB-15", BB, "Apple opening-range trap", _BBC, ("AAPL", "V0")),
    _a("BB-16", BB, "Retracement-zone (Fibonacci 50-61.8%) sweep", _BBC, ("XAUUSD", "S2")),
    _a("BB-17", BB, "Order-block 50% trap", _BBC, ("XAUUSD", "S1"), ("EURUSD", "S1")),
    _a("BB-18", BB, "15m 200 EMA breakout-retest", _BBC, ("EURUSD", "S1"), ("GBPUSD", "S1")),

    _a("YT-01", YT, "5 EMA alert candle", "Power of Stocks; Pushkar Raj Thakur", ("NIFTY", "S1"), ("BANKNIFTY", "S1")),
    _a("YT-02", YT, "Market-structure pullback, ATR stop", "The Trading Channel", ("EURUSD", "R1"), ("GBPUSD", "V0")),
    _a("YT-03", YT, "50 MA double bottom / top", "The Trading Channel", ("EURUSD", "R1"), ("GBPUSD", "V0")),
    _a("YT-04", YT, "ICT Silver Bullet", "The Inner Circle Trader", ("EURUSD", "V0"), ("NAS100", "V0")),
    _a("YT-05", YT, "ICT Judas Swing", "The Inner Circle Trader", ("EURUSD", "R1"), ("GBPUSD", "V0")),
    _a("YT-06", YT, "ICT OTE 62% retracement", "The Inner Circle Trader", ("EURUSD", "V0")),
    _a("YT-07", YT, "Connors RSI(10) pullback", "Rayner Teo", ("SPX500_D", "V0"), ("NAS100_D", "V0"), ("NIFTY_D", "V0")),
    _a("YT-08", YT, "Inside candle (15m)", "Power of Stocks", ("NIFTY", "R1"), ("BANKNIFTY", "R1"), ("NSE15", "V0")),
    _a("YT-09", YT, "Traffic light candle pair", "Power of Stocks", ("NIFTY", "S1"), ("BANKNIFTY", "V0")),
    _a("YT-10", YT, "Gap + shooting star / hammer first candle", "Ghanshyam Tech", ("NIFTY", "S1"), ("BANKNIFTY", "V0")),
    _a("YT-11", YT, "Momentum loss into a swing level", "Wysetrade", ("EURUSD", "R1"), ("GBPUSD", "R1"), ("XAUUSD", "R1")),
    _a("YT-12a", YT, "44 SMA bullish candle (daily)", "Siddharth Bhanushali", ("NSED", "R1")),
    _a("YT-12b", YT, "44 SMA + big green opening candle (15m)", "Siddharth Bhanushali", ("NSE15", "V0")),
    _a("YT-13", YT, "Daily bear / bull trap", "Siddharth Bhanushali", ("NSED", "V0"), ("NIFTY_D", "V0")),
    _a("YT-14", YT, "MA fan + engulfing / three-line strike, RSI 50", "The Moving Average", ("EURUSD", "R1"), ("GBPUSD", "V0"), ("XAUUSD", "R1")),
    _a("YT-15", YT, "MA alignment + Williams fractal, 10 pips", "The Moving Average", ("EURUSD", "V0"), ("GBPUSD", "V0")),
    _a("YT-16", YT, "MA pullback + engulfing / pin bar, 1:2", "Adam Khoo", ("EURUSD", "V0"), ("GBPUSD", "V0"), ("SPX500_D", "V0"), ("NAS100_D", "V0")),
    _a("YT-17", YT, "Breakout, pullback, continuation", "Wealth Secret", ("NIFTY", "V0"), ("BANKNIFTY", "R1")),
    _a("YT-18", YT, "Heikin-Ashi colour change + RSI 50", "The Secret Mindset", ("EURUSD", "S1"), ("GBPUSD", "S1"), ("XAUUSD", "S1")),
    _a("YT-19", YT, "Supertrend(10,3) at 09:20 (futures proxy)", "Elearnmarkets / Vishal Mehta", ("NIFTY", "V0"), ("BANKNIFTY", "V0")),
    _a("YT-20", YT, "3-EMA 1-minute scalp", "The Secret Mindset", ("EURUSD", "V0"), ("GBPUSD", "V0")),
    _a("YT-21", YT, "Bollinger 2.5 SD range fade", "The Secret Mindset", ("EURUSD", "V0"), ("GBPUSD", "V0")),
    _a("YT-22", YT, "Heikin-Ashi pair + Stochastic RSI 20/80", "Nitin Bhatia", ("NIFTY", "V0"), ("BANKNIFTY", "V0"), ("NSE15", "V0")),
    _a("YT-23", YT, "Vortex crossover outside congestion", "Nitin Bhatia", ("NIFTY", "V0"), ("NSE15", "V0")),
    _a("YT-24", YT, "5-8-13 EMA ribbon", "Nitin Bhatia", ("NIFTY", "V0"), ("BANKNIFTY", "V0"), ("NSE15", "V0")),
    _a("YT-25", YT, "RSI 70/30 reversal", "Super Trader Lakshya", ("NSE15", "V0")),
    _a("YT-26", YT, "5-minute ORB on gappers with VWAP (proxy)", "Bear Bull Traders", ("NSE5", "V0")),
    _a("YT-27", YT, "Camarilla R3/S3 fade, R4/S4 breakout", "Bear Bull Traders", ("NIFTY", "V0"), ("BANKNIFTY", "V0"), ("NAS100", "V0")),
]
# The Booming Bulls "Crypto Trading" playlist (PLHqOiFE9RQj8): rules written from the videos
# (backend/research/crypto_playlist_2026_11), not backtested; paper trading is their first test. The previous-day sweep
# of the same playlist already trades as BB-07, and the premium/discount filter is part of CP-17 and CP-18.
CP = "crypto_playlist"
MONEY["BTCUSD"] = Money("global", "USD", margin=0.10, step=0.001)        # Delta contracts of 0.001 BTC; 10x, the video's beginner leverage
MONEY["BTC_SPOT"] = Money("daily", "USD", margin=1.0, step=0.000001, fixed_inr=25_000.0, overnight=True)
LABEL["BTCUSD"] = "Bitcoin"
LABEL["BTC_SPOT"] = "Bitcoin spot"
_CPC = "Booming Bulls (Crypto Trading playlist)"
for _sid, _name, _mkts in (
    ("CP-01", "Trend pullback at the 5th point", ("BTCUSD", "XAUUSD")),
    ("CP-02", "Power-candle breakout of the last swing", ("BTCUSD", "XAUUSD")),
    ("CP-03", "Range ping-pong and range breakout", ("BTCUSD", "XAUUSD")),
    ("CP-04", "Trend-line rejection", ("BTCUSD",)),
    ("CP-05", "Turning-point zones (3 touches)", ("XAUUSD",)),
    ("CP-06", "Triple top / triple bottom", ("XAUUSD",)),
    ("CP-07", "Head and shoulders / inverted", ("XAUUSD",)),
    ("CP-08", "Flag and pole", ("XAUUSD",)),
    ("CP-09", "Trap of a swing level", ("XAUUSD",)),
    ("CP-10", "Retest of a broken level", ("XAUUSD",)),
    ("CP-12", "Current-day high/low sweep", ("XAUUSD",)),
    ("CP-13", "15m order block entered on a 5m FVG", ("XAUUSD",)),
    ("CP-14", "Order-flow absorption", ("BTCUSD",)),
    ("CP-15", "Delta-filtered morning / evening star", ("BTCUSD",)),
    ("CP-16", "ICT previous-day / week high-low sweep", ("XAUUSD",)),
    ("CP-17", "Fair value gap, third touch", ("XAUUSD",)),
    ("CP-18", "Order block at its 50%", ("XAUUSD",)),
    ("CP-20", "Inverse fair value gap", ("XAUUSD",)),
    ("CP-21", "Breaker block", ("XAUUSD",)),
    ("CP-22", "CISD after a liquidity sweep", ("XAUUSD",)),
    ("CP-23", "Inducement", ("XAUUSD",)),
    ("CP-24", "SMT divergence", ("XAUUSD", "EURUSD")),
    ("CP-25", "Optimal trade entry (0.705-0.79)", ("XAUUSD",)),
    ("CP-26", "Turtle soup", ("XAUUSD",)),
    ("CP-27", "Unicorn model", ("XAUUSD",)),
    ("CP-28", "Silver bullet (19:30-20:30 IST)", ("XAUUSD",)),
):
    ACCOUNTS.append(_a(_sid, CP, _name, _CPC, *[(_m, "V0") for _m in _mkts]))
ACCOUNTS.append(_a("CP-29", CP, "Fear & Greed accumulation", _CPC, ("BTC_SPOT", "V0")))
# Booming Bulls' liquidity-sweep video (backend/research/liquidity_sweep_2026_11), written as the app's strategy
# bb_liquidity_sweep (D9), plus its 22 one-change versions and three of the study's research-only runs. All were
# pre-registered and backtested; none passed. The variant is the study's version id, and liquidity_sweep.py runs the
# app's own strategy classes.
LS = "liquidity_sweep"
_LSC = "Booming Bulls (Liquidity Sweep video)"
for _sid, _name, _mkt, _ver in (
    ("LS-00", "Original (D9): sweep a level, close back inside", "NIFTY", "v00"),
    ("LS-01", "Levels: previous-day high/low only", "NIFTY", "v01"),
    ("LS-02", "Levels: previous-day close only", "NIFTY", "v02"),
    ("LS-03", "Levels: equal highs/lows only", "NIFTY", "v03"),
    ("LS-04", "Levels: 1-hour swings only", "NIFTY", "v04"),
    ("LS-05", "Levels: plus round numbers", "NIFTY", "v05"),
    ("LS-06", "Wick sweeps only", "NIFTY", "v06"),
    ("LS-07", "Strong rejection candle", "NIFTY", "v07"),
    ("LS-08", "Next-candle confirmation", "NIFTY", "v08"),
    ("LS-09", "Retest-and-reject entry", "NIFTY", "v09"),
    ("LS-10", "Market-structure shift entry", "NIFTY", "v10"),
    ("LS-11", "Target 1:1", "NIFTY", "v11"),
    ("LS-12", "Target 1:3", "NIFTY", "v12"),
    ("LS-13", "Breakeven at +1R", "NIFTY", "v13"),
    ("LS-14", "Target: the opposite liquidity", "NIFTY", "v14"),
    ("LS-15", "No target: stop or 15:15", "NIFTY", "v15"),
    ("LS-16", "200-EMA side filter", "NIFTY", "v16"),
    ("LS-17", "Big sweeps only", "NIFTY", "v17"),
    ("LS-18", "Morning only", "NIFTY", "v18"),
    ("LS-19", "Afternoon only", "NIFTY", "v19"),
    ("LS-20", "One trade a day", "NIFTY", "v20"),
    ("LS-21", "Breakout and retest (the video's other entry)", "NIFTY", "v21"),
    ("LS-22", "Full video: sweeps and breakout-retests", "NIFTY", "v22"),
    ("LS-R1", "Original on 15-minute candles", "NIFTY", "r1"),
    ("LS-R2", "Original on 3-minute candles", "NIFTY", "r2"),
    ("LS-R3", "Original on Bank Nifty", "BANKNIFTY", "r3"),
):
    ACCOUNTS.append(_a(_sid, LS, _name, _LSC, (_mkt, _ver)))
# Booming Bulls' "Sniper Headshot Entry" video (jvzd7UPlb5Y) on bitcoin, written as exact rules (sniper.py;
# backend/research/sniper_headshot_2026_11/RULES.md) with four one-change upgrades. Not backtested: they trade bitcoin
# on Delta's live prices from settings.SH_START_T, and paper trading is their first test.
SH = "sniper_headshot"
_SHC = "Booming Bulls (Sniper Headshot Entry video)"
for _sid, _name in (
    ("SH-00", "Sniper headshot entry: the video's rules"),
    ("SH-01", "Upgrade: enter on the reclaim of the swept level"),
    ("SH-02", "Upgrade: Delta order-flow confirmation"),
    ("SH-03", "Upgrade: 1-hour 50-EMA trend filter"),
    ("SH-04", "Upgrade: built to pay Delta's costs (1-hour bars)"),
):
    ACCOUNTS.append(_a(_sid, SH, _name, _SHC, ("BTCUSD", "V0")))
# Eleven YouTube channels (backend/research/youtube_channels11_2026_11): 103 strategies written as exact rules from the
# videos (analyses/<channel>.md; specs/RULES.md), checked for look-ahead, not backtested. They trade from
# settings.YC_START_T, flat at the start; paper trading is their first test. Conor Kenny's videos gave no testable rule.
YC = "youtube_channels11"
YC_CHANNELS = {
    "neerajjoshi": "Neeraj Joshi", "thetradinggeek": "Brad Goh (The Trading Geek)", "tanishagarg101": "Tanisha Garg",
    "thetagainers": "Theta Gainers", "stockburnerofficial": "Stock Burner", "pushkarrajthakurofficial": "Pushkar Raj Thakur",
    "iitiantrader": "IITian Trader", "thetraderoomsss": "The Trade Room (Mayank Raj)", "coachsagarsinha": "Sagar Sinha",
    "sayacrypto": "saya crypto",
}
# PR-12's ladder holds legs of 10% of the account: on gold that is a fraction of an ounce, so its book trades Delta's
# XAUTUSD at the exchange's own contract size (0.001 XAUT) instead of the gold books' whole ounces. Same gold data.
MONEY["XAUTUSD"] = Money("global", "USD", step=0.001)
LABEL["XAUTUSD"] = "Gold (Delta XAUTUSD, 0.001 contracts)"
YC_BOOK_MARKET = {"XAUTUSD": "XAUUSD"}         # a book market -> the market its strategy's rules were written for
YC_STRATEGIES = (
    ('NJ-01', '9:20 VWAP + EMA 7 first-candle breakout', 'neerajjoshi', ('NSE5',)),
    ('NJ-02', "Pivot points with a narrow CPR, trade the open's side", 'neerajjoshi', ('NSE5', 'NIFTY',)),
    ('NJ-03', 'EMA 9 + ADX above 25 and rising', 'neerajjoshi', ('NIFTY',)),
    ('NJ-04', 'EMA 10 failed-pullback breakout (Anant Ladha)', 'neerajjoshi', ('NIFTY',)),
    ('NJ-05', 'EMA 50/100 + Stochastic scalp, 1 minute', 'neerajjoshi', ('BANKNIFTY',)),
    ('NJ-06', 'Bollinger squeeze breakout', 'neerajjoshi', ('NSE15',)),
    ('NJ-07', 'Bollinger band turn + MACD cross + volume', 'neerajjoshi', ('NSE5',)),
    ('NJ-08', 'RSI 50 + EMA 14 cross', 'neerajjoshi', ('NIFTY',)),
    ('NJ-09', 'MACD signal-line cross', 'neerajjoshi', ('NIFTY',)),
    ('NJ-10', 'Heikin Ashi doji turn', 'neerajjoshi', ('NIFTY',)),
    ('NJ-11', 'Renko 1-back / 2-back continuation', 'neerajjoshi', ('NIFTY',)),
    ('NJ-12', 'PVT cross of its EMA 20', 'neerajjoshi', ('NSE5',)),
    ('NJ-13', 'Hammer after a fall, with volume', 'neerajjoshi', ('NSE15',)),
    ('NJ-14', 'Supertrend 21/1 flip with RSI and its average', 'neerajjoshi', ('NSE5',)),
    ('NJ-15', 'Three-touch level breakout with volume', 'neerajjoshi', ('NSE5',)),
    ('NJ-16', 'Double bottom / double top neckline break', 'neerajjoshi', ('BANKNIFTY',)),
    ('NJ-17', 'Day Sniper: gap, limit at the first 15-minute close', 'neerajjoshi', ('NSE15',)),
    ('NJ-18', 'Gap of 0.3% + first 15-minute range breakout', 'neerajjoshi', ('NSE15',)),
    ('NJ-19', 'EMA 50/200 golden cross with volume, daily', 'neerajjoshi', ('NSED',)),
    ('NJ-20', '200-DMA cross candidates from the top 100 by turnover', 'neerajjoshi', ('NSE5',)),
    ('NJ-21', 'EMA 5/20 cross scalp, 10-minute time stop', 'neerajjoshi', ('NIFTY',)),
    ('NJ-22', 'MACD + Stochastic 50 + Parabolic SAR', 'neerajjoshi', ('BANKNIFTY',)),
    ('NJ-23', 'Harami with a confirmation candle', 'neerajjoshi', ('NIFTY',)),
    ('NJ-24', 'Ascending triangle breakout, daily', 'neerajjoshi', ('NSED',)),
    ('NJ-25', 'BTST momentum basket', 'neerajjoshi', ('NSED',)),
    ('NJ-26', 'EMA 50 cross on Heikin Ashi with volume and RSI', 'neerajjoshi', ('NSED',)),
    ('NJ-46', 'EMA 10/20 cross with a Marubozu candle (Anant Ladha)', 'neerajjoshi', ('NSED',)),
    ('NJ-27', '20-candle channel breakout with EMA 200 and ATR stops, 4 hours', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-28', 'Fibonacci OTE: a 0.618 tap with an FVG', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-29', 'Order block retest with a 5-minute CISD', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-30', 'Fair value gap 50% limit entry', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-31', '4-hour swing sweep + 5-minute engulfing', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-32', 'Candle range theory 2.0', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-33', 'BTC/ETH SMT divergence', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-34', 'Hidden breakeven liquidity re-entry', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-35', 'Manipulation model at the New York open', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-36', 'The two-hour New York range sweep', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-37', 'The New York open fair value gap', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-38', 'Golden-hour 15-minute range breakout', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-39', 'Long-wick rejection at a 1-hour support or resistance', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-40', 'Ichimoku triple confirmation, 1 hour', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-41', 'Richard Dennis zone breakout, 4 hours', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-42', 'EMA 200 + double-tested level + MACD cross', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-43', 'Williams Alligator pullback to the teeth', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-44', '4-hour fractal sweep, entered on the close back inside', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-45', 'Two-candle turn level breakout', 'neerajjoshi', ('BTCUSD',)),
    ('NJ-47', 'Smoothed Heikin Ashi retest, 1:3', 'neerajjoshi', ('BTCUSD',)),
    ('TG-01', 'Failed breakout: trade the trap', 'tanishagarg101', ('NIFTY',)),
    ('TG-02', 'RSI 21 roof (60) and floor (40) break', 'tanishagarg101', ('NIFTY',)),
    ('TG-03', 'Candle outside the Bollinger Band, back inside', 'tanishagarg101', ('NIFTY',)),
    ('TG-04', 'Engulfing of several candles, daily swing', 'tanishagarg101', ('NSED',)),
    ('TG-05', 'EMA 20 cross with a held pullback candle, 1:4', 'tanishagarg101', ('BTCUSD',)),
    ('TG-06', 'Gann special numbers: the nearer level pulls the next session', 'tanishagarg101', ('NIFTY',)),
    ('IT-01', 'BankNifty first 5-minute candle theory', 'iitiantrader', ('BANKNIFTY',)),
    ('IT-02', 'The room strategy: EMA 45 trend, EMA 9/11 entry, a second lot one room away', 'iitiantrader', ('BTCUSD',)),
    ('TR-01', 'EMA 9/15 scalp on three entry candles', 'thetraderoomsss', ('BANKNIFTY',)),
    ('SS-01', 'Bollinger Band + Heikin Ashi alert candle, daily (Kushal Varshney)', 'coachsagarsinha', ('NIFTY_D',)),
    ('SS-02', "EMA 5/13 cross at the previous day's high or low", 'coachsagarsinha', ('BTCUSD',)),
    ('SS-03', 'Lowest-volume opposite candle (Kushal Varshney)', 'coachsagarsinha', ('NSE5',)),
    ('SS-04', 'The same 5-minute candle every day (Power of Stocks)', 'coachsagarsinha', ('BANKNIFTY',)),
    ('SS-05', 'BTST: Heikin Ashi close vs the real close at 15:15 (Kushal Varshney)', 'coachsagarsinha', ('NIFTY',)),
    ('SS-06', 'EMA 30/50/100 stacked, enter at EMA 30 (Priyank)', 'coachsagarsinha', ('BTCUSD',)),
    ('SY-01', 'Higher-timeframe structure, 1-hour trend break entered on 15 minutes', 'sayacrypto', ('BTCUSD',)),
    ('BG-01', 'Gold: 1-hour structure, 15-minute sweep at the point of interest', 'thetradinggeek', ('XAUUSD',)),
    ('BG-02', 'The liquidation candle scalp, 2R', 'thetradinggeek', ('XAUUSD',)),
    ('BG-03', '1-minute scalp: 15-minute point of interest, 1-minute sweep zone retest', 'thetradinggeek', ('XAUUSD',)),
    ('BG-04', 'Asia range sweep at the London open', 'thetradinggeek', ('GBPUSD',)),
    ('BG-05', 'Gold supply/demand zone with an EMA 8 cross and an engulfing', 'thetradinggeek', ('XAUUSD',)),
    ('BG-06', 'EMA 8/14 cross with an engulfing candle', 'thetradinggeek', ('NAS100',)),
    ('BG-07', 'Silver bullet, his golden-bullet version', 'thetradinggeek', ('NAS100',)),
    ('BG-08', 'Candle range theory on 15 minutes', 'thetradinggeek', ('XAUUSD',)),
    ('BG-09', 'Break and retest with a confirmation candle, 1:3', 'thetradinggeek', ('EURUSD',)),
    ('BG-10', 'Consolidation breakout on a momentum candle', 'thetradinggeek', ('EURUSD',)),
    ('PR-01', 'Brahmastra: Supertrend (20, 2) + MACD + VWAP', 'pushkarrajthakurofficial', ('NSE5',)),
    ('PR-02', '9:20 opening range: wait for the retest, 1:3', 'pushkarrajthakurofficial', ('BANKNIFTY',)),
    ('PR-03', '9:20 gap against the trend, opposite first candle', 'pushkarrajthakurofficial', ('BANKNIFTY',)),
    ('PR-04', 'The third 5-minute candle, exit at 15:00', 'pushkarrajthakurofficial', ('NIFTY',)),
    ('PR-05', "Ghanshyam Tech's window strategy", 'pushkarrajthakurofficial', ('BANKNIFTY',)),
    ('PR-06', "Ghanshyam Yadav's 2:20 candle", 'pushkarrajthakurofficial', ('BANKNIFTY',)),
    ('PR-07', "Ghanshyam Yadav's Fibonacci 0.71 buy", 'pushkarrajthakurofficial', ('BANKNIFTY',)),
    ('PR-08', 'Pivot points: sell the rally to the pivot', 'pushkarrajthakurofficial', ('NSE5',)),
    ('PR-09', 'Golden crossover: EMA 10 / 30 on 3 minutes', 'pushkarrajthakurofficial', ('NIFTY',)),
    ('PR-10', 'RSI divergence with a close-line trigger', 'pushkarrajthakurofficial', ('NIFTY',)),
    ('PR-11', "52-week-high stocks bought on a pullback to the Alligator's teeth", 'pushkarrajthakurofficial', ('NSED',)),
    ('PR-12', 'Gold: 4-hour Supertrend ladder with counter-scalps', 'pushkarrajthakurofficial', ('XAUTUSD',)),
    ('PR-13', 'Bitcoin: the same ladder with a 10% take-profit', 'pushkarrajthakurofficial', ('BTCUSD',)),
    ('SB-01', '9/20 EMA: ride the trend from the first pullback', 'stockburnerofficial', ('NSE5',)),
    ('SB-02', '9/20 EMA rejected pullback, 15 minutes', 'stockburnerofficial', ('BTCUSD',)),
    ('SB-03', '9 EMA rejection scalp', 'stockburnerofficial', ('NIFTY',)),
    ('SB-04', '200 EMA retest with a confirmation candle', 'stockburnerofficial', ('BTCUSD',)),
    ('SB-05', 'The first 5-minute candle breakout, one trade a day', 'stockburnerofficial', ('NIFTY',)),
    ('SB-06', 'Gold liquidity sweep at a tested level, pause-candle or rejection trigger', 'stockburnerofficial', ('XAUUSD',)),
    ('SB-07', 'Pre-breakout: buy under a tested resistance while the lows rise', 'stockburnerofficial', ('BTCUSD',)),
    ('SB-08', 'Bollinger Band breakout on 1-hour bitcoin, 2% stop, 5% target', 'stockburnerofficial', ('BTCUSD',)),
    ('TH-01', 'Bitcoin 6 PM session: anchored VWAP + EMA 25, the N pattern', 'thetagainers', ('BTCUSD',)),
    ('TH-02', 'Standard pivots R1 / S1 with a fast Supertrend (7, 3)', 'thetagainers', ('NIFTY',)),
    ('TH-03', 'Renko + Ichimoku dual system, gold', 'thetagainers', ('XAUUSD',)),
    ('TH-04', 'Renko + Ichimoku dual system, bitcoin', 'thetagainers', ('BTCUSD',)),
    ('TH-05', 'EMA 50/200 trend, pullback to EMA 50 with RSI 40-55', 'thetagainers', ('BTCUSD',)),
    ('TH-06', 'Bitcoin 07:15-07:30 IST range breakout, stop at mid-range', 'thetagainers', ('BTCUSD',)),
    ('TH-07', 'Three-way confirmation on 30 minutes', 'thetagainers', ('BTCUSD',)),
    ('TH-08', 'EMA 288 trend, Supertrend signal, base break, swing trail', 'thetagainers', ('BTCUSD',)),
    ('TH-09', 'Darvas box at 52-week highs', 'thetagainers', ('NSED',)),
)
for _sid, _name, _ch, _mkts in YC_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC, _name, YC_CHANNELS[_ch], *[(_m, "V0") for _m in _mkts]))
# Twenty more YouTube channels (backend/research/youtube_channels20_2026_11): 90 strategies written as exact rules from
# the videos (analyses/<channel>.md; specs/RULES.md), checked for look-ahead and backtested with costs
# (results/backtest.json); each is version v1. They trade from settings.YC2_START_T, flat at the start, on real market
# data with simulated orders only. Gold trades Delta's XAUTUSD at its 0.001 contract size, bitcoin Delta's BTCUSD, ether
# Delta's ETHUSD (0.01 contracts). Indian option strategies trade the index (or the stock) as a proxy: the desk has no
# intraday option premiums. Blocked strategies (incomplete rules, or data the desk lacks) have no account.
YC2 = "youtube_channels20"
YC_SOURCES = (YC, YC2)
MONEY["ETHUSD"] = Money("global", "USD", margin=0.10, step=0.01)       # Delta ETHUSD contracts of 0.01 ETH
LABEL["ETHUSD"] = "Ether (Delta ETHUSD)"
YC2_BOOK_MARKET = {"XAUUSD": "XAUTUSD"}       # the market the rules were written for -> the desk's book market
YC2_CHANNELS = {
    'dhanhq': 'Dhan',
    'abhishekxtrades': 'AbhishekXTrades',
    'upsurgeclub': 'Upsurge Club',
    'deltaexchange': 'Delta Exchange',
    'tradewithpat': 'Trade with Pat',
    'datatraders': 'Data Trader',
    'tradinglabofficial': 'TradingLab',
    'officialjesserogers': 'Jesse Rogers (Casper Trading)',
    'devanshrai': 'Devansh Rai',
    'stockinvestmentacademy': 'Stock Investment Academy (Amar Bhatia)',
    'thetradingschooltrafi': 'The Trading School',
    'holdwithpriyank': 'HOLD with Priyank',
    'tradingrush': 'TRADING RUSH',
    'tradbuilder': 'TradBuilder',
    'protradingschool6692': 'Pro Trading School',
    'transparentfxacademy': 'Transparent Fx Academy',
    'tradingdata1': 'Trading Data',
    'vijaythakkar': 'Vijay Thakkar (MastersInOne)',
    'faizsmcfx': 'Faiz SMC',
    'mulhamtrading': 'Mulham Trading',
}
YC2_STRATEGIES = (
    ('DH-01', 'VWAP pullback with an engulfing turn after a sweep', 'dhanhq', ('NIFTY',)),
    ('DH-02', '9:20 top movers: VWAP pullback, inside bar, engulfing break', 'dhanhq', ('NSE5',)),
    ('DH-03', '3-minute Heikin Ashi pullback scalp with EMA 100', 'dhanhq', ('NIFTY',)),
    ('DH-04', 'First 30 minutes range: break, pullback, confirmation', 'dhanhq', ('NIFTY',)),
    ('DH-05', '9:15-9:20 opening range breakout, RSI 55, rising ADX, Supertrend trail', 'dhanhq', ('NSE5',)),
    ('DH-06', '9:20 BYR: buy the 9:20 high of a 1-4% gainer, +0.65%', 'dhanhq', ('NSE5',)),
    ('DH-07', 'Supertrend + Fisher Transform near zero + rising ADX (option buying, index proxy)', 'dhanhq', ('NIFTY',)),
    ('DH-08', '1-minute box breakout with OCO stop orders', 'dhanhq', ('NIFTY',)),
    ('AX-01', 'EMA 5/20 cross, break of the counter candle within 3 bars', 'abhishekxtrades', ('NIFTY', 'BANKNIFTY')),
    ('AX-02', "Previous-day high/low bias, close through the counter candle's open (option buying, index proxy)", 'abhishekxtrades', ('NIFTY',)),
    ('AX-03', '9:30-10:00 range break, fixed 25-point scalp', 'abhishekxtrades', ('NIFTY',)),
    ('AX-04', 'All-touch candle (EMA 5/9/15 + SMA 20) before 10:00, 1:1, one reversal (options, index proxy)', 'abhishekxtrades', ('NIFTY',)),
    ('AX-05', 'CPR relationship bias, touch and close, 1:2, one reversal', 'abhishekxtrades', ('NIFTY',)),
    ('AX-06', 'Bitcoin 20-20 EMA (15-minute and 1-hour EMA 20)', 'abhishekxtrades', ('BTCUSD',)),
    ('AB-01', "Gap day: next day's 5-minute close through the gap day's far side", 'stockinvestmentacademy', ('NSE5',)),
    ('AB-02', 'First two 15-minute candles one colour, the second beyond VWAP', 'stockinvestmentacademy', ('NSE15',)),
    ('AB-03', 'EMA 9/21 cross + healthy confirmation candle (15-minute)', 'stockinvestmentacademy', ('NSE15',)),
    ('AB-04', '1-hour close 0.5% above the EMA 50 (BTST / swing)', 'stockinvestmentacademy', ('NSE5',)),
    ('AB-06', 'EMA 9/15 cross + confirmation candle, Bank Nifty agreeing (options, index proxy)', 'stockinvestmentacademy', ('NIFTY',)),
    ('TS-01', 'First 1-hour candle wick zones: break or reject, 5-minute confirmation', 'thetradingschooltrafi', ('NIFTY', 'BANKNIFTY')),
    ('TS-02', 'First 1-hour range sweep fade on 1-hour candles', 'thetradingschooltrafi', ('NIFTY', 'BANKNIFTY')),
    ('TS-03', 'Two-day squeeze breakout on volume (stocks)', 'thetradingschooltrafi', ('NSE15',)),
    ('TS-04', 'Gold: previous-day wick zones, 15-minute sweep and close-through', 'thetradingschooltrafi', ('XAUUSD',)),
    ('TS-05', 'Bitcoin 1-minute Fibonacci 0.5-0.786 pullback, 1:1', 'thetradingschooltrafi', ('BTCUSD',)),
    ('PV-02', "EMA 21 continuation: buy the down-close candle's high", 'holdwithpriyank', ('NIFTY', 'NSE5')),
    ('PV-03', 'RSI divergence, enter on the close through the middle swing', 'holdwithpriyank', ('NIFTY',)),
    ('PV-04', 'No-bias SMC scalp: daily levels, two 1-hour candles, 15-minute sweep and break', 'holdwithpriyank', ('BTCUSD',)),
    ('UP-01', 'The 9:15 open-price cross, out by 9:30 (options, index proxy)', 'upsurgeclub', ('NIFTY', 'BANKNIFTY')),
    ('UP-02', 'Gap trap: first hour back across VWAP, fade the VWAP retest (stock options, stock proxy)', 'upsurgeclub', ('NSE5',)),
    ('UP-03', '15-minute ADX curve: ADX rising through the DI lines', 'upsurgeclub', ('NSE15',)),
    ('UP-04', 'Daily Heikin Ashi side, EMA 200 band, Squeeze turning light, Supertrend (5, 1) (options, index proxy)', 'upsurgeclub', ('NIFTY',)),
    ('UP-05', '0.9% stretch from the 20 average, then EMA 20/50 cross back', 'upsurgeclub', ('NIFTY',)),
    ('UP-06', 'Band-and-oscillator reversal scalp (stated approximation of a private indicator)', 'upsurgeclub', ('NIFTY',)),
    ('VT-01', '33 EMA band on 9 minutes + RSI 55/45 + VWAP (option buying, index proxy)', 'vijaythakkar', ('NIFTY', 'BANKNIFTY')),
    ('VT-02', 'Weekly Supertrend (10, 3) king-candle breakout (stocks)', 'vijaythakkar', ('NSED',)),
    ('VT-03', 'Rule-based swing: above EMA 20/50/200, 50-day breakout, 9 EMA exit', 'vijaythakkar', ('NSED',)),
    ('TB-01', '15-minute two-colour pair breakdown, short only, 1:3', 'tradbuilder', ('NIFTY',)),
    ('TB-02', 'Range of the 2nd and 3rd 5-minute candles, reverse once, hold to the close (index proxy)', 'tradbuilder', ('NIFTY',)),
    ('TB-04', 'Nifty daily EMA 9/20 cross, long only', 'tradbuilder', ('NIFTY_D',)),
    ('DE-01', 'EMA 9/30 cross with a strong candle, 3-minute', 'deltaexchange', ('BTCUSD',)),
    ('DE-02', 'EMA 20/50/100 stack + Williams fractal, 1-minute, 4-hour side', 'deltaexchange', ('BTCUSD',)),
    ('DE-03', 'Neela Peela: EMA 57/111 first retest, 1/3/5-minute agreement', 'deltaexchange', ('BTCUSD',)),
    ('DE-04', 'Gold 4-hour Supertrend (10, 4), long only, 30% add on a 40-bar breakout', 'deltaexchange', ('XAUUSD',)),
    ('DE-07', 'The 7:30 PM IST bitcoin candle in the 4-hour trend, 1:1', 'deltaexchange', ('BTCUSD',)),
    ('TP-01', 'Gold range + impulsive FVG + discount + EMA 200 (5-minute)', 'tradewithpat', ('XAUUSD',)),
    ('TP-01H', 'Gold range + impulsive FVG + discount + EMA 200 (1-hour)', 'tradewithpat', ('XAUUSD',)),
    ('TP-02', 'Gold sweep of a tested level + minor trend-line break, EMA 200 side', 'tradewithpat', ('XAUUSD',)),
    ('TP-03', 'Asian range, London push, New York reversal on the 9:30 displacement ORB', 'tradewithpat', ('XAUUSD', 'BTCUSD')),
    ('TP-04', 'New York 15-minute ORB, limit at edge / midline / far side by impulse', 'tradewithpat', ('XAUUSD', 'BTCUSD')),
    ('TP-05', '9:30 displacement ORB without the session filter', 'tradewithpat', ('XAUUSD', 'BTCUSD')),
    ('DT-01', 'MACD cross in the EMA 100 trend, swing stop, 1.5R (1-hour)', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('DT-02', 'MACD + Parabolic SAR + EMA 200, stop at the dot, 1:1 (30-minute)', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('DT-03', 'Stochastic oversold, RSI 50, MACD cross, 1.5R (30-minute)', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('DT-04', 'Bitcoin daily Ichimoku lead lines, long only', 'datatraders', ('BTCUSD',)),
    ('DT-05', '15-minute Chaikin Money Flow side + MACD cross, 1.5R', 'datatraders', ('BTCUSD',)),
    ('DT-06', 'First New York 4-hour range fakeout fade, 2R', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('DT-07', 'SLC: 4-hour structure, fresh 5-minute zone, stochastic hook, 2R', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('DT-08', 'Manipulation: swing sweep + inverse FVG, 2R', 'datatraders', ('BTCUSD', 'XAUUSD')),
    ('TL-01', 'MACD cross beyond zero in the EMA 200 trend, stop past the EMA 200, 1.5R', 'tradinglabofficial', ('BTCUSD', 'XAUUSD')),
    ('TL-02', 'Bollinger (30, 2) + RSI (13) mean reversion to the middle band', 'tradinglabofficial', ('BTCUSD', 'XAUUSD')),
    ('TL-03', 'DEMA 200 + Supertrend (12, 3), exit on the opposite signal', 'tradinglabofficial', ('BTCUSD',)),
    ('TL-04', 'EMA 200 + RSI 50 + engulfing, stop two candles, 2R', 'tradinglabofficial', ('BTCUSD', 'XAUUSD')),
    ('JR-01', 'First Candle Rule: 9:30-9:45 range, FVG limit, candle-1 stop, 2R', 'officialjesserogers', ('BTCUSD', 'XAUUSD')),
    ('JR-02', 'First Candle Value: value-area failure fade (bitcoin volume)', 'officialjesserogers', ('BTCUSD',)),
    ('JR-03', '9:30-9:35 range, 1-minute FVG break, market entry, 2R', 'officialjesserogers', ('BTCUSD', 'XAUUSD')),
    ('JR-04', '9:30-9:35 range, retest close outside, stop at the midpoint, 2R', 'officialjesserogers', ('BTCUSD', 'XAUUSD')),
    ('JR-05', '9:30-9:35 range, 1-minute FVG pullback + engulfing, 3R', 'officialjesserogers', ('BTCUSD', 'XAUUSD')),
    ('DR-01', 'EMA 200 side + counter-trend-line breakout, 1:2 (15-minute)', 'devanshrai', ('BTCUSD', 'XAUUSD')),
    ('DR-02', 'Gold 1-minute EMA 200 reclaim with the 15-minute side, 1:2', 'devanshrai', ('XAUUSD', 'BTCUSD')),
    ('DR-03', '5 EMA untouched candle, close beyond it, 1:2 (bitcoin 15-minute)', 'devanshrai', ('BTCUSD',)),
    ('DR-04', 'Ether: 2% 15-minute momentum candle, then 1-minute trend-line breaks', 'devanshrai', ('ETHUSD',)),
    ('RU-01', 'MACD crossover beyond zero in the EMA 200 trend, swing stop, 1.5R (1-hour)', 'tradingrush', ('BTCUSD', 'XAUUSD')),
    ('RU-02', 'Stochastic below 20, then a MACD cross, 1.5R (30-minute)', 'tradingrush', ('BTCUSD', 'XAUUSD')),
    ('RU-03', 'Opposite RSI: RSI through 70/30 with ADX 25 in the EMA 200 trend, 1.5R', 'tradingrush', ('BTCUSD', 'XAUUSD')),
    ('RU-04', 'Williams fractal breakout in the 200 MA trend, 1.5R', 'tradingrush', ('BTCUSD', 'XAUUSD')),
    ('PT-01', 'Gold stop hunt at a tested level with the 1-hour trend, 2R', 'protradingschool6692', ('XAUUSD',)),
    ('PT-02', 'Gold RSI divergence + engulfing with the 1-hour trend, 2R', 'protradingschool6692', ('XAUUSD',)),
    ('PT-03', 'Sweep and flip: Asian range swept at the London open (15-minute)', 'protradingschool6692', ('XAUUSD', 'BTCUSD')),
    ('PT-04', '4-hour inside-bar breakout in the trend, 2R', 'protradingschool6692', ('BTCUSD', 'XAUUSD')),
    ('TF-01', 'Fibonacci confluence continuation, -0.272 target (15-minute)', 'transparentfxacademy', ('XAUUSD', 'BTCUSD')),
    ('TD-01', '9/20 EMA cross at a tested level with trend and discount, 1.5R', 'tradingdata1', ('XAUUSD', 'BTCUSD')),
    ('TD-02', '9/15 EMA cross filtered by the SMI (7, 2, 2)', 'tradingdata1', ('XAUUSD', 'BTCUSD')),
    ('TD-03', 'UT Bot pair + Schaff Trend Cycle, 2R (15-minute)', 'tradingdata1', ('BTCUSD', 'XAUUSD')),
    ('TD-04', 'UT Bot + linear-regression candles trend ride (1-hour)', 'tradingdata1', ('BTCUSD', 'XAUUSD')),
    ('TD-05', 'ADX/DI with a 200 EMA retest, 2R (15-minute)', 'tradingdata1', ('XAUUSD', 'BTCUSD')),
    ('FZ-01', 'Gold 8 PM / 9 PM New York Midas model (15-minute sweep, 1-minute shift)', 'faizsmcfx', ('XAUUSD',)),
    ('FZ-02', 'Gold London first FVG inversion (15-minute)', 'faizsmcfx', ('XAUUSD',)),
    ('MH-01', 'Gold 8 PM New York hourly candle: reversal or continuation', 'mulhamtrading', ('XAUUSD',)),
    ('MH-02', '15-minute fake-out with a 1-minute flip entry', 'mulhamtrading', ('XAUUSD', 'BTCUSD')),
    ('MH-03', 'Asian liquidity sweep into a PD array, 1-minute FVG entry', 'mulhamtrading', ('XAUUSD', 'BTCUSD')),
)
for _sid, _name, _ch, _mkts in YC2_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC2, _name, YC2_CHANNELS[_ch], *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# The channel-shortlist study (backend/research/youtube_shortlist_2026_11): the owner's three pasted lists of YouTube
# channels, each distinct method written as exact rules from its video (cards/<video>.txt) and checked for look-ahead
# and fills; each is version v1. They trade from settings.YC3_START_T, flat at the start, on real market data with
# simulated orders only, Rs 10 lakh each. Gold trades Delta's XAUTUSD; option-buying videos trade the index as a proxy;
# FX, Nasdaq and index rows carry no real volume, so their VWAP is time-weighted.
YC3 = "youtube_shortlist"
YC_SOURCES = YC_SOURCES + (YC3,)
YC3_STRATEGIES = (
    ('DF-02', 'RSI(14) back through 30/70 on 5 minutes, swing stop with a points filter, VWAP then 200 EMA', 'Definedge', ('NIFTY', 'BANKNIFTY')),
    ('PW-01', 'Previous close\'s last swing (or last-three-candle range) break, no gap entries, 1:1 (index proxy)', 'POWER OF STOCKS', ('NIFTY', 'BANKNIFTY')),
    ('DH-09', 'BB Trend (100, 250) side + fresh MACD (48, 104, 36) cross, part at a fixed target, EMA 5/15 trail', 'Dhan', ('NIFTY', 'BANKNIFTY')),
    ('DH-10', '9:15-9:30 opening range edges + Hull MA colour flips, one minute', 'Dhan', ('NIFTY', 'BANKNIFTY')),
    ('CK-01', 'Connors RSI (3, 2, 100) 80/20 signals in the direction of RSI(14) above 60 / below 40, 5 minutes', 'Trading Chanakya', ('NIFTY', 'BANKNIFTY')),
    ('EC-01', 'Supertrend signals only at pivot support or on a resistance break, Heikin Ashi candles', 'Equity2Commodity', ('NIFTY', 'BANKNIFTY')),
    ('PC-01', 'Trending day, pin bar at a sloping 20 MA, candle stop, quick exit', 'Pivot Call (Vikram Prabhu)', ('NIFTY', 'BANKNIFTY')),
    ('PC-02', 'Rejection candle at the previous day\'s high or low, next-candle exit', 'Pivot Call (Vikram Prabhu)', ('NIFTY', 'BANKNIFTY')),
    ('PC-03', 'Wide CPR: reversal candle at the central pivot after a fall into it, next-candle exit', 'Pivot Call (Vikram Prabhu)', ('NIFTY', 'BANKNIFTY')),
    ('TW-01', '15-minute opening range breakout on a volume expansion, VWAP side, session-low stop', 'Trade With Trend (Raunak A)', ('NSE15',)),
    ('DF-01', 'Ten strongest movers on Nifty\'s side, Point & Figure double-top buy / double-bottom sell', 'Definedge', ('NSE5',)),
    ('VB-01', 'High-activity stock, first 15-minute high/low break on 5 minutes before 2 PM, entry-candle stop', 'Vivek Bajaj', ('NSE5',)),
    ('VB-02', 'Session VWAP and 15-minute Supertrend agreeing', 'Vivek Bajaj', ('NSE15',)),
    ('DH-11', '15-minute Bollinger Band exhaustion + RSI 70/30, first opposite candle, 1% target', 'Dhan', ('NSE15',)),
    ('CK-02', 'Previous-day high/low break with a 0.5% buffer, day-extreme stop, 2R target, out at 3 PM (high-beta)', 'Trading Chanakya', ('NSE5',)),
    ('EC-02', '9:15 candle on 2x closing volume: big candle side, second candle closes beyond it, 2R', 'Equity2Commodity', ('NSE15',)),
    ('TW-02', 'Strong gap out of a range with RSI holding 40 (bullish range), range-low stop, long only on daily bars', 'Trade With Trend (Raunak A)', ('NSED',)),
    ('MV-02', 'Regular RSI divergence 3-10 bars apart, confirmation candle, target the middle swing, RR at least 1:3', 'Malkansview', ('NSED',)),
    ('OF-01', 'Williams %R (10) bullish divergence with RSI below 30 on daily candles', 'Optimus Futures', ('NSED',)),
    ('CC-01', 'Clean double close through a level (failed flip), limit at the level, thrust-candle stop', 'CryptoCred', ('BTCUSD', 'EURUSD', 'GBPUSD')),
    ('BN-01', 'EMA 20/50/100 fanned trend, retest of EMA 20/50 with engulfing or pin bar + Stoch RSI cross, 2-3R', 'The Birb Nest', ('BTCUSD',)),
    ('TC-01', '4-hour breakout, dirty retest back into the pattern, 15-minute break of the retest', 'Tradeciety', ('EURUSD', 'GBPUSD', 'BTCUSD')),
    ('TC-02', 'Trend day, Asian grind back into the daily pivot, London-open 5-minute breakout to S1/R1', 'Tradeciety', ('EURUSD', 'GBPUSD')),
    ('UK-01', 'First one-minute candle bracket at the cash open, out at the close of minute five', 'UKspreadbetting', ('NAS100',)),
    ('UK-02', 'Biggest VWAP excursion in 3 days, first VWAP test outside the first/last hour, 1/3 stop, 3:1', 'UKspreadbetting', ('NAS100', 'BTCUSD')),
    ('AF-01', 'Early drive away from VWAP (gap day), buy the first VWAP test that holds, exit at a new high', 'Axia Futures', ('NAS100',)),
    ('MA-01', 'One-minute impulse that breaks structure, limit at the 0.618, stop past the origin, target the impulse end', 'The Moving Average', ('EURUSD', 'GBPUSD')),
    ('RU-05', 'RSI through 70 (30) with Supertrend agreeing, Supertrend stop, 1.5R', 'TRADING RUSH', ('BTCUSD', 'XAUUSD')),
    ('RU-06', 'Zero-lag MACD cross below/above zero in the 200 EMA trend, pullback stop, 1.5R', 'TRADING RUSH', ('BTCUSD', 'XAUUSD')),
    ('NK-01', 'Close outside the Bollinger Band (20, 2), stop at the middle line, 2R (1-hour)', 'TraderNick', ('EURUSD', 'GBPUSD')),
    ('KA-01', 'Break of the previous hour/day high or low after a staircase approach, two closes, swing stop, 1R', 'Koroush AK', ('BTCUSD',)),
    # the second batch (13 Nov 2026: the cards read after the first deploy); trades from settings.YC3B_START_T
    ('MC-01', 'Supertrend (7, 3) stop and reverse on 5 minutes', 'Marketcalls', ('NIFTY', 'BANKNIFTY')),
    ('MC-02', 'Zero-lag EMA (20) vs EMA (20) cross on 15 minutes, stop and reverse, 1 ATR stop', 'Marketcalls', ('NIFTY', 'BANKNIFTY')),
    ('AO-01', 'CCI (20) beyond -100/+100, then a divergence, close back over the EMA 9, 1:1 (one minute)', 'Angel One', ('NIFTY', 'BANKNIFTY')),
    ('KT-01', '200 EMA band (high/close/low) dip, close back outside + fresh MACD cross, break of the candle, 2R', 'Kotak Securities (Stockshaala)', ('NIFTY', 'BANKNIFTY')),
    ('KG-01', 'Weekly + daily CPR side, R1 + previous-day-high break, midpoint stop, R1-R2 midpoint then R2', 'CPR by KGS', ('NIFTY', 'BANKNIFTY')),
    ('KG-02', 'Trend reversal CPR: open on the wrong side of a descending (ascending) CPR, fade to it or break it', 'CPR by KGS', ('NIFTY', 'BANKNIFTY')),
    ('AO-02', 'First 5-minute candle full breakout, stop at its far side, out on a close through the EMA 9 (stocks)', 'Angel One', ('NSE5',)),
    ('CR-02', 'VWAP bounce / rejection after an hour clear of the VWAP, stop entry past the touch candle, 2R', 'Carmine Rosato', ('NSE5',)),
    ('QC-03', 'Gap down beyond -3 standard deviations of the last hour\'s closes: buy the open, out at 10:00', 'QuantConnect', ('NSE5',)),
    ('CT-03', 'Close above the daily VWAP and the day\'s open = long (below both = short), 1.5 ATR trailing stop', 'CodeTrading', ('NSE15', 'BTCUSD')),
    ('KS-01', 'SMA 30/40/50/60 tangled, close above the 20-day high, 20-day-low stop, 2R, 30 days (daily, long)', 'Kunal Saraogi', ('NSED',)),
    ('DE-09', 'Heikin Ashi candle entirely beyond the smoothed MA (5): stop entry at its far end, out on a colour turn', 'Delta Exchange', ('BTCUSD',)),
    ('CT-02', 'VWAP bounce: 15 bodies on one side of the VWAP, a candle within 0.2% of it, 0.8 ATR stop, 2.5R', 'CodeTrading', ('BTCUSD',)),
    ('CT-01', 'VWAP trend (15 bodies one side) + close outside the Bollinger band (14, 2) + RSI (16) 45/55, 1.5R', 'CodeTrading', ('EURUSD', 'GBPUSD')),
    ('SK-01', 'Exhaustive four-candle leg past the previous impulse\'s level, limit back at the level with the 20 MA, 2R', '2ndSkies Trading', ('XAUUSD',)),
    ('CH-01', 'Trend-day VWAP retest after a one-minute reclaim, 2R, two-bar trailing stop', 'Chart Champions', ('NAS100',)),
    ('CH-02', '15-minute opening range break on a one-minute close with the VWAP side and slope, 1.5 x range target', 'Chart Champions', ('NAS100',)),
    ('QC-01', '30-minute opening range breakout, far-side stop, out at 13:30 New York (Nasdaq proxy for Tesla)', 'QuantConnect', ('NAS100',)),
    ('CV-01', '15-minute opening range stop orders both sides (OCO), 10-point stop and target', 'Cove Trader', ('NAS100',)),
    ('KR-01', 'Open in range and in value: fade a hold at the previous value-area edge back to the naked POC', 'Aaron Korbs', ('NAS100',)),
    ('TN-02', '15-minute opening range double break: reclaim on the VWAP side, target the far edge', 'Trading Nut', ('NAS100',)),
    ('AC-02', 'Day type from the 3-minute range vs the VWAP; VWAP 1-3 SD bands + RSI 70/30 fades and trend pullbacks', 'Anthony Crudele', ('NAS100',)),
    ('CR-01', 'Drop, base, rally on one-minute candles in a 30-minute uptrend: limit at the base top, 3R (long)', 'Carmine Rosato', ('NAS100',)),
    # the third batch (13 Nov 2026: the cards read after the second deploy); trades from settings.YC3C_START_T
    ('FY-01', 'VWAP flow shift: price on one side of the VWAP (14), Chaikin oscillator (3, 10) crossing zero, EMA 10 exit', 'Fyers', ('NIFTY',)),
    ('FY-02', '11:00-11:15 range breakout on one-minute Nifty, first close beyond, far-side stop, out at 15:24', 'Fyers', ('NIFTY',)),
    ('AO-03', 'EMA 9/21 cross, a steep 9 EMA, pullback touching it, break of a bullish candle, candle stop, 1:2', 'Angel One', ('NIFTY', 'BANKNIFTY')),
    ('US-01', 'CCI (200) above 100 with a Supertrend (10, 2) trailing stop, 150 points (long)', 'Upsurge Club', ('BANKNIFTY',)),
    ('US-02', 'Pivot levels of each 15-minute candle: below its pivot sell at R1 (stop R2, target S1), mirror for buys', 'Upsurge Club', ('NIFTY', 'BANKNIFTY')),
    ('KS-02', 'EMA 10 / EMA 13 cross on 15 minutes, stop and reverse', 'Kunal Saraogi', ('NIFTY', 'BANKNIFTY')),
    ('VV-01', 'Heikin Ashi doji, then an open = high (low) candle, break of its low (high), 0.25% stop, HA trail', 'Vibhor Varshney', ('NIFTY', 'BANKNIFTY')),
    ('VV-02', '09:15 five-minute candle on the VWAP side, VWAP crosses with a follow-up candle, Supertrend agreeing, 1:1', 'Vibhor Varshney', ('NIFTY', 'BANKNIFTY')),
    ('BJ-01', '5 EMA vs 200 EMA side, the cross and each close back over the 5 EMA of lows (highs) with RSI 40-50', 'Bharat Jhunjhunwala', ('NIFTY', 'BANKNIFTY')),
    ('KT-02', 'VWAP pullback on the lowest volume after a run away from it, break of that candle, half at 1R, swing trail', 'Kotak Securities (Stockshaala)', ('NSE5',)),
    ('BJ-02', 'One-hour middle-band side, 15-minute band pullback, five-minute strong close on 1.5x volume, 2R', 'Bharat Jhunjhunwala', ('NSE5',)),
    ('CD-01', '05:30 IST VWAP reclaim: 20 EMA vs VWAP side, engulfing or star at the VWAP, pattern stop, 2R', 'CoinDCX', ('BTCUSD',)),
    ('DE-10', 'Session VWAP bounce, rejection and break-and-retest on five minutes, no flat VWAP, 2R', 'Delta Exchange', ('BTCUSD',)),
    ('CD-02', '200 EMA side and slope, pullback touching the EMA, engulfing close, 2R (one minute, Asia session)', 'CoinDCX', ('XAUUSD',)),
    ('RT-01', 'Above the 200-day MA, close below the lower Bollinger Band (20, 2.5), buy limit 3% lower, RSI(2) exit', 'Rayner Teo', ('NSED',)),
    # the fourth batch (13 Nov 2026: the cards read after the third deploy); trades from settings.YC3D_START_T
    ('BT-01', 'Fade a cash-open gap smaller than 40% of the 5-day ATR to the prior close, stop 30% of the ATR', 'Better System Trader (Scott Andrews)', ('NAS100', 'NIFTY', 'BANKNIFTY')),
    ('PL-01', 'First five minutes\' colour at 09:35 New York, stop at the range\'s far end, 10R, out at 15:58', 'Part Time Larry', ('NAS100',)),
    ('LT-01', 'Two-minute close beyond 70.5% of the regular-hours gap, played for the full fill, stop at the gap\'s 50%', 'LumiTraders', ('NAS100',)),
    ('ET-01', 'Quad rotation (stochastics 9-3, 14-3, 40-4, 60-10) + 9-3 divergence super signal, pattern-low stop, 2R', 'Desire To TRADE (John Kurisko)', ('NAS100',)),
    ('ET-02', '20-20 flag: 60-10 above 80, 9-3 back to 20 over the 20 EMA (bear flag under the 200 EMA), 1R', 'Desire To TRADE (John Kurisko)', ('NAS100',)),
    ('MB-01', 'MACD (3, 9, 5) consolidation at zero, expansion, re-cross on the trend side, dip stop, opposite-cross exit', 'SMB Capital', ('NAS100',)),
    ('BR-01', 'Two consecutive strong trend bars (Always In): stop entry a tick beyond, scalp half a bar (two minutes)', 'Al Brooks (Brooks Trading Course)', ('NAS100',)),
    ('CI-21', 'EMA 5 / 20 cross candle broken (five minutes), stop at its other end, 2R or a close back through EMA 5', 'Trader Chitra', ('NIFTY', 'BANKNIFTY')),
    ('CI-22', '3-minute close back over (under) the 21 EMA beyond S3 / previous-day low (R3 / high), next-level target', 'Trader Chitra', ('NIFTY', 'BANKNIFTY')),
    ('SP-02', 'Heikin Ashi flat-bottomed candle above the 20 SMA, RSI over 50, one-hour HA side, out on an SMA close', 'StockPro (Dr Seema Jain)', ('NIFTY', 'BANKNIFTY')),
    ('FP-01', 'Spot touches the daily pivot, R1 or S1: 60-point OCO bracket (ATM option proxy), 1:1, one a day', 'FessorPro', ('NIFTY', 'BANKNIFTY')),
    ('TM-01', 'Daily open gap up after a downtrend: buy at 15:15, target the gap day\'s high plus the prior range', 'TradeSmart', ('NIFTY', 'BANKNIFTY')),
    ('QI-02', 'Overnight gap beyond 0.25 SD of 40 sessions: trade its side from 09:20 to the close (stock pool)', 'QuantInsti', ('NSE5',)),
    ('QI-01', 'Daily close crossing above the upper Bollinger Band (20, 2), out on a close below the middle band', 'QuantInsti', ('NSED',)),
    ('MS-01', 'Close above the 200-day SMA and below the 10-day SMA, out above the 10-day SMA or at -10% (long)', 'The Art of Trading (Matthew Slabosz)', ('NSED',)),
    ('AV-01', 'The first UTC hour\'s direction held to the end of the day (bitcoin; the presenter\'s own null result)', 'Algovibes', ('BTCUSD',)),
    ('FS-01', 'RSI (14) beyond 70/30, then a close back through the 9 EMA, swing stop, 1.5R', 'ForexSignals TV', ('EURUSD', 'GBPUSD', 'BTCUSD')),
    ('TT-01', 'Three tests of a support above the 50 EMA, green close above the EMA, stop under the lowest test, 1.6R', 'The Trading Channel (Steven Hart)', ('EURUSD', 'GBPUSD')),
    ('TD-11', 'First pullback to the previous session\'s point of control after price moves away, 1:1 at 15% of ADR', 'Trader Dale', ('EURUSD', 'GBPUSD', 'BTCUSD')),
    ('TD-12', 'Week-anchored VWAP: the first pullback after 12 closes away from it, 1:1 at 15% of the daily range', 'Trader Dale', ('EURUSD', 'GBPUSD', 'BTCUSD')),
    ('DX-01', 'Limit at 70% of a structure-breaking impulse, stop at 100%, half at 38.2% with break-even, rest at 10%', 'Doyle Exchange', ('XAUUSD', 'EURUSD', 'GBPUSD')),
    # the fifth batch (14 Nov 2026: the owner's fourth list, crypto and gold); trades from settings.YC3E_START_T
    ('NK-02', 'Daily gold: SMA 20 over SMA 50 and RSI (7) at 30 or below (mirror), 10-day-low stop trailed to new swing lows', 'TraderNick', ('XAUUSD',)),
    ('RT-02', '4-hour bitcoin: close above the Bollinger Band (200, 4) over the 300-bar average, out under the (200, 0.5)', 'Rayner Teo', ('BTCUSD',)),
    ('TT-02', 'Daily break of the highest high above the 50 EMA, a 4-hour candle combination at the broken level, 2R', 'The Trading Channel (Steven Hart)', ('BTCUSD', 'XAUUSD')),
    ('TC-04', '5-minute EMA 100 trend, a close outside the opposite Bollinger Band (20, 1) back inside within 3 bars, 3R', 'Tradeciety', ('XAUUSD', 'BTCUSD', 'ETHUSD')),
    ('BX-01', 'First green Heikin Ashi candle with MFI (14) at 20 or below, out on the first red one after MFI 80 (long only)', 'Bitcoin Trading Challenge', ('BTCUSD', 'ETHUSD')),
    ('BX-02', 'TradingView Pivot Reversal (4, 2) on 1-hour bars: stop orders at the latest pivots, stop and reverse', 'Bitcoin Trading Challenge', ('BTCUSD', 'ETHUSD')),
    ('CB-01', '1-hour swing trend, a 5-minute structure shift after a retrace to a new swing, half at 1R, rest at 2R', 'Crypto Banter', ('BTCUSD', 'ETHUSD')),
    ('VS-02', '4-hour gold: SMA 9 over EMA 20 confirmed by the next close, 2 ATR stop trailed at EMA 20 - 1 ATR (long only)', 'VasilyTrader', ('XAUUSD',)),
    ('VS-03', 'Gold weekend gap of 0.15% or more: a 1-hour close beyond the 6-bar box toward it, target last week\'s close', 'VasilyTrader', ('XAUUSD',)),
    ('FL-02', 'Williams Alligator: the 5-minute candle clear of all three lines and engulfing, with the 1-hour EMA 50, 1R', 'Forex Trading Lions', ('XAUUSD', 'BTCUSD', 'ETHUSD')),
    # the sixth batch (14 Nov 2026: the owner's ten extra crypto channels); trades from settings.YC3F_START_T
    ('DD-01', 'Over-extended RSI: RSI (14) crossing above 70 with the SSL trend and the TDFI, 1% stop, half at 1%, rest at 2%', 'Trading with DaviddTech', ('BTCUSD', 'ETHUSD')),
    ('DD-02', 'EMA 50/200 trend, a larger-than-average 1-minute MACD histogram pullback, 0.7% target and stop, VWAP side', 'Trading with DaviddTech', ('BTCUSD', 'ETHUSD')),
    ('DD-03', 'Hull MA cross with the Awesome Oscillator and CMF above zero, T3 (300) and TDFI filters, 3 ATR stop, 1.3R', 'Trading with DaviddTech', ('BTCUSD', 'ETHUSD')),
    ('DD-04', 'Bollinger 1-2-3: above the upper band, under the lower, rejected at the middle, break of the 1-3 line, 1.5R', 'Trading with DaviddTech', ('BTCUSD', 'ETHUSD')),
    ('TL-06', 'Range breakout confirmed by a momentum candle, stop past the level, half at 1.5R, rest on the Chandelier flip', 'TradingLab', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    # the seventh batch (14 Nov 2026: the owner's channels 61-70); trades from settings.YC3G_START_T
    ('TQ-01', 'Heikin Ashi RSI oscillator back to zero, then the first candle with the EMA 200 trend, swing stop, 2R', 'Trade Pro', ('BTCUSD', 'ETHUSD')),
    ('TQ-02', 'EMA 50 / 200 cross, the first touch of the EMA 50 and a candle back beyond it, 2 ATR stop, 1.5R', 'Trade Pro', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('TQ-03', 'Supertrend (7, 5) with a MACD (8, 21, 3) cross on the far side of zero, 2.5 ATR trailing stop, 4R', 'Trade Pro', ('BTCUSD', 'ETHUSD')),
    ('JO-01', 'Ichimoku edge to edge: a close inside the cloud from one side targets the other edge', 'Josh Olszewicz', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('SA-01', 'ADX above 50 with the DI trend and Williams %R at an extreme, stop at the SMA 50, target the 30-bar extreme', 'Algo-trading with Saleh', ('BTCUSD', 'ETHUSD')),
    ('SA-02', 'KAMA trend on 15 minutes and 4 hours, ADX over 50, choppiness under 50, narrow bands, 2.5 ATR, 10-bar wait', 'Algo-trading with Saleh', ('BTCUSD', 'ETHUSD')),
    ('SA-03', 'Alligator trend on 30 minutes and 4 hours, ADX over 30, CMO beyond 20, Stochastic RSI pullback, 2 ATR', 'Algo-trading with Saleh', ('BTCUSD', 'ETHUSD')),
    ('BV-01', 'Williams Alligator side and a close beyond the last fractal, fractal trailing stop, out under the teeth', 'Brave New Coin (Josh Olszewicz)', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    # the eighth batch (14-15 Nov 2026: the owner's ranks 11-20 crypto channels); trades from settings.YC3H_START_T
    ('CG-03', 'Back burner, 5 minutes: the first RSI (14) close under 30 after a new 30-day high, half at 1R, 3R or 3 hours', 'The Chart Guys', ('BTCUSD', 'ETHUSD')),
    ('CG-04', 'Back burner, 4 hours: the first RSI (14) under 30 after a new 90-day high, daily close over its EMA 50, 1R/3R', 'The Chart Guys', ('BTCUSD',)),
    ('CG-05', 'Stair step: 10+ higher lows (lower highs) in a row, stop entry at the last candle, daily EMA 12 side, 1R/3R', 'The Chart Guys', ('BTCUSD', 'ETHUSD')),
    ('TC-05', 'Daily Bollinger (20, 2.5) spike and snap-back, next day\'s 15-minute engulfing candle with the EMA 50 trail', 'Tradeciety', ('EURUSD', 'GBPUSD', 'BTCUSD', 'XAUUSD')),
    ('TC-08', 'Daily fakeout: a new 20-day high (low), a close back past the prior day\'s low (high), next open, 2R', 'Tradeciety', ('EURUSD', 'GBPUSD', 'BTCUSD', 'XAUUSD')),
    ('TC-10', '15-minute pullback against the 4-hour EMA 50 with an RSI (14) divergence, a strong close through, 2R', 'Tradeciety', ('EURUSD', 'GBPUSD', 'BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('TC-11', 'RSI (14) divergence at a lower low (higher high), a close beyond the high (low) between the swings, 2R', 'Tradeciety', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('TC-13', 'Central pivot rejection with the pivot trend: a pin at the daily pivot, a strong candle away, S1/S2 target', 'Tradeciety', ('EURUSD', 'GBPUSD', 'BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('MN-05', 'Ichimoku cloud breakout with the lagging span above the cloud (4 hours, long), 3% target, out back inside', 'Moonin Papa (Aaron Dishner)', ('BTCUSD', 'ETHUSD')),
    ('TK-06', 'Bollinger squeeze with an OBV divergence at the band, a close beyond the other band, middle-band stop, 2R', 'Tom Crown', ('BTCUSD', 'ETHUSD')),
    ('TK-07', 'Stochastic (14, 3, 3) divergence in the EMA 50/200 trend, %K back out of the zone, limit at the retest, 2R', 'Tom Crown', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('TK-08', 'Daily Stochastic RSI %K/%D cross with the daily EMA 50 side, two-ATR stop, out on the opposite cross', 'Tom Crown', ('BTCUSD', 'XAUUSD')),
    ('PL-03', 'Supertrend (ATR 7, factor 3) daily bot, long only: buy the flip up, sell the flip down', 'Part Time Larry', ('BTCUSD', 'ETHUSD')),
    ('PL-06', 'Backtrader dip test: buy after two lower daily closes in a row, sell five days later, three-ATR guard stop', 'Part Time Larry', ('BTCUSD', 'ETHUSD', 'XAUUSD')),
    ('SC-02', 'Cumulative delta divergence: a higher high (lower low) with a lower (higher) session CVD, close through, 2R', 'SCryptoTrader (Arslan Afzal)', ('BTCUSD',)),
    ('SC-03', 'Absorption at the previous day\'s low (high): a sweep candle with delta against its colour, a close back, 2R', 'SCryptoTrader (Arslan Afzal)', ('BTCUSD',)),
    ('SC-04', 'Exhaustion: a new 4-hour extreme on fading volume, a volume spike with delta against the candle, 2R', 'SCryptoTrader (Arslan Afzal)', ('BTCUSD',)),
    # the ninth batch (14 Nov 2026: the owner's channel list 21-40); trades from settings.YC3I_START_T
    ('CT-04', 'Larry Williams outside bar: a red (green) outside candle closing beyond the previous low (high), 250-pip stop, out at the next open once in profit', 'CodeTrading', ('EURUSD', 'GBPUSD')),
    ('CT-05', 'EMA 100 and VWAP trend (six and three candles), a candle reaching close to the VWAP, 0.8 ATR stop, 2R', 'CodeTrading', ('BTCUSD', 'ETHUSD')),
    ('CT-06', 'Hull MA 16 / 65 cross on 4 hours with the RSI above 52 and the daily close above its 50-day linear regression, out on the cross back', 'CodeTrading', ('BTCUSD',)),
    ('CT-08', 'ADX regime switch: Bollinger re-entries in trend mode (ADX above 20, linear regression rising) and range mode (ADX below 16, RSI below 35), 5.5% target, 1.5% stop', 'CodeTrading', ('BTCUSD',)),
    ('RB-01', 'Envelope mean reversion: a limit 7% from the 6-period Donchian midline, out at the midline, 40% stop, a 15% price-jump exit', 'Robot Traders', ('BTCUSD', 'ETHUSD')),
    ('QN-01', 'SMA 25 / SMA 100 on 5 minutes, always in the market (stop and reverse)', 'QuantNomad', ('AAPL',)),
    ('MS-03', 'Previous day\'s high / low breakout: OCO stop orders 3 pips beyond, 5-pip stop, 10-pip target', 'The Art of Trading (Matthew Slabosz)', ('EURUSD', 'GBPUSD')),
    ('RU-07', 'RSI under 30, then the first candle closing well above the Bollinger middle band, stop below the lower band, 1.5R', 'TRADING RUSH', ('BTCUSD', 'XAUUSD')),
    ('AN-01', 'EMA 12 crossing above the EMA 50 within two daily bars with the price above the EMA 12, out on the cross back', 'altFINS', ('BTCUSD',)),
    ('WT-02', 'A close beyond the Keltner Channel with the DMI line of that side above 25, stop at the other band, 2R', 'WunderTrading', ('BTCUSD',)),
    ('CU-01', 'MA 9 crossing above the MA 50 under a falling MA 50 / 100 / 200 stack, out when the MA 9 crosses above the MA 200 or at +8%', 'Coinrule', ('BTCUSD',)),
    # the tenth batch (15 Nov 2026: the owner's list E of NIFTY option-buying channels); trades from settings.YC3J_START_T.
    # NIFTY_OPT books trade the NIFTY option quotes the app records every minute; the index books use the index as the proxy
    ('TZ-01', 'SMA 22 / 33 scalp: both rising (falling), a green (red) candle touching the band, a stop order beyond it, stop at its other end, 2R (NIFTY, 3 minutes)', 'Trader Insights', ('NIFTY',)),
    ('TZ-02', 'Pivot point + 20 MA: above the pivot a green candle through the MA (or above the MA a candle through the pivot), stop under the candle or the MA, 2R (NIFTY, 15 minutes)', 'Trader Insights', ('NIFTY',)),
    ('TE-01', '9:20 gap fade: a gap over 100 points faded through the first 5-minute candle\'s range, 200-point target, 70 / 100-point stop by the candle\'s size, out on an opposite candle 50 points off its extreme (BANKNIFTY)', 'Tradetron', ('BANKNIFTY',)),
    ('UX-01', 'Upstox AlgoVerse build: a 3-minute close above the Supertrend, the upper Bollinger Band and the day\'s R1 with RSI above 72 and a green candle; out on a close back below the Supertrend (long only)', 'Upstox', ('NIFTY',)),
    ('SJ-01', 'Two daily closes one way set the side; the 9:15-9:45 range, its first retest after a break, an alert candle\'s break; stop beyond the retest candle; out when two opposite candles break the second\'s extreme (NIFTY, 5 minutes)', 'Trading With Sidhant', ('NIFTY',)),
    ('GT-01', '44FR: after NIFTY falls at least 80 points (half a percent at today\'s level) from the day\'s high, a Fibonacci to the low; buy through 0.44, stop 0.22, half out at 0.77, the rest at 1.0 (NIFTY, 5 minutes, calls only)', 'Art of Option Learning', ('NIFTY',)),
    ('AX-07', 'Previous day\'s high / low set the side; one or two pullback candles, a close beyond the last one\'s open; stop at the pullback\'s extreme, half out at 1R, the rest at 2R or the stop (NIFTY, 15 minutes)', 'AbhishekXTrades', ('NIFTY',)),
    ('IM-02', 'Premium ORB: the call and the put closest to Rs 200 at 9:16, their 9:16-11:15 premium range, a close above it buys, 20% stop on the entry premium (real NIFTY premiums)', 'In The Money by Zerodha', ('NIFTY_OPT',)),
    ('AA-01', '9:30 premium breakout: the in-the-money call and put nearest Rs 180 at 9:25, buy the first to break Rs 180 and hold above it, 20-point stop, 40-point target, out at 9:45 (real NIFTY premiums)', 'A&A Trading Blog', ('NIFTY_OPT',)),
    ('DH-12', '3 PM momentum: a 2-minute MACD histogram flip from 14:45 with ADX above 25 and rising, the flip candle\'s extreme broken, an in-the-money option, 15 premium points (real premiums)', 'Dhan', ('NIFTY_OPT',)),
    ('RK-01', 'Rs 50 wait and trade: at 9:20 the call and the put nearest Rs 50, each bought when it gains 10 points, 20-point stop trailed 1:1, 40-point target, out at 3:29; expiry day and the day before only, India VIX under 14 (real NIFTY premiums)', 'Saketh Ramakrishna', ('NIFTY_OPT',)),
    ('QM-02', 'Multi-indicator basket: the ATM call locked at 9:16; on its 3-minute premium a close above the Supertrend (10, 2), the upper band (15, 2), the 9:16-9:30 high and R1 with RSI above 70 and CCI (8) above 100; out on a close below the Supertrend; two trades a day (real NIFTY premiums)', 'QuantMan', ('NIFTY_OPT',)),
    ('QM-01', 'Option basket: the ATM call locked at 9:16; on its 5-minute premium a close above the Parabolic SAR, the Supertrend (10, 2) and R1; out on a close below the Supertrend; one trade a day (real NIFTY premiums)', 'QuantMan', ('NIFTY_OPT',)),
)
YC3B_IDS = frozenset(('MC-01', 'MC-02', 'AO-01', 'KT-01', 'KG-01', 'KG-02', 'AO-02', 'CR-02', 'QC-03', 'CT-03', 'KS-01', 'DE-09', 'CT-02', 'CT-01', 'SK-01', 'CH-01', 'CH-02', 'QC-01', 'CV-01', 'KR-01', 'TN-02', 'AC-02', 'CR-01'))
YC3C_IDS = frozenset(('FY-01', 'FY-02', 'AO-03', 'US-01', 'US-02', 'KS-02', 'VV-01', 'VV-02', 'BJ-01', 'KT-02', 'BJ-02', 'CD-01', 'DE-10', 'CD-02', 'RT-01'))
YC3D_IDS = frozenset(('BT-01', 'PL-01', 'LT-01', 'ET-01', 'ET-02', 'MB-01', 'BR-01', 'CI-21', 'CI-22', 'SP-02', 'FP-01', 'TM-01', 'QI-02', 'QI-01', 'MS-01', 'AV-01', 'FS-01', 'TT-01', 'TD-11', 'TD-12', 'DX-01'))
YC3E_IDS = frozenset(('NK-02', 'RT-02', 'TT-02', 'TC-04', 'BX-01', 'BX-02', 'CB-01', 'VS-02', 'VS-03', 'FL-02'))
YC3F_IDS = frozenset(('DD-01', 'DD-02', 'DD-03', 'DD-04', 'TL-06'))
YC3G_IDS = frozenset(('TQ-01', 'TQ-02', 'TQ-03', 'JO-01', 'SA-01', 'SA-02', 'SA-03', 'BV-01'))
YC3H_IDS = frozenset(('CG-03', 'CG-04', 'CG-05', 'TC-05', 'TC-08', 'TC-10', 'TC-11', 'TC-13', 'MN-05', 'TK-06', 'TK-07', 'TK-08', 'PL-03', 'PL-06', 'SC-02', 'SC-03', 'SC-04'))
YC3I_IDS = frozenset(('CT-04', 'CT-05', 'CT-06', 'CT-08', 'RB-01', 'QN-01', 'MS-03', 'RU-07', 'AN-01', 'WT-02', 'CU-01'))
YC3J_IDS = frozenset(('TZ-01', 'TZ-02', 'TE-01', 'UX-01', 'SJ-01', 'GT-01', 'AX-07', 'IM-02', 'AA-01', 'DH-12', 'RK-01', 'QM-02', 'QM-01'))
# the recorded NIFTY option chain (backend option_chain_recorder: Angel One best bid / ask every minute): one book over the
# contracts its strategy picks each day, premium paid in full, whole lots of 65, at most two contracts open at once
MONEY["NIFTY_OPT"] = Money("index", margin=1.0, lot=65, max_open=2)


def equity_intraday(mk: str) -> bool:
    """An Indian cash-equity market whose positions close in the session: the NSE stock pools (5x MIS since
    2026-11-16). NSED (overnight), index futures and options are not."""
    m = MONEY.get(mk)
    return m is not None and m.group == "stocks" and m.ccy == "INR" and not m.overnight
LABEL["NIFTY_OPT"] = "Nifty options (recorded quotes)"
for _sid, _name, _ch, _mkts in YC3_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC3, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# The Trade Room study (backend/research/youtube_traderoom_2026_11, 15 Nov 2026): Mayank Raj's teaching videos, live gold
# and crypto sessions and shorts read in full; each clearly defined method written as exact rules (zt_spec.py: E stated,
# I inferred, A assumed, each stated rule with its video time), checked for look-ahead and fills, version v1, not
# backtested. They trade from settings.YC4_START_T, flat at the start, Rs 10 lakh each, on real prices with simulated
# orders only: gold and bitcoin on Delta Exchange (XAUTUSD, BTCUSD), Nifty and Bank Nifty on the desk's index minutes.
YC4 = "youtube_traderoom"
YC_SOURCES = YC_SOURCES + (YC4,)
YC4_STRATEGIES = (
    ('TR-02', 'Daily EMA 9 side, a 5-minute supply or demand box, one of three entry candles, candle stop, 1:2, three trades a day', 'The Trade Room (Mayank Raj)', ('NIFTY', 'BANKNIFTY')),
    ('TR-03', 'Momentum candle through the EMA 9 and 15: a limit at its 50%, the stop beyond it, 1:2 (15 minutes)', 'The Trade Room (Mayank Raj)', ('BTCUSD', 'XAUUSD')),
    ('TR-04', "TR-01's EMA 9/15 three-candle scalp on Delta gold and bitcoin (15 minutes)", 'The Trade Room (Mayank Raj)', ('BTCUSD', 'XAUUSD')),
)
for _sid, _name, _ch, _mkts in YC4_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC4, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# The gold channels 21-40 study (backend/research/youtube_gold_2026_11, 22 Nov 2026): the owner's list of 20 YouTube
# channels for gold strategies; their gold videos read in full, each clearly defined method written as exact rules
# (zg_spec.py: E stated, I inferred, A assumed, each stated rule with its video time), checked for look-ahead and
# fills, version v1, not backtested. They trade from settings.YC5_START_T, flat at the start, Rs 10 lakh each, on Delta
# Exchange's XAUTUSD candles with simulated orders only.
YC5 = "youtube_gold"
YC_SOURCES = YC_SOURCES + (YC5,)
YC5_STRATEGIES = (
    ('AF-03', 'Gold inside-day break: the first 15-minute close beyond the inside day\'s high (low), stop beyond that candle, target the mother day\'s high (low) or 2R', 'Axia Futures', ('XAUUSD',)),
    ('AF-04', 'COMEX-hours break of a prior-day high (low) tested at least twice: a fresh 5-minute close beyond it, stop under the last 30 minutes, target last week\'s high (low) or 2R', 'Axia Futures', ('XAUUSD',)),
    ('BO-01', 'Anchored VWAP from the last 4-hour swing in a 4-hour trend: a 15-minute candle that retests it against the trend and closes back, target the last swing or 2R', 'BikoTrading | Futures Trading', ('XAUUSD',)),
    ('BO-02', 'False breakout of a daily key level (previous day\'s high / low, last daily swing): back inside within an hour, entry at the level, stop 2 pips beyond the tail, 4R', 'BikoTrading | Futures Trading', ('XAUUSD',)),
    ('TO-01', 'Daily 9-period MA side; a 1-hour Bollinger Band (20, 2) touch at the previous swing, a $15 stop beyond it, 1:5 (Delta XAUUSD)', 'Trading Orbit', ('XAUUSD',)),
    ('PF-01', 'Claudia\'s 30-minute engulfing zone: a 5-minute pull back into the candle\'s body, then two highs (lows) broken; stop beyond the pull back, target the previous high (low) or 2R', 'PropFirmTrader', ('XAUUSD',)),
    ('MA-02', 'Daily Heikin Ashi direction; a 1-hour Heikin Ashi candle with no wick against it and a bigger body, beyond the previous day\'s extreme; held until an opposite-colour candle (swing)', 'The Moving Average', ('XAUUSD',)),
    ('MA-03', '5-minute scalp: smoothed MAs 21/50/200 fanned out, RSI on the trend\'s side, a three-line strike; stop twice the engulfing candle, out on an RSI divergence or after six candles', 'The Moving Average', ('XAUUSD',)),
    ('MA-04', 'RSI (14) leaves 70 / 30 and closes back inside on 15 minutes: trade toward the middle, stop beyond the swing it made, 2R', 'The Moving Average', ('XAUUSD',)),
    ('TU-01', 'After 8:30 New York an hour sweeps the previous day\'s high (low) and closes back inside; a 5-minute fair value gap in the premium (discount); stop on the intermediate high, 2R', 'TTrades', ('XAUUSD',)),
    ('TU-02', 'Fractal model: an hour sweeps the previous hour\'s high (low) and closes back inside; in the next two hours a 5-minute close through the run that made the extreme; stop there, 2R (London and New York morning)', 'TTrades', ('XAUUSD',)),
    ('CA-01', 'New York open: the overnight volume profile against the session\'s at 10:00; when value has moved, a limit at the overnight point of control, target the session value area\'s far edge', 'Cammy Capital', ('XAUUSD',)),
    ('CA-02', 'Yesterday\'s premium is today\'s discount: the session value area low reaches the previous regular session\'s value area high (mirror); a limit there, stop at yesterday\'s point of control', 'Cammy Capital', ('XAUUSD',)),
    ('HF-01', 'Sweep, break, retest in the 1-hour trend: a 5-minute sweep of the last swing, a close through the swing on the other side, a limit at half of that leg; target the last 1-hour swing or 2R (kill zones)', 'HANNAH FOREX', ('XAUUSD',)),
    ('RU-10', 'Donchian Channel (20) with the 200 EMA on 30 minutes: the upper band\'s new high after the lower band\'s new low (mirror), stop just beyond the other band, 1.5R', 'TRADING RUSH', ('XAUUSD',)),
    ('TQ-05', 'Triple Supertrend (12/3, 11/2, 10/1) with the Stochastic RSI and the 200 EMA on 1 hour: a cross out of 20 (80) with two Supertrends agreeing, stop at the second line, 1.5R', 'Trade Pro', ('XAUUSD',)),
)
for _sid, _name, _ch, _mkts in YC5_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC5, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Gold Version 2 (backend/research/youtube_gold_v2_2026_11, 29 Nov 2026): the owner's 100-channel gold list; the
# videos read from their captions, each complete method written as exact rules (gv_spec.py: E stated, I inferred,
# A assumed, each stated rule with its video time), checked for look-ahead and fills, version v1, not backtested
# (the owner asked for no backtests). They trade from settings.YCG2_START_T, flat at the start, Rs 10 lakh each, on
# Delta Exchange's XAUTUSD candles with simulated orders only; new entries obey the Version 2 switches
# (cycle._ycg2_gate), exits never do.
YCG2 = "youtube_gold_v2"
YC_SOURCES = YC_SOURCES + (YCG2,)
YCG2_STRATEGIES = (
    ('TNU-01', 'Gold 15-minute close through a clean level, a retest candle that leaves a wick, a stop order at its break; stop beyond the wick, out at 0.8R', 'Trading Nut (Daniel Holmes)', ('XAUUSD',)),
    ('TNU-02', 'Gold 15-minute range: a close outside it trades the breakout, a sweep that closes back inside trades the rejection; target the next two-candle liquidity', 'Trading Nut (Joe Trades)', ('XAUUSD',)),
    ('VAS-01', 'Daily key level tested, a 30-minute range on it breaks; a limit on the retest of the broken edge, stop beyond the range, target the closest 4-hour structure, 1.2R or more', 'VasilyTrader', ('XAUUSD',)),
    ('VAS-02', '1-hour break of structure in a bullish trend: a close above the last higher high, stop below the last higher low, 1R (long only)', 'VasilyTrader', ('XAUUSD',)),
    ('VAS-03', '4-hour liquidity grab: a sweep of a key low (high) that closes back, a change of character, a limit on its retest; stop past the sweep, target the closest 4-hour structure (swing)', 'VasilyTrader', ('XAUUSD',)),
    ('TWP-01', "1-minute ORB: the 9:30 New York 5-minute candle's range, a close out of it on the EMA 100 side with a 70% displacement, an engulfing candle back in its gap or demand; stop below the demand, 2R", 'Trade with Pat', ('XAUUSD',)),
    ('TNK-01', '4-hour close through a trend line (the last two lower swing highs; mirror), in on the next bar, stop under the breakout bar, trailed along the 20 SMA with no target (swing)', 'TraderNick', ('XAUUSD',)),
    ('DOY-01', "5-minute supply and demand: a break of structure, the 200 EMA beyond the zone the run started from, a wick into it that does not close inside, in on that candle's break; stop past the zone, target the run's high", 'Doyle Exchange', ('XAUUSD',)),
    ('TNU-03', '15-minute liquidity grab of the last swing, a 5-minute close through the level built since and a retest that holds; stop past the grab, out on a close back through, target the next liquidity', 'Trading Nut (Aaron Luc)', ('XAUUSD',)),
    ('TNU-04', 'London session sets the side; after 7:30 New York a 1-minute close out of the 7:00-7:30 accumulation, a limit back at its edge; 30-pip stop, half at 30 pips with break-even, the rest at 75 pips', 'Trading Nut (Manuel)', ('XAUUSD',)),
    ('FST-01', '5-minute trend scalp: 1-hour EMA 8 / 21 side, 5-minute EMAs 8 / 13 / 21 fanned out, a pullback to the EMA 8; stop order 3 pips past the last five candles, stop 3 pips past the trigger bar, half at 1R, rest 2R', 'ForexSignals TV', ('XAUUSD',)),
    ('PAV-01', "Volume profile rule: in a bullish (bearish) 1-hour structure a limit at the bottom (top) edge of yesterday's value area, stop past the low volume area, half at its point of control, the rest at the far edge", 'Price Action Volume Trader', ('XAUUSD',)),
    ('SBT-01', 'New York open on gold: three pushes to a new high (low) of the day around 9:30, a break in structure inside; 50 pips with a stop of at most 20 pips, out when the 8:00-11:00 window ends', 'Stacey Burke Trading', ('XAUUSD',)),
    ('ARA-01', "4-hour premium / discount side, a 15-minute sweep of a major high (low), a break of structure with an imbalance; a limit at the 71% retracement, stop at the leg's high (low), target its low (high)", 'Ara Kerbabian', ('XAUUSD',)),
    ('TTC-01', 'Five-wick test (1 hour): in a downtrend the fifth wick through the highest body since the last swing high is sold (mirror); stop one ATR beyond the wicks, about 1:1', 'The Trading Channel', ('XAUUSD',)),
    ('AKS-01', 'Cypher pattern (4 hours): a B retracement of about half of X-A, a C leg beyond A; a limit at the 0.786 of X-C, stop beyond X, half at the 0.382 of C-D and the rest at the 0.618 (swing)', 'Akil Stokes', ('XAUUSD',)),
    ('UKS-01', '5-minute scalp: 200 EMA side, the Stochastic (14, 3, 3) turning out of oversold (overbought); stop 12.5% of the daily ATR, 2R, out when the Stochastic reaches the other extreme', 'UKspreadbetting', ('XAUUSD',)),
    ('FXS-01', "Range breakout (1 hour): a range touched three times, a solid candle closing outside it, a limit back at the broken edge; stop at the range's middle, target the range's height beyond the edge", 'Forex Salary', ('XAUUSD',)),
)
for _sid, _name, _ch, _mkts in YCG2_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YCG2, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Gold Version 2, batch 2 (2 Dec 2026): strategies found with YouTube searches for gold intraday methods
# (gv_spec.py block 4); the same source, rules and switches, trading from settings.YCG2B_START_T.
YCG2B_STRATEGIES = (
    ('TSH-01', "London open scalp: the Asian session's last half sets the side, the hour before London pulls back, a 30- and 15-minute candle close together that way; stop order at its far end, 1R", 'Tradesharpe', ('XAUUSD',)),
    ('UMR-01', "London only: the Asian high (low) swept before London opens, a 5-minute break of structure the other way in London's first hour; stop past the last swing, 1:2", 'Umar Punjabi', ('XAUUSD',)),
    ('SPK-01', "1-minute box scalp: each 5-minute block's high and low; the next candle closing outside it, stop past the breaking candle, 1.5R", 'Soheil PKO', ('XAUUSD',)),
    ('DTR-01', '15-minute Bollinger squeeze: a flat middle line and narrow bands, then widening bands, the money flow index past 50 and a close outside the band; out on a close back through the middle line', 'Data Trader', ('XAUUSD',)),
    ('TLB-01', '1-minute scalp: 20 / 50 / 100 moving averages stacked, a pullback under the 20 and a Williams fractal arrow; stop under the 50 (or the 100), 1.5R', 'TradingLab', ('XAUUSD',)),
    ('TMA-01', '1-minute Fibonacci scalp: a break of structure, a limit at the 0.618 retracement, stop at the 1.0, target the previous swing', 'The Moving Average', ('XAUUSD',)),
    ('FXP-01', 'London and New York ORB: the first 15-minute candle of each session, stop orders both ways (one cancels the other), stop on the far side, 1:2', 'FX Playbook', ('XAUUSD',)),
    ('DHN-01', 'Gold mean reversion (1 hour): VWAP anchored at a major swing, beyond the 2nd deviation band a close back across the Kaufman adaptive average; stop on it and trailed, out at the VWAP (swing)', 'Commodities by Dhan', ('XAUUSD',)),
    ('SCF-01', "9:30 candle: a 1-minute close beyond the first 5-minute candle's high (low), a retest candle that trades back to it and closes away in the trade's colour; stop past the breaking candle, 2R", 'Scarface Trades', ('XAUUSD',)),
    ('JGM-01', '1-minute Heikin Ashi scalp, 10:00-12:00 New York: EMA 100 side, two flat-sided candles against it, a big doji; in at its close, stop past its wick, 1:1', 'Jooviers Gems', ('XAUUSD',)),
    ('TST-01', "London breakout: the four hours before London's open make the range, the first 30-minute close outside it; stop 2 range-widths away, target 3", 'Trading Strategy Testing', ('XAUUSD',)),
    ('RBF-01', "New York gold: the 06:00-10:00 candle's high (low) taken after 10:00, the sweep leg's last 1-minute fair value gap closed through (inverse FVG); stop past the sweep, 1:3, break-even at 1:1.5", 'RBI Forex', ('XAUUSD',)),
    ('DTR-02', 'Supertrend (10, 3) and the 200 EMA agreeing (15 minutes); out when the Supertrend turns', 'Data Trader', ('XAUUSD',)),
    ('BBM-01', 'VWAP break and retest (5 minutes): a strong candle through the session VWAP, a rejection back at it, a close beyond the rejection candle; stop under the retest, 1:2', 'Bullish Bull Master', ('XAUUSD',)),
    ('HWP-01', "4-hour candle range: a sweep of the previous 4-hour candle's low (high) closing back inside, a 15-minute break of the high made before the low; stop past the low, half at the previous candle's high, the rest at the 4-hour swing", 'HOLD with Priyank', ('XAUUSD',)),
    ('TDN-01', "EMA 10 / 30 with Heikin Ashi (1 hour, 4-hour trend): after a pullback to an EMA the first Heikin Ashi candle of the trend's colour at a higher low; stop under the swing, out on the first opposite candle", 'Trader DNA', ('XAUUSD',)),
    ('TSM-01', 'MACD money map: daily MACD side, a 4-hour cross beyond 0.5 at least two candles old, a 1-hour histogram flip; swing stop, half at 2R and break-even, the rest out on the opposite cross (swing)', 'The Secret Mindset', ('XAUUSD',)),
    ('TST-02', "Daily pivots with RSI 80 / 20 (15 minutes): a stop order at the next candle's low (high), stop at the nearest pivot beyond (the next one when very close), 1.2R", 'Trading Strategy Testing', ('XAUUSD',)),
    ('TGG-01', '20 EMA scalp (5 minutes): a green candle up through the EMA, a red one after it that holds, a stop order at its high; out on a close under the EMA, 1:3 of the distance to the EMA', 'Tanisha Garg', ('XAUUSD',)),
    ('FSE-01', "1-minute Parabolic SAR with Williams %R (140): %R leaves the -95 (-5) zone, the SAR flips, a candle of the trade's colour; stop at the SAR, 1:1.5", 'Forex Strategy Explorer', ('XAUUSD',)),
    ('TIQ-01', "Supertrend with CCI (5 minutes): a pullback that takes the CCI beyond -100 (+100) and back, a candle past the last opposite candle's body; stop beyond the Supertrend, 1.5R", 'TradeIQ', ('XAUUSD',)),
    ('TDN-02', "MADX Cobra (1 hour): beyond the SMA 200 high / low zone a close out of the EMA 10 zone with ADX (5) over 40; stop and exit on the EMA 10 zone's far side", 'Trader DNA', ('XAUUSD',)),
    ('TPR-01', 'Ichimoku: a close beyond the cloud, the cloud ahead of that colour, conversion over base and the lagging span beyond the cloud; stop past the cloud, 2R', 'Trade Pro', ('XAUUSD',)),
    ('TED-01', "EMA 8 / 9 crossing the 21 / 22 (15 minutes) with RSI beyond 60 (40) on the 200 EMA's side; stop at the Bollinger (21, 1) band, 1:6, out early on the 8 / 21 cross back", 'Trading Edge (PhonePe)', ('XAUUSD',)),
    ('SKM-01', "Double Bollinger breakout (1 minute): in the two hours after the Asian, European or US open a close beyond both Bollinger (20, 2) and (4, 4 on the open); stop at the candle's end, 1:2, break-even at 1:1", 'Straight Kim', ('XAUUSD',)),
)
YCG2B_IDS = frozenset(_r[0] for _r in YCG2B_STRATEGIES)
for _sid, _name, _ch, _mkts in YCG2B_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YCG2, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# YouTube 50 gold strategies (backend/research/youtube_gold_50_2026_12, 4 Dec 2026): the owner's brief - 20 scalping, 15 intraday,
# 5 price-action, 5 breakout / momentum and 5 SMC / ICT methods found with YouTube searches, each video read from
# its captions and written as exact rules (read/<video>.json: E stated, I inferred, each with its video time;
# the A rules the code assumed are in each record's assume list), checked for look-ahead and fills, version v1,
# backtested on five years of spot gold
# (g50_backtest.py). They trade from settings.YG50_START_T, flat at the start, Rs 10 lakh each, on Delta
# Exchange's XAUTUSD candles with simulated orders only; new entries obey their own switches
# (cycle._yg50_gate, premium_meta yg50_controls), exits never do.
YG50 = "youtube_gold_50"
YC_SOURCES = YC_SOURCES + (YG50,)
YG50_STRATEGIES = (
    ('XS-01', "Gold 1-minute EMA 5 / 12 cross on the EMA 200's side with RSI (21) beyond 50, London and New York only, the first four setups of a trending move; stop a few pips past the EMA 12, 1.5R", 'The Trade Meta', ('XAUUSD',)),
    ('XS-02', "Gold 1-minute dual RSI: RSI 5 out of a dip under 30 (over 70) crossing RSI 21 beyond 50, on the EMA 21's side with the EMA 9 agreeing; stop past the pullback low (above the candle for sells), out on the RSI cross back", 'Modern Scalping', ('XAUUSD',)),
    ('XS-03', "Gold 5-minute four green (red) candles in a row, buy (sell) the break of the last candle's high (low); stop just past its other end; stop to cost at 1:1, then trailed one R behind; 12:00-22:00 IST", 'Forex Dham', ('XAUUSD',)),
    ('XS-04', 'Gold 1-minute EMA 50/100/150 fanned and sloped: pullback through the 50 testing the 100 (never the 150), buy (sell) the first candle back past the 50; stop just beyond the pullback, 1.5R', 'Trading Journal', ('XAUUSD',)),
    ('XS-05', 'Gold 1-minute Heikin Ashi: price on the EMA 21 side, Supertrend (21, 2.2) and two candles agreeing, enter after the first strong candle following a pullback to the EMA 21; stop behind the last swing, 1:1', 'Modern Scalping', ('XAUUSD',)),
    ('XS-06', 'Gold 1-minute EMA 50/150 trend: pullback to the EMA 150, Stochastic (5,5,5) cross in the zone, close back beyond the EMA 50; stop at the recent swing, 1.5R', 'Switch Stats', ('XAUUSD',)),
    ('XS-07', 'Gold 1-minute Parabolic SAR flip with price beyond the EMA 50 and 200 (50 over 200 for longs); stop at the first dot of the new side, 1.5R', 'Daily Investments', ('XAUUSD',)),
    ('XS-08', 'Gold 5-minute New York open fade, short only: price above its level 3 hours before the open yet below the EMA 150, red close below the EMA in the first 15 minutes; stop and target 3 ATR', 'Transparent Fx Academy', ('XAUUSD',)),
    ('XS-09', "Gold 1-minute smart-money session sweep: London sweeps the Asia high (low), New York sweeps London's; close back beyond the last candle run of the extreme (CISD), limit at 50% of the leg, stop past the extreme, 1:2", 'The Simplified Trader', ('XAUUSD',)),
    ('XS-10', 'Gold smart-money 1-minute entry after a 5-minute swing sweep: structure shift with a fair value gap, entry at the gap, 10:00-11:00 New York; stop beyond the swing, 1:2, half off at 0.75R', 'The Trading Tiger', ('XAUUSD',)),
    ('XS-11', "Gold 1-minute close back across the 10 EMA with the Stochastic RSI turning, retest then break of that candle's high (low); stop at the swing low (high), 1:2", 'CoinSwitch  and Nifty Technicals by AK', ('XAUUSD',)),
    ('XS-12', 'Gold 1-minute rejection off the Linear Regression Curve (21) or EMA 21 in the 15-minute LRC/EMA trend; stop beyond the LRC, 1:1', 'CoinSwitch  and Nifty Technicals by AK', ('XAUUSD',)),
    ('XS-13', 'Gold smart-money method on 1-minute entries: Asia/London/previous-day liquidity swept, 1-minute change of character, retrace into the fair value gap with a rejection candle; stop beyond the sweep, target the next liquidity', 'Trader Ralf', ('XAUUSD',)),
    ('XS-14', 'Gold 1-minute Bollinger (30, 2) close beyond the band, then an engulfing or 60% reversal bar with RSI (14) crossing 25 / 80, against the move; stop 2 ATR, target 4 ATR, 3 trades a day from 10:15 to 14:00 IST', 'Dhan', ('XAUUSD',)),
    ('XS-15', "Gold 1-minute wick-liquidity scalp: the next candle takes a candle's wick and closes inside it, enter as its high (low) breaks, stop beyond it, 1:3", 'The Sisodiya Trades', ('XAUUSD',)),
    ('XS-16', "Gold 1-minute EMA 200 side, candle in the outer Bollinger (25, 2) zone, Stochastic (10, 3, 3) cross out of the extreme with a candle of the trade's colour; stop at the 3-deviation band, 1:1.5", 'trader misterius', ('XAUUSD',)),
    ('XS-17', 'Gold London / New York open pullback: 1h and 15m EMA 50/200 agree, 15m EMA 50 touch, 5-minute 60% wick or engulfing at the close; stop past 3 candles + 50 cents, $3 partial, 2R', 'XAUUSD STRATEGY', ('XAUUSD',)),
    ('XS-18', 'Gold 2-minute EMA 21/50 pullback: close back beyond the EMA 21 with RSI (14) beyond 50, stop one tick past the candle, 1.5R, first 2.5 hours of London and 3 hours of New York (10 minutes after its open)', 'ForexMindsHub', ('XAUUSD',)),
    ('XS-19', 'Gold 5-minute New York-open candle: first close outside its range, stop at the far end, 7R, one trade a session', 'SimplySafeFx', ('XAUUSD',)),
    ('XS-20', 'Gold 1-minute CCI (20) cross of +100 (-100) at market, 10-pip hard stop, then a 2 x ATR (14) trailing stop; New York open and London overlap only', 'Street Scalper', ('XAUUSD',)),
    ('XI-01', 'Gold 15-minute Heikin Ashi pullback: the EMA 50 sloping, price comes to the 50 and the first no-wick candle closes back past it, in at the next open; stop at the 50, target the previous swing', 'The Moving Average', ('XAUUSD',)),
    ('XI-02', 'Gold 30-minute 5/8/13 EMA: the 5 crosses the 8, then a bar closes beyond all three EMAs; stop at the last swing, 1:2', 'HowToTrade', ('XAUUSD',)),
    ('XI-03', 'Gold 15-minute EMA 10/20 cross with CCI (20) on the same side of zero; entry at the close, stop at the last swing, 1.5R', 'Trading Data', ('XAUUSD',)),
    ('XI-04', 'Gold 15-minute Supertrend (10, 3) buy/sell flip with Supertrend (20, 5) already agreeing; stop at the recent swing, 1:1.5', 'TradeIQ', ('XAUUSD',)),
    ('XI-05', "Gold 15-minute EMA 9/30 re-cross with the EMA 200 trend, buy (sell) the first close beyond the pullback's last swing; stop at the EMA 30, 1.5R", 'Soheil PKO', ('XAUUSD',)),
    ('XI-06', "Gold 1-hour EMA 9/20 cross, sloping and separating, first pullback into the zone; enter the first close beyond the minor swing's body; stop past the pullback, 2R", 'Trading Data', ('XAUUSD',)),
    ('XI-07', 'Gold Asia opening range: first 30 minutes after 18:00 New York, a 5-minute close outside it, stop at the range midpoint, take profit 2.2, closed at 01:00 New York; no Sundays', 'QuantCrawler', ('XAUUSD',)),
    ('XI-08', 'Gold smart-money 15-minute fresh range: structure break leaving a fair value gap, the gap respected by wicks, enter the close outside it; stop past that candle, 2:1; Asia, London and New York windows', 'Mulham Trading', ('XAUUSD',)),
    ('XI-09', 'Gold 15-minute close beyond the EMA 20 with a MACD turn within 5 bars; stop beyond the recent swing, out on a close back through the EMA', 'BKTraders - Boris Schlossberg', ('XAUUSD',)),
    ('XI-10', "Gold smart-money liquidity sweep of the previous day's high (low) on 1-hour closes: a 1-hour close back inside, stop just beyond the sweep, target the previous day's low (high)", 'Hitesh Thakran Unfiltered', ('XAUUSD',)),
    ('XI-11', 'Gold 1-hour RSI (14) regular divergence (new high / low, RSI lower high / higher low) with an engulfing or pin-bar confirmation; stop just beyond the divergence high / low, target the previous swing point', 'The Forex Geek', ('XAUUSD',)),
    ('XI-12', 'Gold 15-minute Bollinger (20, 2) W/M: band touch, second low sweeps the first, entry after two closes beyond the neckline, stop under the low, 1.25R on half, then trail on the middle line', 'HOLD with Priyank', ('XAUUSD',)),
    ('XI-13', 'Gold 15-minute +DI/-DI cross in the London session with Chande momentum (50) over its EMA 50 and a close inside the Keltner lines; stop at the NNFX ATR line (3 x ATR), 1.5R', 'TradeSmart', ('XAUUSD',)),
    ('XI-14', 'Gold 1-hour Heikin Ashi entry after a pullback into the EMA 20 / 50 band, 4-hour EMA 20 / 50 trend; stop one tick past the pullback extreme, 1:2', 'Pipnotion', ('XAUUSD',)),
    ('XI-15', 'Gold 30-minute change of character: a close over the last lower high (1-hour EMA 200 side), limit buy at the broken level, stop below the lower low, target half the risk', 'Backtest Lab', ('XAUUSD',)),
    ('XP-01', 'Gold 5-minute structure scalp: after the second break of structure, an engulfing candle back between the broken level and the low (high) before the break; stop past that low (high), half at 1:1 with break-even, the rest at 1:2', 'P4 Provider', ('XAUUSD',)),
    ('XP-02', 'Gold 5-minute long run on one side of the 50 EMA, break through it, change of structure, then the retest of the broken swing; stop past the last structure, target the extreme the break made', 'SamTeeTrades', ('XAUUSD',)),
    ('XP-03', 'Gold 1-hour EMA 50 trend, two or more pullback candles, engulfing swing candle entered at its close; stop beyond its swing, 1:2, only with room to the next 4-hour level', 'Asia Forex Mentor - Ezekiel Chew', ('XAUUSD',)),
    ('XP-04', 'Gold 1-minute three-drive stop hunt at support: price sweeps below the support after a second bullish touch, then closes above the high it was pushed down from; stop at the support, target the previous high', 'Stock Menthol', ('XAUUSD',)),
    ('XP-05', 'Gold 1-hour pin bar (wick at least twice the body, body under 33%) with EMA 50/200 trend, 1.5 ATR stop beyond the candle, 2:1, out after 50 candles', 'CodeTrading', ('XAUUSD',)),
    ('XB-01', 'Gold 15-minute break of structure (the last Williams fractal) either way, in on the next candle; 10-pip stop, 20-pip target (1:2), in again after a stop while the structure holds', 'EZ Forex', ('XAUUSD',)),
    ('XB-02', 'Gold Asian box (20:00 to midnight New York) broken by a 1-hour close, an hour back within $5 of the edge closing outside again; stop $3 past the retest inside the box, target the box height', 'XAUUSD Global', ('XAUUSD',)),
    ('XB-03', "Gold previous day's high / low stop orders at the new day's start (one cancels the other); stop 10% and target 25% of the previous day's range from the entry", 'Trading Steady', ('XAUUSD',)),
    ('XB-04', 'Gold hourly breakout of the London 4-8 AM range: a candle opens inside and closes beyond it, enter on the next candle, stop at the opposite side of the range, 1.5R, skip a candle over 2x the previous ATR', 'Trading Steady', ('XAUUSD',)),
    ('XB-05', "Gold 5-minute 7:00 PM IST candle box: the first candle wholly outside it, enter at its close, stop just past the box's 50% line, 1:2", 'The Trading Pinnacle', ('XAUUSD',)),
    ('XM-01', "Gold previous day's high (low) broken, a 1-minute close back through the second fair value gap formed beyond it; stop past the high (low) since the break, 1:2", 'Bankswithsam', ('XAUUSD',)),
    ('XM-02', "Gold previous day's high (low) crossed: the first 1-minute red (green) candle at each fresh extreme beyond it, sold (bought) when the next candle breaks its low (high); stop past that candle, half at the swing the run started from, the rest at the next swing", 'Stock Learners', ('XAUUSD',)),
    ('XM-03', "Gold Asian range (05:30-09:30 IST) fake-out on 15 minutes in the 11:30-14:30 or 16:30-19:30 IST window, in on a 5-minute close through the last swing; stop past the fake-out, half at 2R with break-even, the rest at the range's far side, out by 21:30 IST", 'Satish K Finances', ('XAUUSD',)),
    ('XM-04', 'Gold Asian session (8 PM New York): the pre-Asian 4-hour high (low) swept, a 1-minute break of the last low (high) with a fair value gap, in from the gap, stop beyond the sweep, 1:3, break-even at 1:1', 'RBI FOREX', ('XAUUSD',)),
    ('XM-05', 'Gold 15-minute fair value gap short after a swing high is taken and the swing low broken: limit at the first touch of the gap, stop above the gap, target the swing low (long side mirrored)', 'Tom Crown', ('XAUUSD',)),
)
for _sid, _name, _ch, _mkts in YG50_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YG50, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# YouTube 100 gold strategies (backend/research/youtube_gold_100_2026_12, 6 Dec 2026): the owner's request for 100 more after the
# YouTube 50 - 40 scalping, 30 intraday, 10 price-action, 10 breakout / momentum and 10 SMC / ICT methods found
# with new YouTube searches, each video read from its captions and written as exact rules (read/<video>.json: E
# stated, I inferred, each with its video time; the A rules the code assumed are in each record's assume list),
# checked for look-ahead and fills, version v1, backtested on five years of spot gold (g100_backtest.py). They
# trade from settings.YG100_START_T, flat at the start, Rs 10 lakh each, on Delta Exchange's XAUTUSD candles with
# simulated orders only; new entries obey their own switches (cycle._yg100_gate, premium_meta yg100_controls),
# exits never do.
YG100 = "youtube_gold_100"
YC_SOURCES = YC_SOURCES + (YG100,)
YG100_STRATEGIES = (
    ('YS-01', 'Gold 2-minute triple Bollinger (50; 2/3/4) with RSI 3 and Stochastic 5,3,3: close back inside the 2-sd band, stop at the 3-sd band (4-sd if the 3-sd was pierced), 1:1', 'The Trade Meta', ('XAUUSD',)),
    ('YS-02', 'Gold 5-minute Supertrend flip on the EMA 200 side, entry at the close of the confirmation candle, stop at the Supertrend line, 1:1.5', 'Daily Investments', ('XAUUSD',)),
    ('YS-03', 'Gold 5-minute RSI 8 (HLC3) above 60 / below 40, Bollinger (20, 2) outside-and-back-in with an engulfing or pin bar, stop past the last swing, target at the opposite band', 'RSI Pro', ('XAUUSD',)),
    ('YS-04', 'Gold 5-minute EMA 20/50 trend: after the cross a 1-3 candle pullback, enter at the close of the first trend-coloured candle, stop beyond it, 1:1', 'King Trade Room', ('XAUUSD',)),
    ('YS-05', "Gold 5-minute close beyond the last closed 15-minute candle's high (low), in at the next open; stop just inside the line, 1.5R", 'Soheil PKO', ('XAUUSD',)),
    ('YS-06', 'Gold opening 15-minute candle over 20% of the daily ATR faded: a 5-minute hammer (or a big candle retraced 50%) then its break; stop under the hammer (day extreme), target the other end of the opening candle', 'The Rumers', ('XAUUSD',)),
    ('YS-07', 'Gold 5-minute fixed-range volume profile 12:30-16:30 IST: after 16:30 a sweep of the value-area edge that closes back inside, entry on a close past the return candle; stop beyond the sweep, half at the POC, the rest at the other value-area edge, at least 1:2', 'Traders Dynasty', ('XAUUSD',)),
    ('YS-08', 'Gold 1-minute trendline break plus EMA 9/13/21 crossover: entry at the close of the confirming candle, stop beyond the breaking candle, 1:1.5', 'CoinSwitch', ('XAUUSD',)),
    ('YS-09', "Gold 5-minute EMA 50 trend flip: a long stay on one side, a close through, a retest of the EMA, in at the retest candle's close; stop past the last swing, target the next swing", 'XAUUSD STRATEGY', ('XAUUSD',)),
    ('YS-10', 'Gold 5-minute 5 EMA alert candle: a candle clear of the EMA, buy its high break (sell its low break on a volume above average), stop at the 5-bar extreme, 3.5R long / 5R short, flat at 15:00 IST', 'Strategic Stocks', ('XAUUSD',)),
    ('YS-11', "Gold 5-minute ORB breakout and pullback: the 09:30 New York range of three candles, a close out (height at least 1 ATR), a candle dipping into the range and closing back out, buy its high break; stop at the range's other end, 1.5R (breakout method on 5-minute entries)", 'Trading Steady', ('XAUUSD',)),
    ('YS-12', 'Gold 5-minute Heikin Ashi pullback in the EMA 200 trend: 3+ counter candles, then the second trend-colour candle with no shadow on the stop side and the SAR on the stop side; stop just beyond the SAR, 2R', 'Trading Journal', ('XAUUSD',)),
    ('YS-13', "Gold 5-minute London kill zone: one side of the Asian range swept first, structure shift with displacement the other way, limit into the fair value gap's midpoint, stop past the gap's first candle, 1:3 (smart-money method on 5-minute entries)", 'EMZZTRADEs', ('XAUUSD',)),
    ('YS-14', "Gold 1-minute Heikin Ashi scalp on the 4-hour EMA 50's side: RSI at its extreme, then the first Heikin Ashi candle of the trade's colour closing past a short EMA; stop at the last swing, 2R", 'TrippaTrading', ('XAUUSD',)),
    ('YS-15', "Gold 5-minute EMA 200 side with RSI (50) crossing 50 on a candle of the trade's colour; stop at the most recent swing, 1:1.5", 'Forex Strategy Explorer', ('XAUUSD',)),
    ('YS-16', 'Gold 5-minute sweep, break of structure and order block, then a 1-minute sweep, shift and inverse-FVG limit entry; stop 5 pips under the 1-minute sweep low, target the 5-minute swing high at 2R or more, London and New York (smart-money method on 1-minute entries)', 'Laxarr Academy', ('XAUUSD',)),
    ('YS-17', "Gold 1-minute EMA 20 trend resumption: slope of 30 degrees or more, four candles off the EMA, a pullback to it and a strong rejection candle; in at the next open, stop beyond the pullback swing, target the move's extreme", 'Bulls, Bears and Backtests', ('XAUUSD',)),
    ('YS-18', 'Gold previous 1-hour candle bias, 1-minute trend-failure break entry, stop past the failed swing incl. wick, 1:2 with break-even at 1.5R', 'pipwhiz', ('XAUUSD',)),
    ('YS-19', 'Gold 5-minute EMA 9/21 cross, a pullback to the VWAP and a strong candle close above it with the 15-minute EMA 9 over 21; stop just beyond the VWAP, half off at 1:2 and the rest to break even, final 1:2.5', 'Modern Scalping', ('XAUUSD',)),
    ('YS-20', 'Gold 5-minute RSI divergence, then a 1-minute close beyond the EMA 50 within 45 minutes, 13:00-17:00 UTC; stop beyond the last 15 one-minute candles, 4R, break even after $12', 'StrategyLab', ('XAUUSD',)),
    ('YS-21', 'Gold 4-hour candle colour bias, then a 5-minute stop order beyond the last swing high (low) after higher highs and higher lows (lower lows, lower highs); stop beyond the previous swing low (high), 1:2', 'pipwhiz', ('XAUUSD',)),
    ('YS-22', "Gold last 15-minute candle's range broken, a 1-minute close back inside, then a 1-minute close beyond that candle's low (high); stop at the trigger candle's far end, 1:2", 'CoinSwitch  and Nifty Technicals by AK', ('XAUUSD',)),
    ('YS-23', "Gold 5-minute New York 15-minute opening range, a 5-minute full-body close outside it, stop at the breakout candle's far end, 1:2 (breakout method on 5-minute entries)", 'CEO Trades', ('XAUUSD',)),
    ('YS-24', "Gold 5-minute Camarilla R3/S3 reversal: a green candle closing back above S3, or a red rejection candle at R3 broken on its low; stop at the signal candle's extreme, target R1 (long) / S1 (short)", 'Trader Chitra', ('XAUUSD',)),
    ('YS-25', "Gold 08:00 New York 15-minute candle zone, a 1-minute close beyond it at or after 09:30, limit entry at the zone midpoint, stop at the zone's far edge, 3R, only until 11:00 New York (breakout method on 1-minute entries)", 'RP Profits', ('XAUUSD',)),
    ('YS-26', 'Gold 5-minute +DI/-DI (9) cross entered on the next bar, exit when Williams %R (50) crosses up through -70 (long) or down through -30 (short); stop $30, target $25', 'Petko Aleksandrov', ('XAUUSD',)),
    ('YS-27', 'Gold 5-minute Asian session (19:00-23:00 New York): a fresh order block / fair value gap tapped, the first candle closing in the trade direction in, stop past it, 1:3; with none, the 15:30-20:00 range swept by a close and reclaimed (smart-money method on 5-minute entries)', 'RBI FOREX', ('XAUUSD',)),
    ('YS-28', 'Gold 1-hour qualified order block (sweep, fair value gap, unmitigated, structure break), 1-minute change of character, limit at the 1-minute order block, stop beyond the reversal swing, 2R (smart-money method on 1-minute entries)', 'SimplySafeFx', ('XAUUSD',)),
    ('YS-29', "Gold 5-minute EMA 20/50/100 stack: retest of the EMA 20, the CCI leaving its outer band across zero, a candle of the trade's colour; stop at the last swing, 1:1.5", 'scalping day trading fx', ('XAUUSD',)),
    ('YS-30', 'Gold New York open 15-minute ORB from the first three 5-minute candles: stop orders just outside the range, stop a couple of ticks past the other side, target just under 1:1, break-even at half the range (breakout method on 5-minute entries)', 'Bull Barbie', ('XAUUSD',)),
    ('YS-31', 'Gold 1-minute EMA 10/20 trend, RSI (8) pullback into 26-39 and back above 40 (mirror 61-74, 60) with a trend-coloured candle close; stop below the last swing, 1:2', 'Forex Strategy Explorer', ('XAUUSD',)),
    ('YS-32', 'Gold 1-minute double Keltner (50; 3.75 outer, 2.75 inner) fade: a push beyond the outer band, then a close back inside the inner channel with ADX (12) above 30, next-candle entry, stop beyond the swing, 1.5R', 'Trade Snipe', ('XAUUSD',)),
    ('YS-33', 'Gold 5-minute ICT Silver Bullet: first fair value gap after 10:00 / 14:00 New York once an Asian, London or 09:00 range high/low was swept since midnight; limit at the gap, stop behind candle one, 2R or out by 16:00 (smart-money method on 5-minute entries)', 'JadeCap', ('XAUUSD',)),
    ('YS-34', 'Gold 5-minute Donchian (20, offset 1) break on the 200 EMA side, ATR-band (x2) stop, half off at 1:1 with the stop to entry, the rest out at the middle line (breakout method on 5-minute entries)', 'AlgoTrade Pro', ('XAUUSD',)),
    ('YS-35', 'Gold 8 PM to midnight New York: 15-minute sweep of the pre-8 PM swing, 1-minute break with a fair value gap, limit at the gap, stop beyond the swept extreme, target the opposite 15-minute swing (smart-money method on 1-minute entries)', 'Simplify ICT', ('XAUUSD',)),
    ('YS-36', 'Gold 1-hour change of character, pullback into the 62-79% zone of the range, one 5-minute close above the 5-minute external high, stop at the pullback low, target the range high, at least 3R (smart-money method on 5-minute entries)', 'Justin Bennett', ('XAUUSD',)),
    ('YS-37', 'Gold 1-minute inversion fair value gap after a liquidity purge: a bullish close above the highest gap of the leg is the entry, out on a close below the gap, target the first swing high (smart-money method on 1-minute entries)', 'Day Trading & Jesus', ('XAUUSD',)),
    ('YS-38', 'Gold 09:30 New York 5-minute range, 1-minute fair value gap outside it, engulfing candle at the gap entered at its close, stop one tick beyond the engulfed candle, 3:1 (breakout method on 1-minute entries)', 'Jesse Rogers | Casper Trading', ('XAUUSD',)),
    ('YS-39', "Gold 5-minute EMA 200 side, engulfing candle after three or more opposite-colour candles entered at its close, stop 2x the engulfing candle's height, 2R", 'Daily Investments', ('XAUUSD',)),
    ('YS-40', 'Gold 15-minute and 5-minute EMA 200 side, 5-minute close beyond the recent swing high (low), stop at the recent swing low (high), 1:2', 'Investalogy', ('XAUUSD',)),
    ('YI-01', 'Gold Asian range fade: limit 10 points above the Asian high (below the low), 10-point stop, 10-point target', 'Trade Like Mishann', ('XAUUSD',)),
    ('YI-02', 'Gold 1-hour Heikin Ashi with SMA 5 / 21: a doji (open equal to its high) rejected at the 21 SMA under the 5/21 cross, short at the next open; stop above the candle, 1:3 (long mirrored)', 'Stock Pro', ('XAUUSD',)),
    ('YI-03', 'Gold 15-minute Heikin Ashi doji reversal: a doji after a fall, the next candle opens at its low, buy its high break; stop at the doji low, trailed, out on the first red Heikin Ashi candle (shorts mirrored)', 'Stock Investment Academy by Amar Bhatia Sir', ('XAUUSD',)),
    ('YI-04', 'Gold Asian range 19:00-02:00 New York, a 15-minute close outside it in 02:00-05:00 New York, stop at the range middle, target one range beyond the edge, out at noon, range 25-45% of the 14-day average (breakout method on 15-minute entries)', 'XAUUSD Global', ('XAUUSD',)),
    ('YI-05', "Gold 15-minute ORB: the first close outside the 09:30 New York 15-minute range, in at the next open, stop at the range's other end, 1.5R, no entries after the 12:00 candle (breakout method on 15-minute entries)", 'Trading Steady', ('XAUUSD',)),
    ('YI-06', 'Gold 1-hour Bollinger (30, 2) + RSI 14 extreme with divergence: in after a close back across the middle line and RSI 50; stop beyond the swing, target the opposite band', 'FxScouts', ('XAUUSD',)),
    ('YI-07', 'Gold 15-minute sweep of a swing low, body-close BOS, pullback into the fair value gap, a bullish close inside it; stop under the pullback low, target the nearest swing high, skip under 1:2 (smart-money method on 15-minute entries)', 'Forex Trader USA', ('XAUUSD',)),
    ('YI-08', 'Gold London breakout: 00:00-06:00 UTC box under $45, the first 15-minute close outside it in 07:00-10:00 UTC, stop at the box middle, 2R (breakout method on 15-minute entries)', 'The Trading Lab', ('XAUUSD',)),
    ('YI-09', 'Gold 05:30 IST one-hour candle: a later hourly close beyond its low (high), fib limit at 0.25, stop at 0.75, 1:2 (breakout method on 1-hour entries)', "TMT - Thought's Magic Trading", ('XAUUSD',)),
    ('YI-10', "Gold 1-hour Hull Suite (55 x 3) colour flip, price and EMA 5/8 beyond the SMA 200, the first pullback ends when EMA 5 closes back across EMA 8; stop at the pullback's extreme, 2R", 'Soheil PKO', ('XAUUSD',)),
    ('YI-11', 'Gold 15-minute Bollinger (20, 2) pullback: upper-band candle, lower-band candle, middle-band candle, long on the breakout of the trend line from candle 1 to 3; stop below the lower band, 1:1.5 (short mirrored)', 'Online Trading Signals ( Scalping Channel )', ('XAUUSD',)),
    ('YI-12', 'Gold 30-minute MACD pullback in the EMA 200 trend: MACD crosses its signal line back while still on the far side of zero, stop 2 x ATR, 2:1 (short mirrored)', 'TradeSmart', ('XAUUSD',)),
    ('YI-13', 'Gold 15-minute EMA 200 side with a no-wick Heikin Ashi candle and Parabolic SAR (0.02 / 0.2) agreeing, entry at the candle close, stop on the SAR dot, 2R (short mirrored)', 'Real Tick Lab', ('XAUUSD',)),
    ('YI-14', 'Gold 1-hour turtle breakout: a close above the previous 20-bar high while above the 200 SMA, stop the close minus 2 x ATR (20), exit when a candle breaks the 20-bar low, long only (breakout method on 1-hour entries)', 'Trading Notes', ('XAUUSD',)),
    ('YI-15', 'Gold 30-minute Ichimoku (9, 104, 312) cloud break: a candle opens inside the cloud and closes beyond it, next open, stop 1.1 x ATR (100), 2R (short mirrored)', 'TradeGar Ali', ('XAUUSD',)),
    ('YI-16', 'Gold 30-minute SMA 50 / 200 golden cross with price above both averages; stop at the cross, 1.5R (long only)', 'TRADING RUSH', ('XAUUSD',)),
    ('YI-17', "Gold New York gap rule: sell at the 09:30 New York open when price is 0.2% or more below yesterday's 16:00 New York price, close at 16:00 New York, no stop, no target (sell side only)", 'Alpha Unpacked', ('XAUUSD',)),
    ('YI-18', "Gold 4-hour 02:00 New York candle sweeping the previous 4-hour candle's high (low) and closing back, 15-minute CISD close in the 06:00-10:00 New York window; stop at the CISD series' extreme, 2R (smart-money method on 15-minute entries)", 'The Simplified Trader', ('XAUUSD',)),
    ('YI-19', "Gold 4-hour fair value gap touched, then a new same-direction 15-minute fair value gap in the Asia/London/New York session; stop at the extreme of the gap's candles, 3:1 (smart-money method on 15-minute entries)", 'Atif Hussain', ('XAUUSD',)),
    ('YI-20', 'Gold 1-hour MACD (12, 26, 9) cross on the far side of zero, stop 1.5 ATR, 1.5R', 'The FX Desk', ('XAUUSD',)),
    ('YI-21', 'Gold 1-hour RSI (14) 30/70 cross fade, stop 1.5 ATR, 1:1', 'The FX Desk', ('XAUUSD',)),
    ('YI-22', 'Gold 1-hour EMA 5/8/13 cross into a stacked order with the Parabolic SAR agreeing, stop at the recent swing, 3R (short mirrored)', 'TradeIQ', ('XAUUSD',)),
    ('YI-23', 'Gold 1-hour EMA 20/50/100 stack, a pullback candle touching the EMA 50, then a bullish engulfing as the Stochastic RSI breaks above 20, stop at the recent swing low, 1.5R (short mirrored, break below 80)', 'TradeIQ', ('XAUUSD',)),
    ('YI-24', 'Gold 15-minute Ichimoku 9/26/52 five-check signal (price beyond a same-colour cloud, Tenkan crossing the Kijun, Chikou clear of the price 26 bars ago, cloud ahead the same colour), stop half an ATR beyond the Kijun, 2R (short mirrored)', 'Quantum Algo', ('XAUUSD',)),
    ('YI-25', 'Gold 1-hour 20-candle breakout: a close beyond the highest high (lowest low) of the last 20 candles, next open, 1.5 ATR stop, 2R (breakout method on 1-hour entries)', 'Backtest Lab', ('XAUUSD',)),
    ('YI-26', 'Gold 1-hour Supertrend (10, 3) flip, market entry at the next open, stop one tick beyond the line trailing with it, reversal on the opposite flip, no target', 'Tested Pips', ('XAUUSD',)),
    ('YI-27', 'Gold 30-minute Supertrend flip in the direction of the 4-hour Supertrend colour, market entry at the next open, the 30-minute line as initial and trailing stop, no target', 'Trading Nerd', ('XAUUSD',)),
    ('YI-28', 'Gold 15-minute EMA 20/50 pullback with a 1-hour falling/rising EMA 50 filter, bearish/bullish candle closing beyond the 20 EMA and the previous candle, stop beyond the pullback + $0.50 (skip over $15), 2R, 13:00-01:00 Jakarta', 'The Golden Toad', ('XAUUSD',)),
    ('YI-29', "Gold 15-minute sweep of a swing low (high) and a rejection candle, limit entry at 50% of its wick, stop at the candle's low (high), 1:2 (smart-money method on 15-minute entries)", 'First Mind', ('XAUUSD',)),
    ('YI-30', "Gold 1-hour sweep of the previous day's low (high) closing back inside, EMA 80/200 trend, wick of at least 30%, London/New York hours, stop 1 ATR beyond the candle, 1.5R (smart-money method on 1-hour entries)", 'TradingGain', ('XAUUSD',)),
    ('YP-01', 'Gold 5-minute inside bar between 8 and 9 AM Central: buy and sell stop orders at its high and low, stop at the far side of the candle before it, 1:1, one trade a session', 'Trader Rob', ('XAUUSD',)),
    ('YP-02', 'Gold 5-minute trend, break of structure, then the most recent supply / demand zone tapped: in at the tap, stop outside the zone, half at 1:1 and the rest to 1:2', 'Her Trading Journal', ('XAUUSD',)),
    ('YP-03', "Gold 15-minute True Day Open (03:30 IST candle's open): a candle of the opposite colour away from the line, entry on its break, swing stop, nearest swing target of at least 2.5R", 'TRADING WITH KUMAR', ('XAUUSD',)),
    ('YP-04', "Gold 1-hour pin bar or engulfing at the previous day's high or low, confirmed by the next candle closing beyond it; stop beyond the pattern's extreme, 2R", 'Market Pulse Xau', ('XAUUSD',)),
    ('YP-05', "Gold 1-minute bull flag, long only: three or more green candles, then two to four red pullback candles holding half the move, buy the first candle trading above the pullback's last high; stop at the pullback low, target the day's high", 'Ross Cameron - Warrior Trading', ('XAUUSD',)),
    ('YP-06', "Gold 5-minute sandwich pattern: three same-colour candles, the middle one with wicks longer than its body, the third engulfing it; limit at the middle candle's near extreme, stop at the first candle's far end, 1:1", 'Behind The Candle', ('XAUUSD',)),
    ('YP-07', 'Gold 5-minute fresh demand / supply: a close through a swing marks the last opposite candle as the zone, first-return rejection candle, next open; stop beyond the zone or the deepest wick plus 0.1 ATR(14), target the prior swing, skip under 2R', 'SimplySafeFx', ('XAUUSD',)),
    ('YP-08', 'Gold 5-minute London round-number retest: a $5 level broken by a close, then a bullish engulfing or hammer at the level; stop at the pullback low, target the next $5 level (shorts mirrored)', 'The Trading Guide', ('XAUUSD',)),
    ('YP-09', 'Gold 5-minute hammer, engulfing (half the body) or star at a daily pivot line, stop-entry one tick beyond the pattern, stop one tick past its other end, half at 1:1, rest at 1:2', 'CoinDCX', ('XAUUSD',)),
    ('YP-10', "Gold 15-minute break of structure in the 1-hour EMA 50 trend: a 38% pullback, then a candle closing past the previous one; stop just past the pullback high (low), target the impulse leg's end, only at 2R or more, 06:00-18:00 UTC", 'The Trading Lab', ('XAUUSD',)),
    ('YB-01', "Gold 5-minute ADX (3,3) rising over 50 after being below 25: trade the candle's direction; stop past the ADX turning candle, 1.5R", 'Trade Pro', ('XAUUSD',)),
    ('YB-02', 'Gold 1-hour Bollinger (20,2) squeeze at the narrowest of 120 hours, the first close outside a band; stop 1.5 ATR, target 3 ATR', 'XAUUSD Global', ('XAUUSD',)),
    ('YB-03', "Gold 15-minute fake-out of the day's first 2-hour range: a close outside, then a close back inside; stop past the swing extreme, 1:2, break-even at 1:1", 'AbhishekXTrades', ('XAUUSD',)),
    ('YB-04', "Gold previous day's high (low) boxed wick-to-body: a 5-minute close beyond it, a limit at the level on the retest; stop $1 past the box's body edge, 1:2", 'Jdub Trades', ('XAUUSD',)),
    ('YB-05', 'Gold 5-minute single-candle opening range from 09:15 IST: the first normal candle after 10 minutes is the range, a close outside, a retest candle, stop order at its high; stop under it, 1:2 (shorts mirrored)', 'The Brain Titans', ('XAUUSD',)),
    ('YB-06', 'Gold 5-minute close out of the 30-minute opening range (09:30 New York) on above-average volume; stop just inside the broken edge, 1:1', 'BrandonTrades', ('XAUUSD',)),
    ('YB-07', 'Gold 5-minute close out of the 15-minute opening range (09:30 New York): limit at the range edge, stop on the opposite side, 1:2, entries until 10:00', 'IRONCLAD TRADING', ('XAUUSD',)),
    ('YB-08', 'Gold 5-minute close out of the 09:30 New York 15-minute range with an overlapping fair value gap, retest, engulfing close; stop at the swing, 2R, two losses end the day', 'The Simplified Trader', ('XAUUSD',)),
    ('YB-09', "Gold London open: buy/sell stop orders above/below the last four Asian 1-hour candles' range, one cancels the other, stop at the opposite side, 1:2", 'FX Playbook', ('XAUUSD',)),
    ('YB-10', 'Gold 1-minute retest of the first 5-minute candle (09:30 New York): break of its high, a higher-low retest, a bar closing above the signal bar and engulfing it; stop under the signal bar, 2R (shorts mirrored)', 'Deevestments', ('XAUUSD',)),
    ('YM-01', "Gold 15-minute order block after a liquidity sweep and a displacement with a fair value gap; limit at the block's mean threshold, stop under the block, target the liquidity above the old high; out on a body close through the threshold", 'Keepssy', ('XAUUSD',)),
    ('YM-02', 'Gold 1-hour trend with a fresh fair value gap after a break of structure (lower half of the move); 5-minute liquidity grab and change of character inside it; stop beyond the grab, target the next 1-hour level', 'Trading Notes', ('XAUUSD',)),
    ('YM-03', "Gold 15-minute fresh fair value gap after a break of structure in the lower half of the move; a close in or above the gap; stop at the gap candle's low, target the high of the move", 'TradingLab', ('XAUUSD',)),
    ('YM-04', 'Gold 1-hour order block that caused a market shift (first close through the last lower high, gap left, unmitigated); limit at the block on its return, stop beyond the block, target the next swing beyond the shift', 'Brad Goh (The Trading Geek)', ('XAUUSD',)),
    ('YM-05', "Gold 1-minute previous day's high (low) broken, two back-to-back red (green) candles beyond it, in on the break of the first candle's low (high); stop past both candles, half at the previous swing, the rest held; two stops end the day", 'Hardik Sharma', ('XAUUSD',)),
    ('YM-06', 'Gold 4-hour range and order block after a structure break; in the discount a 15-minute swing low swept then the high that made it broken; in on that close, stop under the sweep, target the range high (2R at least), half off at 2R', 'Chart Fanatics', ('XAUUSD',)),
    ('YM-07', 'Gold 15-minute gap tapped after the 10:00 New York open: 1-minute candle body closes through the last opposite gap, stop at the manipulation extreme, 1:2', 'JackTrades', ('XAUUSD',)),
    ('YM-08', "Gold 5-minute Silver Bullet: previous day's high/low swept in a New York window (03-04, 10-11, 14-15), a structure shift with displacement, limit into the fair value gap, stop past its first candle, target the opposing liquidity", 'Funded Trading Plus', ('XAUUSD',)),
    ('YM-09', "Gold 15-minute structure break after the previous day's high (low) is taken: sell (buy) the close through the last swing low (high); stop on the extreme of the take, 1:1", 'The Novel Trading', ('XAUUSD',)),
    ('YM-10', 'Gold New York open: London (02:00-05:00) high/low swept after 07:00 New York, first 5-minute candle back inside with a strong body; stop beyond it, 1:3 or the London extreme at 1:5 or more', 'RBI FOREX', ('XAUUSD',)),
)
for _sid, _name, _ch, _mkts in YG100_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YG100, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Gold scalping list (backend/research/youtube_gold_scalp_2026_12, 10 Dec 2026): the owner's 100-video list of gold scalping
# sources, read in sets of about ten channels. Each complete method is written as exact rules (read/<video>.json:
# E stated, I inferred, each with its video time; the A rules the code assumed are in each record's assume list),
# checked for look-ahead and fills, version v1, backtested on five years of spot gold (gsc_backtest.py). A video an
# earlier collection already trades is linked to that book, never booked twice. Each set trades from its own start
# (settings.ygs_start(set)), flat at the start, Rs 10 lakh each, on Delta Exchange's XAUTUSD candles with simulated
# orders only; new entries obey their own switches (cycle._ygs_gate, premium_meta ygs_controls), exits never do.
YGS = "youtube_gold_scalp"
YC_SOURCES = YC_SOURCES + (YGS,)
YGS_STRATEGIES: tuple = ()
YGS_SET: dict = {}                                   # strategy id -> the set it came in (its start)
YGS_SET01 = (
    ('GS01-1', "Gold 1-minute VSA scalp on the 1-minute structure's side: a close beyond the last opposite candle starts the pullback, a low-volume momentum close beyond its biggest-volume candle (sells also under the EMA 5); stop past the pullback extreme, 1:2, break-even at 1:1", 'The Forex Guide', ('XAUUSD',)),
    ('GS04-1', 'Gold 5-minute pullback in a lower-high / lower-low trend below the 50 MA into a broken swing low or the MA, one or two bearish candles closing back below it; stop above the level and the MA, target the low the pullback started from (mirror for buys)', 'AM Trading Tips', ('XAUUSD',)),
    ('GS07-1', "Gold 1-minute liquidity sweep reversal: a candle takes the previous candle's high (low) and closes back below (above) it, then a close through that candle's low (high); stop past the sweep candle's extreme, 1:1.5", 'CoinSwitch', ('XAUUSD',)),
    ('GS08-1', 'Gold 5-minute fresh close above EMA 8 and 14 (EMA 8 over 14) on the EMA 100 side, in at the next open; stop 2 x ATR (14), targets 1/2/3 ATR with the stop stepped to break-even and TP1, entries 08:00-18:00 WIB', 'JSXPRO ID', ('XAUUSD',)),
    ('GS14-1', "Gold 5-minute Fibonacci pullback: the larger swing's 50% / 61.8% reached, RSI 14 turning back, then a strong large-body candle; stop past the pullback low, target the previous swing high, at least 1:1.5 (mirror for sells)", 'RSI Pro', ('XAUUSD',)),
    ('GS46-1', "Gold 5-minute QQE MOD (RSI 8, smoothing 5) red to blue (blue to red) on the EMA 50's side, then a strong candle closing near its high (low), in at the next open; stop past the most recent swing, 1:2", 'RSI Pro', ('XAUUSD',)),
)
YGS_STRATEGIES = YGS_STRATEGIES + YGS_SET01
YGS_SET.update({_r[0]: 1 for _r in YGS_SET01})
for _sid, _name, _ch, _mkts in YGS_SET01:
    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
YGS_SET02 = (
    ('GS16-1', 'Gold 1-minute EMA 8 over EMA 14 with the Parabolic SAR below price: buy limit at the EMA 14 for the pullback; stop at the SAR dot, target the previous swing high (long only)', 'GeekOnDaily', ('XAUUSD',)),
    ('GS17-1', 'Gold 1-minute EMA 8/21/50 stack, a pullback into the EMA 21-50 zone, then a bullish (bearish) close back beyond the EMA 8 with +DI (-DI) over 25 and rising; stop 3 pips past the candle, 2R, break-even at 1R, London and New York opening hours', 'ForexMindsHub', ('XAUUSD',)),
    ('GS18-1', "Gold 5-minute CCI (200) beyond -50 (+50), a retracement closing through the Donchian (100) midline, then a red (green) candle closing back across it with the CCI still beyond the level; stop past the most recent swing (the retracement's high / low), 1.5R", 'TradeGenius', ('XAUUSD',)),
    ('GS19-1', "Gold 1-hour candle continuation: the previous hour's broken high (low) is the POI for the next hour; on 1 minute a close through it and back, an inverse fair value gap and a close beyond the last candle range; stop past the dip, target the high (low) the pullback came from, break-even at 50%, skip under 1:1; London 2-5 and New York 9-12", 'PRODEL', ('XAUUSD',)),
    ('GS24-1', "Gold 1-minute EMA 9 crossing back above (below) EMA 21 after a correction, on the EMA 200's side, in after the cross candle closes; stop past the correction's low (high), 1:2", 'Modern Scalping', ('XAUUSD',)),
    ('GS26-1', 'Gold 1-minute EMA 200 side: a correction sweeping the last swing low (high), a change of character, then a strong candle bouncing off the EMA 20 in early London / New York; stop past the sweep, half at the nearest previous high (low) with the stop to entry, the rest at 1:2', 'Modern Scalping', ('XAUUSD',)),
    ('GS33-1', 'Gold 15-minute Hull Suite (200) green (red) and the Step-MA Filtered Stochastic (50) bar colour turning red to green (green to red), in after that close; stop at the most recent swing low (high), 1:1.5', 'Forex Strategy Explorer', ('XAUUSD',)),
    ('GS34-1', 'Gold 5-minute MA Ribbon (EMA 100/200) green (red), RSI Swing (8, 80/20) higher low (lower high), then a red (green) Williams fractal arrow on a bullish (bearish) close; stop at the fractal, half at 1.5R, rest at 2R', 'Forex Strategy Explorer', ('XAUUSD',)),
    ('GS35-1', 'Gold 15-minute Williams %R (144) back out of the -95 (-5) zone, then a Follow Line flip red to blue (blue to red) on a bullish (bearish) close; stop at the latest swing low (high), 1:1.5', 'Forex Strategy Explorer', ('XAUUSD',)),
    ('GS51-1', "Gold 2-minute Heikin Ashi close beyond the EMA 50, an opposite-colour pullback, then a no-wick trend candle with RSI (14) beyond 50 and moving the trade's way; stop 3 pips past the pullback, 1.5R", 'ForexMindsHub', ('XAUUSD',)),
)
YGS_STRATEGIES = YGS_STRATEGIES + YGS_SET02
YGS_SET.update({_r[0]: 2 for _r in YGS_SET02})
for _sid, _name, _ch, _mkts in YGS_SET02:
    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
YGS_SET06 = (
    ('GS93-1', 'Gold 5-minute fixed-range volume profile 03:00-07:00 New York (1,000 rows, 70% value area): after 07:00 a close outside the value area, then a close back inside, in at that close; stop one tick past the extreme made outside, 1:2', 'Alexander Schmeichel', ('XAUUSD',)),
    ('GS95-1', 'Gold 3-minute close above (below) the EMA 21 through the last swing high (low) on lower volume than each of the two candles before it, in at that close; stop at the EMA 21, 1:2', 'Unfiltered Finance With Sahil', ('XAUUSD',)),
)
YGS_STRATEGIES = YGS_STRATEGIES + YGS_SET06
YGS_SET.update({_r[0]: 6 for _r in YGS_SET06})
for _sid, _name, _ch, _mkts in YGS_SET06:
    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
YGS_SET07 = (
    ('GS96-1', "Gold 10-minute two-candle reversal after 16:00 IST: a red (green) candle, then a candle breaking its low (high) and closing green (red); buy (sell) the break of that candle's high (low), stop below its low (at its high), 1:1", 'Candle Pe Command', ('XAUUSD',)),
)
YGS_STRATEGIES = YGS_STRATEGIES + YGS_SET07
YGS_SET.update({_r[0]: 7 for _r in YGS_SET07})
for _sid, _name, _ch, _mkts in YGS_SET07:
    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
YGS_SET08 = (
    ('GS101-1', 'Gold 5-minute EMA 35/65 trend, a retest of the EMA band, Stochastic (24, 3, 3) signal line in 75-95 (5-25) with %K below (above) it, the Parabolic SAR flipping above (below) and a candle of that colour; in after it closes, stop at the SAR, half at 1.5R, rest at 2R', 'trader misterius', ('XAUUSD',)),
    ('GS103-1', 'Gold 1-minute CCI (20) divergence at a lower low (higher high), then EMA 5 and 8 crossing EMA 13 into a 5 > 8 > 13 stack (13 > 8 > 5) and a candle of that colour; in after it closes, stop at the last swing, 1:2', 'Forex Strategy Explorer', ('XAUUSD',)),
    ('GS104-1', 'Gold 1-minute EMA 9 above EMA 21 and price above the session VWAP, a pullback to the EMA 9 holding above the VWAP, a bullish candle; buy stop above its high, stop below the pullback, 1:1.5 (mirrored)', 'Modern Scalping', ('XAUUSD',)),
    ('GS105-1', 'Gold 15-minute sweep of the 07:00-08:30 New York range on the side the previous 13:30 price vs its 20-day EMA allows, the sweep candle or one of the next two closing red (green); stop entry past it, stop past its other end, 6R, break-even at 2R', 'Transparent Fx Academy', ('XAUUSD',)),
    ('GS108-1', "Gold 1-minute Heikin Ashi EMA 9/27 crossover box: a candle forming clear of the crossover candle's box, then a close beyond that candle; stop at that candle, 1:2", 'The Trading Pinnacle', ('XAUUSD',)),
    ('GS112-1', "Gold 5-minute EMA 9 crossing EMA 21 with the 15-minute price over (under) a rising (falling) EMA 21, a pullback to the EMA 9 and a bullish (bearish) engulfing there; stop past the pullback's swing, 1:2", 'Trade With Navtej', ('XAUUSD',)),
    ('GS117-1', 'Gold 15-minute Asian range (Tokyo open to Frankfurt open): after the first close beyond its high (low), a limit back at that edge; stop past the candle that made it, 1:1; written off at 10:00 New York', 'A.C.T. Forex', ('XAUUSD',)),
    ('GS119-1', "Gold 15-minute EMA 9/21 cross, in at the next candle's open; stop 1 ATR, target 1.5 ATR, else out when the EMAs cross back", 'Shaw Trading Room', ('XAUUSD',)),
    ('GS120-1', 'Gold New York 15-minute opening range (09:30-09:45): the first 5-minute close outside it, stop on the far side, 2R; one trade a day, none after 12:00, out at 12:00', 'Emanuele Calcina', ('XAUUSD',)),
    ('GS121-1', 'Gold 1-minute three red (green) candles each touching the lower (upper) Bollinger band, then a fourth candle whose body engulfs all three; in at its close, stop one tick past it, 1:2', 'FX Playbook', ('XAUUSD',)),
    ('GS125-1', "Gold 1-minute previous-day low (high) sweep: two green (red) candles, the second's body closing past the first's high (low); stop past the lower (higher) of the first candle and the one before it; target the swing the move came from; two losses end the day", 'Trading Learners', ('XAUUSD',)),
    ('GS127-1', 'Gold 1-minute $10 level breakaway: two closes outside the $1 box of a touched $10 level with the 1/5/15/60-minute candles agreeing, a limit at the box edge for 15 candles; stop $3, stop to entry at $3, out at $6', 'Beyond the Markets', ('XAUUSD',)),
)
YGS_STRATEGIES = YGS_STRATEGIES + YGS_SET08
YGS_SET.update({_r[0]: 8 for _r in YGS_SET08})
for _sid, _name, _ch, _mkts in YGS_SET08:
    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Version 2 (backend/research/youtube_v2_2026_11, 29 Nov - 1 Dec 2026): the owner's 100-channel Indian list
# (list G; batch 1 = channels 1-25), each video read from its captions with the Trading Video Lab and every
# complete method written as exact rules (cards/<video>.txt: E stated in the video with its time, A assumed),
# checked for look-ahead and fills, version v1, not backtested (the owner asked for no backtests). Rs 10 lakh each,
# flat at settings.YC6_START_T, on the desk's own feeds; option books on the recorded NIFTY chain (NIFTY_OPT bought,
# NIFTY_OPTS sold with a margin near SPAN). New entries obey the Version 2 switches (cycle._v2_gate); exits never do.
YC6 = "youtube_v2"
YC_SOURCES = YC_SOURCES + (YC6,)
MONEY["NIFTY_OPTS"] = Money("index", margin=20.0, lot=65, max_open=2)   # sold options: about 20x the premium (~SPAN)
LABEL["NIFTY_OPTS"] = "Nifty options sold (recorded quotes)"
YC6_STRATEGIES = (
    ('EL2-01', "Daily-close trend, continuation through the previous day's high (low) after two closes, half at 1R, rest at 2R (3-minute)", 'Elearnmarkets', ('NIFTY', 'BANKNIFTY')),
    ('EL2-02', "A one-sided first hour, a range of at least two hours, the range's breakout in the move's direction, 2R (3-minute)", 'Elearnmarkets', ('NIFTY', 'BANKNIFTY')),
    ('DE2-04', 'RSI divergence at the 1.27-1.618 extension, an engulfing or hammer candle broken, 1:2 (60-minute, up to 2 sessions)', 'Definedge', ('NIFTY', 'BANKNIFTY')),
    ('PS2-01', 'RSI 70/40: an M top after RSI above 70 (W bottom below 40), its turning candle broken, 20-50 point stop, out at RSI 40 (70)', 'Power of Stocks', ('NIFTY', 'BANKNIFTY')),
    ('PS2-02', 'Daily and last-5-days hourly support / resistance, a 5-minute W (M) there, its middle broken, 2R', 'Power of Stocks', ('NIFTY', 'BANKNIFTY')),
    ('PC2-01', 'Wide first-hour initial balance on a sideways day: fade its high (low) on a rejection candle, 2R', 'Pivot Call', ('NIFTY', 'BANKNIFTY')),
    ('PC2-02', "Counter bull trap (1-minute, short only): a falling 20 MA, a green candle above it, a strong red candle closing below that candle's close, 2R", 'Pivot Call', ('NIFTY', 'BANKNIFTY')),
    ('PC2-03', 'Pivot to pivot: a 5-minute close through a floor-pivot level (the whole CPR), the next level as target', 'Pivot Call', ('NIFTY', 'BANKNIFTY')),
    ('BJ2-02', 'Parabolic SAR flip with the SMA 20/40 cross and price above both, half at 2R, rest on the SAR flip (15-minute)', 'Bharat Jhunjhunwala', ('NIFTY', 'BANKNIFTY')),
    ('GT2-01', 'A gap over 1%, 45 minutes inside the first 15-minute candle, a 5-minute close beyond it, target its size', 'Ghanshyam Tech', ('NIFTY', 'BANKNIFTY')),
    ('GT2-02', 'After 4 falling sessions and a 0.5% gap down, the early 15-minute inside candle broken upward, 2R', 'Ghanshyam Tech', ('NIFTY', 'BANKNIFTY')),
    ('CH2-02', '1-hour RSI zone (RSI vs its 21 smoothing) + 5-minute RSI back across its smoothing from 25 (75), 2R', 'Trading Chanakya', ('NIFTY', 'BANKNIFTY')),
    ('MC2-01', 'Donchian (20) breakout from 9:30, at most 3 signals a day, 50-point stop, 100-point target (5-minute)', 'Marketcalls', ('NIFTY', 'BANKNIFTY')),
    ('MC2-02', 'Hull (36) of RSI (14): long while it rises, reverse to short when it falls (60-minute, always in)', 'Marketcalls', ('NIFTY', 'BANKNIFTY')),
    ('TW2-03', 'Ichimoku Kumo breakout on rising volume with Tenkan, Kijun and Chikou agreeing; out on Chikou, then on Tenkan-Kijun (5-minute, long)', 'Trade With Trend', ('NSE5',)),
    ('BJ2-01', 'RSI (9) above 70 over the 50 EMA, a tight consolidation broken on a momentum candle, 2R (15-minute; shorts mirror)', 'Bharat Jhunjhunwala', ('NSE15',)),
    ('IH2-01', "Supertrend (13, 2) and (10, 4) turning together on the VWAP's side, the signal candle broken, 2R; a second trade only after a stop (5-minute)", 'Intraday Hunter', ('NSE5',)),
    ('CH2-01', "Daily RSI above its average; after three lower 15-minute highs buy the break of a candle's high, 3R", 'Trading Chanakya', ('NSE15',)),
    ('DE2-02', 'BB (20, 2 EMA) all bands rising with the 1.5-band, a high above the upper band; out under the lower 1.5-band on lows (daily)', 'Definedge', ('NSED',)),
    ('DE2-03', 'Weekly BB (50, 1.65): all bands rising, a high above the upper band; out under the lower band on lows', 'Definedge', ('NSED',)),
    ('DE2-05', 'Donchian (20) rising upper band touched, MACD above zero and its signal; out at the 20-day low (daily)', 'Definedge', ('NSED',)),
    ('TW2-01', 'Heikin Ashi pullback on narrow candles, Stochastic (15, 3, 3) below 30, above the 100-day SMA (daily)', 'Trade With Trend', ('NSED',)),
    ('TW2-02', 'Gold: daily Heikin Ashi uptrend, a narrow 60-minute pullback with Stochastic below 30, out on a wide red candle', 'Trade With Trend', ('XAUUSD',)),
    ('BJ2-03', 'Gold: 1-hour structure, a 15-minute FVG retest, a 5-minute inverse FVG closed through, 2R', 'Bharat Jhunjhunwala', ('XAUUSD',)),
    ('CF2-02', "Gap day: the first 5-minute candle's level broken and retested, the ATM option bought toward the gap fill (real NIFTY premiums)", 'Trading Cafe India', ('NIFTY_OPT',)),
    ('CF2-03', 'New day high (low) and an inside candle broken: the ATM call (put) bought, out 8 points beyond the breakout candle or on a 5-minute close against it (real premiums)', 'Trading Cafe India', ('NIFTY_OPT',)),
    ('NM2-01', 'PCR above 1.5 (below 0.70): the ATM call (put) bought at its own VWAP after a pullback, 25% stop, half at 1:1, rest at 1:3 (real premiums)', 'Nitin Murarka', ('NIFTY_OPT',)),
    ('DE2-01', 'ATM straddle sold on a combined-premium Point & Figure double-bottom sell below its VWAP; out above the VWAP or at the P&F stop (Fri, Mon, Tue)', 'Definedge', ('NIFTY_OPTS',)),
    ('EL2-06', "At 9:20 sell the put (call) at the Supertrend strike on the trend's side, 50%/100% stop, out on the option's own Supertrend (expiry day and the day before)", 'Elearnmarkets', ('NIFTY_OPTS',)),
    ('OP2-01', 'ATM straddle sold at 13:00, a 30% stop on each leg, out at 14:55', 'Optionables', ('NIFTY_OPTS',)),
    ('OP2-02', 'Strangle 100 points either side sold at 12:30, a 30% stop on each leg, out at 14:55', 'Optionables', ('NIFTY_OPTS',)),
    ('AT2-01', 'Option-selling ORB: each ATM leg sold after a further 10% fall below its 9:20-9:55 premium low, 40% stop (0-3 days to expiry)', 'AlgoTest', ('NIFTY_OPTS',)),
    ('AT2-03', 'VWAP straddle: the ATM straddle sold on a 5-minute close of its combined premium below its VWAP, bought back on a close above it, re-entered', 'AlgoTest', ('NIFTY_OPTS',)),
    ('SM2-01', 'Wait & Trade straddle: each ATM leg sold after its premium falls 5 points from 9:20, 25% stop', 'Stockmock', ('NIFTY_OPTS',)),
    ('SM2-02', 'Rs 100 call and put sold at 9:19 with 25% stops; a stop closes both and re-enters the next minute, twice a day', 'Stockmock', ('NIFTY_OPTS',)),
    ('QI2-01', 'Plain 9:20 ATM straddle sold, no stop (a 3x safety stop for sizing), out at 15:10', 'QuantInsti', ('NIFTY_OPTS',)),
)
for _sid, _name, _ch, _mkts in YC6_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Version 2, batch 2 (backend/research/youtube_v2_stocks_2026_12, 4-6 Dec 2026): the owner's 100-channel Indian
# stock-intraday list (list J), each video read from its captions (or transcribed on the owner's PC with Whisper)
# and every complete method written as exact rules (cards/<video>.txt: E stated in the video with its time and
# quote, A assumed), checked for look-ahead and fills, version v1, not backtested (the owner asked for none). The same
# Version 2 source and switches as batch 1; Rs 10 lakh each, flat until settings.YC6B_START_T, on the desk's NSE
# stock pools, NIFTY / Bank Nifty minutes and NSE daily bars.
YC6B_STRATEGIES = (
    ('J01-01', "Daily and 30-minute RSI (14) above 50 with MACD (12, 26, 9) crossed above zero, open = low within 0.75% (open = high within 1% for shorts), on NIFTY's side at 09:30; stop-buy over the 30-minute high, stop 0.3% under the day's low, half at 1R, the rest's stop locked at +1R after 2R, the rest to 15:10 (shorts mirrored)", 'Upsurge Club', ('NSE15',)),
    ('J01-03', "15-minute opening range: the first 15-minute close beyond the 09:15-09:30 high or low on volume above the session's earlier 15-minute candles' mean, next open, stop a quarter beyond the range's far end, half at 1R then cost, rest 2R", 'Upsurge Club', ('NSE15',)),
    ('J01-04', "5-minute opening range: the first 5-minute close beyond the 09:15-09:20 high or low on volume above the session's earlier 5-minute candles' mean, next open, stop a quarter beyond the range's far end, half at 1R then cost, rest 2R", 'Upsurge Club', ('NSE5',)),
    ('J01-05', "30-minute opening range: the first 30-minute close beyond the 09:15-09:45 high or low on volume above the session's earlier 30-minute candles' mean, next open, stop a quarter beyond the range's far end, half at 1R then cost, rest 2R", 'Upsurge Club', ('NSE15',)),
    ('J01-06', "Previous day's high or low closed through on 5 minutes (stocks from Rs 900, gap within 2%, no entry cut-off before the 15:10 flat time), next open, stop at the breakout candle's far end, half at 1R then cost, rest 3R; one re-entry after a stop", 'Upsurge Club', ('NSE5',)),
    ('J02-01', "09:15 candle volume above each of its last 3 sessions' first candles, the 10 such stocks with the largest excess over the largest of the three, the 09:15 candle's high (low) broken, stop at its other end, 2R", 'Trading with Groww', ('NSE5',)),
    ('J02-09', "Vibhor Varshney (Groww): daily inside bar, bought at 15:20 when the 15:15 candle closes above the mother day's high within 5 sessions in a trending stock (above a rising 20-day EMA), stop 1% under the mother's low, cost stop at 2R, all out at 3R (long, held overnight)", 'Trading with Groww', ('NSE5',)),
    ('J02-10', "Vibhor Varshney (Groww): the day's first 15-minute inside candle, the first close beyond the mother candle traded on the stock's trend side (20-day EMA), stop at its other end, half at 2R with the stop to cost, the rest 3R", 'Trading with Groww', ('NSE15',)),
    ('J03-01', 'Dhan 9:45 alpha scanner: up 0.5-1.5% at 9:45 on over 10 lakh shares, above the 20-day EMA and the daily Supertrend (10, 3); stop-buy above the 9:15-9:45 high, stop at its low, 2R (long)', 'Dhan', ('NSE15',)),
    ('J03-02', 'Dhan top gainers: up 0.8-3% at 9:30, first 30 minutes skipped, stop-buy above the first 15-minute high from 9:45, stop at its open (green) or low, half at 2R, the rest 3R (long)', 'Dhan', ('NSE15',)),
    ('J03-03', 'Dhan index ORB: NIFTY / Bank Nifty up at 9:30 after a gap-up open, first 30 minutes skipped, stop-buy above the first 15-minute high from 9:45, stop at its open (green) or low, half at 2R, the rest 3R (long, index points)', 'Dhan', ('NIFTY', 'BANKNIFTY')),
    ('J04-06', 'NIFTY first 1-minute range: OCO stop-entries at its high / low until 09:29, stop the other end, 1:1; one reverse trade after a stop (from the second minute after it, target the range from its fill) (1-minute, index points)', 'Trader For Tomorrow', ('NIFTY',)),
    ('J04-14', "30-minute opening range (09:15-09:45): the first 15-minute close beyond it, next open, stop 0.05% beyond the range's other end, target 1:1 (the stop's size)", 'Trader For Tomorrow', ('NSE15',)),
    ('J04-15', "Open high / open low after 15 minutes: the open exactly the day's high (low) at 09:30, short (buy) at 09:30, stop 0.05% beyond the open, no target, out at 15:10", 'Trader For Tomorrow', ('NSE5',)),
    ('J04-16', '30-minute opening range, the trend-day exit: the same 15-minute close entry and stop as J04-14, no target, out at 15:10', 'Trader For Tomorrow', ('NSE15',)),
    ('J05-01', '30-minute hammer at a 10-candle low: stop-buy at its high for 2 candles, stop its low, +2% target (long)', 'Samco Securities', ('NSE15',)),
    ('J07-01', "One-hour strength: a green 60-minute close above the previous day's high, volume at least 1 lakh, RSI (14) above 50, Supertrend (7, 3) up; next open, stop 0.05% under the candle's low, 2R (long only)", 'VB Capital', ('NSE15',)),
    ('J07-02', "One-hour momentum: a green 60-minute close above the previous candle's high and the 5-candle high, +1% on the previous close, RSI (14) above 60, volume at least 3 lakh and above its 10-candle SMA, NIFTY up; next open, stop 0.05% under the low, 2R (long only)", 'VB Capital', ('NSE15',)),
    ('J07-03', "10-minute momentum: three rising closes and three rising volumes, Supertrend (10, 3) up, RSI (14) above 40; stop-buy at the signal candle's high (replaced by a newer signal), stop at its low, 2R (long only)", 'VB Capital', ('NSE5',)),
    ('J07-04', "9:15 candle breakout: the 09:15-09:30 candle green, above the previous day's high, the 5-day high and +1% on the previous close, its 15-minute RSI (14) above 60, volume at least 1 lakh and above the 10-candle 15-minute volume SMA, NIFTY green; buy 09:30, stop 0.05% under its low, out at 15:10 (long only)", 'VB Capital', ('NSE15',)),
    ('J08-01', 'Five 15-minute candles inside the first 15-minute candle: a stop order 0.05% past its high (low) from 10:45, stop past the five candles, out 15:10', 'Lemonn', ('NSE15',)),
    ('J08-02', "VWAP + floor pivots: a 5-minute close through P / R1 / R2 / S1 / S2 on the VWAP's side, stop 0.05% past the VWAP, the next pivot level as target (the video's own 15-stock watchlist)", 'Lemonn', ('NSE5',)),
    ('J08-03', "Volume burst: the 09:15 5-minute candle's volume above every 5-minute candle of the 3 sessions before, the day's 2 largest bursts only; stop orders 0.05% past its high / low, stop at its other end, held to 15:10", 'Lemonn', ('NSE5',)),
    ('J08-04', 'Volume burst, quick exit: the same entry, stop and two-a-day pick, stop to cost at 1R, the whole at 2R', 'Lemonn', ('NSE5',)),
    ('J08-05', "Long-only 45-minute opening range breakout (index): a close above the 09:15-10:00 high, in at the next open, stop 1% under that close, carried until two red 45-minute candles after the entry's session", 'Lemonn', ('NIFTY', 'BANKNIFTY')),
    ('J09-01', "R1 / S1 broken on a 5-minute close (green / red, wick no longer than the body, more volume than the candle before) on NIFTY's side of its previous close: stop order at the candle's high (low), stop at its other end, 1.5R, entries by 13:30", 'A&A Trading Blog', ('NSE5',)),
    ('J09-02', "The 09:15 5-minute candle closes above the previous day's high (open Rs 85-1000, last week's volume over 20 lakh): stop-buy 10 paise above its high on the 2nd or 3rd candle, stop 10 paise under its low, 1:1, long only", 'A&A Trading Blog', ('NSE5',)),
    ('J09-04', 'Heikin Ashi (15-minute): a green (red) doji, then a no-wick bullish (bearish) candle fully above (below) the EMA 50 of the HA close, in at the next open, stop 0.05% past its HA low (high), out on the opposite-colour doji', 'A&A Trading Blog', ('NSE15',)),
    ('J10-03', 'Daily 5 EMA alert candle (high below the EMA 5) with RSI (14) at most 40 and a lower wick longer than the upper, stop-buy at its high next session, stop its low, 1R', 'Stock Investment Academy - Amar Bhatia', ('NSED',)),
    ('J10-04', "First 15-minute candle's high / low broken during the next 15-minute candle (stop-entries both sides), stop its other end, 1R", 'Stock Investment Academy - Amar Bhatia', ('NSE15',)),
    ('J10-05', "15-minute inside bar on the 10 top gainers / 10 top losers at 09:30: the next candle breaks the baby's high (low), stop the mother's low (high), 1R", 'Stock Investment Academy - Amar Bhatia', ('NSE15',)),
    ('J10-06', "Daily inside bar: stop-buy at the baby's high next session, stop the mother's low, 1R (long)", 'Stock Investment Academy - Amar Bhatia', ('NSED',)),
    ('J11-05', 'Streak ORB (CNC): 5-minute close crossing above the 09:15-09:30 high, stop 5%, target 10% from the fill, held overnight (long)', 'Streak', ('NSE5',)),
    ('J11-06', "Streak previous day high breakout (CNC): 15-minute close crossing above the previous day's high, stop 4%, target 8% from the fill, held overnight (long)", 'Streak', ('NSE15',)),
    ('J11-07', 'Streak price and volume breakout (CNC): daily close crossing above the EMA 200 on volume above the 10-day high, stop 5%, target 15% from the fill (long)', 'Streak', ('NSED',)),
    ('J12-03', "First 15-minute range broken, entry when the third 5-minute candle closes beyond the second on the VWAP and EMA (89) side (25 most liquid); stop above the day's high (short) or at the range's low (long); out on a close back across both", 'Definedge', ('NSE5',)),
    ('J16-04', 'Morning top-5 gainer (loser) at 09:30, first 5-minute close above (below) the 09:15-09:30 high (low) before 12:00, stop beyond the signal candle and the one before, 0.5R trail from 1R, 2R', 'Vivek Bajaj', ('NSE5',)),
    ('J20-01', "Blast (daily): a rising 44 SMA (above its value 5 sessions back) and a double bottom - a 3-candle pivot low 5-40 sessions back, the green signal candle's 5-session low within 1.5% of it, a 3% bounce and no lower low between, at most 3% below the SMA; stop-buy at its high for 3 sessions, stop its low, half at 2R, the rest at 3R", 'Siddharth Bhanushali', ('NSED',)),
    ('J22-01', '10-20 swing (daily): a close above the 200 SMA that is the first close above the 30 SMA; buy the next open, stop 10%, target 20%', 'Trading Chanakya', ('NSED',)),
    ('J25-01', 'Daily trend (previous close beyond a rising / falling 10-day EMA) and a 20-session range breakout, then the first 5-minute pullback to the VWAP on no rise in volume: stop-entry past the pullback candle, stop at the VWAP, 2R', 'Stock Pro', ('NSE5',)),
    ('J27-02', "FYERS: 11:00-11:15 NIFTY range, first one-minute close beyond it above (below) the EMA 21 and with the Supertrend (10, 3) agreeing; 92-point stop and target (the webinar's Rs 30,000 on 10 ATM lots)", 'FYERS', ('NIFTY',)),
    ('J27-04', "FYERS (Kirti Agrawal): NIFTY 50 stocks, a power candle starting near the 21 SMA and closing beyond the previous day's high (low) with SMA 21/55/200 all rising (falling), stop past the previous day's level and the 21 SMA, 2R (5-minute)", 'FYERS', ('NSE5',)),
    ('J27-05', "FYERS (Kirti Agrawal): NIFTY 50 stocks, a bull power candle at the previous day's low near the 200 SMA, stop under the 200 SMA (or the candle's low), 2R (5-minute, long)", 'FYERS', ('NSE5',)),
    ('J27-06', "FYERS (Kirti Agrawal): NIFTY 50 stocks, Camarilla reversal on days opening inside L3-H3: a 5-minute rejection of L3 (H3) on NIFTY's side of its previous close, stop past L4 (H4), target just short of H3 (L3)", 'FYERS', ('NSE5',)),
    ('J27-07', "FYERS (Kirti Agrawal): NIFTY 50 stocks, Camarilla breakout, a 5-minute close beyond H4 (L4) with the 20 SMA within 0.5% of the level, on NIFTY's side of its previous close, stop past H3 (L3), target just short of H5 (L5)", 'FYERS', ('NSE5',)),
    ('J28-01', "Upstox: daily close through a swing-high resistance on rising volume, a low-volume retest within 10 sessions, buy-stop above the retest day's high, stop under its low, 2R (NSE daily, long)", 'Upstox', ('NSED',)),
    ('J28-02', 'Upstox (Amit Goel): after a 5-minute close beyond VWAP + 1 SD (- 1 SD) on a volume spike, the first touch of the VWAP with no close through it in between, long (short); out on a close back through the VWAP (a protective stop past the candle and the 1 SD band sizes it); half at 1 SD, stop to cost, rest at 2 SD', 'Upstox', ('NSE5',)),
    ('J28-03', 'Upstox (Amit Goel): VWAP magnet, price walking the 2 SD band with RSI (14) past 30 (70) and fading volume, a candle back inside the band; stop past the 6-candle extreme, half when price reaches the moving VWAP, stop to cost, the rest out on a close back through the VWAP', 'Upstox', ('NSE5',)),
    ('J30-02', 'LearnApp (Prateek Singh): NIFTY 50 stocks above the weekly EMA 55, a stop-buy at the higher of the last two weekly fractal swing highs (renewed weekly until traded through); stop at the latest weekly swing low, raised to each new one (NSE, long)', 'Prateek Singh - LearnApp', ('NSED',)),
    ('J31-02', '5paisa (Ashwani Gujral): first 5-minute candle open = high (low) on 2x volume, the first close beyond its other end by 10:15; stop at its far end; half after six candles in profit, rest by 15:10 (stocks)', '5paisa', ('NSE5',)),
    ('J31-03', '5paisa (Ashwani Gujral): 15-minute opening range (wide ranges skipped), a 5-minute close beyond it on the one-hour side (60-minute close vs EMA 20), stop at mid-range, half after six candles in profit, rest out at 15:10 (indices)', '5paisa', ('NIFTY', 'BANKNIFTY')),
    ('J31-05', '5paisa (Ashwani Gujral): a gap open beyond S2 (R2), the first 5-minute close back across it, stop 0.1% past the level, target the floor pivot (indices)', '5paisa', ('NIFTY', 'BANKNIFTY')),
    ('J31-08', '5paisa (Vishal Mehta): gap fade on NIFTY 50 stocks (for his F&O list), the 5 largest absolute gaps beyond 2%: opening below (above) the previous close is bought (shorted) at the 09:20 open, stop 2% from the fill, out at 15:10', '5paisa', ('NSE5',)),
    ('J35-01', "Pivot Call: the day's lowest 5-minute swing low (highest swing high) broken by a close, the first retest candle closing back below (above) it in the break's colour, stop past the candle and the line, 2R; a second set-up only after a stop (indices)", 'Pivot Call', ('NIFTY', 'BANKNIFTY')),
    ('J40-01', "Day Trader Telugu 2.0: one-hour reference candle (ADX 10 above 30, RSI 10 above 60 or below 40, not the first or last hour, the stop no more than 0.5% of the index), OCO break of its body by 10 (Bank Nifty 20) points until 14:45, stop past the body's other side, stop to cost at 1.5R, trail from 2.5R (indices)", 'DAY TRADER Telugu 2.0', ('NIFTY', 'BANKNIFTY')),
    ('J41-01', 'Trading Panthulu: a session spent inside its first 15-minute candle; next day, when the first 15-minute candle breaks that low (high), sell below (buy above) it, stop at its other end, 1R; gap-down days skipped', 'Trading Panthulu', ('NSE15',)),
    ('J45-01', "The Simple Trade: 09:15-09:30 range, a fresh one-minute close beyond it, stop at the range's other end, exit when the one-minute Supertrend (10, 3) turns against the trade; after an exit the next fresh close either side may trade (two a day at most) (indices)", 'The Simple Trade', ('NIFTY', 'BANKNIFTY')),
    ('J47-01', 'marketfeed Malayalam: Nifty 50 stocks, open = low (high) exactly through 09:30 with NIFTY above (below) its open and previous close, the 09:30 price within half the 10-day mean range of the open, entry at 09:30, stop at the open, raised to each swing high price closes above (lowered to each broken swing low)', 'marketfeed Malayalam', ('NSE5',)),
    ('J50-01', "Tamil Stock Market: the 09:15-09:30 candle green (red) and the 09:30 candle opening above (below) its close, entry at 09:35, stop at the candle's far end, target its full length", 'Tamil Stock Market', ('NSE5',)),
    ('J43-01', 'Fortune Talks: VWAP first pullback, three closes beyond the VWAP, the first touch closing back, stop-entry at the swing high (low) since the run began, stop past the touch candle, out on a close back through the VWAP', 'Fortune Talks', ('NSE5',)),
    ('J43-02', "Fortune Talks: previous-day VWAP dip, after a bullish day closing above its VWAP and its last swing low, the first touch of that level without a close below, buy above the candle, stop under the level; once above today's VWAP, out on a close below it; or at + 2 SD (long)", 'Fortune Talks', ('NSE5',)),
    ('J43-03', 'Fortune Talks: a hammer (shooting star) at the VWAP - 2 SD (+ 2 SD) band, entry beyond it on the next candle, stop past it, target the VWAP', 'Fortune Talks', ('NSE5',)),
    ('J43-04', "Fortune Talks: NR4 / NR7 day closing above its midpoint (above the next session's CPR), a buy-stop above its high for the next session, stop at its low, trailed 1.5 ATR (14) below the best high since entry (NSE daily, long)", 'Fortune Talks', ('NSED',)),
    ('J43-08', "Fortune Talks: full gap beyond the previous day's high (low), after a pullback to it a fresh 5-minute close beyond the first-hour range on volume, stop past the previous day's level (past the breakout candle when the range ends more than 1% beyond that level), 1.5R", 'Fortune Talks', ('NSE5',)),
    ('J43-09', 'Fortune Talks: partial gap, after the first hour a pull-back into the gap zone on lighter volume and a hammer / engulfing candle on rising volume, stop-entry beyond it, stop just past the previous close, 1.5R', 'Fortune Talks', ('NSE5',)),
    ('J46-01', "Smart Trader: 5-minute Supertrend (10, 3) flip with the 1-hour RSI (14) at that moment past 50 on NIFTY's side of its previous close, stop at the Supertrend line, out on the opposite flip or at +1%, entries 09:15-13:00, two a day (none after the target)", 'SMART TRADER', ('NSE5',)),
    ('J52-01', "Heikin Ashi scalp: a fresh Parabolic SAR flip with the candle's colour, SMA 50 and RSI 50 agreeing; stop at the signal candle's low (high), out on the next flip (5-minute)", 'Groww Tamil', ('NSE5',)),
    ('J52-02', 'Pin bar dipping through the Supertrend (10, 3) line and closing back on the trend side: enter next open, stop at its other end, 1:2 (index)', 'Groww Tamil', ('NIFTY', 'BANKNIFTY')),
    ('J55-01', 'First 5-minute candle open = low (high): buy (sell) at 09:20, stop 0.1% beyond the candle, 3R', 'Groww Kannada', ('NSE5',)),
    ('J55-02', 'Open = low (high) first candle, entered when the Supertrend (7, 3) agrees within the first three candles, stop 0.1% beyond the first candle, 3R', 'Groww Kannada', ('NSE5',)),
    ('J55-03', 'Open = low (high) first candle with a fixed 1% stop and a 1:2 target', 'Groww Kannada', ('NSE5',)),
    ('J55-04', 'Triple SMA 10/20/42: the fast crossing both (a cross since the previous afternoon confirmed on the 09:20 candle), stop-entry beyond the candle, out when the fast meets the medium (09:20 gainers long, losers short)', 'Groww Kannada', ('NSE5',)),
    ('J55-05', "Heikin Ashi scalp: SMA 200 side, Supertrend (10, 3), RSI 50 and the candle's colour all agreeing; Supertrend stop, out on the first breach", 'Groww Kannada', ('NSE5',)),
    ('J57-02', 'Second 30-minute candle (09:45-10:15): stop-buy at its high, stop-sell at its low (one cancels the other), 5% stop (Rs 500 on Rs 10,000), held to 15:10 (NIFTY 50 stocks)', 'PaisaToBanega', ('NSE15',)),
    ('J57-03', 'Sixth 30-minute candle (11:45-12:15, the afternoon candle): stop-buy at its high, stop-sell at its low (one cancels the other), 5% stop (Rs 500 on Rs 10,000), held to 15:10 (NIFTY 50 stocks)', 'PaisaToBanega', ('NSE15',)),
    ('J57-04', "The 12 PM 15-minute candle: stop-buy 0.05% above its high, stop-sell 0.05% below its low, each stopped at the other's level; after a stop the other side (the counter trade); held to 15:10", 'PaisaToBanega', ('NSE15',)),
    ('J58-01', 'Opened below the daily pivot (not below S1), a 5-minute close back above it: stop-buy above the candle, swing-low stop, half at R1, rest R2 (long only)', 'Alice Blue', ('NSE5',)),
    ('J59-01', '5 EMA untouched candle: OCO touch of its high / low, stop at the other end, 1:1; after a stop, the reverse at the other edge for twice the box (index)', 'Alice Blue Telugu', ('NIFTY', 'BANKNIFTY')),
    ('J59-03', 'CPR side and Supertrend (10, 3) side already agreeing, an engulfing / hammer retesting the Supertrend or the CPR: stop-entry beyond it, stop its other end, trailed candle to candle (index)', 'Alice Blue Telugu', ('NIFTY', 'BANKNIFTY')),
    ('J60-02', "First 15-minute range broken by a 15-minute close on the VWAP's side: enter next candle, stop beyond the breakout candle, 2R; once more the other way when the day's opposite extreme later breaks", 'Breakout with Motilal Oswal', ('NSE15',)),
    ('J60-03', '09:15-09:35 range, a 5-minute close beyond it, 30-point stop (half a very large first candle), 1.5R; then the reverse (after a target or a stop) or the same side again (after a stop) (index)', 'Breakout with Motilal Oswal', ('NIFTY', 'BANKNIFTY')),
    ('J67-01', "Supertrend (10, 3) turning up with price above VWAP, RSI 30-50 and a volume rise: buy, stop at the candle's low, out on the turn down (long only)", 'Stock Market Telugu Tips', ('NSE5',)),
    ('J69-01', "Gap fade with NIFTY's side: the pool's largest gap against the market, a 15-minute close beyond the first candle, stop beyond that candle, target the previous close", 'Mallustocktrader', ('NSE15',)),
    ('J71-01', 'Gainers (losers) ranked 1st-4th at 09:45: a pullback to the EMA 9 with a hammer / marubozu, stop at the EMA 20, half at 2R, rest out on an EMA 20 close', 'Dhan Marathi', ('NSE5',)),
    ('J71-02', 'First 5-minute candle range broken by a close on a stock already 1% up (down), stop at the breakout candle, 2R', 'Dhan Marathi', ('NSE5',)),
    ('J71-03', 'Two or more inside candles after a mother candle: its break enters at the next open, stop at its other end, half 1R, rest 2R', 'Dhan Marathi', ('NSE5',)),
    ('J72-01', '09:15-09:30 range broken (whichever side breaks, the last break counts), a retest of the broken edge closing away with MACD agreeing: enter, stop beyond the retest candle, 2R', 'The Akshay Dutta', ('NSE5',)),
    ('J72-02', 'EMA 9 crossing EMA 21 with the EMA 21 rising (falling), every cross a trade: stop-entry beyond the cross candle, stop at its other end, 2R', 'The Akshay Dutta', ('NSE5',)),
    ('J73-02', "Volume spike opening: the first 5-minute candle's colour sets the side, the second (or third) candle of that colour closing beyond it enters, no big-wick candles, stop beyond the first, swing-to-swing trail, no fixed target", 'Trading Barta', ('NSE5',)),
    ('J76-02', 'Day-high breakout on a 2x volume spurt above the VWAP from 09:45, stop under the VWAP, half at 1R, rest 2R, out on a close under the VWAP (5-minute stocks)', 'Abhishek Kar', ('NSE5',)),
    ('J77-02', "Fibonacci pivot crossed by a 5-minute candle with Supertrend (10, 3) and 15-minute ADX (14) > 20, stop the two candles' low (at most 0.43%), target the next pivot (or 0.43%), cost at halfway, two a day (Bank Nifty)", 'Strategic Stocks (Booming Bulls)', ('BANKNIFTY',)),
    ('J78-02', 'Open = low first 5-minute candle (body 60%+, range under 2%, no gap down): stop-buy at its high for the next two candles (to 09:30), stop its low, 1R, out on a close back under its high', 'Fun Techni By Adarsh', ('NSE5',)),
    ('J79-01', "NIFTY's first 5-minute candle green; among NIFTY's 10 top gainers at 09:20, a green first 5-minute candle under 2%: stop-buy at its high until 10:30, stop its low, out at 13:00", 'King Research Academy', ('NSE5',)),
    ('J79-03', "9:25 setup: NIFTY's first 5-minute candle green; a stock's 09:15 candle red by 0.5%+ and its 09:20 candle green: stop-buy 0.05% above the day's high until 10:45, stop the two candles' low, target 2% (mirror short on a red NIFTY candle)", 'King Research Academy', ('NSE5',)),
    ('J84-01', "NIFTY 50 stock's previous-day 2%+ move: the next day's 15-minute doji broken by a close, out on a 15-minute close back beyond its other end (protective stop twice as far), half at 1:1, rest trailed", 'Nifty Trading by Prabhat Sir G', ('NSE15',)),
    ('J85-01', "Traditional pivots on 5 minutes: a close through P, R1, R2 (down: P, S1, S2) or back above S1, S2 (below R1, R2), its high (low) broken; stop the 5-candle swing (a reclaim: the candle's other end); half at 1:1, the rest to R3 / S3 (a reclaim: the next level), out on a close beyond the previous swing", 'Groww Telugu (Telugu Trader Shyam)', ('NSE5',)),
    ('J86-01', '3-minute Heikin Ashi: EMA 50, RSI 50 and Parabolic SAR agree; stop and trail at the SAR, out on its flip (index)', 'Groww Malayalam', ('NIFTY', 'BANKNIFTY')),
    ('J87-02', "3% movers through the previous day's high (low) at 09:30: a 5-minute close beyond the first 15 minutes with half the body past it, stop the previous 15-minute candle, 1R", 'Dhan Kannada', ('NSE5',)),
    ('J87-03', '20 EMA crossed above a rising VWAP: buy the pullback that touches the EMA, stop 0.1% under the VWAP, target the previous swing high when it is at least 2R away (mirror short), three a day (5-minute stocks)', 'Dhan Kannada', ('NSE5',)),
    ('J90-02', 'Lines at the 09:15-09:20 high and low and one range beyond: 1-minute closes through them (and rejections) inside the outer lines, 20 NIFTY / 35 Bank Nifty points stop and target, no daily cap (index)', 'SAHI', ('NIFTY', 'BANKNIFTY')),
    ('J90-04', "09:15-09:30 range broken by a strong 5-minute candle (the breakout candle itself) above the VWAP with RSI 70+ (mirror below / 30-), stop the candle's other end, 1R", 'SAHI', ('NSE5',)),
    ('J90-05', 'Price above the VWAP + MACD line above its signal + Supertrend (10, 3) green, each signal of today, in any order: in when the last comes true, stop the previous candle, out when the Supertrend flips (5-minute stocks)', 'SAHI', ('NSE5',)),
    ('J93-03', 'Elephant (Marubozu) candle with RSI over 80 (under 20) in the first hour of 1-minute Bank Nifty: its far end broken, stop its other end, out on the opposite extreme / elephant or after 30 minutes', 'Voice of Traders (Spider Software)', ('BANKNIFTY',)),
    ('J96-01', 'First two hourly candles green above the VWAP (red below): after 11:15 the 15-minute VWAP touch that holds, out on a 15-minute close across the VWAP (1% protective stop) or at 15:20', 'Scientific Investor', ('NSE15',)),
    ('J96-04', "Hammer after a steep 5-minute fall: its body's high crossed within 2 candles, stop its low (half body when big), 2R, cost at 1R", 'Scientific Investor', ('NSE5',)),
    ('J97-04', 'RSI (14) holding 60 on 15-minute index bars: the green candle off the 60 line, stop its low, out after 5 candles', 'Malkansview', ('NIFTY', 'BANKNIFTY')),
    ('J98-01', "Gap up 1%+ with a 3x first candle, rejected at the VWAP: short the red breakdown by 10:30, stop the first candle's high, 2R or out after 30 minutes (top-50 liquid stocks)", 'Anant Ladha (with Abhishek Kar)', ('NSE5',)),
    ('J98-02', "Inside 5-minute candle (body not larger than the mother's): OCO break of its high / low (only the gap's side on a 0.3% gap until 10:45), stop its other end, trail 1R behind after 3R; a newer inside candle closes the trade and replaces the orders (index)", 'Anant Ladha', ('NIFTY', 'BANKNIFTY')),
    ('J98-03', "Previous day's high (low) reached: a red (green) close back inside, the next candle red (green) closing beyond it confirms, in at the next open, stop at the extreme since the touch, 2R", 'Anant Ladha', ('NSE5',)),
    ('J100-02', "First 5-minute candle broken by a close by 11:00: stop the breakout candle's other end when it is over 1.5x the first candle's range, else the first candle's other end, 2R", 'Stock Market Telugu Tips', ('NSE5',)),
    ('J100-03', '5-minute VWAP cross: a green candle crossing up, its high broken within 2 candles, stop its low; a red candle closing down through it sells at the next open, stop the previous high; 2R', 'Stock Market Telugu Tips', ('NSE5',)),
    ('J100-04', "Supertrend (10, 3) turning on 5 minutes: in at the next open, stop the previous candle's extreme, 2R", 'Stock Market Telugu Tips', ('NSE5',)),
)
YC6B_IDS = frozenset(_r[0] for _r in YC6B_STRATEGIES)
for _sid, _name, _ch, _mkts in YC6B_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Version 2, list G (backend/research/youtube_v2_g_2026_12, 6-8 Dec 2026): channels 26-100 of the owner's first
# 100-channel Indian list, read like list J (captions or Whisper on the owner's PC), every complete method written as
# exact rules (cards/<video>.txt), reviewed independently (card vs video vs code), checked for look-ahead and fills,
# not backtested (the owner asked for none); plus the list-J strategies coded after list J's release (their first rows
# below). The same Version 2 source and switches; Rs 10 lakh each, flat until settings.YC6G_START_T.
YC6G_STRATEGIES = (
    ('J78-03', "Gap scanner (an open 2.5% beyond the close and beyond the previous day's high / low, a 10-day average range over 2.5%, the first 5-minute candle's volume over the 75 before, the gap not filled in two candles): the 09:25 candle's gap-fill side on a 0.2% touch, its gap-direction side after a 5-minute close 0.2% beyond (next open), whichever first, stop its other end; no target until 13:00, then booked at the morning's high (low) when broken, else held to 15:10; after that stop the other side, 1:2", 'Fun Techni By Adarsh', ('NSE5',)),
    ('J79-05', "ULTA-PULTA: after a 5%+ day (close to close), a next-day open above its high (below its low): sell-stop at that high (buy-stop at the low) re-placed each 5-minute candle until 09:30 (none when the 09:15 candle closes beyond it), stop the session's high (low) so far, target the 5% day's midpoint, out at 15:15", 'King Research Academy', ('NSE5',)),
    ('J79-06', "ULTA-PULTA held open: the same 5%-day gap fade at the previous day's high (low), stop the session's high (low) so far, no target, out at 15:15", 'King Research Academy', ('NSE5',)),
    ('G27-01', 'HVC at the 44 SMA (daily): a green candle with at least twice the 20-session mean volume, its low within 1% of the 44 SMA and its close above it; stop-buy at its high for 3 sessions, stop its low, 2R, out after 10 sessions (long)', 'Siddharth Bhanushali', ('NSED',)),
    ('G27-02', 'HVC breakout (daily): a green candle with at least twice the 20-session mean volume closing above the 20-session high; stop-buy at its high for 3 sessions, stop its low, 2R, out after 10 sessions (long)', 'Siddharth Bhanushali', ('NSED',)),
    ('G27-04', '2MA (daily): after the 44 SMA crosses above the 200 SMA, the first green candle supported on the 44 (low within 1%, close above) with both SMAs rising; stop-buy at its high for 3 sessions, stop its low, half at 3R, the rest at 5R (long)', 'Siddharth Bhanushali', ('NSED',)),
    ('G29-01', "R2 rejection (15-minute): a candle pierces the floor-pivot R2 and closes below it, the next is a shooting star near R2; sell at the next open, stop at the two candles' high, target the R1-R2 midpoint, out 15:10 (short)", 'MarketGurukul', ('NSE15',)),
    ('G31-02', "Anant Ladha's 10 EMA trigger candle (daily stocks): above the 10 EMA, a red candle not touching it; stop-buy at its high next session, the stop on the moving 10 EMA line (raised to each day's value), 3R (long)", 'Pushkar Raj Thakur', ('NSED',)),
    ('G33-06', 'Golden cross (daily stocks): buy the next open after the 50 EMA closes above the 200 EMA with the close at or above the 50 EMA; out at the next open after a daily close below the 50 EMA; no target, 10% protective stop for sizing (long)', 'Learning Markets With Manish', ('NSED',)),
    ('G36-01', "VRS (5-minute index): the 9:15, 9:20 and 9:25 candles close outside the Bollinger Band (20, 2) on one side, the last two bodies inside the first's body; a first body of up to 35 NIFTY points traded on its far end's break, a bigger one at its midpoint (orders to 11:00); stop the first candle's other end; half at the middle band, the rest at the opposite band", 'Harsh Bhagat', ('NIFTY', 'BANKNIFTY')),
    ('G36-02', 'BIG BOX (NIFTY 5-minute): after a Bollinger squeeze, a green close above the upper band with RSI (14) below 60 (a red close below the lower band with RSI above 40); a stop-entry at its high (body low) for the next candle; stop its other end; out when the RSI cuts its 14-period average against the trade', 'Harsh Bhagat', ('NIFTY',)),
    ('G37-01', "Heikin Ashi + EMA 9/20/50 (5-minute stocks): after the 9 EMA crosses above (below) both the 20 and the 50, the next HA candle closing green (red), without a wick on its far side, beyond the crossover candle's HA high (low) is bought (sold) at its close; stop at the crossover candle's HA low (high), trailed under each candle; no target, out 15:20", 'Apna Trader', ('NSE5',)),
    ('G39-01', "Morning reversal candle at a level (5-minute index, to 12:00): price comes to the previous close, the day's open or a Bank Nifty 500-point level from the trade's side and a pin bar, marubozu or indecision candle forms within 0.05% of it, confirmed by the next close beyond it; stop 0.05% beyond the level / candle, 40 points", 'PKR Trading', ('BANKNIFTY', 'NIFTY')),
    ('G39-07', "Market-structure dual trap (5-minute index): after a break of structure, a change of character undone within 6 candles by a close back beyond the CHoCH level, with the 30-minute candle of the trap's extreme a long-wick rejection that swept the candle before; in at the next open, stop 0.05% beyond the trap's extreme, 2R", 'PKR Trading', ('BANKNIFTY', 'NIFTY')),
    ('G39-08', "Parabolic-break fade (5-minute index): three strong same-colour candles close through the previous close, the day's open or a Bank Nifty 500-point level; the first close back across it on a strong candle of the other colour is traded at the next open, stop 0.05% beyond the level, target the nearest swing", 'PKR Trading', ('BANKNIFTY', 'NIFTY')),
    ('G44-04', "Box swing (daily stocks): after a 52-week high, a box of 4-20 sessions whose top is tested again within 1% and whose support holds on closes; a stop-buy at the top each next session, stop the last box candle's low, target the box's height above the top (long)", 'Vijay Thakkar', ('NSED',)),
    ('G45-02', "3 Aces (15-minute stocks, held overnight): yesterday's close above the 15-day SMA + 1%; the first 15-minute close above yesterday's VWAP and the 25 candles' high is bought; out at the next open after a 15-minute close below the previous day's VWAP (it changes each session), a 1% protective stop under it for sizing; no target (long)", 'Kunal Saraogi', ('NSE15',)),
    ('G47-02', "Bollinger Bands + three-candle rule (NIFTY 15-minute): a candle reaches the upper band and closes back inside, the next has a lower high, a lower low and a close below its low (mirror at the lower band); in at the next open, stop the reversal candle's extreme, half at the middle band, the rest at the opposite band or on an opposite reversal candle, out 15:10", 'Ashish Kyal', ('NIFTY',)),
    ('G53-01', "Theta Gainers: three weekly inside bars (a mother week and at least two weeks inside it) after a rise; a green daily close above the mother's high buys next open, out on a daily close below its low (protective stop 2% under), target 1:3 from the range's low (long, NSE daily)", 'Theta Gainers', ('NSED',)),
    ('G56-03', 'Quantsapp triple Supertrend (10, 3), (11, 2), (12, 1) on 15 minutes: the candle on which all three turn to its side (green long, red short), a stop-entry past its high (low) for 3 candles, out on a 15-minute close beyond any one Supertrend (protective stop at the widest line); stocks', 'Quantsapp', ('NSE15',)),
    ('G56-04', 'Quantsapp triple Supertrend (10, 3), (11, 2), (12, 1) on 15 minutes: the candle on which all three turn to its side, a stop-entry past its high (low) for 3 candles, out on a 15-minute close beyond any one Supertrend (protective stop at the widest line); NIFTY / Bank Nifty points', 'Quantsapp', ('NIFTY', 'BANKNIFTY')),
    ('G60-01', "Unofficed golden-ratio breakout: the previous close plus / minus 61.8% of (the previous day's range + the first 10-minute range) broken from 09:25, stop 0.5%, target 2%, one trade a day (Bank Nifty points)", 'Unofficed', ('BANKNIFTY',)),
    ('G61-03', "LearnApp's ChatGPT-built momentum rule: a daily close above the upper Bollinger band (20, 2) with RSI (14) above 70 buys next open, stop at its low, target 2R (long, NSE daily)", 'LearnApp', ('NSED',)),
    ('G61-04', "LearnApp hidden bullish divergence: a daily close dipping to a higher low than the last swing low of the closes while RSI (3) makes a lower low, the 5 EMA and the close above the 13 EMA of the highs (the weekly 5 EMA above the weekly 13 EMA of the highs too); stop-buy 0.1% over the candle's high for up to 3 sessions, stop 0.1% under its low, 2R, to cost at 1R (long, NSE daily)", 'LearnApp', ('NSED',)),
    ('G62-03', "Upsurge Club (Jyoti Budhia): on a morning with NIFTY up at 09:30, a top-10 gainer whose open is its low (within 0.5%): stop-buy over the first 15-minute candle's high, stop its low, locked at 2R once 2R is reached, trailed under 15-minute swing lows, out by 15:20 (long)", 'Upsurge Club', ('NSE15',)),
    ('G65-01', "Josh Talks (Pooja Wadhwa): the 09:30-09:45 candle's high or low broken (one order cancels the other), stop at its other end, target 100 points, one trade a day (Bank Nifty points, her futures version)", 'Josh Talks Stock Market', ('BANKNIFTY',)),
    ('G71-01', "marketfeed OHL: NIFTY 50 stocks whose open is the day's high (low) within 0.06% at 09:45, NIFTY on the same side of its open; while the open is still the day's high (low), the day's low (high) broken, stop beyond the day's high (low), 1.5R (5-minute)", 'marketfeed', ('NSE5',)),
    ('G71-02', "marketfeed (Darshan Rathod): NIFTY's 09:45-10:00 candle broken by 5 points either way (one order cancels the other), stop at the other side, to cost after 1R, out at 15:15 (NIFTY points)", 'marketfeed', ('NIFTY',)),
    ('G71-04', "marketfeed EMA crossover: EMA 5 crossing EMA 20 on a 5-minute close, next open, stop at the cross candle's low (high) when that is 0.5-1% away, target 1% (stocks)", 'marketfeed', ('NSE5',)),
    ('G71-05', "marketfeed previous range breakout: the previous day's high (low) crossed between 09:30 and 15:00, stop beyond the candle before the breakout, 1.5R (5-minute stocks)", 'marketfeed', ('NSE5',)),
    ('G71-07', "marketfeed NR7 + previous range breakout: on a stock whose previous day was an NR7 day, the previous day's high (low) crossed between 09:30 and 15:00, stop beyond the candle before the breakout, 1.5R", 'marketfeed', ('NSE5',)),
    ('G71-08', "marketfeed Parabolic SAR (start 0.01, increment 0.01): in a SAR phase begun today, the first 5-minute close beyond the previous candle's high (SAR below price) or low (SAR above) enters next open; stop on the SAR, trailed, out on a flip against the trade (a fresh entry may follow), 2R (stocks)", 'marketfeed', ('NSE5',)),
    ('G71-09', "marketfeed Parabolic SAR (start 0.01, increment 0.01) on NIFTY, his own chart: in a SAR phase begun today, the first 5-minute close beyond the previous candle's high (SAR below price) or low (SAR above) enters next open; stop on the SAR, trailed, out on a flip against the trade (a fresh entry may follow), 2R (NIFTY points)", 'marketfeed', ('NIFTY',)),
    ('G76-01', 'EMA 200 / EMA 20 trend pullback on 5 minutes: after a close at or below the 20 EMA, a green candle back above it with EMA 20 over a rising EMA 200 (mirror short under a falling one), stop 2 ATR (14), 1:2, entries 09:20-14:00', 'Dhan', ('NSE5',)),
    ('G76-04', "NIFTY 50 stock after a contraction day (previous body at most 1%) closed above R1 and the previous day's high: a 5-minute red pullback candle, then a green close above its open; stop 0.1% under the red candle (under the 09:15 candle too when that is a doji), 1:2, cost at 1:1, entries to 13:30 (mirror below S1 and the previous low)", 'Dhan (Mukul Choudhary masterclass)', ('NSE5',)),
    ('G78-04', 'Varsity EMA 50 / 100 crossover on daily bars (long): buy the next open after the 50 EMA closes above the 100 EMA, sell the next open after it falls below; no target, 15% protective stop for sizing', 'Zerodha Varsity', ('NSED',)),
    ('G80-01', "Intraday RSI (14) divergence on 5 minutes: a low under (or within 0.1% of) the last swing low with a higher RSI, one of the two at or below 30 (mirror at 70); stop-buy 0.2% over the candle's high for the next candle, stop 0.2% under its low, 1:1", 'Upstox', ('NSE5',)),
    ('G81-02', 'EMA 3 / 30 cross on 5-minute index bars: after the cross, the first big candle or hammer (shooting star) on its side sets a stop-entry beyond it for the next candle; out on the opposite cross; 1% protective stop for sizing; entries 09:20-14:45', 'Angel One', ('NIFTY', 'BANKNIFTY')),
    ('G82-01', 'Ichimoku on daily bars (long): after a close at or under the Kijun (26), two closes in a row above it with the future cloud bullish (span A over span B), the close over the Tenkan (9) over the Kijun, the Tenkan rising over 5 sessions and the close not below the plotted cloud; buy the next open, stop at the Kijun, trailed up with it (to the Tenkan while the Kijun is flat); no target', 'ICICI Direct (Dinesh Nagpal webinar)', ('NSED',)),
    ('G82-03', 'Streak bullish engulfing at the 21 EMA (CNC, one-hour candles, NIFTY 50 stocks): after a red hour, a green hour opening below its close and closing above its open, low under the EMA 21 and close above; buy, stop 4%, target 12%, held overnight', 'ICICI Direct (Streak webinar)', ('NSE15',)),
    ('G83-02', "Kotak opening range, cash version (15 minutes): a fresh close beyond the 09:15 candle's range on volume over the 10-candle mean, a stop-entry at that candle's high (low) for two candles, stop at its other end, half at 1R then cost, the rest out on a close 0.05% beyond the previous candle; two stops end the day", 'Kotak Stockshaala (Jyoti Budhia)', ('NSE15',)),
    ('G84-01', 'SMA 50 / 200 positive crossover on daily bars (long): buy the next open after the 50 closes above the 200, the stop at the SMA 200 and trailed up with it; no target', 'HDFC Securities (Sonali Palande)', ('NSED',)),
    ('G89-02', '40 SMA pullback (daily, long): above the SMA 40 with higher swing lows, a day touching the SMA, then a stop-buy at the first swing high after it (one-bar swings); stop the latest swing low, trailed up under each red day followed by a green day; target 2 x (risk + Rs 2)', 'TradeSmart', ('NSED',)),
    ('G89-03', "40 SMA pullback (daily, long), the beginners' exit: the same entry and trailed swing-low stop as G89-02, target 6%", 'TradeSmart', ('NSED',)),
    ('G89-04', 'Lower Bollinger Band (20, 2) pierce, then the latest swing high crossed (daily, long, one-bar swings): stop 0.1% under the latest swing low, target 6%', 'TradeSmart', ('NSED',)),
    ('G89-05', 'Lower Bollinger Band (20, 2) pierce, then the latest swing high crossed (daily, long, one-bar swings): stop 0.1% under the latest swing low, trailed to each new swing low; no target', 'TradeSmart', ('NSED',)),
    ('G87-03', "Moving-average channel pullback (daily, long): channel = SMA 20 of the highs and of the lows, rising; in a higher-high higher-low trend (judged up to the 20-session peak) a pullback closing below the channel (still a higher low), then a close back above it; stop-buy at that day's high for 3 sessions, stop the pullback's low, target the low plus twice the peak-to-valley move, out after two closes below the channel", '5paisa (Ashwani Gujral)', ('NSED',)),
    ('G87-08', "Pivot trend rejection, the sell side (NIFTY, 5 minutes): with the daily pivot below yesterday's and the day before's, a red candle reaching the pivot and closing below it sells at the next open; stop R1, half at S1, the stop moved to S2 once S2 is reached (no fixed target); at most two a day (the second only after a stop); out at 15:10", '5paisa (Ashwani Gujral)', ('NIFTY',)),
    ('G90-02', "Monthly / weekly pivot momentum on 15 minutes (long, held overnight): above the previous month's and week's pivots, a fresh 15-minute close above the monthly R1 with the Supertrend (10, 3) up buys the next open (entries to 14:45); out on a 15-minute close through the Supertrend, half at 1:2 then cost; 1% protective stop beyond the Supertrend line", 'Samco (Yogesh Nanda)', ('NSE15',)),
    ('G96-01', "Open = high / open = low (NIFTY 50 stocks under Rs 10,000): the 09:15-09:20 candle's open at its high sells, at its low buys, at 09:20; stop and target 1% each (Rs 100 on Rs 10,000); out at 15:00", 'Tradetron', ('NSE5',)),
    ('G96-05', "Inside bar on 15 minutes (NIFTY 50 stocks): the 09:30 candle inside the 09:15 candle, a stop-buy at the first candle's high and a separate stop-sell at its low from 09:45, one long and one short a day (a stopped side reverses into the other), stop at the other end, target the high (low) plus (minus) the range (1:1); out at 15:10", 'Tradetron', ('NSE15',)),
    ('G96-06', "Inside bar on 15 minutes (NIFTY 50 stocks), the 1:2 variant: the entries, the one-per-direction rule and the stops of G96-05, target the high (low) plus (minus) twice the first candle's range", 'Tradetron', ('NSE15',)),
    ('G98-04', "First-candle retest on 5-minute index bars: a green (red) first candle, a later green (red) candle closing back from its low (high), buy (sell) at the next open, stop 0.02% beyond that level, target the first candle's high (low); one a day", 'AlgoBulls (price action webinar)', ('NIFTY', 'BANKNIFTY')),
    ('G99-01', 'Streak swing high (CNC, daily): the close crossing above the highest high of the previous 10 days, stop 6%, target 14% from the fill (long)', 'Streak', ('NSED',)),
    ('G99-02', 'Streak upper Bollinger Band breakout (CNC, daily): the close crossing above the upper band (20, 2), stop 5%, target 10% from the fill (long)', 'Streak', ('NSED',)),
    ('G99-03', 'Streak ADX (CNC, one-hour candles): +DI crossing above -DI with ADX (14) above 25, stop 5%, target 10% from the fill, held overnight (long)', 'Streak', ('NSE15',)),
    ('G99-04', 'Streak Aroon (CNC, daily): Aroon Up (14) crossing above Aroon Down, stop 5%, target 12% from the fill (long)', 'Streak', ('NSED',)),
    ('G79-02', 'Donchian 20-day channel breakout (daily, long): a close above the highest high of the 20 days before, the stop at the lower band (the 20-day low), trailed as it rises; no target', 'In The Money by Zerodha (Sandeep Rao)', ('NSED',)),
    ('G79-03', 'Donchian 5 / 20 SMA crossover (daily, long): buy the next open after the 5-day SMA crosses above the 20-day, sell after it crosses back below; 10% protective stop for sizing', 'In The Money by Zerodha (Sandeep Rao)', ('NSED',)),
    ('G96-03', 'NR4 breakout (cash stocks, intraday): the session after the day with the narrowest range of 4, a stop-buy at its high and a stop-sell at its low (one cancels the other), stop at the other end, 2R; out at 15:10', 'Tradetron', ('NSE5',)),
    ('G96-04', 'NR7 breakout (cash stocks, intraday): the session after the day with the narrowest range of 7, a stop-buy at its high and a stop-sell at its low (one cancels the other), stop at the other end, 2R; out at 15:10', 'Tradetron', ('NSE5',)),
    ('G86-02', 'RSI (14) 50 line (daily, long): buy the next open after RSI crosses above 50, sell the next open after a close with RSI back below 50; a 10% protective stop (it also closes the trade if reached); no target', 'Motilal Oswal', ('NSED',)),
    ('G90-04', 'Father-son RSI swing (daily, long): weekly RSI (14) above 60 (no monthly condition), a daily candle closing with RSI 38-42; stop-buy at its high for the next session, stop at its low, out the next open after a daily close with RSI at 60 or above', 'Samco (Vishal Malkan)', ('NSED',)),
    ('G80-05', 'Supertrend (10, 3) with the 50 EMA (daily, long): buy the next open after the first close above the 50 EMA with the Supertrend on buy; out the next open after a daily close below the Supertrend line; a protective stop 2% under the line (it sizes the trade and also closes it if reached); no target', 'Upstox (Anish Singh Thakur)', ('NSED',)),
    ('G80-06', 'Supertrend (10, 3) with the 200 EMA on 15-minute Bank Nifty candles: the first close above (below) the 200 EMA with the Supertrend on buy (sell) enters at the next open, stop at the Supertrend line, 1:2; candles ending by 14:45, out at 15:10', 'Upstox (Anish Singh Thakur)', ('BANKNIFTY',)),
    ('G90-07', 'Bank Nifty hourly RSI (Vivek Gadodia): on a complete hourly candle RSI (5) above 70 with RSI (14) above 50 buys the next open; out the next open after an hourly close with RSI (5) under 55; long only, held overnight; a protective stop 2% under the fill (it sizes the trade and also closes it if reached)', 'Samco (Vivek Gadodia)', ('BANKNIFTY',)),
)
YC6G_IDS = frozenset(_r[0] for _r in YC6G_STRATEGIES)
for _sid, _name, _ch, _mkts in YC6G_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Version 2, wave H (13 Dec 2026): list-J and list-G strategies coded after list G's start, read from Whisper
# transcripts, each reviewed independently (card vs video vs code), checked for look-ahead and fills, not backtested.
# The same Version 2 source and switches; Rs 10 lakh each, flat until settings.YC6H_START_T.
YC6H_STRATEGIES = (
    ('J17-01', "ACRR on Bank Nifty (5 minutes): a strong 09:15 candle (body at least 60% of its range and twice the ATR 14) sets a line at its close; the next three candles close beyond it; the first retest of the line, a close back beyond it after at most three closes inside enters; stop 0.05% past the retest's extreme; the stop to cost at 1.75R or after half an hour in profit (six 5-minute closes beyond the entry), half at 4.75R, the rest trailed at the last half hour's low (high), out by 15:10 (both sides, index points)", 'Face2Face / Elearnmarkets', ('BANKNIFTY',)),
    ('J17-02', "ACRR on NSE stocks (5 minutes): a strong 09:15 candle (body at least 60% of its range and twice the ATR 14) sets a line at its close; the next three candles close beyond it; the first retest of the line, a close back beyond it after at most three closes inside enters; stop 0.05% past the retest's extreme; the stop to cost at 1.75R or after half an hour in profit (six 5-minute closes beyond the entry), half at 4.75R, the rest trailed at the last half hour's low (high), out by 15:10 (both sides; part 2's at most two trades a day is not applied across the pool)", 'Face2Face / Elearnmarkets', ('NSE5',)),
    ('J17-04', "Stored top gainer (loser) back after a rest day: a top-100 stand-in stock (NIFTY 50 + 50 most traded others) with a 20-day daily volatility above 2.22%, among its group's 10 top gainers of a session two or three sessions back but not yesterday, and again among them at 09:25, at most the two strongest buys and two sells a day; stop-buy above the 09:15-09:25 high (stop-sell below the low) re-placed each candle, stop at the day's low (high) so far, the stop to cost at 1R, held to 15:10 (both sides)", 'Face2Face / Elearnmarkets', ('NSE5',)),
    ('G40-04', "Beginner trap system (5-minute stocks, long): the previous daily close above its 9-day SMA; an intraday selling swing to a swing low under the 09:15 candle's low, then a higher low and a close above the first swing high after it; the next red candle with more volume than the one before (a seller trap) is bought Rs 0.05 above its high within 3 candles (before 14:45, cancelled under its stop), stop at the recent swing low (skipped beyond 3 ATR; after a skipped or failed trap a new close above the high since the break first), target 1:2", 'Ayush Thakur', ('NSE5',)),
    ('G98-05', "AlgoBulls moving averages (Ajay Deokar) on NIFTY's 15-minute candles, positional: simple averages of 5, 13 and 27 closes; the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, at the next open; out and reversed at the next open after the opposite signal; from the first point of profit the stop trails 50 points behind the best price, before that a 250-point protective stop; held across sessions to the opposite signal, the trail or the protective stop (no square-off)", 'AlgoBulls (moving average webinar, Ajay Deokar)', ('NIFTY',)),
    ('G98-06', "AlgoBulls moving averages (Ajay Deokar) on NSE stocks' 15-minute candles: simple averages of 5, 13 and 27 closes; the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, at the next open; out and reversed at the next open after the opposite signal; a 2% protective stop (it sizes the trade and closes it if reached); entries to 14:45, out at 15:10", 'AlgoBulls (moving average webinar, Ajay Deokar)', ('NSE15',)),
    ('G98-08', "AlgoBulls moving averages (Ajay Deokar) on NIFTY's 15-minute candles, intraday: G98-05's signals on candles ending by 14:45 (the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, next open); out and reversed on the opposite signal; from the first point of profit the stop trails 50 points behind the best price, before that a 250-point protective stop; out at 15:10", 'AlgoBulls (moving average webinar, Ajay Deokar)', ('NIFTY',)),
    ('G98-09', "AlgoBulls moving averages (Ajay Deokar) on NSE stocks' 15-minute candles, the long as a short-term swing: the 5 newly above both the 13 and the 27 buys at the next open (any candle; the 15:15 candle's order at the next 09:15 open); out at the next open after a close with the 5 below both the 13 and the 27; a 2% protective stop (it sizes the trade and closes it if reached); long only, held across sessions", 'AlgoBulls (moving average webinar, Ajay Deokar)', ('NSE15',)),
)
YC6H_IDS = frozenset(_r[0] for _r in YC6H_STRATEGIES)
for _sid, _name, _ch, _mkts in YC6H_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), "V0") for _m in _mkts]))
# Index option buying, Version 2 (backend/research/youtube_index_v2_2026_12, 1 Dec 2026): the owner's 100-channel
# list for NIFTY 50, Bank Nifty and Sensex option buying; the videos read from their captions, each complete method
# written as exact rules (iv_spec.py: E stated, I inferred, A assumed, each stated rule with its video time),
# checked for look-ahead and fills and backtested on the recorded chain, version v1. They trade from
# settings.YCI2_START_T, flat at the start, Rs 10 lakh each, on the app's recorded NIFTY option quotes (buys at the
# ask, sales at the bid) with simulated orders only, in their own run (cycle._run_iv2); new entries obey the
# Version 2 switches (cycle._yci2_gate), exits never do.
YCI2 = "youtube_index_v2"
YC_SOURCES = YC_SOURCES + (YCI2,)
YCI2_STRATEGIES = (
    ('DDN-01', "DD Nifty's four indicators on the option's own 5-minute chart: a close above the Supertrend (10, 3), RSI (14) above 70, above the option's R1 and the upper Bollinger Band (20, 2); the call priced nearest 1% of NIFTY; the Supertrend is the stop and the trailing exit", 'Upsurge Club (DD Nifty)', ('NIFTY_OPT',)),
    ('SBH-01', "22 SMA on the option's own chart: NIFTY's second out-of-the-money call and put, a rising 22 SMA with ADX (8) back above 20, a red then a green 5-minute candle held on the MA; buy above its high, stop below its low, 1:2", 'Siddharth Bhanushali', ('NIFTY_OPT',)),
    ('MKV-01', "RSI 60 alert candle on the option's own 15-minute chart: the candle on which RSI (14) breaks above 60, buy above it, stop below it, trail below each candle's low; morning and afternoon zones (ATM call and put)", 'Malkansview (Vishal Malkan)', ('NIFTY_OPT',)),
    ('ALG-01', "VWAP on the option charts: the ATM call and put fixed at 10:00; a 5-minute close above the premium's own VWAP buys, a close below exits; re-entries allowed", 'AlgoTest', ('NIFTY_OPT',)),
    ('RSN-01', "RSI (14) against its 20 EMA on NIFTY's 15-minute and 5-minute charts: both above, the signal candle's high broken buys a Rs 60-100 call on a 100-point strike (both below: a put); out when the 5-minute RSI crosses back, 30% once the 15-minute turns, done by 11:30", 'DeepakWadhwa.Official (Roshan)', ('NIFTY_OPT',)),
    ('LWM-01', "Magic pivot: daily Fibonacci pivots on NIFTY's 5-minute chart; a bullish engulfing at a support buys the ATM call, a bearish engulfing at a resistance the ATM put; stop at the candle's other end, target two levels away and at least 1:2", 'Learn With Mishan', ('NIFTY_OPT',)),
    ('AMT-01', "10% momentum algo: NIFTY's first in-the-money call and put noted at the open; a premium 10% above its opening price buys that option, a 10% stop trailed point for point, out by 15:15; both sides may trade", 'Algo Trading Marathi', ('NIFTY_OPT',)),
    ('TDH-01', "30-minute opening range with a 40% buffer: a candle closing beyond the range plus 40% of its width buys the ATM call (put below), stop at the range's other end, out by 15:15", 'TradeHull', ('NIFTY_OPT',)),
    ('PHN-01', '9:30 make-or-break: a 5-minute close 5 points beyond the 9:15-9:30 range, a retest of the level, entry 15 points beyond it, stop 5 points inside, 1:2 target, two attempts a day', 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PRB-01', '3-minute opening scalp: the smaller body of the first two 3-minute candles, a candle breaking it buys the call or put, stop on a body closed beyond the other side, out by 9:30, once a day', 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('ATN-01', 'Supertrend crossover candle on 5 minutes: its high broken buys the ATM call (low: the put), a 20-point premium stop, out on a close back across the Supertrend, one entry a day', 'AlgoTRONN', ('NIFTY_OPT',)),
    ('MKR-01', "Previous two days' highs and lows: a 5-minute candle closing across one, its high (low) broken by 5 points enters, stop at its other end, half at 50 points, the rest at cost", 'MarketubeRR', ('NIFTY_OPT',)),
    ('ABX-01', "Supertrend side, RSI crossing 50 and ADX above 20 on 5 minutes: the trigger candle's high broken buys, stop below it, 1:2, break-even at 1:1", 'AbhishekXTrades', ('NIFTY_OPT',)),
    ('HMA-01', 'Bollinger (50, 2) touch with RSI above 60 (below 40), MACD and widening bands on 5 minutes, 9:20-13:00; half at 35 points, the rest at 75, out on the 5/15 EMA cross', 'Himanshu Arora', ('NIFTY_OPT',)),
    ('STS-01', 'Supertrend on 3 minutes, calls only: a close above it buys the ATM call, out when it turns red', 'Strategic Stocks', ('NIFTY_OPT',)),
    ('VJI-01', "5 and 20 EMA cross on 3 minutes: the cross with a candle closing beyond the 20 EMA buys the ATM call (put below), stop at that candle's low (high), target 1:1, the first 5 minutes skipped", 'VJINVESTMENT', ('NIFTY_OPT',)),
    ('DKN-01', "10 AM candle: the 10:00-10:15 candle's high or low broken buys the ATM call or put, stop beyond its other side, 1:1; a stopped first trade reverses at once with 1:1.5; two stops end the day", 'Dhan Kannada', ('NIFTY_OPT',)),
    ('DKN-02', '9 / 20 EMA on 2 minutes: after a cross, price back into the gap between the averages buys the slightly in-the-money option, ADX 25-50, stop 15 points, target 15', 'Dhan Kannada', ('NIFTY_OPT',)),
    ('ALT-01', '15-minute opening range with a 0.1% buffer: a 15-minute close above the 9:15-9:30 high x 1.001 buys the ATM call (below the low x 0.999, the ATM put); out on a 15-minute close back inside the range or once NIFTY has run one range width; entries to 14:29, one at a time', 'AlgoTRONN', ('NIFTY_OPT',)),
    ('ANG-01', "Donchian channel (20) on NIFTY 5 minutes: a close above the previous candle's upper band buys the ATM call (a close below the lower band, the ATM put); the middle line is the stop and trails: out on a close back across it", 'Angel One', ('NIFTY_OPT',)),
    ('AWR-01', "VWAP, Supertrend (50, 1.5) and MACD (5, 20, 20) on the ATM call's and put's own 5-minute charts: in a Supertrend up-leg, the first close above VWAP with the MACD line above zero and above its signal line buys that option; out when the Supertrend turns down", 'Analyse with Rajesh', ('NIFTY_OPT',)),
    ('BTM-01', 'Donchian (20) breakout with ADX on NIFTY 5 minutes: a new 20-candle high while the lower band also stepped up within the last two candles and ADX (14) is 20 or more and rising buys the ATM call at the close (the mirror, the ATM put); stop beyond the breakout candle, target 1:1; entries 09:45-14:30', 'BT Money Talks 2.O', ('NIFTY_OPT',)),
    ('DDN-02', 'DD Nifty call setup on NIFTY 3 minutes: a close above the Supertrend (10, 3) with RSI (14) above 75, above the daily R1, above the Bollinger (20, 3.5) upper band and Williams %R above -10 buys the call priced nearest Rs 250; stop 15% under the premium, lifted 15% for each 15% gained; out on a 3-minute close below the Supertrend; up to 10 trades a day', 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-03', 'DD Nifty put setup on NIFTY 3 minutes: a close below the Bollinger (20, 3) lower band with RSI (14) under 25, below the daily S1, ADX (14) under 30 and below the Supertrend (10, 4) buys the put priced nearest Rs 250; stop 20% under the premium; out on a 3-minute close above the Supertrend; up to 10 trades a day', 'Upsurge Club', ('NIFTY_OPT',)),
    ('DML-01', 'EMA 21 / 50 with Stochastic (5, 3, 3) on NIFTY 3 minutes: with EMA 21 above EMA 50, %K above %D (not overbought) and a close above both EMAs buys the ATM call (the mirror, the ATM put); a re-entry needs a new %K / %D cross; stop at the last swing low (high); out on the first close back across EMA 21', 'Dhan Malayalam', ('NIFTY_OPT',)),
    ('DTG-01', "First 15-minute candle colour: a green 9:15 candle's high broken buys the ATM call, a red one's low broken buys the ATM put (a break the other way is ignored); stop at the candle's other end, target its range again (1:1); one trade a day, entries to 14:30", 'Dhan Telugu', ('NIFTY_OPT',)),
    ('EQS-01', "First 3-minute candle colour: a green 9:15 candle's high broken by 9:27 buys the ATM call (a red one's low, the ATM put); the other end broken first means no trade; stop at the candle's other end, target its own range beyond the break (1:1)", 'EQUITY STAR', ('NIFTY_OPT',)),
    ('HPL-01', "First 15-minute candle fakeout: after a 15-minute close above the 9:15-9:30 high, a close back below that breakout candle's low within the next two candles buys the ATM put at the next open (the mirror buys the ATM call); stop at the fakeout extreme, target the breakout candle's range, no trade when the range's far side is under 1:1", 'HOLD with Priyank Live', ('NIFTY_OPT',)),
    ('JRC-01', "First 5-minute candle break and retest: after a 5-minute close beyond the 9:15 candle's high (low), a later candle that trades back to that level but closes beyond it buys the ATM call (put) on its close; stop just beyond the first candle's midpoint, target twice the risk; one trade a day", 'Jesse Rogers | Casper Trading', ('NIFTY_OPT',)),
    ('LMN-01', "First 3-minute candle with a 34 EMA band (EMA of highs, EMA of lows): its high broken while NIFTY is above the upper band buys the ATM call (its low broken below the lower band, the ATM put); stop at the candle's other end, to cost at 0.75 of the risk, target 1:2, out on a 3-minute close back across the band; 09:18-10:15", 'Lemonn', ('NIFTY_OPT',)),
    ('LTB-01', 'Renko on NIFTY (traditional box of 20 points, built on 5-minute closes) with EMA 5: a green brick closing above EMA 5 after a brick at or below it buys the ATM call (a red one closing below, the ATM put); stop 20 NIFTY points; out when a brick closes back across EMA 5', 'The Live Trade Bull', ('NIFTY_OPT',)),
    ('MBL-01', "Expiry-day hero-zero pair: on NIFTY's weekly expiry day from 14:00 buy a call and a put whose premiums total Rs 20-30 (the ATM pair if it fits, else the pair 50, 100, ... points out of the money on each side); no stop - the premium is the risk; both sold when their combined value doubles, else at the close; one pair a day", 'Market Breakout Live', ('NIFTY_OPT',)),
    ('MKF-01', 'ATR Trailing Stop (ATR 21 x 3) on NIFTY 5 minutes: a candle closing above the red line (the line turns green) buys the ATM call at that close; held until a candle closes below the green line; calls only', 'MANKUFIN', ('NIFTY_OPT',)),
    ('MKF-02', "ATR Trailing Stop (ATR 21 x 3) pullback on NIFTY 5 minutes: while the line is green, a red candle touching it and closing above it, then the next green candle's close buys the ATM call; stop at the touching candle's low; out on a close below the green line; calls only", 'MANKUFIN', ('NIFTY_OPT',)),
    ('MLN-01', '09:35 premium momentum: at 09:35 take the call and the put priced nearest above Rs 50; buy either once its premium is 14% above its 09:35 price; stop 20% under the entry, raised 0.75% of the entry for each 1% gained; after a stop, one re-entry on that side in the ATM option once it is 160% above its price at the stop (stop 30%, raised 0.75% for each 2% gained); else out at the close', 'Market Learners', ('NIFTY_OPT',)),
    ('MMR-01', "5 / 20 EMA pullback on NIFTY 15 minutes: in an uptrend a candle touches the 20 EMA, then a green candle closing above the latest red candle's high (and above the 20 EMA) buys the ATM call; stop 5 points below the 20 EMA; out on the first red candle closing below the bull phase's reference low (puts: the mirror)", 'Market Maharathi - ( By Sujeet Singh )', ('NIFTY_OPT',)),
    ('MOS-01', "60-minute opening range: when the 9:15-10:15 range is over 0.5% of the open, the first 1-minute close above it buys the ATM call (below it, the ATM put) before 12:00; stop at the range's other end, held to 15:14", 'Breakout with Motilal Oswal', ('NIFTY_OPT',)),
    ('MOS-02', "30-minute opening range retest: when the 9:15-9:45 range is at most 0.5% of the open, the first 1-minute close beyond it is skipped; after a close back inside, the next close beyond the same side within 60 minutes buys the ATM call (put); stop at the range's other end, held to 15:14", 'Breakout with Motilal Oswal', ('NIFTY_OPT',)),
    ('MOS-03', "5-minute opening range reversal: after a 1-minute close beyond one side of the 9:15-9:20 range, a later close beyond the other side buys that way (a close below the low after an upside break buys the ATM put) before 12:00; stop at the failed side's end of the range, held to 15:14", 'Breakout with Motilal Oswal', ('NIFTY_OPT',)),
    ('MWM-01', "Expiry-day 3 PM hero-zero: from 15:00 to 15:10 a NIFTY print above the day's high (marked at 15:00) buys the ATM call expiring that day (below the day's low, the ATM put); stop 30% under the premium, half booked at +60% with the stop to cost, the rest at +150%", 'Markets With Mack', ('NIFTY_OPT',)),
    ('MWM-02', "Gap-day 30-minute opening range: only when NIFTY opens 0.4% or more from the previous close, the first green (red) 15-minute candle closing above (below) the 9:15-9:45 range, then a print beyond its high (low), buys the ATM call (put); stop 5 points beyond the range's other end; half out at 1:1 with the stop to cost, the rest at 1:1.5; one trade a day", 'Markets With Mack', ('NIFTY_OPT',)),
    ('PHN-02', "ADX / DMI signal candle on NIFTY 5 minutes: the first candle with ADX above 25, +DI above 25 and -DI below 20 marks the signal; a print above its high buys the ATM call (the mirror, below its low, the ATM put); stop at the candle's other end; held to the day's close", 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PHN-03', "15-minute opening range direct breakout: the first 15-minute close above the 9:15-9:30 high buys the ATM call (below the low, the ATM put); stop at the range's other side; out at 15:15; one trade a day", 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PHN-04', "15-minute opening range retest: after a 15-minute close above the 9:15-9:30 high, NIFTY coming back to that high buys the ATM call (after a close below the low, back to the low buys the ATM put); stop at the range's other side; out at 15:15; one trade a day", 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PHN-05', "5-minute opening range breakout on narrow days: only when the 9:15 5-minute candle spans under 0.5% of the open, the first 5-minute close above its high buys the ATM call (below its low, the ATM put); stop at the range's other side; out at 15:15; one trade a day", 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PNT-01', "DD Nifty's four indicators on NIFTY 5 minutes: Supertrend (10, 3) up, RSI (14) above 70, a close above the daily R1 and above the upper Bollinger Band (20, 2) buys the call priced near 1% of NIFTY (the mirror, RSI under 30 below S1 and the lower band, the put); out when the Supertrend flips", 'Proof Not Tips', ('NIFTY_OPT',)),
    ('PRB-02', "2 PM box: the smallest-range 15-minute NIFTY candle before 14:00 is the box; from 14:05 a green 5-minute candle that touches the box high and closes above it buys the ATM call (a red one through the low, the ATM put); stop at the box's other end, target twice the risk, one trade a day", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-03', 'First 15-minute candle 38% lines: up line = high - 38% of its range, down line = low + 38%; a green 5-minute candle touching and closing above the up line buys an in-the-money call (red below the down line, the put); stop on a close beyond the other line; half out at twice the risk, the rest trailed under the last swing', 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-04', "First 15-minute candle 50% level: a 15-minute candle touching the midpoint and closing below it marks its low, and a later red 15-minute close below that low buys the put two strikes in the money (closing above it marks its high, a green close above that high buys the call); stop at the touching candle's other end on a closing basis, target twice the risk; one trade a day", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PTH-01', "Heikin Ashi on NIFTY 15 minutes: the first flat-bottom candle buys the ATM call once RSI (14) is above 50 (the first flat-top, the ATM put once RSI is below 50), entered on that real candle's close; stop at its low (high), target twice the risk", 'PRANAV TRADING HUB', ('NIFTY_OPT',)),
    ('QBL-01', "5 EMA put buy on NIFTY 5 minutes: an alert candle whose low stays above the 5 EMA, the next candle closing below the alert candle's low buys the ATM put at that close; stop above the two candles' highs, target three times the risk; puts only", 'QuantBulls', ('NIFTY_OPT',)),
    ('ROS-01', "Bollinger Bands (20, 2) 'One Man Army' on NIFTY: a candle wholly above the upper band, then the very next candle breaking its low, buys the ATM put (wholly below the lower band and its high broken, the ATM call); stop at the signal candle's other end, target the middle band; 5-minute candles until 9:30, then 15-minute", 'ROSHAN MISHRA 07', ('NIFTY_OPT',)),
    ('SAH-01', 'Three-chart scalp on 5 minutes: NIFTY closing above its 9 EMA while the ATM call closes above its VWAP and the ATM put below its VWAP buys the ATM call (all three the other way buys the put); held until the opposite three-chart close, which reverses the position', 'SAHI', ('NIFTY_OPT',)),
    ('SET-01', "First 15-minute candle breakout: NIFTY trading above the 9:15-9:30 high buys the ATM call (below the low, the ATM put); stop at the candle's other end, target twice the risk on NIFTY, one trade a day", 'Smart & Easy Trade', ('NIFTY_OPT',)),
    ('SHR-01', '9 / 15 EMA pullback on NIFTY 15 minutes: with EMA 9 above EMA 15, a candle dipping to EMA 9 and closing back above it is the signal, and a print above its high buys the ATM call (the mirror, a red candle, the put); stop at its low (high); out on a 15-minute close beyond EMA 15', 'Sharma Research', ('NIFTY_OPT',)),
    ('SHT-01', "First 15-minute candle under 1%: when NIFTY's 9:30 close is within 1% of the previous close, the first 5-minute candle breaking the 9:15-9:30 high buys the ATM call at its close (the low, the ATM put); stop at the candle's other end, target 1% of NIFTY, one trade a day", 'Sahi Trade', ('NIFTY_OPT',)),
    ('SIX-01', "15-minute opening range: the first 15-minute close above the 9:15-9:30 high buys the ATM call (below the low, the ATM put); stop at the range's middle, target twice the risk on NIFTY, out at 15:00, one trade a day", 'StrategyIndex', ('NIFTY_OPT',)),
    ('SPI-01', "Fifth 30-minute candle: after 11:45, NIFTY breaking the 11:15-11:45 candle's high buys the ATM call (its low, the ATM put); stop at the candle's other end, target its own size beyond the level (1:1), one trade a day", 'Sandeep Pai', ('NIFTY_OPT',)),
    ('STX-01', 'Parabolic SAR (0.01, 0.01, 0.2) flip on NIFTY 5 minutes: once the flip candle closes, a break of its high buys the ATM call while RSI (14) is above 60 (its low, the ATM put, RSI below 40); stop 5 points beyond the SAR dot, trailed with it; out when the SAR reverses', 'STOXKART', ('NIFTY_OPT',)),
    ('TCH-01', 'Camarilla S3-R3 with a Fibonacci on 5 minutes: after NIFTY touches S3, a green candle closing above the 0.236 level without reaching 0.382 buys the ATM call (after R3, a red candle closing below its 0.236 buys the ATM put); stop at S3 / R3, half out at 0.5, the rest at 0.618', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TDD-01', "EMA 9 / EMA 15 on NIFTY 5 minutes: with EMA 9 above EMA 15, a green candle closing above EMA 9 buys the ATM call when its high is crossed within three candles (the mirror buys the put); stop at that candle's low (high); out on the first candle closing back across EMA 9", 'Trade With Dr Devendra', ('NIFTY_OPT',)),
    ('TMM-01', '21 EMA on 5 minutes: after a candle closes above the EMA from below, the first red candle within 3 candles that still closes above it is bought on a break of its high (ATM call; the mirror buys the ATM put); stop 1 point under its low, half at 1.5R, the rest at cost or on a close back below the EMA', 'The Millionaires Mind', ('NIFTY_OPT',)),
    ('VPD-01', 'Opening-price ATM option on its own 5-minute chart with EMA 21 and EMA 34: after the premium has closed below both EMAs, the first candle closing above both is the signal; buy the break of its high, stop at its low; out when a candle closes below EMA 21 and the next breaks its low; every new cross re-enters (call and put on their own)', 'Virendra Pandey', ('NIFTY_OPT',)),
    ('VPD-02', "Expiry-day gamma blast: on NIFTY's expiry day the 12:30 ATM call and put, charted together (call + put premium) on 5 minutes with EMA 21; a candle closing above EMA 21 whose high the next candle breaks buys both; stop at the signal candle's low; out when a candle closes below EMA 21 and the next breaks its low, else held to the close; re-entries on fresh signals", 'Virendra Pandey', ('NIFTY_OPT',)),
    ('YTT-01', "First two 15-minute candles' range: the first 15-minute close above it buys the ATM call (below it, the ATM put) at that close; stop at the breakout candle's other end (its middle when the candle is bigger than the range); target the same distance (1:1); one trade a day", 'Yours Telugu Trader', ('NIFTY_OPT',)),
    ('NJO-01', "PCR band of NIFTY's weekly chain on 5 minutes: put OI / call OI (strikes ATM +-600) of 1.00-1.30 buys the ATM call, 0.70 to under 1.00 the ATM put; stop the last 5 candles' low (high), target 1:2, 3 a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-02', "Ichimoku 9/26/52/26 on NIFTY 5 minutes: the first close with conversion > base, close > the close 26 back and a green cloud buys the ATM call (mirror: the put); stop the last 5 candles' low (high), target 1:2", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-03', 'Parabolic SAR (0.02, 0.02, 0.2) on NIFTY 5 minutes: the close of a candle whose dots flip below price buys the ATM call (above: the put); stop on the SAR, moved each candle; out when hit, then the reverse', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-04', "Floor pivot P = (prev H + L + C) / 3 on NIFTY 5 minutes: the 09:20 close above P, or a later close crossing above it, buys the ATM call (below: the put); stop the candle's other end, target 1:2, 3 a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-05', "NIFTY 5-minute level breakout: a close across the previous day's or 9:15-9:30 high/low, then a print beyond that candle in the next one buys the ATM call (put); 10% buffer stop; 2R if no level is in the way", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-06', 'SMA 50 cross on NIFTY 5 minutes: a close across it, then a print beyond that candle in the next one buys the ATM call (put); stop 10% of its range beyond its other end; out on a close back across', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-07', "EMA 50/100 + Stochastic (14, 3, 3) scalp on NIFTY 1-minute prints: %K crossing %D on the EMAs' side buys the ATM call (put); stop the last 5 prints' extreme, skipped at 0.14%+; 1R; out after 10 minutes", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-08', "Hammer with volume on the ATM option's own 5-minute chart: after a close below the premium's EMA 50, a hammer whose volume beats its 20-candle average buys that option; stop the hammer's low; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-09', "Five bullish patterns on the ATM option's own 15-minute chart: under its EMA 50, a hammer, inverted hammer, engulfing, harami or 3 soldiers on high volume, then a green candle, buys it; lowest-low stop; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-10', "EMA 50 cross on NIFTY 15 minutes: a close above EMA 50 after one at or below it buys the ATM call (the mirror, the ATM put); stop at that candle's low (high); target 2R; 3 trades a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-11', "EMA 7 / 21 cross on NIFTY 5 minutes: EMA 7 crossing above EMA 21 buys the ATM call at that close (below, the ATM put); stop at the cross candle's low (high); out on a close back across EMA 7 or at 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-12', "EMA 200 break on NIFTY 5 minutes: a close below EMA 200 after one at or above it buys the ATM put (the mirror, the ATM call); stop at that candle's high (low); target 2R; 3 trades a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-13', 'MACD (12, 26, 9) on NIFTY 5 minutes: after a cross up, the first close with the histogram at least its 20-candle mean buys the ATM call (mirror: put); stop the 5-candle low (high); 2R or the opposite cross', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-14', "MACD (12, 26) line zero cross on NIFTY 5 minutes: the MACD line closing above zero buys the ATM call (below zero, the ATM put); stop the last 5 candles' low (high); out at 2R or on the opposite zero cross", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-15', "Bollinger (20, 2) turn on NIFTY 5 minutes: a lower-band touch, a close back inside, then a green close inside buys the ATM call (mirror: put); target the other band; stop the 3 candles' low (high)", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-16', 'Bollinger (20, 2) squeeze on NIFTY 15 minutes: after the narrowest width of 20 candles, a close above the upper band buys the ATM call (below the lower: put); stop its low (high); out on a close back inside', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-17', 'Heikin Ashi on NIFTY 5 minutes: the first HA close over EMA 20 with Stochastic 14,3,3 and 5,3,3 (all 4 lines) over 50 buys the ATM call (mirror: put); stop its HA low (high); out across EMA 20 or a 1R trail', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-18', 'Hammer after a fall on NIFTY 15 minutes: a hammer (lower wick >= 2x body, upper wick <= 25% of range) after a close below EMA 50 buys the ATM call at its close; stop its low; target 2R; calls only', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-19', "Hammer / shooting star on NIFTY 5 minutes: after a close below EMA 50, a hammer's high broken in the next candle buys the ATM call (mirror: a shooting star's low, the put); stop its other end; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-20', "Inverted hammer / hanging man on NIFTY 5 minutes: after a close below EMA 50, an inverted hammer's high broken in the next candle buys the ATM call (a hanging man's low: the put); stop its other end; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-21', "Engulfing on NIFTY 5 minutes: a green candle engulfing a red one closed below EMA 50, its high broken in the next candle, buys the ATM call; stop its low (mirror: the put, stop the green's high); 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-22', "Harami on NIFTY 5 minutes: a big red candle closing below EMA 50, then a green one inside its body; its high broken in the next candle buys the ATM call, stop the big candle's low (mirror: the put); 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-23', 'Piercing line / dark cloud on NIFTY 5 minutes: a big red candle below EMA 50, then a green one opening at or under its close and closing above its middle buys the ATM call (mirror: put); stop its low; 2R', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-24', "Morning / evening star on NIFTY 5 minutes: a big red candle below EMA 50, an even-wicked doji, then a green candle at least as big buys the ATM call at its close (mirror: put); stop the doji's low; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-25', "Double bottom / top on NIFTY 5 minutes: today's two latest fractal lows within 0.15%, the first below EMA 50; a close above the high between them buys the ATM call (mirror: put); stop its low; target the height", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-26', 'Support bounce on NIFTY 5 minutes: a candle touching the latest unbroken fractal low and closing above it buys the ATM call (mirror at the fractal high: put); stop its low (high); target the other level or 2R', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-27', "Level break on NIFTY 5 minutes: a close below the latest unbroken fractal low buys the ATM put; two closes above the latest unbroken fractal high, the ATM call; stop the signal's other end; next level or 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-28', 'Day Sniper on NIFTY 15 minutes: on a gap-up day (9:15 candle wholly above the prior 15:15 one) a print at or below the 9:15 close by 9:44 buys the ATM call (gap down: the put); stop its low (high); 2R', 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-29', "Gap-day 9:15 candle breakout on NIFTY 15 minutes: on a gap-up day a close above the 9:15 candle's high buys the ATM call (gap down: below its low, the put); stop its other end; out on a reversal pattern", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-30', "Gap-day 9:15 candle break on NIFTY 15 minutes: on a gap-up day the first print above the 9:15 candle's high buys the ATM call (gap down: below its low, the put); stop its other end; target 2R; one a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-31', "Range breakout on NIFTY 5 minutes: 2 fractal tops and 2 bottoms within 0.15% each; a close above (below), no taller than the range, on ATM call (put) volume over its 20-bar mean buys; stop the candle's other end; 2R", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-32', "9:20 VWAP + EMA 7 on the option's 5-minute chart: a NIFTY gap up (down) picks the 09:15 ATM call (put); its green first candle rises through its VWAP, EMA 7 below it: a high break buys; stop its low; 1R trail", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('NJO-33', "9:20 VWAP + EMA 7 (2024) on the 09:15 ATM call's and put's 5-minute charts: a green first candle rising through its VWAP, EMA 7 below its close: the first high break buys; stop its low; 2R; one a day", 'Neeraj joshi', ('NIFTY_OPT',)),
    ('ANG-05', "RSI (10) arms the Donchian (20) middle line on NIFTY 5 minutes: after RSI under 30, a close crossing above it buys the ATM call (after RSI over 70, below it, the put); stop the signal candle's other end, 1R target", 'Angel One', ('NIFTY_OPT',)),
    ('AZT-01', "First 15-minute candle break, 9:30-10:30: a NIFTY print above the 9:15-9:30 high buys the ATM call (below the low, the put) while 5-minute ADX (14) is 20+; stop the range's other end, target 2R; 2 a day", 'A2Z Trading School', ('NIFTY_OPT',)),
    ('BBT-01', "5-minute MACD cross with the hourly DMI side on NIFTY: 60-minute ADX (14) over 20 and +DI over -DI, a MACD cross up buys the ATM call (-DI over, down, the put); stop the last 5 candles' low (high), target 50 points", 'Bulls and Brains Trading Academy', ('NIFTY_OPT',)),
    ('CSP-03', "Premium ORB on the 9:15 ATM call and put: from 9:20 a print above an option's own 9:15-9:20 high buys it (both may run); target +25, stop 20 points raised 5 per 10 gained; day over at -6.67 points", 'CashParency Tv', ('NIFTY_OPT',)),
    ('CSP-04', 'ATM call and put, each on its own 9:16-9:20 premium range: a print above its high buys it; stop the range low, target 2R, one re-entry before 12:45; a 5.33-point day profit locks 4.80, then trails 1:1', 'CashParency Tv', ('NIFTY_OPT',)),
    ('DHN-03', 'EMA 10 / 20 / DEMA 100 pullback on NIFTY 5 minutes: with close > EMA 10 > EMA 20 > DEMA 100, a W off EMA 10 closing above its neckline buys the ATM call (mirror M: put); stop 10, target 20 points; to 14:00', 'Dhan', ('NIFTY_OPT',)),
    ('DHN-04', 'Stochastic RSI (140, 140, 30, 30) + Supertrend (10, 3), NIFTY 5 minutes: a %K cross up under 20, then a close above the line: the ATM call; after 80, the first green candle below it broken: the put; out on a flip', 'Dhan', ('NIFTY_OPT',)),
    ('DTS-01', "EMA 5 / 20 cross, then a swing break on NIFTY 1 minute: after a cross up, a print above the latest fractal high since buys the ATM call (cross down: put); stop the pullback's end, max 30 points; target 1.5R, max 40", 'Day Trader Shubham', ('NIFTY_OPT',)),
    ('HTI-01', "Previous-day-high breakout on NIFTY 15 minutes, calls only: a 15-minute close above the previous day's high, then two more closes above it, buys the ATM call; stop below the breakout candle's low, target 2R", 'How to invest', ('NIFTY_OPT',)),
    ('JBD-01', "EMA 21, RSI (14) and MACD on the ATM option's own 5-minute chart: the first close above EMA 21 with RSI over 70 and MACD above its signal buys that call or put; stop the previous candle's low; 1R trail", 'Jyoti Budhia', ('NIFTY_OPT',)),
    ('KKH-01', 'One NIFTY 3-minute close over the Supertrend (15, 2.5), the upper Bollinger band (20, 2) and the daily R1 with RSI (14) over 70 buys the weekly call near Rs 135; out on a close under the Supertrend or middle band', 'CA Keval Khimsariya', ('NIFTY_OPT',)),
    ('KRA-01', '9:45 ATM call with wait-and-trade on NIFTY: bought once its own premium is 14% above its 9:45 price; stop 77% under, target 49% over the price paid, else out at 15:00; one trade a day, calls only', 'King Research Academy', ('NIFTY_OPT',)),
    ('MWM-05', "First-hour fake-out at the previous day's high (low) on NIFTY 15 minutes: a big-wick candle through it that closes back, its low (high) broken by 10:15 buys the ATM put (call); stop its other end, target 2R", 'Markets With Mack', ('NIFTY_OPT',)),
    ('MYT-01', "First 15-minute candle break on a clear path: a NIFTY print beyond it, past any hourly EMA 20/50 or previous-day level close by, buys the call (put); stop the candle's other end, target twice its size", 'Market Yaatra', ('NIFTY_OPT',)),
    ('OMJ-01', "3 PM break on NIFTY 5 minutes: if the 14:55 candle holds the day's high or low, a 15:00-15:04 print above its high buys the ATM call (below its low: put); stop its other end, 10 points at most; out 15:14", 'Options Money Jain', ('NIFTY_OPT',)),
    ('OP2-03', 'MACD (12, 26, 9) + Supertrend (10, 3), NIFTY 3 minutes: a cross up at -5 or lower within 4 candles of a flip up buys the ATM call (cross down at +5 or higher, flip down: put); stop 5-candle low (high), target 45', 'Options 2.0', ('NIFTY_OPT',)),
    ('P2D-02', "Two green 30-minute opening candles on NIFTY (9:15-10:15), bodies half their range, the second over the first's high: a fall to their midpoint before 14:00 buys the ATM call; stop their low, target 1:2", 'Profit2day', ('NIFTY_OPT',)),
    ('PHN-06', "60-minute ORB with RSI on NIFTY: a fresh 60-minute close above the 9:15-10:15 high with RSI (14) over 55 buys the ATM call (below the low, under 45, the put); stop the range's other side; out at 15:15", 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PHN-07', '60-minute ORB reversal on NIFTY: after a 60-minute close above the 9:15-10:15 range, a print at its low buys the ATM put (after a close below, at its high: the call); stop the other side; out at 15:15', 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PHN-09', 'Trend pullback on NIFTY 5 minutes: with a close above the EMA 50, the Supertrend (10, 1) turning red to green buys the ATM call (below it, green to red: the put); stop the last fractal swing low (high), target 1:1', 'Trading Edge by PhonePe Invest', ('NIFTY_OPT',)),
    ('PRB-09', "Previous day's 15:15-15:30 candle on NIFTY 15 minutes: the first print above its high buys the ATM call (below its low: put), a 9:15 break only past its own high (low); half at 1R, the rest trailed", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PVC-02', "First-candle low retest on NIFTY 5 minutes, calls only: the 9:15 candle green and wholly above the CPR, then a hammer at its low that closes back above it buys the ATM call; stop the CPR's bottom line, target 2R", 'Pivot Call (Vikram Prabhu)', ('NIFTY_OPT',)),
    ('ROS-03', '50 EMA + MACD signal line on NIFTY 15 minutes: a green close over the EMA, signal line and histogram over zero, its high broken by the next candle: ATM call (mirror: put); stop a close back through the EMA, 1R trail', 'ROSHAN MISHRA 07', ('NIFTY_OPT',)),
    ('ROS-04', '50 EMA + MACD signal-line scalp on NIFTY 5 minutes: a green close over the EMA, signal line and histogram over zero, its high broken by the next candle: ATM call (mirror: put); stop its low (high), 1R trail', 'ROSHAN MISHRA 07', ('NIFTY_OPT',)),
    ('SAH-02', "Expiry-day ORB on the ATM call's own 5-minute chart: a close above its 9:15-9:30 high and VWAP with EMA 9 over 21 buys the expiring call; stop 20%, target 20%; entries 9:35-10:25, out at 10:30", 'SAHI', ('NIFTY_OPT',)),
    ('SAM-01', "Supertrend (10, 3) on the ATM call's and put's own charts: the one up on 15 and 5 minutes and within 10% of its day high is bought while the other is down on 15; stop 15%; out on a 5-minute flip down", 'Samco Securities', ('NIFTY_OPT',)),
    ('SBO-01', '9 EMA + daily Fibonacci pivot on NIFTY 5 minutes: a small candle whose body crosses both, its high (low) then broken, buys the ATM call (put); stop its other end, target 2R; one trade a day, a reversal after a stop-out', 'Stock Booster', ('NIFTY_OPT',)),
    ('STB-01', "9 / 20 EMA pullback on the ATM option's own 5-minute chart: EMA 9 over 20, close above EMA 20, ADX 20+; a print back at EMA 20 buys it; out on a close below EMA 20 or at the day's premium high; 3 a day", 'Stock Burner', ('NIFTY_OPT',)),
    ('STC-01', 'Donchian (20) breakout on the EMA 200 side, NIFTY 5 minutes: a close over the previous upper band and the EMA buys the ATM call (mirror: put); stop 1 ATR (14), then a 1R trail; opposite signal reverses; out 14:45', 'Strategy Coders', ('NIFTY_OPT',)),
    ('SWS-02', 'Stochastic, RSI and MACD in turn on NIFTY 5 minutes: Stochastic (14, 3, 3) under 20, RSI (14) up through 50, then a MACD cross up before it passes 80 buys the ATM call (mirror: put); stop the last swing, target 1.5R', 'Switch Stats', ('NIFTY_OPT',)),
    ('TCH-05', "ADX / DMI on NIFTY 60 minutes: +DI above -DI and the ADX, with the ADX above its 7-period SMA, buys the ATM call (-DI on top: the put); stop the day's low (high) so far; out once the ADX closes under its SMA", 'Trading Chanakya', ('NIFTY_OPT',)),
    ('TCM-02', "EMA 9/21 + RSI (14) on NIFTY: 5-minute EMA 9 under EMA 21, a 1-minute RSI touch of 70, then the first red minute with EMA 9 under 21 buys the ATM put (mirror: call); stop that minute's open, target 5R", 'Trader CA Mohit', ('NIFTY_OPT',)),
    ('TGS-01', "Option opening range: at 9:30 the call about 90 points above NIFTY and the put 90 below; the first print 5 points over an option's own 9:15-9:30 high buys it; stop 25, target 50 premium points; 3 a day", 'Telugu Trader Shyam', ('NIFTY_OPT',)),
    ('TMS-01', "Square-number premium breakout: one option below its previous close, the other's 5-minute close above the square nearest its own previous close (or high) buys it; stop 1 square down, target 2 up; 1 a day", 'TamilStock', ('NIFTY_OPT',)),
    ('TNT-01', "9:15-9:30 box of 25% of the daily ATR or more: a big red 5-minute close under a red box, then a print at a red candle's high buys the ATM call (mirror: put) by 10:45; stop the low, target the box top", 'Trading Notes', ('NIFTY_OPT',)),
    ('TSC-01', 'Narrow 5-minute opening range on NIFTY: first candle from 9:25 under 25 points and under the first two; after its break and a retest, a green close above it buys the ATM call (mirror: put); stop the retest, 2R', 'Telugu Stock Channel', ('NIFTY_OPT',)),
    ('TST-03', "EMA 5 / 20 cross on the ATM option's own 5-minute chart: the first candle closing above both, its high broken, buys it (NIFTY on its side of EMA 50); stop its or the prior low; out on the reverse cross", 'The smart trader', ('NIFTY_OPT',)),
    ('TTP-01', '15-minute Heikin Ashi: a doji, a flat-bottom green candle, then the next one over its close buys the ATM call (flat-top red: the put); stop its low (high), 1R trail; out on the other colour or a doji', 'Train to Trade T2T with Pinak', ('NIFTY_OPT',)),
    ('TTS-01', "Big bar on NIFTY 15 minutes: 4 or more small candles at the previous day's or the 9:15-9:30 high or low, then a big candle closing out of them buys the ATM call (put); stop its other end, half off at 2R, rest at cost", 'Trading Techstreet', ('NIFTY_OPT',)),
    ('ZEB-01', "Pivot + EMA 20 on NIFTY 5 minutes: a 9:35 or 9:40 close above the floor pivot and EMA 20 (under R2) buys the ATM call (mirror: put); stop the candle's low, target the next pivot level, out at 9:45", 'Zebu', ('NIFTY_OPT',)),
    ('ANG-02', 'ATM call and put, own 1-minute charts: momentum minute, 2x volume, price over VWAP, NIFTY not breaking its high with 15 points of room; buy a 5-minute swing-high cross; stop 5, target the next high', 'Angel One', ('NIFTY_OPT',)),
    ('ANG-03', "CVDT: a Rs 70-100 weekly option, under its 50 EMA, quiet and dry; momentum minute with 2x volume while NIFTY is not; mark the high, wait for a trap, buy 1.5 above it; stop last 5 minutes' low, target 2R", 'Angel One', ('NIFTY_OPT',)),
    ('ANG-07', "Momentum buy on the weekly call and put nearest Rs 100: a 2x rise, 2x volume and a print over the last swing high buys it; stop the last 5 minutes' low, target 2R; 3 a day", 'Angel One', ('NIFTY_OPT',)),
    ('BJJ-01', "NIFTY 5 min, 200 EMA side: a close through the pullback trendline and a 6-candle base buys next week's ATM put (call); stop the last fractal high (low); half at 2R, rest to cost, out beyond the 10/20 EMA", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BOB-01', 'Narrow-CPR day, NIFTY 5 min: green close above the CPR (trigger), a red, then a green closing above its high buys the ATM call (mirror: put); stop its low (high); half at R1, rest at 80% to R2', 'Bull Of Bengal', ('NIFTY_OPT',)),
    ('CSP-05', "Weekly call and put nearest Rs 180 premium: from 9:30 a print above the option's own 9:25-9:30 high buys it; stop 20 and target 20 premium points, everything out at 9:45; one entry per leg", 'CashParency Tv', ('NIFTY_OPT',)),
    ('DEV-01', '5-min 50% retracement scalp: after a 2-ATR swing, a green (red) candle touching the 50% level and closing beyond it; a print past its high (low) buys the ATM call (put); stop its low (high), 1:2, out in 5 min', 'Trade With Dr Devendra', ('NIFTY_OPT',)),
    ('DEV-02', "9:45 setup on NIFTY: high and low of the 09:30-09:45 candle; a green 3-min close above the high and SMA 20 buys the ATM call (red below the low and SMA 20: put); stop the previous candle's end, 1:2", 'Trade With Dr Devendra', ('NIFTY_OPT',)),
    ('DHV-01', "NIFTY sweep of yesterday's zone high (low), a 5-min close beyond the last fractal low (high), then the print back at the swing's 50% buys the ATM put (call); stop its extreme, target the next zone level", 'Dhruv is Trading', ('NIFTY_OPT',)),
    ('E2C-01', 'Big red first 5-minute candle: price back within 0.05% of its high, never 0.05% under its low, ATM put premium and OI both up over 15 minutes: buy the ATM put; stop its high, target its low; 3 a day', 'Equity2Commodity', ('NIFTY_OPT',)),
    ('KML-01', '9 EMA scalp, NIFTY 5 min with a 15-min side: a candle crossing the 9 EMA, then one breaking and closing beyond its high (low) buys the ATM call (put); stop its low (high), 1:2, out in 10 min, 2 trades a day', 'Kamlainstitute', ('NIFTY_OPT',)),
    ('KML-02', '20 EMA and daily pivot on NIFTY 5 min: below both, a pullback to the 20 EMA and a strong red candle closing below both buys the ATM put (above both: call); stop its high (low), 1:2, no sideways market', 'Kamlainstitute', ('NIFTY_OPT',)),
    ('LMN-03', 'NIFTY 1 minute, 20 EMA over (under) 50 EMA: a bullish (bearish) engulfing pair at the 20 EMA buys the ATM call (put); stop 15, target 30, stop to cost at +15; out by 13:00; 2 a day', 'Lemonn', ('NIFTY_OPT',)),
    ('LWM-02', "Levels every 50 NIFTY points plus the previous day's high, low, close: first touch, or 5-minute cross-and-retest, buys the ATM call (put) with the 50 EMA side; stop 10 points, target 25 points", 'Learn With Mishan', ('NIFTY_OPT',)),
    ('LWM-03', 'Rising line through the last two higher 5-minute fractal lows on NIFTY: the third touch, the first print back at the line, buys the ATM call; stop 15 points, target 25 points', 'Learn With Mishan', ('NIFTY_OPT',)),
    ('MMR-02', 'NIFTY 15 min, 60-minute EMA 10/20 trend: a candle touching the EMA 10 and closing back in its colour buys a call (put); flat: Stochastic 7-3-2 red over 80 puts, green under 20 calls; stop its other end, 1:2', 'Market Maharathi - ( By Sujeet Singh )', ('NIFTY_OPT',)),
    ('MTJ-01', "NIFTY 5 min, opening range 09:15-09:30: a narrow day's first close beyond it buys the ATM call (put); a close beyond, back inside within 3 candles, buys the other side; stop the candle's other end, 2R", 'MTJ', ('NIFTY_OPT',)),
    ('P2D-01', 'First-hour candle on NIFTY (09:15-10:15, read at 10:13): a strong green one (body 75% of range) with no gap up buys the ATM call (strong red, no gap down: put); stop 30 points, target 200; 1 a day', 'Profit2day', ('NIFTY_OPT',)),
    ('POS-02', "NIFTY 5 minutes: two or more same-colour candles, each beyond the last, then one opposite candle; the first print beyond it in the first move's direction buys the ATM call (put); stop Rs 10, target Rs 20", 'Power of Stocks (Subasish Pani)', ('NIFTY_OPT',)),
    ('POS-03', "NIFTY gap-up first pullback: after a strong green close and a gap up, the first print above the morning's high after a dip, by 09:30, buys the ATM call; stop Rs 10, target Rs 10 (Rs 20 after 10 minutes)", 'Power of Stocks (Subasish Pani)', ('NIFTY_OPT',)),
    ('PRJ-01', "ATM call's own 5-minute VWAP breakout in a NIFTY up-trend (above its 50 EMA): the first close above its VWAP buys the call; stop the NIFTY candle's low, target the nearest hourly fractal high, else 1:2", 'Prajwaltrades01', ('NIFTY_OPT',)),
    ('TCI-03', "Opening range break with pullback: first 5-minute candle's range broken on a close, then a candle back at the edge closing beyond it buys the option; stop the last 6 candles' end, half at 2R, rest trailed", 'TRADING CAFE INDIA', ('NIFTY_OPT',)),
    ('TDR-01', "NIFTY 5 minutes: a sweep of the last fractal low, then a big green candle closing above the last fractal high, then a hammer at the pullback; the first print above the hammer's high buys the ATM call (mirror: puts); stop the hammer's low, target 2R", 'Trading Direction', ('NIFTY_OPT',)),
    ('TME-01', 'NIFTY 5 minutes, levels = 15-minute fractal highs / lows: after a close beyond one, the first candle within 12 candles that returns to it and closes back beyond it, green (red), buys the ATM call (put); stop under the zone or the candle, target the next level', 'TradeMaster Edutech', ('NIFTY_OPT',)),
    ('TNC-01', 'Weekly ATM call and put, each on its own 9:17-9:35 premium range: from 9:35 the first mid above its high buys it; stop 25 premium points, trailed 25 for every 25 gained; out 15:15; each leg once', 'Techno Charts', ('NIFTY_OPT',)),
    ('TPL-01', "NIFTY 1 minute, levels = the 15-minute chart's two newest fractal highs and lows: a print at a support (resistance) and the next print back above (below) it buys the ATM call (put); stop 5 points, target the next level if 10+ points away", 'Traders Paradise Live', ('NIFTY_OPT',)),
    ('TTA-01', "NIFTY 5 minutes: a red spinning top whose high is at the line through the last two fractal highs, or at the previous day's high or the 9:15-9:30 high; a print under its low within 3 candles buys the ATM put (mirror: calls); stop its high, target 20 points, 1 trade a day", 'Trading Tamil', ('NIFTY_OPT',)),
    ('TWJ-01', "NIFTY 5 minutes, daily Camarilla + CPR: a green (red) candle touching L3 (H3) and closing back beyond it where L3 (H3) is within 0.05% of a CPR line, or closing beyond H4 (L4) near the previous high / R1 (low / S1); stop the candle's other end, target 2R", 'Trade With Jitesh', ('NIFTY_OPT',)),
    ('UPS-01', "NIFTY 1 minute: two stop hunts of the previous-day or opening-range level, then a print over the important high buys the call (mirror puts); stop 3 points past; half at 1R, trail, rest at the drop's start", 'Upsurge Club', ('NIFTY_OPT',)),
    ('ANG-04', 'NIFTY 5 min: ADX(14) over 25 and price 0.05% clear of the Alligator, then a print above the high before the first lower-high candle buys the ATM call (put mirrored); swing stop, 1:2, trail', 'Angel One', ('NIFTY_OPT',)),
    ('AOL-01', "NIFTY 5 min: open inside the previous low-close or close-high zone (45 points max); first close above it buys the ATM call, below it the put; stop the candle's other end, next previous level or 1:2", 'Art of Option Learning (Ghanshyam)', ('NIFTY_OPT',)),
    ('APT-02', 'NIFTY 3 min: EMA 9 crossing EMA 20 and RSI(14) crossing 50 the same way within 3 candles buys the ATM call (put) at that close; swing stop, target 1.5x the stop distance, out at an RSI close of 75 (25)', 'Apna Trader', ('NIFTY_OPT',)),
    ('BTS-01', "NIFTY 1-min MACD 2.0: fresh MACD cross up, %K over %D, a print over that candle's high buys the ATM call (mirror: put); out +10 / -9 premium points or reverse cross; 10 entries; day limits +Rs 2,000 / -1,600", 'BTST & STBT', ('NIFTY_OPT',)),
    ('CAK-01', "NIFTY 15 min: RSI(14) holding 60-63 and a red candle pulling back to the 13 EMA and closing above it; the first green 5-min candle's high bought, stop its low, 1:2, 60 min (puts mirror at 40)", 'Coach Aman Kumar', ('NIFTY_OPT',)),
    ('CAU-01', 'NIFTY 15 min: EMA 10/20 cross with Supertrend (10, 3) agreeing and a 0.25 ATR gap; a later candle dipping to EMA 10 and closing back beyond it buys the ATM call (put mirrored); out when Supertrend flips', 'CA Akshatha Udupa', ('NIFTY_OPT',)),
    ('ECU-01', 'Ecom Udaan: a 5-minute NIFTY candle breaking the 9:15-9:30 range with a tiny wick, the ATM option above its own VWAP; a print beyond its high (low) buys the call (put); stop its other end, 1:2; 9:30-11:00 and 13:30-15:00', 'Ecom Udaan', ('NIFTY_OPT',)),
    ('EQD-01', 'NIFTY 1 min: RSI(20) above RSI(100), Supertrend (10, 3) green 3+ candles, ADX 20+, RSI(20) crossing up through its 14-average buys the ATM call at the close (put mirrored); stop the Supertrend line, 1:2', 'Equity Decode', ('NIFTY_OPT',)),
    ('EQS-02', "NIFTY 5 min: after the 09:15-09:45 range, a three-candle body fair value gap at its high or low; a touch of the third candle's high (low) buys the ATM call (put); stop the first candle's close, 2R, to 10:15", 'EQUITY STAR', ('NIFTY_OPT',)),
    ('FTS-01', "NIFTY 5 min to 12:00: previous day's high, low, close and swing; a retest after a break or a trap back through a level buys past the signal candle's end; stop the level's far side, 1:2, 2 trades", 'Fearless Trader Shivam', ('NIFTY_OPT',)),
    ('HPL-03', 'NIFTY 15-min range on 5 min: two closes beyond it then the first print past the first swing, or a close beyond, back inside within 3 candles, then a close past the first swing, buys the ATM call/put; swing stop, 1.5R', 'HOLD with Priyank', ('NIFTY_OPT',)),
    ('HPL-04', "NIFTY 15-min range, 5-min entry: a fake-out beyond it, then the first close past the last fractal low (high) buys the ATM put (call); stop the fake-out extreme, 1.5R or the range's far side", 'HOLD with Priyank Live', ('NIFTY_OPT',)),
    ('HPL-05', "NIFTY 5 min, 09:15-09:30 range: two closes beyond it, a pullback fractal low (high), then a print through the swing high (low) buys the ATM call (put); stop the pullback's fractal, exit 1.5R", 'HOLD with Priyank Live', ('NIFTY_OPT',)),
    ('HTI-02', "NIFTY 15 min, calls only: after a close above the previous day's high, the first later candle back to it (low within 0.05% above) closing above it buys the ATM call; stop under the breakout candle's low, 1:2", 'How to invest', ('NIFTY_OPT',)),
    ('IOA-01', "NIFTY 10 min: a close above (below) the previous session's classic pivot P, then a print above its high (below its low) in the next candle buys the ATM call (put); stop 2 points beyond the candle, 1:2", 'INDIAN OPTION TRADING ACADEMY', ('NIFTY_OPT',)),
    ('IOA-02', 'NIFTY 10 min: a shooting star / bearish engulfing at classic R1 closing under it buys the ATM put (hammer / bullish engulfing at S1: call); stop 5 points past the last 5 candles, half at P, rest at S1 (R1)', 'INDIAN OPTION TRADING ACADEMY', ('NIFTY_OPT',)),
    ('JBD-02', 'NIFTY 5 min: MACD (12, 26, 9) cross on the right side of zero, RSI 14 over (under) 50, close over (under) the 61 EMA buys the ATM call (put); stop the last fractal, half at 1R, rest trailed', 'Jyoti Budhia', ('NIFTY_OPT',)),
    ('KML-03', "9/15 EMA scalp, NIFTY 5 min: a big candle C1 with 70% of its body beyond the EMAs, then C2 closing beyond its high (low) touching neither EMA, EMA9 sloping: ITM call (put); stop C2's end; 1:2 or 9 EMA touch", 'Kamlainstitute', ('NIFTY_OPT',)),
    ('KSG-01', "Anchored VWAPs from 9:15 (opens, closes) on the ATM option's own 1-minute chart: two closes in a row above both buy that call or put; stop the open line, out when NIFTY crosses its DEMA 21 against the trade", 'Kumar Singh', ('NIFTY_OPT',)),
    ('LTE-01', "NIFTY 5 min: high and low of the 09:35 and 09:40 candles together; the first close beyond buys the ATM call (put); stop the range's other side, 1:2 with half at the nearest level on the way; one trade a day", 'Learn 2 Earn', ('NIFTY_OPT',)),
    ('MBL-02', 'Expiry-day hero-zero pair, ladder: NIFTY weekly expiry from 14:00, call + put totalling Rs 30 or less (ATM, else 50, 100 ... points out); no stop; half of both legs out at 2x the cost, the rest at 5x or the close', 'Market Breakout Live', ('NIFTY_OPT',)),
    ('MBL-03', 'Expiry-day hero-zero pair, single-side booking: NIFTY weekly expiry from 14:00, call + put totalling Rs 30 or less; no stop; a leg reaching 3x its cost is sold, the other kept to the close', 'Market Breakout Live', ('NIFTY_OPT',)),
    ('MWM-03', "Gap scalp: on a gap of 0.4%+ from the previous close, a print beyond the 9:15-9:16 candle's high (low) by 9:25 buys the ATM call (put); stop 15 points beyond its other end; target 1.5R; stop to cost at +1R", 'Markets With Mack', ('NIFTY_OPT',)),
    ('MWM-04', 'Expiry-day 3 PM hero-zero, VWAP leg: the ATM option under its own 5-min VWAP at 15:00 that closes above it at 15:05 or 15:10 is bought; stop 30%; half out at +60%, stop to cost; rest at +120%; flat 15:14', 'Markets With Mack', ('NIFTY_OPT',)),
    ('PRB-06', "NIFTY 15 min: the biggest of the first five candles (after a 2-ATR run the plain 09:15-10:30 range); a close beyond its high (low) buys the ATM call (put); stop the breakout candle's other end, 1:1, 3 trades", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-07', 'NIFTY first-hour zone (open and close, 09:15-10:15): a green 15-minute close above it buys the ATM call, a red close below it the put; stop the opposite level, 2:1, after a stop only the other side', 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-08', "First 15-minute option candle: NIFTY's first candle sets the side; of the 7 strikes ATM +-3 the one whose 9:15-9:30 candle is green on 2x the average volume (previous 10) is bought; stop its low; 1:2; one trade a day", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('QSP-01', 'NIFTY 5 min: high and low of 09:30-10:30; after 10:30 a close above it buys the ATM call, a close below it the put; stop the last 5-bar fractal swing, target 1:2, to 15:00, at most 3 trades', 'Quantsapp', ('NIFTY_OPT',)),
    ('RCT-01', "NIFTY 5 min first candle opens at its low (high) and closes up (down): a print above its high (below its low) buys the ATM call (put); a too-big candle waits for a 50% pullback and a candle the trade's way; stop the open, 1:2, one trade", 'Rich Traders', ('NIFTY_OPT',)),
    ('ROS-02', "NIFTY 15 min: first close above (below) the 20 EMA with RSI 14 above (below) 50 arms a trigger at its high (low), valid to the next session's end; a print through it buys the ATM call (put); stop the swing, 1:2; 3 a day", 'ROSHAN MISHRA', ('NIFTY_OPT',)),
    ('SET-02', "NIFTY 5 min: after a down (up) candle, a candle closing above its high (below its low) at the previous day's high / low or the 09:15-09:30 range buys the ATM call (put) at its close; stop its low (high), 1:2; 3 a day", 'Smart & Easy Trade', ('NIFTY_OPT',)),
    ('SIN-02', 'NIFTY 30 min 13:15 candle after a 2-ATR move: in an up (down) move a print under its low (over its high) buys the ATM put (call); stop its other end, exit 1:1 (one candle range); level valid 3 sessions', 'Strategy in minutes', ('NIFTY_OPT',)),
    ('SMV-01', "Three white soldiers / three black crows on 15 minutes (shown on Bank Nifty, traded on NIFTY): three rising green candles in a row buy the ATM call at the third close (three falling red ones the put); stop the pattern's other end, target 1:2", 'Stock Market Vidyalay Odia', ('NIFTY_OPT',)),
    ('STM-02', "NIFTY 09:15-09:30 box of 25% of the 5-day average range or more: outside it, a 3-min hammer or 1-min engulfing, a print past its high (low) by 10:45 buys the ATM call (put); stop its far end, target the box's far side", 'Stock Menthol', ('NIFTY_OPT',)),
    ('TCH-03', 'NIFTY 5 min Camarilla R3/S3 reversal: a candle touching R3 (S3) and closing back inside, then a print under its low (over its high) buys the ATM put (call); stop its far end, whole position out at S1 (R1)', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TCH-04', 'NIFTY 5 min Camarilla R4/S4 breakout: a close beyond R4 (S4), then a print over its high (under its low) buys the ATM call (put); stop its far end, target R5 (S5), trail after +1R', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TCM-01', 'NIFTY 5 EMA: 5-min green candle over the EMA then a red one opening over it draws a line at its open; a 1-min cross up through it buys the ATM call on its high, stop its low, 1:4 (puts mirror); to 12:00, alternate sides, 2 a day', 'Trader CA Mohit', ('NIFTY_OPT',)),
    ('TNT-02', 'NIFTY 09:15-09:30 box of 20% of the 5-day average range or more: after a red (green) box a 5-min hammer (inverted hammer) outside it after a 2-ATR move, by 10:15; a print past its end buys the ATM call (put); stop its far end, target the box top (bottom)', 'Trading Notes', ('NIFTY_OPT',)),
    ('TRI-02', 'Abhishek Kar pivot + 10 MA, NIFTY 5 min: a green (red) candle closing above (below) the daily central pivot and the 10 MA, crossing one, buys the ATM call (put) at its close; stop its low (high); target 2R', 'Trader Insights', ('NIFTY_OPT',)),
    ('VGD-01', "Opening range + VWAP, 5 minutes: a NIFTY close beyond the 9:15-9:30 range with the ATM call's (put's) premium above its own VWAP buys that ATM option; out at +20%, a close back inside the range or 14:45; 2 trades", 'vinay gaddad', ('NIFTY_OPT',)),
    ('ABX-02', 'Two-hour opening range fake-out on NIFTY 15 minutes: a 15-minute close beyond the range then a close back inside buys the opposite option; stop the excursion extreme, target 1:2, stop to entry at 1:1', 'AbhishekXTrades', ('NIFTY_OPT',)),
    ('ALA-01', 'RSI (10) 70/30 on NIFTY 5 minutes: after an RSI of 70 or more and its return under 70, a break of the last swing low buys the ATM put (mirror at 30: the call); stop the swing high, target 1:2', 'Anant Ladha', ('NIFTY_OPT',)),
    ('ALG-04', 'NIFTY 5-minute EMA 9 / 26 cross: EMA 9 crossing above EMA 26 after 9:20 buys the ATM weekly call once its premium has risen 5% above the signal premium; 25% premium stop trailed 5 points per 5; out on the cross back or 3:15', 'AlgoTest', ('NIFTY_OPT',)),
    ('AOF-01', 'Expiry-day gamma blast on NIFTY: after 14:00 the far-OTM call (and put) at about Rs 10 on its own 5-minute chart; a change of character (previous high broken) then a buy 1 point above the next swing high; option swing-low stop, 1:2', 'Angel One for Traders', ('NIFTY_OPT',)),
    ('BJJ-02', "Dual RSI on NIFTY 5 minutes: RSI(50) over 50 = calls only, RSI(10) crossing up through 60 buys the ATM call (RSI50 under 50 and RSI(10) crossing down through 40: the put); stop last 5 candles' low (high), 1:2", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BUL-01', 'Post-breakout retest on 5 minutes: a close beyond a level (previous day high/low, opening range), a return to the level, then a candle closing beyond it again buys the ATM call (put); stop the swing, target 1:2', 'Bullish Bull Master', ('NIFTY_OPT',)),
    ('BUL-02', 'Reversal retest on 5 minutes: a fake breakout beyond a level that closes back, then a candle of the reversal colour closing back beyond it after touching it buys the ATM call (put); target the next level', 'Bullish Bull Master', ('NIFTY_OPT',)),
    ('DDN-04', 'RSI (14) divergence at 70/30 then market structure shift on NIFTY 5 minutes: higher highs with lower RSI highs (one above 70), a close under the last swing low buys the ATM put (mirror: call); stop the divergence extreme, target 1:1', 'Dhan ⚡', ('NIFTY_OPT',)),
    ('DDN-05', 'Triple screen on NIFTY: 30m EMA 9 over 21 (up-trend), 5m Stochastic (5,3,3) %D under 20 (oversold), then a 1-minute range break buys the ATM call; stop the range low, target 1:2 (mirror puts)', 'Dhan ⚡', ('NIFTY_OPT',)),
    ('DDN-06', "9:45 side rule: after 9:45 NIFTY above (below) the 50% level of the 9:15-9:45 30-minute candle allows only calls (puts); a 5-minute close crossing above (below) EMA 10 with EMA 10 over (under) the 30 average buys; stop the previous candle's low (high)", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-07', "Bow and Arrow on NIFTY 5 minutes: mother candle, inside bar, third candle wicks beyond the inside bar but closes inside it; enter on a break of the third candle's other end, stop its far end, target 1:3", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DHN-05', 'EMA 20 / 200 pullback on NIFTY 5 minutes: with EMA 20 over EMA 200 and price over it, a green candle dipping to EMA 20 and closing above buys the ATM call (mirror: put); stop 2 ATR, target 1:2, none after 14:00', 'Dhan ⚡', ('NIFTY_OPT',)),
    ('DHN-06', '15-minute DMI + ADX: skip the first candle; with +DI over -DI and ADX rising, a break of its high buys the ATM call (mirror: put); stop its low (high); out when ADX turns down', 'Dhan ⚡', ('NIFTY_OPT',)),
    ('DHN-07', 'Bollinger (100, 3) band-hugging reversal on 15 minutes: 7 closes outside the band, then a Heikin Ashi candle of the reversal colour with Supertrend (5, 1.5) flipped enters; stop the recent swing, target 0.6%', 'Dhan ⚡', ('NIFTY_OPT',)),
    ('DHS-01', 'Stochastic RSI (14, 14, 3, 3) on NIFTY 5 minutes: %K crossing above %D under 20 buys the ATM call, crossing below %D over 80 the put; stop 30 points; out at the opposite zone, or on a turn near 50', 'Dr. Harish shahi market expert', ('NIFTY_OPT',)),
    ('DHT-02', "5-minute rejection candle at a NIFTY strike whose put OI is at least 1.4x its call OI buys the ATM call at the next open (mirror: call OI over put OI, the put); stop the candle's low, 1:2, out when call OI passes put OI at the ATM strike", 'Dhan Tamil', ('NIFTY_OPT',)),
    ('DHT-03', 'Weekly expiry day with a narrow CPR and a small previous-day range: a 5-minute close below the CPR bottom (or below the previous low) buys the ATM put, above the CPR top the call; stop its other end, 1:2', 'Dhan Tamil', ('NIFTY_OPT',)),
    ('DHT-04', '3 PM last hour on NIFTY 5 minutes: a level broken earlier in the day is retested from 14:00 by a green (red) candle closing back beyond it, buys the ATM call (put); stop the 5-bar swing, target 1.5R', 'Dhan Tamil', ('NIFTY_OPT',)),
    ('EQS-03', '3-minute 15 EMA touch-candle break: a close below (above) the 15 EMA, 2+ candles not touching it, one touching candle, entry on a close beyond its low (high); stop its other end; target 1:1', 'EQUITY STAR', ('NIFTY_OPT',)),
    ('EQS-04', "3-minute EMA 15 rejection scalp: a red candle that touches the EMA from below and closes under it is sold on a break of its low (a green one from above, bought on a break of its high); stop the candle's other end; out on a close back through the EMA", 'EQUITY STAR', ('NIFTY_OPT',)),
    ('GRW-02', "60-minute opening range breakout on NIFTY: on wide-range days 3 or 4 days before expiry, the first breakout before 12:00 buys the ATM call (put); stop a 1-minute close at the range's other end, no target, out 15:14", 'Trading with Groww', ('NIFTY_OPT',)),
    ('GRW-03', "30-minute opening-range retest on NIFTY: on narrow-range days, expiry day or the day before, a retest within 1 hour of the breakout buys the ATM call (put); stop a 1-minute close at the range's other end, no target, out 15:14", 'Trading with Groww', ('NIFTY_OPT',)),
    ('GRW-04', '5-minute opening-range reversal on NIFTY: a failed breakout that returns inside the range buys the opposite ATM option before 12:00, only 1 or 3 days before expiry; stop beyond the range, no target, out 15:14', 'Trading with Groww', ('NIFTY_OPT',)),
    ('GTR-01', "After a doji, a full-body candle on NIFTY 5 minutes: its high broken buys the ATM call (a red one's low broken, the put); stop its other end, target 1:2, stop to cost at 25 points", 'Gujju The Trader', ('NIFTY_OPT',)),
    ('HMA-03', "Supertrend (10, 1.5) flip on NIFTY 5 minutes: the flip to green buys the ATM call, to red the ATM put; stop the signal candle's far end; out on the opposite flip", 'Himanshu Arora', ('NIFTY_OPT',)),
    ('HMA-04', 'Supertrend (10, 3) as support / resistance on NIFTY 5 minutes: price back at the red (green) line with a bearish (bullish) engulfing buys the ATM put (call); stop its far end, 1:2', 'Himanshu Arora', ('NIFTY_OPT',)),
    ('HPL-06', "Clean break and later retest on NIFTY 15 minutes: a 15-minute close beyond a fractal level whose neighbouring candles did not touch it, then a retest candle closing back beyond it buys the ATM call (put); swing stop, target the move's extreme", 'HOLD with Priyank', ('NIFTY_OPT',)),
    ('HTR-01', 'HalfTrend arrow with a Hull Suite filter on NIFTY 5 minutes: a blue buy arrow with price above the Hull Suite line buys the call (red arrow below it: the put); stop at the Hull line, target 2x the stop distance', 'Hyper Trade', ('NIFTY_OPT',)),
    ('KML-04', "9 EMA on NIFTY 5 minutes: a big candle crossing the EMA after a non-flat run, then a second candle that does not touch it and closes beyond the first: buy the ATM option; stop the crossing candle's low on the premium, out after 8 minutes", 'Kamlainstitute', ('NIFTY_OPT',)),
    ('KSA-01', "Three bulbs: NIFTY 5-minute close beyond the biggest-OI strike and beyond a 5-minute resistance, then the ATM option's volume at least the previous five candles' maximum buys it; stop 25%, target 50% of the premium", 'Kunal Saraogi', ('NIFTY_OPT',)),
    ('LMM-01', "Cluster break on NIFTY 5 minutes: a close above the 50 EMA and the 09:15-09:30 high while the 15-minute 20 EMA has been broken buys the ATM call; stop the entry candle's low (body if 40 points+), 2R, cost at +1R, trail under previous low", 'Learning Markets With Manish', ('NIFTY_OPT',)),
    ('MAM-01', 'Blind premium band (Nifty): the call and put priced Rs 150-170 before 09:30; after 09:30 the first to rise above Rs 185 is bought; stop 25 premium points, target 25 (bought leg only)', 'The Manager Midhun', ('NIFTY_OPT',)),
    ('MWM-06', "Stop-hunt reversal at the previous day's high/low on 15 minutes: after a candle through it, a reversal candle within the next 3 candles, then a close beyond that candle's far end enters; stop the entry candle's other end, target 1:5", 'Markets With Mack', ('NIFTY_OPT',)),
    ('NMN-01', "61% retracement bounce on the option's own 5-minute chart: the ATM call (put) falls back to 61% of its last up-leg and a green candle closes over that level, on NIFTY's trend side; stop the swing low or 20%, half at +25%, the rest at cost, out after 60 minutes without it", 'Nitin Murarka Nifty ke Nishanebaaz', ('NIFTY_OPT',)),
    ('NTP-01', '5-minute counter-candle with Heikin Ashi check: after a run, a green (red) candle with a body whose close is above (below) the Heikin Ashi close enters; stop its low (high); exit on an opposite-colour candle or a doji', 'Nifty Trading by Prabhat Sir G', ('NIFTY_OPT',)),
    ('NTP-02', "First 15-minute candle at 9:30: red with open = high buys the ATM put, green with open = low the call; stop the candle's other end, target 1:1; no gap needed, volume check dropped", 'Nifty Trading by Prabhat Sir G', ('NIFTY_OPT',)),
    ('P2D-03', "30-minute Heikin Ashi engulfing plus two full-body normal candles each breaking the prior one in the same direction buys the ATM put (call); stop the signal candle's other end, target 1:2", 'Profit2day', ('NIFTY_OPT',)),
    ('P2D-04', 'Expiry-day zero-to-hero: between 12:30 and 14:15 buy the nearest OTM call and put together once both premiums are 10 or less; sell the side that reaches 27, leave the other open, all out at 15:00', 'Profit2day', ('NIFTY_OPT',)),
    ('PLE-01', 'EMA 9 / 20 pullback with price-action agreement on NIFTY 5 minutes: price above both EMAs, a bullish candle touching them, then a break of its high buys the call (mirror: put); stop its low, half out at 1:2, rest until a close under EMA 20', 'Price Lesson हिंदी', ('NIFTY_OPT',)),
    ('PLE-02', 'Trap on the 1-minute first candle (or same-colour group): its low broken, then a big bullish candle (hammer / engulfing / star) buys the ATM call (mirror: put); stop 10% of the premium, target swing high or 1:2', 'Price Lesson हिंदी', ('NIFTY_OPT',)),
    ('PRB-10', "10-minute candle bias on NIFTY: first 10-minute candle green = calls only (red = puts only); a 10-minute close above the previous candle's high (red: below its low) enters; stop that candle's other end on a close, target 1:1", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-11', "Gap day, first 15-minute NIFTY candle: open = low buys the ATM call at 09:30, open = high the put; stop the candle's other end, target 1:2", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('PRB-12', "Gap edge as support / resistance on NIFTY: after a gap down, the first print that comes up to the previous close buys the ATM put (after a gap up, the first that falls back to it, the call); stop beyond the line's zone, target 1:2", 'Nifty Trading by Prabhat Sir', ('NIFTY_OPT',)),
    ('RBM-01', "Premium confirmation on NIFTY 5 minutes: a strong candle closing beyond the previous candle's extreme while the ATM option premiums confirm (put breaks its high and call its low) buys the ATM put (mirror: call); stop the candle's other end, 1:2", 'Raj B M | Finance Educator', ('NIFTY_OPT',)),
    ('ROS-05', "15-minute RSI (14) vs its 20 EMA: RSI closing above (below) it marks the candle's high (low); a break buys the ATM call (put); out when the RSI closes back across; until 11:00", 'ROSHAN MISHRA 07', ('NIFTY_OPT',)),
    ('RPR-01', "EMA 50 trend + RSI (14) over / under 50 + MACD (12, 26, 9) cross on 5 minutes: price over EMA 50 with RSI over 50 and a MACD cross up buys the ATM call (mirror: put); stop the last 5 candles' low, 1:2", 'RSI Pro', ('NIFTY_OPT',)),
    ('SAH-03', 'Double Supertrend on NIFTY 5 minutes (ATR 10, factors 1.5 and 3): the fast line crossing above the slow one buys the ATM-1 call, crossing below the put; exit on the opposite cross; stop 5-candle extreme', 'SAHI', ('NIFTY_OPT',)),
    ('SRI-01', "ICT Silver Bullet on NIFTY 5 minutes: a sweep of the previous day's or opening-range high (low), a close below the last swing low (above the swing high), then a pullback to the bearish (bullish) FVG buys the put (call)", 'Smart Risk', ('NIFTY_OPT',)),
    ('SRI-02', "ICT Cameron model on NIFTY 5 minutes: in an uptrend (above its 50 EMA), a raid of the last swing low that closes back above it, then a pullback to the bullish FVG formed after it buys the call; stop the FVG's far edge, target the 1-hour swing high (mirror: put)", 'Smart Risk', ('NIFTY_OPT',)),
    ('SRI-03', "ICT inversion FVG on NIFTY 5 minutes: a bullish FVG that a candle then closes below buys the ATM put on the retrace to its lower edge (a bearish FVG closed over: the call); stop the zone's far edge", 'Smart Risk', ('NIFTY_OPT',)),
    ('SRI-04', "ICT turtle soup on NIFTY 5 minutes: in an uptrend, a raid below the last swing low that reaches an older bullish FVG under it and closes back above the low buys the call; stop the FVG's far edge (mirror: put)", 'Smart Risk', ('NIFTY_OPT',)),
    ('SRI-05', 'ICT candle range theory on NIFTY (1-hour range, 5-minute entry): in an uptrend the 1-hour candle after the last red one sweeps its low and closes back inside, then the first 5-minute bullish FVG pullback buys the call (mirror: put)', 'Smart Risk', ('NIFTY_OPT',)),
    ('SRI-06', 'ICT optimal trade entry on NIFTY 5 minutes: in an uptrend a pullback to the middle of the 0.618-0.786 Fibonacci zone of the last swing leg buys the call; stop the swing low, target the swing high (mirror: put)', 'Smart Risk', ('NIFTY_OPT',)),
    ('STM-03', "Price-action breakout held with EMA 9/20 on 5 minutes: a close beyond the previous day's high/low, the opening range or a trendline on the EMA 9 over 20 side in a trending market buys; stop the candle's other end; out on a close back through EMA 20", 'Stock Menthol', ('NIFTY_OPT',)),
    ('STP-02', "Heikin Ashi 30 minutes on NIFTY: a doji, then a flat-bottom green candle with SMA 5 crossed above SMA 10 buys the call on the next candle (flat-top red, SMA 5 below 10: the put); stop the doji's low; out on a close under SMA 10", 'Stock Pro', ('NIFTY_OPT',)),
    ('STR-01', 'First-candle retest on 1 minute: the 09:15-09:20 high (low) broken by a closing print, retested, and a strong candle off the retest buys the ATM call (put); stop under the retest candle, target 2R', 'Scarface Trades', ('NIFTY_OPT',)),
    ('TCH-06', 'Heikin Ashi 5 minutes with EMA 9 / 21 on NIFTY: a strong green candle (no lower wick) closing above both EMAs, entry on a break of its high (red: below both, break of its low); stop its other end, out when it turns red or doji', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TCH-07', 'Camarilla R4/S4 confirmation entry on NIFTY 5 minutes: above R4 a confirming green candle after a retracement, its high broken, buys the ATM call (below S4 a red candle, its low broken, the put); stop its far end, target R5 (S5)', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TCI-04', "Reversal at a 5-minute zone on NIFTY: on the first return to a fractal-low (high) zone, a 1-minute engulfing, or the break of a morning star or 3-minute pin bar, buys the ATM call (put); stop the pattern's other end, 1:2", 'TRADING CAFE INDIA', ('NIFTY_OPT',)),
    ('TDD-02', "Renko (12.5-point bricks) with Supertrend (1, 2.1, close) on NIFTY: a buy signal buys the ATM call, a sell signal the ATM put; stop the last 5 bricks' extreme, out on the opposite signal", 'Trade With Dr Devendra', ('NIFTY_OPT',)),
    ('TGU-01', "Expiry-day gamma blast on NIFTY: day range under 1% to 14:30, the ATM straddle (1 minute) breaking its previous swing high after 14:30 buys the ATM call (put) by the spot's side; target double, stop the last 5 prints' extreme", 'Traders Guide', ('NIFTY_OPT',)),
    ('THU-01', "9/21 EMA cross then pullback on 5 minutes: after a cross the break of the pullback candle's high (low) is the entry; stop the previous swing point, target 1:2, stop to entry at 1:1", 'Trade Hunter', ('NIFTY_OPT',)),
    ('THU-02', "Dual RSI on 3 minutes: 1-hour RSI (14) above 60 = calls only (below 40 = puts only); after the chart's RSI (21) dips under 40 (above 60 for puts) and returns, a green (red) candle's high (low) break enters; swing stop, target 1:2, stop to cost at 1:1", 'Trade Hunter', ('NIFTY_OPT',)),
    ('TSA-01', "Previous day's OHLC levels on NIFTY 5 minutes: above the previous high only calls, below it only puts; a candle taking a level buys, a close through a level sells; targets the next two levels 50 / 50, 1:2.5 otherwise; 2 trades", 'Trade with Sanchit', ('NIFTY_OPT',)),
    ('TSC-02', 'NIFTY 5-minute ORB with double confirmation: first candle from the third with range under 25 points; break close, return, second close beyond it buys an in-the-money next-week option; stop range other end, target 2x', 'Telugu Stock Channel', ('NIFTY_OPT',)),
    ('TTG-01', "Gap-zone reaction on NIFTY 5 minutes: the gap range (previous close to open, over 0.05%) is a zone; price back in it and a 5-minute engulfing against the gap's side buys the put (gap down) or call (gap up); stop its other end, 1:2", 'Trade to Get Bangla', ('NIFTY_OPT',)),
    ('TTR-03', '15-minute opening range break on NIFTY by print: above the 9:15-9:30 high buys the ATM call, below the low the put; stop the other end, target the range height, stop-and-reverse, one call and one put a day, out 15:15', 'Tradetron', ('NIFTY_OPT',)),
    ('WLE-01', 'Standard pivot points on NIFTY 5 minutes: a close below the pivot with a bearish candle (shooting star / bearish engulfing) at a level buys the put (above it, a hammer / bullish engulfing at a level, the call); stop its other end, half at the next level, half at the following', 'Wealth Lesson', ('NIFTY_OPT',)),
    ('AAD-01', "First 30-minute range breakout (09:15 candle to the 09:30 candle), scan from 09:35: a close beyond it buys the ATM call (put); stop the breakout candle's low (high); target 1:2; one trade a day; out 15:15", 'AI and Algos by Dhan', ('NIFTY_OPT',)),
    ('ADC-01', 'Down trend + positive previous close + green first 5-minute candle opening above that close: a swing-low trap candle (breaks and closes back inside) buys the ATM call at its close; stop its low, 1:2 (red first candle: put at a swing-high trap)', 'Anurag Dwivedi Classes( IIT MBA Finance )', ('NIFTY_OPT',)),
    ('ATN-02', "RSI (14) on NIFTY 5 minutes: a close back above 35 buys the ATM call, a close back below 65 the ATM put, at the candle's close; stop the last 2 candles' low (high), 1:2; 09:20-15:00", 'AlgoTRONN', ('NIFTY_OPT',)),
    ('AWC-01', "The 100-point in-the-money weekly call and put on their own 5-minute charts: a candle closing above the option's own CPR and its own VWAP buys that option; out when it closes under its VWAP, re-entry allowed, no target", 'ADK WEALTH ( CPR TRADING )', ('NIFTY_OPT',)),
    ('AWC-02', "First 5-minute candle's range on NIFTY: a later candle that comes back into it from outside and closes inside buys the option towards the other side (from below the ATM call, from above the put); stop the signal candle's other end, target the range's other boundary", 'ADK WEALTH ( CPR TRADING )', ('NIFTY_OPT',)),
    ('BHE-01', '9 EMA scalp on NIFTY 5 minutes: above the EMA a big green marubozu holding 2-4 small red candles, the first print above their high buys the ATM call (below the EMA the mirror, the put); stop under the small candles, 1:2', 'BAJAR HELP', ('NIFTY_OPT',)),
    ('BRA-01', '30-minute opening-range break (strong candle) and retest on NIFTY 5 minutes: a bullish engulfing or long-wick candle at the retested level buys the ATM call (mirror: put); stop beyond the candle, target 2R', 'BrandonTrades', ('NIFTY_OPT',)),
    ('BTI-01', "Hammer at support on NIFTY 5 minutes: the next green candle closing above the hammer's high buys the ATM call; stop the hammer's low; target nearest swing high, at least 1:2", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTS-02', 'EMA 15 / 20 crossover on NIFTY 5 minutes (Tradetron build): a green candle on which the small EMA crosses above the main one buys the ATM call, a red one on the cross below the put; stop 5-candle extreme, 1:2', 'BTST & STBT', ('NIFTY_OPT',)),
    ('CSO-01', 'Own-chart VWAP reversal after 10:30: a green candle closes above a falling VWAP, the break of its high buys the ATM option; stop its low, target 1:2, 2 trades', 'The Chart Soldier', ('NIFTY_OPT',)),
    ('CSP-06', "Zerodha Streak option-chart strategy: ADX above 20, stochastic crossing up and a close above the previous candle's high on the option's own chart buys it; out on a Supertrend (10, 2) cross; stop 50, target 100, trail 20 premium points", 'CashParency Tv', ('NIFTY_OPT',)),
    ('CSP-07', '3-minute opening-range breakout on NIFTY (Streak demo): a 3-minute close that breaks the opening range high buys the ATM call (the low, the put); exit on the opposite close, stop 59 and target 50 premium points', 'CashParency Tv', ('NIFTY_OPT',)),
    ('CSP-08', 'NIFTY ITM3 weekly call and put from 09:17: the first minute the option is 20% above its 09:17 price buys it, to 11:20; stop 20 premium points trailed 15 per 20 gained; days 0, 1, 3, 4 before expiry only; no re-entry', 'CashParency Tv', ('NIFTY_OPT',)),
    ('CTR-01', "Previous day's 12:00 15-minute candle zone: a 15-minute close beyond it and beyond the 9:15 candle, then the first print back at the zone buys the ATM call (put); stop the break candle's far end, 1:2", 'Coastal Traders', ('NIFTY_OPT',)),
    ('DAT-01', 'NIFTY 5-minute trend pullback: a hammer or engulfing candle touching the 50 EMA / previous-day or opening-range level and closing back with the trend buys the ATM call (put); stop its other end; 1:2', 'Data Trader', ('NIFTY_OPT',)),
    ('DAT-02', "NIFTY 5-minute trend pullback, trend line break: price pulls back to the 50 EMA / previous-day or opening-range level, then a close through the pullback's own small trend line buys the ATM call (put); stop the candle's other end; 1:2", 'Data Trader', ('NIFTY_OPT',)),
    ('DAT-03', "NIFTY 5-minute trend pullback, RSI 50: price pulls back to the 50 EMA / previous-day or opening-range level with the RSI (14) under 50, then the RSI closing back above 50 buys the ATM call (mirror: the put); stop the last 5 candles' low (high); 1:2", 'Data Trader', ('NIFTY_OPT',)),
    ('DHN-08', "1-minute 200 EMA touch: a bullish engulfing / morning star at the touch above it buys the ATM call, a bearish engulfing / evening star below it the put; stop the pattern's far end; target 1:2; stop to cost at 1:1", 'Dhan', ('NIFTY_OPT',)),
    ('DHS-02', "Stochastic (14,1,3) in the 20/80 zone plus Williams %R in its zone and a reversal candle on NIFTY 5 minutes: at the candle's close buy the ATM call (put); stop its other end, 1:3", 'Dr. Harish shahi market expert', ('NIFTY_OPT',)),
    ('DMA-01', 'NIFTY 3-minute EMA 3 / EMA 30 crossover with the hourly 50 EMA side: a cross down below it buys the ATM put (up above it, the call); stop the previous swing; target 1:2; out on the opposite cross', 'Dhan Marathi', ('NIFTY_OPT',)),
    ('DPO-01', "Counter-trend break of the previous 30-minute candle on NIFTY: a 30-minute close under the previous green candle's low buys the ATM put (mirror: the call); none after 14:40; stop the signal candle's far end, 1:2", 'Dev Poswal', ('NIFTY_OPT',)),
    ('E2C-03', "Previous day's close equal to its high (low): next day that close holds as support (resistance) on NIFTY, then the ATM option's own 5-minute close above its previous-session close with a 15-minute long build-up buys the ATM call (put); swing stop, target 1:1", 'Equity2Commodity', ('NIFTY_OPT',)),
    ('ECU-02', "9:15 scalp on NIFTY 5 minutes: a candle closes beyond the first candle's high (low); the first print beyond that confirmation candle's extreme buys the ATM call (put); stop its other end, 1:2, one trade a day", 'Ecom Udaan', ('NIFTY_OPT',)),
    ('ECU-03', 'Expiry-day 2 PM box on NIFTY 5 minutes: the candles from 1:00 to 2:00 pm (narrow, no big morning move); the first later 5-minute close beyond them buys the ATM call (put); stop half the premium, target 2x premium', 'Ecom Udaan', ('NIFTY_OPT',)),
    ('ETR-01', "Standard daily pivot points on NIFTY 5 minutes: the first print touching a pivot support buys the ATM call (a resistance, the put) at the touch; trend side by 50 EMA, stop the last 5 candles' extreme, target the next pivot", 'Eziway Trading', ('NIFTY_OPT',)),
    ('GGY-01', 'EMA 5 / 9 cross, then a hammer (after bullish cross) or inverted hammer (after bearish cross) touching an EMA within 8 candles: its close enters; stop beyond it, target 1:5; 3-minute candles', 'Go Gyan - తెలుగు', ('NIFTY_OPT',)),
    ('GYA-01', 'NIFTY trendline break-down and retest on 5 minutes: after a close through the line, each retest candle closing back beyond it buys the ATM put (call for a break-up); stop its other end; target 1:4', 'Gyanwithadesh', ('NIFTY_OPT',)),
    ('GYA-02', "Trend line on the option's own 5-minute chart: a candle that dips to the rising line through the ATM call's (put's) last two swing lows and closes back above it buys that option; stop the candle's low; target 1:4", 'Gyanwithadesh', ('NIFTY_OPT',)),
    ('GYO-01', 'Aroon oscillator (14) crossing its middle line on NIFTY 5 minutes: the cross candle must be green (red); the first later candle whose body closes above its high (below its low) buys the ATM call (put); stop its other end, 1:1; until 12:30; one trade', 'Gain yourself', ('NIFTY_OPT',)),
    ('HMA-05', '5 / 15 / 50 EMAs aligned and rising, ADX (14) above 20, Stochastic RSI overbought (oversold for puts) on the 5-minute chart: buy the ATM call; out when the 5 EMA crosses the 15 EMA or ADX falls', 'Himanshu Arora', ('NIFTY_OPT',)),
    ('ITR-01', 'Renko (brick = ATR 14) with an 8 and a 13 moving average: black 8 above red 13 and two green bricks buys the ATM call at the third brick (black below red and two red bricks, the put); the red line is the stop and trails', 'Intraday trader', ('NIFTY_OPT',)),
    ('MAR-01', "Break of the morning 30-minute doji's body on NIFTY: a 5-minute close above its body high buys the ATM call, below its body low the put; stop the other body edge, target 1:2", 'Market Mirror Trading', ('NIFTY_OPT',)),
    ('MPR-01', 'Three-candle theory on NIFTY 5 minutes: green-red-green (strong first two bodies) at support buys the ATM call at the third close (red-green-red at resistance, the put); stop the three-candle extreme, target 1:2', 'The Market Predictor', ('NIFTY_OPT',)),
    ('NMN-03', 'Option-chain direction from change in open interest on NIFTY: of the centre strike and 3 strikes either side, the side whose OI additions are far lighter is bought (heavy call additions: the ATM put; heavy put additions: the ATM call)', 'Nitin Murarka Nifty ke Nishanebaaz', ('NIFTY_OPT',)),
    ('NTI-01', "NIFTY 15 minutes: a strong red candle closing below the rising line through the last two fractal lows buys the ATM put; stop the candle's high; target 1:2", 'NSK Tech India', ('NIFTY_OPT',)),
    ('NTI-02', "NIFTY 15 minutes with RSI (14) above 70: a red candle closing below the low of the last strong green candle buys the ATM put; stop the red candle's high; target 1:2", 'NSK Tech India', ('NIFTY_OPT',)),
    ('NTP-03', 'First 1-minute candle of the day: at its close (09:16) buy a deep in-the-money next-expiry call if it is bullish, put if bearish; stop its 50% level; target 1:2; one trade a day', 'Nifty Trading by Prabhat Sir G', ('NIFTY_OPT',)),
    ('NTP-04', '15-minute Heikin Ashi check: after at least 4 Heikin Ashi candles one way, the first opposite one with a body whose candlestick close is above its Heikin Ashi close (red: under it) enters; stop its far end on a close; 1:1; an opposite set-up turns the position', 'Nifty Trading by Prabhat Sir G', ('NIFTY_OPT',)),
    ('NTS-01', "5-minute VWAP cross on the ATM option's own chart: a close above its VWAP buys the ATM call (the put's own VWAP for the put), flip on the opposite close; lots 1, 2, 3 with each trade of the day, at most 3; the day ends at +-Rs 1,500 or 15:10", 'Nicholas Trading Strategy', ('NIFTY_OPT',)),
    ('PGU-01', "After a sellers' day, the first print above the 09:15-09:45 high buys the ATM call (no close wait, by 11:00); out when NIFTY comes back to the 09:15-09:45 low or at 14:30; no premium stop", 'PaisaToBanega Gujarati', ('NIFTY_OPT',)),
    ('PHI-01', 'ATM call and ATM put each on their own 5-minute Heikin Ashi chart: the close crossing above the linear regression forecast (14) buys it; stop 40%, target 100% of the premium, or a close under Parabolic SAR (0.08, 0.2)', 'Philodiscite', ('NIFTY_OPT',)),
    ('PLE-04', 'Multi-timeframe: 60-minute trend and last candle agree, a strong 15-minute candle closes beyond the last fractal high (low): buy the ATM call (put) at its close; stop its low, target the next 60-minute swing', 'Price Lesson हिंदी', ('NIFTY_OPT',)),
    ('PLE-05', 'MACD signal cross as confirmation at the 200 EMA on NIFTY 5 minutes: price near EMA 200 from below plus a MACD bearish cross above zero buys the ATM put; near it from above plus a bullish cross below zero buys the call', 'Price Lesson हिंदी', ('NIFTY_OPT',)),
    ('PLE-06', 'MACD cross first, then the trendline: on NIFTY 5 minutes a green candle closing above a falling trendline after a bullish MACD cross, then its high broken, buys the ATM call (mirror: put); stop its other end, 1:2', 'Price Lesson हिंदी', ('NIFTY_OPT',)),
    ('PRT-01', "Inside candle (baby inside mother) on NIFTY 15 minutes: a 15-minute close beyond the baby candle's high buys the ATM call, beyond its low the ATM put; stop its other end, target 1:2", 'Pushkar Raj Thakur: Stock Market Educator 📈', ('NIFTY_OPT',)),
    ('PRT-02', "Morning 9:15-10:30: a 5-minute close beyond the previous day's high/low (or the opening range) buys the ATM call/put; stop the candle's other end, target 1:2", 'Pushkar Raj Thakur: Stock Market Educator 📈', ('NIFTY_OPT',)),
    ('PRT-03', "After 12:30 a NIFTY 5-minute close beyond the previous day's / opening-range high or low buys the Rs 30 option; stop Rs 10, target double", 'Pushkar Raj Thakur: Stock Market Educator 📈', ('NIFTY_OPT',)),
    ('PRT-04', '5-minute breakout of a level touched 3 times with a 3-candle pause under it: a close beyond it buys the ATM call (put for support); stop the swing low (high); target 1:2', 'Pushkar Raj Thakur: Stock Market Educator', ('NIFTY_OPT',)),
    ('PRT-05', '5-minute pause at a level, then away from it: three candles right under a resistance and a close below their low buys the ATM put (mirror at a support: the call); stop at the level, target the next level on the other side', 'Pushkar Raj Thakur: Stock Market Educator', ('NIFTY_OPT',)),
    ('PTR-01', "Bill Williams Alligator (13/8/5, shifts 8/5/3) on NIFTY 5 minutes: lips above teeth above jaw buys the ATM call at the close, the reverse order the put; stop the last 5 candles' low (high), 1:2", 'Polly Trader', ('NIFTY_OPT',)),
    ('RIS-01', 'NIFTY 5-minute Camarilla reversal: a candle touching R3 (S3) and closing back inside buys the ATM put (call); stop at R4 (S4); target 1:2', 'RisingPhoenixTrading', ('NIFTY_OPT',)),
    ('RIS-02', "NIFTY 5-minute Camarilla breakout: a strong candle closing beyond R4 buys the ATM call (S4: the put); stop the candle's other end; target 1:2", 'RisingPhoenixTrading', ('NIFTY_OPT',)),
    ('RMA-01', "15-minute breakout failure: the first 5-minute candle of a 15-minute period closes beyond the last 15-minute candle's range, then a print back under its low (above its high for the mirror) buys the ATM put (call); stop its other end, 1:2", 'RAJESH MATIA', ('NIFTY_OPT',)),
    ('SAH-04', "NIFTY 5-minute opening range 9:15-9:45: a strong breakout candle, or a breakout, a pullback and a strong confirmation candle, buys the ATM call at its close (put below); stop the breakout candle's other end; half out at 1:1.5, the rest at cost and trailed; entries to 11:30", 'SAHI', ('NIFTY_OPT',)),
    ('SAN-01', '50 EMA / 200 EMA golden cross on the NIFTY 5-minute chart, long only: the close where 50 crosses above 200 buys the ATM call; out when 50 crosses back below 200', 'Sanket Thakar, CMT', ('NIFTY_OPT',)),
    ('SKA-01', "PCR of the change in OI of the floor strike + 3 at 11:00 sets the side (above 1.25 call, under 1 put); after 11:30 the first touch of the option's own VWAP buys the 3-strikes-OTM option; stop 60 index points, target 1:1.5", 'Sanjay Kathuria', ('NIFTY_OPT',)),
    ('SMP-01', "NIFTY 5-minute ORB from the 2nd and 3rd candles (09:20-09:29): the first 5-minute close beyond the range buys the ATM call (put); stop the range's other end, target 1:1; one trade a day", 'Stock Mart Pro || Jyoti Karande Ingale', ('NIFTY_OPT',)),
    ('STB-02', "Doji at a level on NIFTY 5 minutes: the first later candle closing above (below) the doji's high (low) buys the ATM call (put); stop the doji's other end; target 1:1", 'Stock Burner', ('NIFTY_OPT',)),
    ('STB-03', 'Rejection (hammer) candle at support on NIFTY 5 minutes: the first print above its high buys the ATM call; stop its low; target 1:1', 'Stock Burner', ('NIFTY_OPT',)),
    ('STB-04', "Big engulfing candle on NIFTY 5 minutes: a big candle that engulfs the previous one buys the ATM call (put for a red one) at its close; stop the candle's other end; target 1:1", 'Stock Burner', ('NIFTY_OPT',)),
    ('STS-02', 'Long straddle triggers at 9:30: the ATM call and put each triggered at +15% of its 9:30 premium; the first to cross is bought; stop 25%, target 100%, out 15:14', 'Strategic Stocks', ('NIFTY_OPT',)),
    ('TAD-01', "Expiry-day 15:00 buy of the ATM call and ATM put together on NIFTY; stop when the pair's loss reaches Rs 100 per lot (his Rs 1000 for 10 lots); no target; both sold at 15:14", 'TradeTonic', ('NIFTY_OPT',)),
    ('TCH-09', '15-minute double Supertrend (ATR 5 with factors 3 and 2) on NIFTY: the first green (red) candle beyond both lines, or one back at the nearer line, the first print above its high (below its low) buys the ATM call (put); stop its other end; 1:2', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TCH-10', '5-minute Supertrend (ATR 10, factor 3) on NIFTY: the first green (red) candle beyond the line, or one back at it, the first print above its high (below its low) buys the ATM call (put); stop its other end; 1:2', 'Trader Chitra', ('NIFTY_OPT',)),
    ('TFT-01', "15-minute opening-range fake-out on NIFTY 5 minutes: a sweep of the 09:15 range high (low) that closes back, then the first print back at the 50% of the reversal's fair value gap buys the ATM put (call); stop the sweep extreme, target the nearest liquidity (at least 1R)", 'Turf For Trading ', ('NIFTY_OPT',)),
    ('TFT-02', "15-minute opening-range breakout with imbalance on NIFTY 5 minutes: after a 5-minute close beyond the 09:15 range, the first print back at the 50% of the continuation's fair value gap buys the ATM call (put); swing stop, target the nearest liquidity", 'Turf For Trading ', ('NIFTY_OPT',)),
    ('TIN-01', '15-minute Bollinger Band (20, 1.5) alert candle on NIFTY: a candle completely below the lower band, then a print above its high buys the call (above the upper band, below its low the put); stop the lowest alert low, max 75 points; target 4 times', 'Trader Insights', ('NIFTY_OPT',)),
    ('TLE-01', "First 5-minute candle's range: a later 5-minute candle with at least 60% of its body beyond it, the break of its far end buys the ATM call (put); stop its other end + 5 points; 1:1; out when a candle closes back inside and the next one follows through", 'Trading Learner', ('NIFTY_OPT',)),
    ('TLE-02', "30-minute IB zone on NIFTY: the first 30-minute candle's wicks become zones (wick +-0.09%); a later 30-minute candle whose body closes outside the zone buys the ATM call (put) at its close; stop the candle's other end, target 2R", 'Trading Learner', ('NIFTY_OPT',)),
    ('TLE-03', "30-minute IB zone rejection on NIFTY: a later 30-minute candle that pokes through the first 30-minute candle's wick zone (+-0.09%) and closes back buys the ATM call (put) at its close; stop the candle's other end, target 2R", 'Trading Learner', ('NIFTY_OPT',)),
    ('TLE-04', "30-minute IB zone retest on NIFTY: after a 30-minute candle closes outside the first 30-minute candle's wick zone, a later one that touches that candle's low (high) again and closes back outside buys the ATM put (call); stop its other end, 1:2", 'Trading Learner', ('NIFTY_OPT',)),
    ('TLE-05', 'Failed first attempt at the first 5-minute candle: after NIFTY pokes over its high without a real breakout candle, the first red candle closing back inside buys the ATM put (mirror: the call); stop 5 points beyond the poke; 1:1; from 9:30', 'Trading Learner', ('NIFTY_OPT',)),
    ('TRI-03', "RSI (14, bands 70 / 40) on NIFTY 5 minutes: after RSI is above 70 the support (dip) candle's high break buys the ATM call; stop its low (10-25 points); out when the RSI hits 40; put mirrored", 'Trader Insights', ('NIFTY_OPT',)),
    ('TRI-05', "MACD (24,34,9) cross with Stochastic (9,20,20) over (under) 50 and RSI over 70 (under 70) on NIFTY 5 minutes: the trigger candle's close buys the ATM call (put); no stop; out when the MACD recrosses", 'Trader Insights', ('NIFTY_OPT',)),
    ('TRS-01', "Expiry day after 12:00: NIFTY touches a 5-minute fair value gap, then the first print through the last 5-bar swing high (low) buys the ATM call (put); stop the touch extreme, out at the day's earlier high (low) or the next gap", 'Trading With Rai Sahab', ('NIFTY_OPT',)),
    ('TRT-01', '2:15 candle on NIFTY 15 minutes: when the 14:15-14:30 candle is small or sideways, the first print above its high buys the ATM call, below its low the ATM put; stop its other end, 1:2, out 15:14', 'TAMIL RETAIL TRADER', ('NIFTY_OPT',)),
    ('TRT-02', "Bollinger (20, 2) reversal on NIFTY 5 minutes: a close outside the lower band, then a higher second low closing inside it; the first print above that candle's high buys the ATM call; stop its low; target the upper band (mirror: put)", 'TAMIL RETAIL TRADER', ('NIFTY_OPT',)),
    ('TRT-03', "1 o'clock strategy: the first print above the 13:00 15-minute candle's high buys the ATM call, below its low the put; stop 13.5, target 20 option points; after a stop, two lots on the other side", 'Tamil Retail Trader', ('NIFTY_OPT',)),
    ('WYS-01', "NIFTY gap into the previous-day high (low) zone, then a 5-minute trend line break and a lower low (higher high) buys the ATM put (call); stop the candle's other end; target the opposite previous-day level", 'Wysetrade', ('NIFTY_OPT',)),
    ('YTT-02', 'First 5-minute candle broken by a body, then the reversal: after an upward break a green-red candle pair and a close below its low buys the ATM put (after a downward break a red-green pair and a close above its high the call); stop the highest high (lowest low) since the pair; target 1:2', 'Yours Telugu Trader', ('NIFTY_OPT',)),
    ('YTT-03', '5-minute NIFTY: the first candle that breaks the first candle with its body is the breaker; the next candle closing beyond it buys the ATM call (put); stop the lowest low of the last two candles, 1:2; one second entry after a stop', 'Yours Telugu Trader', ('NIFTY_OPT',)),
    ('AFM-01', "Fibonacci retracement 'golden respect': price holds the 50-61.8% zone of the last swing for 2+ candles, then an engulfing candle buys the call (put); stop beyond the swing's end; half out at the 0% level, rest until exhaustion", 'Asia Forex Mentor – Ezekiel Chew', ('NIFTY_OPT',)),
    ('AFM-02', 'Parabolic SAR flip with the 200 EMA: the SAR flips below the candles while price is over the EMA 200 buys the call (flips above under it, the put); stop the first SAR dot capped at 0.7%; target the next level, at least 1:1.5', 'Asia Forex Mentor – Ezekiel Chew', ('NIFTY_OPT',)),
    ('ALA-04', "10 / 20 EMA bumper on NIFTY 15 minutes: the 10 EMA crossing the 20 EMA on a marubozu candle; a print through that candle's extreme buys the call (put); stop its other end, 1:2; re-entry at the 10 EMA", 'Anant Ladha', ('NIFTY_OPT',)),
    ('BJJ-03', "ADX/DMI continuation on NIFTY 5 minutes (DI 13, ADX 8 over 20): in a trend the DI lines touch in a pullback without crossing and separate; a close beyond the pullback's high (low) buys the call (put); stop its low (high); 2:1", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-04', 'ADX/DMI reversal on NIFTY 5 minutes (DI 13, ADX 8 over 20): -DI crosses over +DI with ADX staying above 20, then a close under the last swing low buys the put (mirror: call); stop the opposite swing; 2:1', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-05', 'Ichimoku cloud breakout confirmed by the Chikou span: the candle on which price is above the cloud and the Chikou is clear of it buys the call (mirror: put); stop under the cloud; target 2:1', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-06', 'Ichimoku cloud breakout plus a MACD bullish crossover above zero plus the Chikou clear of the cloud: buy the call on the next candle (mirror: put); stop under the cloud; target 2:1', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-07', "Alligator (13/8/5) on NIFTY 15 minutes: lines sloping and ordered, price beyond them, a fractal confirmed; a print through the latest fractal's level buys the put (call mirror); stop the last opposite fractal and trailed at each new one", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-08', 'Momentum then pause (price action, 5m): after strong same-colour candles and a 1-3 candle consolidation, the first print beyond the consolidation buys the ATM call (below: put); stop its other end; half off at 1:2, rest trailed', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-09', 'Fade a rally that loses momentum at resistance (5m): shrinking candles into the level, then a rejection candle and a close under the up-trendline buys the ATM put (support: call); stop beyond the level; 1:2', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-10', "Ride the trend after a weak pullback (5m): in a down trend of lower tops and bottoms, small candles pull back; a close under the pullback's rising trend line buys the ATM put (up trend: call); stop beyond; 1:2", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-11', 'Trend change after a strong retracement (5m): a deep retracement of big candles in a trend, then a weak pullback into a resistance; a close under its rising trend line buys the ATM put (mirror: call); stop beyond; 1:2', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-12', 'Ichimoku Tenkan/Kijun cross with the cloud (5m): a bullish cross above the cloud then a close over the swing high buys the call, stop under the cross, out on the negative cross; a bearish cross below the cloud buys the put, stop over the cloud, out over Kijun', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-13', 'Ichimoku cloud breakout (5m): the first candle closing above the cloud buys the call at its close (closing below: the put); stop just beyond the cloud; out when a candle closes under Tenkan (over for the put)', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-14', "Ichimoku re-entry (5m): price above the cloud falls back between Tenkan and Kijun and bounces up: buy the call at the bounce close (below the cloud and a pullback into the zone: the put); stop the candle's other end; 1:2", 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BKM-02', 'Ichimoku (9/26/52/26) on 5 minutes: after the conversion line crosses the base line, the first candle closing beyond the cloud with the lagging span beyond price buys the call (mirror put); stop beyond the cloud, 1:2', 'Bazaar Ke Mahir', ('NIFTY_OPT',)),
    ('BTI-02', "Ichimoku (9/26/52) cloud trend change on 5 minutes: a close through the cloud, then a pullback rejected by the cloud and a close back beyond it buys the put (mirror: call); stop the candle's end, 1:2", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTI-03', "Ichimoku (9/26/52) cloud edge as support / resistance on 5 minutes: above the cloud a candle touching its upper edge and closing above buys the call (below: touching the lower edge and closing below buys the put); stop the candle's end, 1:2", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTI-04', "Inside bar after a level breakout, NIFTY 5 minutes: the breakout candle is the mother, the next candle sits inside it, and the candle after that closing above the mother's high buys the ATM call; stop the mother's low, target 1:2 (put: mirror)", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTI-05', "Double top / bottom, NIFTY 5 minutes: after the neckline breaks, wait for price to come back to it and show a rejection candle; its close enters (put at a top, call at a bottom); stop the candle's far end, target 1:2", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTI-06', "Shrinking candles with upper wicks into a resistance followed by a doji there, NIFTY 5 minutes: the doji's close buys the ATM put (support: call); stop the doji's far end, target 1:2", 'The Brain Titans', ('NIFTY_OPT',)),
    ('BTR-01', 'Price action at an old support: return to the area with a strong move and a bullish candle buys the call (resistance, bearish candle: put); not when price comes in on lower highs; stop just beyond the zone; target the swing high', 'Base trader', ('NIFTY_OPT',)),
    ('CAR-01', "Fibonacci 0.6 break on NIFTY 5 minutes: after a fractal down-swing a candle closes above its 0.6 retracement level (call); after an up-swing one closes below it (put); stop signal candle's other end, 1:2", 'The Chartistt', ('NIFTY_OPT',)),
    ('COI-01', 'Liquidity sweep + trendline + EMAs 9/13/21/55 on 5 minutes: after a swing low is swept and the falling trendline broken, the close of the candle where 9>13>21>55 are stacked buys the ATM call; stop its low; 1:2 (mirror put)', 'CoinSwitch', ('NIFTY_OPT',)),
    ('DDN-08', 'Daily CPR support / resistance on 5 minutes: candles above the CPR that touch its top and close back above buy the call (below it, a touch of the CPR bottom closing back below buys the put); stop beyond the CPR; held to the close', 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-09', "Daily pivots break on 5 minutes: with candles above the daily CPR a close above R1 and the previous day's high buys the call (below the CPR, a close under S1 and the previous day's low the put), later breaks of R2 / R3 (S2 / S3) too; stop beyond the level; held to the close", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-10', "30-minute ADX over 25 with -DI over 25 and +DI under 20 (mirror for a call): a print under the signal candle's low buys the put at the strike nearest high+ATR; stop signal high + ATR(14); out if ADX falls under 25", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-11', 'Dual Bollinger bands (20, 2 and 20, 1) on 15 minutes: a close through the 1-SD band from inside buys the put (call above); out when price closes back inside it; stop and trending filter ours', 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-12', 'Bollinger (20, 2.5) overextension fade on 15 minutes: after price pierces the 2.5-SD band, the candle that closes back inside it buys the other way (put at the top, call at the bottom); target the 20 average; stop its extreme', 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-13', "Supertrend (10, 3): the 30-minute line gives the view, a 10-minute flip in that direction enters at the next candle's open; stop the swing; trail with the 10-minute line; re-enter on later flips", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DDN-17', "CPR scalp against the weekly side (5m): candles below the daily CPR while the hourly chart is not below the weekly CPR: rejection at the daily CPR, or a close under S1 and the previous day's low, buys the put (call: mirror); out at the next level or after 30 minutes", 'Upsurge Club', ('NIFTY_OPT',)),
    ('DHN-09', 'RSI(14) divergence beyond 70 (30) on 5 minutes, then the Stochastic sell (buy) signal buys the ATM put (call) at that close; stop the recent high (low), out on the Stochastic reversal', 'Dhan', ('NIFTY_OPT',)),
    ('DRA-01', "200 EMA side plus trendline break on NIFTY 15 minutes: above the EMA a close above a falling trendline buys the call, below it a close under a rising trendline buys the put; stop the signal candle's other end, 1:2", 'Devansh Rai', ('NIFTY_OPT',)),
    ('E2C-04', 'Ichimoku conversion (9) / base (26) line cross on NIFTY 5 minutes: a close above both after the conversion line crosses above the base line buys the call (mirror: put); stop 0.05% under the base line; trailed', 'Equity2Commodity', ('NIFTY_OPT',)),
    ('E2C-05', "Ichimoku cloud break on NIFTY 5 minutes (9/26/52/26): the first candle closing above the cloud, with the conversion line above the base line, buys the call (below it, conversion under base: the put); stop the signal candle's other end; 1:2", 'Equity2Commodity', ('NIFTY_OPT',)),
    ('ECU-04', 'Renko (12-point bricks on 15-minute closes) with EMA 9 / 21: after a pullback to the 9 EMA, the second same-colour brick buys the call (red: the put); stop the 21 EMA; out when a brick closes beyond the 9 EMA', 'Ecom Udaan', ('NIFTY_OPT',)),
    ('GRW-06', 'CCI trend-following on 5 minutes: 20 MA above 50 MA, a pullback that touches the 20 MA, then CCI crosses back above -100 buys the call (mirror: puts, CCI back under +100); stop the previous swing', 'Trading with Groww', ('NIFTY_OPT',)),
    ('GRW-07', 'CCI divergence on 5 minutes: price makes a lower low while the CCI makes a higher low buys the call (mirror: higher high with a lower CCI high buys the put); stop the second low; target 1:2', 'Trading with Groww', ('NIFTY_OPT',)),
    ('HBH-01', "RSI (14) divergence on closing prices, 3-7 candles, RSI at or under 40 (at or over 60), NIFTY 15 minutes: first print beyond the first opposite candle's extreme enters; stop the divergence / entry extreme; target the swing, at least 1:2", 'Harsh Bhagat', ('NIFTY_OPT',)),
    ('KSH-01', 'Supertrend (ATR 7, multiplier 1) on 15 minutes: the close flipping above the line buys the ATM call (below it the put); out on the flip back, at 15:02, at +Rs 2000 or -Rs 750 a lot', 'Kaushik Shah', ('NIFTY_OPT',)),
    ('MRK-01', "Bullish flag on 5 minutes: after a strong rise and a downward consolidation, a close above the consolidation's high buys the call (bear flag: close below the low, the put); stop just beyond the consolidation; target 1% of NIFTY", 'marketfeed', ('NIFTY_OPT',)),
    ('MRK-02', "5 EMA crosses the 20 EMA on 5 minutes: the close of the crossing candle buys the call (cross down: the put); stop the previous candle's low (high); target 1% of NIFTY", 'marketfeed', ('NIFTY_OPT',)),
    ('MRK-03', "Previous-range breakout on 5 minutes: a close above the previous day's high buys the call, below its low the put; stop the previous candle's low (high); target 1.5 x risk; none in the first 15 and last 30 minutes", 'marketfeed', ('NIFTY_OPT',)),
    ('MRK-04', "NR7 range breakout on 5 minutes: only when the previous day had the narrowest range of the last 7 days, a close above its high buys the ATM call (below its low the put); stop the previous candle's low (high); target 1.5 x risk; none in the first 15 and last 30 minutes", 'marketfeed', ('NIFTY_OPT',)),
    ('NJT-01', "Optimal trade entry on NIFTY 5 minutes: with the 50 EMA side, the first print back at the 61.8% level of the last fractal swing leg buys the call (put); stop 0.05% beyond 78.6%, target the swing's end", 'Neeraj Joshi Talks', ('NIFTY_OPT',)),
    ('PRT-06', "Shooting star at the top / inverted hammer at the bottom of the move on 5 minutes: the next candle must close (body) beyond its low (high); enter at that close; stop the star's far end; 1:2", 'Pushkar Raj Thakur: Stock Market Educator', ('NIFTY_OPT',)),
    ('RJU-01', "Ashwani Gujral's 20-200 on the 3-minute chart: a big candle closing above the 200 EMA, 20 EMA rising, close to the 200 EMA, buys the call (mirror: put); stop the signal candle's low; trail", 'Rishi Juneja', ('NIFTY_OPT',)),
    ('SBH-03', "Stochastic 75/25 with a 62 moving average on 5 minutes: with the average rising, the stochastic coming back above 25 buys the call on a print over that candle's high (falling average and a return under 75: the put); stop its other end; 1:2", 'SIDDHARTH BHANUSHALI', ('NIFTY_OPT',)),
    ('SDI-01', "Trendline break + trend change on 5 minutes: higher low, close above the line, close above the previous high (breakout candle), then a close above that candle's high buys the ATM call; stop its low; 1:2 (mirror: put)", 'Stock Dictionary.', ('NIFTY_OPT',)),
    ('SDI-02', 'Trendline break + trend change on 5 minutes, then break-and-retest of the previous high: the first candle back to it that closes above it (rejection) buys the ATM call; stop its low; 1:2 (mirror: put)', 'Stock Dictionary.', ('NIFTY_OPT',)),
    ('SIM-03', 'Scalping with four tools: candles above the upper Bollinger (20, 1) band on a narrow or inside-value CPR day with RSI above 70 buys the call (below the lower band: put); Parabolic SAR is the stop and exit', 'The Simple Trade', ('NIFTY_OPT',)),
    ('SMH-01', 'Triple Supertrend on NIFTY 15 minutes (10,1), (11,2), (12,3): the close where all three are green buys the ATM call, all red the put; out when any one turns against (stop and trail in one), target 1:5', 'Strike Money Hindi', ('NIFTY_OPT',)),
    ('SMH-02', 'Supertrend plus ADX: when ADX (14) crosses above 20 from below, the Supertrend colour sets the side (red: put, green: call); stop at the Supertrend line, which trails and is the exit; 5 minutes', 'Strike Money Hindi', ('NIFTY_OPT',)),
    ('SMH-03', "Supertrend plus Ichimoku cloud on 5 minutes: with Supertrend green and price closing out above the cloud buy the ATM call (red and below the cloud: put); stop the signal candle's far end; target 1:5; out when Supertrend turns", 'Strike Money Hindi', ('NIFTY_OPT',)),
    ('SMT-01', "9:20 strategy on NIFTY 5 minutes: a candle closing above (below) the 9:15 candle's high (low) buys the ATM call (put) at its close; stop its low if big else the first candle's low; target 1:2", 'Stock Market Telugu Tips', ('NIFTY_OPT',)),
    ('STS-03', '9 / 15 EMA scalp, NIFTY 5 minutes: both EMAs sloping up and a strong green candle (body over 75%, lower wick under 10%, or a hammer) straddling the 9 EMA; entry at its close, stop its low, target 1:2 (put: mirror)', 'Strategic Stocks', ('NIFTY_OPT',)),
    ('TAI-01', 'Ichimoku lagging span crossing Span B on 15 minutes: the close of the crossing candle buys the ATM call (cross down: the put); stop the lower of the two previous relative lows; exit and reverse on the opposite cross', 'Technical Analysis Institute', ('NIFTY_OPT',)),
    ('TCH-11', "Donchian (20) on NIFTY 15 minutes: the first print above the previous 20 candles' high buys the ATM call (below their low: the put); stop and exit the channel's middle line, trailing; no target", 'Trading Chanakya', ('NIFTY_OPT',)),
    ('TCI-07', "Inside-bar cluster at a seller zone on NIFTY 5 minutes (previous-day or 9:15-9:30 high): a close below the cluster buys the put (buyer zone: the call); stop the cluster's high; half out at 1:2, rest trailed", 'TRADING CAFE INDIA', ('NIFTY_OPT',)),
    ('TDD-04', 'Double Supertrend on 1 minute (ATR 60, factors 3 and 2, close as source): when both turn the same side, the close of that 1-minute candle buys the ATM call (both red: the put); stop and exit the factor-2 line flipping', 'Trade With Dr Devendra', ('NIFTY_OPT',)),
    ('TOP-01', "Parabolic SAR with ADX (14) over 20 on 5 minutes: the ADX closing back above 20 enters on the SAR's side, a SAR flip while ADX is over 20 reverses; stop beyond the signal candle; out when the SAR flips", 'TopDogTrading', ('NIFTY_OPT',)),
    ('TRL-01', 'Golden pocket: after a strong impulse leg, price retraces into the 0.618-0.786 Fibonacci area and a candle then closes back outside the 0.5 level; entry at that close, stop beyond 0.786, target 1:2 (NIFTY 5 minutes)', 'The Trading School', ('NIFTY_OPT',)),
    ('VPD-04', '5-minute trend following: the first close beyond a level buys the put (call) 4 strikes in the money; stop and trail at the last swing; a break of the previous swing flips to the other side; max 2 trades; no expiry day', 'Virendra Pandey', ('NIFTY_OPT',)),
    ('AAT-02', "Heikin Ashi 1-hour: with the 4-hour trend down and EMA 10 under EMA 30, a red HA candle with no upper wick buys the ATM put at the next candle's open (green, no lower wick, EMA 10 over 30: call); stop the last swing high (low); out on the opposite confirmation candle", 'A&A Trading Blog', ('NIFTY_OPT',)),
    ('ANG-08', "3/30 EMA on NIFTY 5 minutes: after EMA 3 crosses 30, the first print above a big green candle or hammer (below a big red candle or shooting star) buys the ATM call (put); stop the candle's other end; out when EMA 3 crosses back", 'Angel One', ('NIFTY_OPT',)),
    ('ARV-01', "Nitin Murarka's 5 steps: at 11:00 NIFTY above its open and the ATM strike's put/call change-in-OI PCR above 1 (below its open and PCR under 1: put); then the first return of the option to its own VWAP buys the ATM call (put); stop 20, target 30 option points", 'The Arvindams', ('NIFTY_OPT',)),
    ('BJJ-15', 'Ichimoku cloud retest with a DMI cross (5m): after a breakout price comes back to the cloud, holds it, and +DI crosses over -DI with the Chikou clear of the cloud: buy the call (mirror: put); stop beyond the cloud; 2:1', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BJJ-16', 'Ichimoku support with an RSI bullish reversal (5m): price makes a higher low at the cloud or the Tenkan / Kijun lines while the RSI makes a lower low: buy the call when the low is confirmed (mirror: put); stop below that low; 2:1', 'Bharat Jhunjhunwala', ('NIFTY_OPT',)),
    ('BKM-03', 'Triple EMA 5 / 8 / 13 cluster on 5 minutes: after a lower high, a close below all three with EMA 5 < 8 < 13 buys the ATM put (mirror: call); stop the immediate high; out only when the averages have turned and price closes beyond them', 'Bazaar Ke Mahir', ('NIFTY_OPT',)),
    ('E2C-06', "9/21 EMA side plus a chart-pattern break on 5 minutes: with the 9 EMA under (over) the 21, the first print through the neckline of a double top (bottom) or a consolidation box buys the ATM put (call); stop the pattern's far end; 1:2", 'Equity2Commodity', ('NIFTY_OPT',)),
    ('E2C-07', 'Straddle-chain support / resistance: a strike with put/call OI ratio above 2 is strong support (first touch buys the ATM call), below 0.5 strong resistance (touch buys the put); stop 45 NIFTY points beyond the level', 'Equity2Commodity', ('NIFTY_OPT',)),
    ('HPL-07', 'Bollinger (20,2) W / M on 5 minutes: band exit, swing low, a lower (or equal) low, then a 5-minute close above the last swing high buys the ATM call; stop the second low; half at 1:1, rest at the start of the drop', 'HOLD with Priyank', ('NIFTY_OPT',)),
    ('NGU-01', 'Triangle on NIFTY 1 minute plus the same triangle on the ATM option: when NIFTY and the option (call chart for an up break, put chart for a down break) both break out, buy it; stop on the NIFTY chart; sell in steps at 1R to 4R', 'NiFTY Gurukulam', ('NIFTY_OPT',)),
    ('NMN-04', "Intraday change-in-OI put/call ratio on NIFTY's chain: above 1 buys the ATM call, below 1 the ATM put, at the first 5-minute close on that side; stop last 5 candles' end, 1:2", 'Nitin Murarka Nifty ke Nishanebaaz', ('NIFTY_OPT',)),
    ('PCA-01', "Expiry-day gamma blast: after 14:30 (day range under 1%) the ATM straddle on 1 minute breaks its previous swing high, the spot's side picks the ATM call or put; stop below the breakout minute on the option, target the double of the premium", 'Pivot Call', ('NIFTY_OPT',)),
    ('RUM-01', "Opening range reversal: day's first 15-min candle at least 25% of the daily ATR against the 50 SMA bias; a print over the previous red 5-min candle's high buys the ATM call (mirror: put); stop the day's low; target the open", 'The Rumers', ('NIFTY_OPT',)),
    ('RUM-02', "Delayed opening-range reversal (5m): later in the day a straight run of red candles falls at least 25% of the daily ATR while NIFTY is above its 50 SMA; the first print over the last red candle's high buys the ATM call (mirror: put); stop under that candle, target the start of the move", 'The Rumers', ('NIFTY_OPT',)),
    ('SIA-01', "Heikin Ashi 15 minutes: a doji at a top or bottom, then a candle with open = low (open = high), the first print through its high (low) buys the ATM call (put); stop the doji's low (high); trail, out on the first red (green)", 'Stock Investment Academy by Amar Bhatia Sir', ('NIFTY_OPT',)),
    ('SIA-02', "Heikin Ashi 15 minutes: a doji at a top or bottom, then one of the next two candles opens at its low (high), the first print through its high (low) buys the ATM call (put); stop the doji's low (high); trail, out on the first red (green) candle", 'Stock Investment Academy by Amar Bhatia Sir', ('NIFTY_OPT',)),
    ('TBI-01', 'AlgoTest momentum buying: at 09:35 the call and the put priced nearest Rs 90; each is bought when its premium is 10 points above its 09:35 price; stop 10 points trailed 1 per 1; out 15:00; one re-entry after a stop', 'Trade Bazaar India', ('NIFTY_OPT',)),
    ('TCH-12', "1-minute scalp: price above the 50 EMA with RSI over 60 (below it with RSI under 40); a print through the candle's high (low) buys the call (put); stop the candle's other end; target 4 NIFTY points", 'Trader Chitra', ('NIFTY_OPT',)),
    ('THU-05', '15-minute trendline break (two touches, closing beyond it with a body) in the direction of 9/21 EMA and the 200 EMA side; entry the next print, stop the 1-minute swing, 1:2 then stop to cost and trail', 'Trade Hunter', ('NIFTY_OPT',)),
    ('TRP-01', 'Triple EMA 200/50/20 pullback on NIFTY 15 minutes: with 20 under 50 under 200 (or the reverse), a close above (below) the 20 then back through it without closing beyond the 50 buys the put (call); stop the swing; 1:2', 'Trade Pro', ('NIFTY_OPT',)),
    ('UKR-01', 'Expiry-day 1:30 rally pair: strikes one OTM each side fixed at 13:15; when both premiums meet at 10-14 buy both (1 lot each); no stop; trail 5 points once +10', 'Ungal Krish', ('NIFTY_OPT',)),
    ('UKR-02', 'Expiry-day 2:30 rally pair: one strike OTM each side; when both premiums meet at 8-12 buy both (1 lot each); no stop; trail 5 points once +10', 'Ungal Krish', ('NIFTY_OPT',)),
    ('VJI-02', "VWAP with the day's trend (15 minutes, on the ATM option's own VWAP): with the hourly trend up, a 15-minute close of the call's premium above its VWAP buys the call (trend down: the put's premium above its own VWAP buys the put); stop and trail the VWAP", 'VJINVESTMENT', ('NIFTY_OPT',)),
)
for _sid, _name, _ch, _mkts in YCI2_STRATEGIES:
    ACCOUNTS.append(_a(_sid, YCI2, _name, _ch, *[(_m, "V0") for _m in _mkts]))
# YOUTUBE OPTION STRATEGIES ON DELTA EXCHANGE (10 Dec 2026, the owner: the Bitcoin and gold option strategies of the
# YouTube videos he listed, paper traded on Rs 10 lakh each with Delta Exchange's real option quotes; gold under the
# Gold tab, Bitcoin under the Crypto tab). 42 videos read (backend/research/youtube_delta_options_2026_12/read), the 23
# complete strategies coded there (dx_strategies.py, with every assumption listed). Multi-leg positions on Delta India's
# BTC and XAUT option chains, recorded every minute by dx_chain.py and run by dx_desk.py (cycle group "options"). One
# unit = one contract of each leg (x its ratio); the ledger sizes units at 1% of equity at risk, and each trade states
# its own margin per unit (`margin_unit`). Paper only: no live desk can copy an option book (their markets are not
# BTCUSD / XAUTUSD).
DXO = "youtube_delta_options"
MONEY["BTC_OPT"] = Money("options", "USD", margin=1.0, step=1.0, overnight=True)
MONEY["XAUT_OPT"] = Money("options", "USD", margin=1.0, step=1.0, overnight=True)
LABEL["BTC_OPT"] = "Bitcoin options (Delta)"
LABEL["XAUT_OPT"] = "Gold options (Delta XAUT)"
DXO_STRATEGIES = (
    ('DXB-01', "BTC 0DTE strangle at 09:20 IST: sell today's OTM4 call and put; each leg stopped at 100% (premium doubled); one re-cost re-entry per leg (sold again when its price is back at the entry); out 17:29 IST", 'AlgoTest', ('BTC_OPT',)),
    ('DXB-02', "BTC premium-80 momentum buy: at 19:30 IST lock the call and the put of the next day's expiry priced nearest $80; buy either once its price is 140% above the lock; stop 60% under the entry, raised 5% of the entry for each 6% gained; out 17:29 IST next day; Tue, Wed, Thu and Sun only", 'AlgoTest', ('BTC_OPT',)),
    ('DXB-03', "BTC overnight strangle at 23:00 IST: sell the OTM15 call and put of the next day's expiry; each leg stopped at 100%; up to two re-cost re-entries per leg; out 17:15 IST next day", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-04', "BTC overnight strangle at 23:30 IST: sell the OTM15 call and put of the next day's expiry; each leg stopped at 50%; up to four re-cost re-entries per leg; out 17:15 IST next day", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-05', "BTC 2% strangle at 21:00 IST: sell the call and put nearest 2% from spot on the next day's expiry; out when the pair has lost 70% of its premium or costs twice the credit, else 17:00 IST next day; no weekend trades", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-06', "BTC monthly strangle: sell next month's monthly call and put priced nearest $1000 each; when either leg's price doubles close both; book at 10% of the credit; open a new one at once after either", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-07', "BTC weekly strangle: sell the call and put priced nearest $200 on the first Friday expiry at least 7 days out; when either leg's price doubles close both; book at 10% of the credit; open a new one at once after either", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-08', "BTC monthly iron condor: on next month's monthly sell the call and put priced nearest $1000, buy wings further out priced nearest 40% of each; book at 10% of the net credit, cut at a 5% loss; wait a day, then the next", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-09', 'BTC weekly iron condor: on the first Friday expiry at least 7 days out sell the call and put priced nearest $200, buy wings priced nearest 40% of each ($80); book at 10% of the net credit, cut at a 7% loss; wait a day, then the next', 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-10', "BTC next-day iron fly: at 20:00 IST sell the next day's ATM call and put, buy the call and put 600 points away; out at a 10% profit or loss of the maximum loss, else 08:00 IST", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-11', "BTC 5:3 double calendar (Hawk spread): Friday 11:00 IST sell 5 of the next Friday's call and put priced nearest $300, buy 3 of the following Friday's call and put priced nearest $300; Monday 11:00 IST, if in profit, buy 5 of the next strike beyond each sold one; everything out 11:00 IST on the first expiry day, and the next one opens", 'Delta Exchange', ('BTC_OPT',)),
    ('DXB-12', "BTC 0DTE iron condor at 14:00 IST: sell today's call and put nearest 250 points from BTC, buy 1.1 times as many nearest 500 points away; no stop; held to the 17:30 IST settlement", 'Optionables', ('BTC_OPT',)),
    ('DXB-13', "BTC 0DTE hedged strangle at 14:00 IST: sell today's call and put nearest 750 points from BTC, buy the ones nearest 1,000 points away; each sold leg stopped when its price doubles; held to the 17:30 IST settlement", 'Optionables', ('BTC_OPT',)),
    ('DXB-14', "BTC 0DTE strangle at 09:35 IST: sell today's OTM5 call and put; each leg stopped at 75%; after a stop sell that side again at once at OTM5 (once per side); out 17:25 IST", 'Theta Gainers', ('BTC_OPT',)),
    ('DXB-15', "BTC 0DTE strangle at 09:00 IST: sell today's call and put priced nearest $100 each; each leg stopped at 105%; out 17:00 IST", 'Theta Gainers', ('BTC_OPT',)),
    ('DXB-16', "BTC ATM straddle at 18:00 IST: sell the next day's ATM call and put; out when 50% of the credit is earned or the loss equals the credit; else held to expiry", 'Theta Gainers', ('BTC_OPT',)),
    ('DXB-17', "BTC 2-day strangle at 22:30 IST: on the expiry two days out sell the call and put 1.8 times the ATM straddle's price away from ATM; each leg stopped at 100%; out 17:25 IST on the expiry day; a new one every night", 'Theta Gainers', ('BTC_OPT',)),
    ('DXB-18', "BTC ATM straddle at 17:31 IST: sell the new daily's ATM call and put; out when the pair costs 2100/1860 of the credit; then sell the same strikes again when their total is back at the first credit, at most twice; else held to expiry", 'Theta Gainers', ('BTC_OPT',)),
    ('DXB-19', "BTC monthly matched strangle: sell the farthest listed call and put of the monthly (this month's in its first 5 days, else next month's), the cheaper side moved in to match the other's premium; when one leg costs 3 times the other, buy back the cheaper and sell that side at the expensive leg's premium, until a straddle; out at 70% of the first credit earned or a loss equal to it", 'Theta Gainers', ('BTC_OPT',)),
    ('DXG-01', "XAUT Friday call calendars at 12:30 IST: sell today's ATM call and buy tomorrow's same strike, and the same two strikes ($20) higher; no stop; the sold calls expire 21:30 IST, the bought ones are sold then", 'Pushkar Raj Thakur', ('XAUT_OPT',)),
    ('DXG-02', 'XAUT bear call spread on 9 < 30 < 100 hourly moving averages: sell the call about 1.04% above gold, buy the one about 1.04% higher; held while the order lasts (renewed after each expiry), bought back when it breaks', 'Dhan', ('XAUT_OPT',)),
    ('DXG-03', 'XAUT bull put spread on 9 > 30 > 100 hourly moving averages: sell the put about 1.5% below gold, buy the one 2.1% under it; held while the order lasts (renewed after each expiry), bought back when it breaks', 'Dhan', ('XAUT_OPT',)),
    ('DXG-04', 'XAUT strangle at 16:30 IST: sell the OTM1 call and put; each leg out at a 75% target or a 30% stop; one re-cost re-entry per leg after a stop; everything out 23:00 IST; Monday to Friday', 'AlgoTest', ('XAUT_OPT',)),
)
for _sid, _name, _ch, _mkts in DXO_STRATEGIES:
    ACCOUNTS.append(_a(_sid, DXO, _name, _ch, *[(_m, "V0") for _m in _mkts]))
DXO_LIST: dict = {}                                  # strategy id -> the owner's list it came from (its start: settings)
# The owner's second list (50 more channels, 10 Dec 2026): flat until settings.dxo_start(2).
DXO_LIST2: tuple = (
    ('DXB-20', 'BTC 30-day straddle + strangle with a 60-day hedge: on the expiry nearest 30 days sell 3 ATM calls and puts and 4 calls and puts 8,000 points out, on the expiry nearest 60 days buy 3 calls and puts 5,000 points out; out 3 days before the sold expiry or at a loss of 30% of the margin; the next one when flat', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-21', "BTC 0DTE strangle hedged by tomorrow's straddle: at 12:30 IST sell 3 of today's calls and puts 1,000 points out, buy 4 of tomorrow's ATM calls and puts; everything out 16:30 IST; no stop", 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-22', 'BTC 10x call sale with a put hedge: at 17:31 IST sell 10 calls 3,000 points out on the next daily expiry, buy 1 put 500 points out on the daily after it; everything out 09:30 IST on the expiry day', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-23', 'BTC call ladder: at 17:31 IST on the next daily expiry buy 1 call 2,000 points out, sell 2 at 3,000, buy 3 at 4,000, sell 8 at 5,000; out at 70% of the best possible result, else 13:30 IST on the expiry day', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-24', 'BTC 30-day iron fly + 15x wide strangle: on the expiry nearest 30 days sell the ATM call and put, buy the call and put 5,000 points out, sell 15 calls and puts 20,000 points out; out at 70% of the best possible result, else 10 days before expiry; the next one when flat', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-25', "BTC 0DTE long strangle: every day at 12:30 IST buy today's call and put 1,000 points out; held to the 17:30 IST settlement", 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-26', "BTC next-day 1x2 iron fly + 2,000-point strangle: at 19:00 IST on the next day's expiry sell 1 ATM call and put, buy 2 calls and puts 600 points out, sell 2 calls and puts 2,000 points out; out at a 2% profit or a 2% loss of the margin, else held to the 17:30 IST settlement", 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-27', 'BTC calendar: buy the ATM call and put of the first expiry at least 30 days out, sell the call and put 4,000 points out on the expiry nearest 17 days; out after 17 days or when the sold legs settle, or at a loss of 3% of the margin; the next one when flat', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-28', 'BTC Bollinger breakout option sale: when an hourly close breaks the 20-hour, 1-deviation Bollinger band, sell the put at the lower band (an upward break) or the call at the upper band (a downward break) on the first daily expiry at least 3 hours away; bought back when its price doubles, else held to the settlement; one at a time', 'CoinSwitch', ('BTC_OPT',)),
    ('DXB-29', "BTC weekend call calendar: every Thursday at 18:00 IST sell Saturday's ATM call and buy Sunday's call at the same strike; out when the sold call settles (Saturday 17:30 IST), the bought one sold then; no stop", 'Crypto Mastery with RK Gupta', ('BTC_OPT',)),
    ('DXB-30', 'BTC weekly 30-day put credit spread: every Monday at 18:00 IST on the expiry nearest 30 days sell the put nearest 30 delta and buy the put nearest 10 delta; out at 50% of the credit kept, else 2 days before the expiry; no stop; up to 7 at once', 'Option Alpha', ('BTC_OPT',)),
    ('DXB-31', "BTC 0DTE iron fly at yesterday's close: every day at 11:30 IST sell today's call and put at the strike nearest BTC's last 17:30 IST settlement, buy the call and put 0.2% of BTC further out; only when the four legs' bid-ask spreads add up to at most 20% of the wing width; no stop; held to the settlement", 'Option Alpha', ('BTC_OPT',)),
    ('DXB-32', 'BTC weekly 10-day iron condor: every Monday at 18:00 IST, when the ATM implied volatility of the expiry nearest 10 days is above 20%, sell its call and put nearest 15 delta and buy the ones nearest 5 delta; out at 30% of the credit kept, else a day before the expiry; no stop', 'Option Alpha', ('BTC_OPT',)),
    ('DXB-33', 'BTC daily 45-day call spread: every day at 11:15 IST on the expiry nearest 45 days buy the call nearest 60 delta and sell the call nearest 55 delta; out at a 10% profit or a 30% loss of the debit, else held to expiry; up to 7 at once', 'Option Omega', ('BTC_OPT',)),
    ('DXB-34', "BTC monthly 16-delta strangle: on the 1st of each month at 18:00 IST sell the call and put nearest 16 delta of next month's monthly expiry; bought back when the pair costs twice the credit, else held to expiry", 'projectoption', ('BTC_OPT',)),
    ('DXB-35', "BTC 0DTE ATM straddle at 11:20 IST: sell today's ATM call and put; each leg bought back when its price is 20% above its sale; whatever is open bought back at 17:20 IST; no re-entry", 'In The Money by Zerodha', ('BTC_OPT',)),
    ('DXB-36', 'BTC 45-day monthly ATM straddle: 45 days before each monthly expiry, at 17:15 IST, sell its ATM call and put; at each hourly close out when the pair costs 50% of the credit (target) or 200% of it (stop); else 21 days before the expiry', 'In The Money by Zerodha', ('BTC_OPT',)),
    ('DXB-37', 'BTC 45-day monthly 30-delta strangle: 45 days before each monthly expiry, at 17:15 IST, sell its call and put nearest 30 delta; at each hourly close out when the pair costs 50% of the credit (target) or 200% of it (stop); else 21 days before the expiry', 'In The Money by Zerodha', ('BTC_OPT',)),
    ('DXB-38', "BTC six 0DTE ATM straddles a day: at 11:20, 12:20, 13:20, 14:20, 15:20 and 16:20 IST, each a separate trade, sell today's ATM call and put; each leg bought back when its price is 50% above its sale; whatever is open bought back at 17:20 IST", 'In The Money by Zerodha', ('BTC_OPT',)),
    ('DXB-39', "BTC six 0DTE 20-delta strangles a day: at 11:20, 12:20, 13:20, 14:20, 15:20 and 16:20 IST, each a separate trade, sell today's call and put nearest 20 delta; each leg bought back when its price is 50% above its sale; whatever is open bought back at 17:20 IST", 'In The Money by Zerodha', ('BTC_OPT',)),
    ('DXB-40', "BTC Thursday 15-day call calendar: every Thursday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 15 days and buy the same strike's call on the later expiry nearest 20 days; out at a 10% profit on the debit, else Monday at 17:30 IST; no stop", 'Sheridan Risk Management', ('BTC_OPT',)),
    ('DXB-41', "BTC Thursday 15-day calendar with a break-even stop: every Thursday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 15 days and buy the same strike's call on the later expiry nearest 18 days; out at a 10% profit on the debit, or when BTC goes 0.17% beyond an expiration break-even, else Tuesday at 17:30 IST", 'Sheridan Risk Management', ('BTC_OPT',)),
    ('DXB-42', "BTC Wednesday 16-day calendar with a break-even stop: every Wednesday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 16 days and buy the same strike's call on the later expiry nearest 21 days; out when BTC leaves the expiration break-evens, else Friday at 17:30 IST; no target", 'Sheridan Risk Management', ('BTC_OPT',)),
    ('DXG-05', "XAUT 0DTE strangle + next-expiry iron fly: at 19:30 IST buy 5 of today's calls and puts 20 points out; on the later listed XAUT expiry sell 2 ATM calls and puts and buy 5 calls and puts 20 points out; everything out 21:00 IST; no stop", 'Crypto Options Academy', ('XAUT_OPT',)),
)
DXO_STRATEGIES = DXO_STRATEGIES + DXO_LIST2
DXO_LIST.update({_r[0]: 2 for _r in DXO_LIST2})
for _sid, _name, _ch, _mkts in DXO_LIST2:
    ACCOUNTS.append(_a(_sid, DXO, _name, _ch, *[(_m, "V0") for _m in _mkts]))
# List 4 (11 Dec 2026, the owner: "can't you add complete rules by yourself?"): list-2 videos read as incomplete, ambiguous
# or concept whose missing rules the coder completed under one fixed policy (backend/research/youtube_delta_options_2026_12/
# COMPLETE_BRIEF3.md; each book's own fills marked "C:"): flat until settings.dxo_start(4).
DXO_LIST4: tuple = (
    ('DXB-43', 'BTC weekly put and call credit spreads: every Friday at 17:35 IST on the expiry nearest 7 days sell 2 puts 4,000 points below BTC and buy 2 puts 5,500 below, sell 1 call 1,500 points above and buy 1 call 2,000 above; out when the legs cost 50% of the credit to buy back (target) or twice the credit (stop), else held to expiry', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-44', 'BTC 30-day 1x7 put ratio: whenever flat, at 17:35 IST on the first listed expiry more than 30 days out, buy 1 ATM put and sell 7 puts 10,000 points out of the money; out at 50% of its best possible result at expiry (target) or at a loss of 1 R, the risk it was sized on (stop); else held to expiry', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-45', 'BTC 3:2 ratio iron condor: whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, sell 3 calls and 3 puts 3,000 points out of the money and buy 2 calls and 2 puts 7,000 points out; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-46', 'BTC 30-day ATM straddle with far wings: whenever flat, at 17:35 IST on the first listed expiry more than 30 days out, sell 2 ATM calls and 2 ATM puts, buy 5 puts 8,000 points out of the money, sell 60 calls 30,000 points out and 50 puts 19,000 points out; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-47', 'BTC put butterfly with a 5x1 call ratio, held 60 days: whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, sell 1 put 4,000 points out of the money, buy 2 puts 5,000 out and sell 1 put 7,000 out, sell 5 calls 19,000 out and buy 1 call 21,000 out; out 60 days after entry or at expiry, sooner at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop)', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-48', 'BTC monthly far put sale with a next-month ITM put: whenever flat, at 17:35 IST on the listed monthly expiry nearest 25 days, sell 5 puts 10,000 points out of the money and 4 puts 11,000 out, and buy 1 put 2,000 points in the money on the next monthly; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else when the sold puts settle, the bought put sold then', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-49', 'BTC 24-hour calendar strangle: every day at 17:35 IST buy 3 calls and 3 puts 500 points out of the money on the first expiry more than 24 hours away and sell 4 calls and 4 puts 500 points out on the first expiry more than 48 hours away; out after 24 hours, sooner at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop)', 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-50', "BTC same-day 2,000-point strangle x4 hedged by tomorrow's 1,000-point strangle x3: every day at 11:00 IST sell 4 calls and 4 puts 2,000 points out of the money on today's expiry and buy 3 calls and 3 puts 1,000 points out on tomorrow's; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else at the 17:30 IST settlement, the bought legs sold then", 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-51', "BTC daily ATM straddle with a 5% daily and weekly shield: every day at 17:35 IST on the next day's expiry sell the ATM call and put and buy a put 5% below and a call 5% above BTC, and buy the same 5% put and call on the first Friday expiry after it; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else when the daily legs settle, the weekly ones sold then", 'Crypto Options Academy', ('BTC_OPT',)),
    ('DXB-52', 'BTC long-dated call and put ratios (his 35K / 50K / 55K calls and 25K / 20K puts at BTC 35K): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy the ATM call, sell 2 calls 42.9% above BTC and 1 call 57.1% above, buy 1 put 28.6% below and sell 2 puts 42.9% below; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry', 'P R Sundar', ('BTC_OPT',)),
    ('DXB-53', 'BTC bearish put ratio with short wings (his 22K / 15K / 13K puts and 25K / 30K calls at BTC 20K): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy 1 put 10% above BTC (in the money), sell 4 puts 25% below and 1 put 35% below, sell 1 call 25% above and 1 call 50% above; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry', 'P R Sundar', ('BTC_OPT',)),
    ('DXB-54', 'BTC 1x4 call ratio with short puts (his 35K / 55K calls and 25K / 20K puts at BTC 39,576): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy 1 call 11.6% below BTC (in the money), sell 4 calls 39.0% above, sell 2 puts 36.8% below and 1 put 49.5% below; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry', 'P R Sundar', ('BTC_OPT',)),
    ('DXB-55', "BTC put ratio financed by far calls (his 90K / 80K puts and 125K call at BTC 90K): whenever flat, at 17:35 IST on the listed expiry nearest 60 days, buy the ATM put, sell 2 puts 11.1% below BTC, and sell calls 38.9% above BTC, as many as cover the put ratio's net cost at mid (at least one); out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry", 'P R Sundar', ('BTC_OPT',)),
    ('DXB-56', 'BTC 45-day monthly 16-delta short put: whenever flat, at 17:35 IST, sell the put nearest 16 delta of the monthly (last-Friday) expiry nearest 45 days; out when it costs 50% of the credit (target) or twice the credit (stop); else held to expiry', 'projectoption', ('BTC_OPT',)),
    ('DXB-57', 'BTC 45-day monthly 16/5-delta iron condor: whenever flat, at 17:35 IST, on the monthly (last-Friday) expiry nearest 45 days sell the call and put nearest 16 delta and buy the call and put nearest 5 delta beyond them; out when the condor costs 50% of the credit (target) or twice the credit (stop); else held to expiry', 'projectoption', ('BTC_OPT',)),
    ('DXB-58', "BTC 30-day jade lizard: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the put nearest 15 delta and the call nearest 25 delta, and buy the call above it that keeps the total credit above the call spread's width with the call spread's credit nearest 30% of the total; out when the three cost 50% of the credit (target) or twice the credit (stop); else held to expiry", 'Options With Davis', ('BTC_OPT',)),
    ('DXB-59', 'BTC 45-day 16-delta iron condor with even wings: whenever flat, at 17:35 IST, on the expiry nearest 45 days (more than 22 days away) sell the call and put nearest 16 delta and buy the call and put the same width beyond them, the width nearest 3.53% of BTC; out at 50% of the credit kept or 21 days before the expiry, whichever comes first, or when the condor costs twice the credit', 'Options With Davis', ('BTC_OPT',)),
    ('DXB-60', 'BTC 30-day 16-delta short strangle: whenever flat, at 17:35 IST, on the expiry nearest 30 days (more than 22 days away) sell the call and put nearest 16 delta; out at 50% of the credit kept, when the loss reaches the margin the position blocked at entry, or 21 days before the expiry at the latest', 'Options With Davis', ('BTC_OPT',)),
    ('DXB-61', 'BTC 45-day put credit spread financing a put debit spread: whenever flat, at 17:35 IST, on the expiry nearest 45 days sell the put nearest 20 delta and buy the put 1.78% of BTC below it; buy a put and sell the one 0.71% of BTC below it, the bought put starting at the money and moved one strike further out at a time until the four legs are a credit; no stop, no target: held to expiry', 'Options With Davis', ('BTC_OPT',)),
    ('DXB-62', 'BTC 30-day monthly 15-delta iron condor with halfway alerts: whenever flat, at 17:35 IST, on the monthly (last-Friday) expiry nearest 30 days (more than 11 days away) sell the call and put nearest 15 delta and buy the call and put the same width beyond them, the width nearest 1.97% of BTC; out when BTC reaches halfway from its entry price to either sold strike, at 50% of the credit kept, or 10 days before the expiry', 'Options Trading IQ', ('BTC_OPT',)),
    ('DXB-63', 'BTC 30-day 20-delta short put (cash-secured put): whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the put nearest 20 delta; out when it costs 50% of the credit (target) or twice the credit (stop); else held to expiry', 'Options Trading IQ', ('BTC_OPT',)),
    ('DXB-65', 'BTC 17-day 25-delta put credit spread: whenever flat, at 17:35 IST, on the expiry nearest 17 days sell the put nearest 25 delta and buy the put 1.05% of BTC below it; out when the spread costs twice the credit (stop) or 50% of it (target); else held to expiry', 'Sasha the Options Coach', ('BTC_OPT',)),
    ('DXB-66', 'BTC weekly 20-delta iron condor: every Friday at 17:35 IST on the expiry nearest 7 days sell the call and put nearest 20 delta and buy the strikes 5% of BTC beyond each; out when the loss reaches 250/285 of the credit (stop) or the condor costs 50% of it (target); else held to expiry', 'Sasha the Options Coach', ('BTC_OPT',)),
    ('DXB-67', "BTC 1-DTE ATM call butterfly: every day at 17:35 IST on the next day's expiry sell 2 ATM calls and buy the calls nearest 5% of BTC below and above; out when it is worth twice the debit; no stop; else held to the 17:30 IST settlement", 'Sasha the Options Coach', ('BTC_OPT',)),
    ('DXB-68', 'BTC 30-day 13-delta iron condor: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put nearest 13 delta and buy the strikes 6.67% of BTC beyond each; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry', 'Sky View Trading', ('BTC_OPT',)),
    ('DXB-69', 'BTC 30-day 16-delta short strangle: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put nearest 16 delta; out when the pair costs 50% of the credit (target) or twice it (stop); else held to expiry', 'Sky View Trading', ('BTC_OPT',)),
    ('DXB-70', "BTC 28-day iron condor from OIC's worked example: whenever flat, at 17:35 IST, on the expiry nearest 28 days sell the call and put 2.86% of BTC away and buy the ones 8.57% away; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry", 'The Options Industry Council (OIC)', ('BTC_OPT',)),
    ('DXB-71', 'BTC 30-day 2.1% iron condor: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put 2.08% of BTC away and buy the next listed strike beyond each; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry', 'InTheMoney', ('BTC_OPT',)),
    ('DXB-72', "BTC 0DTE breakeven iron condor: every day at 11:00 IST on today's expiry sell the call and put nearest 5 delta and buy the strikes 0.61% of BTC beyond each; a side is bought back when its spread costs 97.6% of the condor's credit, the other side kept; the whole condor out when it costs 1/6 of the credit; else held to the 17:30 IST settlement", 'Aeromir', ('BTC_OPT',)),
    ('DXB-73', "BTC 0DTE 25-delta short strangle: every day at 11:00 IST on today's expiry sell the call and put nearest 25 delta; out when the pair costs 50% of the credit (target) or twice it (stop); else held to the 17:30 IST settlement", 'Outlier Trading', ('BTC_OPT',)),
    ('DXB-74', "BTC Friday weekly worked-ratio short strangle: every Friday at 17:35 IST sell the put 9.28% below BTC and the call 24.74% above BTC on next Friday's expiry; out at 50% of credit (target) or twice credit (stop); else held to expiry", 'CoinSwitch', ('BTC_OPT',)),
    ('DXB-75', "BTC daily CPR + 1h Ichimoku 1d option sell: on a 15m close below prior UTC day's CPR with 1h Ichimoku bearish sell tomorrow's +0.73% call (or mirror: above CPR + bullish 1h Ichimoku -> -0.73% put); out at 50% of credit or 2x credit; else held to expiry", 'CoinSwitch', ('BTC_OPT',)),
    ('DXB-76', 'BTC Friday weekly 0.04-delta short strangle: every Friday at 17:35 IST on next Friday expiry sell OTM call and put nearest 0.04 delta; stop when combined loss reaches 2x credit (risk 4% to make 2%); else held to expiry', 'HavenArk Academy', ('BTC_OPT',)),
    ('DXB-77', "BTC daily worked-ratio long strangle: every day at 17:35 IST on tomorrow's expiry buy put -1.20% below BTC and call +2.41% above BTC; out at 2x debit (target) or 0.5x debit (stop); else held to expiry", 'Option Prophets', ('BTC_OPT',)),
    ('DXB-78', 'BTC Friday weekly 6% corridor long strangle: every Friday at 17:35 IST on next weekly expiry buy call +4.46% above and put -5.73% below BTC; out at 2x debit (target) or 0.5x debit (stop); else held to expiry', 'Option Prophets', ('BTC_OPT',)),
    ('DXB-79', "BTC Friday next-day iron condor: every Friday at 17:35 IST on tomorrow's expiry sell -1.80% put / +1.80% call and buy -3.81% put / +4.21% call; out at 50% of credit (target) or 2x credit (stop); else held to expiry", 'Option Prophets', ('BTC_OPT',)),
    ('DXB-91', 'BTC 28d covered call (put-call parity): whenever flat at 17:35 IST on expiry nearest 28 days sell put at +3.10% (1.031x BTC); out at 50% of credit or 2x credit; else held to expiry', 'Ganesh Sharma', ('BTC_OPT',)),
    ('DXB-92', "BTC 30d zero-cost collar (put-call parity bull put spread): whenever flat at 17:35 IST on expiry nearest 30 days sell put at +6.12% (83.2/78.4) and buy OTM put matching that call's mid premium; out at 50% of credit or 2x credit; else held to expiry", 'Ganesh Sharma', ('BTC_OPT',)),
    ('DXB-93', 'BTC monthly 1.92% short strangle: whenever flat at 17:35 IST on monthly expiry sell call +1.92% above and put -1.92% below BTC; out at 50% of credit or 2x credit; else held to expiry', 'Trading & Investing 1M+', ('BTC_OPT',)),
    ('DXG-06', 'XAUT scaled 3.37% OTM 5:2 long strangle: whenever flat at 21:35 IST on the later listed XAUT expiry buy 5 calls and 2 puts scaled from 3d gold (+3.37%/-3.37% by sqrt(T/3)); out at 2x debit or 0.5x debit; else held to expiry', 'Option Prophets', ('XAUT_OPT',)),
    ('DXG-07', 'XAUT scaled broken-wing iron condor: whenever flat at 21:35 IST on the later listed XAUT expiry sell put +0.50%*sqrt(T/25) / buy put -1.74%*sqrt(T/25) / sell call +4.48%*sqrt(T/25) / buy next higher call; out at 50% of credit or 2x credit; else held to expiry', 'OptionStrat', ('XAUT_OPT',)),
    ('DXG-08', 'XAUT scaled OTM bear call spread: whenever flat at 21:35 IST on the later listed XAUT expiry sell call >= 2.5%*sqrt(T/20) OTM and buy next listed higher call; out at 75% of credit (target) or 1d before expiry when >24h left; no stop', 'Option Alpha', ('XAUT_OPT',)),
    ('DXG-09', 'XAUT ATM/scaled bull call vertical: whenever flat at 21:35 IST on the later listed XAUT expiry buy ATM call and sell call scaled from 42 DTE +6.83% (25/366 * sqrt(T/42)); out at 2x debit (target) or 0.5x debit (stop); else held to expiry', 'Schwab Network', ('XAUT_OPT',)),
    ('DXG-10', 'XAUT near/later scaled put diagonal: whenever flat at 21:35 IST sell scaled -3.27%*sqrt(T/10) put on near XAUT expiry and buy scaled -1.79%*sqrt(T/31) put on later XAUT expiry; out at 50% of best possible result at near settlement (BS) or 1 R stop; else closed when near put settles', 'Prosper Trading Academy', ('XAUT_OPT',)),
    ('DXB-80', 'BTC Monday 8-day put butterfly: every Monday at 11:00 IST on the expiry nearest 8 days buy the out-of-the-money put nearest 0.17% under BTC, sell 2 puts at the strike below it nearest 0.67% under BTC and buy 1 put as far below those; out when it is worth twice the debit or when BTC falls to the lowest strike; no stop; else held to expiry; one at a time', 'OptionsPlay', ('BTC_OPT',)),
    ('DXB-81', "BTC weekly CPR + Supertrend credit spread: every Tuesday at 12:15 IST, on the last closed hourly candle, a close above the weekly CPR with the hourly Supertrend (10, 3) below the CPR and the close above the hourly SMA 21 sells the put at the strike nearest the Supertrend and buys the put 0.8% of BTC under it, the reverse sells the call there and buys the call 0.8% above it; on that Friday's expiry; out when the sold option's price is 70% above its sale, on the day before the expiry once it has lost 80%, or on the expiry day once it is under 10% of its sale; else held to expiry", 'Trading & Investing 1M+', ('BTC_OPT',)),
    ('DXB-82', "BTC 15-day deep in-the-money call: whenever flat, at 17:35 IST, when BTC's 14-day average true range is at least 1.5% of its price, buy the call on the expiry nearest 15 days that is at least 5% in the money with a time value under 2% of BTC and a delta from 0.5 to 0.9, the one nearest 0.5 delta; out when it has gained the expected move to its expiry (BTC x the ATM implied volatility x the square root of the years left) times its delta, or lost half that gain; else held to expiry", 'Barchart', ('BTC_OPT',)),
    ('DXB-83', "BTC weekly call butterfly at the expected move: every Friday at 17:35 IST on the expiry nearest 7 days sell 2 calls at the strike above BTC nearest BTC plus that expiry's ATM straddle price, buy 1 call at the strike nearest 1.76% of BTC below it and 1 as far above it; out when it is worth twice the debit (target) or half of it (stop); else held to expiry", 'Prosper Trading Academy', ('BTC_OPT',)),
    ('DXB-84', "BTC 0DTE ATM straddle at 11:45 IST: sell today's ATM call and put; out when the pair costs 20% of the credit (target), at twice the credit (stop) until it has fallen to 50% of the credit and at 70% of the credit after that; whatever is open bought back at 16:30 IST", 'Quantsapp', ('BTC_OPT',)),
    ('DXB-85', "BTC next-day ATM straddle wider than the daily range: every day at 17:35 IST sell the next day's ATM call and put when its break-evens (the strike plus and minus the two prices) are further apart than BTC's 14-day average true range; out when the pair costs 50% of the credit (target) or twice it (stop); else held to expiry", 'Quantsapp', ('BTC_OPT',)),
    ('DXB-86', "BTC next-day ATR strangle: every day at 17:35 IST on the next day's expiry sell the call at the strike above BTC nearest BTC plus its 14-day average true range and the put below BTC nearest BTC minus it; both bought back when BTC reaches either strike; else held to expiry", 'Quantsapp', ('BTC_OPT',)),
    ('DXB-87', "BTC 30-day ATM call calendar: whenever flat, at 17:35 IST, sell the call at the strike nearest BTC on the expiry nearest 30 days and buy the same strike's call on the later expiry nearest 51 days; out at 50% of its best possible result when the sold call settles, or when its loss reaches the debit; else when the sold call settles, the bought one sold then", 'Sheridan Risk Management', ('BTC_OPT',)),
    ('DXB-88', 'BTC PL5 put structure on the farthest expiry: whenever flat, at 17:35 IST, on the farthest listed expiry within 65 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry; no stop; else held to expiry', 'Karl Domm - REAL P&L Trading', ('BTC_OPT',)),
    ('DXB-89', 'BTC PL5 put structure, 30 days: whenever flat, at 17:35 IST, on the listed expiry nearest 30 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry; no stop; else held to expiry', 'Karl Domm - REAL P&L Trading', ('BTC_OPT',)),
    ('DXB-90', 'BTC PL5 put structure, 30 days, 1R stop: whenever flat, at 17:35 IST, on the listed expiry nearest 30 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry, or when its loss reaches the most it can lose at expiry; else held to expiry', 'Karl Domm - REAL P&L Trading', ('BTC_OPT',)),
)
DXO_STRATEGIES = DXO_STRATEGIES + DXO_LIST4
DXO_LIST.update({_r[0]: 4 for _r in DXO_LIST4})
for _sid, _name, _ch, _mkts in DXO_LIST4:
    ACCOUNTS.append(_a(_sid, DXO, _name, _ch, *[(_m, "V0") for _m in _mkts]))

# History-test top 10 (20 Dec 2026, the owner's ask: "add these strategies to the Premium Strategies module for the paper
# trading"): ten versions of three bitcoin books above - PR-13, PL-06 and NJ-27 - the best ten by money on BTC from
# 31 May 2017 to 31 Jan 2024 with 30+ trades (backend/research/delta_bt: hist17.py, then ext24.py to 20 Dec 2026; none
# passed its luck test). hist_versions.py runs them on each original's own paper trades: the version's entry filters and
# exit change, each trade priced as the backtest priced it - the real-money copy engine's rules (a 3% guard stop when
# there is none, stops pulled in to 7%, its delays), Delta's fees and funding. Each account is sized as the backtest was
# (ACCOUNT_MONEY): its money split into as many equal slices as the most trades the version held at once in that test,
# one slice a trade, at 1x, every result reinvested, in exact fractions of a bitcoin (no contract rounding).
HV = "hist_top10"
ACCOUNT_MONEY: dict = {}
HV_STRATEGIES = (     # (id, original, version, settings, most open at once, rank, name)
    ("PR-13-O39", "PR-13", "O39", "F08|high+F11|with", 6, 1,
     "PR-13 bitcoin ladder (10% take-profit), only when the 1-hour ATR 14 is above its 30-day median and the trade's side does not pay funding"),
    ("PL-06-O39", "PL-06", "O39", "F19|rev+F16|x1.5+F11|against", 1, 2,
     "PL-06 reversed: SHORT bitcoin after two lower daily closes (target at PL-06's 3-ATR stop, stop 1.5x as far above, out after 5 days), only when longs pay funding"),
    ("PL-06-O32", "PL-06", "O32", "F19|rev+F16|x1.5+F04|skip_mon", 1, 3,
     "PL-06 reversed: SHORT bitcoin after two lower daily closes (target at PL-06's 3-ATR stop, stop 1.5x as far above, out after 5 days), no Monday entries (UTC)"),
    ("PR-13-O08", "PR-13", "O08", "F08|high+N06|mom_with", 7, 4,
     "PR-13 bitcoin ladder (10% take-profit), only when the 1-hour ATR 14 is above its 30-day median and the last 24 hours' move agrees with the trade"),
    ("PL-06-O45", "PL-06", "O45", "F19|rev+F16|x0.75+F05|against", 1, 5,
     "PL-06 reversed: SHORT bitcoin after two lower daily closes (target at PL-06's 3-ATR stop, stop 0.75x as far above, out after 5 days), only below the 1-hour EMA 200"),
    ("PL-06-O28", "PL-06", "O28", "F19|rev+F16|x1.5+F14|after2", 1, 6,
     "PL-06 reversed: SHORT bitcoin after two lower daily closes (target at PL-06's 3-ATR stop, stop 1.5x as far above, out after 5 days), not after 2 losing PL-06 trades in a row"),
    ("NJ-27-O37", "NJ-27", "O37", "F16|x1.5+F17|3R+N14|far2", 2, 7,
     "NJ-27 4-hour 20-candle channel breakout (EMA 200, ATR stops), only more than 2 ATR from the 1-hour EMA 20; stop 1.5x as far, target 3R"),
    ("PR-13-O41", "PR-13", "O41", "F04|skip_tue+F08|high", 9, 8,
     "PR-13 bitcoin ladder (10% take-profit), no Tuesday entries (UTC), only when the 1-hour ATR 14 is above its 30-day median"),
    ("NJ-27-O20", "NJ-27", "O20", "F17|3R+N14|far2", 1, 9,
     "NJ-27 4-hour 20-candle channel breakout (EMA 200, ATR stops), only more than 2 ATR from the 1-hour EMA 20; target 3R"),
    ("NJ-27-O02", "NJ-27", "O02", "F16|x2+F17|3R+N14|far2", 2, 10,
     "NJ-27 4-hour 20-candle channel breakout (EMA 200, ATR stops), only more than 2 ATR from the 1-hour EMA 20; stop 2x as far, target 3R"),
)
for _sid, _orig, _vid, _set, _mo, _rank, _name in HV_STRATEGIES:
    ACCOUNTS.append(_a(_sid, HV, _name, f"History test top 10, #{_rank}: version {_vid} of {_orig}", ("BTCUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0 / _mo)

# BX-02 top 5 (21 Dec 2026, the owner: "add these five BX-02 versions to the Premium paper desk with Rs 10 lakh each,
# starting now"): five of 100 versions of BX-02 (backend/research/delta_bt/opt100.py: chosen on BTC 31 May 2017 -
# 31 Jan 2024, these five the best on Delta's BTCUSD 1 Feb 2024 - 20 Dec 2026; none passed its luck test). Entry
# filters on BX-02's own paper trades only, run and priced by hist_versions.py as the history test's top 10 are; each
# held one trade at a time in the test, so each trade carries the whole money, at 1x.
HV5 = "bx02_top5"
HV5_STRATEGIES = (    # (id, original, version, settings, most open at once, rank, name)
    ("BX-02-O064", "BX-02", "O064", "N02|ema200_4h+N03|sma50_d", 1, 1,
     "BX-02 Pivot Reversal (4, 2) on 1-hour bitcoin bars, only with the 4-hour EMA 200 trend and the daily SMA 50 trend"),
    ("BX-02-O051", "BX-02", "O051", "F04|skip_fri+N02|ema200_4h", 1, 2,
     "BX-02 Pivot Reversal (4, 2) on 1-hour bitcoin bars, no Friday entries (UTC), only with the 4-hour EMA 200 trend"),
    ("BX-02-O057", "BX-02", "O057", "F07|with+N03|sma50_d", 1, 3,
     "BX-02 Pivot Reversal (4, 2) on 1-hour bitcoin bars, only with the daily SMA 20 trend and the daily SMA 50 trend"),
    ("BX-02-O068", "BX-02", "O068", "F04|skip_fri+N03|sma50_d", 1, 4,
     "BX-02 Pivot Reversal (4, 2) on 1-hour bitcoin bars, no Friday entries (UTC), only with the daily SMA 50 trend"),
    ("BX-02-O023", "BX-02", "O023", "F08|low+N04|rsi_side", 1, 5,
     "BX-02 Pivot Reversal (4, 2) on 1-hour bitcoin bars, only when the 1-hour ATR 14 is below its 30-day median and the "
     "1-hour RSI 14 is on the trade's side of 50"),
)
for _sid, _orig, _vid, _set, _mo, _rank, _name in HV5_STRATEGIES:
    ACCOUNTS.append(_a(_sid, HV5, _name, f"BX-02 top 5 versions, #{_rank}: version {_vid} of {_orig}", ("BTCUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0 / _mo)

# TH-04 in low volatility (21 Dec 2026, the owner's ask: TH-04 "low volatility only" on the Premium paper desk with Rs 10
# lakh of paper money, starting now): one of 100 versions of TH-04 (backend/research/delta_bt/lb15.py, BTC from 31 May
# 2017 to 20 Dec 2026; none passed the luck test). It keeps TH-04's own paper trades only in low volatility. Its TH-04
# is the backtest's, not the desk's TH-04 book above: the brick is re-set to 1% of the price at every quarter
# (hist_versions.run_reset). Priced as the other versions; one trade at a time in the test, so each trade carries the
# whole money, at 1x.
TH4 = "th04_low"
TH4_STRATEGIES = (    # (id, original, version, settings, most open at once, rank, name)
    ("TH-04-O007", "TH-04", "O007", "F08|low", 1, 1,
     "TH-04 Renko + Ichimoku on bitcoin (brick 1% of the price, re-set each quarter), only when the 1-hour ATR 14 is below "
     "its 30-day median (low volatility)"),
)
for _sid, _orig, _vid, _set, _mo, _rank, _name in TH4_STRATEGIES:
    ACCOUNTS.append(_a(_sid, TH4, _name, f"TH-04 in low volatility: version {_vid} of {_orig}", ("BTCUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0 / _mo)
# SF0451 versions (22 Dec 2026, the owner: "yes, run R274, R428, and add the positive strategies from this table to the
# Premium paper desk"): thirteen versions of the Gold Desk's SF0451 (Strategy Factory "CCI Breakout, 45m") on Delta's
# XAUTUSD, every one positive on 1 Jun - 18 Dec 2026 on Delta's price, in the same months on spot gold, and on spot gold in
# 2009-2020 and 2021 - May 2026 (backend/research/delta_bt: gold20.py's N281, gold451.py's R-versions; none passed a luck
# test). cci_versions.py runs each one's own signals and prices every trade as the backtest did; one trade at a time in the
# test, so each trade carries the whole money, at 1x, weekends included.
CCI = "sf0451_versions"
CCI_STRATEGIES = (    # (id, version, (CCI length, level, volume x), stop x, target R, ATR x median, RSI band, extra rule, rank, name)
    ("CCI-R376", "R376", (14, 125, 0), 1.25, 2.0, 1.0, (35, 65), "first1", 1,
     "SF0451 CCI breakout on 45-minute gold: CCI (14) through \u00b1125, no volume rule, stop 1.25x, target 2R; only when the 1-hour ATR is "
     "over its 30-day median and the 1-hour RSI is between 35 and 65; first signal of the UTC day only"),
    ("CCI-N281", "N281", (20, 100, 1.2), 1.25, 0.0, 1.0, (30, 70), "", 2,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1100 on 1.2x volume, stop 1.25x; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 30 and 70"),
    ("CCI-R428", "R428", (20, 150, 1.5), 0.0, 1.5, 1.0, (0, 100), "first1", 3,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.5x volume, target 1.5R; only when the 1-hour ATR is over its "
     "30-day median; first signal of the UTC day only"),
    ("CCI-R274", "R274", (20, 150, 1.5), 0.0, 0.0, 1.0, (30, 70), "first1", 4,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.5x volume; only when the 1-hour ATR is over its 30-day median "
     "and the 1-hour RSI is between 30 and 70; first signal of the UTC day only"),
    ("CCI-R500", "R500", (14, 125, 0), 0.0, 0.0, 0.9, (35, 65), "rsi_side", 5,
     "SF0451 CCI breakout on 45-minute gold: CCI (14) through \u00b1125, no volume rule; only when the 1-hour ATR is over 0.9x its 30-day "
     "median and the 1-hour RSI is between 35 and 65, buys over 50 and sells under 50"),
    ("CCI-R293", "R293", (20, 150, 1.5), 0.0, 0.0, 1.0, (35, 65), "", 6,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.5x volume; only when the 1-hour ATR is over its 30-day median "
     "and the 1-hour RSI is between 35 and 65"),
    ("CCI-R329", "R329", (20, 150, 1.5), 0.0, 0.0, 0.0, (35, 65), "first1", 7,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.5x volume; only when the 1-hour RSI is between 35 and 65; "
     "first signal of the UTC day only"),
    ("CCI-R194", "R194", (20, 150, 0), 1.25, 0.0, 1.1, (30, 70), "skip_sun", 8,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150, no volume rule, stop 1.25x; only when the 1-hour ATR is over 1.1x "
     "its 30-day median and the 1-hour RSI is between 30 and 70; no Sunday entries (UTC)"),
    ("CCI-R203", "R203", (20, 150, 0), 2.0, 0.0, 1.1, (30, 70), "rsi_side", 9,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150, no volume rule, stop 2x; only when the 1-hour ATR is over 1.1x its "
     "30-day median and the 1-hour RSI is between 30 and 70, buys over 50 and sells under 50"),
    ("CCI-R486", "R486", (20, 100, 1.2), 3.0, 2.0, 1.0, (35, 65), "skip_thu", 10,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1100 on 1.2x volume, stop 3x, target 2R; only when the 1-hour ATR is over "
     "its 30-day median and the 1-hour RSI is between 35 and 65; no Thursday entries (UTC)"),
    ("CCI-R155", "R155", (20, 150, 0), 0.0, 0.0, 1.1, (30, 70), "first3", 11,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150, no volume rule; only when the 1-hour ATR is over 1.1x its 30-day "
     "median and the 1-hour RSI is between 30 and 70; first 3 signals of the UTC day only"),
    ("CCI-R189", "R189", (20, 150, 0), 0.0, 0.0, 0.0, (30, 70), "breakout", 12,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150, no volume rule; only when the 1-hour RSI is between 30 and 70, buys "
     "in the top third of the 24-hour range and sells in the bottom third"),
    ("CCI-R439", "R439", (20, 150, 1.5), 0.0, 0.0, 0.0, (30, 70), "first1", 13,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.5x volume; only when the 1-hour RSI is between 30 and 70; "
     "first signal of the UTC day only"),
)
# Eight more (24 Dec 2026, the owner: "R208, R263, R056, R286, R383, R356, R093, R307 add this to the Premium paper desk"):
# the rest of the same table's best twenty. Each made money on Delta's price on 1 Jun - 18 Dec 2026 but lost on spot gold in
# the same months, which is why they were not in the first list. Same engine, rules and money, with a start of their own
# (settings.CCI2_START_T).
CCI2_STRATEGIES = (   # as CCI_STRATEGIES; ranked on after them, in the table's order
    ("CCI-R208", "R208", (20, 125, 1.2), 0.0, 2.0, 1.0, (35, 65), "first1", 14,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, target 2R; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 35 and 65; first signal of the UTC day only"),
    ("CCI-R263", "R263", (20, 150, 1.2), 3.0, 0.0, 1.1, (25, 75), "skip_thu", 15,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1150 on 1.2x volume, stop 3x; only when the 1-hour ATR is over 1.1x its "
     "30-day median and the 1-hour RSI is between 25 and 75; no Thursday entries (UTC)"),
    ("CCI-R056", "R056", (20, 125, 1.2), 0.0, 2.0, 1.0, (35, 65), "first3", 16,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, target 2R; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 35 and 65; first 3 signals of the UTC day only"),
    ("CCI-R286", "R286", (20, 125, 1.2), 0.0, 2.0, 1.0, (35, 65), "skip_mon", 17,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, target 2R; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 35 and 65; no Monday entries (UTC)"),
    ("CCI-R383", "R383", (20, 125, 1.2), 1.75, 2.0, 1.0, (25, 75), "first1", 18,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, stop 1.75x, target 2R; only when the 1-hour ATR is "
     "over its 30-day median and the 1-hour RSI is between 25 and 75; first signal of the UTC day only"),
    ("CCI-R356", "R356", (20, 125, 1.2), 0.0, 2.0, 1.0, (30, 70), "first1", 19,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, target 2R; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 30 and 70; first signal of the UTC day only"),
    ("CCI-R093", "R093", (20, 125, 1.2), 0.0, 2.0, 1.0, (30, 70), "first3", 20,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1125 on 1.2x volume, target 2R; only when the 1-hour ATR is over its "
     "30-day median and the 1-hour RSI is between 30 and 70; first 3 signals of the UTC day only"),
    ("CCI-R307", "R307", (20, 100, 1.5), 2.5, 2.0, 0.9, (35, 65), "first1", 21,
     "SF0451 CCI breakout on 45-minute gold: CCI (20) through \u00b1100 on 1.5x volume, stop 2.5x, target 2R; only when the 1-hour ATR is "
     "over 0.9x its 30-day median and the 1-hour RSI is between 35 and 65; first signal of the UTC day only"),
)
CCI2_IDS = frozenset(_r[0] for _r in CCI2_STRATEGIES)
CCI_STRATEGIES += CCI2_STRATEGIES
for _r in CCI_STRATEGIES:
    ACCOUNTS.append(_a(_r[0], CCI, _r[9], f"SF0451 versions, #{_r[8]}: {_r[1]}", ("XAUTUSD", _r[1])))
    ACCOUNT_MONEY[_r[0]] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)
# PR-12 with the daily trend (24 Dec 2026, the owner's "do it" to it on both real-money gold desks): version O002 of PR-12's
# hundred (backend/research/delta_bt/gold56.py; chosen on 2009-2020, up in every window after it, not past the luck test).
# pr12_trend.py keeps PR-12's own paper trades on the daily trend's side, unchanged. Its money is the backtest's: a sixth of
# the account in each trade at 1x. Margin 0.05 and not 1.0, so a seventh trade at once is still a sized one (`qty`): the
# backtest counted it, and the real-money desks copy only sized trades.
PR12T = "pr12_trend"
PR12T_STRATEGIES = (  # (id, original, version, settings, slices of the money, name)
    ("PR-12-O002", "PR-12", "O002", "N03|sma50_d", 6,
     "PR-12 gold 4-hour Supertrend ladder with counter-scalps, only with the daily trend: buys while gold's last daily close is above "
     "its 50-day average, sells while it is below"),
)
for _sid, _orig, _vid, _set, _mo, _name in PR12T_STRATEGIES:
    ACCOUNTS.append(_a(_sid, PR12T, _name, f"Version {_vid} of {_orig}: the daily trend filter", ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=0.05, step=1e-6, notional_pct=1.0 / _mo)
# The gold leaderboard's originals, versions and groups (24 Dec 2026, the owner, on the tables of the gold studies: "add these
# strategies for paper trading in the Premium Strategies module"): what of those tables had no book here yet. gold_versions.py
# runs them: the originals' own paper trades, each one's filters and exit change, priced as the backtest priced them. None
# passed a luck test. The money is the backtest's: the whole account in a trade at 1x (DT-01-O001 and RU-02-O005: half, a group:
# an equal share a member). Margin 0.2, so a trade that opens while the last one still closes keeps its full size (`qty`).
G56 = "gold56_versions"
G56_STRATEGIES = (    # (id, members, version, settings of delta_bt/versions3, slices of the money, kind, name)
    ("GLD-SF0466", ("SF0466",), "original", "", 1, "original", "SF0466 Breakout + Volume, 30-minute gold with the 4-hour trend"),
    ("GLD-SF0426", ("SF0426",), "original", "", 1, "original", "SF0426 Parabolic SAR Flip, 30-minute gold"),
    ("GLD-SF0355", ("SF0355",), "original", "", 1, "original", "SF0355 EMA Crossover, 45-minute gold"),
    ("GLD-SF0419", ("SF0419",), "original", "", 1, "original", "SF0419 Supertrend Flip, 45-minute gold"),
    ("GLD-SF0451", ("SF0451",), "original", "", 1, "original", "SF0451 CCI Breakout, 45-minute gold"),
    ("GLD-SF0228", ("SF0228",), "original", "", 1, "original", "SF0228 Keltner Breakout, 30-minute gold"),
    ("GLD-SF0156", ("SF0156",), "original", "", 1, "original", "SF0156 Inside Bar Breakout, 30-minute gold"),
    ("GLD-SF0497", ("SF0497",), "original", "", 1, "original", "SF0497 S/R Flip Retest, 30-minute gold"),
    ("GLD-SF0466-N424", ("SF0466",), "N424", "F16|x2+F18|24h+F07|with+F08|high", 1, "six", "SF0466 Breakout + Volume: stop 2x as far, "
     "closed within 24 hours, only with the daily trend (20-day average) and when gold moves more than usual"),
    ("GLD-SF0419-N201", ("SF0419",), "N201", "F04|skip_tue+F13|first1", 1, "six", "SF0419 Supertrend Flip: first trade of the day only, "
     "no Tuesday entries (UTC)"),
    ("GLD-SF0426-N473", ("SF0426",), "N473", "F08|high+N05|rsi_mid", 1, "six", "SF0426 Parabolic SAR Flip: only when gold moves more than "
     "usual and the 1-hour RSI is between 30 and 70"),
    ("GLD-SF0355-N212", ("SF0355",), "N212", "N15|48h+F04|skip_sun+F08|high", 1, "six", "SF0355 EMA Crossover: closed within 48 hours, "
     "no Sunday entries (UTC), only when gold moves more than usual"),
    ("GLD-SF0451-O006", ("SF0451",), "O006", "F02|s13_21+N04|rsi_side", 1, "long", "SF0451 CCI Breakout: only 6:30 PM - 2:30 AM IST, buys "
     "if the 1-hour RSI is over 50, sells if under"),
    ("GLD-SF0205-O006", ("SF0205",), "O006", "F19|rev+F17|1R+F02|s16_24", 1, "long", "SF0205 Heikin Ashi Flip: the opposite trade, target "
     "1R, only 9:30 PM - 5:30 AM IST"),
    ("GLD-SF0355-O021", ("SF0355",), "O021", "N15|48h+F04|skip_tue", 1, "long", "SF0355 EMA Crossover: closed within 48 hours, no Tuesday "
     "entries (UTC)"),
    ("GLD-SF0419-O019", ("SF0419",), "O019", "F13|first1+N06|mom_with", 1, "long", "SF0419 Supertrend Flip: first trade of the day, with "
     "the last 24 hours' direction"),
    ("GLD-DT-01-O001", ("DT-01",), "O001", "F17|none+N07|mom_against", 2, "long", "DT-01 MACD cross, 1 hour: no target, against the last "
     "24 hours' direction; half the money in each trade"),
    ("GLD-SF0426-O001", ("SF0426",), "O001", "F04|skip_thu+N13|range_mid", 1, "long", "SF0426 Parabolic SAR Flip: no Thursday entries "
     "(UTC), only in the middle third of the 24-hour range"),
    ("GLD-YI-22-O007", ("YI-22",), "O007", "F04|skip_wed+F09|near", 1, "long", "YI-22 EMA 5/8/13 cross: no Wednesday entries (UTC), only "
     "near the 1-hour EMA 20"),
    ("GLD-PL-06-O011", ("PL-06",), "O011", "F19|rev+F04|skip_mon", 1, "long", "PL-06 Two-day dip: the opposite trade, no Monday entries "
     "(UTC)"),
    ("GLD-YI-08-O014", ("YI-08",), "O014", "F16|x1.5+F17|none+F01|short", 1, "long", "YI-08 London breakout: stop 1.5x as far, no target, "
     "sells only"),
    ("GLD-XI-10-O001", ("XI-10",), "O001", "F02|s00_08+F08|high", 1, "long", "XI-10 Previous-day sweep: only 5:30 AM - 1:30 PM IST, when "
     "gold moves more than usual"),
    ("GLD-SF0156-O001", ("SF0156",), "O001", "F19|rev+F17|2R+N07|mom_against", 1, "long", "SF0156 Inside Bar Breakout: the opposite "
     "trade, target 2R, only signals against the last 24 hours"),
    ("GLD-YI-20-O001", ("YI-20",), "O001", "F16|x0.75+F17|none+N06|mom_with", 1, "long", "YI-20 1-hour MACD cross: stop 0.75x as far, no "
     "target, with the last 24 hours' direction"),
    ("GLD-SF0228-O003", ("SF0228",), "O003", "F19|rev+F17|2R+N07|mom_against", 1, "long", "SF0228 Keltner Breakout: the opposite trade, "
     "target 2R, only signals against the last 24 hours"),
    ("GLD-SF0324-O006", ("SF0324",), "O006", "F02|s16_24+F13|first3", 1, "long", "SF0324 Opening Range Breakout: only 9:30 PM - 5:30 AM "
     "IST, first 3 trades of the day"),
    ("GLD-TPR-01-O014", ("TPR-01",), "O014", "F02|s00_08+F07|with", 1, "long", "TPR-01 Ichimoku: only 5:30 AM - 1:30 PM IST, with the "
     "daily trend (20-day average)"),
    ("GLD-SF0497-O006", ("SF0497",), "O006", "F02|s00_08+F07|with", 1, "long", "SF0497 S/R Flip Retest: only 5:30 AM - 1:30 PM IST, with "
     "the daily trend (20-day average)"),
    ("GLD-SF0466-O003", ("SF0466",), "O003", "F01|short+F04|skip_thu", 1, "long", "SF0466 Breakout + Volume: sells only, no Thursday "
     "entries (UTC)"),
    ("GLD-RU-02-O005", ("RU-02",), "O005", "F19|rev+F17|2R+N14|far2", 2, "long", "RU-02 Stochastic + MACD: the opposite trade, target 2R, "
     "only far from the 1-hour EMA 20; half the money in each trade"),
    ("GLD-BB-08-O010", ("BB-08",), "O010", "F02|s13_21+F12|min3", 1, "long", "BB-08 Previous-day trap: only 6:30 PM - 2:30 AM IST, stop "
     "at least 0.16% away"),
) + tuple((f"GLD-MIX-{_i:02d}", _m, "group", "", len(_m), "group", "Group, money split equally: " + " + ".join(_m)) for _i, _m in enumerate((
    ("SF0355", "TS-04", "TU-02"), ("YI-08", "TS-04", "TU-02"), ("SF0355", "YI-08", "SF0451", "DT-01"),
    ("SF0355", "YI-08", "SF0466", "XI-10"), ("SF0355", "YI-08", "SF0466", "TU-02"), ("SF0355", "YI-08", "TS-04", "TU-02"),
    ("SF0355", "TS-04", "TPR-01", "TU-02"), ("SF0355", "YI-08", "DT-01", "TU-02"), ("SF0451", "TS-04", "TPR-01", "TU-02"),
    ("SF0355", "TS-04", "TU-02", "SB-06"), ("SF0355", "RU-04", "YI-08", "TS-04", "DT-01"),
    ("SF0355", "SF0451", "TS-04", "DT-01", "TU-02")), 1))
# Four more originals, on 4-hour bars (25 Dec 2026, the owner, on the table of the strategies that trade on both real-money gold desks: "add
# these strategies for paper trading"): the four of it without a paper book. Same engine and money, a start of their own (settings.G56B_START_T).
G56B_STRATEGIES = (
    ("GLD-SF0484", ("SF0484",), "original", "", 1, "original", "SF0484 Squeeze + Momentum + Volume, 4-hour gold"),
    ("GLD-SF0469", ("SF0469",), "original", "", 1, "original", "SF0469 Breakout + Volume, 4-hour gold with the daily trend"),
    ("GLD-SF0023", ("SF0023",), "original", "", 1, "original", "SF0023 Triple Top / Bottom, 4-hour gold"),
    ("GLD-SF0310", ("SF0310",), "original", "", 1, "original", "SF0310 Change of Character, 4-hour gold"),
)
G56B_IDS = frozenset(_r[0] for _r in G56B_STRATEGIES)
G56_STRATEGIES += G56B_STRATEGIES
# The originals of these studies that still had no account (1 Jan 2027; the owner, 30 Dec 2026: strategies that "are not added, add those also"
# for paper trading): only their changed version O006 traded here. Same engine and money, a start of their own (settings.G56C_START_T).
# Both lost money in their backtest, before June 2026 and after: forward paper books only, never to be re-tuned.
G56C_STRATEGIES = (
    ("GLD-SF0205", ("SF0205",), "original", "", 1, "original", "SF0205 Heikin Ashi Flip, 45-minute gold"),
    ("GLD-SF0324", ("SF0324",), "original", "", 1, "original", "SF0324 Opening Range Breakout, 45-minute gold"),
)
G56C_IDS = frozenset(_r[0] for _r in G56C_STRATEGIES)
G56_STRATEGIES += G56C_STRATEGIES
for _sid, _mem, _vid, _set, _mo, _kind, _name in G56_STRATEGIES:
    ACCOUNTS.append(_a(_sid, G56, _name, {"original": "Gold studies: original strategy", "group": "Gold studies: group"}.get(
        _kind, f"Gold studies: version {_vid}"), ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=0.2, step=1e-6, notional_pct=1.0 / _mo)
G56_ALL_WEEK = frozenset(r[0] for r in G56_STRATEGIES if any(m.startswith("SF") for m in r[1]))     # the Factory's trade weekends too
# The 20 best gold strategies with their own numbers changed (24 Dec 2026, the owner, on the study's 20 tables: "add these strategies
# for paper trading"): each table's best twenty of 500 versions, 400 accounts. The 20 originals have their books already.
# gold_tuned.py runs them; gold_tuned_rows.py holds the rows, written from the study's results. None passed a luck test. The money
# is the backtest's: the account split into as many equal slices as it used, at 1x; margin 0.2 as the books above.
TUNED = "gold_tuned_versions"
for _r in _TUNED_ROWS:
    _sid, _vid = _r[1].split("~")[0], _r[0].rsplit("-", 1)[1]
    ACCOUNTS.append(_a(_r[0], TUNED, f"{_sid} {_TUNED_NAMES[_sid]}: {_r[10]}", f"Gold, best 20 of 500 versions: {_vid} of {_sid}", ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_r[0]] = Money("global", "USD", margin=0.2, step=1e-6, notional_pct=1.0 / _r[9])
G56_ALL_WEEK |= frozenset(_r[0] for _r in _TUNED_ROWS if _r[1].startswith("SF"))                    # these trade weekends too
# The 50 best of them over 1 Jun - 18 Dec 2026 a second time, at 10x (24 Dec 2026, the owner, on the table of those 50 at 10x: "add these
# strategies also to the paper trading"): the same trades, every position and its costs ten times as large, 5% of its value blocked as
# margin as the gold market's own books. Losses grow ten times too: before June 2026 each of the 50 fell by half or more at some point.
TUNED10 = "gold_tuned_10x"
for _r in sorted((_r for _r in _TUNED_ROWS if _r[0] in _TUNED_TEN), key=lambda _r: _TUNED_TEN.index(_r[0])):
    _sid, _vid, _id = _r[1].split("~")[0], _r[0].rsplit("-", 1)[1], f"{_r[0]}-10X"
    ACCOUNTS.append(_a(_id, TUNED10, f"{_sid} {_TUNED_NAMES[_sid]} at 10x: {_r[10]}", f"Gold, top 50 versions at 10x: {_vid} of {_sid}", ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_id] = Money("global", "USD", margin=0.05, step=1e-6, notional_pct=10.0 / _r[9])
G56_ALL_WEEK |= frozenset(f"{_i}-10X" for _i in _TUNED_TEN if _i.startswith("GLD-SF"))
# The twenty gold strategies that made the most at 10x from 25 Nov to 25 Dec 2026 (25 Dec 2026, the owner, on that table: "add these strategies
# to paper trading"), in its order. gold_top20.py runs them: ten of the Gold Desk's Factory tab, nine of this desk's own books and CCI-R428, each
# trade copied to Delta's XAUTUSD as the table did. The money is the table's: Rs 10 lakh and Rs 1 crore of gold in every trade, nothing
# reinvested, gone when a trade is liquidated; 5% of the value counts as margin. One month's best of hundreds, none proven.
GOLD20 = "gold_month_top20_10x"
GOLD20_STRATEGIES = (     # (id, strategy, name)
    ("GLD-SF0426-10X", "SF0426", "SF0426 Parabolic SAR Flip, 30-minute gold"),
    ("GLD-SF0385-10X", "SF0385", "SF0385 RSI Divergence, 15-minute gold"),
    ("GLD-XI-10-10X", "XI-10", "XI-10 Smart-money liquidity sweep, 1-hour gold"),
    ("GLD-XP-01-10X", "XP-01", "XP-01 Structure scalp, 5-minute gold"),
    ("GLD-RU-07-10X", "RU-07", "RU-07 RSI under 30, then a close above the Bollinger middle, gold"),
    ("GLD-RU-02-10X", "RU-02", "RU-02 Stochastic and MACD, 30-minute gold"),
    ("GLD-SF0352-10X", "SF0352", "SF0352 EMA Crossover, 5-minute gold"),
    ("GLD-CP-27-10X", "CP-27", "CP-27 Unicorn model, gold"),
    ("GLD-CCI-R428-10X", "CCI-R428", "CCI-R428 CCI breakout, 45-minute gold"),
    ("GLD-SF0355-10X", "SF0355", "SF0355 EMA Crossover, 45-minute gold"),
    ("GLD-CP-22-10X", "CP-22", "CP-22 CISD after a liquidity sweep, gold"),
    ("GLD-SF0265-10X", "SF0265", "SF0265 TTM Squeeze, 5-minute gold"),
    ("GLD-SF0117-10X", "SF0117", "SF0117 Hammer / Shooting Star, 45-minute gold"),
    ("GLD-SF0206-10X", "SF0206", "SF0206 Heikin Ashi Flip, 1-hour gold"),
    ("GLD-SF0408-10X", "SF0408", "SF0408 ADX / DI Cross, 5-minute gold"),
    ("GLD-YS-15-10X", "YS-15", "YS-15 EMA 200 and RSI 50, 5-minute gold"),
    ("GLD-SF0384-10X", "SF0384", "SF0384 RSI Divergence, 5-minute gold"),
    ("GLD-XI-03-10X", "XI-03", "XI-03 EMA 10/20 cross and CCI, 15-minute gold"),
    ("GLD-SF0309-10X", "SF0309", "SF0309 Change of Character, 1-hour gold"),
    ("GLD-CP-08-10X", "CP-08", "CP-08 Flag and pole, gold"),
)
for _n, (_id, _sid, _name) in enumerate(GOLD20_STRATEGIES, 1):
    ACCOUNTS.append(_a(_id, GOLD20, f"{_name}, at 10x", f"Gold, top 20 of the last month at 10x: #{_n}", ("XAUTUSD", "V0")))
    ACCOUNT_MONEY[_id] = Money("global", "USD", margin=0.05, step=1e-6, value_inr=1e7)
G56_ALL_WEEK |= frozenset(_r[0] for _r in GOLD20_STRATEGIES if _r[1].startswith(("SF", "CCI")))      # these trade weekends too
# Ten gold futures strategies from YouTube at 10x (25 Dec 2026, the owner, on the tables of their 500 versions each: "add these strategies
# for the paper trading"): the 50 best of the last six months, the ten best of the last month and the best version of each of the ten, 68
# accounts. gold_futures.py runs them on XAUTUSD, gold_futures_rows.py holds the rows. The money is the tables': ten times the account
# behind every trade, all of it as margin, gone when the trade is liquidated. Picked on the months the tables show; none passed a luck test.
GOLDFUT = "gold_futures_10x"
for _i, _x, _place, _words in _GF_ROWS:
    _sid, _vid = _GF_NAMES[int(_i[2:4])], _i.split("-")[1]
    ACCOUNTS.append(_a(_i, GOLDFUT, f"{_sid} {'original' if _vid == 'V000' else _vid} at 10x: {_words}", f"YouTube gold futures at 10x: {_place}", ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_i] = Money("global", "USD", margin=0.1, step=1e-6, notional_pct=10.0)
# Gold Winners (25 Dec 2026, the owner, on three more tables of that study: "create sub tab mention it as the Gold Winners, add these
# strategies for the paper trading"): the versions that won every backtest trade of the last six months, three months or month, ten each.
# 22 new accounts, run and paid for as the 68 above; the other 8 of the 30 are among those 68, and the page's tab shows all 30. Not
# proven: from 2021 to June 2026 the 30 won 54% of their trades, and at 10x 23 of them lost money.
GOLDWIN = "gold_winners_10x"
for _i, _x, _place, _words in _GF_WINNERS:
    _sid, _vid = _GF_NAMES[int(_i[2:4])], _i.split("-")[1]
    ACCOUNTS.append(_a(_i, GOLDWIN, f"{_sid} {_vid} at 10x: {_words}", f"YouTube gold futures at 10x: {_place}", ("XAUTUSD", _vid)))
    ACCOUNT_MONEY[_i] = Money("global", "USD", margin=0.1, step=1e-6, notional_pct=10.0)
# TH-04 in low volatility, the top 20 (22 Dec 2026, the owner: "add these strategies to the Premium paper desk with Rs 10
# lakh of paper money, starting now"): the best twenty of 500 more versions of TH-04-O007 above (backend/research/
# delta_bt/th500.py: chosen on BTC 31 May 2017 - 21 Jun 2026, ranked by their money on Delta's BTCUSD 22 Jun - 21 Dec 2026;
# none passed the luck test). Each changes one to three rules of its TH-04 (th04_versions.py explains the settings and runs
# them). Priced and sized as the others: one trade at a time, the whole money in each, at 1x.
TH4V = "th04_top20"
TH4V_STRATEGIES = (   # (id, original, version, settings, most open at once, rank in the six months, what is changed)
    ("TH-04-V450", "TH-04", "V450", "B.10/30/60+K.25+F.rv24", 1, 1, "lines 10/30/60; 25% target; calm = small hourly moves over 24 hours"),
    ("TH-04-V240", "TH-04", "V240", "B.10/30/60+K.25+F10|breakout", 1, 2, "lines 10/30/60; 25% target; buy near the 24-hour high, short near the low"),
    ("TH-04-V400", "TH-04", "V400", "K.25+F.n7+N03|sma50_d", 1, 3, "25% target; calm from a 7-hour ATR; with the daily SMA 50 trend"),
    ("TH-04-V359", "TH-04", "V359", "B.10/30/60+K.25+F.d45", 1, 4, "lines 10/30/60; 25% target; calm = ATR below its 45-day middle"),
    ("TH-04-V006", "TH-04", "V006", "G.wait+H.kijun+F02|s08_16", 1, 5, "enter on the base line alone (no cloud); may enter later, once calm; only 1:30-9:30 pm IST"),
    ("TH-04-V020", "TH-04", "V020", "C.week+H.cloud+F05|with", 1, 6, "weekly re-set; enter on the cloud alone; with the 1-hour EMA 200 trend"),
    ("TH-04-V171", "TH-04", "V171", "C.week+K.25+F04|skip_sun", 1, 7, "weekly re-set; 25% target; no Sunday entries"),
    ("TH-04-V158", "TH-04", "V158", "B.now+C.week+F05|with", 1, 8, "weekly re-set; cloud not moved forward; with the 1-hour EMA 200 trend"),
    ("TH-04-V269", "TH-04", "V269", "C.week+F.q40+F04|skip_sun", 1, 9, "weekly re-set; calm = quietest 40% of hours; no Sunday entries"),
    ("TH-04-V253", "TH-04", "V253", "B.10/30/60+F.pct+F04|skip_sun", 1, 10, "lines 10/30/60; calm measured in % of price; no Sunday entries"),
    ("TH-04-V369", "TH-04", "V369", "C.week+F.4h+N03|sma50_d", 1, 11, "weekly re-set; calm on 4-hour candles; with the daily SMA 50 trend"),
    ("TH-04-V465", "TH-04", "V465", "H.ten+F.rv24+N03|sma50_d", 1, 12, "price beyond the fast line; calm = small hourly moves over 24 hours; with the daily SMA 50 trend"),
    ("TH-04-V002", "TH-04", "V002", "B.now+C.week+F.pct", 1, 13, "weekly re-set; cloud not moved forward; calm measured in % of price"),
    ("TH-04-V371", "TH-04", "V371", "H.chikou+K.25+N06|mom_with", 1, 14, "price beyond its level 26 bricks ago; 25% target; only with the last 24 hours' move"),
    ("TH-04-V312", "TH-04", "V312", "H.chikou+K.25+F.d45", 1, 15, "price beyond its level 26 bricks ago; 25% target; calm = ATR below its 45-day middle"),
    ("TH-04-V337", "TH-04", "V337", "B.now+C.week+F04|skip_fri", 1, 16, "weekly re-set; cloud not moved forward; no Friday entries"),
    ("TH-04-V263", "TH-04", "V263", "B.10/30/60+H.fresh+F.q40", 1, 17, "lines 10/30/60; first brick of a signal only; calm = quietest 40% of hours"),
    ("TH-04-V141", "TH-04", "V141", "B.10/30/60+H.fresh+F10|breakout", 1, 18, "lines 10/30/60; first brick of a signal only; buy near the 24-hour high, short near the low"),
    ("TH-04-V315", "TH-04", "V315", "H.ten+K.25+F.1h4h", 1, 19, "price beyond the fast line; 25% target; calm on both 1-hour and 4-hour candles"),
    ("TH-04-V243", "TH-04", "V243", "G.wait+K.25+N03|sma50_d", 1, 20, "may enter later, once calm; 25% target; with the daily SMA 50 trend"),
)
for _sid, _orig, _vid, _set, _mo, _rank, _name in TH4V_STRATEGIES:
    ACCOUNTS.append(_a(_sid, TH4V, f"TH-04 low volatility {_vid}: {_name}", f"TH-04 low volatility top 20, #{_rank}", ("BTCUSD", _vid)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0 / _mo)

# The ten J08 versions (22 Dec 2026, the owner: "add these 10 versions to paper trading"): the best five of 500 optimised
# versions of J08-04 and of J08-03 (Lemonn's volume burst, above), backend/research/j08_versions_2026_12. The 1,000 were
# chosen on 287 NSE stocks' 5-minute candles of 1 Jan 2020 - 18 Jun 2026 and ranked on 19 Jun - 18 Dec 2026, so only the
# days after that test them fairly: these accounts. With no edge the best of 500 would still have shown about 4% in those
# six months. Same pool, sizing, costs, slots and 15:10 exit as J08-03 and J08-04, which stay as they are.
J8V = "j08_versions"
YC_SOURCES = YC_SOURCES + (J8V,)
J8V_STRATEGIES = (    # (id, original, version, place by the six months, name)
    ("J08-04-V485", "J08-04", "V485", 1,
     "Volume burst, quick exit: the first candle's volume above 1.5x the biggest candle of 10 days, a candle at least 1.5% "
     "wide, in its own direction only, stop at its other end (at most 2% away), stop to cost at 1R, out at 2R"),
    ("J08-04-V242", "J08-04", "V242", 2,
     "Volume burst, quick exit: a gap of at least 2%, the first candle's volume above the biggest candle of 10 days, in its "
     "own direction only, stop 2% away, stop to cost at 1R, out at 2R"),
    ("J08-03-V070", "J08-03", "V070", 3,
     "Volume burst, held to 15:10: a gap of at least 2%, volume above 1.5x the biggest candle of 10 days, the 2 stocks "
     "furthest above their usual first candle, both sides, stop 0.67 of the candle away, then 0.5R behind the best price "
     "from 2R"),
    ("J08-04-V066", "J08-04", "V066", 4,
     "Volume burst, quick exit: a gap of at least 2%, the first candle's volume above 1.5x the biggest candle of 3 days, in "
     "its own direction only, stop at its other end (at most 2% away), stop to cost at 1R, out at 2R"),
    ("J08-03-V402", "J08-03", "V402", 5,
     "Volume burst, held to 15:10: a gap of at least 2%, volume above 1.5x the biggest candle of 10 days, in the candle's own "
     "direction only, no entry after 10:00, stop at the candle's middle, half out at 2R and the rest at cost"),
    ("J08-04-V442", "J08-04", "V442", 6,
     "Volume burst, quick exit: as V485 (volume above 1.5x the biggest candle of 10 days, a candle at least 1.5% wide, its own "
     "direction only, stop at most 2% away) with no entry after 09:45, stop to cost at 1R, out at 2R"),
    ("J08-03-V233", "J08-03", "V233", 7,
     "Volume burst, held to 15:10: up to 4 stocks a day with the largest gaps (at least 2%), volume above 1.5x the biggest "
     "candle of 10 days, in the candle's own direction only, stop 0.75 of the candle away, then 0.5R behind the best price "
     "from 2R"),
    ("J08-03-V259", "J08-03", "V259", 8,
     "Volume burst, held to 15:10: a gap of at least 2%, volume above 1.5x the biggest candle of 10 days, up to 4 stocks a "
     "day, in the candle's own direction only, stop 0.67 of the candle away, then 1R behind the best price from 1.5R"),
    ("J08-04-V003", "J08-04", "V003", 9,
     "Volume burst, quick exit: a gap of at least 2%, the first candle's volume above 1.5x the biggest candle of 5 days, both "
     "sides, no entry after 09:45, stop 2% away, stop to cost at 1R, out at 2R"),
    ("J08-03-V416", "J08-03", "V416", 10,
     "Volume burst, held to 15:10: a gap of at least 2%, volume above the biggest candle of 3 days, price above Rs 100, both "
     "sides, entries only from 09:30 to 10:00, stop at the candle's other end (at most 1.5% away), half out at 2R"),
)
for _sid, _orig, _vid, _rank, _name in J8V_STRATEGIES:
    ACCOUNTS.append(_a(_sid, J8V, _name, f"#{_rank}: version {_vid} of {_orig}", ("NSE5", _vid)))

# ND-186 and 27 of its 500 versions (24 Dec 2026, the owner: "add this to paper trading"): NIFTY weekly option buying from the
# option chain's own signals (nd186_versions.py; the study: D:/intraday_ai_data/nd186_500, real 1-minute option prices of
# 3 Aug 2020 - 17 Dec 2026). The original, the 20 best of 500 versions by 2024-2026, and the last month's best that are not
# among those 20. None passed a luck test and the choice itself used 2024-2026, so only the days from their start on test
# them. One lot (65) a trade, always; one trade at a time.
ND186 = "nd186_versions"
ND186_STRATEGIES = (   # (id, version, place among 500 by 2024-2026 (0 = the original, -n = last month's best only), name)
    ("ND-186", "V0", 0, "the original: at-the-money, forecast of the next 60 minutes, hold 2 hours, up to 2 trades a day, not on expiry day"),
    ("ND-186-V073", "V073", 1, "4 strikes in the money; out on an opposite signal; up to 3 trades a day; expiry day too"),
    ("ND-186-V116", "V116", 2, "120-minute forecast from the last year; 4 strikes in the money; after +25%, out if 15% is given back; expiry day too"),
    ("ND-186-V446", "V446", 3, "4 strikes in the money; target 100%; last entry 13:15"),
    ("ND-186-V416", "V416", 4, "forecast averaged with the simple option-chain score; top 25% of signals; hold 150 minutes; expiry day too"),
    ("ND-186-V311", "V311", 5, "4 more signals, 30-minute forecast; 4 strikes in the money; out on an opposite signal"),
    ("ND-186-V071", "V071", 6, "forecast to 15:10 from the last year; 2 strikes in the money; stop 50%; expiry day too"),
    ("ND-186-V185", "V185", 7, "average of 6 forecasts; 4 strikes in the money; after +25%, out if 20% is given back; stays while the forecast agrees"),
    ("ND-186-V021", "V021", 8, "3 strikes in the money; stays while the forecast agrees; last entry 13:15; expiry day too"),
    ("ND-186-V284", "V284", 9, "6 core option signals only; 3 strikes in the money; target 100%; expiry day too"),
    ("ND-186-V074", "V074", 10, "average of 6 core option forecasts; stays while the forecast agrees; expiry day too"),
    ("ND-186-V150", "V150", 11, "2 strikes in the money; target 40%; stays while the forecast agrees; last entry 12:30"),
    ("ND-186-V403", "V403", 12, "hold 60 minutes; target 60%; stays while the forecast agrees; expiry day too"),
    ("ND-186-V017", "V017", 13, "looser fit; 3 strikes in the money; out when the forecast stops agreeing"),
    ("ND-186-V103", "V103", 14, "average of 6 option-chain forecasts; top 10% of signals; 3 strikes in the money"),
    ("ND-186-V318", "V318", 15, "option-chain signals only, 30-minute forecast; 3 strikes in the money; after +25%, out if 20% is given back"),
    ("ND-186-V081", "V081", 16, "option-chain signals only; 4 strikes in the money; expiry day too"),
    ("ND-186-V473", "V473", 17, "target 60%; stays while the forecast agrees; last entry 13:15; waits 60 minutes after a trade"),
    ("ND-186-V477", "V477", 18, "average of 6 forecasts; stop 25%, target 60%; last entry 13:15"),
    ("ND-186-V083", "V083", 19, "3 strikes in the money; from 10:15; only if the option-chain score agrees; expiry day too"),
    ("ND-186-V300", "V300", 20, "forecast to 15:10 from the last 2 years; 3 strikes in the money; last entry 13:15"),
    ("ND-186-V105", "V105", -1, "60-minute forecast from the last year; stays while the forecast agrees; last entry 12:30; expiry day too"),
    ("ND-186-V479", "V479", -2, "top 40% of signals; 2 strikes in the money; out on an opposite signal; expiry day too"),
    ("ND-186-V123", "V123", -3, "tree forecast to 15:10; 4 strikes in the money; stop 15%; stays while the forecast agrees"),
    ("ND-186-V411", "V411", -4, "tree and linear forecasts averaged, over 5 minutes; target 60%; expiry day too"),
    ("ND-186-V355", "V355", -5, "tree forecast; hold 180 minutes; out when the forecast stops agreeing; 1 trade a day"),
    ("ND-186-V034", "V034", -6, "tree forecast; out when the forecast stops agreeing; 1 trade a day; expiry day too"),
    ("ND-186-V388", "V388", -7, "tree forecast; 3 strikes in the money; target 40%; expiry day too"),
)
for _sid, _vid, _rank, _name in ND186_STRATEGIES:
    ACCOUNTS.append(_a(_sid, ND186, f"ND-186 {'NIFTY option buying' if not _rank else _vid}: {_name}",
                       "ND-186 option-chain model" + (f", #{_rank} of 500" if _rank > 0 else ", last month's best" if _rank else ""),
                       ("NIFTY_OPT", _vid)))
    ACCOUNT_MONEY[_sid] = Money("index", risk_pct=0.0, margin=1.0, lot=65, max_open=1)     # exactly one lot, the premium paid in full

# The daily-win scalps (24 Dec 2026, the owner, on a table of eleven of them: "add these strategies to paper trading, but first get
# more like these"): 23 NIFTY weekly option-BUYING strategies whose aim is a day that ends in profit - a day stops at its first
# profit, at its rupee goal or after its loss limit (dw_scalps.py; the study: D:/intraday_ai_data/nifty_daily_win, real 1-minute
# option prices of 3 Aug 2020 - 23 Dec 2026). The three originals, their eight versions that won 90% of the days of the last six
# months, and the 12 of 43 new ones that passed those six months. None is proven: the same six months picked them, so only the
# days from their start on test them. Rs 1,00,000 each, the money of the study; the strategies choose their own lots.
DW = "dw_scalps"
DW_STRATEGIES = (      # (id, 0 original / 1 a 90%-of-days version / 2 new, name)
    ("DW-1", 0, "2 strikes in the money; forecast of the next 5-15 minutes; stop 30%; the day ends at its first profit; 1 lot, doubled after a loss (up to 3)"),
    ("DW-2", 0, "2 strikes in the money; forecast of the next 5-15 minutes; stop 30%; the day ends at its first profit; 1 lot, doubled after a loss until the day is in profit (up to 3)"),
    ("DW-5", 0, "2 strikes in the money; forecast of the next 5-15 minutes; stop 30%; the day ends at its first profit; 1 lot"),
    ("DW-5A", 1, "3 strikes in the money; forecasts of the next 5-60 minutes; stop 25%; day's goal Rs 1,000; 2 lots"),
    ("DW-1Q", 1, "2 strikes in the money; forecasts of the next 5-60 minutes; stop 40%; target 20%; day's goal Rs 200, then a rising stop keeps at least 30% of it; 1 lot, doubled after a loss (up to 5)"),
    ("DW-2C", 1, "2 strikes in the money; forecast of the next 5-15 minutes; no stop; target 20%; day's goal Rs 1,500; 1 lot, then as many as win the day back (up to 6)"),
    ("DW-1S", 1, "1 strike in the money; forecast of the next 5 minutes; stop 50%; day's goal Rs 600, then a rising stop keeps at least 45% of it; 2 lots, doubled after a loss (up to 16)"),
    ("DW-1P", 1, "2 strikes in the money; forecasts of the next 5-60 minutes; stop 20%; day's goal Rs 400, then a rising stop keeps at least 10% of it; 1 lot, doubled after a loss (up to 2)"),
    ("DW-1C", 1, "1 strike in the money; forecast of the next 5 minutes; stop 50%; target 30%; day's goal Rs 1,000; 2 lots, doubled after a loss (up to 12)"),
    ("DW-5Q", 1, "1 strike in the money; forecast of the next 5 minutes; stop 50%; day's goal Rs 600, then a rising stop keeps at least 45% of it; 2 lots"),
    ("DW-1R", 1, "at the money; forecast of the next 5-15 minutes; stop 50%; target 50%; day's goal Rs 200, then a rising stop keeps at least 10% of it; 1 lot, doubled after a loss (up to 6)"),
    ("DW-11", 2, "at the money; forecasts of the next 5-60 minutes; stop 50%; the day ends at its first profit; 2 lots, doubled after a loss until the day is in profit (up to 4)"),
    ("DW-12", 2, "at the money; forecast of the option's own profit, 5-60 minutes; no stop; day's goal Rs 2,500, then a rising stop keeps at least 45% of it; 2 lots, doubled after a loss until the day is in profit (up to 6)"),
    ("DW-13", 2, "at the money; forecast of the option's own profit, 5-60 minutes; stop 20%; day's goal Rs 1,500, then a rising stop keeps at least 10% of it; 2 lots, doubled after a loss (up to 4)"),
    ("DW-14", 2, "2 strikes in the money; forecast of the option's own profit, 5-60 minutes; stop 30%; target 50%; day's goal Rs 2,000, then a rising stop keeps at least 30% of it; 2 lots"),
    ("DW-15", 2, "2 strikes in the money; forecast of the next 15-30 minutes; stop 20%; target 20%; day's goal Rs 2,500, then a rising stop keeps at least 45% of it; 3 lots, then as many as win the day back (up to 5)"),
    ("DW-16", 2, "2 strikes in the money; forecasts of the next 5-60 minutes; stop 25%; target 30%; day's goal Rs 3,000, then a rising stop keeps at least 60% of it; 1 lot, then as many as win the day back (up to 6)"),
    ("DW-17", 2, "2 strikes in the money; forecast of the next 15-30 minutes; stop 40%; day's goal Rs 2,000, then a rising stop keeps at least 45% of it; 1 lot, doubled after a loss (up to 8)"),
    ("DW-18", 2, "2 strikes in the money; forecast of the next 15-30 minutes; stop 30%; target 30%; day's goal Rs 4,000, then a rising stop keeps at least 60% of it; 1 lot, doubled after a loss until the day is in profit (up to 4)"),
    ("DW-19", 2, "1 strike in the money; forecasts of the next 5-60 minutes; stop 50%; day's goal Rs 1,500, then a rising stop keeps at least 45% of it; 1 lot, doubled after a loss (up to 3)"),
    ("DW-20", 2, "2 strikes in the money; forecast of the option's own profit, 5-60 minutes; stop 30%; target 30%; day's goal Rs 1,000, then half sold and a rising stop keeps at least 60% of it; 2 lots, doubled after a loss (up to 12)"),
    ("DW-21", 2, "3 strikes in the money; forecast of the option's own profit, 5-60 minutes; stop 30%; target 20%; day's goal Rs 1,000, then half sold and a rising stop keeps at least 60% of it; 2 lots, doubled after a loss (up to 10)"),
    ("DW-22", 2, "at the money; forecast of the next 15-30 minutes; no stop; target 50%; day's goal Rs 1,000; 2 lots, doubled after a loss until the day is in profit (up to 10)"),
)
_DW_KIND = ("Daily win: original", "Daily win: 90% of days version", "Daily win: new")
ACCOUNT_CAPITAL: dict = {}               # an account that starts with other money than settings.CAPITAL (Rs 10 lakh)
for _sid, _kind, _name in DW_STRATEGIES:
    ACCOUNTS.append(_a(_sid, DW, f"{_sid} NIFTY option buying: {_name}", _DW_KIND[_kind], ("NIFTY_OPT", _sid.split("-", 1)[1])))
    ACCOUNT_MONEY[_sid] = Money("index", risk_pct=0.0, margin=1.0, lot=65, max_open=1)     # each trade states its own lots
    ACCOUNT_CAPITAL[_sid] = 100_000.0
# Six Bitcoin option-buying versions (24 Dec 2026, the owner, on their backtest table: "add these strategies to the paper trading
# in the Premium Strategies module"): one option bought on Delta, a call on an up signal, a put on a down signal
# (btc_opt_versions.py). They come from 451 strategies found on the web with 500 versions each, tested on Delta's 1-minute BTC
# option prices of 19 Dec 2024 - 21 Dec 2026: of the eight steadiest, the six that also made money in the last six months. None
# passed a luck test and those months picked them, so only the trades from their start on test them. Sized as the other option
# books: 1% of equity in premium a trade.
BOV = "btc_option_versions"
BOV_STRATEGIES = (     # (id, original, version, place by the last six months, name)
    ("S306-V058", "S306", "V058", 1,
     "Dual Thrust: a 15-minute close beyond the 02:30 IST open by 0.25 of the last 4 days' range; at the money, at least 12 hours to "
     "expiry; out on the opposite signal or after 24 hours"),
    ("S029-V185", "S029", "V185", 2,
     "Keltner breakout: a 15-minute close outside the band (EMA 9, ATR 19, x1), 12:30-21:30 IST; 1 strike out of the money; held "
     "8 hours"),
    ("S303-V493", "S303", "V493", 3,
     "CPR breakout: the first 30-minute close beyond yesterday's central pivot range on at least average volume; at the money; stop "
     "50%; held up to 8 hours"),
    ("S288-V478", "S288", "V478", 4,
     "Bollinger breakout: a 15-minute close outside the band (20, 2), 07:30-15:30 IST, on the side of the 20-day average; at the money; "
     "stop 50%, target 100%; held up to 8 hours"),
    ("S189-V285", "S189", "V285", 5,
     "Wide Keltner breakout: a 5-minute close outside the band (EMA 11, ATR 11, x3.2); 5 strikes out of the money; target 100%, out if "
     "bitcoin moves 0.8% against it or after 45 minutes"),
    ("S376-V448", "S376", "V448", 6,
     "Pivot break: the first 30-minute close beyond yesterday's pivot point; 2 strikes out of the money; stop 50%; held up to 8 hours"),
)
for _sid, _orig, _vid, _rank, _name in BOV_STRATEGIES:
    ACCOUNTS.append(_a(_sid, BOV, f"BTC option buying, {_name}", f"BTC option buying versions, #{_rank}: {_vid} of {_orig}",
                       ("BTC_OPT", _vid)))
# The same six at the size of the table the owner sent on 25 Dec 2026 (two years, month by month, % of Rs 50,000: "add these strategies
# for paper trading"): accounts of their own with Rs 50,000, in which every trade controls Rs 5,00,000 of bitcoin (10x), in whole
# contracts. The premium and its fee are paid in full, a trade the account cannot pay for is cut to the contracts it can, and nothing
# is reinvested. Each runs its rule by itself, flat at settings.BOV10_START_T.
for _sid, _orig, _vid, _rank, _name in BOV_STRATEGIES:
    ACCOUNTS.append(_a(f"{_sid}-10X", BOV, f"BTC option buying at 10x, {_name}",
                       f"BTC option buying versions at 10x, #{_rank}: {_vid} of {_orig}", ("BTC_OPT", _vid)))
    ACCOUNT_MONEY[f"{_sid}-10X"] = Money("options", "USD", margin=1.0, step=1.0, overnight=True, controls_inr=500_000.0)
    ACCOUNT_CAPITAL[f"{_sid}-10X"] = 50_000.0

# Twelve NIFTY weekly-option strategies as YouTube videos teach them (24 Dec 2026, the owner, on the table of their backtest: "add
# these strategies too for the paper trading"): the best six months among 75 that the study in D:/intraday_ai_data/btc484bt ran on real
# 1-minute option prices, 23 Dec 2024 - 17 Dec 2026 (nifty_videos.py). Picked after those months, so none is proven. One lot (65) an
# order; each leg of a straddle or hedge is a trade of its own. 196-1 and 196-2 sell without a stop.
NV = "nifty_videos"
NV_STRATEGIES = (      # (id, buys / sells, channel, name)
    ("293-1", "buys", "Proof Not Tips", "buy a call (put) when Supertrend 10-3, RSI 70 (30), pivot R1 (S1) and the Bollinger band agree on 5-minute NIFTY; out when the Supertrend turns or at 15:15"),
    ("196-1", "sells", "Trading with Groww", "sell the ATM straddle at 9:20 on the first day after an expiry and hold it to 15:15 on the next expiry day; no stop"),
    ("452-1", "sells", "StockShodh", "at 9:30 sell the ATM option of the side whose open interest grew more since yesterday; stop 50%; out at 15:00"),
    ("385-1", "sells", "Kotak Neo", "9:20 ATM straddle sold, a 30% stop on each leg; out at 15:20"),
    ("196-2", "sells", "Trading with Groww", "sell a 0.30-delta call and put at 9:20 on the first day after an expiry and hold them to 15:15 on the next expiry day; no stop"),
    ("265-1", "buys", "Trading with Groww", "buy the ATM option on the first 1-minute close beyond the first hour's range before 12:00, when that range is over 0.5% of NIFTY; out on a close beyond its other side or at 15:29"),
    ("306-1", "sells", "StockShodh", "9:40 rule on the expiry day and the day before: open interest and VWAP choose a call, a put or a straddle to sell, with a hedge 400 points out; stops 70% and 50%; out at 15:20"),
    ("196-3", "sells", "Trading with Groww", "NV-196-2 with a 0.10-delta call and put bought as its hedge (iron condor), held to 15:15 on the expiry day"),
    ("107-3", "buys", "Upsurge Club", "buy the put nearest Rs 250 when a 3-minute candle closes under the lower Bollinger band, S1 and the Supertrend 10-4 with RSI under 25 and ADX under 30; stop 20%"),
    ("034-1", "buys", "Theta Gainers", "buy the ATM option on the first 5-minute close beyond the 9:30-9:45 range; stop at its middle, target twice that, on NIFTY; out at 15:15"),
    ("237-1", "buys", "Dhan Kannada", "buy the ATM option when NIFTY passes the high or low of its 10:00-10:15 candle; target as far as the stop; after a stop the other side once, 1:1.5; out after 2 hours"),
    ("287-1", "buys", "Trading Edge by PhonePe Invest", "buy the call or the put near Rs 62.5 at 9:20 once it has risen 50%; stop 50%, target 75 points; sold at 9:25 the next day"),
)
# 29 more of the same 75 (25 Dec 2026, the owner, on seven pictures of the study's tables: "add these strategies for paper trading"), in the
# order of their two years' result with one lot (nifty_videos_more.py). 15 of them lost over those two years.
NV_MORE = (
    ("330-1", "sells", "Definedge", "sell the call (put) at the channel's far line when a 15-minute Heikin Ashi candle closes under (over) the 20 channel; out when NIFTY touches the 34 channel, else at 15:15 two sessions later"),
    ("090-1", "buys", "Sanket Thakar, CMT", "buy the call or the put near Rs 45 at 9:20 once it has risen 50%; stop 50%; sold at 9:25 the next day"),
    ("088-1", "buys", "Upsurge Club", "buy the call or the put near Rs 62.5 at 9:20 once it has risen 50%; stop 50%; sold at 9:25 the next day"),
    ("289-1", "sells", "TradBuilder", "sell the ATM call when the first 15-minute candle is red and the second closes under its low; out on a 15-minute close over its high or at 15:00"),
    ("073-1", "buys", "A&A Trading Blog", "of the call and the put just under Rs 180 at 9:25 buy the first to pass Rs 180 by 9:35; stop Rs 160, target Rs 220; out at 9:45"),
    ("200-1", "sells", "IBBM Academy", "at 9:30 sell a put (call) priced Rs 30-42, 1-1.5% away, when NIFTY is over (under) yesterday's 15:15; stop 19 points"),
    ("107-2", "buys", "Upsurge Club", "buy the call nearest Rs 250 when a 3-minute candle closes over the Bollinger band, R1 and the Supertrend 10-3 with RSI over 75; stop 15%, raised in steps of 15%"),
    ("116-1", "buys", "Saketh Ramakrishna", "on the expiry day and the day before, with India VIX under 14: the call and the put nearest Rs 50 at 9:20, each bought once it is up 10 points; trailing stop 20 points, target 40"),
    ("415-1", "buys", "Tanisha Garg", "buy the ATM option on a 5-minute close beyond a first 15-minute candle that closed at its high or low; stop at the entry candle's other end, target 3 times that, on NIFTY"),
    ("192-1", "buys", "TradBuilder", "expiry day, 14:30: the cheapest call and put from Rs 40, each bought once it is up 19%; trailing stop 10%; picked again after a stop, up to 6 times; out at 15:25"),
    ("051-1", "sells", "Delta Exchange", "sell a 0.18-delta call and put at 9:30; out when 70% of the premium is won or all of it is lost, else at 15:00"),
    ("028-1", "buys", "Craig Percoco", "NIFTY turns on 1-minute candles at an old 15-minute gap or at yesterday's high or low: buy the ATM option at the gap that the turn leaves; target 4 times the stop"),
    ("084-1", "buys", "The Trading School", "buy the ATM option when a 1-hour candle passes the first hour's high or low and closes back inside; target twice the stop or the range's other end; out at 15:25"),
    ("018-2", "buys", "Neeraj joshi", "a 1-hour swing high or low is swept and the way back is confirmed: buy the ATM option when NIFTY returns to that line; target twice the stop"),
    ("059-1", "buys", "Jesse Rogers | Casper Trading", "the first 1-minute gap beyond the 9:15-9:20 candle, then an engulfing candle at that gap, by 10:45: buy the ATM option; target 3 times the stop"),
    ("059-2", "buys", "Jesse Rogers | Casper Trading", "the first 5-minute gap beyond the 9:15-9:30 range: buy the ATM option when NIFTY comes back to it; target twice the stop"),
    ("055-1", "buys", "Stock Burner", "buy the ATM option on a 15-minute close away from the EMA 9 and 20 after a pullback to them; stop at the last 5 candles' end, target the next swing; up to 3 a day"),
    ("040-2", "buys", "Data Trader", "buy the ATM option on a 15-minute MACD cross on the side of the Chaikin money flow; stop at the nearest swing, target 1.5 times that"),
    ("227-2", "buys", "Upsurge Club", "a big first 15-minute candle, the second goes the other way: buy the first strike out of the money on that side; target the first candle's other end, trailing stop 10 points"),
    ("265-2", "buys", "Trading with Groww", "buy the ATM option on the second close beyond the first 30 minutes' range, when that range is at most 0.5% of NIFTY; out on a close beyond its other side or at 15:29"),
    ("086-1", "buys", "Sagar Kummar", "buy the ATM option when NIFTY passes the 14:55-15:00 candle by 4 points before 15:05; stop at its other end; out at 15:15"),
    ("294-1", "buys", "Dhan", "3-minute Heikin Ashi on the EMA 100's side: after a pullback buy the ATM option when a doji breaks, 10:00-12:00; target as far as the stop"),
    ("001-1", "buys", "Delta Exchange", "buy the ATM straddle at 9:20 on the first day after an expiry, a 50% stop on each leg, and hold it to 15:29 on the expiry day"),
    ("204-1", "buys", "Apna Trader", "the call and the put nearest Rs 45 at 9:30, each bought once it closes 10% up; trailing stop 8%; once more after a stop; out at 15:10"),
    ("018-3", "buys", "Neeraj joshi", "NIFTY comes back to a 1-hour gap that a big candle left and turns up on 15-minute candles: buy the ATM call at that line; target twice the stop"),
    ("185-1", "buys", "Strategy in minutes", "the colour of NIFTY's first minute picks the ATM call or put, bought at 9:16 over its own first minute's high; stop at that minute's low, target 10%; out at 9:30"),
    ("029-2", "buys", "Brad Goh (The Trading Geek)", "a big 5-minute candle out of an hour's narrow range leaves a gap: buy the ATM option when NIFTY comes back to it; target twice the stop; up to 3 a day"),
    ("080-1", "buys", "Learn 2 Earn", "buy the ATM option on the first touch beyond the 9:35-9:45 range; stop at its other end, target twice that, on NIFTY; out at 15:15"),
    ("057-1", "buys", "Neeraj joshi", "buy the ATM option when the Ichimoku lines cross on 1-hour candles on the cloud's side; stop at that candle's end; out when they cross back"),
)
# Four more that are only in the study's table of its best month at 10x (25 Nov - 24 Dec 2026): ten lots only. All four lost over the two years.
NV_TEN_ONLY = (
    ("216-1", "buys", "Nifty Trading by Prabhat Sir G", "buy the ATM option when a 3-minute candle closes beyond the smaller body of the day's first two candles; stop on a close at its other end, target twice that; out at 9:30"),
    ("173-1", "buys", "Sagar Sinha", "9:15-10:15, on the 1-minute Heikin Ashi charts of the call and the put at NIFTY's open: buy over the first green candle after a touch of the lower Bollinger band; stop under it, target twice that; once more after a stop"),
    ("265-3", "buys", "Trading with Groww", "the first close beyond the first 5 minutes' range fails: buy the ATM option on the first close beyond its other side before noon; out on a close back beyond the first side or at 15:29"),
    ("101-1", "buys", "Telugu Trader Aryan", "buy the ATM option when a 3-minute candle after 9:24 lies wholly beyond the Supertrend 10-3, VWAP and VWMA 20; stop on a close beyond its other end, target twice that; one a day"),
)
# Ten lots (650) an order on Rs 20 lakh, the account the study's tables at 10x are on: the 19 that the owner pictured in the first of them ("add
# for paper trading", 25 Dec 2026), then the 12 more of the second one, the 20 best of its last month ("add this also"). In their order.
NV_TEN = ("196-1", "196-2", "293-1", "330-1", "090-1", "385-1", "452-1", "088-1", "051-1", "287-1", "073-1", "289-1", "107-3", "204-1", "200-1", "192-1", "306-1", "116-1", "107-2",
          "059-2", "196-3", "265-1", "018-2", "080-1", "216-1", "415-1", "173-1", "029-2", "265-3", "101-1", "294-1")
for _sid, _kind, _by, _name in NV_STRATEGIES + NV_MORE:
    ACCOUNTS.append(_a(f"NV-{_sid}", NV, f"NIFTY options: {_name}", f"{_by} (YouTube), as taught",
                       ("NIFTY_OPT" if _kind == "buys" else "NIFTY_OPTS", "V0")))
for _sid, _kind, _by, _name in sorted((r for r in NV_STRATEGIES + NV_MORE + NV_TEN_ONLY if r[0] in NV_TEN), key=lambda r: NV_TEN.index(r[0])):
    ACCOUNTS.append(_a(f"NV-{_sid}-10X", NV, f"NIFTY options, 10 lots: {_name}", f"{_by} (YouTube), as taught, 10 lots",
                       ("NIFTY_OPT" if _kind == "buys" else "NIFTY_OPTS", "V0")))
    ACCOUNT_CAPITAL[f"NV-{_sid}-10X"] = 2_000_000.0
# Twelve more Bitcoin option buyers from the study of BOV above (24 Dec 2026, the owner, on two of its tables: "add the BTC strategies
# for paper trading in the Premium Strategies module"): the other two of its eight steadiest versions, which lost over their last six
# months, and ten strategies with the rules as published, the best of its first run (btc_opt_web.py). Same market, fills and size.
# Picked after those months and none passed a luck test, so only the trades from their start on test them.
BOW = "btc_option_web"
BOW_STRATEGIES = (     # (id, place among the ten over the two years or among the eight versions, name)
    ("S291-V000", 1, "Bollinger breakout: a 15-minute close outside the band (18, 3.4); nearest expiry 6 hours away or more; out at +100%, if bitcoin "
                     "moves 5.2 ATR against it, or after 8 hours"),
    ("S425-V000", 2, "Donchian breakout: a 4-hour close beyond the last 20 bars, on the side of the EMA 200; Friday expiry; bitcoin stop 2 ATR, target 3 "
                     "times that; held up to 3 days"),
    ("S013-V000", 3, "Volume breakout: a 4-hour bar 1.5 times its usual size on twice the usual volume, on the side of the 200-day EMA; Friday expiry; out "
                     "at +100%, at a bitcoin stop of 2 ATR, or after 3 days"),
    ("S272-V000", 4, "Daily Keltner breakout (EMA 20, 2 ATR); monthly expiry; bitcoin stop at the other end of the signal day, target twice that; held up "
                     "to 10 days"),
    ("S018-V000", 5, "Williams %R (42) turning on 4-hour bars, on the side of the SMA 200; Friday expiry; out at +100%, at a bitcoin stop of 3 ATR, or "
                     "after 3 days"),
    ("S257-V000", 6, "Turtle: a daily close beyond the last 55 days; monthly expiry; bitcoin stop 2 ATR; held up to 10 days"),
    ("S237-V000", 7, "Averages in line: 4-hour SMA 10, 25 and 50 with ADX over 20; Friday expiry; stop 50%, target 100%; out on the opposite signal or "
                     "after 3 days"),
    ("S204-V000", 8, "EMA 50 / 200 cross on 4-hour bars; Friday expiry; bitcoin stop 3 ATR, target 3 times that; held up to 3 days"),
    ("S334-V000", 9, "Turtle with a stop on the option: a daily close beyond the last 55 days; monthly expiry; bitcoin stop 2 ATR, option stop 50%, target "
                     "100%; held up to 10 days"),
    ("S308-V000", 10, "Turtle without a bitcoin stop: a daily close beyond the last 55 days; monthly expiry; option stop 50%, target 100%; out on the "
                      "opposite signal or after 10 days"),
    ("S202-V273", 7, "MACD (18, 26, 7) cross on 30-minute bars, on the side of the 1-hour EMA 200 with ADX over 20; bitcoin stop 2 ATR, target twice "
                     "that; held up to 8 hours"),
    ("S042-V093", 8, "Opening range: the first 5-minute close beyond the 16:00-16:30 IST range, until 20:30 IST; stop 80%, target 100%; held up to 8 "
                     "hours; one trade a day"),
)
for _sid, _rank, _name in BOW_STRATEGIES:
    _orig, _vid = _sid.split("-")
    ACCOUNTS.append(_a(_sid, BOW, f"BTC option buying, {_name}",
                       f"BTC option buying from the web, #{_rank}: as published" if _vid == "V000" else f"BTC option buying versions, #{_rank}: {_vid} of {_orig}",
                       ("BTC_OPT", _vid)))
# Five slower versions of the "Triple T" (trend, touch, turn) scalping video on Delta's BTCUSD and ETHUSD perpetuals (25 Dec 2026, the owner, on
# their table: "add for paper trading"), triple_t.py: No. 4, 1, 10, 5 and 6 of the ten that the study picked on 2017 - June 2026, in the table's
# order. Twenty accounts: each on both coins, once with the whole account behind a trade and once with ten times it (liquidated about 9.5%
# against), results reinvested. Picked after the six months their table shows and none proven, so only the trades from their start on test them.
TTT = "triple_t"
TTT_STRATEGIES = (     # (its number among the ten, name)
    (4, "2-hour chart, buys only: above the 20-day EMA and the month's VWAP, the price comes back to the EMA 21 and turns up in a calm market; stop "
        "under the pullback; out on a close below the 20-day EMA or after 2 days"),
    (1, "1-hour chart, buys only, no weekends: above the 4-hour EMA 100 and the month's VWAP, back to the EMA 9 and a turn up in a calm market; limit "
        "order at the candle's close; stop under the candle, moved to the entry at 1:2; out on a close below the 4-hour EMA 100"),
    (10, "2-hour chart, buys only: above the 12-hour EMA 20 and the month's VWAP, back to the EMA 21 and a turn up in a calm market; limit order at "
         "the candle's close; stop under the pullback, at least 2 usual candles away, moved to the entry at 1:2; out on a close below the 12-hour "
         "EMA 20"),
    (5, "1-hour chart, buys and sells: beyond the 4-hour EMA 100 and the week's VWAP, back to the EMA 21 and a turn in a calm market; stop beyond the "
        "pullback, at least 4 usual candles away, moved to the entry at 1:2; out on a close beyond the 4-hour EMA 100"),
    (6, "1-hour chart, buys only: above the 20-day EMA and the month's VWAP, back to the EMA 21 and a turn up in a calm market; stop under the candle; "
        "out on a close below the 20-day EMA or after 3 days"),
)
for _ten in ("", "-10X"):
    for _no, _name in TTT_STRATEGIES:
        for _coin in ("BTC", "ETH"):
            _sid = f"TTT-{_no}-{_coin}{_ten}"
            ACCOUNTS.append(_a(_sid, TTT, f"Triple T No. {_no} on {_coin}{' at 10x' if _ten else ''}: {_name}",
                               f"Triple T held longer: No. {_no}{', 10x' if _ten else ''}", (f"{_coin}USD", "V0")))
            ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=0.1 if _ten else 1.0, step=1e-6, notional_pct=10.0 if _ten else 1.0)
# Sixty bitcoin strategies from YouTube on Delta's BTCUSD perpetual (25 Dec 2026, the owner, on two tables of the 142-strategy study: "add this
# strategies for Premium Strategies module, module paper trading"), btc_youtube.py, in the tables' order: for each of fifty strategies the version that
# did best from 25 Nov to 24 Dec 2026, and the ten that did best exactly as taught (V000). The whole account behind every trade, results reinvested;
# A007-2 puts five times the account into the trade after five losses in a row. Picked after that month was over and none proven, so only the trades
# from their start on test them.
BYT = "btc_youtube"
for _rank, (_sid, _no) in enumerate((*((x[0], x[1]) for x in _BYT_BEST), *((x, 0) for x in _BYT_TAUGHT)), 1):
    _id, _vid = f"BYT-{_sid}-V{_no:03d}", f"V{_no:03d}"
    ACCOUNTS.append(_a(_id, BYT, f"{_BYT_NAMES[_sid]}: {_BYT_CHANGED[_sid] if _no else 'exactly as taught'}",
                       f"Bitcoin from YouTube, #{_rank} of the 50 best versions: {_sid}, {_vid}" if _no else
                       f"Bitcoin from YouTube, #{_rank - len(_BYT_BEST)} of the 10 best as taught: {_sid}", ("BTCUSD", _vid)))
    ACCOUNT_MONEY[_id] = Money("global", "USD", margin=0.2 if _sid == "A007-2" else 1.0, step=1e-6, notional_pct=1.0)
# The other 75 perpetual strategies of the same 142-strategy study, exactly as taught (V000), on Delta's BTCUSD, flat until settings.BYM_START_T (the owner
# on 26 Dec 2026: "add the pending strategies to the paper trading in the premium strategies module"), btc_youtube_more.py, in the study's order. The whole
# account behind every trade, results reinvested. Over the two years to 24 Dec 2026 only 3 of the 75 made money and none is proven, so only the trades from
# their start on test them. Never tune them.
BYM = "btc_youtube_more"
from btc_youtube_more_rows import NAMES as _BYM_NAMES  # noqa: E402

for _sid, _name in _BYM_NAMES.items():
    _id = f"BYT-{_sid}-V000"
    ACCOUNTS.append(_a(_id, BYM, f"{_name}: exactly as taught", f"Bitcoin from YouTube, the other 75: {_sid}, as taught", ("BTCUSD", "V000")))
    ACCOUNT_MONEY[_id] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)
# TRL-10, an hourly bitcoin sell written from the live streams of the YouTube channel The Trade Room (26 Dec 2026, the owner, on its backtest: "yes, add
# TRL-10 to the paper desk"), trade_room.py. Of sixteen rules only this one also made money on the years kept back for one last test (January 2023 - 24
# December 2026: 137 trades, +18.0%); luck does as well 15 times in 100. Sized as this market is: 1% of the account at the stop. Not proven, so only the
# trades from its start on test it.
TRL = "trade_room_hourly_sell"
ACCOUNTS.append(_a("TRL-10", TRL, "Hourly bitcoin sell in New York's morning: a red 1-hour candle closes under the EMA 9 and 15 while the 4-hour and daily trend is "
                                  "down; stop over the last 8 hours' high, target 3 times the stop, out at 4:50 pm New York",
                   "The Trade Room (YouTube live streams)", ("BTCUSD", "V0")))
# The ten highest-return versions of the last round of a 2,000-round search on NIFTY's weekly options (26 Dec 2026, the owner: "add these 10
# strategies to paper trading with 50K each"), nifty_top10.py, in the order of their two-year return. Option buying, same-day trades, the whole
# account in every trade (the eighth: 75%), profit reinvested. The search kept the most profitable of 60 million versions on 24 Dec 2024 - 24 Dec
# 2026 (+227,512% to +328,061% on Rs 10 lakh); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, all ten lost more than 99%. So nothing
# here is proven, and only the trades from their start on test them. Shown on the page "Top 10 NIFTY Strategies" under Option Live Trading.
R2K = "nifty_top10"
R2K_STRATEGIES = (     # (id, name)
    ("R2K-01", "Supertrend (10, 2.5) on 5-minute candles with RSI on its side of 50 and ADX over 15; 1 strike in the money; NIFTY stop 0.7%, target 100 "
               "points; up to 150 minutes; expiry day and the two days before it"),
    ("R2K-02", "Opening scalp, puts only: the first close below the range of 9:15-9:20, until 9:46; premium near Rs 100; NIFTY stop 0.5%, target 1.5%; "
               "trailing stop after +75%"),
    ("R2K-03", "10:30 range: a 5-minute close outside the range of 10:30-10:50, until 12:00; at the money; NIFTY stop 0.4%, target 100 points; expiry day "
               "and the two days before it"),
    ("R2K-04", "EMA pull-back, puts only: in a 15-minute downtrend (EMA 9 under 20) the price comes back to the averages and closes below them again; 1 "
               "strike in the money; stop 50 points, target 100, trailing"),
    ("R2K-05", "MACD (5, 35, 5) on 5-minute candles crosses its signal line on its own side of zero, 10:20-14:30; 1 strike in the money; NIFTY stop 0.7%, "
               "target 1.4%; up to 4 hours"),
    ("R2K-06", "Price gap, expiry day after 11:15: the touch of a gap left by three 3-minute candles; premium near Rs 62; stop 35%, target 100 points; up "
               "to 2 hours"),
    ("R2K-07", "Move start: after a close beyond the last swing, the return to the 5-minute candle where that move began, until 11:30; at the money; stop "
               "75%, target 112%"),
    ("R2K-08", "9:35 high, calls only: a 1-minute close above the range of 9:35-9:45; at the money; stop 50 points, target 125, trailing; out on a close "
               "below the range"),
    ("R2K-09", "First candle: the at-the-money call or put closes under the low of its own first 5 minutes, and the other side is bought, until 10:45; 1 "
               "strike in the money; NIFTY stop 0.05%, target 100%; up to 30 minutes"),
    ("R2K-10", "Stop hunt: a 5-minute candle runs beyond the high or low of the last full hour and closes back inside it; 1 strike in the money; stop 60%, "
               "target 180%, trailing; up to 2 hours"),
)
for _rank, (_sid, _name) in enumerate(R2K_STRATEGIES, 1):
    ACCOUNTS.append(_a(_sid, R2K, f"NIFTY option buying, {_name}", f"NIFTY 2,000-round search, #{_rank} of its last round", ("NIFTY_OPT", _sid.split("-", 1)[1])))
    ACCOUNT_MONEY[_sid] = Money("index", risk_pct=0.0, margin=1.0, lot=65, max_open=1)     # each trade states its own lots
    ACCOUNT_CAPITAL[_sid] = 50_000.0
# BTC Top Grades: the ten best accounts of round 2,200 of a search for bitcoin futures swing trading (26 Dec 2026, the owner: "add these 10 strategies
# for paper trading, two sets: 1 is normal, no leverage, and 2nd is 10x leverage ... allocate 10 lakh per strategy"), btc_top_grades.py. Each is one
# account that up to 36 versions of nine chart rules share; mostly the whole account goes behind a trade, results reinvested. Twenty accounts: the ten
# at normal size, then the same ten with ten times the money behind every trade, which the exchange closes when the money is gone. Chosen on 25 December
# 2024 - 24 December 2026; on 2017-2024, which the search had not seen, the first made +20% in eight years and lost in five of them. Not proven, so only
# the trades from their start on test them. Shown on the page "BTC Top Grades Strategies" under Gold Backtesting.
BTG = "btc_top_grades"
_BTG_IN = (                                           # what is inside each account (btc_top_grades_rows.ACCOUNTS)
    "36 versions (15 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 13 others)",
    "30 versions (10 Power candle, 4 Gap with the trend, 3 Pullback to the zone, 13 others)",
    "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    "36 versions (13 Power candle, 5 Turn after a run, 5 Gap with the trend, 13 others)",
    "36 versions (13 Power candle, 7 Pullback to the zone, 4 Last quarter of the range, 12 others)",
    "36 versions (14 Power candle, 6 Gap with the trend, 4 Pullback to the zone, 12 others)",
    "33 versions (13 Power candle, 4 Gap with the trend, 3 Turn after a run, 13 others)",
    "29 versions (12 Power candle, 3 Gap with the trend, 3 Pullback to the zone, 11 others)",
    "36 versions (10 Power candle, 7 Pullback to the zone, 6 Turn after a run, 13 others)",
    "36 versions (14 Power candle, 5 Turn after a run, 4 Last quarter of the range, 13 others)",
)
for _ten in ("", "-10X"):
    for _n, _in in enumerate(_BTG_IN, 1):
        _sid = f"BTG-{_n:02d}{_ten}"
        ACCOUNTS.append(_a(_sid, BTG, f"BTC Top Grade {_n}{' at 10x' if _ten else ''}: {_in}",
                           f"BTC futures search, #{_n} of round 2,200{', 10x' if _ten else ''}", ("BTCUSD", "10x" if _ten else "1x")))
        ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=0.1 if _ten else 1.0, step=1e-6, notional_pct=10.0 if _ten else 1.0)     # each trade states its size
# Top Grade NIFTY Options Strategies (26 Dec 2026, the owner: "add this 10 strategies for paper trading, create sub module ... allocate 10 lakh for
# each", then "add this strategies also" for the ten of the search's last round), nifty_top_grade.py. Option buying, same-day trades, one lot for every
# Rs 50,000 (20 lots) as in the backtest, nothing reinvested. Each account is 5 to 8 entry rules of one idea that share one position. They were searched
# on 24 Dec 2024 - 24 Dec 2026 for +50% a month and 90% winning trades; on the years the search had not seen, 3 Aug 2020 - 23 Dec 2024, the first ten all
# lost money. TGN-21 is the open-interest rule the owner asked for on 26 Dec ("add it and put all 21 live"): one plain rule that no search chose, in
# profit in every year of August 2020 - December 2026, 5% of the account a trade. Not proven, so only the trades from their start on test them. Shown on the page "Top Grade NIFTY Options Strategies".
TGN = "nifty_top_grade"
TGN_STRATEGIES = (     # (id, name): 01-10 = round 330, 11-20 = round 500, each in the order of its average month; 21 = one plain rule
    ("TGN-01", "DD Nifty 3-min: Supertrend + RSI 70 + pivot + Bollinger"),
    ("TGN-02", "Return to the candle where the move began"),
    ("TGN-03", "9:25 premium 180, buy the break of 200, out 9:45"),
    ("TGN-04", "Option of ₹50 at 9:20, buy at +50%"),
    ("TGN-05", "Opening scalp, out by 9:30"),
    ("TGN-06", "Expiry day ₹50 options at 9:20, buy after +20%"),
    ("TGN-07", "5-min price gap beyond the first 15 minutes"),
    ("TGN-08", "DD Nifty 5-min, with yesterday, not the day before expiry"),
    ("TGN-09", "Heikin Ashi 20/34 channel, protected selling"),
    ("TGN-10", "In-the-money option above its own CPR and VWAP"),
    ("TGN-11", "Return to the candle where the move began, version 2"),
    ("TGN-12", "In-the-money option above its own CPR and VWAP, version 2"),
    ("TGN-13", "3-min close beyond Supertrend, VWAP and average"),
    ("TGN-14", "DD Nifty 3-min: Supertrend + RSI 70 + pivot + Bollinger, version 2"),
    ("TGN-15", "9:25 premium 180, buy the break of 200, out 9:45, version 2"),
    ("TGN-16", "Opening scalp, out by 9:30, version 2"),
    ("TGN-17", "Option of ₹50 at 9:20, buy at +50%, version 2"),
    ("TGN-18", "Heikin Ashi 20/34 channel, protected selling, version 2"),
    ("TGN-19", "5-min price gap beyond the first 15 minutes, version 2"),
    ("TGN-20", "NIFTY crosses its day average (5-min)"),
    ("TGN-21", "Lean: open interest"),
)
for _rank, (_sid, _name) in enumerate(TGN_STRATEGIES, 1):
    ACCOUNTS.append(_a(_sid, TGN, _name, "NIFTY option buying, one plain open-interest rule, 5% of the account a trade" if _rank == 21 else
                       f"NIFTY option buying, 90%-wins search, #{(_rank - 1) % 10 + 1} of round {330 if _rank <= 10 else 500}",
                       ("NIFTY_OPT", _sid.split("-", 1)[1])))
    ACCOUNT_MONEY[_sid] = Money("index", risk_pct=0.0, margin=1.0, lot=65, max_open=1)     # each trade states its own lots
    ACCOUNT_CAPITAL[_sid] = 1_000_000.0
# High Grade Strategies: the ten best shared accounts of round 735 of a search for NSE share strategies (26 Dec 2026, the owner: "add these 10 strategies
# for the paper trading in the Premium Strategies module, name this set of strategies as the High Grade Strategies"), high_grade.py. Each is one sum of
# Rs 10 lakh that 40 rule settings of 36 kinds of strategies use in order of priority: delivery, long only, bought at the session after the signal, up to the
# whole account in one share, at most 63 trading days. An evening job of its own works them out; the desk only takes its result over. Chosen on 2021 -
# 24 December 2026 out of about 70 lakh versions; the same way of choosing lost money on the unseen years 2024, 2025 and 2026. Not proven, so only the
# trades from their start on test them.
HG = "high_grade"
_HG_LED = ("many-factor ranking", "two-day reversal", "upper circuit", "market turn", "5-day fall in a strong share", "strong share far under its average",
           "strong share opens far down", "strong share far under its average", "high tight flag", "month turn")       # the strategy that comes first in each
for _n, _in in enumerate(_HG_LED, 1):
    _sid = f"HG-{_n:02d}"
    ACCOUNTS.append(_a(_sid, HG, f"High Grade {_n}: 36 share strategies, {_in} first", f"NSE share search, #{_n} of round 735", ("NSED", "swing")))
    ACCOUNT_MONEY[_sid] = Money("daily", margin=1.0, step=1, max_open=30, overnight=True, notional_pct=1.0)            # each trade states its own size
# Top Performers BTC Options Backtesting (27 Dec 2026, the owner: "take latest round top 10 strategies, add it to the paper trading in the Premium
# Strategies module, name this set Top Performers BTC Options Backtesting"), btc_opt_teams.py: the ten best accounts of round 63, the last one run, of a
# search among Bitcoin option buyers on Delta's 1-minute option prices of 20 December 2024 - 22 June 2026. Each is one account that 20 to 24 rules share,
# 0.5% to a few percent of the money in a trade, premium paid in full. Picked on those months out of 650,000 versions and not tested on any others, so not
# proven: only the trades from their start on test them.
TPO = "btc_option_top_performers"
_TPO_IN = (                                           # what is inside each account (btc_opt_teams_rows.ACCOUNTS)
    "21 rules (3 opening range, 2 Bollinger with trend, 2 midnight range, 14 others)",
    "23 rules (5 opening range, 3 MFI turn, 2 Bollinger with trend, 13 others)",
    "24 rules (4 Bollinger breakout, 2 opening range, 2 wide Bollinger, 16 others)",
    "24 rules (5 opening range, 4 Bollinger with trend, 2 weekday calls, 13 others)",
    "23 rules (4 opening range, 3 Bollinger with trend, 3 Ichimoku cloud, 13 others)",
    "23 rules (4 opening range, 3 Bollinger breakout, 2 yesterday's high/low, 14 others)",
    "22 rules (3 wide Bollinger, 3 opening range, 2 Bollinger touch, 14 others)",
    "20 rules (4 opening range, 2 Bollinger touch, 2 Bollinger breakout, 12 others)",
    "20 rules (3 Bollinger breakout, 3 Ichimoku cloud, 2 opening range, 12 others)",
    "24 rules (5 Bollinger with trend, 3 RSI turn, 3 opening range, 13 others)",
)
for _n, _in in enumerate(_TPO_IN, 1):
    _sid = f"TPO-{_n:02d}"
    ACCOUNTS.append(_a(_sid, TPO, f"Top Performer {_n}, BTC option buying: {_in}", f"Top Performers BTC Options Backtesting, #{_n} of round 63", ("BTC_OPT", f"Round 63, #{_n}")))
    ACCOUNT_MONEY[_sid] = Money("options", "USD", margin=0.001, step=1.0, overnight=True)     # each trade states its contracts; one is 0.001 BTC, paid in full
# Top 50 BTC Options, 50 Rounds (29 Dec 2026, the owner: "after completion, add the top 50 strategies for the paper trading and deploy the code now
# only"), the package btc_top50: the 50 best of the 100 versions kept after round 50 of a search among Bitcoin option buyers on Delta's 1-minute option
# prices of July 2024 - December 2025 (2,505,000 versions tried). Each is one account that 24 rules share; most stop for the day at +0.1%. On the months
# kept apart from the search all 50 lost money (January - June 2024, and the whole of 2023), so nothing is proven: only the trades from their start on
# count. A job of their own runs them every five minutes, btc_top50/desk.py, started by t50.sh.
from btc_top50.names import CHANNEL as _TBO_CH, NAMES as _TBO_NAMES, VERSIONS as _TBO_V  # noqa: E402
TBO = "btc_option_top50"
for _sid, _name in _TBO_NAMES.items():
    ACCOUNTS.append(_a(_sid, TBO, _name, _TBO_CH, ("BTC_OPT", _TBO_V[_sid])))
    ACCOUNT_MONEY[_sid] = Money("options", "USD", margin=0.001, step=1.0, overnight=True)     # each trade states its contracts; one is 0.001 BTC, paid in full
# Top 20 BTC Options, Round 117 (30 Dec 2026, the owner: "add these top 20 strategies of round 117 to paper trading in the premium strategies module"),
# the package btc_r117: the 20 highest scores after round 117 of a search among Bitcoin option buyers on Delta's 1-minute option prices of 29 December
# 2024 - 21 June 2026 (5,855,000 versions tried), whose last rounds look for bigger winning days and smaller losing days. Each is one account that 23 or 24
# rules share; most stop for the day at +7.5% or +10%. Many are near-copies of each other, and nothing is proven: only the trades from their start on
# count. A job of their own runs them every five minutes, btc_r117/desk.py, started by r117.sh.
from btc_r117.names import CHANNEL as _B117_CH, NAMES as _B117_NAMES, VERSIONS as _B117_V  # noqa: E402
BO117 = "btc_option_r117"
for _sid, _name in _B117_NAMES.items():
    ACCOUNTS.append(_a(_sid, BO117, _name, _B117_CH, ("BTC_OPT", _B117_V[_sid])))
    ACCOUNT_MONEY[_sid] = Money("options", "USD", margin=0.001, step=1.0, overnight=True)     # each trade states its contracts; one is 0.001 BTC, paid in full
# Top 20 BTC Options, Round 123 (31 Dec 2026, the owner: "add these top 20 strategies of round 123 to paper trading in the premium strategies module"),
# the package btc_r123: the 20 highest scores after round 123 of a search among Bitcoin option buyers on Delta's 1-minute option prices of 29 December
# 2024 - 21 June 2026 (6,155,000 versions tried), whose last rounds look for bigger winning days and smaller losing days. Each is one account that 24 rules
# share; most stop for the day at +7.5% or +10%. Most are developments of the accounts of round 117, and nothing is proven: only the trades from their start on
# count. A job of their own runs them every five minutes, btc_r123/desk.py, started by r123.sh.
from btc_r123.names import CHANNEL as _B123_CH, NAMES as _B123_NAMES, VERSIONS as _B123_V  # noqa: E402
BO123 = "btc_option_r123"
for _sid, _name in _B123_NAMES.items():
    ACCOUNTS.append(_a(_sid, BO123, _name, _B123_CH, ("BTC_OPT", _B123_V[_sid])))
    ACCOUNT_MONEY[_sid] = Money("options", "USD", margin=0.001, step=1.0, overnight=True)     # each trade states its contracts; one is 0.001 BTC, paid in full
# Steady NIFTY Strategies (29 Dec 2026, the owner: "yes, put the other five on paper trading"), nifty_steady.py. Five same-day rules on NIFTY's nearest
# weekly options, always one lot, Rs 3,00,000 each (what all six of the set need together; the sixth, "Lean: open interest", is TGN-21). Two sell
# options, each with a bought option further out as its protection: one ledger line is the whole position. With one lot each of the five made money on
# 3 Aug 2020 - 23 Dec 2024 and on 24 Dec 2024 - 24 Dec 2026, but they were searched on the second period and picked from a longer list after the first
# had been opened. Not proven, so only the trades from their start on test them. Shown on the page "Steady NIFTY Strategies".
NST = "nifty_steady"
NST_STRATEGIES = (     # (id, name, does it sell options?)
    ("NST-01", "Iron fly, expiry day: at 9:21 a call and a put are sold, each with a protection 400 points further out", True),
    ("NST-02", "First-candle low, expiry day: an option near ₹150 is sold with a protection 500 points further out", True),
    ("NST-03", "DD Nifty 3-min, one lot: Supertrend + RSI 70 + pivot + Bollinger, an option near ₹250 is bought", False),
    ("NST-04", "First 5-min candle, one lot: a body over 0.08%, the at-the-money option is bought at 9:20", False),
    ("NST-05", "Expiry-day ₹50 options, one lot: picked at 9:21 near ₹62, bought after a rise of 25%", False),
)
for _sid, _name, _sells in NST_STRATEGIES:
    ACCOUNTS.append(_a(_sid, NST, _name, "NIFTY options, five steady rules, one lot a trade", ("NIFTY_OPTS" if _sells else "NIFTY_OPT", _sid.split("-", 1)[1])))
    ACCOUNT_MONEY[_sid] = Money("index", risk_pct=0.0, margin=1.0, lot=65, max_open=1)     # always one lot; a sold position states the money it blocks
    ACCOUNT_CAPITAL[_sid] = 300_000.0
# High Grade Gold: the ten best accounts of round 1,480 of a search for gold swing trading (26 Dec 2026, the owner: "add these 10 strategies for the paper
# trading in the Premium Strategies module, name this set of strategies as the High Grade Gold Strategies"), high_grade_gold.py. Each is one account that
# 12 to 15 versions of chart rules and of this desk's earlier gold strategies share, one trade at a time, no leverage, results reinvested. Chosen on
# 26 December 2024 - 24 December 2026; on 2024, which the search had not seen, all ten lost money. Not proven: only the trades from their start on test them.
HGG = "high_grade_gold"
_HGG_IN = (                                           # the strategy that leads each account, and what is inside it (high_grade_gold_rows.ACCOUNTS)
    ("Breakout", "15 versions of 12 strategies (2 Breakout of the last candles, 2 Weekday and hour, 2 London breakout, 9 others)"),
    ("Ichimoku cloud", "15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)"),
    ("DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 Weekday and hour, 2 Breakout of the last candles, 9 others)"),
    ("Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 MACD, 2 London breakout, 6 others)"),
    ("London breakout", "13 versions of 11 strategies (2 London breakout, 2 MACD, 9 others)"),
    ("Ichimoku 15-minute", "12 versions of 10 strategies (2 Inside bar breakout, 2 MACD, 8 others)"),
    ("MACD", "13 versions of 9 strategies (2 MACD, 2 Ichimoku five-check, 2 Inside bar breakout, 7 others)"),
    ("Structure scalp", "13 versions of 11 strategies (2 Structure scalp, 2 London breakout, 9 others)"),
    ("New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)"),
    ("New York 15-minute range", "12 versions of 10 strategies (2 Weekday and hour, 2 New York 5-minute range, 8 others)"),
)
for _n, (_lead, _in) in enumerate(_HGG_IN, 1):
    _sid = f"HGG-{_n:02d}"
    ACCOUNTS.append(_a(_sid, HGG, f"High Grade Gold {_n}, {_lead}: {_in}", f"Gold swing search, #{_n} of round 1,480", ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)     # each trade states its size
# Places 11 to 20 of the same round (29 Dec 2026, the owner, on the table of its twenty best: "also add these 20 strategies for the paper trading in the
# Premium Strategies module"; the first ten above were already here), high_grade_gold_more.py: a state and a start of their own. Not proven either: on 2024
# five of them made money and five lost (-2.4% on average, gold +27.2%).
_HGG_MORE_IN = (
    ("Momentum", "13 versions of 10 strategies (2 Inside bar breakout, 2 MACD, 2 Previous-day wick zones, 7 others)"),
    ("EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)"),
    ("RSI dip", "11 versions of 8 strategies (2 New York 15-minute range, 2 New York 5-minute range, 2 Weekday and hour, 5 others)"),
    ("Bollinger squeeze", "16 versions of 12 strategies (2 New York 5-minute range, 2 1-hour MACD cross, 2 Previous-day wick zones, 10 others)"),
    ("London range", "12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)"),
    ("15-minute range", "13 versions of 11 strategies (2 Previous-day wick zones, 2 New York 5-minute range, 9 others)"),
    ("Previous-day wick zones", "11 versions of 9 strategies (2 RSI dip, 2 New York 15-minute range, 7 others)"),
    ("1-hour MACD cross", "10 versions of 9 strategies (2 Previous-day wick zones, 8 others)"),
    ("5-minute CCI", "11 versions of 10 strategies (2 Bollinger squeeze break, 9 others)"),
    ("Fractal breakout", "10 versions of 8 strategies (2 DI cross with ADX, 2 Previous-day wick zones, 6 others)"),
)
HGG_MORE = tuple(f"HGG-{_n}" for _n in range(11, 21))
for _n, (_lead, _in) in enumerate(_HGG_MORE_IN, 11):
    ACCOUNTS.append(_a(f"HGG-{_n}", HGG, f"High Grade Gold {_n}, {_lead}: {_in}", f"Gold swing search, #{_n} of round 1,480", ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[f"HGG-{_n}"] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)     # each trade states its size
# The twenty best accounts of round 2,405 of the same search (30 Dec 2026, the owner: "now put the 2405 rounds top 20 strategies for paper trading in the
# premium strategy module"), high_grade_gold_r2405.py: HGG-21 is place 1 and HGG-40 place 20, with a state and a start of their own. HGG-01 to HGG-20 above stay
# as they are; none of these is one of them. Chosen on 26 December 2024 - 24 December 2026 (+844% to +1,922% there) and not proven either.
_HGG_R2405_IN = (
    ("Breakout", "16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)"),
    ("Ichimoku cloud", "15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)"),
    ("DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 London breakout, 2 Weekday and hour, 9 others)"),
    ("RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)"),
    ("Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 London breakout, 2 MACD, 6 others)"),
    ("London breakout", "13 versions of 11 strategies (2 London breakout, 2 MACD, 9 others)"),
    ("New York 15-minute range", "14 versions of 11 strategies (2 New York 5-minute range, 2 Weekday and hour, 2 Bollinger squeeze break, 8 others)"),
    ("Ichimoku 15-minute", "13 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Previous-day wick zones, 7 others)"),
    ("Structure scalp", "14 versions of 11 strategies (2 Structure scalp, 2 London breakout, 2 New York 15-minute range, 8 others)"),
    ("MACD", "14 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Ichimoku five-check, 8 others)"),
    ("Momentum", "13 versions of 10 strategies (2 Previous-day wick zones, 2 MACD, 2 Inside bar breakout, 7 others)"),
    ("New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)"),
    ("Bollinger squeeze", "16 versions of 12 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 2 1-hour MACD cross, 10 others)"),
    ("EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)"),
    ("London range", "12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)"),
    ("1-hour MACD cross", "11 versions of 9 strategies (2 Previous-day wick zones, 2 RSI dip, 7 others)"),
    ("Previous-day wick zones", "11 versions of 10 strategies (2 RSI dip, 9 others)"),
    ("5-minute CCI", "15 versions of 12 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 Previous-day wick zones, 9 others)"),
    ("15-minute range", "13 versions of 11 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 9 others)"),
    ("Fractal breakout", "10 versions of 8 strategies (2 Previous-day wick zones, 2 DI cross with ADX, 6 others)"),
)
HGG_R2405 = tuple(f"HGG-{_n}" for _n in range(21, 41))
for _n, (_lead, _in) in enumerate(_HGG_R2405_IN, 21):
    ACCOUNTS.append(_a(f"HGG-{_n}", HGG, f"High Grade Gold {_n}, {_lead}: {_in}", f"Gold swing search, #{_n - 20} of round 2,405", ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[f"HGG-{_n}"] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)      # each trade states its size
# The twenty best accounts of round 2,550 of the same search (30 Dec 2026, the owner: "put this round top 20 strategies to paper trading in the premium strategies
# module"), high_grade_gold_r2550.py: HGG-41 is place 1 and HGG-60 place 20, with a state and a start of their own. Three are the very same accounts as earlier ones
# (HGG-41 = HGG-21, HGG-42 = HGG-22, HGG-55 = HGG-35) and make the same trades; the other seventeen are changed versions of the accounts before them. Chosen on
# 26 December 2024 - 24 December 2026 (+844% to +1,922% there) and not proven either.
_HGG_R2550_IN = (
    ("Breakout", "16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)", "HGG-21"),
    ("Ichimoku cloud", "15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)", "HGG-22"),
    ("DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 Breakout of the last candles, 2 Weekday and hour, 9 others)", ""),
    ("London breakout", "14 versions of 12 strategies (2 London breakout, 2 MACD, 10 others)", ""),
    ("RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)", ""),
    ("Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 MACD, 2 London breakout, 6 others)", ""),
    ("Ichimoku 15-minute", "13 versions of 10 strategies (2 MACD, 2 Previous-day wick zones, 2 Inside bar breakout, 7 others)", ""),
    ("New York 15-minute range", "14 versions of 11 strategies (2 New York 5-minute range, 2 Weekday and hour, 2 Bollinger squeeze break, 8 others)", ""),
    ("Structure scalp", "13 versions of 11 strategies (2 Structure scalp, 2 London breakout, 9 others)", ""),
    ("MACD", "14 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Ichimoku five-check, 8 others)", ""),
    ("Momentum", "15 versions of 12 strategies (2 MACD, 2 Inside bar breakout, 2 Previous-day wick zones, 9 others)", ""),
    ("New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 New York 15-minute range, 2 Bollinger squeeze break, 6 others)", ""),
    ("Bollinger squeeze", "17 versions of 12 strategies (2 Bollinger squeeze break, 2 Previous-day wick zones, 2 New York 5-minute range, 11 others)", ""),
    ("EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)", ""),
    ("London range", "12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)", "HGG-35"),
    ("1-hour MACD cross", "11 versions of 9 strategies (2 Previous-day wick zones, 2 RSI dip, 7 others)", ""),
    ("Previous-day wick zones", "12 versions of 11 strategies (2 RSI dip, 10 others)", ""),
    ("5-minute CCI", "15 versions of 12 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 Previous-day wick zones, 9 others)", ""),
    ("15-minute range", "13 versions of 11 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 9 others)", ""),
    ("Fractal breakout", "10 versions of 8 strategies (2 Previous-day wick zones, 2 DI cross with ADX, 6 others)", ""),
)
HGG_R2550 = tuple(f"HGG-{_n}" for _n in range(41, 61))
for _n, (_lead, _in, _same) in enumerate(_HGG_R2550_IN, 41):
    ACCOUNTS.append(_a(f"HGG-{_n}", HGG, f"High Grade Gold {_n}, {_lead}: {_in}",
                       f"Gold swing search, #{_n - 40} of round 2,550" + (f", the same account as {_same}" if _same else ""), ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[f"HGG-{_n}"] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)       # each trade states its size
# The twenty best accounts of round 3,450 of the same search (30 Dec 2026, the owner: "add these top 20 strategies of round 3,450 to paper trading in the premium
# strategies module"), high_grade_gold_r3450.py: HGG-61 is place 1 and HGG-80 place 20, with a state and a start of their own; changed versions of the same twenty
# ideas as HGG-41 to HGG-60. Chosen on 26 December 2024 - 24 December 2026 (+904% to +1,904% there) and not proven: 14 of the 20 lost money on 2024.
_HGG_R3450_IN = (
    ("Ichimoku cloud", "17 versions of 13 strategies (2 London breakout, 2 Weekday and hour, 2 MACD, 11 others)"),
    ("Breakout", "16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)"),
    ("DI cross with ADX", "16 versions of 11 strategies (2 Weekday and hour, 2 Structure scalp, 2 Bollinger squeeze break, 10 others)"),
    ("London breakout", "14 versions of 12 strategies (2 London breakout, 2 MACD, 10 others)"),
    ("Liquidity sweep", "13 versions of 10 strategies (2 Liquidity sweep, 2 London breakout, 2 MACD, 7 others)"),
    ("RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)"),
    ("New York 15-minute range", "15 versions of 11 strategies (2 Weekday and hour, 2 5-minute CCI, 2 Bollinger squeeze break, 9 others)"),
    ("Structure scalp", "14 versions of 12 strategies (2 Structure scalp, 2 London breakout, 10 others)"),
    ("Ichimoku 15-minute", "14 versions of 11 strategies (2 Previous-day wick zones, 2 Inside bar breakout, 2 MACD, 8 others)"),
    ("Momentum", "15 versions of 11 strategies (2 Previous-day wick zones, 2 Inside bar breakout, 2 London breakout, 9 others)"),
    ("MACD", "15 versions of 11 strategies (2 MACD, 2 Ichimoku five-check, 2 Inside bar breakout, 9 others)"),
    ("New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)"),
    ("Previous-day wick zones", "13 versions of 11 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 9 others)"),
    ("Bollinger squeeze", "17 versions of 12 strategies (2 Bollinger squeeze break, 2 MACD, 2 Previous-day wick zones, 11 others)"),
    ("London range", "13 versions of 11 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 9 others)"),
    ("1-hour MACD cross", "12 versions of 10 strategies (2 Previous-day wick zones, 2 RSI dip, 8 others)"),
    ("EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)"),
    ("15-minute range", "15 versions of 12 strategies (2 New York 5-minute range, 2 1-hour MACD cross, 2 Previous-day wick zones, 9 others)"),
    ("5-minute CCI", "15 versions of 12 strategies (2 Previous-day wick zones, 2 Bollinger squeeze break, 2 EMA 5/8/13 cross, 9 others)"),
    ("Fractal breakout", "11 versions of 9 strategies (2 Previous-day wick zones, 2 DI cross with ADX, 7 others)"),
)
HGG_R3450 = tuple(f"HGG-{_n}" for _n in range(61, 81))
for _n, (_lead, _in) in enumerate(_HGG_R3450_IN, 61):
    ACCOUNTS.append(_a(f"HGG-{_n}", HGG, f"High Grade Gold {_n}, {_lead}: {_in}", f"Gold swing search, #{_n - 60} of round 3,450", ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[f"HGG-{_n}"] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)        # each trade states its size
# The twenty best accounts of round 3,550 of the same search (31 Dec 2026, the owner: "add these top 20 strategies of round 3550 to paper trading in the premium
# strategies module"), high_grade_gold_r3550.py: HGG-81 is place 1 and HGG-100 place 20, with a state and a start of their own. HGG-82, HGG-91 and HGG-97 are the very
# same accounts as HGG-62, HGG-71 and HGG-77. Chosen on 26 December 2024 - 24 December 2026 (+924% to +2,252% there) and not proven: 15 of the 20 lost money on 2024.
_HGG_R3550_IN = (
    ("Ichimoku cloud", "17 versions of 13 strategies (2 Previous-day wick zones, 2 London breakout, 2 Liquidity sweep, 11 others)", ""),
    ("Breakout", "16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)", "HGG-62"),
    ("London breakout", "15 versions of 12 strategies (2 London breakout, 2 Structure scalp, 2 MACD, 9 others)", ""),
    ("DI cross with ADX", "16 versions of 11 strategies (2 Weekday and hour, 2 Structure scalp, 2 Bollinger squeeze break, 10 others)", ""),
    ("Liquidity sweep", "13 versions of 10 strategies (2 Liquidity sweep, 2 London breakout, 2 MACD, 7 others)", ""),
    ("RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)", ""),
    ("New York 15-minute range", "15 versions of 11 strategies (2 Weekday and hour, 2 5-minute CCI, 2 Bollinger squeeze break, 9 others)", ""),
    ("Structure scalp", "14 versions of 12 strategies (2 Structure scalp, 2 London breakout, 10 others)", ""),
    ("Ichimoku 15-minute", "14 versions of 11 strategies (2 Previous-day wick zones, 2 Inside bar breakout, 2 MACD, 8 others)", ""),
    ("Momentum", "15 versions of 11 strategies (2 Previous-day wick zones, 2 Inside bar breakout, 2 London breakout, 9 others)", ""),
    ("MACD", "15 versions of 11 strategies (2 MACD, 2 Ichimoku five-check, 2 Inside bar breakout, 9 others)", "HGG-71"),
    ("New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)", ""),
    ("Previous-day wick zones", "13 versions of 11 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 9 others)", ""),
    ("Bollinger squeeze", "17 versions of 12 strategies (2 Bollinger squeeze break, 2 MACD, 2 Previous-day wick zones, 11 others)", ""),
    ("London range", "13 versions of 11 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 9 others)", ""),
    ("1-hour MACD cross", "12 versions of 10 strategies (2 RSI dip, 2 Previous-day wick zones, 8 others)", ""),
    ("EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)", "HGG-77"),
    ("15-minute range", "15 versions of 12 strategies (2 New York 5-minute range, 2 1-hour MACD cross, 2 Previous-day wick zones, 9 others)", ""),
    ("5-minute CCI", "15 versions of 12 strategies (2 Previous-day wick zones, 2 Bollinger squeeze break, 2 EMA 5/8/13 cross, 9 others)", ""),
    ("Fractal breakout", "11 versions of 9 strategies (2 DI cross with ADX, 2 Previous-day wick zones, 7 others)", ""),
)
HGG_R3550 = tuple(f"HGG-{_n}" for _n in range(81, 101))
for _n, (_lead, _in, _same) in enumerate(_HGG_R3550_IN, 81):
    ACCOUNTS.append(_a(f"HGG-{_n}", HGG, f"High Grade Gold {_n}, {_lead}: {_in}",
                       f"Gold swing search, #{_n - 80} of round 3,550" + (f", the same account as {_same}" if _same else ""), ("XAUTUSD", "1x")))
    ACCOUNT_MONEY[f"HGG-{_n}"] = Money("global", "USD", margin=1.0, step=0.001, notional_pct=1.0)         # each trade states its size
# All 665 strategies taken from 592 YouTube videos about NIFTY options (26 Dec 2026, the owner: "complete the rules, after that add all the 665
# strategies to the Premium Strategies module, paper trading"), the package yt592. What a video leaves open is filled by fixed house rules, said
# with each strategy on the page. One lot (65) a leg on the recorded NIFTY option quotes, Rs 10 lakh an account; a leg is a trade of its own.
# None is proven. Shown on the tab "592 NIFTY videos".
YN = "yt592_videos"
from yt592.accounts import ROWS as _YN_ROWS  # noqa: E402

for _no, _name, _by, _kind in _YN_ROWS:
    ACCOUNTS.append(_a(f"YN-{_no}", YN, f"NIFTY options: {_name}", f"{_by} (YouTube)", ("NIFTY_OPT" if _kind == "buy" else "NIFTY_OPTS", "V0")))
# Stocks Intraday Top 10 (27 Dec 2026, the owner: "1,350  34,198%  take this round top 10 strategies, deploy this top 10 strategies for the paper trading"),
# stocks_top.py: the ten best accounts of round 1,350 of a search among share strategies that close inside the session. Each is one account of Rs 10 lakh
# that 40 versions share in order of priority on the 200 most traded NSE shares. No leverage: all open positions together are never worth more than the
# account. The best of about 1.4 crore versions on 19 December 2024 - 18 December 2026; on 2024 alone, which the search had not seen, all ten ended higher
# (+57% to +167%). Not proven: only the trades from their start on test them. A market key of their own, with a cycle group no pass of the share pools
# reads, because a job of its own works them out (cycle._run_stocks_top only takes its result over) and the pools' 5x intraday money is not theirs.
SIT = "stocks_intraday_top10"
MONEY["NSE5S"] = Money("stocks_top", margin=1.0, step=1, max_open=30, notional_pct=1.0)          # each trade states its own shares
LABEL["NSE5S"] = "NSE stocks 5m, no leverage"
_SIT_IN = (                                           # the strategy that leads each account; how many versions of how many strategies share it
    ("S05", "With the move after one hour", 40, 22),
    ("J10-04", "First 15-minute candle broken by the next", 40, 23),
    ("J07-02", "One-hour momentum", 40, 22),
    ("EC-02", "First candle on double volume", 40, 23),
    ("S09", "Break of yesterday's high or low", 40, 23),
    ("TW-01", "15-minute range breakout on volume", 40, 23),
    ("S06", "Against the first hour's move", 40, 23),
    ("J17-04", "Top mover back after a rest day", 40, 22),
    ("N14", "Stronger or weaker than NIFTY at 11:15", 40, 23),
    ("S03", "Against the opening gap", 40, 23),
)
for _n, (_lead, _words, _many, _kinds) in enumerate(_SIT_IN, 1):
    ACCOUNTS.append(_a(f"SIT-{_n:02d}", SIT, f"Stocks Intraday {_n}, {_words} ({_lead}) first: {_many} versions of {_kinds} strategies",
                       f"NSE intraday search, #{_n} of round 1,350", ("NSE5S", "round 1350")))
# Cupid Ltd (27 Dec 2026, the owner: "add these cupid strategies to paper trading"), cupid_share.py: the five rules of the Cupid share report's trading plan,
# on the one share. Each account puts its whole money in one position, long only, nothing borrowed; four hold for days, CUP-05 is out by 15:15. As tested on
# NSE's prices after costs: +1,703%, +899%, +5,909%, +210% and +70.6% (each over its own years: the page says which), and simply holding the share made
# more. Not proven: one share, looked at after it had risen. A market key and a cycle group of their own: no pass of the share pools runs them.
CUP = "cupid_share"
MONEY["CUPID"] = Money("cupid", margin=1.0, step=1, max_open=1, overnight=True, notional_pct=1.0)          # each trade states its own shares
LABEL["CUPID"] = "NSE: Cupid"
for _id, _words, _when in (
        ("CUP-01", "Above the 50-day average", "holds for months"), ("CUP-02", "Dip to the 21-day average", "holds up to 20 days"),
        ("CUP-03", "New 1-year high", "holds for months"), ("CUP-04", "Two-day panic, RSI(2) under 10", "holds a few days"),
        ("CUP-05", "First-hour breakout", "inside the day")):
    ACCOUNTS.append(_a(_id, CUP, f"Cupid {int(_id[-2:])}, {_words}: {_when}", "Cupid share report, 27 Dec 2026", ("CUPID", "v1")))
# 20 strongest shares (27 Dec 2026, the owner: "start the 20 strongest shares on paper from 1 January", "move this paper account to your server and show it in
# your app under Premium Strategies", in a tab of its own), strongest_shares.py: after the close of a month's last session the 20 shares with the biggest gain
# from 189 to 21 sessions ago, out of the 200 most traded companies of NSE and only those above their 200-day average; 1/20 of the money in each from the next
# session on. Delivery, nothing borrowed, no stop-loss. In the test on 2014 to 2024: +26.5% a year after costs, NIFTY 500 with dividends +16.0%, deepest fall
# 45.6%. Chosen after looking at old years, so not proven; first judgement on 31 December 2027. A market key and a cycle group of their own: no pass of the
# share pools runs it, because an evening job works it out (cycle._run_strongest only takes its result over).
STRONG = "strongest_shares"
MONEY["NSE20"] = Money("strongest", margin=1.0, step=1, max_open=30, overnight=True, notional_pct=1.0)          # each trade states its own shares
LABEL["NSE20"] = "NSE stocks, 1/20 each"
ACCOUNTS.append(_a("TOP20-01", STRONG, "20 strongest shares, new list once a month", "Momentum rule, tested on 2014 to 2024", ("NSE20", "v1")))
# NIFTY option-buying strategies from new YouTube videos (27 Dec 2026, the owner: "200 more NIFTY 50 option buying strategies, extract from YouTube, then
# add it to the Premium Strategies module for the paper trading", without a backtest), the package yt200. What a video leaves open is filled by fixed house
# rules, said with each strategy on the page. One lot (65) a trade (two or three where it is sold in parts) on the recorded NIFTY option quotes, Rs 10 lakh an account. None is proven or
# backtested. Shown on the tab "NIFTY option buying, new videos".
NB = "yt200_videos"
from yt200.accounts import ROWS as _NB_ROWS  # noqa: E402

for _no, _of, _name, _by, _kind in _NB_ROWS:
    ACCOUNTS.append(_a(_no, NB, f"NIFTY options: {_name}", f"{_by} (YouTube)", ("NIFTY_OPT", "V0")))
# Two hundred more bitcoin strategies from YouTube on Delta's BTCUSD perpetual (27 Dec 2026, the owner: "i want 200 more bitcoin trading strategies,
# extract from the youtube then add it to the premium strategy module for the paper trading"), the package btc200: videos none of the earlier sets had
# read. The whole account behind every trade, no leverage, results reinvested. Later that day: "for one create 10 optimized version strategies, do it
# for all the 200 strategies, then push all the strategies to the paper trading". The ten versions of each were chosen on 2017 to 2024 only; none is
# proven, only the trades from their start on test them. They are not listed here: their results stand in their strategy's account (field `versions`).
# Their own job runs all of them, btc200/desk.py, started by btc200/yv.sh every five minutes.
YV = "btc_youtube_200"
for _id, _rule, _tf, _name, _chan, _video in _YV_ROWS:
    ACCOUNTS.append(_a(_id, YV, _name, f"YouTube, {_chan}", ("BTCUSD", _tf)))
    ACCOUNT_MONEY[_id] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)
# BTC Futures Top 20, 2,000 rounds (29 Dec 2026, the owner: "add this strategies for paper trading in the premium strategies module, now only", about the
# table of the 20 best accounts of the bitcoin futures search after round 2,200), the package btc_fut20. The first ten of that table are BTG-01 to BTG-10
# above and are not added twice; these are #11 to #20. Each is one account that 24 to 36 versions of 31 chart rules share, no leverage, results reinvested.
# Chosen on 25 December 2024 - 24 December 2026; on 2017-2024, which the search had not seen, all twenty together made +41% in eight years, far less than
# bitcoin itself. Not proven, so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut20/desk.py, started
# by btf.sh.
BTF = "btc_futures_top20"
from btc_fut20.names import CHANNEL as _BTF_CH, NAMES as _BTF_NAMES, VARIANT as _BTF_V  # noqa: E402

for _sid, _name in _BTF_NAMES.items():
    ACCOUNTS.append(_a(_sid, BTF, _name, _BTF_CH[_sid], ("BTCUSD", _BTF_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 2,500 rounds (29 Dec 2026, the owner, on the table of the 20 best accounts after round 2,500 of the same search: "add this top 20 strategies
# to the paper trading now only"), the package btc_fut25: twenty accounts that 27 to 36 versions of 39 chart rules share, no leverage, results reinvested.
# None is one of BTG-01 to BTG-10 or BTF-11 to BTF-20, which are the table after round 2,200. Chosen on 25 December 2024 - 24 December 2026 and not proven,
# so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut25/desk.py, started by b25.sh.
BT25 = "btc_futures_r2500"
from btc_fut25.names import CHANNEL as _BT25_CH, NAMES as _BT25_NAMES, VARIANT as _BT25_V  # noqa: E402

for _sid, _name in _BT25_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT25, _name, _BT25_CH[_sid], ("BTCUSD", _BT25_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 2,750 rounds (30 Dec 2026, the owner: "now put the 2,757 rounds top 20 strategies for paper trading in the premium strategy module"), the
# package btc_fut27: the search keeps its full list of twenty every ten rounds, so these are the twenty of round 2,750; the first one has the same trades and
# result as the first of round 2,757. Twenty accounts that 27 to 36 versions of 35 chart rules share, no leverage, results reinvested; none is one of the
# accounts above. Chosen on 25 December 2024 - 24 December 2026 and not proven, so only the trades from their start on test them. A job of their own runs
# them every five minutes, btc_fut27/desk.py, started by b27.sh.
BT27 = "btc_futures_r2750"
from btc_fut27.names import CHANNEL as _BT27_CH, NAMES as _BT27_NAMES, VARIANT as _BT27_V  # noqa: E402

for _sid, _name in _BT27_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT27, _name, _BT27_CH[_sid], ("BTCUSD", _BT27_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 3,000 rounds (30 Dec 2026, the owner: "after completion add the 3000 rounds top 20 strategies for paper trading"), the package
# btc_fut30: twenty accounts that 30 to 36 versions of 30 chart rules share, no leverage, results reinvested. Chosen on 25 December 2024 - 24 December 2026 and not
# proven, so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut30/desk.py, started by b30.sh.
BT30 = "btc_futures_r3000"
from btc_fut30.names import CHANNEL as _BT30_CH, NAMES as _BT30_NAMES, VARIANT as _BT30_V  # noqa: E402

for _sid, _name in _BT30_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT30, _name, _BT30_CH[_sid], ("BTCUSD", _BT30_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 3,050 rounds (30 Dec 2026, the owner: "3,052 (now): put this round top 20 strategies to paper trading in the premium strategies module"), the package
# btc_fut305: twenty accounts that 19 to 36 versions of 39 chart rules share, no leverage, results reinvested. Chosen on 25 December 2024 - 24 December 2026 and not
# proven, so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut305/desk.py, started by b305.sh.
BT305 = "btc_futures_r3050"
from btc_fut305.names import CHANNEL as _BT305_CH, NAMES as _BT305_NAMES, VARIANT as _BT305_V  # noqa: E402

for _sid, _name in _BT305_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT305, _name, _BT305_CH[_sid], ("BTCUSD", _BT305_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 4,000 rounds (30 Dec 2026, the owner: "add these top 20 strategies of round 4000 to paper trading in the premium strategies module and push the page live"), the package
# btc_fut40: twenty accounts that 30 to 36 versions of 38 chart rules share, no leverage, results reinvested. Chosen on 25 December 2024 - 24 December 2026 and not
# proven, so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut40/desk.py, started by b40.sh.
BT40 = "btc_futures_r4000"
from btc_fut40.names import CHANNEL as _BT40_CH, NAMES as _BT40_NAMES, VARIANT as _BT40_V  # noqa: E402

for _sid, _name in _BT40_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT40, _name, _BT40_CH[_sid], ("BTCUSD", _BT40_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# BTC Futures, 4,250 rounds (30 Dec 2026, the owner: "add these top 20 strategies of round 4254 to paper trading in the premium strategies module and push the page live"), the package
# btc_fut425: twenty accounts that 26 to 36 versions of 31 chart rules share, no leverage, results reinvested. Chosen on 25 December 2024 - 24 December 2026 and not
# proven, so only the trades from their start on test them. A job of their own runs them every five minutes, btc_fut425/desk.py, started by b425.sh.
BT425 = "btc_futures_r4250"
from btc_fut425.names import CHANNEL as _BT425_CH, NAMES as _BT425_NAMES, VARIANT as _BT425_V  # noqa: E402

for _sid, _name in _BT425_NAMES.items():
    ACCOUNTS.append(_a(_sid, BT425, _name, _BT425_CH[_sid], ("BTCUSD", _BT425_V)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)     # each trade states its size
# The 84 bitcoin scalps of the study "45 winning days" (25 Dec 2026; the owner's ask of 30 Dec 2026 to put every backtested strategy on paper), the package
# btc_scalps: 83 rules from YouTube videos, freqtrade and the study's own list, each in the one version that won all of the 45 days from 10 November to
# 24 December 2026, and an averaging bot. Delta's BTCUSD perpetual, no leverage, results reinvested, Rs 10 lakh an account. Not proven: the versions were
# looked for among 1.54 crore after those days were over, none of the 83 made money over 2020, 2021, 2022, 2025 and 2026 up to 9 November together, and
# random entries searched the same way reach such a record too. Never re-tune them. A job of their own runs them every five minutes, btc_scalps/desk.py,
# started by scalps.sh.
B45 = "btc_scalps_45"
from btc_scalps.rows import ROWS as _B45_ROWS  # noqa: E402

for _sid, _tf, _name, _chan in _B45_ROWS:
    ACCOUNTS.append(_a(_sid, B45, _name, _chan, ("BTCUSD", _tf)))
    ACCOUNT_MONEY[_sid] = Money("global", "USD", margin=1.0, step=1e-6, notional_pct=1.0)
# NIFTY 50 option-buying SCALPS from new YouTube videos: ten, then 50 more (27 Dec 2026, the owner: "i want 10 nifty 50 option buying scalping strategies, extract from the
# YouTube videos, then add it to the Premium Strategies module", "backtesting is not required"), the package nscalp. One lot (65) a trade on the recorded
# NIFTY option quotes, Rs 10 lakh an account. No backtest was made, so nothing is known about them yet: only the trades from their start on test them.
NSC = "nifty_scalps10"
from nscalp.accounts import ROWS as _NSC_ROWS  # noqa: E402

for _no, _of, _name, _by, _kind in _NSC_ROWS:
    ACCOUNTS.append(_a(_no, NSC, f"NIFTY scalp: {_name}", f"{_by} (YouTube)", ("NIFTY_OPT", "V0")))
# Fifty gold option buyers on Delta (29 Dec 2026, the owner: "add the top 50 strategies for the paper trading and deploy the code now only"), the package
# gold_options50: the first fifty of the study "every day in profit", 25 lakh versions searched on 2023 and 2024. Each buys calls and puts inside gold's
# day, at most Rs 50,000 a trade, Rs 10 lakh an account. None is proven: the ten best all lost money on 2025 and on Delta's own prices of July to
# December 2026, which the search had not seen. Never re-tune them. Their own job runs them, gold_options50/desk.py, started by gold_options50/go50.sh
# every five minutes.
GOB = "gold_option_top50"
from gold_options50.names import ROWS as _GOB_ROWS  # noqa: E402

for _no, _line, _words in _GOB_ROWS:
    ACCOUNTS.append(_a(_no, GOB, f"Gold option buyer {int(_no[4:])}: {_words}", f"Gold option study of 28 Dec 2026, {_line}", ("XAUT_OPT", "V0")))
# Ten more gold option buyers (30 Dec 2026, the owner: "now put the 70th round top 10 strategies for paper trading in the premium strategy module"), the package
# gold_options70: the ten best of the same study after its round 70, 35 lakh versions searched on 2023 and 2024. The same limits: at most Rs 50,000 a trade,
# Rs 10 lakh an account. None is proven: on 2025, which the search had not seen, all ten lost money; on Delta's own prices of 24 July to 18 December 2026
# nine of the ten did. Never re-tune them. The fifty's program runs them in a job of their own, gold_options70/go70.sh, every five minutes.
GR70 = "gold_option_r70"
from gold_options70.names import ROWS as _GR70_ROWS  # noqa: E402

for _no, _line, _words in _GR70_ROWS:
    ACCOUNTS.append(_a(_no, GR70, f"Gold option buyer, round 70 no. {int(_no[5:])}: {_words}", f"Gold option study, round 70 of 30 Dec 2026, {_line}", ("XAUT_OPT", "V0")))
# Twenty more (30 Dec 2026, the owner: "add these top 20 strategies of round 246 to paper trading in the premium strategies module"), the package
# gold_options246: the 20 highest scores after round 246 of the same search, whose rounds 227 to 246 looked for big winning and small losing days (10% a day)
# on 2025 and 2026. The same limits: at most Rs 50,000 a trade, Rs 10 lakh an account. None is proven: what they made in 2025 and 2026 is fitted to the past.
# Never re-tune them. The fifty's program runs them in a job of their own, gold_options246/go246.sh, every five minutes.
GR246 = "gold_option_r246"
from gold_options246.names import ROWS as _GR246_ROWS  # noqa: E402

for _no, _line, _words in _GR246_ROWS:
    ACCOUNTS.append(_a(_no, GR246, f"Gold option buyer, round 246 no. {int(_no[6:])}: {_words}", f"Gold option study, round 246 of 30 Dec 2026, {_line}", ("XAUT_OPT", "V0")))
# Twenty more (31 Dec 2026, the owner: "add these top 20 strategies of round 266 to paper trading in the premium strategies module"), the package
# gold_options266: the 20 highest scores after round 266 of the same search and with the same goal as round 246's. All twenty versions are new, but eleven come
# from the same lines as round 246's, so the two sets will often trade alike. The same limits. None is proven. Never re-tune them. The fifty's program runs
# them in a job of their own, gold_options266/go266.sh, every five minutes.
GR266 = "gold_option_r266"
from gold_options266.names import ROWS as _GR266_ROWS  # noqa: E402

for _no, _line, _words in _GR266_ROWS:
    ACCOUNTS.append(_a(_no, GR266, f"Gold option buyer, round 266 no. {int(_no[6:])}: {_words}", f"Gold option study, round 266 of 30 Dec 2026, {_line}", ("XAUT_OPT", "V0")))
# NIFTY Scalps Top 50 (29 Dec 2026, the owner: "after completion, add the top 50 strategies for the paper trading and deploy the code now only"),
# nifty_scalps50.py: the best version of each of the 50 best among the 60 NIFTY scalps above, after a search of 50 rounds and about 1.5 crore versions on
# real 1-minute NIFTY option prices of January 2023 - December 2025. Its goal was a profit on every trading day: the best won 735 of 739 days. On August
# 2020 - December 2022, which the search had not seen, every one of them lost money. One or two lots (65 each) a trade, bought at the ask and sold at the
# bid of the recorded quotes, Rs 10 lakh an account. Not proven: only the trades from their start on test them. A market key and a cycle group of their
# own: no pass of the desk runs them, because a job of its own works them out (cycle._run_ns50 only takes its result over).
# Since 30 Dec 2026 all 60 (the owner, 29 Dec: "add this 60 strategies for paper trading in the premium strategy module"): NS50-51 .. NS50-60 are the best
# versions of the other ten, from their own start (settings.NS50B_START_T).
NS50 = "nifty_scalps50"
MONEY["NIFTY_S50"] = Money("nifty_scalps50", margin=1.0, lot=65, max_open=2)          # each trade states its own size
LABEL["NIFTY_S50"] = "Nifty options (recorded quotes)"
from nifty_scalps50_rows import ROWS as _NS50_ROWS  # noqa: E402

for _no, _of, _name, _by in _NS50_ROWS:
    ACCOUNTS.append(_a(_no, NS50, f"NIFTY scalp, best version of {_of}: {_name}", f"50-round NIFTY scalp search, #{int(_no[-2:])} ({_by}, YouTube)", ("NIFTY_S50", "R50")))
# Top Graded Strategies: NIFTY Scalping Round 50 (29 Dec 2026, the owner, with a picture of the table of the twenty: "add this strategies for the paper
# trading in the premium strategies module", "mention it as the top graded strategies nifty scalping round 50"), top_graded_scalps.py: the twenty highest
# returns of round 2,000 of the NIFTY option search that R2K-01 .. R2K-10 come from, in the order of the owner's table. Option buying on the nearest
# weekly expiry, same-day trades, the whole account in every trade (TGR-08 and TGR-17: 75%, TGR-13: 50%), whole lots, profit reinvested, Rs 10 lakh an
# account. The search kept the most profitable of 60 million versions on 24 Dec 2024 - 24 Dec 2026 (+180,410% to +328,061%); on the years it had not seen,
# 3 Aug 2020 - 23 Dec 2024, 19 of the 20 lost 97.5% to 99.9%; TGR-16 made +141.8% and still lost in three of those five years. Not proven: only the trades
# from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_tgs only takes its result over).
TGS = "top_graded_scalps"
MONEY["NIFTY_TGS"] = Money("top_graded_scalps", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_TGS"] = "Nifty options (recorded quotes)"
from top_graded_scalps_rows import ROWS as _TGS_ROWS  # noqa: E402

for _no, _place, _name, _ret in _TGS_ROWS:
    ACCOUNTS.append(_a(_no, TGS, f"NIFTY option buying, {_name}", f"NIFTY 2,000-round search, #{_place} of its last round ({_ret} on the two years it was chosen on; not proven)",
                       ("NIFTY_TGS", "R2000")))
# NIFTY Scalps, round 100 (30 Dec 2026, the owner, with a picture of the table of the ten: "now put this strategies for paper trading in the premium strategy
# module"), nifty_scalps100.py: the ten best versions, one a strategy, of the 60 NIFTY scalps above after 100 rounds of the search that NS50-01 .. NS50-60
# come from (about 3 crore versions, real 1-minute NIFTY option prices of January 2023 - December 2025, goal: a profit on every trading day). The best won
# 735 of 739 days. On the years it had not seen all ten lost money in August 2020 - December 2022 and eight of the ten in 2026. One or two lots (65 each) a
# trade, bought at the ask and sold at the bid of the recorded quotes, Rs 1 lakh an account as in the owner's table. Three play the same versions as accounts
# of round 50 (NS50-01, NS50-05, NS50-06). Not proven: only the trades from their start on test them. A market key and a cycle group of their own: no pass of
# the desk runs them, because a job of its own works them out (cycle._run_ns100 only takes its result over).
NS100 = "nifty_scalps100"
MONEY["NIFTY_S100"] = Money("nifty_scalps100", margin=1.0, lot=65, max_open=2)          # each trade states its own size
LABEL["NIFTY_S100"] = "Nifty options (recorded quotes)"
from nifty_scalps100_rows import ROWS as _NS100_ROWS  # noqa: E402

for _no, _of, _name, _by, _same in _NS100_ROWS:
    ACCOUNTS.append(_a(_no, NS100, f"NIFTY scalp, best version of {_of} after round 100: {_name}",
                       f"100-round NIFTY scalp search, #{int(_no[-2:])} ({_by}, YouTube)" + (f", the same version as {_same}" if _same else ""), ("NIFTY_S100", "R100")))
    ACCOUNT_CAPITAL[_no] = 100_000.0
# Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying (29 Dec 2026, the owner: "for the 2,500th round top 20 strategies add it to the paper trading,
# mention it like top grade 20 strategies of 2500 rounds nifty 50 option buying, to the premium strategy module"), top_grade_2500.py: the twenty highest returns of
# round 2,500 of the NIFTY option search, in that order. Seventeen are the very same rules as TGR-01 .. TGR-17 above (the top twenty of round 2,000) and make the
# same trades; R2500-12, R2500-18 and R2500-20 are new versions. Option buying on the nearest weekly expiry, same-day trades, the whole account in every trade (R2500-08 and
# R2500-19: 75%, R2500-14: 50%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept the most profitable of 75 million versions on
# 24 Dec 2024 - 24 Dec 2026 (+186,868% to +328,061%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 16 of the 17 lost 97.5% to 99.9%; R2500-17 made +141.8%
# and still lost in three of those five years; the three new ones were never tried there. Not proven: only the trades from their start on test them. A market
# key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out (cycle._run_r25 only takes its result over).
R25 = "top_grade_2500"
MONEY["NIFTY_R25"] = Money("top_grade_2500", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R25"] = "Nifty options (recorded quotes)"
from top_grade_2500_rows import ROWS as _R25_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R25_ROWS:
    ACCOUNTS.append(_a(_no, R25, f"NIFTY option buying, {_name}", f"NIFTY option search, round 2,500, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R25", "R2500")))
# Top Grade 20 Strategies of 2,750 Rounds: NIFTY 50 Option Buying (the owner, 30 Dec 2026: "now put the 2,750 rounds top 20 strategies for paper trading in the premium strategy module"),
# top_grade_2750.py: the twenty highest returns of round 2,750 of the NIFTY option search, in that order. Nineteen are the very same rules as in the top twenty of
# round 2,500 above (sixteen of these also as in that of round 2,000) and make the same trades; R2750-01 is a new version. Option buying on the nearest weekly
# expiry, same-day trades, the whole account in every trade (R2750-09 and R2750-19: 75%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept the most
# profitable of 82.5 million versions on 24 Dec 2024 - 24 Dec 2026 (+186,868% to +337,723%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 15 of the 16
# tried there lost 97.5% to 99.9%; R2750-17 made +141.8% and still lost in three of those five years; the other four were never tried there. Not proven: only the trades
# from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_r27 only takes its result over).
R27 = "top_grade_2750"
MONEY["NIFTY_R27"] = Money("top_grade_2750", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R27"] = "Nifty options (recorded quotes)"
from top_grade_2750_rows import ROWS as _R27_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R27_ROWS:
    ACCOUNTS.append(_a(_no, R27, f"NIFTY option buying, {_name}", f"NIFTY option search, round 2,750, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R27", "R2750")))
# Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying (the owner, 30 Dec 2026: "add the latest round top 20 strategies to the paper trading in the premium strategies module, name the tab as the top grade strategies and mention the round number"),
# top_grade_2850.py: the twenty highest returns of round 2,850 of the NIFTY option search, in that order. Nineteen are the very same rules as in the top twenty of
# round 2,750 above (sixteen of these also as in that of round 2,000) and make the same trades; R2850-05 is a new version. Option buying on the nearest weekly
# expiry, same-day trades, the whole account in every trade (R2850-10 and R2850-20: 75%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept the most
# profitable of 85.5 million versions on 24 Dec 2024 - 24 Dec 2026 (+188,210% to +337,723%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 15 of the 16
# tried there lost 97.5% to 99.9%; R2850-18 made +141.8% and still lost in three of those five years; the other four were never tried there. Not proven: only the trades
# from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_r28 only takes its result over).
R28 = "top_grade_2850"
MONEY["NIFTY_R28"] = Money("top_grade_2850", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R28"] = "Nifty options (recorded quotes)"
from top_grade_2850_rows import ROWS as _R28_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R28_ROWS:
    ACCOUNTS.append(_a(_no, R28, f"NIFTY option buying, {_name}", f"NIFTY option search, round 2,850, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R28", "R2850")))
# Top Grade 20 Strategies of 3,000 Rounds: NIFTY 50 Option Buying (the owner, 30 Dec 2026: "add 3000 rounds top 20 strategies to paper trading in the premium strategies module and deploy the code"),
# top_grade_3000.py: the twenty highest returns of round 3,000 of the NIFTY option search, in that order. Eighteen are the very same rules as in the top twenty of
# round 2,850 above (sixteen of these also as in that of round 2,000) and make the same trades; R3000-01 and R3000-02 are new versions. Option buying on the nearest
# weekly expiry, same-day trades, the whole account in every trade (R3000-10 and R3000-20: 75%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept
# the most profitable of 90 million versions on 24 Dec 2024 - 24 Dec 2026 (+188,210% to +345,744%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 15 of the
# 16 tried there lost 97.5% to 99.9%; R3000-18 made +141.8% and still lost in three of those five years; the other four were never tried there. Not proven: only the
# trades from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_r30 only takes its result over).
R30 = "top_grade_3000"
MONEY["NIFTY_R30"] = Money("top_grade_3000", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R30"] = "Nifty options (recorded quotes)"
from top_grade_3000_rows import ROWS as _R30_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R30_ROWS:
    ACCOUNTS.append(_a(_no, R30, f"NIFTY option buying, {_name}", f"NIFTY option search, round 3,000, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R30", "R3000")))
# NIFTY Scalps, round 270 (30 Dec 2026, the owner: "add these top 20 strategies of round 270 to paper trading in the premium strategies module"),
# nifty_scalps270.py: the best versions of twenty of the 60 NIFTY scalps above after round 270 of the search with the goal of +10% on every trading day (real
# 1-minute NIFTY option prices, 18 Dec 2024 - 17 Dec 2026). Rs 1 lakh an account; a trade uses 50 or 75% of the money (up to 27 lots, no borrowed money); the day
# stops at +10% and at a loss of 3 to 5%. On the 329 days they were chosen by the best made +1.6% a day; on the 164 days kept apart ALL TWENTY LOST. Not proven:
# only the trades from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them
# out (cycle._run_ns270 only takes its result over).
NS270 = "nifty_scalps270"
MONEY["NIFTY_S270"] = Money("nifty_scalps270", margin=1.0, lot=65, max_open=2)          # each trade states its own size
LABEL["NIFTY_S270"] = "Nifty options (recorded quotes)"
from nifty_scalps270_rows import ROWS as _NS270_ROWS  # noqa: E402

for _no, _of, _name, _by, _share, _loss in _NS270_ROWS:
    ACCOUNTS.append(_a(_no, NS270, f"NIFTY scalp, +10% a day, best version of {_of} after round 270: {_name}",
                       f"+10% a day NIFTY scalp search, #{int(_no[-2:])} ({_by}, YouTube), {_share}% of the money a trade", ("NIFTY_S270", "R270")))
    ACCOUNT_CAPITAL[_no] = 100_000.0
# Top Grade 20 Strategies of 4,000 Rounds: NIFTY 50 Option Buying (the owner, 30 Dec 2026: "add these top 20 strategies of round 4000 to paper trading in the premium strategies module and push the page live"),
# top_grade_4000.py: the twenty highest returns of round 4,000 of the NIFTY option search, in that order. Eighteen are the very same rules as in the top twenty of
# round 3,000 above (fifteen of these also as in that of round 2,000) and make the same trades; R4000-01 and R4000-12 are new versions. Option buying on the nearest
# weekly expiry, same-day trades, the whole account in every trade (R4000-10 and R4000-20: 75%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept
# the most profitable of 120 million versions on 24 Dec 2024 - 24 Dec 2026 (+188,210% to +357,194%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 14 of the
# 15 tried there lost 97.5% to 99.9%; R4000-18 made +141.8% and still lost in three of those five years; the other five were never tried there. Not proven: only the
# trades from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_r40 only takes its result over).
R40 = "top_grade_4000"
MONEY["NIFTY_R40"] = Money("top_grade_4000", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R40"] = "Nifty options (recorded quotes)"
from top_grade_4000_rows import ROWS as _R40_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R40_ROWS:
    ACCOUNTS.append(_a(_no, R40, f"NIFTY option buying, {_name}", f"NIFTY option search, round 4,000, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R40", "R4000")))
# Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying (the owner, 30 Dec 2026: "add these top 20 strategies of round 4,161 to paper trading in the premium strategies module and push the page live"),
# top_grade_4161.py: the twenty highest returns of round 4,161 of the NIFTY option search, in that order. Nineteen are the very same rules as in the top twenty of
# round 4,000 above (fifteen of these also as in that of round 2,000) and make the same trades; R4161-01 is a new version, with other exits. Option buying on the nearest
# weekly expiry, same-day trades, the whole account in every trade (R4161-10 and R4161-20: 75%), whole lots, profit reinvested, Rs 10 lakh an account. The search kept
# the most profitable of 125 million versions on 24 Dec 2024 - 24 Dec 2026 (+188,210% to +359,461%); on the years it had not seen, 3 Aug 2020 - 23 Dec 2024, 14 of the
# 15 tried there lost 97.5% to 99.9%; R4161-18 made +141.8% and still lost in three of those five years; the other five were never tried there. Not proven: only the
# trades from their start on test them. A market key and a cycle group of their own: no pass of the desk runs them, because a job of its own works them out
# (cycle._run_r41 only takes its result over).
R41 = "top_grade_4161"
MONEY["NIFTY_R41"] = Money("top_grade_4161", risk_pct=0.0, margin=1.0, lot=65, max_open=1)          # each trade states its own lots
LABEL["NIFTY_R41"] = "Nifty options (recorded quotes)"
from top_grade_4161_rows import ROWS as _R41_ROWS  # noqa: E402

for _no, _place, _name, _ret, _same in _R41_ROWS:
    ACCOUNTS.append(_a(_no, R41, f"NIFTY option buying, {_name}", f"NIFTY option search, round 4,161, #{_place} ({_ret} on the two years it was chosen on; not proven" + (f"; the same rule as {_same})" if _same else ")"),
                       ("NIFTY_R41", "R4161")))
# NIFTY Scalps, the rounds after 270 (31 Dec 2026, the owner: "add these top 20 strategies of round 290 to paper trading in the premium strategies module"),
# nifty_scalps_rounds.py: the best versions of twenty of the 60 NIFTY scalps above after a later round of the search for +10% a day, Rs 1 lakh an account, 50 to
# 100% of the money in a trade (up to 27 lots, no borrowed money), the day stops at +10% and at the version's own loss limit. Not proven: on the 164 days kept
# apart all twenty of round 290 lost. A round is one list in nifty_scalps_rounds_rows.py with its own start and its own source, and all rounds share one market
# key and one cycle group: no pass of the desk runs them, because one job of their own works them out (cycle._run_nsr only takes its result over).
from nifty_scalps_rounds import MARKET as _NSR_MARKET, NAME as NSR, SETS as _NSR_SETS, START as NSR_START  # noqa: E402

MONEY[_NSR_MARKET] = Money(NSR, margin=1.0, lot=65, max_open=2)          # each trade states its own size
LABEL[_NSR_MARKET] = "Nifty options (recorded quotes)"
for _round, _when, _rows in _NSR_SETS:
    for _no, _of, _name, _by, _share, _loss, _same in _rows:
        ACCOUNTS.append(_a(_no, f"nifty_scalps{_round}", f"NIFTY scalp, +10% a day, best version of {_of} after round {_round}: {_name}",
                           f"+10% a day NIFTY scalp search, #{int(_no[-2:])} ({_by}, YouTube), {_share}% of the money a trade" + (f", the same version as {_same}" if _same else ""),
                           (_NSR_MARKET, f"R{_round}")))
        ACCOUNT_CAPITAL[_no] = 100_000.0
# Rounds 1000 and 1900 of the 2,000-round NIFTY option search (29 Dec 2026, the owner: "at 1000 rounds top 20 strategies and 1900 rounds top 20 strategies
# into paper trading in the premium strategies module"), nifty_rounds.py: the twenty highest-return strategies after each of the two rounds, on real 1-minute
# NIFTY option prices of 24 Dec 2024 - 24 Dec 2026. Option buying, same-day trades, all, three quarters or half of the account in a trade as in the
# backtest, profits reinvested, Rs 10 lakh an account. Ten strategies are in both lists; round 1,900's first ten are also R2K-01 .. R2K-10. Not proven: 24
# of the 25 that were tried on August 2020 - December 2024, which the search had not seen, lost nearly the whole account. Never re-tune them. A market key and a cycle group of their own:
# no pass of the desk runs them, because a job of its own works them out (cycle._run_rounds only takes its result over).
R1000, R1900 = "nifty_round1000", "nifty_round1900"
MONEY["NIFTY_RND"] = Money("nifty_rounds", margin=1.0, lot=65, max_open=2)          # each trade states its own size
LABEL["NIFTY_RND"] = "Nifty options (recorded quotes)"
from nifty_rounds_rows import ROWS as _NR_ROWS  # noqa: E402

for _no, _words, _from in _NR_ROWS:
    ACCOUNTS.append(_a(_no, R1000 if _no < "R1900" else R1900, _words, f"2,000-round NIFTY option search, #{int(_no[-2:])} after round {'1,000' if _no < 'R1900' else '1,900'}, from: {_from}",
                       ("NIFTY_RND", _no[:5])))
# The last 14 NIFTY weekly-option strategies of the 75 as YouTube videos teach them (30 Dec 2026, the owner: "if any strategies are not added add those also to the
# premium strategies module for the paper trading"), nifty_rest.py: of the 30 rules of that study (NV above) without an account, two make the trades of NV-088-1 and
# NV-090-1, fourteen are in the 592-video set (YN), these are the rest. On real 1-minute NIFTY option prices, 23 Dec 2024 - 17 Dec 2026, ALL 14 LOST: none is proven,
# never re-tune them. One lot (65) an order as in the study, Rs 10 lakh an account; positions may be held for days. A cycle group of their own: no pass of the desk runs
# them, because a job of its own works them out (cycle._run_rest only takes its result over).
NVR = "nifty_videos_rest"
MONEY["NIFTY_NVR"] = Money("nifty_rest", margin=1.0, lot=65, max_open=40, overnight=True)          # bought: the premium is paid in full; each trade states its own lots
MONEY["NIFTY_NVRS"] = Money("nifty_rest", margin=20.0, lot=65, max_open=2, overnight=True)          # sold: each trade states the money it blocks
LABEL["NIFTY_NVR"], LABEL["NIFTY_NVRS"] = "Nifty options (recorded quotes)", "Nifty options sold (recorded quotes)"
from nifty_rest_rows import ROWS as _NVR_ROWS  # noqa: E402

for _no, _kind, _by, _words in _NVR_ROWS:
    ACCOUNTS.append(_a(f"NV-{_no}", NVR, f"NIFTY options: {_words}", f"{_by} (YouTube), as taught", ("NIFTY_NVR" if _kind == "buys" else "NIFTY_NVRS", "V0")))
# Bitcoin options from YouTube, as taught (1 Jan 2027, part of the owner's ask of 30 Dec 2026 to bring every backtested set onto paper in Premium
# Strategies), btc_yt_opts.py: the option strategies of the study of 142 YouTube videos on Bitcoin trading, V000 only, on Delta's recorded quotes. Rs 10
# lakh each, options on as much Bitcoin as the money would buy, no leverage, results carried forward. In the study (25 December 2024 - 24 December 2026, real
# one-minute option prices, all fees) eleven of the thirteen lost money, so nothing is proven: only the trades from their start on count. Never re-tune
# them. The fourteenth option strategy of that study, A051-1, is DXB-05. The perpetual strategies of the same study are BYT.
BYO = "btc_youtube_options"
from btc_yt_opts_rows import ROWS as _BYO_ROWS  # noqa: E402

for _sid, _row in _BYO_ROWS.items():
    ACCOUNTS.append(_a(_sid, BYO, _row["name"], f"Bitcoin options from YouTube, as taught: {_row['video'][0]}", ("BTC_OPT", _sid.split("-", 1)[1])))
    ACCOUNT_MONEY[_sid] = Money("options", "USD", margin=0.001, step=1.0, overnight=True)     # each trade states its contracts and what they block
# Momentum in the NIFTY 500 (1 Jan 2027, the owner: "extract the strategies properly and backtest it", "yes, put all four strategies on paper"), the five strategies of
# one YouTube video, momentum_nifty500.py: after the close of a month's last session a list out of NSE's official NIFTY 500 by monthly RSI, average gain over 2 weeks
# to 6 months and the 52-week high; equal parts from the next session on. Delivery, nothing borrowed, no stop-loss. In the test on 2017 to 2026: +17.7% to +21.3% a
# year after costs, NIFTY 500 with dividends +14.2%, deepest falls 34% to 64%. None proven; first judgement on 31 December 2027. A market key and a cycle group of
# their own: no pass of the share pools runs them, because an evening job works them out (cycle._run_momentum5 only takes its result over).
MOM5 = "momentum_nifty500"
MONEY["N500M"] = Money("momentum5", margin=1.0, step=1, max_open=300, overnight=True, notional_pct=1.0)          # each trade states its own shares
LABEL["N500M"] = "NSE stocks, NIFTY 500, equal parts"
for _i, _n in (("M500-01", "RSI only"), ("M500-02", "strongest 10"), ("M500-03", "strongest 10 + RSI"), ("M500-04", "full system"), ("M500-05", "full system, held longer")):
    ACCOUNTS.append(_a(_i, MOM5, f"Momentum NIFTY 500: {_n}", "Saketh Ramakrishna, YouTube, tested on 2017 to 2026", ("N500M", "v1")))
BY_ID = {a.id: a for a in ACCOUNTS}


# The index strategies' trades priced on the real option (ix_options, 27 Dec 2026): never a book of its own, only the money rule
# and the name of the option records written beside each index record.
for _u, _lot, _word in (("NIFTY", 65, "Nifty"), ("NIFTY_D", 65, "Nifty"), ("BANKNIFTY", 30, "Bank Nifty")):
    MONEY[_u + "_IXO"] = Money("index", margin=1.0, lot=_lot, max_open=2)
    LABEL[_u + "_IXO"] = f"{_word} options (recorded quotes)"


def books_in(group: str) -> list[tuple[Account, str, str]]:
    """(account, market, variant) of every book a cycle group runs."""
    return [(a, mk, v) for a in ACCOUNTS for mk, v in a.books if MONEY[mk].group == group]
