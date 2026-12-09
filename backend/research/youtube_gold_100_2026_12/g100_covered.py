"""Videos an earlier study already selected, cited or analysed, so the YouTube 100 collection never re-reads one:
the Gold Version 2 study's builder (gv_covered.build walks every study folder's picks and cards, the Lab's cards and the
cited links), written to this package's registry/covered.json. Nothing in the other folders is written.
    python -I g100_covered.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "youtube_gold_v2_2026_11"))

import gv_covered as GC  # noqa: E402

if __name__ == "__main__":
    out = GC.build()
    (HERE / "registry").mkdir(exist_ok=True)
    (HERE / "registry" / "covered.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    kinds: dict = {}
    for e in out["videos"].values():
        for s in e["studies"]:
            kinds[s] = kinds.get(s, 0) + 1
    print(len(out["videos"]), "videos covered:", ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
