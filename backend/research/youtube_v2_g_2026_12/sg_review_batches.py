"""Splits list G's review into batches for the reviewers (REVIEW_G.md): every coded strategy, and every not-coded method
marked incomplete or concept that is not an option or gold method, grouped by video (a reviewer reads each transcript
once), balanced by transcript length and item count.

    python -I sg_review_batches.py [batches=8]   -> logs/review/batches_G.json + one line per batch
"""

from __future__ import annotations

import importlib
import inspect
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import sg_strategies as SS  # noqa: E402

EVIDENCE = Path(r"D:\INDIAN MARKET\youtube-video-explainer-reviewed\evidence")
ASK = {"G33-05", "G36-03", "G52-01", "G62-02", "G65-03", "G65-05"}   # the pattern's doubtful hits: the reviewer decides
OPTION = re.compile(r"option|straddle|strangle|butterfly|condor|spread|premium|strike|\bCE\b|\bPE\b|expiry|\bgold\b|xau|mcx",
                    re.I)


def evidence(vid: str) -> Path | None:
    dirs = sorted(EVIDENCE.glob(f"{vid}-*"), key=lambda p: int(p.name.rsplit("-", 1)[1]) if p.name.rsplit("-", 1)[1].isdigit() else 0)
    return dirs[-1] if dirs else None


def words(vid: str) -> int:
    d = evidence(vid)
    t = d / "transcript.txt" if d else None
    return len(t.read_text(encoding="utf-8", errors="replace").split()) if t and t.exists() else 0


def card_sids() -> dict[str, tuple[str, str]]:
    out = {}
    for p in (HERE / "cards").glob("*.txt"):
        s = p.read_text(encoding="utf-8")
        mod = (re.search(r"^module\s+(.*)$", s, re.M) or [None, ""])[1].strip()
        for m in re.finditer(r"^= (\S+) \|\s*(.*)$", s, re.M):
            out[m.group(1)] = (p.stem, mod, m.group(2))
    return out


def main(n_batches: int = 8) -> None:
    cards = card_sids()
    per_video: dict[str, list[dict]] = {}
    for sid in SS.NEW:
        rec = SS.YS.STRATEGIES[sid]
        fn = rec.fn
        mod = inspect.getmodule(fn)
        src = Path(inspect.getsourcefile(fn)).name
        rec_line = next((i for i, ln in enumerate(Path(inspect.getsourcefile(fn)).read_text(encoding="utf-8").splitlines(), 1)
                         if f'sid="{sid}"' in ln or f"sid='{sid}'" in ln), 0)
        per_video.setdefault(rec.video, []).append({
            "sid": sid, "kind": "coded", "file": src, "fn": fn.__name__, "fn_line": fn.__code__.co_firstlineno,
            "record_line": rec_line, "name": rec.name[:140], "module": mod.__name__})
    skipped = []
    for k in (2, 3, 4):
        spec = importlib.import_module(f"sg_spec_w{k}")
        for sid, (status, why, dup) in spec.NOT_CODED.items():
            if status not in ("incomplete", "concept"):
                continue
            vid, vmod, name = cards.get(sid, ("", "", ""))
            if not vid:
                skipped.append(f"{sid}: no card")
                continue
            if sid not in ASK and (vmod in ("options", "prelive-selling") or OPTION.search(why) or OPTION.search(name)):
                skipped.append(f"{sid}: option / gold ({status}) - {name[:70]} | {why[:60]}")
                continue
            per_video.setdefault(vid, []).append({"sid": sid, "kind": "not_coded", "status": status, "reason": why[:300],
                                                  "name": name[:160], "file": f"sg_spec_w{k}.py"})
    videos = []
    for vid, items in per_video.items():
        w = words(vid)
        d = evidence(vid)
        cost = w + 600 * sum(1 for i in items if i["kind"] == "coded") + 250 * sum(1 for i in items if i["kind"] == "not_coded")
        videos.append({"video": vid, "evidence": str(d) if d else "", "words": w, "cost": cost, "items": items})
    videos.sort(key=lambda v: -v["cost"])
    batches = [{"name": f"G-R{i + 1:02d}", "cost": 0, "videos": []} for i in range(n_batches)]
    for v in videos:
        b = min(batches, key=lambda b: b["cost"])
        b["videos"].append(v)
        b["cost"] += v["cost"]
    out = HERE / "logs" / "review"
    out.mkdir(parents=True, exist_ok=True)
    (out / "batches_G.json").write_text(json.dumps(batches, indent=1, ensure_ascii=False), encoding="utf-8")
    for b in batches:
        items = [i for v in b["videos"] for i in v["items"]]
        print(f"{b['name']}: {len(b['videos'])} videos, {sum(v['words'] for v in b['videos'])} words, "
              f"{sum(1 for i in items if i['kind'] == 'coded')} coded + {sum(1 for i in items if i['kind'] == 'not_coded')} not coded")
    print("items", sum(len(v["items"]) for v in videos), "| videos", len(videos), "| left out", len(skipped))
    print("  " + "\n  ".join(skipped[:80]))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
