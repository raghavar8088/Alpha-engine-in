"""Videos an earlier study already selected, cited or read, so the gold scalping list never re-reads (or re-codes) one:
the Gold Version 2 study's builder (gv_covered.build walks every study folder's picks and cards, the Lab's cards and
the cited links) plus every study's read/*.json readings (the YouTube 50 / 100 kept their readings there). Written to
registry/covered.json; nothing in the other folders is written. With --list it prints which rows of catalogue/list.tsv
are already covered, and by whom.
    python -I gsc_covered.py [--list]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
sys.path.insert(0, str(R / "youtube_gold_v2_2026_11"))

import gv_covered as GC  # noqa: E402


def build() -> dict:
    out = GC.build()
    vids = out["videos"]
    for d in sorted(R.iterdir()):
        if not d.is_dir() or d == HERE or not (d / "read").is_dir():
            continue
        for f in (d / "read").glob("*.json"):
            e = vids.setdefault(f.stem, {"studies": [], "kinds": []})
            if d.name not in e["studies"]:
                e["studies"].append(d.name)
            if "analyzed" not in e["kinds"]:
                e["kinds"].append("analyzed")
    out["videos"] = dict(sorted(vids.items()))
    return out


if __name__ == "__main__":
    out = build()
    (HERE / "registry").mkdir(exist_ok=True)
    (HERE / "registry" / "covered.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(len(out["videos"]), "videos covered")
    if "--list" in sys.argv:
        for line in (HERE / "catalogue" / "list.tsv").read_text(encoding="utf-8").splitlines()[1:]:
            row, vid, chan = line.split("\t")[:3]
            e = out["videos"].get(vid)
            print(f"#{row:>3} {vid} {chan[:22]:22} " + (f"COVERED by {', '.join(e['studies'])} ({', '.join(e['kinds'])})" if e else "new"))
