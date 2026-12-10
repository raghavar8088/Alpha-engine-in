"""Writes the page's data for the YouTube option strategies (frontend/app/premium-strategies/deltaOptionsData.ts) from
the readings (read/*.json), the video lists (catalogue/picks.tsv = list 1, picks2.tsv = list 2, the owner's 50 more
channels with their row numbers; rows2_notes.json for rows no video could be read for) and the coded strategies
(dx_strategies.STRATEGIES).

    python -I dx_export.py <frontend/app/premium-strategies directory>
"""

from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dx_strategies as DS  # noqa: E402

SHARED = [
    "A: times are IST (every speaker ties his clock to Delta's 17:30 IST BTC expiry, or says IST)",
    "A: ATM is the listed strike nearest the spot index; OTM n counts the listed strikes with both sides quoted outward from it (AlgoTest's OTM n)",
    "A: a premium is the mid of the best bid and ask; 'a premium near $X' is the out-of-the-money strike whose mid is nearest X",
    "A: stops, targets and triggers are checked on the mid at every minute's snapshot; the order fills on the next snapshot, buys at the ask and sales at the bid",
    "A: a leg still open at its expiry settles at its intrinsic value (Delta: BTC 17:30 IST, XAUT 21:30 IST)",
    "A: one unit = one contract of each leg (times its ratio); units are sized at 1% of the account at risk, the desk's rule",
    "A: gold methods taught on MCX gold trade on Delta's XAUT options, the only gold options the desk can quote: distances kept as % of the price",
    "A: methods taught on US or Indian index options (SPY, SPX, stocks, NIFTY, SENSEX) trade on Delta's BTC options: deltas, days to expiry and shares of the credit kept as stated, the BTC expiry nearest the stated days standing in for the speaker's",
    "A: on those, a distance in index points becomes the same share of BTC, and the speaker's clock keeps the same time before the expiry (SPX's 4 p.m. ET and NIFTY's or SENSEX's 3:30 p.m. become Delta's 17:30 IST)",
]


