"""Build the curated knowledge base: kb_*.py -> kb/*.json, validated item by item and across references.

    python research/world_market_info/kb_build.py           # validate and write kb/*.json
    python research/world_market_info/kb_build.py --check   # validate only

The JSON files are what the module imports (app/services/world_market/seed.py), so the build refuses to write
anything while a single problem remains. Coverage against the taxonomy's sub-topics is printed honestly: a topic
no article covers is listed as a gap."""

import importlib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))          # backend/, for app.services.world_market

from app.services.world_market import config as C, seed as SEED  # noqa: E402

PARTS = {"sources": ("kb_sources", "SOURCES"), "videos": ("kb_videos", "VIDEOS"), "claims": ("kb_claims", "CLAIMS"),
         "concepts": ("kb_concepts", "CONCEPTS"), "techniques": ("kb_techniques", "TECHNIQUES"),
         "cards": ("kb_cards", "CARDS"), "cases": ("kb_cases", "CASES"), "events": ("kb_events", "EVENTS")}


def collect() -> dict:
    out = {}
    for kind, (mod, name) in PARTS.items():
        try:
            out[kind] = list(getattr(importlib.import_module(mod), name))
        except ModuleNotFoundError as e:
            if e.name != mod:
                raise
            print(f"  ({mod}.py not written yet: {kind} empty)")
            out[kind] = []
    return out


def coverage(seed: dict) -> tuple[dict, list]:
    covered = {}
    for c in seed["concepts"]:
        for t in c.get("topics") or []:
            covered.setdefault(t, []).append(c["id"])
    gaps = []
    for cat, topics in C.TOPICS.items():
        for key in topics:
            if f"{cat}.{key}" not in covered:
                gaps.append(f"{cat}.{key}")
    return covered, gaps


def topic_problems(seed: dict) -> list:
    known = {f"{cat}.{k}" for cat, t in C.TOPICS.items() for k in t}
    errs = []
    for c in seed["concepts"]:
        for t in c.get("topics") or []:
            if t not in known:
                errs.append(f"concepts/{c['id']}: unknown topic {t}")
    return errs


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9%$.,;:()/<>=*+'-]+", " ", t)).strip()


def _found(quote: str, hay: str) -> bool:
    """Every part of a quote (parts are separated by '...') appears in the haystack, in order."""
    pos = 0
    for part in (_norm(p) for p in re.split(r"\s*(?:\.\.\.|…)\s*", quote) if p.strip()):
        i = hay.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True


def quote_problems(seed: dict) -> list:
    """Citation integrity: a quote (verbatim or a close paraphrase) must be found in what the module STORES for its
    source - the source's excerpts, or the cited video's segments - so the citation can be checked on the server.
    Summaries and inferences are not quotes and are shown as such."""
    store = {s["id"]: _norm(" || ".join(x.get("text") or "" for x in s.get("excerpts") or [])) for s in seed["sources"]}
    store.update({v["id"]: _norm(" || ".join(s.get("text") or "" for s in v.get("segments") or [])) for v in seed["videos"]})
    errs = []

    def chk(where, sid, text, extraction):
        if text and extraction in ("verbatim", "close_paraphrase") and sid in store and not _found(text, store[sid]):
            errs.append(f"{where}: quote not in the stored text of {sid}: {text[:80]!r}")

    for c in seed["claims"]:
        for e in c.get("evidence") or []:
            chk(f"claims/{c['id']}", e.get("source_id"), e.get("excerpt"), e.get("extraction"))
    for card in seed["cards"]:
        for w in card.get("original_wording") or []:
            chk(f"cards/{card['id']}", w.get("source_id"), w.get("text"), "verbatim")
    return errs


def main(check_only=False) -> int:
    seed = collect()
    errs = SEED.check_seed(seed) + topic_problems(seed) + quote_problems(seed)
    counts = {k: len(v) for k, v in seed.items()}
    print("counts:", json.dumps(counts))
    print("claims by class:", dict(Counter(c["class"] for c in seed["claims"])))
    print("claims by category:", dict(Counter(c["category"] for c in seed["claims"])))
    if seed["cards"]:
        print("cards by lifecycle:", dict(Counter(c["lifecycle"] for c in seed["cards"])))
    covered, gaps = coverage(seed)
    total = sum(len(t) for t in C.TOPICS.values())
    print(f"topics covered: {total - len(gaps)} of {total}; gaps: {', '.join(gaps) or 'none'}")
    if errs:
        print(f"\n{len(errs)} problem(s):")
        for e in errs[:300]:
            print("  -", e)
        return 1
    if not check_only:
        out = SEED.SEED_DIR
        out.mkdir(parents=True, exist_ok=True)
        for kind, items in seed.items():
            items = sorted(items, key=lambda x: x["id"])
            (out / SEED.FILES[kind]).write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (out / "MANIFEST.json").write_text(json.dumps({"digest": SEED.digest(seed), "counts": counts,
                                                       "topics_covered": total - len(gaps), "topics_total": total,
                                                       "topic_gaps": gaps}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out} (digest {SEED.digest(seed)[:16]})")
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
