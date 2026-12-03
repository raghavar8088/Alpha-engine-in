"""App data of the Index option buying Version 2 study: frontend/app/premium-strategies/indexV2Data.ts (every channel,
every video read, the coded strategies with their rules, quotes, video times, code checks and backtest, the methods
without an account and why). Run after iv_quotes.py, iv_checks.py and iv_backtest.py.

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
DEFAULT_START = "2026-12-02T03:45:00Z"
SEARCH_START = "2026-12-04T03:45:00Z"     # batch 2 (the YouTube search): added to the desk on 3 Dec at night

import iv_quotes as Q  # noqa: E402
import iv_spec as SP  # noqa: E402
import iv_strategies as IS  # noqa: E402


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
    s5 = HERE / "registry" / "search_S5.json"
    hits = (json.loads(s5.read_text(encoding="utf-8")).get("videos") or {}) if s5.exists() else {}
    global SEARCH_HITS, SEARCH_NEW, SEARCH_QUERIES
    SEARCH_HITS, SEARCH_NEW = len(hits), sum(1 for v in hits.values() if not v.get("covered"))
    SEARCH_QUERIES = len({q for v in hits.values() for q in v.get("queries", [])})
    picks = []
    for f in sorted((HERE / "catalogue").glob("picks_*.tsv")):
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            c = line.split("\t")
            if len(c) >= 4 and re.fullmatch(r"[A-Za-z0-9_-]{11}", c[0]):
                picks.append({"v": c[0], "key": c[1], "why": c[3], "batch": "search" if f.stem == "picks_S5" else "list"})
    checks = json.loads((HERE / "results" / "checks.json").read_text(encoding="utf-8"))
    morning = json.loads((HERE / "results" / "checks_morning.json").read_text(encoding="utf-8")) if (HERE / "results" / "checks_morning.json").exists() else {}
    bt = json.loads((HERE / "results" / "backtest.json").read_text(encoding="utf-8"))
    full = {r.sid: r.name for r in IS._NEW}
    READ_NOTES = getattr(SP, "READ_NOTES", {})          # videos read in full that hold no method (video -> what they are)
    # the records citing each video
    cites: dict = {}
    for s in SP.STRATEGIES:
        for v in [s["video"], *s["cites"]]:
            cites.setdefault(v, []).append((s["id"], "coded", s["name"]))
    for (nid, name, _ch, vids, status, _why, _dup) in SP.NOT_CODED:
        for v in vids:
            cites.setdefault(v, []).append((nid, status, name))
    LABEL = {"coded": "coded, paper trading", "blocked": "needs data the desk lacks", "duplicate": "already read / on the desk",
             "concept": "no testable rule", "incomplete": "rules incomplete (kept inactive)"}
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
            # batch 2 went onto the desk on 3 Dec at night: its first session is 4 Dec (the desk never back-fills)
            "paperStart": start if s.get("batch") != "search" else SEARCH_START,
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
    # batch 2: the videos found by the YouTube search (picks_S5.tsv), each with what it gave
    search = []
    for p in (q for q in picks if q["batch"] == "search"):
        mv = vmeta(p["v"])
        man = manifest(p["v"])
        recs = cites.get(p["v"], [])
        what = ("; ".join(f"{i}: {LABEL.get(st, st)}" for i, st, _n in recs) or READ_NOTES.get(p["v"])
                or ("not read: no readable captions" if not mv["captions"] else "captions saved, not read yet"))
        search.append({"id": p["v"], "title": mv["title"], "channel": ((man.get("meta") or {}).get("channel") or "").strip(),
                       "uploaded": mv["uploaded"], "minutes": mv["minutes"], "captions": mv["captions"], "what": what,
                       "coded": [i for i, st, _n in recs if st == "coded"]})
    n_read = sum(1 for p in picks if p["v"] in cites or p["v"] in READ_NOTES)
    n_captioned = sum(1 for p in picks if vmeta(p["v"])["captions"])
    cnt = Counter(x["status"] for x in not_coded)
    meta = {"built": SP.BUILT, "paperStart": start, "channels": len(reg), "channelsFound": sum(1 for r in reg.values() if r.get("pick")),
            "channelsWithPicks": len(by_key), "videos": len(picks), "read": n_read, "captioned": n_captioned, "coded": len(strategies),
            "listVideos": sum(1 for p in picks if p["batch"] == "list"), "searchVideos": len(search),
            "searchRead": sum(1 for x in search if x["what"] not in ("captions saved, not read yet",) and not x["what"].startswith("not read")),
            "searchCoded": sum(1 for s in strategies if s.get("batch") == "search"),
            "searchHits": SEARCH_HITS, "searchNew": SEARCH_NEW, "searchQueries": SEARCH_QUERIES,
            "notCoded": len(not_coded), "blocked": cnt.get("blocked", 0), "duplicates": cnt.get("duplicate", 0),
            "concept": cnt.get("concept", 0), "incomplete": cnt.get("incomplete", 0),
            "checked": sum(1 for s in strategies if s["checks"]["lookahead"] and s["checks"]["fills"]),
            "capital": 1_000_000, "source": IS.SOURCE, "module": "/prelive?index=v2",
            "chain": (bt.get("_meta") or {}).get("chain"), "sizing": (bt.get("_meta") or {}).get("sizing"),
            "costs": (bt.get("_meta") or {}).get("costs")}
    head = ("// GENERATED by backend/research/youtube_index_v2_2026_12/iv_export.py - do not edit by hand.\n"
            "// Index option buying, Version 2 (the owner's 100-channel list for NIFTY 50, Bank Nifty and Sensex option buying, 1 Dec\n"
            "// 2026): every channel, every video read, the strategies found with their rules (E stated / I inferred / A our\n"
            "// assumption, each stated rule with its quote and video time), the code checks and the backtest on the recorded option\n"
            "// chain, and what was not coded and why. Each coded strategy paper trades Rs 10 lakh on the app's recorded NIFTY\n"
            "// option quotes (desk source youtube_index_v2).\n\n"
            "export type IvTime = { v: string; t: string };\n"
            "export type IvRule = { kind: string; label: string; tag: \"E\" | \"I\" | \"A\"; text: string; quote: string; times: IvTime[] };\n"
            "export type IvStrategy = { id: string; version: string; batch: string; name: string; full: string; status: string; readiness: string;\n"
            "  channel: string; market: string; video: string; title: string; uploaded: string; minutes: number; summary: string;\n"
            "  timeframes: string[]; cites: { v: string; title: string }[]; rules: IvRule[];\n"
            "  vague: { term: string; at: IvTime; why: string; coded: string }[]; duplicateCheck: string;\n"
            "  checks: { lookahead: boolean; fills: boolean; signals: number | null; trades: number | null; cuts: number; days: string | null };\n"
            "  backtest: { trades: number | null; wins: number | null; win_rate: number | null; net: number | null; return_pct: number | null;\n"
            "    profit_factor: number | null; max_dd_pct: number | null; days_traded: number | null; green_days: number | null; curve: [string, number][] };\n"
            "  paperStart: string };\n"
            "export type IvNotCoded = { id: string; name: string; channel: string; videos: { v: string; title: string }[];\n"
            "  status: \"blocked\" | \"duplicate\" | \"concept\" | \"incomplete\"; reason: string; duplicateOf: string | null };\n"
            "export type IvVideo = { id: string; title: string; uploaded: string; minutes: number; captions: string; what: string; why: string };\n"
            "export type IvChannel = { pos: number; key: string; name: string; found: string; channelId: string; section: string;\n"
            "  focus: string; earlier: string; uncertain: boolean; videos: IvVideo[]; coded: string[]; skipped: string };\n"
            "export type IvSearch = { id: string; title: string; channel: string; uploaded: string; minutes: number; captions: string;\n"
            "  what: string; coded: string[] };\n\n")
    body = (f"export const IV_META = {json.dumps(meta, ensure_ascii=False)};\n"
            f"export const IV: IvStrategy[] = {json.dumps(strategies, ensure_ascii=False, indent=1)};\n"
            f"export const IV_NOT: IvNotCoded[] = {json.dumps(not_coded, ensure_ascii=False, indent=1)};\n"
            f"export const IV_CHANNELS: IvChannel[] = {json.dumps(channels, ensure_ascii=False, indent=1)};\n"
            f"export const IV_SEARCH: IvSearch[] = {json.dumps(search, ensure_ascii=False, indent=1)};\n")
    OUT.write_text(head + body, encoding="utf-8", newline="\n")
    print(f"written {OUT} ({len(strategies)} coded, {len(not_coded)} not coded, {len(channels)} channels, {len(picks)} picks, {n_read} read)")
    (HERE / "analyses").mkdir(exist_ok=True)


if __name__ == "__main__":
    main()
