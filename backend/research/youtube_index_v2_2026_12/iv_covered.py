"""Videos already covered by an earlier study, so this list (the owner's 100-channel index option-buying list, "list I")
never re-reads a video another study selected, cited or analysed. A covered video can still be cited as the source of
a duplicate (the record it duplicates is named), but it is never read again and never gets a second paper account.
    python -I iv_covered.py      -> registry/covered.json

Sources (1 Dec 2026), nothing in those folders is written:
- the channel-shortlist study's registry/covered.json (13 Nov; it merges every study before it and the Lab as it was),
  its picks (lists A-E incl. the 50 NIFTY option-buying channels of list E, R11, R21; list F was picked on 16 Nov and
  never read, so it stays selectable) and its cards;
- the Trade Room study (15 Nov) and the gold channels 21-40 study (22 Nov): every video they read;
- the list-G Version 2 collection (backend/research/youtube_v2_2026_11, another session's): its picks and cards;
- Gold Version 2 (list H, backend/research/youtube_gold_v2_2026_11): its picks;
- YouTube links cited by the web-sources study, the Premium Intraday module and World Market Info's knowledge base;
- the Trading Video Lab's cards as they are now."""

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
GV2 = R / "youtube_gold_v2_2026_11"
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
    if GV2.exists():
        for v in _tsv_ids(GV2 / "catalogue", "picks*.tsv"):
            add(v, "youtube_gold_v2", "selected")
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
