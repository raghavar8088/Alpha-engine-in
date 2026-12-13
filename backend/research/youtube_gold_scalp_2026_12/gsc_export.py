"""Writes the app's data for the gold scalping list: frontend/app/premium-strategies/goldScalpData.ts.
Everything comes from the study's own files - the list's rows and their details (catalogue/list.tsv, videos.json), each
set's decisions (catalogue/set<N>.json: coded here, already on the desk as an earlier collection's book, or not coded
and why), every reading (read/<video>.json; one done for an earlier study says so in its `origin`), the coded records
(gsc_strategies), the code checks (results/checks.json) and the five-year backtest (results/backtest.json +
results/bt/<sid>.json) - nothing is typed in. The strategies use the YouTube 50's types (./gold50Data), so the YouTube
100's view shows them.

    python -I gsc_export.py [--start <set>=<ISO>] ...      e.g. --start 1=2026-12-10T23:00:00+00:00

A set's paper start is kept in catalogue/starts.json once given (the desk's settings.YGS_STARTS holds the same).
Ranking (backtest): at least MIN_TRADES trades, ordered by the t-statistic of the net R per trade; ties by return. Rank
1 can still lose money: the rank orders, it does not approve.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "youtube_gold_100_2026_12"))
OUT = HERE.parents[2] / "frontend" / "app" / "premium-strategies" / "goldScalpData.ts"

import gsc_strategies as ZG  # noqa: E402
import g100_export as GX  # noqa: E402  (the YouTube 100's field builders: backtest block, ranking, parameter display)

GX.MIN_TRADES = 100
VERDICTS = {**GX.VERDICTS, "not_found": "No video found"}       # a list row whose video could not be identified


# Backtests that cannot test a strategy's rules: shown, never ranked; the reason is the strategy's rank note.
NOT_RANKED = {
    "GS01-1": ("the five-year data's gold volume is Dukascopy's hourly tick volume spread evenly over the hour (every "
               "minute of an hour has the same volume), so the VSA rules - the biggest-volume candle and a lower-volume "
               "momentum candle - can only change at the hour and are not tested; judge it on the paper book, which "
               "reads Delta Exchange's real per-minute volume."),
}

# Sets the owner asked to leave without a backtest ("do not do the backtest, skip the backtesting", 10 Dec 2026, set 2):
# their strategies carry no backtest block (bt null), are never ranked, and say why. Code checks still run.
_SKIP = "not backtested - the owner asked to skip the backtest for this set (10 Dec 2026); judge it on its paper book."
NOT_BACKTESTED = {n: _SKIP for n in (2, 3, 4, 5, 6, 7, 8)}       # sets 3-7: the owner's "now complete all the sets" (11 Dec);
#                                                                    set 8: the YouTube search the owner asked for (13 Dec)


def _j(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _starts(args: list) -> dict:
    p = HERE / "catalogue" / "starts.json"
    st = _j(p, {}) or {}
    for i, a in enumerate(args):
        if a == "--start":
            k, v = args[i + 1].split("=", 1)
            from datetime import datetime
            datetime.fromisoformat(v)
            st[str(int(k))] = v
    p.write_text(json.dumps(st, indent=1), encoding="utf-8")
    return st


def build(starts: dict) -> tuple[dict, list, list, list]:
    vids = _j(HERE / "catalogue" / "videos.json", {}) or {}
    checks = (_j(HERE / "results" / "checks.json", {}) or {}).get("results", {})
    bts = _j(HERE / "results" / "backtest.json", {}) or {}
    reads = {p.stem: _j(p) for p in sorted((HERE / "read").glob("*.json"))}
    sets = sorted(int(p.stem[3:]) for p in (HERE / "catalogue").glob("set*.json") if p.stem[3:].isdigit())
    setj = {n: _j(HERE / "catalogue" / f"set{n}.json") or {} for n in sets}
    list_rows = []
    for n in sets:
        for r in setj[n].get("rows", []):
            list_rows.append({"set": n, **{("readBy" if k == "read_by" else k): v for k, v in r.items()}})
    rows = []
    for r in ZG._NEW:
        rd = reads.get(r.video) or {}
        st = (rd.get("strategies") or [{}])[r.strategy]
        v = vids.get(r.video, {})
        ck = checks.get(r.sid, {})
        rules = []
        for k, vid in enumerate(r.videos):                     # a two-part series: each part's rules, in order
            rdk = reads.get(vid) or {}
            stk = (rdk.get("strategies") or [{}])[r.strategy if vid == r.video else 0]
            part = f"Part {k + 1}: " if len(r.videos) > 1 else ""
            rules += [{"tag": x.get("tag", "E"), "label": part + (x.get("label") or x.get("kind", "")), "text": x.get("text", ""),
                       "quote": x.get("quote", ""), "t": x.get("t", ""), **({"video": vid} if len(r.videos) > 1 else {})}
                      for x in stk.get("rules") or []]
        rules += [{"tag": "A", "label": "Assumption", "text": a, "quote": "", "t": ""} for a in r.assume]
        gaps = list(st.get("gaps") or [])
        for vid in r.videos[1:]:
            gaps += [f"Part 2: {g}" for g in ((reads.get(vid) or {}).get("strategies") or [{}])[0].get("gaps") or []]
        rows.append({
            "id": r.sid, "version": r.version, "category": r.category, "name": r.name, "channel": r.chan,
            "video": r.video, "videos": list(r.videos), "row": r.row, "set": v.get("set", 0),
            "paperStart": starts.get(str(v.get("set", 0)), ""),
            "title": rd.get("title") or v.get("title", ""), "uploaded": (v.get("upload") or "").replace("-", ""),
            "minutes": round((v.get("seconds") or 0) / 60), "language": rd.get("language", ""),
            "timeframes": [f"{t}m" if t < 60 else (f"{t // 60}h" if t < 1440 else "1d") for t in r.tfs],
            "summary": st.get("summary") or st.get("name", ""),
            "params": {k: GX._pv(k, x) for k, x in r.params.items()}, "limits": GX._limits(r.limits),
            "rules": rules, "gaps": gaps, "claims": st.get("claims") or "",
            "similar": st.get("similar_existing") or [], "similarNote": st.get("similar_note") or "",
            "checks": {"lookahead": bool(ck.get("lookahead_ok")), "fills": ck.get("fill_problems", 1) == 0 and bool(ck),
                       "signals": ck.get("signals", 0), "trades": ck.get("trades", 0)},
            "bt": _bt_here(r.sid),
            **({"origin": rd["origin"]} if rd.get("origin") else {}),
        })
    for r in rows:                                   # a backtest that cannot test the rules is shown but not ranked
        if r["id"] in NOT_RANKED and r["bt"]:
            r["bt"]["ranked"] = False
    GX._rank(rows)
    for r in rows:
        if r["id"] in NOT_RANKED:
            r["rankNote"] = "Not ranked: " + NOT_RANKED[r["id"]]
        elif not r["bt"] and r["set"] in NOT_BACKTESTED:
            r["rankNote"] = "Not ranked: " + NOT_BACKTESTED[r["set"]]
    not_coded = []
    for x in list_rows:
        if x["status"] != "not_coded":
            continue
        label = VERDICTS.get(x.get("verdict", ""), x.get("verdict", ""))
        if x.get("kind"):
            label = f"{label} - {x['kind']}"
        not_coded.append({"video": x["video"], "channel": x["channel"], "title": x["title"], "verdict": x.get("verdict", ""),
                          "label": label, "why": x.get("why", "")})
    verdicts: dict = {}
    for x in list_rows:
        if x["status"] == "not_coded":
            verdicts[x.get("verdict", "?")] = verdicts.get(x.get("verdict", "?"), 0) + 1
    meta = {
        "built": date.today().isoformat(), "paperStart": starts.get("1", ""), "picks": len(list_rows),
        "captions": sum(1 for x in list_rows if x.get("transcript")), "read": sum(1 for x in list_rows if x.get("video")),
        "verdicts": verdicts,
        "coded": len(rows), "categories": {k: sum(1 for r in rows if r["category"] == k) for k in ZG.CATEGORIES},
        "categoryNames": ZG.CATEGORIES, "searches": {},
        "backtest": {k: bts.get(k) for k in ("built", "costs", "capital", "risk", "margin", "from", "to", "rows", "data",
                                               "min_trades")},
        "checked": sum(1 for r in rows if r["checks"]["lookahead"] and r["checks"]["fills"]),
        # source: "list" (the owner's 100-video list) or "search" (videos our own YouTube search found); label: how the
        # page names a search set
        "sets": [{"set": n, "paperStart": starts.get(str(n), ""),
                  "source": setj[n].get("source", "list"), "label": setj[n].get("label", ""),
                  "rows": sum(1 for x in list_rows if x["set"] == n),
                  "channels": len({x["channel"].split(" |")[0].strip() for x in list_rows if x["set"] == n}),
                  "coded": sum(1 for r in rows if r["set"] == n),
                  "onDesk": sum(1 for x in list_rows if x["set"] == n and x["status"] == "on_desk"),
                  "notCoded": sum(1 for x in list_rows if x["set"] == n and x["status"] == "not_coded")} for n in sets],
        "listSize": 100,
    }
    return meta, rows, not_coded, list_rows


def _bt_here(sid: str):
    """The YouTube 100's backtest block, read from THIS study's results/bt/<sid>.json."""
    old = GX.HERE
    GX.HERE = HERE
    try:
        return GX._bt(sid, None)
    finally:
        GX.HERE = old


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    starts = _starts(sys.argv[1:])
    meta, rows, not_coded, list_rows = build(starts)
    body = ("// Generated by backend/research/youtube_gold_scalp_2026_12/gsc_export.py - do not edit by hand.\n"
            "// The gold scalping list (the owner's 100-video list, read in sets, then sets of videos our own YouTube search\n"
            "// found): each row's outcome, and the coded strategies' rules from the videos, code checks and backtest.\n"
            "/* eslint-disable */\n"
            "import type { G50Meta, G50Not, G50Rule, G50Strategy } from \"./gold50Data\";\n"
            "// A two-part method's rules each carry the video (part) they come from.\n"
            "export type GSCRule = G50Rule & { video?: string };\n"
            "// row: the list row (101 on: the search's rows); set: the set it was read in (its paper start); videos: every video\n"
            "// the rules come from.\n"
            "export type GSCStrategy = Omit<G50Strategy, \"rules\"> & { rules: GSCRule[]; row: number; set: number; paperStart: string; videos: string[]; origin?: string };\n"
            "// source: list = the owner's list; search = videos our own YouTube search found (label names the search).\n"
            "export type GSCSet = { set: number; paperStart: string; source: \"list\" | \"search\"; label: string; rows: number; channels: number;\n"
            "  coded: number; onDesk: number; notCoded: number };\n"
            "export type GSCMeta = G50Meta & { sets: GSCSet[]; listSize: number };\n"
            "// status: coded (this collection's book: sid) | on_desk (an earlier collection's book: book, collection - never booked twice)\n"
            "// | not_coded (verdict, kind, why). readBy: the study whose reading is used.\n"
            "export type GSCRow = { set: number; row: number; video: string; channel: string; title: string; upload: string; minutes: number;\n"
            "  transcript: string; status: \"coded\" | \"on_desk\" | \"not_coded\"; sid?: string; sids?: string[]; book?: string; source?: string; collection?: string;\n"
            "  verdict?: string; kind?: string; why?: string; note?: string; readBy?: string };\n"
            f"export const GSC_META: GSCMeta = {json.dumps(meta, ensure_ascii=False)};\n"
            f"export const GSC: GSCStrategy[] = {json.dumps(rows, ensure_ascii=False, separators=(',', ':'))};\n"
            f"export const GSC_NOT: G50Not[] = {json.dumps(not_coded, ensure_ascii=False, separators=(',', ':'))};\n"
            f"export const GSC_ROWS: GSCRow[] = {json.dumps(list_rows, ensure_ascii=False, separators=(',', ':'))};\n")
    OUT.write_text(body, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(body) // 1024} KB): {len(rows)} strategies, {sum(1 for r in rows if r['rank'])} ranked, "
          f"{len(list_rows)} list rows, {len(not_coded)} not coded; starts {starts}")


if __name__ == "__main__":
    main()
