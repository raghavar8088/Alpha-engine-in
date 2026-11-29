"""Strategy research cards out of World Market Info, with their provenance: JSON (machine-readable, the stored schema)
and Markdown (readable). Each card's sources are resolved to title / publisher / URL; every rule keeps its label
(stated / inferred / proposed / unspecified) and its source reference. No secret or internal setting is exported."""

from __future__ import annotations

import time

from . import config as C
from .store import col

RULES = ("regime_filter", "entry", "entry_timing", "order_type", "stop", "target", "exit", "sizing", "max_hold",
         "reentry", "no_trade", "costs")
DROP = ("hash",)


async def _cards(db, asset):
    cards = await col(db, "cards").find({"asset": asset, "retired": {"$ne": True}}).sort("_id", 1).to_list(500)
    ids = {s.get("source_id") for c in cards for s in c.get("sources") or []}
    for c in cards:
        for k in RULES:
            r = c.get(k) or {}
            if isinstance(r.get("source_ref"), dict):
                ids.add(r["source_ref"].get("source_id"))
    ids.discard(None)
    src = {s["_id"]: {"id": s["_id"], "title": s.get("title"), "publisher": s.get("publisher"), "url": s.get("url"),
                      "kind": s.get("kind")}
           for s in await col(db, "sources").find({"_id": {"$in": sorted(ids)}}).to_list(1000)}
    for v in await col(db, "videos").find({"_id": {"$in": sorted(ids)}}).to_list(1000):
        src[v["_id"]] = {"id": v["_id"], "title": v.get("title"), "publisher": v.get("channel"), "url": v.get("url"),
                         "kind": "creator_video"}
    return cards, src


async def cards_json(db, asset: str) -> dict:
    cards, src = await _cards(db, asset)
    st = await col(db, "settings").find_one({"_id": "settings"}, {"seed": 1}) or {}
    return {"schema": "world_market_info.strategy_card", "schema_version": C.SCHEMA_VERSION, "asset": asset,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rule_labels": C.RULE_LABELS,
            "lifecycle_states": list(C.CARD_STATES), "knowledge_base_digest": (st.get("seed") or {}).get("digest"),
            "note": "Research cards, not executable strategies; live activation is outside this module's authority.",
            "cards": [{**{k: v for k, v in c.items() if k not in DROP}, "id": c["_id"],
                       "resolved_sources": [src.get(s.get("source_id")) for s in c.get("sources") or []]}
                      for c in cards], "sources": src}


def _rule_md(name, r) -> str:
    if not isinstance(r, dict):
        return f"- **{name}**: (missing)"
    lab = C.RULE_LABELS.get(r.get("label"), r.get("label"))
    ref = r.get("source_ref") or {}
    where = f" — {ref.get('source_id')} @ {ref.get('locator')}" if ref else ""
    val = r.get("value") if r.get("value") not in (None, "") else "—"
    return f"- **{name}**: {val} _({lab}{where})_"


async def cards_markdown(db, asset: str) -> str:
    cards, src = await _cards(db, asset)
    out = [f"# {asset} strategy research cards", "",
           f"Exported {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. Research cards, not executable strategies. "
           "Every rule is labelled: stated by the source, inferred from its evidence, proposed by the researcher, or "
           "unspecified.", ""]
    for c in cards:
        out += [f"## {c.get('name')} (`{c['_id']}`, v{c.get('card_version')})", "",
                f"Family: {c.get('family')} · Instrument: {c.get('instrument')} on {c.get('venue')} · Direction: "
                f"{c.get('direction')} · Timeframes: {', '.join(c.get('timeframes') or [])} · Lifecycle: "
                f"**{c.get('lifecycle')}**" + (f" · researcher variant of `{c.get('parent')}`" if c.get("is_variant") else ""),
                "", str(c.get("normalized") or ""), ""]
        for ind in c.get("indicators") or []:
            out.append(_rule_md(f"indicator {ind.get('name')}", ind))
        for k in RULES:
            out.append(_rule_md(k.replace("_", " "), c.get(k)))
        if c.get("missing"):
            out += ["", "Missing: " + "; ".join(c["missing"])]
        if c.get("ambiguities"):
            out += ["", "Ambiguous: " + "; ".join(c["ambiguities"])]
        out += ["", "Testability: " + str(c.get("testability")), "", "Sources:"]
        for s in c.get("sources") or []:
            r = src.get(s.get("source_id")) or {}
            out.append(f"- {r.get('title') or s.get('source_id')} ({r.get('publisher') or '?'}) — {s.get('locator')} — "
                       f"{r.get('url') or ''}")
        out.append("")
    return "\n".join(out)
