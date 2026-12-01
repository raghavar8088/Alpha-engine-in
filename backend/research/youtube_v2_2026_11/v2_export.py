"""The Version 2 tabs' data: frontend/app/premium-strategies/indiaV2Data.ts, from the cards (cards/<video>.txt), the
registry (v2_strategies), the channel list (registry/channels_v2.json), the picks and the check results. Nothing here
is a result: the strategies are not backtested (the owner's instruction), the checks are correctness checks only.

    python -I v2_export.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v2_strategies as VS  # noqa: E402
import ze_cardlib as CL  # noqa: E402

CL.HERE = HERE                                           # read this package's cards, not the shortlist's
OUT = HERE.parents[2] / "frontend" / "app" / "premium-strategies" / "indiaV2Data.ts"
PAPER_START = "2026-12-02T03:30:00Z"                    # settings.YC6_START_T
MODULE_LABEL = {"index-intraday": "Indian Index Intraday", "intraday-stocks": "Intraday Stocks",
                "premium-strategies": "NSE daily (swing)", "gold-desk": "Gold", "options": "NIFTY options bought",
                "prelive-selling": "NIFTY options sold"}
MARKET_LABEL = {"NIFTY": "NIFTY", "BANKNIFTY": "Bank Nifty", "NSE5": "NSE stocks (5-minute pool)",
                "NSE15": "NSE stocks (15-minute pool)", "NSED": "NSE stocks (daily pool)",
                "XAUUSD": "Gold (Delta Exchange XAUTUSD)", "NIFTY_OPT": "NIFTY options (recorded quotes)"}
# the strategies with no account, and why (their cards say the same with the video's own words)
NOT_CODED = {
    "EL2-03": ("blocked", "the VWAP needs real traded volume; the desk's NIFTY index minutes carry none (futures volume is not recorded)", None),
    "EL2-04": ("incomplete", "the clip stops before the ADX trend rule: no entry trigger, stop, target or exit is stated", None),
    "EL2-05": ("incomplete", "the captions are too garbled to read the stop's candle, the exit or the target", "VB-01"),
    "CF2-01": ("blocked", "the bias signal is the creator's own indicator (TradeStom), whose rules are not disclosed", None),
    "CF2-04": ("duplicate", "a break of a tested level, a pin-bar retest, a small stop and a 2-3R target repeat a desk strategy", "BG-09"),
    "IH2-00": ("duplicate", "the channel's first version; its own update is the record that trades", "IH2-01"),
    "IH2-02": ("incomplete", "the captions garble the RSI period, its levels and the side rules", None),
    "VP2-01": ("incomplete", "the captions are too garbled to define the pattern, the entry, the stop or the target", None),
    "VB2-01": ("incomplete", "an exit lesson with a template: no entry trigger, stop or target", "MC-01"),
    "NB2-01": ("concept", "the creator presents OHL as a strategy that fails in practice", None),
    "NM2-02": ("duplicate", "the same creator's same framework as NM2-01", "NM2-01"),
    "AT2-04": ("duplicate", "Neeraj Joshi's EMA 50/100 + Stochastic scalp is already on the desk", "NJ-05"),
    "AT2-02": ("blocked", "a sell-today-buy-tomorrow option position: the desk's option books are one session long", None),
}


def _card_module(vid: str) -> str:
    for ln in (HERE / "cards" / f"{vid}.txt").read_text(encoding="utf-8").splitlines():
        if ln.startswith("module:"):
            return ln.split(":", 1)[1].strip()
    return ""


def _t(vid: str, mmss: str) -> dict | None:
    return {"v": vid, "t": mmss} if mmss else None


def _checks() -> tuple[dict, dict]:
    bar = json.loads((HERE / "results" / "checks.json").read_text(encoding="utf-8"))["results"]
    opt = json.loads((HERE / "results" / "checks_opt.json").read_text(encoding="utf-8"))
    return bar, opt


def main() -> None:
    reg = json.loads((HERE / "registry" / "channels_v2.json").read_text(encoding="utf-8"))
    picks = [ln.split("\t") for ln in (HERE / "catalogue" / "picks_S1.tsv").read_text(encoding="utf-8").splitlines()[1:] if ln.strip()]
    cards = {p.stem: CL.parse(p.stem) for p in sorted((HERE / "cards").glob("*.txt"))}
    bar, opt = _checks()
    meta_v = {vid: CL.video_meta(vid) for vid, *_ in picks}
    by_sid = {}
    for vid, c in cards.items():
        for s in c["strategies"]:
            by_sid[s["sid"]] = (vid, c, s)
    coded = []
    for sid in VS.NEW:
        rec = VS.YS.STRATEGIES[sid]
        vid, c, s = by_sid[sid]
        mv = meta_v.get(vid) or CL.video_meta(vid)
        rules = [{"kind": r["kind"], "label": CL.KIND_LABEL.get(r["kind"], r["kind"]), "tag": r["tag"], "text": r["text"],
                  "quote": r["quote"], "times": [_t(vid, x) for x in r["times"]]} for r in s["rules"]]
        rules.sort(key=lambda r: (CL.KINDS_ORDER.index(r["kind"]) if r["kind"] in CL.KINDS_ORDER else 99))
        is_opt = "NIFTY_OPT" in rec.markets
        if is_opt:
            o = opt["results"].get(sid, {})
            checks = {"lookahead": bool(opt.get("lookahead_ok")), "fills": o.get("fill_problems", 1) == 0,
                      "signals": o.get("signals", 0), "trades": o.get("trades", 0)}
        else:
            b = bar.get(sid, {})
            checks = {"lookahead": bool(b.get("lookahead_ok")), "fills": b.get("fill_problems", 1) == 0,
                      "signals": b.get("signals", 0), "trades": b.get("trades", 0)}
        mk = "NIFTY options sold (recorded quotes)" if sid in VS.SELL_BOOK else \
            " + ".join(MARKET_LABEL.get(m, m) for m in rec.markets)
        coded.append({
            "id": sid, "version": rec.version, "name": s["name"], "full": rec.name, "status": "coded",
            "readiness": "ready" if c and s.get("status") == "ready" else "assumptions", "channel": rec.chan,
            "video": vid, "title": mv["title"], "uploaded": mv["uploaded"], "minutes": mv["minutes"],
            "summary": c["summary"], "timeframes": c["timeframes"], "overnight": bool(rec.overnight or "NSED" in rec.markets),
            "market": mk, "module": rec.module, "moduleLabel": MODULE_LABEL.get(rec.module, rec.module),
            "sells": sid in VS.SELL_BOOK, "rules": rules,
            "vague": [{"term": v["term"], "at": _t(vid, v["at"]), "why": v["why"], "coded": v["suggestion"]} for v in c["vague"]],
            "claims": [{"value": f"{x['value']} ({x['period']})" if x.get("period") else x["value"], "at": _t(vid, x["at"])}
                       for x in c["claims"]],
            "cites": [], "duplicateCheck": "no strategy in the desk's library or the earlier studies has these rules",
            "paperStart": PAPER_START, "checks": checks})
    not_coded = []
    for sid, (status, why, dup) in NOT_CODED.items():
        vid, c, s = by_sid[sid]
        mv = meta_v.get(vid) or CL.video_meta(vid)
        not_coded.append({"id": sid, "name": s["name"], "channel": (reg.get(next((k for v_, k, *_ in picks if v_ == vid), ""), {}) or {}).get("name", ""),
                          "videos": [{"v": vid, "title": mv["title"]}], "status": status, "reason": why, "duplicateOf": dup,
                          "module": _card_module(vid)})
    # channels of batch 1 with their videos; the other 75 listed as later batches
    chans = []
    for key, r in sorted(reg.items(), key=lambda kv: kv[1]["pos"]):
        vids = []
        for vid, k, role, why in picks:
            if k != key:
                continue
            mv = meta_v.get(vid) or {}
            c = cards.get(vid)
            if c is None:
                what = "no captions in any language (a transcription needs the owner's OK)"
            elif not c["strategies"]:
                what = "no strategy: " + c["summary"][:160]
            else:
                what = "; ".join(f"{s['sid']}{' (coded)' if s['sid'] in VS.NEW else ''}" for s in c["strategies"])
            vids.append({"id": vid, "title": mv.get("title") or why, "uploaded": mv.get("uploaded", ""),
                         "minutes": mv.get("minutes", 0), "captions": mv.get("captions", ""), "what": what})
        skipped = ""
        if r["section"] == "S1" and not vids:
            skipped = {"thetraderoom": "every strategy video was read by the earlier Trade Room study (TR-02/03/04)",
                       "finallynitin": "the YouTube channel of that name is an AI-music channel, not the CPR trader",
                       "sensibull": "only option-basics episodes, no strategy video"}.get(key, "no strategy video found")
        elif r["section"] != "S1":
            skipped = "a later batch (channels 26-100 are read after batch 1)"
        chans.append({"pos": r["pos"], "key": key, "name": r["name"], "found": r.get("pick_title") or "",
                      "channelId": r.get("pick") or "", "section": r["section"], "focus": r["focus"],
                      "earlier": r.get("earlier") or r.get("lists") or "", "uncertain": not r.get("sure", True),
                      "videos": vids, "coded": [s["id"] for s in coded if s["video"] in {v["id"] for v in vids}],
                      "skipped": skipped})
    n_cards_with = sum(1 for c in cards.values() if c["strategies"])
    meta = {"built": "2026-12-01", "paperStart": PAPER_START, "channels": 100, "batch": "1-25",
            "batchChannels": sum(1 for r in reg.values() if r["section"] == "S1"), "videos": len(picks),
            "read": len(cards), "noCaptions": len(picks) - len(cards), "noStrategy": len(cards) - n_cards_with,
            "coded": len(coded), "notCoded": len(not_coded),
            "incomplete": sum(1 for x in not_coded if x["status"] == "incomplete"),
            "duplicates": sum(1 for x in not_coded if x["status"] == "duplicate"),
            "blocked": sum(1 for x in not_coded if x["status"] == "blocked"),
            "concept": sum(1 for x in not_coded if x["status"] == "concept"),
            "checked": sum(1 for s in coded if s["checks"]["lookahead"] and s["checks"]["fills"]),
            "capital": 1_000_000, "source": VS.SOURCE}
    js = lambda x: json.dumps(x, indent=1, ensure_ascii=False)  # noqa: E731
    text = (
        "// GENERATED by backend/research/youtube_v2_2026_11/v2_export.py - do not edit by hand.\n"
        "// Version 2 (the owner's 100-channel Indian list, 29 Nov 2026; batch 1 = channels 1-25): every channel, every video\n"
        "// read, the strategies found with their rules (E stated in the video with its time, A our assumption), what was not\n"
        "// coded and why, and the code checks. Each coded strategy paper trades Rs 10 lakh on the desk (source youtube_v2).\n"
        "// Not backtested: the owner asked for no backtests.\n\n"
        "import type { GyStrategy, GyTime } from \"./goldYtData\";\n"
        "export type { GyTime as Iv2Time };\n"
        "export type Iv2Strategy = GyStrategy & { module: string; moduleLabel: string; sells: boolean };\n"
        "export type Iv2NotCoded = { id: string; name: string; channel: string; videos: { v: string; title: string }[];\n"
        "  status: \"blocked\" | \"duplicate\" | \"concept\" | \"incomplete\"; reason: string; duplicateOf: string | null; module: string };\n"
        "export type Iv2Video = { id: string; title: string; uploaded: string; minutes: number; captions: string; what: string };\n"
        "export type Iv2Channel = { pos: number; key: string; name: string; found: string; channelId: string; section: string;\n"
        "  focus: string; earlier: string; uncertain: boolean; videos: Iv2Video[]; coded: string[]; skipped: string };\n\n"
        f"export const IV2_META = {json.dumps(meta, ensure_ascii=False)};\n"
        f"export const IV2: Iv2Strategy[] = {js(coded)};\n"
        f"export const IV2_NOT: Iv2NotCoded[] = {js(not_coded)};\n"
        f"export const IV2_CHANNELS: Iv2Channel[] = {js(chans)};\n")
    OUT.write_bytes(text.encode("utf-8"))
    print("wrote", OUT, "coded", len(coded), "not coded", len(not_coded), "channels", len(chans), meta)


if __name__ == "__main__":
    main()
