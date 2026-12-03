"""Videos already covered by an earlier study, so Gold Version 2 never re-reads a video another study selected, cited or
analysed (captions saved in the Lab without a reading do not count: such a video is still selectable).
    python -I gv_covered.py      -> registry/covered.json

Sources (29 Nov 2026):
- the channel-shortlist study's registry/covered.json (13 Nov; it merges every study before it and the Lab as it was),
  its picks (lists A-E, R11, R21; list F was picked on 16 Nov and never read, so it stays selectable) and its cards;
- the Trade Room study (15 Nov) and the gold channels 21-40 study (22 Nov): every video they read;
- the Version 2 collection of the owner's Indian 100-channel list ("list G", backend/research/youtube_v2_2026_11, built
  the same day by another session): its picks and cards, so the two Version 2 lists never read the same video;
- YouTube links cited by the web-sources study, the Premium Intraday module and World Market Info's knowledge base;
- the Trading Video Lab's cards as they are now.
Nothing in those folders is written."""

from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
LAB = R.parents[1] / "youtube-video-explainer-reviewed"
ZE = R / "youtube_shortlist_2026_11"
V2 = R / "youtube_v2_2026_11"
VID = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/live/)([A-Za-z0-9_-]{11})")


def _first_strings(path: Path, name: str) -> list:
    """The first item of each row of a module-level list in a study's spec file (the video id), read from the syntax
    tree without importing (or running) the file."""
    if not path.exists():
        return []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return [row.elts[0].value for row in node.value.elts
                    if isinstance(row, (ast.Tuple, ast.List)) and row.elts and isinstance(row.elts[0], ast.Constant)]
    return []


def _tsv_ids(folder: Path, pattern: str, skip: tuple = ()) -> list:
    out = []
    for f in sorted(folder.glob(pattern)):
        if f.name in skip:
            continue
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            v = line.split("\t")[0].strip()
            if re.fullmatch(r"[A-Za-z0-9_-]{11}", v):
                out.append(v)
    return out


def build() -> dict:
    videos: dict = {}

    def add(v: str, study: str, kind: str) -> None:
        e = videos.setdefault(v, {"studies": [], "kinds": []})
        if study not in e["studies"]:
            e["studies"].append(study)
        if kind not in e["kinds"]:
            e["kinds"].append(kind)

    prev = json.loads((ZE / "registry" / "covered.json").read_text(encoding="utf-8"))
    for v, e in prev["videos"].items():
        for k in set(e["kinds"]) & {"selected", "cited", "analyzed"}:
            for s in e["studies"]:
                add(v, s, k)
    for v in _tsv_ids(ZE / "catalogue" / "selection", "picks*.tsv", ("picks_f.tsv",)):
        add(v, "youtube_shortlist", "selected")
    for f in (ZE / "cards").glob("*.txt"):
        add(f.stem, "youtube_shortlist", "analyzed")
    for v in _first_strings(R / "youtube_traderoom_2026_11" / "zt_spec.py", "VIDEOS"):
        add(v, "youtube_traderoom", "analyzed")
    for v in _first_strings(R / "youtube_gold_2026_11" / "zg_spec.py", "VIDEOS"):
        add(v, "youtube_gold", "analyzed")
    for v in _tsv_ids(R / "youtube_gold_2026_11" / "catalogue", "picks.tsv"):
        add(v, "youtube_gold", "selected")
    if V2.exists():
        for v in _tsv_ids(V2 / "catalogue", "picks*.tsv"):
            add(v, "youtube_v2", "selected")
        for f in (V2 / "cards").glob("*.txt"):
            add(f.stem, "youtube_v2", "analyzed")
    for d in sorted(R.iterdir()):                      # every study's picks and cards (studies added after this file too)
        if not d.is_dir() or d.name in ("youtube_shortlist_2026_11",):
            continue
        for v in _tsv_ids(d / "catalogue", "picks*.tsv") + _tsv_ids(d / "catalogue" / "selection", "picks*.tsv"):
            add(v, d.name, "selected")
        for f in (d / "cards").glob("*.txt") if (d / "cards").exists() else []:
            add(f.stem, d.name, "analyzed")
    for v in _first_strings(HERE / "gv_spec.py", "VIDEOS"):
        add(v, "youtube_gold_v2", "analyzed")
    for study in ("web_sources_2026_11", "premium_intraday_2026_11", "world_market_info"):
        for f in (R / study).rglob("*"):
            if f.is_file() and f.suffix in (".py", ".json", ".md", ".tsv", ".txt", ".mjs"):
                try:
                    text = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for m in VID.finditer(text):
                    add(m.group(1), study, "cited")
    for d in (LAB / "evidence").iterdir():
        m = re.match(r"^([A-Za-z0-9_-]{11})-", d.name)
        if m and (d / "card.json").exists():
            add(m.group(1), "video_lab_card", "analyzed")
    return {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "videos": dict(sorted(videos.items()))}


if __name__ == "__main__":
    out = build()
    (HERE / "registry").mkdir(exist_ok=True)
    (HERE / "registry" / "covered.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    kinds: dict = {}
    for e in out["videos"].values():
        for s in e["studies"]:
            kinds[s] = kinds.get(s, 0) + 1
    print(len(out["videos"]), "videos covered:", ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