def list_starts() -> dict[int, str]:
    """When each list's books start paper trading (UTC), read from the desk's own defaults so the page and the desk can
    never disagree: settings.DXO_START_T (PREMIUM_DXO_START, list 1) and settings.DXO_STARTS[2] (PREMIUM_DXO2_START)."""
    src = (HERE.parents[2] / "premium-paper-service" / "settings.py").read_text(encoding="utf-8")
    out = {}
    for n, env in ((1, "PREMIUM_DXO_START"), (2, "PREMIUM_DXO2_START")):
        m = re.search(r'os\.getenv\("%s",\s*"([^"]+)"\)' % env, src)
        if not m:
            raise SystemExit(f"settings.py has no {env} default")
        out[n] = datetime.fromisoformat(m.group(1)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


COSTS = ("Delta India's option fees: min(0.01% of the underlying's value, 3.5% of the premium) per contract per fill, plus 18% GST; "
         "an in-the-money settlement pays min(0.015% of the value, 5% of the settlement value) plus GST. One contract is 0.001 BTC "
         "or 0.001 XAUT. Margin: a covered structure blocks its maximum loss; a sold leg without cover blocks its premium plus 1% "
         "of the underlying's value.")


def _sec(t: str | None) -> int | None:
    if not t:
        return None
    try:
        parts = [int(x) for x in t.split(":")]
    except ValueError:
        return None
    s = 0
    for p in parts:
        s = s * 60 + p
    return s


def main(out_dir: str) -> None:
    picks: dict = {}
    for n, name in ((1, "picks.tsv"), (2, "picks2.tsv")):
        f = HERE / "catalogue" / name
        if f.exists():
            for r in csv.DictReader(open(f, encoding="utf-8"), delimiter="\t"):
                picks[r["video"]] = {**r, "list": n}
    notes_f = HERE / "catalogue" / "rows2_notes.json"
    row_notes = json.loads(notes_f.read_text(encoding="utf-8")) if notes_f.exists() else {}
    coder_f = HERE / "catalogue" / "coder2.json"        # complete readings the coder held back, with why
    coder = json.loads(coder_f.read_text(encoding="utf-8")) if coder_f.exists() else {}
    reads = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "read").glob("*.json"))}
    starts = list_starts()
    coded_by_video: dict[str, list[str]] = {}
    strategies = []
    for sid, r in DS.STRATEGIES.items():
        vid, n = r.video.split("#")
        rd = reads[vid]
        st = rd["strategies"][int(n)]
        pk = picks.get(vid, {})
        coded_by_video.setdefault(vid, []).append(sid)
        for v2 in getattr(r, "same", ()):                # another video teaching the same set-up
            coded_by_video.setdefault(v2, []).append(sid)
        rules = [{"tag": x.get("tag"), "kind": x.get("kind"), "text": x.get("text"), "t": x.get("t"), "s": _sec(x.get("t"))}
                 for x in st.get("rules") or []]
        strategies.append({
            "sid": sid, "und": r.und, "mkt": r.mkt, "name": r.name, "channel": pk.get("channel") or r.channel, "video": vid,
            "title": rd.get("title") or pk.get("title"), "minutes": int(pk["minutes"]) if pk.get("minutes") else None,
            "url": f"https://www.youtube.com/watch?v={vid}", "setup": r.cls.SETUP, "reading": st.get("name"),
            "origin": st.get("market_origin"), "rules": rules, "assume": list(r.assume), "gaps": list(st.get("gaps") or []),
            "slots": len(r.slots), "list": pk.get("list", 1), "row": int(pk["row"]) if pk.get("row") else None,
            "paperStart": starts[pk.get("list", 1)],
        })
    videos = []
    for vid, pk in picks.items():
        rd = reads.get(vid)
        # a video shows under the tab of the books it gave (a US video found for gold may give a bitcoin book)
        unds = {DS.STRATEGIES[c].und for c in coded_by_video.get(vid, [])}
        group = "btc" if unds == {"BTC"} else "gold" if unds == {"XAUT"} else pk["group"]
        cd = coder.get(vid)
        if cd and coded_by_video.get(vid):
            raise SystemExit(f"{vid} is both coded and held back in coder2.json")
        verdict = cd["verdict"] if cd else (rd or {}).get("verdict", "unread")
        why = (rd or {}).get("why", "") + (f" Coder: {cd['note']}" if cd else "")
        gave = (rd or {}).get("gave", "")
        if cd:
            gave = f"{gave} Coder: {cd['note']}" if gave else ""
        videos.append({
            "video": vid, "group": group, "channel": pk["channel"], "title": (rd or {}).get("title") or pk["title"],
            "list": pk["list"], "row": int(pk["row"]) if pk.get("row") else None,
            "minutes": int(pk["minutes"]) if pk.get("minutes") else None, "url": f"https://www.youtube.com/watch?v={vid}",
            "verdict": verdict, "why": why, "gave": gave,
            "coded": coded_by_video.get(vid, []),
            "strategies": [{"name": s.get("name"), "verdict": cd["verdict"] if cd else (s.get("verdict") or (rd or {}).get("verdict"))}
                           for s in ((rd or {}).get("strategies") or [])],
        })
    meta = {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "videos": len(videos), "coded": len(strategies),
            "btc": sum(s["und"] == "BTC" for s in strategies), "gold": sum(s["und"] == "XAUT" for s in strategies),
            "shared": SHARED, "costs": COSTS,
            "rows2": [{"row": int(k), **v} for k, v in sorted(row_notes.items(), key=lambda kv: int(kv[0]))]}
    head = (
        "// Generated by backend/research/youtube_delta_options_2026_12/dx_export.py from the readings (read/*.json), the video\n"
        "// list and dx_strategies.py - do not edit by hand. The YouTube option strategies paper traded on Delta Exchange's\n"
        "// real BTC and XAUT option quotes (Premium Strategies > Crypto / Gold > Options on Delta).\n"
        "export type DxRule = { tag: string; kind: string; text: string; t?: string | null; s?: number | null };\n"
        "export type DxStrategy = { sid: string; und: \"BTC\" | \"XAUT\"; mkt: string; name: string; channel: string; video: string;\n"
        "  title: string; minutes: number | null; url: string; setup: string; reading: string; origin?: string | null; rules: DxRule[];\n"
        "  assume: string[]; gaps: string[]; slots: number; list?: number; row?: number | null; paperStart: string };\n"
        "export type DxVideo = { video: string; group: string; channel: string; title: string; minutes: number | null; url: string;\n"
        "  verdict: string; why: string; gave: string; coded: string[]; strategies: { name: string; verdict: string }[];\n"
        "  list?: number; row?: number | null };\n"
        "export type DxRowNote = { row: number; channel: string; group: string; note: string };\n"
        "export type DxMeta = { built: string; videos: number; coded: number; btc: number; gold: number; shared: string[];\n"
        "  costs: string; rows2: DxRowNote[] };\n"
    )
    body = (f"export const DX_META: DxMeta = {json.dumps(meta, ensure_ascii=False)};\n"
            f"export const DX: DxStrategy[] = {json.dumps(strategies, ensure_ascii=False)};\n"
            f"export const DX_VIDEOS: DxVideo[] = {json.dumps(videos, ensure_ascii=False)};\n")
    out = Path(out_dir) / "deltaOptionsData.ts"
    out.write_bytes((head + body).encode("utf-8"))
    print(f"{out}: {len(strategies)} strategies, {len(videos)} videos, {out.stat().st_size // 1024} KB")
    st = Path(out_dir) / "deltaOptionsStarts.ts"            # small on purpose: every leaderboard's tradingDays.ts reads it
    st.write_bytes((
        "// Generated by backend/research/youtube_delta_options_2026_12/dx_export.py - do not edit by hand. When each YouTube\n"
        "// option strategy on Delta starts paper trading (UTC): its list's start, the desk's settings.dxo_start(list).\n"
        f"export const DX_STARTS: Record<string, string> = {json.dumps({s['sid']: s['paperStart'] for s in strategies})};\n"
    ).encode("utf-8"))
    print(f"{st}: {len(strategies)} starts {sorted(set(starts.values()))}")


if __name__ == "__main__":
    main(sys.argv[1])
