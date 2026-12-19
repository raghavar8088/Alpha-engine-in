"""Research -> strategies, continuously.

analyse()      reads the module's whole research base (claims, concepts, sources, videos, techniques, cards, cases,
               events, experiments) and states, for every item that shapes a strategy, which strategies use it and
               how (supports / contradicts / context) - the Research Insights tab.
watch()        every 30 minutes: items added to the research base since the last look are triaged. A new or revised
               strategy card whose technique has a rule template becomes a CANDIDATE version (its stated numbers
               parsed into the template's parameters); a candidate identical to a running version is a duplicate and
               is not added; a candidate that passes the self-test is added to paper trading as a new version with
               its own record. Cards with no template are listed for the owner. New claims and techniques are
               attached as evidence to the strategies whose technique they discuss.
               Improvement: a strategy whose own forward record is flagged (30+ trades, profit factor < 0.8) gets
               ONE pre-registered variant built from its diagnosis (skip its losing regimes, keep its winning side,
               earlier breakeven, longer time limit, or wider minimum stop). The original is never modified: both
               keep trading on independent records and the version history shows why each exists.
load_versions() rebuilds the added versions at engine start."""

from __future__ import annotations

import re
import time
from dataclasses import replace

from . import config as C
from . import stats as ST
from . import strategies as S

COLLS = ("claims", "concepts", "sources", "videos", "segments", "techniques", "cards", "cases", "events", "experiments")
RES = C.COLL["research"]

# technique -> the catalogue rule that implements its family, and how a card's stated numbers map to its parameters
TEMPLATES = {
    "tec.volatility-expansion": ("BSL-29", [(r"(\d+(?:\.\d+)?)\s*[x×*]\s*atr", "k"), (r"stop[^.;]*?(\d+(?:\.\d+)?)\s*[x×*]?\s*atr", "stop_atr"),
                                            (r"target[^.;]*?(\d+(?:\.\d+)?)\s*[x×*]?\s*atr", "tgt_atr")]),
    "tec.band-mean-reversion": ("BSL-13", [(r"bollinger[^0-9]*(\d+)", "bb_n"), (r"bollinger[^0-9]*\d+\s*,\s*(\d+(?:\.\d+)?)", "bb_k"),
                                           (r"rsi\s*\(?\s*(\d+)", "rsi_n"), (r"rsi[^.;]*?(?:below|under|<)\s*(\d+)", "rsi_lo"),
                                           (r"rsi[^.;]*?(?:above|over|>)\s*(\d+)", "rsi_hi")]),
    "tec.trend-following-channels": ("BSL-06", [(r"(\d+)[- ](?:bar|day|period)?\s*(?:high|donchian|channel|breakout)", "entry_n"),
                                                (r"exit[^.;]*?(\d+)", "exit_n"), (r"(\d+)[- ]?(?:day|bar)?\s*(?:sma|moving average)", "ma")]),
    "tec.session-opening-range": ("BSL-38", [(r"first\s*(\d+)\s*min", "or_min"), (r"1\s*:\s*(\d+(?:\.\d+)?)", "rr")]),
    "tec.funding-crowding-filter": ("BSL-24", [(r"(\d+(?:\.\d+)?)(?:th)?\s*percentile", "hi")]),
    "tec.macro-event-handling": ("BSL-36", [(r"wait[^.;]*?(\d+)\s*min", "wait_min")]),
}
LIMITS = {  # parameter -> (min, max): a parsed number outside is ignored
    "k": (0.5, 5), "stop_atr": (0.3, 5), "tgt_atr": (0.5, 10), "bb_n": (5, 200), "bb_k": (0.5, 4), "rsi_n": (2, 50),
    "rsi_lo": (5, 45), "rsi_hi": (55, 95), "entry_n": (5, 200), "exit_n": (3, 200), "ma": (10, 400), "or_min": (5, 120),
    "rr": (0.5, 6), "hi": (0.5, 0.995), "wait_min": (5, 120),
}


def _col(db, key):
    from ..store import COLL
    return db[COLL[key]]


