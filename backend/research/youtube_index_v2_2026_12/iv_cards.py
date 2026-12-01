"""Imports the Index option buying Version 2 readings into the Trading Video Lab (the YouTube Analyzer's engine) as strategy cards: one
card per coded strategy's source video, written as card.draft.json in that video's evidence folder and imported through
the Lab's own route (POST /api/cards/<id>/import, which checks the schema and the timestamps). A card carries only the
rules quoted from its own video (each at the caption where its quote starts) plus the assumptions; rules quoted from a
cited video stay on the app card. Nothing in the Lab is deleted.
    python -I iv_cards.py [--dry] [SID,SID]
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import iv_quotes as Q  # noqa: E402
import iv_spec as S  # noqa: E402

API = "http://127.0.0.1:8765"


def hms(sec: int) -> str:
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


KIND = {"strike": "setup", "size": "sizing", "risk": "management"}          # this study's kinds -> the Lab's schema


def card_for(s: dict) -> dict:
    v = s["video"]
    rules, n = [], 0
    for r in s["rules"]:
        times = []
        if r["tag"] != "A":
            own = [t for t in r["times"] if t[0] == v]
            if not own:
                continue                                   # quoted from another video: kept on the app card only
            e = Q.exact(v, r["quote"], own[0][1])
            if e is None:
                continue
            times = [hms(e)]
        n += 1
        rules.append({"id": f"R{n}", "kind": KIND.get(r["kind"], r["kind"]), "text": r["text"], "tag": r["tag"], "timestamps": times,
                      "quote": r["quote"] if r["tag"] != "A" else ""})
    vague = []
    for term, at, why, coded in s.get("vague", []):
        if at and at[0] == v:
            vague.append({"term": term, "rule_id": "", "timestamp": hms(Q.sec_of(at[1])), "why": why, "suggestion": coded})
    return {
        "strategy_name": f"{s['id']} {s['name']}",
        "summary": s["summary"],
        "instruments": [{"name": "NIFTY options (the app's recorded NIFTY option chain on the desk)", "as_taught": True}],
        "timeframes": s["timeframes"],
        "style": "intraday",
        "rules": rules,
        "vague_terms": vague,
        "claims": [], "examples": [], "promotions": [], "on_screen_only": [], "unclear": [],
        "testability": {"status": "with_assumptions",
                        "reasons": ["Index option buying Version 2 (desk source youtube_index_v2): coded with the A rules shown; look-ahead and fill checks pass; backtested on the recorded NIFTY chain (a short sample)"]},
    }


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = set(args[0].split(",")) if args else None
    dry = "--dry" in sys.argv
    bad = 0
    for s in S.STRATEGIES:
        if only and s["id"] not in only:
            continue
        f = Q._folder(s["video"])
        if f is None:
            print("no evidence for", s["video"]); bad += 1
            continue
        if any(p.name.startswith("card") and p.name != "card.draft.json" for p in f.iterdir()):
            print("skip", s["id"], s["video"], "(the Lab already holds a card file for it)")
            continue
        c = card_for(s)
        if dry:
            print(s["id"], s["video"], len(c["rules"]), "rules", sum(1 for r in c["rules"] if r["timestamps"]), "timed")
            continue
        (f / "card.draft.json").write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8")
        req = urllib.request.Request(f"{API}/api/cards/{s['video']}/import", data=b"{}", method="POST",
                                     headers={"content-type": "application/json", "origin": API})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.loads(r.read().decode("utf-8"))
            w = ((j.get("record") or {}).get("built") or j.get("built") or {}).get("warnings") or []
            print(s["id"], s["video"], "imported", ("warnings: " + "; ".join(w)[:200]) if w else "")
        except Exception as e:  # noqa: BLE001
            bad += 1
            body = getattr(e, "read", lambda: b"")().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
            print("ERROR", s["id"], s["video"], e, body)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
