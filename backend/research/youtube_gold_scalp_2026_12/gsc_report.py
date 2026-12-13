"""Writes REPORT.md for the gold scalping list from the same files the app's data comes from (gsc_export.build): the
owner's list rows set by set and what became of each, every coded strategy's rules (E stated, I inferred, A assumed),
its code checks and its five-year backtest. Nothing is typed in: every number is read from those files, so re-running
this after a re-run of the backtest rewrites the report. Forward (paper) results live on the app's tab, not here.

    python -I gsc_report.py      -> REPORT.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gsc_export as EX  # noqa: E402

OUT = HERE / "REPORT.md"


def _p(x, d=2):
    return "-" if x is None else f"{x:+.{d}f}%"


def _n(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def _rs(x):
    return "-" if x is None else f"{'-' if x < 0 else ''}Rs {abs(round(x)):,}"


def _cell(s) -> str:
    return str(s or "").replace("|", "/").replace("\n", " ").strip()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    starts = json.loads((HERE / "catalogue" / "starts.json").read_text(encoding="utf-8")) \
        if (HERE / "catalogue" / "starts.json").exists() else {}
    meta, rows, not_coded, list_rows = EX.build(starts)
    bt = meta["backtest"] or {}
    by_sid = {r["id"]: r for r in rows}
    L = ["# Gold scalping list: report", "",
         f"Written by `gsc_report.py` on {meta['built']} from the package's own files; nothing is typed by hand.", "",
         f"The owner's list holds {meta['listSize']} videos. It is read in sets of about ten channels; "
         f"{sum(1 for s in meta['sets'] if s.get('source') != 'search')} set(s) so far."
         + "".join(f" Set {s['set']} is not from the list: {s['rows']} videos the study's own YouTube search found "
                   f"({s['label'] or 'YouTube search'}), read and coded under the same rules."
                   for s in meta["sets"] if s.get("source") == "search"), ""]
    L += ["## Sets", "", "| Set | From | List rows | Channels | Coded here | Already a book | Not coded | Paper from |",
          "|---|---|---|---|---|---|---|---|"]
    for s in meta["sets"]:
        src = s.get("label") or "YouTube search" if s.get("source") == "search" else "the owner's list"
        L.append(f"| {s['set']} | {src} | {s['rows']} | {s['channels']} | {s['coded']} | {s['onDesk']} | {s['notCoded']} | "
                 f"{s['paperStart'] or 'not set'} |")
    L += ["", "## Every list row", "",
          "| Set | Row | Channel | Video | Outcome |", "|---|---|---|---|---|"]
    for x in sorted(list_rows, key=lambda x: (x["set"], x["row"])):
        if x["status"] == "coded":
            out = f"coded as {x['sid']}"
        elif x["status"] == "on_desk":
            out = f"already the paper book {x.get('book')} ({x.get('collection', '')}): linked, not booked twice"
        else:
            out = f"not coded ({_cell(x.get('verdict'))}{' - ' + _cell(x.get('kind')) if x.get('kind') else ''}): {_cell(x.get('why'))}"
        L.append(f"| {x['set']} | {x['row']} | {_cell(x['channel'])} | [{x['video']}](https://www.youtube.com/watch?v={x['video']}) "
                 f"{_cell(x['title'])} | {out} |")
    L += ["", "## Backtest", "",
          f"Five years of spot XAU/USD 1-minute candles ({bt.get('from', '?')} to {bt.get('to', '?')}), the desk's costs "
          f"({_cell(json.dumps(bt.get('costs')))}), {bt.get('risk', '?')}% risk a trade on Rs {bt.get('capital', 0):,} "
          f"(margin {bt.get('margin', '?')}), the rules exactly as coded (v1), never re-tuned. Ranked by t when there are at "
          f"least {bt.get('min_trades', '?')} trades." + "".join(
              f" Set {n} is not backtested: {why}" for n, why in sorted(EX.NOT_BACKTESTED.items())
              if any(s["set"] == n for s in meta["sets"])), "",
          "| Id | Strategy | Trades | Net | Return | Win % | PF | Avg R | t | Worst fall | Rank |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["rank"] is None, r["rank"] or 0, r["id"])):
        b = r["bt"] or {}
        L.append(f"| {r['id']} | {_cell(r['name'])[:90]} | {b.get('trades', '-')} | {_rs(b.get('net'))} | {_p(b.get('ret'))} | "
                 f"{_n(b.get('wr'), 1)} | {_n(b.get('pf'))} | {_n(b.get('avgR'), 3)} | {_n(b.get('t'))} | {_p(b.get('dd'))} | "
                 f"{r['rank'] or '-'} |")
    L += ["", "## The coded strategies", ""]
    for sid in sorted(by_sid, key=lambda s: (by_sid[s]["row"], s)):
        r = by_sid[sid]
        ck = r["checks"]
        L += [f"### {sid}: {r['name']}", "",
              f"- Source: {r['channel']}, list row {r['row']} (set {r['set']}): " + ", ".join(
                  f"[{v}](https://www.youtube.com/watch?v={v})" for v in r["videos"]) + f" - {r['title']}",
              f"- Category {r['category']}; timeframes {', '.join(r['timeframes'])}; paper from {r['paperStart'] or 'not set'}",
              f"- Code checks: look-ahead {'pass' if ck['lookahead'] else 'FAIL'}, fills {'pass' if ck['fills'] else 'FAIL'} "
              f"({ck['signals']} signals, {ck['trades']} trades in the check window)",
              f"- {r['rankNote']}", "", "| Tag | Rule | Text | Video time |", "|---|---|---|---|"]
        for x in r["rules"]:
            L.append(f"| {x['tag']} | {_cell(x['label'])} | {_cell(x['text'])} | {_cell(x['t'])} |")
        if r["gaps"]:
            L += ["", "Not stated in the video (left out, never invented):", ""] + [f"- {_cell(g)}" for g in r["gaps"]]
        L.append("")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT}: {len(rows)} strategies, {len(list_rows)} list rows")


if __name__ == "__main__":
    main()