def _text(card: dict) -> str:
    parts = []
    for k in ("normalized", "entry", "stop", "target", "exit", "regime_filter"):
        v = card.get(k)
        if isinstance(v, dict):    # "stop: 1.5 * atr(14)" - the field name tells which number is which
            parts.extend(f"{kk if k == 'normalized' else k}: {x}" for kk, x in v.items() if isinstance(x, (str, int, float))
                         and kk not in ("label", "source_ref", "note"))
    for ind in card.get("indicators") or []:
        parts.append(f"{ind.get('name', '')} {ind.get('value', '')}")
    return " ; ".join(parts).lower()


def parse_params(card: dict, rules: list) -> dict:
    txt = _text(card)
    out = {}
    for rx, key in rules:
        m = re.search(rx, txt)
        if not m:
            continue
        try:
            x = float(m.group(1))
        except ValueError:
            continue
        if key == "hi" and x > 1:
            x /= 100.0
        lo, hi = LIMITS.get(key, (-1e9, 1e9))
        if lo <= x <= hi:
            out[key] = int(x) if key in ("bb_n", "rsi_n", "entry_n", "exit_n", "ma", "or_min", "wait_min") else x
    return out


# --------------------------------------------------------------------------------------------- versions
def _wrap(base_fn, mods: dict):
    def fn(c, p):
        if mods.get("skip_regimes") and c.regime in mods["skip_regimes"]:
            return None
        sig = base_fn(c, p)
        if sig is None:
            return None
        if mods.get("side_only") and sig.side != mods["side_only"]:
            return None
        if mods.get("min_stop_pct") and sig.risk < mods["min_stop_pct"] * sig.ref:
            return None
        if mods.get("be_r") is not None:
            sig.be_r = mods["be_r"]
        if mods.get("hold_x"):
            sig.max_hold_s = int(sig.max_hold_s * mods["hold_x"])
        return sig
    fn.__name__ = getattr(base_fn, "__name__", "fn") + "_v"
    return fn


def variant(base: S.Spec, version: int, *, params: dict | None = None, mods: dict | None = None, origin: str,
            parent: str, change: str) -> S.Spec:
    root = S.BY_ID[base.sid]
    p = {**root.params, **(params or {})}
    m = {**(mods or {})}
    fn = _wrap(root.fn, m) if m else root.fn
    rules = dict(root.rules)
    rules["version_change"] = change
    return replace(root, fn=fn, params=p, version=version, origin=origin, parent=parent, change=change, mods=m,
                   name=f"{root.name} (v{version})", rules=rules)


def load_versions(db, by_id: dict) -> list[S.Spec]:
    out = []
    for d in db[C.COLL["strategies"]].find({"origin": {"$in": ["research", "improvement"]}, "retired": {"$ne": True}}):
        base = by_id.get(d.get("sid"))
        if base is None:
            continue
        out.append(variant(base, int(d["version"]), params=d.get("params"), mods=d.get("mods"), origin=d["origin"],
                           parent=d.get("parent") or base.key, change=d.get("change") or ""))
    return out


