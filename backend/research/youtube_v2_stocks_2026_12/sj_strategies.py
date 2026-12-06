"""Version 2, batch 2 (list J: the owner's 100-channel Indian stock-intraday list, 4 Dec 2026): one record per coded
strategy, added to the 11-channel registry (yc_strategies) under the Version 2 source, so the Premium paper desk runs them
with the same engine, fills, costs, slots and forced exits as every other YouTube book. Each record's rules are its card
(cards/<video>.txt: E = stated in the video with its time and quote, A = our assumption so the rule can run); sj_spec.py
lists every video read and every method found, coded or not, with its reason. Not backtested (the owner's instruction):
the desk paper-trades them on real data from settings.YC6B_START_T.

The code lives in the reading packages sj_w1.py ... sj_w4.py (one per block of 25 channels); each exposes RECORDS, a list
of dicts: sid, name, fn, ex, markets, tfs, limits, chan, video, module (+ optional clock, needs, overnight, reverse,
params). Ids are J<list position>-<n>, e.g. J03-01 = the first method coded from channel 3 (Dhan).

    import sj_strategies   # registers the records; yc_run.run(sid, market, m, cache) then works for them
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
for _p in (HERE, R / "youtube_v2_2026_11", R / "youtube_shortlist_2026_11", R / "youtube_intraday4_2026_11",
           R / "youtube_channels20_2026_11", R / "youtube_channels11_2026_11", R / "youtube_top20_2026_11",
           R / "booming_bulls_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401  (sets the shared import paths first)

import yc_strategies as YS  # noqa: E402
import v2_strategies as V2S  # noqa: E402  (batch 1 first: its ids must stay unique)
from v2_strategies import V2  # noqa: E402

SOURCE = V2S.SOURCE                     # "youtube_v2": the same Version 2 collection, switches and board
STUDY = "youtube_v2_stocks_2026_12"
BATCH = "J"
IN_X = ("ist", 15 * 60 + 9)             # Indian intraday: out at 15:10 (the desk's equity cutoff)
WORKERS = ("sj_w1", "sj_w2", "sj_w3", "sj_w4") + (("sj_example",) if os.getenv("SJ_EXAMPLE") == "1" else ())

_NEW: list = []
_ONLY = {x for x in os.getenv("SJ_ONLY", "").split(",") if x}      # while reading: load only these packages
_LENIENT = os.getenv("SJ_LENIENT") == "1"                           # while reading: a broken package is skipped
for _w in WORKERS:
    if not (HERE / f"{_w}.py").exists() or (_ONLY and _w not in _ONLY):
        continue
    try:
        _mod = importlib.import_module(_w)
    except Exception as _exc:  # noqa: BLE001
        if not _LENIENT:
            raise
        print(f"sj_strategies: {_w} skipped ({_exc!r})", file=sys.stderr)
        continue
    for _d in getattr(_mod, "RECORDS", []):
        _d = dict(_d)
        _intraday = not _d.get("overnight") and not set(_d["markets"]) & {"NSED"}
        _rec = V2(_d.pop("sid"), _d.pop("name"), _d.pop("fn"), _d.pop("ex"), tuple(_d.pop("markets")), tuple(_d.pop("tfs")),
                  _d.pop("limits"), chan=_d.pop("chan"), video=_d.pop("video"), module=_d.pop("module"),
                  readiness=_d.pop("readiness", "assumptions"), clock=_d.pop("clock", IN_X if _intraday else None),
                  needs=tuple(_d.pop("needs", ())), **_d)
        _NEW.append(_rec)

NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}
MODULE = {r.sid: r.module for r in _NEW}
if len(set(NEW)) != len(NEW):
    raise RuntimeError("a list-J id is used twice")
for _rec in _NEW:
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
