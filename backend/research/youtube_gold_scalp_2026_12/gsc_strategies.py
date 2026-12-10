"""Gold scalping list (the owner's 100-video list of 10 Dec 2026, read in sets of about 10 channels): the complete
methods, coded and added to the 11-channel registry (yc_strategies) so yc_run runs them unchanged - the same signal
conventions, fill engine, daily limits and forced exits as every channel book on the paper desk. All trade gold only:
XAUUSD in the rules, booked by the desk on Delta Exchange's XAUTUSD perpetual.

A strategy id is "GS" + the owner's list row + "-" + the setup number within that video (GS04-1 = row 4's first setup;
GS10-2 = row 10's second). The rules live in the code modules below (each lists its RECORDS); every record is version
v1: a changed rule or number is a new version, never an edit of v1. readiness "assumptions" = coded with the A rules in
each record's `assume` list, which the app shows next to the stated (E) and inferred (I) ones.

A video already coded by an earlier collection is NOT coded again (the owner's ask: reuse the same strategy records,
never a duplicate trading instance); catalogue/set<N>.json links its row to the existing book instead.

    import gsc_strategies   # registers the records; then yc_run.run(sid, "XAUUSD", m, cache) works for them
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in (HERE, RESEARCH / "youtube_gold_50_2026_12", RESEARCH / "youtube_channels11_2026_11", RESEARCH / "youtube_top20_2026_11",
           RESEARCH / "booming_bulls_2026_11", RESEARCH / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import yc_strategies as YS  # noqa: E402
from yc_strategies import YC  # noqa: E402

SOURCE = "youtube_gold_scalp"
STUDY = "youtube_gold_scalp_2026_12"
GOLD = ("XAUUSD",)
CATEGORIES = {"scalping": "Scalping", "intraday": "Intraday", "price_action": "Price action",
              "breakout": "Breakout and momentum", "smc": "Smart money concepts and ICT"}
MODULES = tuple(f"gsc_m{_i:02d}" for _i in range(1, 41))                  # one module per coding batch
CODE_FILES = (tuple(f"{_m}.py" for _m in MODULES if (HERE / f"{_m}.py").exists())
              + ("gsc_strategies.py",))      # what the desk needs from this package (g50_common.py comes from the YouTube 50 package)
SID = re.compile(r"^GS(\d{2,3})-(\d)$")


@dataclass
class GSC(YC):
    """A YC record whose channel and video come from this study (the 11-channel PREFIX map does not know them)."""
    video: str = ""
    chan: str = ""
    category: str = ""
    strategy: int = 0                    # which strategy of read/<video>.json this codes
    assume: tuple = ()                   # the A rules: what the code had to assume where the video is silent, and why
    row: int = 0                         # the owner's list row (from the id)
    videos: tuple = ()                   # every video the rules come from (a two-part series gives two)

    @property
    def channel(self) -> str:
        return self.chan

    @property
    def channel_name(self) -> str:
        return self.chan


def _load() -> list:
    only = [x for x in os.environ.get("GSC_ONLY", "").split(",") if x]      # development: import these modules only
    out = []
    for name in (only or MODULES):
        if not (HERE / f"{name}.py").exists():
            if only:
                raise FileNotFoundError(name)
            continue
        mod = importlib.import_module(name)
        for r in mod.RECORDS:
            m = SID.match(r["sid"])
            if not m:
                raise ValueError(f"{r['sid']}: ids are GS<row>-<setup>")
            kw = {k: v for k, v in r.items() if k not in ("sid", "name", "fn", "ex", "tfs", "limits", "chan", "video",
                                                          "category", "assume", "videos")}
            cat = r.get("category")
            if cat not in CATEGORIES:
                raise ValueError(f"{r['sid']}: unknown category {cat!r}")
            out.append(GSC(r["sid"], r["name"], r["fn"], r["ex"], GOLD, tuple(r["tfs"]), r["limits"], readiness="assumptions",
                           chan=r["chan"], video=r["video"], category=cat, assume=tuple(r.get("assume") or ()),
                           row=int(m.group(1)), videos=tuple(r.get("videos") or (r["video"],)), **kw))
    return out


_NEW = sorted(_load(), key=lambda r: (r.row, r.sid))
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}
CATEGORY = {r.sid: r.category for r in _NEW}
if len(set(NEW)) != len(NEW):
    raise RuntimeError("duplicate strategy ids in the gold scalping list modules")

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec


def _published() -> dict:
    """{sid: the source video's upload date (YYYYMMDD)} from catalogue/videos.json (written by gsc_videos.py from the
    Trading Video Lab's saved details). A two-part series counts from its later part."""
    p = HERE / "catalogue" / "videos.json"
    if not p.exists():
        return {}
    vids = json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for r in _NEW:
        ds = [(vids.get(v) or {}).get("upload", "").replace("-", "") for v in r.videos]
        ds = [d for d in ds if d]
        out[r.sid] = max(ds) if ds else ""
    return out


PUBLISHED = _published()