# --------------------------------------------------------------------------------------------- analysis
def analyse(db, specs: dict) -> dict:
    counts = {}
    for k in COLLS:
        try:
            counts[k] = _col(db, k).count_documents({"asset": "BTC"} if k not in ("segments",) else {})
        except Exception:  # noqa: BLE001
            counts[k] = None
    used: dict[str, list] = {}
    for sp in specs.values():
        for r in sp.research:
            used.setdefault(r["id"], []).append({"key": sp.key, "name": sp.name, "stance": r["stance"], "note": r.get("note", "")})
    items = {}
    for coll, prefix in (("cards", "card."), ("techniques", "tec."), ("claims", "clm.")):
        ids = [i for i in used if i.startswith(prefix)]
        for d in _col(db, coll).find({"_id": {"$in": ids}}, {"name": 1, "text": 1, "class": 1, "lifecycle": 1, "family": 1,
                                                             "summary": 1, "category": 1, "technique": 1}):
            items[d["_id"]] = {"type": coll[:-1], "title": d.get("name") or d.get("text"), "class": d.get("class"),
                               "lifecycle": d.get("lifecycle"), "family": d.get("family"), "category": d.get("category"),
                               "summary": (d.get("summary") or "")[:400]}
    exps = {}
    for d in _col(db, "experiments").find({"asset": "BTC", "latest": True}, {"analysis": 1, "title": 1, "summary": 1,
                                                                              "results": 1, "computed_at": 1, "limitations": 1}):
        exps[f"exp.{d['analysis']}"] = {"type": "experiment", "title": d.get("title"), "summary": (d.get("summary") or "")[:500],
                                       "computed_at": d.get("computed_at")}
    items.update({k: v for k, v in exps.items() if k in used})
    cards_all = list(_col(db, "cards").find({"asset": "BTC"}, {"name": 1, "lifecycle": 1, "technique": 1, "family": 1}))
    card_rows = []
    for c in cards_all:
        users = used.get(c["_id"], [])
        if users:
            how = "implemented"
        elif c.get("lifecycle") == "rejected":
            how = "rejected by the research (not traded)"
        elif c.get("technique") in ("tec.options-range-selling", "tec.cash-and-carry"):
            how = "not a perpetual-futures rule (options / spot-futures carry): outside this lab"
        else:
            how = "covered through its technique's template" if c.get("technique") in TEMPLATES else "no rule template yet"
        card_rows.append({"id": c["_id"], "name": c.get("name"), "lifecycle": c.get("lifecycle"), "technique": c.get("technique"),
                          "family": c.get("family"), "how": how, "strategies": [u["key"] for u in users]})
    cats = {k: [sp.key for sp in specs.values() if sp.cat == k] for k, _ in S.CATEGORIES}
    return {"_id": "analysis", "t": time.time(), "counts": counts, "total_records": sum(v or 0 for v in counts.values()),
            "evidence": {k: {"item": items.get(k), "used_by": v} for k, v in used.items()}, "cards": card_rows,
            "categories": [{"key": k, "label": lab, "strategies": cats[k]} for k, lab in S.CATEGORIES],
            "templates": {k: v[0] for k, v in TEMPLATES.items()},
            "experiments": exps}


