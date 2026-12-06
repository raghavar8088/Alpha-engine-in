"""Imports the list-J readings (Version 2 batch 2) into the Trading Video Lab (the YouTube Analyzer's engine) as strategy
cards, so they show in the Analyzer: one card per video that gave a coded strategy, written as card.draft.json in that
video's evidence folder and imported through the Lab's own route (POST /api/cards/<id>/import, which checks the schema
and the timestamps). When one video gave several strategies, its card holds all of them, each rule marked with its
strategy id. A card carries the rules quoted from the video (each at the caption where its quote starts) plus the
assumptions. A video the Lab already holds a card for is skipped; nothing in the Lab is deleted.
Needs the Lab running on 127.0.0.1:8765 (node server.mjs in youtube-video-explainer-reviewed; stop it afterwards).
    python -I sj_cards.py [--dry] [VIDEO,VIDEO]
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import sj_quotes as Q  # noqa: E402
import sj_strategies as SS  # noqa: E402
import ze_cardlib as CL  # noqa: E402

CL.HERE = HERE
API = "http://127.0.0.1:8765"
KIND = {"session": "management", "no_trade": "filter"}      # card kinds the Lab's schema names differently
LAB_KINDS = {"market", "timeframe", "indicator", "setup", "entry", "stop", "target", "exit", "management", "sizing", "filter"}


def hms(sec: int) -> str:
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


def card_for(vid: str, c: dict) -> dict | None:
    strategies = [s for s in c["strategies"] if s["sid"] in SS.NEW]
    if not strategies:
        return None
    rules, n = [], 0
    for s in strategies:
        for r in s["rules"]:
            times = []
            if r["tag"] != "A":
                if not r["times"]:
                    continue
                at = Q.locate(vid, r["quote"])
                if not at:
                    continue
                best = min(at, key=lambda x: abs(x - Q.sec_of(r["times"][0])))
                times = [hms(best)]
            n += 1
            kind = KIND.get(r["kind"], r["kind"])
            rules.append({"id": f"R{n}", "kind": kind if kind in LAB_KINDS else "setup", "tag": r["tag"], "timestamps": times,
                          "text": (f"[{s['sid']}] " if len(strategies) > 1 else "") + r["text"],
                          "quote": r["quote"] if r["tag"] != "A" else ""})
    vague = [{"term": v["term"], "rule_id": "", "timestamp": hms(Q.sec_of(v["at"])) if v["at"] else "", "why": v["why"],
              "suggestion": v["suggestion"]} for v in c["vague"]]
    name = " + ".join(f"{s['sid']} {s['name']}" for s in strategies)
    return {
        "strategy_name": name[:300],
        "summary": c["summary"],
        "instruments": [{"name": x, "as_taught": True} for x in (c["instruments"] or ["NSE stocks"])],
        "timeframes": c["timeframes"],
        "style": c["style"] or "intraday",
        "rules": rules,
        "vague_terms": vague,
        "claims": [], "examples": [], "promotions": [], "on_screen_only": [], "unclear": c["unclear"],
        "testability": {"status": "with_assumptions" if any(r["tag"] == "A" for r in rules) else "ready",
                        "reasons": ["Version 2 batch 2 (list J, desk source youtube_v2): coded with the A rules shown; look-ahead and "
                                    "fill checks pass; not backtested (the owner's instruction); paper trading Rs 10 lakh each"]},
    }


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = set(args[0].split(",")) if args else None
    dry = "--dry" in sys.argv
    bad = 0
    vids = sorted({SS.VIDEO[s] for s in SS.NEW})
    for vid in vids:
        if only and vid not in only:
            continue
        f = Q._folder(vid)
        if f is None:
            print("no evidence for", vid)
            bad += 1
            continue
        if any(p.name.startswith("card") and p.name != "card.draft.json" for p in f.iterdir()):
            print("skip", vid, "(the Lab already holds a card file for it)")
            continue
        card = card_for(vid, CL.parse(vid))
        if card is None:
            continue
        if dry:
            print(vid, len(card["rules"]), "rules", sum(1 for r in card["rules"] if r["timestamps"]), "timed |", card["strategy_name"][:80])
            continue
        (f / "card.draft.json").write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        req = urllib.request.Request(f"{API}/api/cards/{vid}/import", data=b"{}", method="POST",
                                     headers={"content-type": "application/json", "origin": API})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.loads(r.read().decode("utf-8"))
            w = ((j.get("record") or {}).get("built") or j.get("built") or {}).get("warnings") or []
            print(vid, "imported", ("warnings: " + "; ".join(w)[:200]) if w else "")
        except Exception as e:  # noqa: BLE001
            bad += 1
            body = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
            print("ERROR", vid, e, body)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
