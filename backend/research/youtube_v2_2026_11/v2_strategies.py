"""The Version 2 strategies (the owner's 100-channel list, 29 Nov 2026; batch 1 = channels 1-25): one record per coded
strategy, added to the 11-channel registry (yc_strategies) so the Premium paper desk runs them with the same engine,
fills, costs and forced exits as every other YouTube book. Each record's rules are its card (cards/<video>.txt: E =
stated in the video, A = our assumption so the rule can run); v2_spec.py lists every video read and every strategy,
coded or not, with its reason. Not backtested (the owner's instruction, 29 Nov 2026): the desk paper-trades them on
real data from settings.YC6_START_T.

    import v2_strategies   # registers the records; yc_run.run(sid, market, m, cache) then works for them
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
for _p in (HERE, R / "youtube_shortlist_2026_11", R / "youtube_intraday4_2026_11", R / "youtube_channels20_2026_11",
           R / "youtube_channels11_2026_11", R / "youtube_top20_2026_11", R / "booming_bulls_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401  (sets the shared import paths first)

import yc_strategies as YS  # noqa: E402
from yc_strategies import FREE, ONE, YC  # noqa: E402
from yt_engine import Limits  # noqa: E402

import v2_gold as G  # noqa: E402
import v2_india as N  # noqa: E402
import v2_opt as OP  # noqa: E402

SOURCE = "youtube_v2"
STUDY = "youtube_v2_2026_11"
A = "assumptions"
L2, L3, L4 = Limits(2, False, False), Limits(3, False, False), Limits(4, False, False)
IX = ("NIFTY", "BANKNIFTY")
IN_X = ("ist", 15 * 60 + 9)          # Indian intraday: out at 15:10 (the desk's equity cutoff)
OPT_1455 = ("ist", 14 * 60 + 54)     # out at 14:55 (Optionables' exit)


@dataclass
class V2(YC):
    """A YC record whose channel, video and app module come from its card."""
    video: str = ""
    chan: str = ""
    module: str = ""

    @property
    def channel(self) -> str:
        return self.chan

    @property
    def channel_name(self) -> str:
        return self.chan


def _r(sid, name, fn, ex, markets, tfs, limits, chan, video, module, **kw):
    kw.setdefault("readiness", A)
    return V2(sid, name, fn, ex, markets, tfs, limits, chan=chan, video=video, module=module, **kw)


SELL_BOOK: set = set()             # option books that SELL: their desk book market is NIFTY_OPTS (SPAN-like margin)


def _o(sid, name, chan, video, module, tfs=(1,), limits=FREE, clock=IN_X, market="NIFTY_OPT"):
    """An option book: its rules run on the NIFTY_OPT contract markets; a selling book's account holds it as
    NIFTY_OPTS (the desk's runner maps that book market back to NIFTY_OPT for the rules)."""
    fn, ex = OP.FNS[sid]
    if market == "NIFTY_OPTS":
        SELL_BOOK.add(sid)
    return _r(sid, name, fn, ex, ("NIFTY_OPT",), tfs, limits, chan, video, module, clock=clock)


EL, DE, PS, CF, TW = "Elearnmarkets", "Definedge", "Power of Stocks", "Trading Cafe India", "Trade With Trend"
PC, BJ, IH, GT = "Pivot Call", "Bharat Jhunjhunwala", "Intraday Hunter", "Ghanshyam Tech"
CH, NM, OPN, AT = "Trading Chanakya", "Nitin Murarka", "Optionables", "AlgoTest"
SM, QI, MC = "Stockmock", "QuantInsti", "Marketcalls"
IDX, STK, SWG, GLD, OBUY, OSELL = "index-intraday", "intraday-stocks", "premium-strategies", "gold-desk", "options", \
    "prelive-selling"

_NEW = [
    # ── NIFTY / BANKNIFTY index points ──
    _r("EL2-01", "Daily-close trend, continuation through the previous day's high (low) after two closes, half at 1R, "
       "rest at 2R (3-minute)", N.el201, N.el201_x, IX, (3,), ONE, EL, "2VQc7HwgS7M", IDX, clock=IN_X),
    _r("EL2-02", "A one-sided first hour, a range of at least two hours, the range's breakout in the move's direction, 2R "
       "(3-minute)", N.el202, N.el202_x, IX, (3,), ONE, EL, "2VQc7HwgS7M", IDX, clock=IN_X),
    _r("DE2-04", "RSI divergence at the 1.27-1.618 extension, an engulfing or hammer candle broken, 1:2 (60-minute, up to "
       "2 sessions)", N.de204, N.de204_x, IX, (60,), L2, DE, "YZZUvc2N2nQ", IDX, overnight=True),
    _r("PS2-01", "RSI 70/40: an M top after RSI above 70 (W bottom below 40), its turning candle broken, 20-50 point stop, "
       "out at RSI 40 (70)", N.ps201, N.ps201_x, IX, (5,), L3, PS, "EHHj-KKTlME", IDX, clock=IN_X),
    _r("PS2-02", "Daily and last-5-days hourly support / resistance, a 5-minute W (M) there, its middle broken, 2R",
       N.ps202, N.ps202_x, IX, (5, 60, 1440), ONE, PS, "4fXJRcCfWqA", IDX, clock=IN_X),
    _r("PC2-01", "Wide first-hour initial balance on a sideways day: fade its high (low) on a rejection candle, 2R",
       N.pc201, N.pc201_x, IX, (5,), L2, PC, "nAdvQh4jN5Y", IDX, clock=IN_X),
    _r("PC2-02", "Counter bull trap (1-minute, short only): a falling 20 MA, a green candle above it, a strong red candle "
       "closing below that candle's close, 2R", N.pc202, N.pc202_x, IX, (1,), L4, PC, "QT4hhXlTHQw", IDX, clock=IN_X),
    _r("PC2-03", "Pivot to pivot: a 5-minute close through a floor-pivot level (the whole CPR), the next level as target",
       N.pc203, N.pc203_x, IX, (5,), L2, PC, "xKSMZwMer6Y", IDX, clock=IN_X),
    _r("BJ2-02", "Parabolic SAR flip with the SMA 20/40 cross and price above both, half at 2R, rest on the SAR flip "
       "(15-minute)", N.bj202, N.bj202_x, IX, (15,), L2, BJ, "cliiA1xODM4", IDX, clock=IN_X),
    _r("GT2-01", "A gap over 1%, 45 minutes inside the first 15-minute candle, a 5-minute close beyond it, target its size",
       N.gt201, N.gt201_x, IX, (5,), ONE, GT, "69_GrhuRuAg", IDX, clock=IN_X),
    _r("GT2-02", "After 4 falling sessions and a 0.5% gap down, the early 15-minute inside candle broken upward, 2R",
       N.gt202, N.gt202_x, IX, (15,), ONE, GT, "JSEjmObICFQ", IDX, clock=IN_X),
    _r("CH2-02", "1-hour RSI zone (RSI vs its 21 smoothing) + 5-minute RSI back across its smoothing from 25 (75), 2R",
       N.ch202, N.ch202_x, IX, (5, 60), L2, CH, "k9HmCHvgS-w", IDX, clock=IN_X),
    _r("MC2-01", "Donchian (20) breakout from 9:30, at most 3 signals a day, 50-point stop, 100-point target (5-minute)",
       N.mc201, N.mc201_x, IX, (5,), L3, MC, "2-d0hS4LGuU", IDX, clock=IN_X, reverse=True),
    _r("MC2-02", "Hull (36) of RSI (14): long while it rises, reverse to short when it falls (60-minute, always in)",
       N.mc202, N.mc202_x, IX, (60,), FREE, MC, "gOOVPa84eJk", IDX, overnight=True, reverse=True),
    # ── NSE stocks, intraday (5- and 15-minute pools) ──
    _r("TW2-03", "Ichimoku Kumo breakout on rising volume with Tenkan, Kijun and Chikou agreeing; out on Chikou, then on "
       "Tenkan-Kijun (5-minute, long)", N.tw203, N.tw203_x, ("NSE5",), (5,), ONE, TW, "xzR6bwNgb18", STK, clock=IN_X),
    _r("BJ2-01", "RSI (9) above 70 over the 50 EMA, a tight consolidation broken on a momentum candle, 2R (15-minute; "
       "shorts mirror)", N.bj201, N.bj201_x, ("NSE15",), (15,), ONE, BJ, "5FiDE8Yt9hw", STK, clock=IN_X),
    _r("IH2-01", "Supertrend (13, 2) and (10, 4) turning together on the VWAP's side, the signal candle broken, 2R; a "
       "second trade only after a stop (5-minute)", N.ih201, N.ih201_x, ("NSE5",), (5,), Limits(2, True, True), IH,
       "FiAkzCtIjP8", STK, clock=IN_X),
    _r("CH2-01", "Daily RSI above its average; after three lower 15-minute highs buy the break of a candle's high, 3R",
       N.ch201, N.ch201_x, ("NSE15",), (15,), ONE, CH, "a1rgE4_lmWo", STK, clock=IN_X),
    # ── NSE stocks, daily (long only, overnight) ──
    _r("DE2-02", "BB (20, 2 EMA) all bands rising with the 1.5-band, a high above the upper band; out under the lower "
       "1.5-band on lows (daily)", N.de202, N.de202_x, ("NSED",), (1,), FREE, DE, "QMZ_C1qIwaw", SWG),
    _r("DE2-03", "Weekly BB (50, 1.65): all bands rising, a high above the upper band; out under the lower band on lows",
       N.de203, N.de203_x, ("NSED",), (1,), FREE, DE, "QMZ_C1qIwaw", SWG),
    _r("DE2-05", "Donchian (20) rising upper band touched, MACD above zero and its signal; out at the 20-day low (daily)",
       N.de205, N.de205_x, ("NSED",), (1,), FREE, DE, "JFNkoBNUb-Q", SWG),
    _r("TW2-01", "Heikin Ashi pullback on narrow candles, Stochastic (15, 3, 3) below 30, above the 100-day SMA (daily)",
       N.tw201, N.tw201_x, ("NSED",), (1,), FREE, TW, "H0XAVFBdbzw", SWG),
    # ── gold (Delta Exchange XAUTUSD) ──
    _r("TW2-02", "Gold: daily Heikin Ashi uptrend, a narrow 60-minute pullback with Stochastic below 30, out on a wide "
       "red candle", G.tw202, G.tw202_x, ("XAUUSD",), (60,), FREE, TW, "FtxgOtPYqVA", GLD, overnight=True),
    _r("BJ2-03", "Gold: 1-hour structure, a 15-minute FVG retest, a 5-minute inverse FVG closed through, 2R",
       G.bj203, G.bj203_x, ("XAUUSD",), (5, 15, 60), ONE, BJ, "9qqcKUL-7bU", GLD),
    # ── NIFTY options bought (real recorded premiums) ──
    _o("CF2-02", "Gap day: the first 5-minute candle's level broken and retested, the ATM option bought toward the gap "
       "fill (real NIFTY premiums)", CF, "-m4Has9Ot84", OBUY, limits=ONE),
    _o("CF2-03", "New day high (low) and an inside candle broken: the ATM call (put) bought, out 8 points beyond the "
       "breakout candle or on a 5-minute close against it (real premiums)", CF, "jzKxSJglY8c", OBUY, limits=ONE),
    _o("NM2-01", "PCR above 1.5 (below 0.70): the ATM call (put) bought at its own VWAP after a pullback, 25% stop, half "
       "at 1:1, rest at 1:3 (real premiums)", NM, "z10Eda903Ck", OBUY, limits=ONE),
    # ── NIFTY options sold (real recorded premiums; market NIFTY_OPTS) ──
    _o("DE2-01", "ATM straddle sold on a combined-premium Point & Figure double-bottom sell below its VWAP; out above the "
       "VWAP or at the P&F stop (Fri, Mon, Tue)", DE, "9-eeEfIg9KA", OSELL, market="NIFTY_OPTS"),
    _o("EL2-06", "At 9:20 sell the put (call) at the Supertrend strike on the trend's side, 50%/100% stop, out on the "
       "option's own Supertrend (expiry day and the day before)", EL, "kkXpU5IdPgo", OSELL, tfs=(1, 5), limits=ONE,
       market="NIFTY_OPTS"),
    _o("OP2-01", "ATM straddle sold at 13:00, a 30% stop on each leg, out at 14:55", OPN, "8i-eCbGznbo", OSELL,
       limits=ONE, clock=OPT_1455, market="NIFTY_OPTS"),
    _o("OP2-02", "Strangle 100 points either side sold at 12:30, a 30% stop on each leg, out at 14:55", OPN,
       "NXE7KFxmH7I", OSELL, limits=ONE, clock=OPT_1455, market="NIFTY_OPTS"),
    _o("AT2-01", "Option-selling ORB: each ATM leg sold after a further 10% fall below its 9:20-9:55 premium low, 40% "
       "stop (0-3 days to expiry)", AT, "d_8gjPhtkas", OSELL, limits=ONE, market="NIFTY_OPTS"),
    _o("AT2-03", "VWAP straddle: the ATM straddle sold on a 5-minute close of its combined premium below its VWAP, "
       "bought back on a close above it, re-entered", AT, "w2HffuHhOwY", OSELL, market="NIFTY_OPTS"),
    _o("SM2-01", "Wait & Trade straddle: each ATM leg sold after its premium falls 5 points from 9:20, 25% stop", SM,
       "Tc5LtZI-UHg", OSELL, limits=ONE, market="NIFTY_OPTS"),
    _o("SM2-02", "Rs 100 call and put sold at 9:19 with 25% stops; a stop closes both and re-enters the next minute, "
       "twice a day", SM, "QFxcaFmyDoo", OSELL, market="NIFTY_OPTS"),
    _o("QI2-01", "Plain 9:20 ATM straddle sold, no stop (a 3x safety stop for sizing), out at 15:10", QI,
       "HAN7v7wMZcI", OSELL, limits=ONE, market="NIFTY_OPTS"),
]
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}
MODULE = {r.sid: r.module for r in _NEW}

for _rec in _NEW:
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