# --------------------------------------------------------------------------------------------- the watcher
def watch(db, specs: dict, trades: dict, settings: dict) -> dict:
    from . import selftest as T
    now = time.time()
    res = db[RES]
    ledger = res.find_one({"_id": "seen"}) or {"_id": "seen", "items": {}, "first": now}
    seen: dict = ledger.get("items") or {}
    first_run = not seen
    out_specs = []
    notes = []
    versions = {}
    for sp in specs.values():
        versions.setdefault(sp.sid, []).append(sp)
    # 1. new or revised research items
    for coll in ("cards", "techniques", "claims"):
        for d in _col(db, coll).find({"asset": "BTC"}, {"name": 1, "text": 1, "card_version": 1, "lifecycle": 1, "technique": 1,
                                                        "normalized": 1, "indicators": 1, "entry": 1, "stop": 1, "target": 1,
                                                        "exit": 1, "regime_filter": 1, "category": 1, "tags": 1}):
            iid = d["_id"]
            ver = int(d.get("card_version") or 1)
            prev = seen.get(iid)
            if prev and int(prev.get("v") or 1) >= ver:
                continue
            entry = {"v": ver, "t": now, "type": coll[:-1], "title": (d.get("name") or d.get("text") or "")[:200]}
            if first_run:
                entry["outcome"] = "read at the lab's build (the catalogue was written from it)"
            elif coll == "cards":
                entry.update(_triage_card(db, d, specs, versions, out_specs, T))
            else:
                users = [sp.key for sp in specs.values() if any(r["id"] == iid for r in sp.research)]
                tech_users = [sp.key for sp in specs.values()
                              if any(r["id"] in (d.get("technique"),) for r in sp.research)] if coll == "claims" else []
                entry["outcome"] = ("evidence for " + ", ".join(users or tech_users)) if (users or tech_users) else \
                    "new research item: no strategy rule depends on it (shown for the owner)"
            seen[iid] = entry
            if not first_run:
                notes.append(f"{iid}: {entry.get('outcome')}")
    # 2. improvement proposals from flagged forward records
    for sp in list(specs.values()):
        if sp.origin != "catalog":
            continue
        tr = trades.get(f"{C.REC}:{sp.key}") or []
        s = ST.summary(tr, float(settings.get("capital_inr") or 1_000_000))
        if not ST.flagged(s, C.FLAG_MIN_TRADES, C.FLAG_MAX_PF):
            continue
        kids = [v for v in versions.get(sp.sid, []) if v.parent == sp.key and v.origin == "improvement"]
        if kids:
            continue
        diag = ST.diagnose(tr)
        mods, why = {}, []
        for d in diag:
            if d["code"] == "regime":
                mods["skip_regimes"] = d["bad"]
                why.append("skips the regimes it lost in: " + ", ".join(d["bad"]))
            elif d["code"] == "one_side":
                mods["side_only"] = -1 if d["bad_side"] == "long" else 1
                why.append(f"trades only the {'short' if d['bad_side'] == 'long' else 'long'} side")
            elif d["code"] == "gave_back":
                mods["be_r"] = 0.75
                why.append("moves the stop to breakeven at +0.75R")
            elif d["code"] == "timeouts":
                mods["hold_x"] = 1.5
                why.append("1.5x the time limit")
            elif d["code"] == "costs_eat_edge":
                mods["min_stop_pct"] = 0.006
                why.append("only stops of 0.6%+ (fewer, wider trades: costs a smaller share)")
        if not mods:
            continue
        v = max(x.version for x in versions.get(sp.sid, [sp])) + 1
        change = f"improvement of {sp.key} from its forward record ({s['trades']} trades, PF {s['pf']}): " + "; ".join(why)
        cand = variant(sp, v, params=sp.params, mods=mods, origin="improvement", parent=sp.key, change=change)
        ver = T.verify_specs([cand], quick=True).get(cand.key) or {"ok": False}
        out_specs.append((cand, ver))
        versions.setdefault(sp.sid, []).append(cand)
        notes.append(change)
    ledger["items"] = seen
    ledger["t"] = now
    res.replace_one({"_id": "seen"}, ledger, upsert=True)
    res.replace_one({"_id": "analysis"}, analyse(db, {**specs, **{c.key: c for c, _ in out_specs}}), upsert=True)
    for cand, ver in out_specs:
        db[C.COLL["strategies"]].update_one({"_id": cand.key}, {"$set": {**S.spec_doc(cand), "verification": ver,
                                                                        "created_t": now}}, upsert=True)
        res.insert_one({"_id": f"cand|{cand.key}|{int(now)}", "t": now, "kind": "version", "key": cand.key,
                        "origin": cand.origin, "parent": cand.parent, "change": cand.change, "verified": bool(ver.get("ok")),
                        "why": ver.get("why")})
    if notes:
        res.insert_one({"_id": f"watch|{int(now)}", "t": now, "kind": "watch", "notes": notes[:100]})
    return {"new_specs": out_specs, "notes": notes, "first_run": first_run}


def _triage_card(db, d: dict, specs: dict, versions: dict, out_specs: list, T) -> dict:
    iid = d["_id"]
    if d.get("lifecycle") == "rejected":
        return {"outcome": "rejected by the research: not traded"}
    tpl = TEMPLATES.get(d.get("technique"))
    if not tpl:
        db[RES].insert_one({"_id": f"cand|{iid}|{int(time.time())}", "t": time.time(), "kind": "card_without_template",
                            "card": iid, "technique": d.get("technique"),
                            "why": "no rule template implements this technique yet: listed for the owner"})
        return {"outcome": "no rule template for its technique: listed as a candidate for the owner"}
    sid, rules = tpl
    base = S.BY_ID[sid]
    params = parse_params(d, rules)
    if not params:
        return {"outcome": f"its numbers could not be read into {sid}'s parameters: evidence only"}
    full = {**base.params, **params}
    for v in versions.get(sid, []):
        if v.params == full and not v.mods:
            return {"outcome": f"duplicate of {v.key} (same rule, same parameters): not added"}
    v = max(x.version for x in versions.get(sid, [base])) + 1
    change = f"from research card {iid}: " + ", ".join(f"{k}={params[k]}" for k in sorted(params))
    cand = variant(base, v, params=full, origin="research", parent=base.key, change=change)
    cand.research = list(base.research) + [S.E(iid, "supports", "the card this version was built from")]
    ver = T.verify_specs([cand], quick=True).get(cand.key) or {"ok": False}
    out_specs.append((cand, ver))
    versions.setdefault(sid, []).append(cand)
    return {"outcome": f"new version {cand.key} ({'verified, trading on its own record' if ver.get('ok') else 'failed verification'})"}
