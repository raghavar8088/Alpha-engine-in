"""Tally of the readings (read/<id>.json): verdicts, categories, and every complete strategy with its overlap notes.
    python -I g100_tally.py            -> counts + the complete strategies
    python -I g100_tally.py --all      -> also the not-complete videos with their reason
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(encoding="utf-8")

reads = []
for p in sorted((HERE / "read").glob("*.json")):
    try:
        reads.append(json.loads(p.read_text(encoding="utf-8")))
    except Exception as e:  # noqa: BLE001
        print("BAD", p.name, e)
v = Counter(d.get("verdict") for d in reads)
print(len(reads), "videos read:", dict(v))
cats = Counter()
rows = []
for d in reads:
    if d.get("verdict") != "complete":
        continue
    for s in d.get("strategies") or []:
        cats[s.get("category")] += 1
        rows.append((s.get("category") or "?", d["video"], d.get("channel", ""), s.get("name", ""),
                     ",".join(s.get("timeframes") or []), len(s.get("gaps") or []), ",".join(s.get("similar_existing") or [])))
print("complete strategies by category:", dict(cats))
for r in sorted(rows):
    print(f"{r[0]:<12} {r[1]} | {r[2][:22]:<22} | tf {r[4]:<10} | gaps {r[5]:>2} | sim {r[6]}\n      {r[3][:200]}")
if "--all" in sys.argv:
    print()
    for d in reads:
        if d.get("verdict") != "complete":
            print(f"{d.get('verdict'):<14} {d['video']} | {d.get('channel', '')[:22]:<22} | {(d.get('why') or '')[:150]}")
