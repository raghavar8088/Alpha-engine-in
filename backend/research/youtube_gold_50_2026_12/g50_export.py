"""Writes the app's data for the YouTube 50 gold strategies: frontend/app/premium-strategies/gold50Data.ts.
Everything comes from the study's own files - the searches (catalogue/search_*.json), the picks' captions screen
(catalogue/screen.json), every reading (read/<video>.json), the coded records (g50_strategies), the code checks
(results/checks.json) and the five-year backtest (results/backtest.json + results/bt/<sid>.json) - nothing is typed in.

    python -I g50_export.py <paper start ISO, e.g. 2026-12-05T18:30:00+00:00>

Ranking (backtest): strategies with at least MIN_TRADES trades in the test window, ordered by the t-statistic of their
net R per trade (how far the average trade is from zero after costs, given how many trades and how noisy they are);
ties by return. Rank 1 can still lose money: the rank orders, it does not approve.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE.parents[2] / "frontend" / "app" / "premium-strategies" / "gold50Data.ts"

import g50_strategies as ZG  # noqa: E402

MIN_TRADES = 100
VERDICTS = {"complete": "Complete rules", "incomplete": "Rules incomplete", "ambiguous": "Ambiguous (no default)",
            "concept": "No testable rule", "blocked": "Needs data the desk lacks", "not_applicable": "Not a gold method"}


def _j(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _limits(lim) -> str:
    if lim.max_per_day >= 99:
        return "one position at a time, no daily cap"
    s = f"at most {lim.max_per_day} trade{'s' if lim.max_per_day > 1 else ''} a day"
    if lim.max_per_day > 1 and lim.second_only_after_stop:
        s += ", a further trade only after a stop-out"
    if lim.stop_after_target:
        s += ", none after a target"
    if lim.max_stops_per_day < 99:
        s += f", done after {lim.max_stops_per_day} stop{'s' if lim.max_stops_per_day > 1 else ''}"
    return s


def _stat(b: dict | None):
    if not b or not b.get("trades"):
        return None
    return {"n": b["trades"], "wr": b.get("win_rate"), "avgR": b.get("avg_r"), "pf": b.get("pf"), "pnl": b.get("pnl")}


def _bt(sid: str, summ: dict | None):
    full = _j(HERE / "results" / "bt" / f"{sid}.json")
    if not full or "error" in full:
        return None
    f = full
    out = {
        "trades": f["trades"], "net": f["net"], "gross": f["gross"], "charges": f["charges"], "ret": f["return_pct"],
        "equity": f["equity"], "capped": f.get("capped_trades", 0), "days": f["days"], "from": f["from"], "to": f["to"],
        "signals": f.get("signals", 0), "ranked": bool(f.get("ranked")),
    }
    if f["trades"]:
        out.update({
            "wr": f["win_rate"], "pf": f["pf"], "avgR": f["avg_r"], "exp": f["expectancy"], "t": f["t_stat"],
            "avgWinR": f["avg_win_r"], "avgLossR": f["avg_loss_r"], "payoff": f["payoff"], "costR": f["cost_r"],
            "dd": f["max_dd_pct"], "ddRs": f["max_dd_rs"], "winRow": f["max_wins_row"], "lossRow": f["max_losses_row"],
            "tradingDays": f["trading_days"], "profitDays": f["profit_days"], "dayWr": f["day_win_rate"],
            "avgDay": f["avg_day_pnl"], "avgDayRet": f["avg_day_ret_pct"], "avgMonthRet": f["avg_month_ret_pct"],
            "posMonths": f["pos_months"], "months": f["months"], "cagr": f["cagr_pct"], "sharpe": f["sharpe"],
            "sortino": f["sortino"], "recovery": f["recovery"], "holdMin": f["avg_hold_min"], "perDay": f["trades_per_day"],
            "byYear": [[y, {**(_stat(v) or {}), "ret": v.get("return_pct")}] for y, v in f["by_year"].items()],
            "byTrend": [[k, _stat(v)] for k, v in f["by_trend"].items()],
            "byVol": [[k, _stat(v)] for k, v in f["by_vol"].items()],
            "bySession": [[k, _stat(v)] for k, v in f["by_session"].items()],
            "bySide": [[k, _stat(v)] for k, v in f["by_side"].items()],
            "exits": [[k, v] for k, v in f["exits"].items()],
            "monthly": [[a, b] for a, b in zip(f["month_labels"], f["monthly_pct"])],
            "curve": f["curve"],
        })
        pub = f.get("publication") or {}
        if pub:
            out["pub"] = {"date": pub["published"], "before": _stat(pub.get("before")), "after": _stat(pub.get("after"))}
    return out


def _rank(rows: list) -> None:
    ok = [r for r in rows if r["bt"] and r["bt"]["ranked"]]
    ok.sort(key=lambda r: (-(r["bt"].get("t") or 0.0), -(r["bt"].get("ret") or 0.0)))
    for i, r in enumerate(ok, 1):
        b = r["bt"]
        sign = "above" if (b.get("avgR") or 0) > 0 else "below"
        r["rank"] = i
        r["rankNote"] = (f"t = {b['t']} on {b['trades']} trades: the average trade is {b['avgR']:+.3f}R after costs, "
                         f"{sign} zero; profit factor {b['pf']}, worst fall {b['dd']}%.")
    for r in rows:
        if r.get("rank") is None:
            r["rank"] = None
            n = (r["bt"] or {}).get("trades", 0)
            r["rankNote"] = (f"Not ranked: {n} trades in the test window (at least {MIN_TRADES} needed)."
                             if r["bt"] else "Not ranked: no backtest result.")


# The settings the code writes as a minute of the day (T(h, m) or h * 60), in the clock the key names (NY when unnamed).
# range_from / range_to are London hours, and *_len / *_wait are durations: not listed.
CLOCK = {"from", "to", "from_ny", "to_ny", "from_ist", "to_ist", "exit_ist", "asia_from", "asia_to", "lon_from", "lon_to",
         "ny_from", "ny_to", "box_from", "box_to", "sess_from", "sess_to", "session_from_ny", "session_to_ny", "start_ny",
         "end_ny", "mark_ny", "open_min"}


def _pv(k: str, v):
    """A parameter as the app shows it: a minute of the day (CLOCK) as HH:MM, a minute-of-day window as HH:MM-HH:MM,
    weekdays (Monday 0) by name, other lists joined; other single values unchanged."""
    if k in CLOCK and isinstance(v, int) and 0 <= v <= 1440:
        return f"{v // 60:02d}:{v % 60:02d}"
    if not isinstance(v, (list, tuple)):
        return v
    if k == "days":
        return ", ".join(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[int(x)] for x in v)
    if len(v) == 2 and all(isinstance(x, int) and 0 <= x <= 1440 for x in v):
        return "-".join(f"{x // 60:02d}:{x % 60:02d}" for x in v)
    return ", ".join(str(x) for x in v)


def build(paper_start: str = "") -> tuple[dict, list, list]:
    """(meta, rows, not_coded) from the study's files: what the app shows and g50_report.py writes out."""
    screen = _j(HERE / "catalogue" / "screen.json", {})
    checks = (_j(HERE / "results" / "checks.json", {}) or {}).get("results", {})
    bts = _j(HERE / "results" / "backtest.json", {}) or {}
    reads = {p.stem: _j(p) for p in sorted((HERE / "read").glob("*.json"))}
    rows = []
    for r in ZG._NEW:
        rd = reads.get(r.video) or {}
        st = (rd.get("strategies") or [{}])[r.strategy]
        sc = screen.get(r.video, {})
        ck = checks.get(r.sid, {})
        rules = [{"tag": x.get("tag", "E"), "label": x.get("label") or x.get("kind", ""), "text": x.get("text", ""),
                  "quote": x.get("quote", ""), "t": x.get("t", "")} for x in st.get("rules") or []]
        rules += [{"tag": "A", "label": "Assumption", "text": a, "quote": "", "t": ""} for a in r.assume]
        rows.append({
            "id": r.sid, "version": r.version, "category": r.category, "name": r.name, "channel": r.chan,
            "video": r.video, "title": rd.get("title") or sc.get("title", ""), "uploaded": sc.get("upload", ""),
            "minutes": sc.get("minutes", 0), "language": rd.get("language", ""),
            "timeframes": [f"{t}m" if t < 60 else (f"{t // 60}h" if t < 1440 else "1d") for t in r.tfs],
            "summary": st.get("summary") or st.get("name", ""),
            "params": {k: _pv(k, v) for k, v in r.params.items()}, "limits": _limits(r.limits),
            "rules": rules, "gaps": st.get("gaps") or [], "claims": st.get("claims") or "",
            "similar": st.get("similar_existing") or [], "similarNote": st.get("similar_note") or "",
            "checks": {"lookahead": bool(ck.get("lookahead_ok")), "fills": ck.get("fill_problems", 1) == 0 and bool(ck),
                       "signals": ck.get("signals", 0), "trades": ck.get("trades", 0)},
            "bt": _bt(r.sid, (bts.get("strategies") or {}).get(r.sid)),
        })
    _rank(rows)
    coded_videos = {r.video for r in ZG._NEW}
    reasons = _j(HERE / "registry" / "not_coded.json", {}) or {}      # why a complete method was not coded
    not_coded = []
    for v, rd in reads.items():
        if v in coded_videos:
            continue
        sc = screen.get(v, {})
        label = VERDICTS.get(rd.get("verdict", ""), rd.get("verdict", ""))
        why = rd.get("why", "")[:400]
        rs = reasons.get(v)
        if isinstance(rs, dict):
            label, why = f"{label} - {rs['kind']}", f"{rs['reason']} {why}"
        not_coded.append({"video": v, "channel": rd.get("channel") or sc.get("channel", ""), "title": rd.get("title") or sc.get("title", ""),
                          "verdict": rd.get("verdict", ""), "label": label, "why": why})
    # the complete methods that were held back first (by reason), then the rest by verdict
    not_coded.sort(key=lambda x: (0 if " - " in x["label"] else 1, x["label"], x["channel"].lower()))
    searches = {}
    for p in sorted((HERE / "catalogue").glob("search_*.json")):
        s = _j(p)
        e = searches.setdefault(s["category"].split("-")[0], {"queries": [], "results": 0, "new": 0})   # "scalping-w3" -> scalping
        e["queries"] = e["queries"] + list(s["queries"])
        e["results"] += s.get("results", 0)
        e["new"] += len(s.get("hits") or [])
    picks = sum(1 for p in (HERE / "catalogue").glob("picks_*.tsv")
                for line in p.read_text(encoding="utf-8").splitlines()[1:] if line.strip())
    verdicts: dict = {}
    for rd in reads.values():
        verdicts[rd.get("verdict", "?")] = verdicts.get(rd.get("verdict", "?"), 0) + 1
    meta = {
        "built": date.today().isoformat(), "paperStart": paper_start, "picks": picks, "captions": len(screen),
        "read": len(reads), "verdicts": verdicts, "coded": len(rows),
        "categories": {k: sum(1 for r in rows if r["category"] == k) for k in ZG.CATEGORIES},
        "categoryNames": ZG.CATEGORIES, "searches": searches,
        "backtest": {k: bts.get(k) for k in ("built", "costs", "capital", "risk", "margin", "from", "to", "rows", "data",
                                               "min_trades")},
        "checked": sum(1 for r in rows if r["checks"]["lookahead"] and r["checks"]["fills"]),
    }
    return meta, rows, not_coded


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    paper_start = sys.argv[1] if len(sys.argv) > 1 else ""
    meta, rows, not_coded = build(paper_start)
    body = ("// Generated by backend/research/youtube_gold_50_2026_12/g50_export.py - do not edit by hand.\n"
            "// The YouTube 50 gold strategies: their rules from the videos, code checks and the five-year backtest.\n"
            "/* eslint-disable */\n"
            "export type G50Stat = { n: number; wr: number | null; avgR: number | null; pf: number | null; pnl: number | null; ret?: number | null };\n"
            "export type G50Rule = { tag: \"E\" | \"I\" | \"A\"; label: string; text: string; quote: string; t: string };\n"
            "export type G50Bt = { trades: number; net: number; gross: number; charges: number; ret: number; equity: number; capped: number;\n"
            "  days: number; from: string; to: string; signals: number; ranked: boolean; wr?: number; pf?: number | null; avgR?: number;\n"
            "  exp?: number; t?: number; avgWinR?: number | null; avgLossR?: number | null; payoff?: number | null; costR?: number;\n"
            "  dd?: number; ddRs?: number; winRow?: number; lossRow?: number; tradingDays?: number; profitDays?: number; dayWr?: number;\n"
            "  avgDay?: number; avgDayRet?: number; avgMonthRet?: number; posMonths?: number; months?: number; cagr?: number;\n"
            "  sharpe?: number; sortino?: number; recovery?: number | null; holdMin?: number; perDay?: number;\n"
            "  byYear?: [string, G50Stat][]; byTrend?: [string, G50Stat | null][]; byVol?: [string, G50Stat | null][];\n"
            "  bySession?: [string, G50Stat | null][]; bySide?: [string, G50Stat | null][]; exits?: [string, number][];\n"
            "  monthly?: [string, number][]; curve?: [string, number][];\n"
            "  pub?: { date: string; before: G50Stat | null; after: G50Stat | null } };\n"
            "export type G50Strategy = { id: string; version: string; category: string; name: string; channel: string; video: string;\n"
            "  title: string; uploaded: string; minutes: number; language: string; timeframes: string[]; summary: string;\n"
            "  params: Record<string, number | string | boolean>; limits: string; rules: G50Rule[]; gaps: string[]; claims: string;\n"
            "  similar: string[]; similarNote: string; checks: { lookahead: boolean; fills: boolean; signals: number; trades: number };\n"
            "  bt: G50Bt | null; rank: number | null; rankNote: string };\n"
            "export type G50Not = { video: string; channel: string; title: string; verdict: string; label: string; why: string };\n"
            "export type G50Meta = { built: string; paperStart: string; picks: number; captions: number; read: number;\n"
            "  verdicts: Record<string, number>; coded: number; categories: Record<string, number>; categoryNames: Record<string, string>;\n"
            "  searches: Record<string, { queries: string[]; results: number; new: number }>;\n"
            "  backtest: { built: string | null; costs: string | null; capital: number | null; risk: number | null; margin: number | null;\n"
            "    from: string | null; to: string | null; rows: number | null; data: Record<string, unknown> | null; min_trades: number | null };\n"
            "  checked: number };\n"
            f"export const G50_META: G50Meta = {json.dumps(meta, ensure_ascii=False)};\n"
            f"export const G50: G50Strategy[] = {json.dumps(rows, ensure_ascii=False, separators=(',', ':'))};\n"
            f"export const G50_NOT: G50Not[] = {json.dumps(not_coded, ensure_ascii=False, separators=(',', ':'))};\n")
    OUT.write_text(body, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(body) // 1024} KB): {len(rows)} strategies, {sum(1 for r in rows if r['rank'])} ranked, "
          f"{len(not_coded)} videos not coded")


if __name__ == "__main__":
    main()
