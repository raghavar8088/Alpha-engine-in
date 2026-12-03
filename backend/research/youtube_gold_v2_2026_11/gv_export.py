"""Writes the app's data for the Gold tab's "Version 2" view (frontend/app/premium-strategies/goldV2Data.ts) and the
readable analysis (analyses/gold_version2.md) from gv_spec.py: each video's title, date and length from the Trading Video
Lab's evidence, each quote's exact caption time (gv_quotes.exact), each coded strategy's code check (results/checks.json)
and all 100 listed channels with what happened to each. Generated: never edit the outputs by hand.

    python -I gv_export.py <paper start ISO, e.g. 2026-11-30T22:00:00Z> [batch-2 paper start ISO]

Batch 2 (2 Dec 2026, the YouTube searches: spec block 4, videos keyed "search") gets its own panel data (GV_SEARCH) and
its strategies their own paper start (the desk's YCG2B_START_T).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import gv_quotes as Q  # noqa: E402
import gv_spec as S  # noqa: E402
import gv_strategies as GS  # noqa: E402

OUT_TS = ROOT / "frontend" / "app" / "premium-strategies" / "goldV2Data.ts"
OUT_MD = HERE / "analyses" / "gold_version2.md"
LAB = ROOT / "youtube-video-explainer-reviewed" / "evidence"


def meta(vid: str) -> dict:
    folders = sorted(LAB.glob(f"{vid}-*"), key=lambda p: p.name)
    for f in reversed(folders):
        mf = f / "manifest.json"
        if mf.exists():
            j = json.loads(mf.read_text(encoding="utf-8"))
            mm = j.get("meta") or {}
            up = mm.get("upload_date") or ""
            if len(up) == 8 and up.isdigit():
                up = f"{up[:4]}-{up[4:6]}-{up[6:]}"
            return {"title": j.get("title") or mm.get("title") or "", "uploaded": up,
                    "minutes": round(float(j.get("duration") or 0) / 60), "captions": (j.get("transcript") or {}).get("source") or ""}
    return {"title": "", "uploaded": "", "minutes": 0, "captions": ""}


def short(sec: int) -> str:
    h, m, s = sec // 3600, sec // 60 % 60, sec % 60
    return f"{m:02d}:{s:02d}" if h == 0 else f"{h}:{m:02d}:{s:02d}"


def tm(c, quote: str = "") -> dict | None:
    """A video time: the quote's exact caption when it has one, else the listed time."""
    if not c:
        return None
    v, t = c[0], c[1]
    if quote:
        e = Q.exact(v, quote, t)
        if e is not None:
            return {"v": v, "t": short(e)}
    return {"v": v, "t": short(Q.sec_of(t))}


def _search_stats() -> tuple[list[str], int]:
    """The batch-2 search queries and how many results they returned (catalogue/search_b2*.json)."""
    queries, hits = [], 0
    for f in getattr(S, "SEARCH_BATCH", {}).get("results", []):
        j = json.loads((HERE / f).read_text(encoding="utf-8"))
        queries += [q if isinstance(q, str) else str(q.get("q", q)) for q in j.get("queries", [])]
        hits += len(j.get("hits", []))            # "n" is the results asked for per query
    return queries, hits


