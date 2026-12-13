"""The Version 2 page's list-G data (channels 26-100 of the owner's first 100-channel Indian list):
frontend/app/premium-strategies/indiaV2gData.ts, from the cards (cards/<video>.txt), the registry (sg_strategies), the
readers' logs (sg_spec_w2..4.py: every video picked, what came of it, every method without an account and why), the
channel registry and the check results. Nothing here is a result: the strategies are not backtested (the owner's
instruction); the checks are correctness checks only.

    python -I sg_export.py <paper start ISO: the first session after the release>
    (env SG_EXPORT_OUT = another output file, for a local look before a release)
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import sg_strategies as SS  # noqa: E402
import ze_cardlib as CL  # noqa: E402

CL.HERE = HERE                                           # read this package's cards
OUT = Path(__import__("os").getenv("SG_EXPORT_OUT") or HERE.parents[2] / "frontend" / "app" / "premium-strategies"
           / "indiaV2gData.ts")
if len(sys.argv) < 2:
    raise SystemExit("usage: python -I sg_export.py <paper start ISO>")
PAPER_START = sys.argv[1]
# Strategies that went live later than list G (catalog.YC6H_IDS, wave H) show their own start; set at each wave's deploy:
LATE_START: dict[str, str] = {s: "2026-12-13T16:35:00Z" for s in ("G40-04", "G98-05", "G98-06", "G98-08", "G98-09")}  # wave H, 13 Dec 2026 22:05 IST
MODULE_LABEL = {"index-intraday": "Indian Index Intraday", "intraday-stocks": "Intraday Stocks",
                "premium-strategies": "NSE daily (swing)", "options": "NIFTY options bought"}
MARKET_LABEL = {"NIFTY": "NIFTY", "BANKNIFTY": "Bank Nifty", "NSE5": "NSE stocks (5-minute pool)",
                "NSE15": "NSE stocks (15-minute pool)", "NSED": "NSE stocks (daily pool)"}
SECTION = {"G2": "26-50", "G3": "51-75", "G4": "76-100"}


def _specs() -> dict:
    out = {"VIDEOS": [], "NOT_CODED": {}, "READ_NOTES": {}, "CHANNEL_NOTES": {}}
    for k in (2, 3, 4):
        if not (HERE / f"sg_spec_w{k}.py").exists():
            continue
        mod = importlib.import_module(f"sg_spec_w{k}")
        out["VIDEOS"] += list(getattr(mod, "VIDEOS", []))
        for key in ("NOT_CODED", "READ_NOTES", "CHANNEL_NOTES"):
            out[key].update(getattr(mod, key, {}))
    return out


def _checks() -> dict:
    res: dict = {}
    for f in sorted((HERE / "results").glob("checks_G*.json")) + [HERE / "results" / "checks.json"]:
        if f.exists():
            res.update(json.loads(f.read_text(encoding="utf-8")).get("results", {}))
    return res


def _t(vid: str, mmss: str) -> dict | None:
    return {"v": vid, "t": mmss} if mmss else None


def _picks() -> list:
    rows = []
    for f in sorted((HERE / "catalogue").glob("picks_G*.tsv")):
        for ln in f.read_text(encoding="utf-8").splitlines()[1:]:
            p = ln.split("\t")
            if len(p) >= 2 and p[0].strip():
                rows.append((p[0].strip(), p[1].strip(), (p[2] if len(p) > 2 else "").strip(), (p[3] if len(p) > 3 else "").strip()))
    return rows


def main() -> None:
    reg = json.loads((HERE / "registry" / "channels.json").read_text(encoding="utf-8"))
    spec, chk, picks = _specs(), _checks(), _picks()
    cards = {p.stem: CL.parse(p.stem) for p in sorted((HERE / "cards").glob("*.txt"))}
    meta_v = {vid: CL.video_meta(vid) for vid in cards}
    for vid, *_ in picks:
        meta_v.setdefault(vid, CL.video_meta(vid))
    by_sid = {s["sid"]: (vid, c, s) for vid, c in cards.items() for s in c["strategies"]}
    coded = []
    for sid in SS.NEW:
        rec = SS.YS.STRATEGIES[sid]
        if sid not in by_sid:
            raise SystemExit(f"{sid}: no card holds it")
        vid, c, s = by_sid[sid]
        mv = meta_v.get(vid) or CL.video_meta(vid)
        rules = [{"kind": r["kind"], "label": CL.KIND_LABEL.get(r["kind"], r["kind"]), "tag": r["tag"], "text": r["text"],
                  "quote": r["quote"], "times": [_t(vid, x) for x in r["times"]]} for r in s["rules"]]
        rules.sort(key=lambda r: (CL.KINDS_ORDER.index(r["kind"]) if r["kind"] in CL.KINDS_ORDER else 99))
        b = chk.get(sid, {})
        checks = {"lookahead": bool(b.get("lookahead_ok")), "fills": b.get("fill_problems", 1) == 0 and not b.get("error"),
                  "signals": b.get("signals", 0), "trades": b.get("trades", 0)}
        coded.append({
            "id": sid, "version": rec.version, "name": s["name"], "full": rec.name, "status": "coded",
            "readiness": "ready" if s.get("status") == "ready" else "assumptions", "channel": rec.chan,
            "video": vid, "title": mv["title"], "uploaded": mv["uploaded"], "minutes": mv["minutes"],
            "summary": c["summary"], "timeframes": c["timeframes"], "overnight": bool(rec.overnight or "NSED" in rec.markets),
            "market": " + ".join(MARKET_LABEL.get(m, m) for m in rec.markets), "module": rec.module,
            "moduleLabel": MODULE_LABEL.get(rec.module, rec.module), "sells": False, "rules": rules,
            "vague": [{"term": v["term"], "at": _t(vid, v["at"]), "why": v["why"], "coded": v["suggestion"]} for v in c["vague"]],
            "claims": [{"value": f"{x['value']} ({x['period']})" if x.get("period") else x["value"], "at": _t(vid, x["at"])}
                       for x in c["claims"]],
            "cites": [], "duplicateCheck": "checked against every strategy on the desk, list J's (registry/desk_library.txt) and the rest of list G",
            "paperStart": LATE_START.get(sid, PAPER_START), "checks": checks, "batch": "G", "missing": s.get("reasons") or []})
    chan_of_vid = {vid: key for vid, key, *_ in picks}
    not_coded = []
    for sid, (status, why, dup) in spec["NOT_CODED"].items():
        if sid in SS.NEW:
            raise SystemExit(f"{sid} is both coded and listed as not coded")
        hit = by_sid.get(sid)
        vid, c, s = hit if hit else (None, None, None)
        mv = (meta_v.get(vid) or CL.video_meta(vid)) if vid else {"title": ""}
        key = chan_of_vid.get(vid, "")
        not_coded.append({"id": sid, "name": s["name"] if s else sid, "channel": (reg.get(key) or {}).get("name", ""),
                          "videos": [{"v": vid, "title": mv["title"]}] if vid else [], "status": status, "reason": why,
                          "duplicateOf": dup, "module": (c or {}).get("module", "") if c else "",
                          "missing": (s or {}).get("reasons") or []})
    outcome = {v[0]: (v[3], v[4]) for v in spec["VIDEOS"]}
    chans = []
    for key, r in sorted(reg.items(), key=lambda kv: kv[1]["pos"]):
        vids = []
        for vid, k, role, why in picks:
            if k != key:
                continue
            mv = meta_v.get(vid) or {}
            c = cards.get(vid)
            oc, note = outcome.get(vid, ("", ""))
            if c is not None and c["strategies"]:          # its methods first; a reading note (a partly looped or
                what = "; ".join(f"{s['sid']}{' (coded)' if s['sid'] in SS.NEW else ' (' + spec['NOT_CODED'].get(s['sid'], ('not coded',))[0] + ')'}"
                                 for s in c["strategies"])   # garbled transcript) is added, never put in their place
                if vid in spec["READ_NOTES"]:
                    what += " - partly readable: " + spec["READ_NOTES"][vid]
            elif vid in spec["READ_NOTES"]:
                what = "not readable: " + spec["READ_NOTES"][vid]
            elif c is None:
                what = note or oc or "not read"
            else:
                what = "no strategy: " + c["summary"][:180]
            vids.append({"id": vid, "title": mv.get("title") or why, "uploaded": mv.get("uploaded", ""), "role": role,
                         "minutes": mv.get("minutes", 0), "captions": mv.get("captions", ""), "what": what})
        chans.append({"pos": r["pos"], "key": key, "name": r["name"], "found": r.get("pick_title") or "",
                      "channelId": r.get("pick") or "", "section": r["section"], "focus": r.get("pointer", ""),
                      "earlier": r.get("earlier") or "", "uncertain": not r.get("sure", True),
                      "videos": vids, "coded": [s["id"] for s in coded if s["video"] in {v["id"] for v in vids}],
                      "skipped": spec["CHANNEL_NOTES"].get(key, "" if vids else "no video picked")})
    n_read = sum(1 for vid, *_ in picks if vid in cards)
    meta = {"built": __import__("datetime").date.today().isoformat(), "paperStart": PAPER_START, "channels": len(reg),
            "batch": "G", "list": "channels 26-100 of the owner's first 100-channel Indian list (29 Nov 2026)",
            "videos": len(picks), "read": n_read, "noTranscript": sum(1 for v in spec["VIDEOS"] if v[3] in ("no transcript",)),
            "unreadable": sum(1 for v in spec["READ_NOTES"] if not (cards.get(v) or {}).get("strategies")), "noStrategy": sum(1 for vid, *_ in picks if vid in cards and not cards[vid]["strategies"]),
            "whisper": sum(1 for vid, *_ in picks if "Whisper" in str((meta_v.get(vid) or {}).get("captions", ""))),
            "coded": len(coded), "notCoded": len(not_coded),
            "incomplete": sum(1 for x in not_coded if x["status"] == "incomplete"),
            "duplicates": sum(1 for x in not_coded if x["status"] == "duplicate"),
            "blocked": sum(1 for x in not_coded if x["status"] == "blocked"),
            "concept": sum(1 for x in not_coded if x["status"] == "concept"),
            "checked": sum(1 for s in coded if s["checks"]["lookahead"] and s["checks"]["fills"]),
            "capital": 1_000_000, "source": SS.SOURCE}
    js = lambda x: json.dumps(x, indent=1, ensure_ascii=False)  # noqa: E731
    text = (
        "// GENERATED by backend/research/youtube_v2_g_2026_12/sg_export.py - do not edit by hand.\n"
        "// Version 2, list G (channels 26-100 of the owner's first 100-channel Indian list, 29 Nov 2026): every channel, every\n"
        "// video read, the strategies found with their rules (E stated in the video with its time and quote, A our\n"
        "// assumption), what was not coded and why, and the code checks. Each coded strategy paper trades Rs 10 lakh on the\n"
        "// desk (source youtube_v2, the same switches as batches 1 and 2). Not backtested: the owner asked for no backtests.\n\n"
        "import type { Iv2Channel, Iv2NotCoded, Iv2Strategy, Iv2Video } from \"./indiaV2Data\";\n"
        "export type Iv2gStrategy = Iv2Strategy & { batch: string; missing: string[] };\n"
        "export type Iv2gNotCoded = Iv2NotCoded & { missing: string[] };\n"
        "export type Iv2gChannel = Omit<Iv2Channel, \"videos\"> & { videos: (Iv2Video & { role: string })[] };\n\n"
        f"export const IV2G_META = {json.dumps(meta, ensure_ascii=False)};\n"
        f"export const IV2G: Iv2gStrategy[] = {js(coded)};\n"
        f"export const IV2G_NOT: Iv2gNotCoded[] = {js(not_coded)};\n"
        f"export const IV2G_CHANNELS: Iv2gChannel[] = {js(chans)};\n")
    OUT.write_bytes(text.encode("utf-8"))
    print("wrote", OUT, "coded", len(coded), "not coded", len(not_coded), "channels", len(chans))
    print(meta)


if __name__ == "__main__":
    main()
