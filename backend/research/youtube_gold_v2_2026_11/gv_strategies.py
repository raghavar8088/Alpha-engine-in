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
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
