"""Search over everything World Market Info stores. LEXICAL: MongoDB text indexes with English stemming (a word
must appear, or share a stem; synonyms and meaning are not matched). The answer always says so."""

from __future__ import annotations

import re

from . import config as C
from .store import col

MODE = "lexical: MongoDB text indexes (English stemming); not semantic search"

# type -> (title field, text field for the snippet, extra projected fields)
TYPES = {
    "claims": ("text", "explanation", ["category", "class", "strength", "evidence"]),
    "concepts": ("title", "body", ["category", "summary"]),
    "sources": ("title", "summary", ["kind", "publisher", "url", "published", "access_status", "authority"]),
    "segments": ("text", "text", ["video_id", "start_s", "url", "lang"]),
    "videos": ("title", "summary", ["channel", "url", "published", "language", "access"]),
    "techniques": ("name", "summary", ["family", "evidence_level"]),
    "cards": ("name", "summary", ["family", "lifecycle", "testability"]),
    "cases": ("title", "summary", ["start", "end"]),
    "events": ("title", "notes", ["kind", "at"]),
    "experiments": ("title", "summary", ["analysis", "computed_at", "latest"]),
}


def _snippet(text: str, terms: list[str], width: int = 150) -> str:
    text = re.sub(r"\s+", " ", str(text or ""))
    low = text.lower()
    pos = min([p for p in (low.find(t) for t in terms) if p >= 0] or [0])
    a = max(0, pos - width // 3)
    return ("…" if a else "") + text[a:a + width] + ("…" if a + width < len(text) else "")


async def search(db, asset: str, q: str, types: list[str] | None = None, limit: int = 40,
                 category: str | None = None, claim_class: str | None = None, lang: str | None = None,
                 source_id: str | None = None, since: str | None = None, until: str | None = None) -> dict:
    q = (q or "").strip()[:300]
    if not q:
        return {"mode": MODE, "q": q, "results": [], "counts": {}}
    terms = [t.lower() for t in re.findall(r"[\wऀ-ॿ-]{3,}", q)][:12]
    want = [t for t in (types or TYPES) if t in TYPES]
    out, counts = [], {}
    for typ in want:
        title_f, text_f, extra = TYPES[typ]
        filt = {"$text": {"$search": q}, "asset": asset, "retired": {"$ne": True}}
        if category and typ in ("claims", "concepts"):
            filt["category"] = category
        if claim_class and typ == "claims":
            filt["class"] = claim_class
        if lang and typ in ("segments", "videos"):
            filt["lang" if typ == "segments" else "language"] = lang
        if source_id and typ == "claims":
            filt["evidence.source_id"] = source_id
        if (since or until) and typ in ("sources", "videos"):
            rng = {}
            if since:
                rng["$gte"] = since
            if until:
                rng["$lte"] = until
            filt["published"] = rng
        proj = {"score": {"$meta": "textScore"}, title_f: 1, text_f: 1, **{f: 1 for f in extra}}
        try:
            rows = await col(db, typ).find(filt, proj).sort([("score", {"$meta": "textScore"})]).limit(limit).to_list(limit)
        except Exception as exc:  # noqa: BLE001 - a missing text index on one collection never breaks the search
            counts[typ] = f"unavailable ({str(exc)[:80]})"
            continue
        counts[typ] = len(rows)
        for r in rows:
            item = {"type": typ, "id": r["_id"], "title": str(r.get(title_f) or "")[:220], "score": round(r["score"], 3),
                    "snippet": _snippet(r.get(text_f) or r.get(title_f), terms)}
            for f in extra:
                if f == "evidence":
                    item["sources"] = sorted({e.get("source_id") for e in r.get("evidence") or [] if e.get("source_id")})
                elif f in r:
                    item[f] = r[f]
            out.append(item)
    out.sort(key=lambda x: -x["score"])
    return {"mode": MODE, "q": q, "results": out[:limit], "counts": counts, "asset": asset}