def main(start: str, start2: str | None = None) -> None:
    checks = json.loads((HERE / "results" / "checks.json").read_text())["results"]
    reg = {r.sid: r for r in GS._NEW}
    b2 = set(getattr(GS, "B2", []))
    start2 = start2 or start
    chans = json.loads((HERE / "registry" / "channels.json").read_text(encoding="utf-8"))
    vids = {v: meta(v) for v, _k, _w in S.VIDEOS}
    searched = {v for v, k, _w in S.VIDEOS if k == "search"}
    strategies = []
    for s in S.STRATEGIES:
        m = vids.get(s["video"]) or meta(s["video"])
        c = checks.get(s["id"], {})
        r = reg[s["id"]]
        strategies.append({
            "id": s["id"], "version": r.version, "name": s["name"], "full": r.name, "status": "coded",
            "readiness": r.readiness, "channel": s["channel"], "video": s["video"], "title": m["title"],
            "uploaded": m["uploaded"], "minutes": m["minutes"], "summary": s["summary"], "timeframes": s["timeframes"],
            "overnight": bool(r.overnight), "market": "Gold (Delta Exchange XAUTUSD)",
            "rules": [{"kind": x["kind"], "label": x["label"], "tag": x["tag"], "text": x["text"], "quote": x["quote"],
                       "times": [tm(t, x["quote"]) for t in x["times"]]} for x in s["rules"]],
            "vague": [{"term": v[0], "at": tm(v[1]), "why": v[2], "coded": v[3]} for v in s.get("vague", [])],
            "claims": [], "cites": [{"v": v, "title": (vids.get(v) or meta(v))["title"]} for v in s.get("cites", [])],
            "duplicateCheck": s["duplicateCheck"], "paperStart": start2 if s["id"] in b2 else start,
            "batch": 2 if s["id"] in b2 else 1,
            "checks": {"lookahead": bool(c.get("lookahead_ok")), "fills": not c.get("fill_problems"),
                       "signals": int(c.get("signals", 0)), "trades": int(c.get("trades", 0))},
        })
    not_coded = [{"id": i, "name": n, "channel": ch, "videos": [{"v": v, "title": (vids.get(v) or meta(v))["title"]} for v in vs],
                  "status": st, "reason": why, "duplicateOf": dup, "batch": 2 if set(vs) <= searched else 1}
                 for i, n, ch, vs, st, why, dup in S.NOT_CODED]
    by_chan: dict = {}
    for v, k, what in S.VIDEOS:
        if k != "search":
            by_chan.setdefault(k, []).append({"id": v, **vids[v], "what": what})
    coded_by: dict = {}
    for s in strategies:
        if s["batch"] == 1:
            coded_by.setdefault(next(k for v, k, _ in S.VIDEOS if v == s["video"]), []).append(s["id"])
    brokers = {"fxstreet", "cmegroup", "ig", "cmcmarkets", "oanda", "forexcomme", "saxo", "swissquote", "dukascopytv", "admirals",
               "xm", "fxtm", "hfm", "exness", "fpmarkets", "icmarkets", "tickmill", "tradestation", "ampfutures", "stonex", "fxcm"}
    channels = []
    for r in sorted(chans.values(), key=lambda r: r["pos"]):
        k = r["key"]
        why = S.SKIPPED.get(k) or (S.SKIPPED["notfound"] if not r.get("pick") else S.SKIPPED["brokers"] if k in brokers
                                   else S.SKIPPED["context"] if r.get("section") == "S4" else "")
        channels.append({"pos": r["pos"], "key": k, "name": r["name"], "found": r.get("pick_title") or "",
                         "channelId": r.get("pick") or "", "section": r.get("section", ""), "focus": r.get("focus", ""),
                         "earlier": r.get("earlier", ""), "uncertain": bool(r.get("uncertain")),
                         "videos": by_chan.get(k, []), "coded": coded_by.get(k, []), "skipped": "" if by_chan.get(k) else why})
    def tally(batch: int) -> dict:
        own = [v for v, k, _w in S.VIDEOS if (k == "search") == (batch == 2)]
        st = [s for s in strategies if s["batch"] == batch]
        nc = [x for x in not_coded if x["batch"] == batch]
        counts: dict = {}
        for x in nc:
            counts[x["status"]] = counts.get(x["status"], 0) + 1
        return {"videos": len(own), "read": sum(1 for v in own if vids[v]["captions"]), "coded": len(st),
                "notCoded": len(nc), "blocked": counts.get("blocked", 0), "duplicates": counts.get("duplicate", 0),
                "concept": counts.get("concept", 0), "incomplete": counts.get("incomplete", 0),
                "checked": sum(1 for s in st if s["checks"]["lookahead"] and s["checks"]["fills"])}
    one = tally(1)
    read = one["read"]
    meta_out = {"built": S.BUILT, "paperStart": start, "channels": len(channels),
                "channelsFound": sum(1 for c in channels if c["channelId"]),
                "channelsWithPicks": sum(1 for c in channels if c["videos"]), **one,
                "capital": 1000000, "source": GS.SOURCE}
    queries, hits = _search_stats()
    coded_in: dict = {}
    for s in strategies:
        if s["batch"] == 2:
            coded_in.setdefault(s["video"], []).append(s["id"])
            for c in s["cites"]:
                coded_in.setdefault(c["v"], []).append(s["id"])
    search_out = {"built": getattr(S, "SEARCH_BATCH", {}).get("built", ""), "paperStart": start2, "queries": queries,
                  "hits": hits, **tally(2),
                  "list": [{"id": v, **vids[v], "what": what, "coded": coded_in.get(v, [])}
                           for v, k, what in S.VIDEOS if k == "search"]}
    head = ("// GENERATED by backend/research/youtube_gold_v2_2026_11/gv_export.py - do not edit by hand.\n"
            "// Gold Version 2 (the owner's 100-channel gold list, 29 Nov 2026): every channel, every video read, the strategies\n"
            "// found with their rules (E stated / I inferred / A our assumption, each stated rule with its quote and video time),\n"
            "// what was not coded and why, and the code checks of the coded ones. Each coded strategy paper trades Rs 10 lakh on\n"
            "// Delta XAUTUSD (desk source youtube_gold_v2). Not backtested: the owner asked for no backtests. Batch 2 (2 Dec\n"
            "// 2026): strategies found with YouTube searches, in the same collection with their own paper start.\n\n")
    types = (
        "import type { GyStrategy, GyTime } from \"./goldYtData\";\n"
        "export type { GyTime as GvTime };\n"
        "/** batch 1: the owner's 100-channel list (29 Nov); batch 2: the YouTube searches (2 Dec), with its own paper start. */\n"
        "export type GvStrategy = GyStrategy & { batch: number };\n"
        "export type GvNotCoded = { id: string; name: string; channel: string; videos: { v: string; title: string }[];\n"
        "  status: \"blocked\" | \"duplicate\" | \"concept\" | \"incomplete\"; reason: string; duplicateOf: string | null; batch: number };\n"
        "export type GvVideo = { id: string; title: string; uploaded: string; minutes: number; captions: string; what: string };\n"
        "export type GvChannel = { pos: number; key: string; name: string; found: string; channelId: string; section: string;\n"
        "  focus: string; earlier: string; uncertain: boolean; videos: GvVideo[]; coded: string[]; skipped: string };\n"
        "export type GvSearchVideo = GvVideo & { coded: string[] };\n\n")
    search_meta = {k: v for k, v in search_out.items() if k != "list"}
    body = (f"export const GV_META = {json.dumps(meta_out)};\n"
            f"export const GV_SEARCH = {json.dumps(search_meta, ensure_ascii=False)};\n"
            f"export const GV_SEARCH_VIDEOS: GvSearchVideo[] = {json.dumps(search_out['list'], indent=1, ensure_ascii=False)};\n"
            f"export const GV: GvStrategy[] = {json.dumps(strategies, indent=1, ensure_ascii=False)};\n"
            f"export const GV_NOT: GvNotCoded[] = {json.dumps(not_coded, indent=1, ensure_ascii=False)};\n"
            f"export const GV_CHANNELS: GvChannel[] = {json.dumps(channels, indent=1, ensure_ascii=False)};\n")
    OUT_TS.write_text(head + types + body, encoding="utf-8", newline="\n")
    print("wrote", OUT_TS, OUT_TS.stat().st_size, "bytes;", meta_out)

    lines = [f"# Gold Version 2 ({S.BUILT})", "",
             f"{meta_out['channels']} channels listed ({meta_out['channelsFound']} found on YouTube), {meta_out['videos']} videos "
             f"picked from {meta_out['channelsWithPicks']} channels, {read} read from their captions. {meta_out['coded']} strategies coded "
             f"(version v1, Rs 10 lakh each on Delta XAUTUSD from {start}), {meta_out['notCoded']} methods not coded "
             f"({meta_out['incomplete']} incomplete, {meta_out['duplicates']} repeats, {meta_out['concept']} concepts, "
             f"{meta_out['blocked']} need data the desk lacks). None was backtested.", "",
             f"Batch 2 ({search_out['built']}): {len(queries)} YouTube searches ({hits} results); {search_out['videos']} videos "
             f"picked, {search_out['read']} read; {search_out['coded']} strategies coded (Rs 10 lakh each from {start2}), "
             f"{search_out['notCoded']} not coded ({search_out['incomplete']} incomplete, {search_out['duplicates']} repeats, "
             f"{search_out['concept']} concepts, {search_out['blocked']} ambiguous or needing data the desk lacks).", ""]
    for s in strategies:
        lines += [f"## {s['id']} {s['name']}", f"{s['channel']} - https://youtu.be/{s['video']} ({s['title']})"
                  + (" - batch 2 (YouTube search)" if s["batch"] == 2 else ""), "", s["summary"], ""]
        for x in s["rules"]:
            t = ", ".join(f"{q['v']} {q['t']}" for q in x["times"] if q)
            lines.append(f"- [{x['tag']}] {x['label']}: {x['text']}" + (f" \"{x['quote']}\" ({t})" if x["quote"] else ""))
        lines += ["", f"Code check: look-ahead {'ok' if s['checks']['lookahead'] else 'FAILED'}, fills "
                  f"{'ok' if s['checks']['fills'] else 'FAILED'}; {s['checks']['signals']} signals, {s['checks']['trades']} simulated fills on research data.", ""]
    lines += ["## Not coded", ""]
    for x in not_coded:
        lines.append(f"- {x['id']} {x['name']} ({x['channel']}): {x['status']} - {x['reason']}")
    lines += ["", "## Channels without a picked video", ""]
    for c in channels:
        if not c["videos"]:
            lines.append(f"- {c['pos']} {c['name']}: {c['skipped']}")
    OUT_MD.parent.mkdir(exist_ok=True)
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote", OUT_MD)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-11-30T22:00:00Z", sys.argv[2] if len(sys.argv) > 2 else None)
