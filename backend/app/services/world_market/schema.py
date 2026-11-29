"""Validation of every curated item, and the content hash that dedups them.

`validate(kind, item)` returns a list of problems (empty = valid). `cross_check(seed)` checks the references between
items: every claim's evidence points at a stored source, every card rule that says it was stated or inferred names
its source, every variant names its parent. Nothing here touches the database."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

from . import config as C

VOLATILE = {"_id", "version", "created_at", "updated_at", "imported_at", "hash", "retired", "retired_at",
            "schema_version", "seen_at"}
# a prefix, a dot, then letters/digits/._:- (case kept: YouTube ids are case-sensitive and may start with - or _)
ID_RE = re.compile(r"^[a-z]{2,6}\.[A-Za-z0-9_-][A-Za-z0-9._:-]{1,120}$")
PREFIX = {"sources": "src", "concepts": "con", "claims": "clm", "techniques": "tec", "cards": "card", "cases": "case",
          "events": "evt", "videos": "yt"}
KINDS = tuple(PREFIX)


def content_hash(item: dict) -> str:
    body = {k: v for k, v in item.items() if k not in VOLATILE}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                                     default=str).encode("utf-8")).hexdigest()


def _is_date(s) -> bool:
    if not isinstance(s, str) or not s:
        return False
    try:
        datetime.fromisoformat(s.replace("Z", "+00:00"))
        return True
    except ValueError:
        return bool(re.fullmatch(r"\d{4}(-\d{2})?", s))     # a year, or a year and month


def _need(item, keys, errs, where=""):
    for k in keys:
        v = item.get(k)
        if v is None or v == "" or v == []:
            errs.append(f"{where}{k} is missing")


def _enum(v, allowed, name, errs):
    if v not in allowed:
        errs.append(f"{name} {v!r} is not one of {', '.join(map(str, allowed))}")


def _strs(v, name, errs):
    if v is not None and not (isinstance(v, list) and all(isinstance(x, str) and x for x in v)):
        errs.append(f"{name} must be a list of non-empty strings")


def _excerpt(text, name, errs):
    if text is not None and (not isinstance(text, str) or len(text) > C.EXCERPT_MAX_CHARS):
        errs.append(f"{name} must be text of at most {C.EXCERPT_MAX_CHARS} characters (an excerpt, not a copy)")


def _common(kind, item, errs):
    i = item.get("id")
    if not isinstance(i, str) or not ID_RE.match(i) or not i.startswith(PREFIX[kind] + "."):
        errs.append(f"id {i!r} must look like {PREFIX[kind]}.lower-case-words")
    if item.get("asset") not in C.ASSETS:
        errs.append(f"asset {item.get('asset')!r} is not a configured asset")
    _strs(item.get("tags"), "tags", errs)
    rv = item.get("review")
    if rv is not None:
        if not isinstance(rv, dict):
            errs.append("review must be an object")
        else:
            _enum(rv.get("status"), C.REVIEW, "review.status", errs)
            if rv.get("verified_at") is not None and not _is_date(rv.get("verified_at")):
                errs.append("review.verified_at must be a date")


def _rule(r, name, errs, allow_missing=False):
    """A strategy-card rule: {value, label, source_ref?, note?}. stated/inferred name their source; unspecified has
    no value; proposed is the researcher's, never the creator's."""
    if r is None:
        if not allow_missing:
            errs.append(f"{name} is missing (use label 'unspecified' rather than leaving it out)")
        return
    if not isinstance(r, dict):
        errs.append(f"{name} must be an object")
        return
    lab = r.get("label")
    _enum(lab, C.RULE_LABELS, f"{name}.label", errs)
    if lab in ("stated", "inferred"):
        ref = r.get("source_ref")
        if not isinstance(ref, dict) or not ref.get("source_id") or not ref.get("locator"):
            errs.append(f"{name}: a {lab} rule needs source_ref {{source_id, locator}}")
        if r.get("value") in (None, ""):
            errs.append(f"{name}: a {lab} rule needs a value")
    if lab == "unspecified" and r.get("value") not in (None, ""):
        errs.append(f"{name}: an unspecified rule has no value (put a proposal in a researcher variant)")
    if lab == "proposed" and r.get("by") != "researcher":
        errs.append(f"{name}: a proposed rule must say by='researcher'")


def validate(kind: str, item: dict) -> list[str]:
    errs: list[str] = []
    if kind not in PREFIX:
        return [f"unknown kind {kind!r}"]
    if not isinstance(item, dict):
        return ["not an object"]
    _common(kind, item, errs)
    cat = item.get("category")
    if kind in ("concepts", "claims") or cat is not None:
        if cat not in C.CATEGORIES:
            errs.append(f"category {cat!r} is not one of {', '.join(C.CATEGORIES)}")

    if kind == "sources":
        _need(item, ("title", "kind", "url", "publisher", "access_status", "storage", "authority", "summary",
                     "intended_use", "retrieved_at"), errs)
        _enum(item.get("kind"), C.SOURCE_TYPES, "kind", errs)
        _enum(item.get("access_status"), C.ACCESS_STATUS, "access_status", errs)
        _enum(item.get("storage"), C.STORAGE_RIGHTS, "storage", errs)
        _enum(item.get("authority"), C.AUTHORITY, "authority", errs)
        if not str(item.get("url") or "").startswith(("https://", "http://", "internal:")):
            errs.append("url must be http(s) (or internal: for an internal study)")
        for k in ("published", "updated", "retrieved_at"):
            if item.get(k) is not None and not _is_date(item[k]):
                errs.append(f"{k} must be a date")
        for n, e in enumerate(item.get("excerpts") or []):
            if not isinstance(e, dict) or not e.get("loc"):
                errs.append(f"excerpts[{n}] needs loc")
            else:
                _excerpt(e.get("text"), f"excerpts[{n}].text", errs)
        _strs(item.get("categories"), "categories", errs)
        for c in item.get("categories") or []:
            if c not in C.CATEGORIES:
                errs.append(f"categories: {c!r} is not a category")

    elif kind == "concepts":
        _need(item, ("title", "summary", "body"), errs)
        _strs(item.get("claim_ids"), "claim_ids", errs)
        _strs(item.get("source_ids"), "source_ids", errs)

    elif kind == "claims":
        _need(item, ("text", "class", "explanation", "evidence", "strength", "scope"), errs)
        _enum(item.get("class"), C.CLAIM_CLASSES, "class", errs)
        _enum(item.get("strength"), C.STRENGTH, "strength", errs)
        sc = item.get("scope")
        if not isinstance(sc, dict) or "asset" not in sc:
            errs.append("scope must be an object with at least asset (and venue/period/timeframe/regime when they apply)")
        ev = item.get("evidence")
        if not isinstance(ev, list) or not ev:
            errs.append("evidence must list at least one source reference")
        for n, e in enumerate(ev or []):
            if not isinstance(e, dict):
                errs.append(f"evidence[{n}] must be an object")
                continue
            _need(e, ("source_id", "locator", "stance", "authority", "extraction"), errs, f"evidence[{n}].")
            _enum(e.get("stance"), C.STANCES, f"evidence[{n}].stance", errs)
            _enum(e.get("authority"), C.AUTHORITY, f"evidence[{n}].authority", errs)
            _enum(e.get("extraction"), C.EXTRACTION, f"evidence[{n}].extraction", errs)
            _excerpt(e.get("excerpt"), f"evidence[{n}].excerpt", errs)
        _strs(item.get("assumptions"), "assumptions", errs)
        _strs(item.get("limitations"), "limitations", errs)

    elif kind == "techniques":
        _need(item, ("name", "family", "summary", "mechanism", "observations", "conditions", "risk_controls",
                     "failure_conditions", "execution_requirements", "data_needed", "evidence_level", "testability"),
              errs)
        _enum(item.get("evidence_level"), C.EVIDENCE_LEVELS, "evidence_level", errs)
        for k in ("observations", "conditions", "risk_controls", "failure_conditions", "execution_requirements",
                  "data_needed"):
            _strs(item.get(k), k, errs)

    elif kind == "cards":
        _need(item, ("name", "family", "card_version", "instrument", "venue", "direction", "timeframes", "lifecycle",
                     "sources", "testability", "normalized"), errs)
        _enum(item.get("lifecycle"), C.CARD_STATES, "lifecycle", errs)
        if item.get("lifecycle") in ("evaluated", "paper_candidate") and not (item.get("validation") or {}).get("experiments"):
            errs.append("a card cannot be evaluated without the experiments that evaluated it")
        _enum(item.get("direction"), ("long", "short", "both"), "direction", errs)
        for k in ("regime_filter", "entry", "entry_timing", "order_type", "stop", "target", "exit", "sizing",
                  "max_hold", "reentry", "no_trade", "costs"):
            _rule(item.get(k), k, errs)
        for n, ind in enumerate(item.get("indicators") or []):
            if not isinstance(ind, dict) or not ind.get("name"):
                errs.append(f"indicators[{n}] needs a name")
            else:
                _rule({k: v for k, v in ind.items() if k != "name"}, f"indicators[{n}]", errs)
        for n, s in enumerate(item.get("sources") or []):
            if not isinstance(s, dict) or not s.get("source_id") or not s.get("locator"):
                errs.append(f"sources[{n}] needs source_id and locator")
        for n, w in enumerate(item.get("original_wording") or []):
            if not isinstance(w, dict) or not w.get("source_id") or not w.get("locator"):
                errs.append(f"original_wording[{n}] needs source_id and locator")
            else:
                _excerpt(w.get("text"), f"original_wording[{n}].text", errs)
        if item.get("is_variant"):
            if not item.get("parent"):
                errs.append("a researcher variant must name its parent card")
            if any((item.get(k) or {}).get("label") == "stated" for k in ("entry", "stop", "target", "exit")
                   if item.get(k) is not None and isinstance(item.get(k), dict) and item.get(k).get("changed")):
                errs.append("a changed rule in a variant cannot be labelled stated")
        _strs(item.get("missing"), "missing", errs)
        _strs(item.get("ambiguities"), "ambiguities", errs)

    elif kind == "cases":
        _need(item, ("title", "start", "summary", "timeline", "lessons", "limits", "source_ids"), errs)
        for n, t in enumerate(item.get("timeline") or []):
            if not isinstance(t, dict) or not _is_date(t.get("at")) or not t.get("what"):
                errs.append(f"timeline[{n}] needs at (a date) and what")
            elif not t.get("source_ids"):
                errs.append(f"timeline[{n}] needs source_ids (a verified timeline)")
        if not _is_date(item.get("start")):
            errs.append("start must be a date")

    elif kind == "events":
        _need(item, ("title", "kind", "at", "source_ids"), errs)
        if not _is_date(item.get("at")):
            errs.append("at must be a date")

    elif kind == "videos":
        _need(item, ("video_id", "url", "title", "channel", "access", "transcript", "discovery", "extraction"), errs)
        acc = item.get("access") or {}
        _enum(acc.get("transcript"), ("full_captions", "auto_captions", "user_supplied", "none", "partial"),
              "access.transcript", errs)
        _enum(acc.get("frames"), ("not_inspected", "sampled", "inspected"), "access.frames", errs)
        if acc.get("transcript") == "none" and item.get("rules"):
            errs.append("rules cannot be extracted from a video whose transcript was not accessed")
        starts = set()
        for n, s in enumerate(item.get("segments") or []):
            if not isinstance(s, dict) or not isinstance(s.get("start_s"), (int, float)) or not s.get("text"):
                errs.append(f"segments[{n}] needs start_s and text")
            else:
                _excerpt(s.get("text"), f"segments[{n}].text", errs)
                if int(s["start_s"]) in starts:      # a segment's id is video@start: two at one second would collide
                    errs.append(f"segments[{n}]: a second segment starts at {int(s['start_s'])} s")
                starts.add(int(s["start_s"]))
        for n, r in enumerate(item.get("rules") or []):
            if not isinstance(r, dict) or not r.get("text") or r.get("label") not in C.RULE_LABELS:
                errs.append(f"rules[{n}] needs text and a rule label")
            elif r.get("label") in ("stated", "inferred") and not isinstance(r.get("at_s"), (int, float)):
                errs.append(f"rules[{n}]: a {r.get('label')} rule needs at_s (its timestamp)")
    return errs


def cross_check(seed: dict[str, list[dict]]) -> list[str]:
    """References between items. `seed` maps kind -> items."""
    errs = []
    ids = {k: {x.get("id") for x in seed.get(k, [])} for k in KINDS}
    sources = ids["sources"] | ids["videos"]           # a video is a source too
    for kind in KINDS:
        seen = set()
        for x in seed.get(kind, []):
            if x.get("id") in seen:
                errs.append(f"{kind}: {x.get('id')} appears twice")
            seen.add(x.get("id"))
    for c in seed.get("claims", []):
        for e in c.get("evidence") or []:
            if e.get("source_id") not in sources:
                errs.append(f"{c['id']}: evidence names unknown source {e.get('source_id')}")
    for c in seed.get("concepts", []):
        for s in c.get("source_ids") or []:
            if s not in sources:
                errs.append(f"{c['id']}: unknown source {s}")
        for s in c.get("claim_ids") or []:
            if s not in ids["claims"]:
                errs.append(f"{c['id']}: unknown claim {s}")
    for t in seed.get("techniques", []):
        for s in t.get("claim_ids") or []:
            if s not in ids["claims"]:
                errs.append(f"{t['id']}: unknown claim {s}")
        for s in t.get("source_ids") or []:
            if s not in sources:
                errs.append(f"{t['id']}: unknown source {s}")
    for card in seed.get("cards", []):
        refs = [s.get("source_id") for s in card.get("sources") or []]
        refs += [w.get("source_id") for w in card.get("original_wording") or []]
        for k, v in card.items():
            if isinstance(v, dict) and isinstance(v.get("source_ref"), dict):
                refs.append(v["source_ref"].get("source_id"))
        for ind in card.get("indicators") or []:
            if isinstance(ind.get("source_ref"), dict):
                refs.append(ind["source_ref"].get("source_id"))
        for s in refs:
            if s not in sources:
                errs.append(f"{card['id']}: unknown source {s}")
        if card.get("is_variant") and card.get("parent") not in ids["cards"]:
            errs.append(f"{card['id']}: parent {card.get('parent')} is not a card")
        if card.get("technique") and card["technique"] not in ids["techniques"]:
            errs.append(f"{card['id']}: unknown technique {card['technique']}")
    for kind in ("cases", "events"):
        for x in seed.get(kind, []):
            for s in x.get("source_ids") or []:
                if s not in sources:
                    errs.append(f"{x['id']}: unknown source {s}")
            for t in x.get("timeline") or []:
                for s in t.get("source_ids") or []:
                    if s not in sources:
                        errs.append(f"{x['id']}: timeline names unknown source {s}")
    return errs
