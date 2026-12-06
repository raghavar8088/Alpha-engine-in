"""Prints the channels every earlier YouTube study already resolved (key, channel id, channel title), so list J's rows can
reuse them instead of searching again.

    python -I sj_registries.py [filter words]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
REGS = [("sl", R / "youtube_shortlist_2026_11" / "registry" / "channels.json"),
        ("g", R / "youtube_v2_2026_11" / "registry" / "channels_v2.json"),
        ("i", R / "youtube_index_v2_2026_12" / "registry" / "channels.json"),
        ("h", R / "youtube_gold_v2_2026_11" / "registry" / "channels.json")]


def load() -> dict:
    out = {}
    for tag, f in REGS:
        if not f.exists():
            continue
        for k, v in json.loads(f.read_text(encoding="utf-8")).items():
            if v.get("pick"):
                out.setdefault(v["pick"], []).append((tag, k, v.get("pick_title") or "", v.get("name") or ""))
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    want = [w.lower() for w in sys.argv[1:]]
    rows = load()
    for cid, refs in sorted(rows.items(), key=lambda kv: kv[1][0][2].lower()):
        line = f"{cid} {refs[0][2]!r} " + " ".join(f"{t}:{k}" for t, k, _, _ in refs)
        if not want or any(w in line.lower() or any(w in n.lower() for *_, n in refs) for w in want):
            print(line)
