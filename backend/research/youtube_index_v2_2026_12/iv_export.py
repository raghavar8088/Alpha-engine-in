"""App data of the Index option buying Version 2 study: frontend/app/premium-strategies/indexV2Data.ts (the counts, the
sets and every strategy's id, batch and channel) and iv2/<batch>.ts beside it, one file per batch of the study (the coded
strategies with their rules, quotes, video times, code checks and backtest, the methods without an account and why, every
video read, the 100 channels) and iv2/kb/<topic>.ts (the option-buying knowledge base), which the page loads only when
that part of the write-up is opened. Run after
iv_quotes.py, iv_checks.py and iv_backtest.py.

    python -I iv_export.py [paper start ISO, default the desk's YCI2 start]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]
LAB = ROOT / "youtube-video-explainer-reviewed" / "evidence"
OUT = ROOT / "frontend" / "app" / "premium-strategies" / "indexV2Data.ts"
PARTS = OUT.parent / "iv2"                # one data file per batch
DEFAULT_START = "2026-12-02T03:45:00Z"
SEARCH_START = "2026-12-04T03:45:00Z"     # batch 2 (the YouTube search): added to the desk on 3 Dec at night
SEARCH3_START = "2026-12-07T03:45:00Z"    # batch 3 (the wider search): added to the desk on 6 Dec, first session Mon 7 Dec
BATCH_OF = {"picks_S5": "search", "picks_S6": "search3"}   # pick files of the searches; the others are the 100-channel list
# the 20-set plan (13 Dec 2026): catalogue/picks_setNN.tsv holds set NN's videos (batch "setNN"); registry/sets.json
# each set's title, what it covers and its paper start (the deploy time: the desk never back-fills)
SETS = json.loads((HERE / "registry" / "sets.json").read_text(encoding="utf-8")) if (HERE / "registry" / "sets.json").exists() else {}
# sets 02-04 re-read methods earlier batches filed incomplete: registry/sets_plan.json lists each one's method ids
_PLAN = HERE / "registry" / "sets_plan.json"
PLAN_METHODS = {"set" + s["set"][1:]: s["methods"] for s in (json.loads(_PLAN.read_text(encoding="utf-8"))["sets"]
                                                              if _PLAN.exists() else []) if s.get("methods")}
KB = ROOT / "backend" / "research" / "option_buying_kb" / "kb.json"


def batch_of(stem: str) -> str:
    return stem[6:] if re.fullmatch(r"picks_set\d\d", stem) else BATCH_OF.get(stem, "list")


import iv_quotes as Q  # noqa: E402
import iv_spec as SP  # noqa: E402
import iv_strategies as IS  # noqa: E402


def slug(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")


def manifest(v: str) -> dict:
    f = Q._folder(v)
    if f is None or not (f / "manifest.json").exists():
        return {}
    return json.loads((f / "manifest.json").read_text(encoding="utf-8"))


def vmeta(v: str) -> dict:
    m = manifest(v)
    meta = m.get("meta") or {}
    up = str(meta.get("upload_date") or "")
    up = f"{up[:4]}-{up[4:6]}-{up[6:8]}" if re.fullmatch(r"\d{8}", up) else up
    tr = m.get("transcript") or {}
    words = int(tr.get("clean_words") or 0)
    return {"title": m.get("title") or meta.get("title") or "", "uploaded": up, "minutes": round((m.get("duration") or 0) / 60),
            "captions": (tr.get("source") or "") if words > 0 else "", "words": words}


def t_of(v: str, quote: str, approx: str):
    at = Q.exact(v, quote, approx) if quote else None
    sec = at if at is not None else Q.sec_of(approx)
    return {"v": v, "t": Q.hms(sec)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    start = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_START
    reg = json.loads((HERE / "registry" / "channels.json").read_text(encoding="utf-8"))
    hit = {}
    for b, name in (("search", "search_S5.json"), ("search3", "search_S6.json")):
        f = HERE / "registry" / name
        hits = (json.loads(f.read_text(encoding="utf-8")).get("videos") or {}) if f.exists() else {}
        hit[b] = {"hits": len(hits), "new": sum(1 for v in hits.values() if not v.get("covered")),
                  "queries": len({q for v in hits.values() for q in v.get("queries", [])})}
    picks = []
    for f in sorted((HERE / "catalogue").glob("picks_*.tsv")):
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            c = line.split("\t")
            if len(c) >= 4 and re.fullmatch(r"[A-Za-z0-9_-]{11}", c[0]):
                picks.append({"v": c[0], "key": c[1], "why": c[3], "batch": batch_of(f.stem)})
    checks = json.loads((HERE / "results" / "checks.json").read_text(encoding="utf-8"))
    morning = json.loads((HERE / "results" / "checks_morning.json").read_text(encoding="utf-8")) if (HERE / "results" / "checks_morning.json").exists() else {}
    bt = json.loads((HERE / "results" / "backtest.json").read_text(encoding="utf-8"))
    full = {r.sid: r.name for r in IS._NEW}
    READ_NOTES = getattr(SP, "READ_NOTES", {})          # videos read in full that hold no method (video -> what they are)
    SCREENED = getattr(SP, "SCREENED", {})              # batch 3: videos screened from their captions only (video -> outcome)
    KNOWLEDGE_ONLY = getattr(SP, "KNOWLEDGE_ONLY", {})  # the sets: videos read in full for the knowledge base only
    kb = json.loads(KB.read_text(encoding="utf-8")).get("entries", []) if KB.exists() else []
    kb_of = Counter(e["video"] for e in kb)
    # the records citing each video
    cites: dict = {}
    for s in SP.STRATEGIES:
        for v in [s["video"], *s["cites"]]:
            cites.setdefault(v, []).append((s["id"], "coded", s["name"]))
    for (nid, name, _ch, vids, status, _why, _dup) in SP.NOT_CODED:
        for v in vids:
            cites.setdefault(v, []).append((nid, status, name))
    LABEL = {"coded": "coded, paper trading", "blocked": "needs data the desk lacks", "duplicate": "already read / on the desk",
             "concept": "no testable rule", "incomplete": "rules incomplete (kept inactive)",
             "not_buying": "not option buying (selling, futures or positional)"}
    strategies = []
    for s in SP.STRATEGIES:
        mv = vmeta(s["video"])
        ck = checks.get(s["id"]) or {}
        mk = morning.get(s["id"]) or {}
        b = bt.get(s["id"]) or {}
        rules = []
        for r in s["rules"]:
            times = [t_of(v, r["quote"], t) for v, t in r["times"]]
            rules.append({"kind": r["kind"], "label": r["label"], "tag": r["tag"], "text": r["text"], "quote": r["quote"], "times": times})
        strategies.append({
            "id": s["id"], "version": "v1", "batch": s.get("batch", "list"), "name": s["name"], "full": full.get(s["id"], s["name"]), "status": "coded",
            "readiness": "assumptions", "channel": s["channel"], "market": s["market"], "video": s["video"], "title": mv["title"],
            "uploaded": mv["uploaded"], "minutes": mv["minutes"], "summary": s["summary"], "timeframes": s["timeframes"],
            "cites": [{"v": v, "title": vmeta(v)["title"]} for v in s["cites"]], "rules": rules,
            "vague": [{"term": x[0], "at": {"v": x[1][0], "t": x[1][1]}, "why": x[2], "coded": x[3]} for x in s["vague"]],
            "duplicateCheck": s["duplicateCheck"],
            "checks": {"lookahead": bool(ck.get("lookahead_ok")) and (not mk or bool(mk.get("lookahead_ok"))),
                       "fills": bool(ck.get("fills_ok")), "signals": ck.get("signals"), "trades": ck.get("trades"),
                       "cuts": (ck.get("cuts") or 0) + (mk.get("cuts") or 0), "days": ck.get("days")},
            "backtest": {k: b.get(k) for k in ("trades", "wins", "win_rate", "net", "return_pct", "profit_factor", "max_dd_pct",
                                                "days_traded", "green_days")} | {"curve": b.get("curve") or []},
            # batch 2 went onto the desk on 3 Dec at night, batch 3 on 6 Dec: their first sessions are 4 and 7 Dec (the desk
            # never back-fills); a set starts when it is deployed
            "paperStart": ({"search": SEARCH_START, "search3": SEARCH3_START} | {k: v["start"] for k, v in SETS.items()})
            .get(s.get("batch", "list"), start),
            # creator = every trading rule from the video; completed = rules completed by us (the set defaults);
            # moved = a stock / Bank Nifty method moved to NIFTY options; moved+completed = both
            "origin": s.get("origin", "creator"),
            # earlier not-coded records (ids) this strategy completes
            "replaces": sorted(k for k, v in getattr(SP, "SUPERSEDED", {}).items() if v == s["id"]),
        })
    not_coded = [{"id": nid, "name": name, "channel": ch, "videos": [{"v": v, "title": vmeta(v)["title"]} for v in vids],
                  "status": status, "reason": why, "duplicateOf": dup} for (nid, name, ch, vids, status, why, dup) in SP.NOT_CODED]
    channels = []
    by_key: dict = {}
    for p in picks:
        if p["batch"] == "list":                            # the 100-channel table: the list's own picks only
            by_key.setdefault(p["key"], []).append(p)
    for r in sorted(reg.values(), key=lambda r: r["pos"]):
        vids = []
        coded = []
        for p in by_key.get(r["key"], []):
            mv = vmeta(p["v"])
            recs = cites.get(p["v"], [])
            what = ("; ".join(f"{i}: {LABEL.get(st, st)}" for i, st, _n in recs) or READ_NOTES.get(p["v"])
                    or ("not read: no readable captions" if not mv["captions"] else "captions saved, not read yet"))
            coded += [i for i, st, _n in recs if st == "coded"]
            vids.append({"id": p["v"], "title": mv["title"], "uploaded": mv["uploaded"], "minutes": mv["minutes"],
                         "captions": mv["captions"], "what": what, "why": p["why"]})
        channels.append({"pos": r["pos"], "key": r["key"], "name": r["name"], "found": r.get("pick_title") or "",
                         "channelId": r.get("pick") or "", "section": r["section"], "focus": r.get("focus") or "",
                         "earlier": r.get("earlier") or "", "uncertain": bool(r.get("unsure")), "videos": vids, "coded": sorted(set(coded)),
                         "skipped": "" if vids else SP.SKIPPED.get(r["key"], "no strategy-titled video found in the channel's uploads")})
    # batches 2 and 3: the videos found by the YouTube searches (picks_S5.tsv, picks_S6.tsv), each with what it gave
    search = []
    for p in (q for q in picks if q["batch"] != "list"):
        mv = vmeta(p["v"])
        man = manifest(p["v"])
        recs = cites.get(p["v"], [])
        what = ("; ".join(f"{i}: {LABEL.get(st, st)}" for i, st, _n in recs) or READ_NOTES.get(p["v"]) or SCREENED.get(p["v"])
                or KNOWLEDGE_ONLY.get(p["v"])
                or ("not read: no readable captions" if not mv["captions"] else "captions saved, not read yet"))
        if p["batch"].startswith("set") and kb_of.get(p["v"]):
            what += f" · {kb_of[p['v']]} points in the option-buying knowledge base"
        search.append({"id": p["v"], "batch": p["batch"], "title": mv["title"],
                       "channel": ((man.get("meta") or {}).get("channel") or "").strip(),
                       "uploaded": mv["uploaded"], "minutes": mv["minutes"], "captions": mv["captions"], "what": what,
                       "coded": [i for i, st, _n in recs if st == "coded"], "knowledge": kb_of.get(p["v"], 0)})
    early = [p for p in picks if p["batch"] in ("list", "search")]   # the list and batch 2 (batch 3 and the sets: on their own)
    n_read = sum(1 for p in early if p["v"] in cites or p["v"] in READ_NOTES)
    n_captioned = sum(1 for p in early if vmeta(p["v"])["captions"])
    s2 = [x for x in search if x["batch"] == "search"]
    s3 = [x for x in search if x["batch"] == "search3"]
    cnt = Counter(x["status"] for x in not_coded)
    nc_of: dict = {}                                    # the not-coded methods of each set (by the set's videos)
    for x in not_coded:
        for b in {p["batch"] for p in picks if p["batch"].startswith("set") and p["v"] in {v["v"] for v in x["videos"]}}:
            nc_of.setdefault(b, []).append(x)
    sets = []
    nc_by_id = {x["id"]: x for x in not_coded}
    sup_of = getattr(SP, "SUPERSEDED", {})
    for b, info in sorted(SETS.items()):
        vids = [x for x in search if x["batch"] == b]
        coded = [s for s in strategies if s["batch"] == b]
        og = Counter(s["origin"] for s in coded)
        row = {"id": b, "title": info.get("title", b), "what": info.get("what", ""), "start": info["start"],
               "videos": len(vids),
               # read by a reader (in full, or its method parts); screened = only scored from its captions, not read
               "read": sum(1 for x in vids if x["id"] in cites or x["id"] in READ_NOTES or x["id"] in KNOWLEDGE_ONLY),
               "screened": sum(1 for x in vids if x["id"] in SCREENED),
               "coded": len(coded), "creator": og.get("creator", 0), "completed": og.get("completed", 0),
               "moved": og.get("moved", 0) + og.get("moved+completed", 0), "movedCompleted": og.get("moved+completed", 0),
               "notCoded": len(nc_of.get(b, [])), "knowledge": sum(x["knowledge"] for x in vids)}
        plan = PLAN_METHODS.get(b)
        if plan:                                        # sets 02-04: earlier methods re-read and completed (no new videos)
            rows = getattr(SP, "SET_ROWS", {}).get(b, {})
            by_sid = {s["id"]: s for s in coded}
            out = []
            for pm in plan:
                sid = sup_of.get(pm["id"]) if sup_of.get(pm["id"]) in by_sid else None
                nc = nc_by_id.get(pm["id"])
                out.append({"id": pm["id"], "name": pm["method"], "channel": pm["channel"], "v": pm["videos"][0],
                            "title": vmeta(pm["videos"][0])["title"], "sid": sid,
                            "origin": by_sid[sid]["origin"] if sid else None, "newName": by_sid[sid]["name"] if sid else None,
                            "status": "coded" if sid else (nc["status"] if nc else "incomplete"),
                            "reason": "" if sid else (nc["reason"] if nc else pm["why"]),
                            "reread": bool(sid) or pm["id"] in rows.get("relisted", [])})
            planned = {o["sid"] for o in out if o["sid"]}
            for s in coded:                             # a further method found in the same videos
                if s["id"] not in planned:
                    out.append({"id": s["id"], "name": s["name"], "channel": s["channel"], "v": s["video"], "title": s["title"],
                                "sid": s["id"], "origin": s["origin"], "newName": s["name"], "status": "coded",
                                "reason": "a further method found in the same video", "reread": True})
            for nid in rows.get("not_coded", []):
                if nid not in {o["id"] for o in out} and nid in nc_by_id:
                    x = nc_by_id[nid]
                    out.append({"id": nid, "name": x["name"], "channel": x["channel"], "v": x["videos"][0]["v"] if x["videos"] else "",
                                "title": x["videos"][0]["title"] if x["videos"] else "", "sid": None, "origin": None, "newName": None,
                                "status": x["status"], "reason": x["reason"], "reread": True})
            pv = list(dict.fromkeys(pm["videos"][0] for pm in plan))
            row |= {"unit": "methods", "methods": out, "planned": len(plan), "videos": len(pv),
                    "read": len({o["v"] for o in out if o["reread"]} & set(pv)),
                    "notCoded": sum(1 for o in out if not o["sid"]),
                    "knowledge": sum(1 for e in kb if e.get("set") == "S" + b[3:])}
        sets.append(row)
    meta = {"built": SP.BUILT, "paperStart": start, "channels": len(reg), "channelsFound": sum(1 for r in reg.values() if r.get("pick")),
            "channelsWithPicks": len(by_key), "videos": len(early), "read": n_read, "captioned": n_captioned, "coded": len(strategies),
            "listVideos": sum(1 for p in picks if p["batch"] == "list"), "searchVideos": len(s2),
            "searchRead": sum(1 for x in s2 if x["what"] not in ("captions saved, not read yet",) and not x["what"].startswith("not read")),
            "searchCoded": sum(1 for s in strategies if s.get("batch") == "search"),
            "searchHits": hit["search"]["hits"], "searchNew": hit["search"]["new"], "searchQueries": hit["search"]["queries"],
            "search3Videos": len(s3), "search3Screened": sum(1 for x in s3 if not x["what"].startswith("not read") and x["what"] != "captions saved, not read yet"),
            "search3Read": sum(1 for x in s3 if x["id"] in cites or x["id"] in READ_NOTES),
            "search3Coded": sum(1 for s in strategies if s.get("batch") == "search3"), "search3Start": SEARCH3_START,
            "search3Hits": hit["search3"]["hits"], "search3New": hit["search3"]["new"], "search3Queries": hit["search3"]["queries"],
            "notCoded": len(not_coded), "blocked": cnt.get("blocked", 0), "duplicates": cnt.get("duplicate", 0),
            "concept": cnt.get("concept", 0), "incomplete": cnt.get("incomplete", 0), "notBuying": cnt.get("not_buying", 0),
            "sets": sets, "setsCoded": sum(x["coded"] for x in sets),
            "kbPoints": len(kb), "kbVideos": len({e["video"] for e in kb}),
            "checked": sum(1 for s in strategies if s["checks"]["lookahead"] and s["checks"]["fills"]),
            "capital": 1_000_000, "source": IS.SOURCE, "module": "/prelive?index=v2",
            "chain": (bt.get("_meta") or {}).get("chain"), "sizing": (bt.get("_meta") or {}).get("sizing"),
            "costs": (bt.get("_meta") or {}).get("costs")}
    gen = "// GENERATED by backend/research/youtube_index_v2_2026_12/iv_export.py - do not edit by hand.\n"
    head = (gen +
            "// Index option buying, Version 2 (the owner's 100-channel list for NIFTY 50, Bank Nifty and Sensex option buying, 1 Dec\n"
            "// 2026, two YouTube searches and the 20-set plan of 13 Dec): the counts, the sets and every strategy's id, batch and\n"
            "// channel. The write-up itself - the rules (E stated / I inferred / A our assumption, each stated rule with its quote\n"
            "// and video time), the code checks, the backtest on the recorded option chain, what was not coded and why, every video\n"
            "// read - is in ./iv2, one file per batch, loaded when that part of the page is opened (IV_LOAD). Each coded strategy\n"
            "// paper trades Rs 10 lakh on the app's recorded NIFTY option quotes (desk source youtube_index_v2).\n\n"
            "export type IvTime = { v: string; t: string };\n"
            "export type IvRule = { kind: string; label: string; tag: \"E\" | \"I\" | \"A\"; text: string; quote: string; times: IvTime[] };\n"
            "export type IvStrategy = { id: string; version: string; batch: string; name: string; full: string; status: string; readiness: string;\n"
            "  channel: string; market: string; video: string; title: string; uploaded: string; minutes: number; summary: string;\n"
            "  timeframes: string[]; cites: { v: string; title: string }[]; rules: IvRule[];\n"
            "  vague: { term: string; at: IvTime; why: string; coded: string }[]; duplicateCheck: string;\n"
            "  checks: { lookahead: boolean; fills: boolean; signals: number | null; trades: number | null; cuts: number; days: string | null };\n"
            "  backtest: { trades: number | null; wins: number | null; win_rate: number | null; net: number | null; return_pct: number | null;\n"
            "    profit_factor: number | null; max_dd_pct: number | null; days_traded: number | null; green_days: number | null; curve: [string, number][] };\n"
            "  paperStart: string; origin: string; replaces: string[] };\n"
            "export type IvNotCoded = { id: string; name: string; channel: string; videos: { v: string; title: string }[];\n"
            "  status: \"blocked\" | \"duplicate\" | \"concept\" | \"incomplete\" | \"not_buying\"; reason: string; duplicateOf: string | null };\n"
            "export type IvVideo = { id: string; title: string; uploaded: string; minutes: number; captions: string; what: string; why: string };\n"
            "export type IvChannel = { pos: number; key: string; name: string; found: string; channelId: string; section: string;\n"
            "  focus: string; earlier: string; uncertain: boolean; videos: IvVideo[]; coded: string[]; skipped: string };\n"
            "export type IvSearch = { id: string; batch: string; title: string; channel: string; uploaded: string; minutes: number; captions: string;\n"
            "  what: string; coded: string[]; knowledge: number };\n"
            "export type IvSetMethod = { id: string; name: string; channel: string; v: string; title: string; sid: string | null;\n"
            "  origin: string | null; newName: string | null; status: string; reason: string; reread: boolean };\n"
            "/** One of the plan's sets: its counts (the rows are in its IvBatch). `unit` methods = it re-read earlier methods. */\n"
            "export type IvSet = { id: string; title: string; what: string; start: string; videos: number; read: number; screened: number; coded: number;\n"
            "  creator: number; completed: number; moved: number; movedCompleted: number; notCoded: number; knowledge: number;\n"
            "  unit?: \"methods\"; planned?: number };\n"
            "/** One batch's part of the write-up. */\n"
            "export type IvBatch = { id: string; strategies: IvStrategy[]; notCoded: IvNotCoded[]; search: IvSearch[]; methods: IvSetMethod[];\n"
            "  channels: IvChannel[] };\n"
            "/** One point of the option-buying knowledge base: what a speaker says, with his words and the moment (not a tested fact). */\n"
            "export type IvPoint = { id: string; set: string; kind: string; claim: string; detail: string; use: string; channel: string;\n"
            "  v: string; t: string; quote: string };\n\n")
    sets_out = meta.pop("sets")                         # typed on its own (IvSet[]), not inferred inside IV_META
    ids = ["list", "search", "search3", *(x["id"] for x in sets_out)]
    set_methods = {x["id"]: x.pop("methods", []) for x in sets_out}
    # a method without an account is shown with the batch its first video was picked in
    of_video: dict = {}
    for p in picks:
        of_video.setdefault(p["v"], p["batch"])
    parts = {b: {"id": b, "strategies": [s for s in strategies if s["batch"] == b],
                 "notCoded": [x for x in not_coded if next((of_video[v["v"]] for v in x["videos"] if v["v"] in of_video), "list") == b],
                 "search": [x for x in search if x["batch"] == b], "methods": set_methods.get(b, []),
                 "channels": channels if b == "list" else []} for b in ids}
    lost = {s["id"] for s in strategies} - {s["id"] for d in parts.values() for s in d["strategies"]}
    lost |= {x["id"] for x in not_coded} - {x["id"] for d in parts.values() for x in d["notCoded"]}
    lost |= {x["id"] for x in search} - {x["id"] for d in parts.values() for x in d["search"]}
    if lost:
        raise SystemExit(f"rows of no batch: {sorted(lost)[:10]}")
    by_topic: dict = {}                                 # the knowledge base, one file per topic
    for e in kb:
        by_topic.setdefault(e["topic"], []).append({"id": e["id"], "set": e["set"], "kind": e["kind"], "claim": e["claim"], "detail": e["detail"],
                                                    "use": e["use"], "channel": e["channel"], "v": e["video"], "t": e["time"], "quote": e["quote"]})
    topics = sorted(((x, len(v)) for x, v in by_topic.items()), key=lambda x: x[0].lower())
    body = (f"export const IV_META = {json.dumps(meta, ensure_ascii=False)};\n"
            f"export const IV_SETS: IvSet[] = {json.dumps(sets_out, ensure_ascii=False, indent=1)};\n"
            "/** Every coded strategy: [id, batch, channel]. */\n"
            "export const IV_BOOKS: [string, string, string][] = [\n"
            + "".join(f" {json.dumps([s['id'], s['batch'], s['channel']], ensure_ascii=False)},\n" for s in strategies) + "];\n"
            "/** The write-up's files, one per batch. */\n"
            "export const IV_LOAD: Record<string, () => Promise<{ default: IvBatch }>> = {\n"
            + "".join(f"  {b}: () => import(\"./iv2/{b}\"),\n" for b in ids) + "};\n"
            "/** The knowledge base's topics: [file, topic, points]. */\n"
            "export const IV_KB: [string, string, number][] = [\n"
            + "".join(f" {json.dumps([slug(x), x, n], ensure_ascii=False)},\n" for x, n in topics) + "];\n"
            "export const IV_KB_LOAD: Record<string, () => Promise<{ default: IvPoint[] }>> = {\n"
            + "".join(f"  \"{slug(x)}\": () => import(\"./iv2/kb/{slug(x)}\"),\n" for x, _n in topics) + "};\n")
    OUT.write_text(head + body, encoding="utf-8", newline="\n")
    PARTS.mkdir(exist_ok=True)
    sizes = {}
    for b, d in parts.items():
        txt = (gen + f"// The Version 2 write-up's batch \"{b}\" (see ../indexV2Data.ts).\n"
               "import type { IvBatch } from \"../indexV2Data\";\n\n"
               f"const batch: IvBatch = {json.dumps(d, ensure_ascii=False, indent=1)};\n\nexport default batch;\n")
        (PARTS / f"{b}.ts").write_text(txt, encoding="utf-8", newline="\n")
        sizes[b] = round(len(txt.encode("utf-8")) / 1024)
    (PARTS / "kb").mkdir(exist_ok=True)
    for x, rows in by_topic.items():
        txt = (gen + f"// The option-buying knowledge base, topic \"{x}\" (backend/research/option_buying_kb/kb.json).\n"
               "import type { IvPoint } from \"../../indexV2Data\";\n\n"
               f"const points: IvPoint[] = {json.dumps(rows, ensure_ascii=False, indent=1)};\n\nexport default points;\n")
        (PARTS / "kb" / f"{slug(x)}.ts").write_text(txt, encoding="utf-8", newline="\n")
    for f in PARTS.glob("*.ts"):
        if f.stem not in parts:
            print("not one of the batches any more (delete it by hand):", f)
    print(f"written {OUT} ({round(OUT.stat().st_size / 1024)} KB; {len(strategies)} coded, {len(not_coded)} not coded, {len(channels)} channels, "
          f"{len(picks)} picks, {n_read} read) and iv2/ in KB: {sizes}")
    (HERE / "analyses").mkdir(exist_ok=True)


if __name__ == "__main__":
    main()
