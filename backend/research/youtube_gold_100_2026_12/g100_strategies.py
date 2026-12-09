"""YouTube 100 gold strategies (6 Dec 2026: the owner's ask for 100 more after the YouTube 50 - 40 scalping, 30 intraday,
10 price-action, 10 breakout / momentum and 10 SMC / ICT methods from YouTube), added to the 11-channel registry (yc_strategies) so yc_run runs them
unchanged: the same signal conventions, fill engine, daily limits and forced exits as every channel book on the paper
desk. All trade gold only: XAUUSD in the rules, booked by the desk on Delta Exchange's XAUTUSD perpetual.

The rules live in the code modules below (each lists its RECORDS); every record is version v1: a changed rule or number
is a new version, never an edit of v1. readiness "assumptions" = coded with the A rules in each record's `assume` list, which the app
shows next to the stated (E) and inferred (I) ones.

    import g100_strategies   # registers the records; then yc_run.run(sid, "XAUUSD", m, cache) works for them
"""

from __future__ import annotations

import importlib
import os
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

SOURCE = "youtube_gold_100"
STUDY = "youtube_gold_100_2026_12"
GOLD = ("XAUUSD",)
CATEGORIES = {"scalping": "Scalping", "intraday": "Intraday", "price_action": "Price action",
              "breakout": "Breakout and momentum", "smc": "Smart money concepts and ICT"}
PREFIX = {"YS": "scalping", "YI": "intraday", "YP": "price_action", "YB": "breakout", "YM": "smc"}
MODULES = tuple(f"g100_m{_i:02d}" for _i in range(1, 41))                  # one module per coding batch; the
                                                                            # record's category, not its module, groups it
CODE_FILES = (tuple(f"{_m}.py" for _m in MODULES if (HERE / f"{_m}.py").exists())
              + ("g100_strategies.py",))      # what the desk needs from this package (g50_common.py comes from the YouTube 50 package)


@dataclass
class G100(YC):
    """A YC record whose channel and video come from this study (the 11-channel PREFIX map does not know them)."""
    video: str = ""
    chan: str = ""
    category: str = ""
    strategy: int = 0                    # which strategy of read/<video>.json this codes (most videos give one)
    assume: tuple = ()                   # the A rules: what the code had to assume where the video is silent, and why

    @property
    def channel(self) -> str:
        return self.chan

    @property
    def channel_name(self) -> str:
        return self.chan


def _load() -> list:
    only = [x for x in os.environ.get("G100_ONLY", "").split(",") if x]      # development: import these modules only
    out = []
    for name in (only or MODULES):
        if not (HERE / f"{name}.py").exists():
            if only:
                raise FileNotFoundError(name)
            continue
        mod = importlib.import_module(name)
        for r in mod.RECORDS:
            kw = {k: v for k, v in r.items() if k not in ("sid", "name", "fn", "ex", "tfs", "limits", "chan", "video",
                                                          "category", "assume")}
            cat = r.get("category") or PREFIX[r["sid"].split("-")[0]]
            if cat not in CATEGORIES:
                raise ValueError(f"{r['sid']}: unknown category {cat!r}")
            out.append(G100(r["sid"], r["name"], r["fn"], r["ex"], GOLD, tuple(r["tfs"]), r["limits"], readiness="assumptions",
                           chan=r["chan"], video=r["video"], category=cat, assume=tuple(r.get("assume") or ()), **kw))
    return out


_NEW = sorted(_load(), key=lambda r: (list(PREFIX).index(r.sid.split("-")[0]), r.sid))
NEW = [r.sid for r in _NEW]
VIDEO = {r.sid: r.video for r in _NEW}
CATEGORY = {r.sid: r.category for r in _NEW}
if len(set(NEW)) != len(NEW):
    raise RuntimeError("duplicate strategy ids in the YouTube 100 modules")

for _rec in _NEW:
    _rec.version = "v1"
    if _rec.sid in YS.STRATEGIES and YS.STRATEGIES[_rec.sid] is not _rec:
        raise RuntimeError(f"{_rec.sid} is already registered by another study")
    YS.STRATEGIES[_rec.sid] = _rec


def _published() -> dict:
    """{sid: the source video's upload date (YYYYMMDD)} from the saved screen of the picks (catalogue/screen.json)."""
    import json
    p = HERE / "catalogue" / "screen.json"
    if not p.exists():
        return {}
    scr = json.loads(p.read_text(encoding="utf-8"))
    return {sid: (scr.get(v) or {}).get("upload") or "" for sid, v in VIDEO.items()}


PUBLISHED = _published()
