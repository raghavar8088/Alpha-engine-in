"""Consistency of the list-J files before the export: every method on a card is either coded (sj_strategies) or listed
in a reader's NOT_CODED with its status; every coded id is on a card whose status says it can run; every picked video
has an outcome; every coded id has a passing check; the card statuses agree with the not-coded statuses.

    python -I sj_audit.py        (exit 1 on a problem)
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import sj_strategies as SS  # noqa: E402
import ze_cardlib as CL  # noqa: E402

CL.HERE = HERE
RUNNABLE = {"ready", "with_assumptions"}


def main() -> int:
    bad = []
    specs = {k: importlib.import_module(f"sj_spec_w{k}") for k in (1, 2, 3, 4) if (HERE / f"sj_spec_w{k}.py").exists()}
    not_coded, videos, read_notes = {}, {}, {}
    for k, m in specs.items():
        for sid, v in getattr(m, "NOT_CODED", {}).items():
            if sid in not_coded:
                bad.append(f"{sid} listed as not coded twice")
            not_coded[sid] = v
        for row in getattr(m, "VIDEOS", []):
            if row[0] in videos:
                bad.append(f"video {row[0]} logged twice")
            videos[row[0]] = row
        read_notes.update(getattr(m, "READ_NOTES", {}))
    cards = {p.stem: CL.parse(p.stem) for p in sorted((HERE / "cards").glob("*.txt"))}
    on_card = {}
    for vid, c in cards.items():
        for s in c["strategies"]:
            if s["sid"] in on_card:
                bad.append(f"{s['sid']} on two cards ({on_card[s['sid']][0]}, {vid})")
            on_card[s["sid"]] = (vid, s)
    for sid in SS.NEW:
        if sid not in on_card:
            bad.append(f"{sid} coded but on no card")
            continue
        vid, s = on_card[sid]
        if s["status"] not in RUNNABLE:
            bad.append(f"{sid} coded but its card says {s['status']!r}")
        if SS.VIDEO[sid] != vid:
            bad.append(f"{sid} registry video {SS.VIDEO[sid]} but card {vid}")
        if sid in not_coded:
            bad.append(f"{sid} coded and also listed as not coded")
    for sid, (vid, s) in on_card.items():
        if sid in SS.NEW:
            continue
        if sid not in not_coded:
            bad.append(f"{sid} ({vid}) is on a card but neither coded nor listed as not coded (card status {s['status']!r})")
            continue
        st = not_coded[sid][0]
        if st not in ("incomplete", "duplicate", "concept", "blocked"):
            bad.append(f"{sid} not-coded status {st!r} is not one of incomplete / duplicate / concept / blocked")
        if s["status"] in RUNNABLE:
            bad.append(f"{sid} card says {s['status']!r} but it has no account ({st})")
        if st == "duplicate" and not not_coded[sid][2]:
            bad.append(f"{sid} duplicate without 'duplicate of'")
    for sid in not_coded:
        if sid not in on_card:
            bad.append(f"{sid} listed as not coded but on no card")
    picks = []
    for f in sorted((HERE / "catalogue").glob("picks_J*.tsv")):
        for ln in f.read_text(encoding="utf-8").splitlines()[1:]:
            if ln.strip():
                picks.append(ln.split("\t")[0].strip())
    for vid in picks:
        if vid not in videos:
            bad.append(f"picked video {vid} has no outcome in VIDEOS")
        elif vid in cards and videos[vid][3] in ("no transcript", "unreadable") and cards[vid]["strategies"]:
            bad.append(f"{vid} has strategies but its outcome says {videos[vid][3]!r}")
    for vid in cards:
        if vid not in picks:
            bad.append(f"card {vid} is not a picked video")
    chk = {}
    for f in sorted((HERE / "results").glob("checks_J*.json")):
        chk.update(json.loads(f.read_text(encoding="utf-8")).get("results", {}))
    for sid in SS.NEW:
        r = chk.get(sid)
        if r is None:
            bad.append(f"{sid} has no check result")
        elif r.get("error") or not r.get("lookahead_ok") or r.get("fill_problems"):
            bad.append(f"{sid} check failed: {r.get('error') or 'look-ahead' if not r.get('lookahead_ok') else 'fills'}")
    for b in bad:
        print("PROBLEM", b)
    print(f"coded {len(SS.NEW)}, not coded {len(not_coded)}, cards {len(cards)}, picked {len(picks)}, logged {len(videos)}, "
          f"problems {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
