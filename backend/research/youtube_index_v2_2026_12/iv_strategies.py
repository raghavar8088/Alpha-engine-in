"""Index option buying, Version 2 strategies (1 Dec 2026: the owner's 100-channel index option-buying list), added to the
11-channel registry (yc_strategies) so yc_run runs them unchanged: the same signal conventions, fill engine, daily limits
and forced exits as every channel book on the paper desk. Market NIFTY_OPT = the app's recorded NIFTY option quotes
(Angel One best bid / ask each minute): buys fill at the recorded ask, sales at the recorded bid.

Every record is version v1: a changed rule or number is a new version, never an edit of v1. readiness "assumptions" =
coded with the A rules of iv_spec.py, which the app shows next to the stated (E) and inferred (I) ones.

    import iv_strategies   # registers the records; then yc_run.run(sid, "NIFTY_OPT", m, cache, {"ctx": ctx}) works
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in (HERE, RESEARCH / "youtube_shortlist_2026_11", RESEARCH / "youtube_intraday4_2026_11",
           RESEARCH / "youtube_channels20_2026_11", RESEARCH / "youtube_channels11_2026_11", RESEARCH / "youtube_top20_2026_11",
           RESEARCH / "booming_bulls_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401  (sets the shared import paths first)

import yc_strategies as YS  # noqa: E402
from yc_strategies import FREE, YC  # noqa: E402
from yt_engine import Limits  # noqa: E402

import iv_opt as OP  # noqa: E402

SOURCE = "youtube_index_v2"
STUDY = "youtube_index_v2_2026_12"
A = "assumptions"
L3 = Limits(3, False, False)
OPT_X = ("ist", 15 * 60 + 14)          # the option books' session end (the shortlist's NIFTY_OPT books use the same)


@dataclass
class IV(YC):
    """A YC record whose channel and video come from this study (the 11-channel PREFIX map does not know them)."""
    video: str = ""
    chan: str = ""

    @property
    def channel(self) -> str:
        return self.chan

    @property
    def channel_name(self) -> str:
        return self.chan


def _r(sid, name, fn, ex, markets, tfs, limits, chan, video, **kw):
    return IV(sid, name, fn, ex, markets, tfs, limits, readiness=A, clock=kw.pop("clock", OPT_X), chan=chan, video=video,
              **kw)


NIFTY = ("NIFTY_OPT",)
_NEW = [
    _r("DDN-01", "DD Nifty's four indicators on the option's own 5-minute chart: a close above the Supertrend (10, 3), "
       "RSI (14) above 70, above the option's R1 and the upper Bollinger Band (20, 2); the call priced nearest 1% of "
       "NIFTY; the Supertrend is the stop and the trailing exit", OP.ddn01, OP.ddn01_x, NIFTY, (5,), L3,
       "Upsurge Club (DD Nifty)", "NzqslNnAGiw"),
    _r("SBH-01", "22 SMA on the option's own chart: NIFTY's second out-of-the-money call and put, a rising 22 SMA with "
       "ADX (8) back above 20, a red then a green 5-minute candle held on the MA; buy above its high, stop below its "
       "low, 1:2", OP.sbh01, OP.sbh01_x, NIFTY, (5,), L3, "Siddharth Bhanushali", "lXgMLiG3TuI"),
    _r("MKV-01", "RSI 60 alert candle on the option's own 15-minute chart: the candle on which RSI (14) breaks above 60, "
       "buy above it, stop below it, trail below each candle's low; morning and afternoon zones (ATM call and put)",
       OP.mkv01, OP.mkv01_x, NIFTY, (15,), L3, "Malkansview (Vishal Malkan)", "v5hoPMN2RP0"),
    _r("ALG-01", "VWAP on the option charts: the ATM call and put fixed at 10:00; a 5-minute close above the premium's "
       "own VWAP buys, a close below exits; re-entries allowed", OP.alg01, OP.alg01_x, NIFTY, (5,), FREE, "AlgoTest",
       "wJ3LWyvnBwU"),
    _r("RSN-01", "RSI (14) against its 20 EMA on NIFTY's 15-minute and 5-minute charts: both above, the signal candle's "
       "high broken buys a Rs 60-100 call on a 100-point strike (both below: a put); out when the 5-minute RSI crosses "
       "back, 30% once the 15-minute turns, done by 11:30", OP.rsn01, OP.rsn01_x, NIFTY, (1,), L3,
       "DeepakWadhwa.Official (Roshan)", "Qs5f4qGGVt0"),
    _r("LWM-01", "Magic pivot: daily Fibonacci pivots on NIFTY's 5-minute chart; a bullish engulfing at a support buys "
       "the ATM call, a bearish engulfing at a resistance the ATM put; stop at the candle's other end, target two "
       "levels away and at least 1:2", OP.lwm01, OP.lwm01_x, NIFTY, (1,), L3, "Learn With Mishan", "LwcSxhBwhNs"),
    _r("AMT-01", "10% momentum algo: NIFTY's first in-the-money call and put noted at the open; a premium 10% above its "
       "opening price buys that option, a 10% stop trailed point for point, out by 15:15; both sides may trade",
       OP.amt01, OP.amt01_x, NIFTY, (1,), L3, "Algo Trading Marathi", "QNXpjov4uGk"),
]
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
