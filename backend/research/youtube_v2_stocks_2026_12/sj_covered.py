"""Videos already covered by an earlier study, so list J (the owner's 100-channel Indian stock-intraday list, 4 Dec 2026)
never re-reads a video another study selected, cited or analysed, and never gives one a second paper account. A covered
video the owner pointed at is listed with the study that read it (its strategies, if any, are duplicates).
    python -I sj_covered.py      -> registry/covered.json

Sources (5 Dec 2026), nothing in those folders is written:
- the index option-buying Version 2 study's registry/covered.json (built 4 Dec 2026; it merges the channel shortlist's
  covered set and every study before it, list G, Gold Version 2 and the Lab's cards), plus its own picks and spec;
- the gold 50 study (backend/research/youtube_gold_50_2026_12, another session's, in progress): its picks;
- Gold Version 2 batch 2 and list G (again, for anything added after 4 Dec);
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
IV = R / "youtube_index_v2_2026_12"
V2 = R / "youtube_v2_2026_11"
GV2 = R / "youtube_gold_v2_2026_11"
G50 = R / "youtube_gold_50_2026_12"
ID = re.compile(r"[A-Za-z0-9_-]{11}")


def _tsv_ids(folder: Path, pattern: str) -> list:
    out = []
    for f in sorted(folder.glob(pattern)) if folder.exists() else []:
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            v = line.split("\t")[0].strip()
            if ID.fullmatch(v):
                out.append(v)
    return out


def _spec_videos(path: Path) -> set:
    """Every 11-character video id written as a string literal in a spec file (read from its syntax tree, never run)."""
    if not path.exists():
        return set()
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and ID.fullmatch(node.value):
            out.add(node.value)
    return out


def build() -> dict:
    videos: dict = {}

    def add(v: str, study: str, kind: str) -> None:
        e = videos.setdefault(v, {"studies": [], "kinds": []})
        if study not in e["studies"]:
            e["studies"].append(study)
        if kind not in e["kinds"]:
            e["kinds"].append(kind)

    prev = json.loads((IV / "registry" / "covered.json").read_text(encoding="utf-8"))
    for v, e in prev["videos"].items():
        for k in e["kinds"]:
            for s in e["studies"]:
                add(v, s, k)
    for v in _tsv_ids(IV / "catalogue", "picks*.tsv"):
        add(v, "youtube_index_v2", "selected")
    for v in _spec_videos(IV / "iv_spec.py"):
        add(v, "youtube_index_v2", "analyzed")
    for v in _tsv_ids(V2 / "catalogue", "picks*.tsv"):
        add(v, "youtube_v2", "selected")
    for f in (V2 / "cards").glob("*.txt"):
        add(f.stem, "youtube_v2", "analyzed")
    for v in _tsv_ids(GV2 / "catalogue", "picks*.tsv"):
        add(v, "youtube_gold_v2", "selected")
    for v in _tsv_ids(G50 / "catalogue", "picks*.tsv"):
        add(v, "youtube_gold_50", "selected")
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
