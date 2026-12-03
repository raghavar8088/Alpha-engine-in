"""Gold Version 2 strategies (29 Nov 2026: the owner's 100-channel gold list), added to the 11-channel registry
(yc_strategies) so yc_run runs them unchanged: the same signal conventions, fill engine, daily limits and forced exits
as every channel book on the paper desk. All trade gold only: XAUUSD in the rules, booked by the desk on Delta
Exchange's XAUTUSD perpetual.

Every record is version v1: a changed rule or number is a new version, never an edit of v1. readiness "assumptions" =
coded with the A rules of gv_spec.py, which the app shows next to the stated (E) and inferred (I) ones. None was
backtested (the owner asked for no backtests): paper trading on the desk is their first test.

    import gv_strategies   # registers the records; then yc_run.run(sid, "XAUUSD", m, cache) works for them
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in (HERE, RESEARCH / "youtube_channels11_2026_11", RESEARCH / "youtube_top20_2026_11",
           RESEARCH / "booming_bulls_2026_11", RESEARCH / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import yc_strategies as YS  # noqa: E402
from yc_strategies import FREE, ONE, YC  # noqa: E402
from yt_engine import Limits  # noqa: E402

import gv_gold as G  # noqa: E402

SOURCE = "youtube_gold_v2"
STUDY = "youtube_gold_v2_2026_11"
A = "assumptions"
L2 = Limits(2, False, False)
L3 = Limits(3, False, False)
GOLD = ("XAUUSD",)


@dataclass
class GV(YC):
    """A YC record whose channel and video come from this study (the 11-channel PREFIX map does not know them)."""
    video: str = ""
    chan: str = ""

    @property
    def channel(self) -> str:
        return self.chan

    @property
    def channel_name(self) -> str:
        return self.chan


def _r(sid, name, fn, ex, tfs, limits, chan, video, **kw):
    return GV(sid, name, fn, ex, GOLD, tfs, limits, readiness=A, chan=chan, video=video, **kw)


_NEW = [
    _r("TNU-01", "Gold 15-minute close through a clean level, a retest candle that leaves a wick, a stop order at its "
       "break; stop beyond the wick, out at 0.8R", G.tnu01, G.tnu01_x, (15,), L2, "Trading Nut (Daniel Holmes)",
       "-S3Tlg_F-Oo"),
    _r("TNU-02", "Gold 15-minute range: a close outside it trades the breakout, a sweep that closes back inside trades "
       "the rejection; target the next two-candle liquidity", G.tnu02, G.tnu02_x, (15,), L2, "Trading Nut (Joe Trades)",
       "VrtUPe4lWD8"),
    _r("VAS-01", "Daily key level tested, a 30-minute range on it breaks; a limit on the retest of the broken edge, stop "
       "beyond the range, target the closest 4-hour structure, 1.2R or more", G.vas01, G.vas01_x, (30, 240, 1440), ONE,
       "VasilyTrader", "dCRSkQpbENU"),
    _r("VAS-02", "1-hour break of structure in a bullish trend: a close above the last higher high, stop below the last "
       "higher low, 1R (long only)", G.vas02, G.vas02_x, (60,), ONE, "VasilyTrader", "Uvq5nhuzX9o"),
    _r("VAS-03", "4-hour liquidity grab: a sweep of a key low (high) that closes back, a change of character, a limit "
       "on its retest; stop past the sweep, target the closest 4-hour structure (swing)", G.vas03, G.vas03_x, (240,),
       FREE, "VasilyTrader", "I4LgBfeyt3w", overnight=True),
    _r("TWP-01", "1-minute ORB: the 9:30 New York 5-minute candle's range, a close out of it on the EMA 100 side with a "
       "70% displacement, an engulfing candle back in its gap or demand; stop below the demand, 2R", G.twp01, G.twp01_x,
       (1,), ONE, "Trade with Pat", "yM-qSKJEylI"),
    _r("TNK-01", "4-hour close through a trend line (the last two lower swing highs; mirror), in on the next bar, stop "
       "under the breakout bar, trailed along the 20 SMA with no target (swing)", G.tnk01, G.tnk01_x, (240,), FREE,
       "TraderNick", "_iEbZYnaobI", overnight=True),
    _r("DOY-01", "5-minute supply and demand: a break of structure, the 200 EMA beyond the zone the run started from, a "
       "wick into it that does not close inside, in on that candle's break; stop past the zone, target the run's high",
       G.doy01, G.doy01_x, (5,), L2, "Doyle Exchange", "pf60U5MaVNI"),
    _r("TNU-03", "15-minute liquidity grab of the last swing, a 5-minute close through the level built since and a "
       "retest that holds; stop past the grab, out on a close back through, target the next liquidity", G.tnu03,
       G.tnu03_x, (5, 15), L2, "Trading Nut (Aaron Luc)", "lGgW-Wk3Vkc"),
    _r("TNU-04", "London session sets the side; after 7:30 New York a 1-minute close out of the 7:00-7:30 accumulation, "
       "a limit back at its edge; 30-pip stop, half at 30 pips with break-even, the rest at 75 pips", G.tnu04, G.tnu04_x,
       (1,), ONE, "Trading Nut (Manuel)", "rV4fo417LKk"),
    _r("FST-01", "5-minute trend scalp: 1-hour EMA 8 / 21 side, 5-minute EMAs 8 / 13 / 21 fanned out, a pullback to the "
       "EMA 8; stop order 3 pips past the last five candles, stop 3 pips past the trigger bar, half at 1R, rest 2R",
       G.fst01, G.fst01_x, (5, 60), L3, "ForexSignals TV", "zhEukjCzXwM"),
    _r("PAV-01", "Volume profile rule: in a bullish (bearish) 1-hour structure a limit at the bottom (top) edge of "
       "yesterday's value area, stop past the low volume area, half at its point of control, the rest at the far edge",
       G.pav01, G.pav01_x, (15, 60), ONE, "Price Action Volume Trader", "_zDLYdZ9-8g"),
    _r("SBT-01", "New York open on gold: three pushes to a new high (low) of the day around 9:30, a break in structure "
       "inside; 50 pips with a stop of at most 20 pips, out when the 8:00-11:00 window ends", G.sbt01, G.sbt01_x, (5,),
       ONE, "Stacey Burke Trading", "YZwNwCvKzO0"),
    _r("ARA-01", "4-hour premium / discount side, a 15-minute sweep of a major high (low), a break of structure with an "
       "imbalance; a limit at the 71% retracement, stop at the leg's high (low), target its low (high)", G.ara01,
       G.ara01_x, (15, 240), L2, "Ara Kerbabian", "E8Wg6tFPYjo"),
    _r("TTC-01", "Five-wick test (1 hour): in a downtrend the fifth wick through the highest body since the last swing "
       "high is sold (mirror); stop one ATR beyond the wicks, about 1:1", G.ttc01, G.ttc01_x, (60,), L2,
       "The Trading Channel", "J1JmNaqLzNM"),
    _r("AKS-01", "Cypher pattern (4 hours): a B retracement of about half of X-A, a C leg beyond A; a limit at the 0.786 "
       "of X-C, stop beyond X, half at the 0.382 of C-D and the rest at the 0.618 (swing)", G.aks01, G.aks01_x, (240,),
       FREE, "Akil Stokes", "OpVKiDkU628", overnight=True),
    _r("UKS-01", "5-minute scalp: 200 EMA side, the Stochastic (14, 3, 3) turning out of oversold (overbought); stop "
       "12.5% of the daily ATR, 2R, out when the Stochastic reaches the other extreme", G.uks01, G.uks01_x, (5, 1440),
       L3, "UKspreadbetting", "Fcry1iP0oX8"),
    _r("FXS-01", "Range breakout (1 hour): a range touched three times, a solid candle closing outside it, a limit back "
       "at the broken edge; stop at the range's middle, target the range's height beyond the edge", G.fxs01, G.fxs01_x,
       (60,), ONE, "Forex Salary", "IMMvXUJUTxk"),
]
_B2: list = [         # batch 2 (2 Dec 2026, YouTube searches): their own desk start (catalog.YCG2B_IDS)
    _r("TSH-01", "London open scalp: the Asian session's last half sets the side, the hour before London pulls back, a "
       "30- and 15-minute candle close together that way; stop order at its far end, 1R", G.tsh01, G.tsh01_x, (15, 30),
       ONE, "Tradesharpe", "ci24AdpcRaA"),
    _r("UMR-01", "London only: the Asian high (low) swept before London opens, a 5-minute break of structure the other "
       "way in London's first hour; stop past the last swing, 1:2", G.umr01, G.umr01_x, (5,), ONE, "Umar Punjabi",
       "q5SYM2zIw-k"),
    _r("SPK-01", "1-minute box scalp: each 5-minute block's high and low; the next candle closing outside it, stop past "
       "the breaking candle, 1.5R", G.spk01, G.spk01_x, (1, 5), FREE, "Soheil PKO", "GEYCVmH5AbQ"),
    _r("DTR-01", "15-minute Bollinger squeeze: a flat middle line and narrow bands, then widening bands, the money flow "
       "index past 50 and a close outside the band; out on a close back through the middle line", G.dtr01, G.dtr01_x,
       (15,), L2, "Data Trader", "APSkB4hP73M"),
    _r("TLB-01", "1-minute scalp: 20 / 50 / 100 moving averages stacked, a pullback under the 20 and a Williams fractal "
       "arrow; stop under the 50 (or the 100), 1.5R", G.tlb01, G.tlb01_x, (1,), L3, "TradingLab", "bKPs2aOsvsk"),
    _r("TMA-01", "1-minute Fibonacci scalp: a break of structure, a limit at the 0.618 retracement, stop at the 1.0, "
       "target the previous swing", G.tma01, G.tma01_x, (1,), L3, "The Moving Average", "AlsXNhTm4AA"),
    _r("FXP-01", "London and New York ORB: the first 15-minute candle of each session, stop orders both ways (one cancels "
       "the other), stop on the far side, 1:2", G.fxp01, G.fxp01_x, (15,), Limits(2, False, False), "FX Playbook",
       "mB41oa2y0-k"),
    _r("DHN-01", "Gold mean reversion (1 hour): VWAP anchored at a major swing, beyond the 2nd deviation band a close "
       "back across the Kaufman adaptive average; stop on it and trailed, out at the VWAP (swing)", G.dhn01, G.dhn01_x,
       (60,), L2, "Commodities by Dhan", "9Mq77h4vtQs", overnight=True),
    _r("SCF-01", "9:30 candle: a 1-minute close beyond the first 5-minute candle's high (low), a retest candle that "
       "trades back to it and closes away in the trade's colour; stop past the breaking candle, 2R", G.scf01, G.scf01_x,
       (1, 5), ONE, "Scarface Trades", "jq-fpkPv3-A"),
    _r("JGM-01", "1-minute Heikin Ashi scalp, 10:00-12:00 New York: EMA 100 side, two flat-sided candles against it, "
       "a big doji; in at its close, stop past its wick, 1:1", G.jgm01, G.jgm01_x, (1,), L3, "Jooviers Gems",
       "_q-VI9hGNTE"),
    _r("TST-01", "London breakout: the four hours before London's open make the range, the first 30-minute close "
       "outside it; stop 2 range-widths away, target 3", G.tst01, G.tst01_x, (30,), ONE, "Trading Strategy Testing",
       "UXN50MOGDmA"),
    _r("RBF-01", "New York gold: the 06:00-10:00 candle's high (low) taken after 10:00, the sweep leg's last 1-minute "
       "fair value gap closed through (inverse FVG); stop past the sweep, 1:3, break-even at 1:1.5", G.rbf01, G.rbf01_x,
       (1,), ONE, "RBI Forex", "HLLWXjZ_iAc"),
    _r("DTR-02", "Supertrend (10, 3) and the 200 EMA agreeing (15 minutes); out when the Supertrend turns", G.dtr02,
       G.dtr02_x, (15,), L3, "Data Trader", "peCdKOcD8iM"),
    _r("BBM-01", "VWAP break and retest (5 minutes): a strong candle through the session VWAP, a rejection back at it, "
       "a close beyond the rejection candle; stop under the retest, 1:2", G.bbm01, G.bbm01_x, (5,), L2,
       "Bullish Bull Master", "taKfPCTvIuA"),
    _r("HWP-01", "4-hour candle range: a sweep of the previous 4-hour candle's low (high) closing back inside, a "
       "15-minute break of the high made before the low; stop past the low, half at the previous candle's high, the "
       "rest at the 4-hour swing", G.hwp01, G.hwp01_x, (15, 240), L2, "HOLD with Priyank", "aydJQQuyB-w"),
    _r("TDN-01", "EMA 10 / 30 with Heikin Ashi (1 hour, 4-hour trend): after a pullback to an EMA the first Heikin "
       "Ashi candle of the trend's colour at a higher low; stop under the swing, out on the first opposite candle",
       G.tdn01, G.tdn01_x, (60, 240), L2, "Trader DNA", "p7ZYrxZo_38"),
    _r("TSM-01", "MACD money map: daily MACD side, a 4-hour cross beyond 0.5 at least two candles old, a 1-hour "
       "histogram flip; swing stop, half at 2R and break-even, the rest out on the opposite cross (swing)", G.tsm01,
       G.tsm01_x, (60, 240), ONE, "The Secret Mindset", "S2HaCa0b-bY", overnight=True),
    _r("TST-02", "Daily pivots with RSI 80 / 20 (15 minutes): a stop order at the next candle's low (high), stop at the "
       "nearest pivot beyond (the next one when very close), 1.2R", G.tst02, G.tst02_x, (15,), L2,
       "Trading Strategy Testing", "WvClVAQQaBA"),
    _r("TGG-01", "20 EMA scalp (5 minutes): a green candle up through the EMA, a red one after it that holds, a stop "
       "order at its high; out on a close under the EMA, 1:3 of the distance to the EMA", G.tgg01, G.tgg01_x, (5,), L3,
       "Tanisha Garg", "KjPH6Fv1T6M"),
    _r("FSE-01", "1-minute Parabolic SAR with Williams %R (140): %R leaves the -95 (-5) zone, the SAR flips, a candle "
       "of the trade's colour; stop at the SAR, 1:1.5", G.fse01, G.fse01_x, (1,), L3, "Forex Strategy Explorer",
       "--2sQGm_zK0"),
    _r("TIQ-01", "Supertrend with CCI (5 minutes): a pullback that takes the CCI beyond -100 (+100) and back, a candle "
       "past the last opposite candle's body; stop beyond the Supertrend, 1.5R", G.tiq01, G.tiq01_x, (5,), L3,
       "TradeIQ", "p6H_pgga0rE"),
    _r("TDN-02", "MADX Cobra (1 hour): beyond the SMA 200 high / low zone a close out of the EMA 10 zone with ADX (5) "
       "over 40; stop and exit on the EMA 10 zone's far side", G.tdn02, G.tdn02_x, (60,), L2, "Trader DNA",
       "XCVgwFgjx3s"),
    _r("TPR-01", "Ichimoku: a close beyond the cloud, the cloud ahead of that colour, conversion over base and the "
       "lagging span beyond the cloud; stop past the cloud, 2R", G.tpr01, G.tpr01_x, (15,), L2, "Trade Pro",
       "KE_SAzserLE"),
    _r("TED-01", "EMA 8 / 9 crossing the 21 / 22 (15 minutes) with RSI beyond 60 (40) on the 200 EMA's side; stop at the "
       "Bollinger (21, 1) band, 1:6, out early on the 8 / 21 cross back", G.ted01, G.ted01_x, (15,), L2,
       "Trading Edge (PhonePe)", "EZ-r2zJnAqQ"),
    _r("SKM-01", "Double Bollinger breakout (1 minute): in the two hours after the Asian, European or US open a close "
       "beyond both Bollinger (20, 2) and (4, 4 on the open); stop at the candle's end, 1:2, break-even at 1:1", G.skm01,
       G.skm01_x, (1,), FREE, "Straight Kim", "BqnCy9krk2k"),
]
_NEW += _B2
B2 = [r.sid for r in _B2]
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
