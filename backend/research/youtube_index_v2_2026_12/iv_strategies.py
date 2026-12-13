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
    # batch 2 (2 Dec 2026): found by YouTube search beyond the 100-channel list
    _r("TDH-01", "30-minute opening range with a 40% buffer: a candle closing beyond the range plus 40% of its width buys "
       "the ATM call (put below), stop at the range's other end, out by 15:15", OP.tdh01, OP.tdh01_x, NIFTY, (1,), L3,
       "TradeHull", "jppmjKx9GOc"),
    _r("PHN-01", "9:30 make-or-break: a 5-minute close 5 points beyond the 9:15-9:30 range, a retest of the level, entry "
       "15 points beyond it, stop 5 points inside, 1:2 target, two attempts a day", OP.phn01, OP.phn01_x, NIFTY, (1,), L3,
       "Trading Edge by PhonePe Invest", "vgb-ygb6isM"),
    _r("PRB-01", "3-minute opening scalp: the smaller body of the first two 3-minute candles, a candle breaking it buys the "
       "call or put, stop on a body closed beyond the other side, out by 9:30, once a day", OP.prb01, OP.prb01_x, NIFTY,
       (1,), L3, "Nifty Trading by Prabhat Sir", "sGLJUZaHdCg"),
    _r("ATN-01", "Supertrend crossover candle on 5 minutes: its high broken buys the ATM call (low: the put), a 20-point "
       "premium stop, out on a close back across the Supertrend, one entry a day", OP.atn01, OP.atn01_x, NIFTY, (1,), L3,
       "AlgoTRONN", "9BshTch15QE"),
    _r("MKR-01", "Previous two days' highs and lows: a 5-minute candle closing across one, its high (low) broken by 5 points "
       "enters, stop at its other end, half at 50 points, the rest at cost", OP.mkr01, OP.mkr01_x, NIFTY, (1,), FREE,
       "MarketubeRR", "Vn1flQ9rAss"),
    _r("ABX-01", "Supertrend side, RSI crossing 50 and ADX above 20 on 5 minutes: the trigger candle's high broken buys, stop "
       "below it, 1:2, break-even at 1:1", OP.abx01, OP.abx01_x, NIFTY, (1,), FREE, "AbhishekXTrades", "MEO2rZQkczM"),
    _r("HMA-01", "Bollinger (50, 2) touch with RSI above 60 (below 40), MACD and widening bands on 5 minutes, 9:20-13:00; "
       "half at 35 points, the rest at 75, out on the 5/15 EMA cross", OP.hma01, OP.hma01_x, NIFTY, (1,), FREE,
       "Himanshu Arora", "SbO3Dc6ckhw"),
    _r("STS-01", "Supertrend on 3 minutes, calls only: a close above it buys the ATM call, out when it turns red",
       OP.sts01, OP.sts01_x, NIFTY, (1,), FREE, "Strategic Stocks", "_IiquET-V5o"),
    _r("VJI-01", "5 and 20 EMA cross on 3 minutes: the cross with a candle closing beyond the 20 EMA buys the ATM call (put "
       "below), stop at that candle's low (high), target 1:1, the first 5 minutes skipped", OP.vji01, OP.vji01_x, NIFTY, (1,),
       FREE, "VJINVESTMENT", "ejQiprVeitI"),
    _r("DKN-01", "10 AM candle: the 10:00-10:15 candle's high or low broken buys the ATM call or put, stop beyond its other "
       "side, 1:1; a stopped first trade reverses at once with 1:1.5; two stops end the day", OP.dkn01, OP.dkn01_x, NIFTY,
       (1,), L3, "Dhan Kannada", "bRC_IPcuhwI"),
    _r("DKN-02", "9 / 20 EMA on 2 minutes: after a cross, price back into the gap between the averages buys the slightly "
       "in-the-money option, ADX 25-50, stop 15 points, target 15", OP.dkn02, OP.dkn02_x, NIFTY, (1,), FREE,
       "Dhan Kannada", "9NNyiNIPoVc"),
]
# batch 3 (4-6 Dec 2026): the second, wider YouTube search - iv_b3.py holds their code and records
_LIMITS = {"L3": L3, "FREE": FREE}
try:
    import iv_b3 as B3  # noqa: E402
except ImportError:      # the batch's file missing: batches 1-2 still register
    B3 = None
if B3 is not None:
    for _m in B3.B3_META:
        _fn = _m["sid"].replace("-", "").lower()
        _NEW.append(_r(_m["sid"], _m["name"], getattr(B3, _fn), getattr(B3, _fn + "_x"), NIFTY, tuple(_m["tfs"]),
                       _LIMITS[_m["limits"]], _m["chan"], _m["video"]))
# the 20-set plan (13 Dec 2026): iv_s01.py, iv_s02.py ... (OP.set_modules), each with SET_META in B3_META's shape plus
# "origin": creator (the video's own rules), completed (a gap completed by us) or moved (to NIFTY from another market)
ORIGIN: dict = {}
for _mod in OP.set_modules():
    for _m in _mod.SET_META:
        _fn = _m["sid"].replace("-", "").lower()
        _NEW.append(_r(_m["sid"], _m["name"], getattr(_mod, _fn), getattr(_mod, _fn + "_x"), NIFTY, tuple(_m["tfs"]),
                       _LIMITS[_m["limits"]], _m["chan"], _m["video"]))
        ORIGIN[_m["sid"]] = _m.get("origin", "creator")
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
