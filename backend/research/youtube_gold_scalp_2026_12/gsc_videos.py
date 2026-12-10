"""Writes catalogue/videos.json: each listed video's saved details (title, channel, upload date, length, transcript
source and words) from the Trading Video Lab's evidence folders, for the app and the out-of-sample split.
    python -I gsc_videos.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed" / "evidence"


def _folder(video: str):
    best = None
    for p in LAB.glob(video + "-*"):
        m = re.fullmatch(re.escape(video) + r"-(\d{10,})", p.name)
        if m and (p / "manifest.json").exists() and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p)
    return best[1] if best else None


if __name__ == "__main__":
    out = {}
    for line in (HERE / "catalogue" / "list.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        row, vid, chan, mins, title, st = line.split("\t")[:6]
        e = {"row": int(row), "set": int(st), "channel": chan, "title": title, "minutes": int(mins)}
        f = _folder(vid)
        if f is not None:
            man = json.loads((f / "manifest.json").read_text(encoding="utf-8"))
            meta = man.get("meta") or {}
            tr = man.get("transcript") or {}
            e.update({"upload": meta.get("upload_date") or "", "title": meta.get("title") or title,
                      "channel": meta.get("channel") or chan, "seconds": man.get("duration") or meta.get("duration") or 0,
                      "transcript": tr.get("source") or "", "words": tr.get("clean_words") or 0,
                      "chapters": [[c.get("start", 0), c.get("title", "")] for c in meta.get("chapters") or []]})
        out[vid] = e
    (HERE / "catalogue" / "videos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(out), "videos;", sum(1 for e in out.values() if e.get("upload")), "with saved details")
