"""Version 2, list G (channels 26-100 of the owner's first 100-channel Indian list, pasted 29 Nov 2026; channels 1-25 are
batch 1, ../youtube_v2_2026_11): one record per coded strategy, added to the 11-channel registry (yc_strategies) under
the Version 2 source, so the Premium paper desk runs them with the same engine, fills, costs, slots and forced exits as
every other YouTube book. Each record's rules are its card (cards/<video>.txt: E = stated in the video with its time and
quote, A = our assumption so the rule can run); sg_spec_w2..4.py list every video read and every method found, coded or
not, with its reason. Not backtested (the owner's instruction).

The code lives in sg_w2.py ... sg_w4.py (one per block of 25 channels: G2 = 26-50, G3 = 51-75, G4 = 76-100); each exposes
RECORDS, a list of dicts: sid, name, fn, ex, markets, tfs, limits, chan, video, module (+ optional clock, needs,
overnight, reverse, params). Ids are G<list position>-<n>, e.g. G27-01 = the first method coded from channel 27. The
helpers (sj_lib: contexts sj_morning / sj_nifty, L.NIFTY50, ...) come from list J's package.

    import sg_strategies   # registers list J first, then list G; yc_run.run(sid, market, m, cache) then works for them
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
for _p in (HERE, R / "youtube_v2_stocks_2026_12"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import sj_strategies as SJS  # noqa: E402  (list J first: it sets the shared paths, and the ids must stay unique)

YS = SJS.YS
V2 = SJS.V2
SOURCE = SJS.SOURCE                     # "youtube_v2": the same Version 2 collection, switches and board
STUDY = "youtube_v2_g_2026_12"
BATCH = "G"
IN_X = SJS.IN_X                         # Indian intraday: out at 15:10 (the desk's equity cutoff)
WORKERS = ("sg_w2", "sg_w3", "sg_w4")

_NEW: list = []
_ONLY = {x for x in os.getenv("SG_ONLY", "").split(",") if x}      # while reading: load only these packages
_LENIENT = os.getenv("SG_LENIENT") == "1"                           # while reading: a broken package is skipped
for _w in WORKERS:
    if not (HERE / f"{_w}.py").exists() or (_ONLY and _w not in _ONLY):
        continue
    try:
        _mod = importlib.import_module(_w)
    except Exception as _exc:  # noqa: BLE001
        if not _LENIENT:
            raise
        print(f"sg_strategies: {_w} skipped ({_exc!r})", file=sys.stderr)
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
    raise RuntimeError("a list-G id is used twice")
for _rec in _NEW:
    if not _rec.sid.startswith("G"):
        raise RuntimeError(f"{_rec.sid}: list-G ids start with G")
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec
