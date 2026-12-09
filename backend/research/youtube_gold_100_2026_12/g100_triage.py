"""Coding triage of the complete readings (read/<video>.json): one line per complete strategy with what decides whether
it can be coded under the study's policy - its stated timeframes (none stated -> reserve; 4-hour or daily entries ->
swing, left out), the existing books the reader found similar, and whether the same channel already has a book on the
desk or in the YouTube 50 (the duplicate rule (b): same creator, same trigger). It decides nothing by itself: the
coding batches are chosen by hand from it, and every decision not to code is written to registry/not_coded.json.
    python -I g100_triage.py [--all]     (--all: also the readings already coded or decided)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOOKS = Path("D:/tmp/g100/gold_books.txt")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    chan_books: dict = {}
    for line in BOOKS.read_text(encoding="utf-8").splitlines():
        p = [x.strip() for x in line.split("|")]
        if len(p) >= 3:
            chan_books.setdefault(_norm(p[2]), []).append(p[0])
    decided = {}
    nc = HERE / "registry" / "not_coded.json"
    if nc.exists():
        decided = json.loads(nc.read_text(encoding="utf-8"))
    coded = set()
    for f in HERE.glob("g100_m*.py"):
        coded |= set(re.findall(r'video="([\w-]{11})"', f.read_text(encoding="utf-8")))
    rows = []
    for p in sorted((HERE / "read").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("verdict") != "complete":
            continue
        v = d["video"]
        state = "CODED" if v in coded else ("decided: " + decided[v]["kind"] if v in decided else "")
        if state and "--all" not in sys.argv:
            continue
        for k, s in enumerate(d.get("strategies") or []):
            tfs = [str(t).lower() for t in (s.get("timeframes") or [])]
            flags = []
            if not tfs or all("not" in t for t in tfs):
                flags.append("NO-TF")
            elif all(re.match(r"^(4h|240|1d|d|daily|1w|w|weekly)", t) for t in tfs):
                flags.append("SWING")
            same = chan_books.get(_norm(d.get("channel", "")), [])
            if same:
                flags.append("SAME-CHANNEL " + ",".join(same))
            rows.append((s.get("category") or "?", v, k, d.get("channel", "")[:20], ",".join(tfs)[:22],
                         ",".join(s.get("similar_existing") or [])[:24], " ".join(flags), state, (s.get("name") or "")[:150]))
    rows.sort()
    for r in rows:
        print(f"{r[0]:<12} {r[1]}#{r[2]} | {r[3]:<20} | tf {r[4]:<22} | sim {r[5]:<24} | {r[6]} {r[7]}\n      {r[8]}")
    print(f"# {len(rows)} complete strategies listed")


if __name__ == "__main__":
    main()
