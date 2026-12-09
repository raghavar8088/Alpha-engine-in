"""Writes REPORT.md for the YouTube 100 gold strategies from the same files the app's data comes from (g100_export.build):
the searches, the picks' captions screen, every reading, the coded records, the code checks and the five-year backtest.
Nothing is typed in: every number below is read from those files, so re-running this after a re-run of the backtest
rewrites the report. Forward (paper) results live on the app's tab, not here.

    python -I g100_report.py [<paper start ISO>]      -> REPORT.md
"""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import g100_export as EX  # noqa: E402

OUT = HERE / "REPORT.md"


def _p(x, d=2, sign=True):
    if x is None:
        return "-"
    return f"{x:+.{d}f}%" if sign else f"{x:.{d}f}%"


def _n(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def _rs(x):
    if x is None:
        return "-"
    return f"{'-' if x < 0 else ''}Rs {abs(round(x)):,}"


def _cell(s: str) -> str:
    return (s or "").replace("|", "/").replace("\n", " ").strip()


def _stat_line(rows) -> str:
    out = []
    for k, s in rows or []:
        if not s or not s.get("n"):
            out.append(f"{k}: none")
            continue
        out.append(f"{k}: {s['n']} trades, {_n(s.get('avgR'), 3)}R, PF {_n(s.get('pf'))}")
    return "; ".join(out)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    meta, rows, not_coded = EX.build(sys.argv[1] if len(sys.argv) > 1 else "")
    cats = meta["categoryNames"]
    bt = meta["backtest"]
    with_bt = [r for r in rows if r["bt"] and r["bt"]["trades"]]
    rets = [r["bt"]["ret"] for r in with_bt]
    winners = [r for r in with_bt if r["bt"]["ret"] > 0]
    ranked = sorted([r for r in rows if r["rank"]], key=lambda r: r["rank"])
    nq = sum(len(s["queries"]) for s in meta["searches"].values())
    nres = sum(s["results"] for s in meta["searches"].values())
    L: list[str] = []
    w = L.append

    w("# YouTube 100 gold strategies - research and backtest report")
    w("")
    w(f"Generated {meta['built']} by `g100_report.py` from the study's own files; nothing in it is typed by hand. "
      "Paper (forward) results are on the app: Premium Strategies -> Gold Trading -> YouTube 100 Strategies.")
    w("")
    w("## Summary")
    w("")
    w(f"- **Search:** {nq} YouTube searches returned {nres} results. {meta['picks']} videos that no earlier study had read "
      f"were picked, {meta['captions']} had captions, and {meta['read']} were read in full from those captions.")
    ru = meta.get("reused") or {}
    if ru:
        w(f"- **Reused from the YouTube 50:** its {ru.get('searches', 0)} searches' {ru.get('hits', 0)} never-picked hits were "
          f"ranked again, {ru.get('carried', 0)} of its unread picks were carried over, and {ru.get('readings', 0)} of its "
          "readings (methods it left out for being a duplicate of its own picks or for a timeframe choice) were coded here "
          "under this study's option rule; each such strategy says so.")
    w(f"- **Verdicts on the videos read:** " + ", ".join(f"{EX.VERDICTS.get(k, k)} {v}" for k, v in
                                                 sorted(meta["verdicts"].items(), key=lambda kv: -kv[1])) + ".")
    w(f"- **Coded:** {meta['coded']} strategies, version v1 ("
      + ", ".join(f"{cats[k]} {n}" for k, n in meta["categories"].items()) + "). "
      f"{meta['checked']} of {meta['coded']} passed the look-ahead and fill checks.")
    if bt.get("from"):
        w(f"- **Backtest:** {bt['from']} to {bt['to']} on spot gold (XAUUSD) 1-minute candles, with the paper desk's own "
          f"Delta Exchange charges ({bt.get('costs') or 'fee, spread and slippage'}), a Rs {int(bt.get('capital') or 0):,} "
          f"account risking {round(100 * (bt.get('risk') or 0), 2)}% of it a trade, and the original rules unchanged. "
          "Nothing was fitted, so there is no optimised version to compare.")
    if with_bt:
        w(f"- **Result:** {len(winners)} of {len(with_bt)} strategies made money after costs over the test. "
          f"Median return {_p(statistics.median(rets))}; best {_p(max(rets))}; worst {_p(min(rets))}. "
          f"{len(ranked)} had the {bt.get('min_trades') or EX.MIN_TRADES} trades a ranking needs.")
    w("- **Reading the results:** a backtest is not a forecast. A rank orders the strategies; it does not approve any "
      "(rank 1 can still lose money). The creators' own claims are listed separately and were not verified.")
    w("")

    w("## Ranking (t-statistic of the net result per trade, in R)")
    w("")
    w("At least " + str(bt.get("min_trades") or EX.MIN_TRADES) + " trades in the test window are needed. "
      "Top 5, Top 10 and Top 20 are the first 5, 10 and 20 rows. \"After upload\" counts only trades after the video "
      "was published, which no creator could have seen.")
    w("")
    w("| Rank | ID | Strategy | Category | Trades | Win % | Avg R | PF | Return | Max DD | t | After upload |")
    w("|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in ranked[:20]:
        b = r["bt"]
        pa = ((b.get("pub") or {}).get("after") or {})
        after = f"{pa.get('n', 0)} trades, {_n(pa.get('avgR'), 3)}R" if pa else "-"
        w(f"| {r['rank']} | {r['id']} | {_cell(r['name'])[:110]} | {cats.get(r['category'], r['category'])} | {b['trades']} | "
          f"{_n(b.get('wr'), 1)} | {_n(b.get('avgR'), 3)} | {_n(b.get('pf'))} | {_p(b.get('ret'))} | "
          f"{_p(b.get('dd'), 1, sign=False)} | {_n(b.get('t'))} | {after} |")
    if len(ranked) > 20:
        w("")
        w("Ranks 21 and below: " + ", ".join(f"{r['rank']} {r['id']}" for r in ranked[20:]) + ".")
    w("")

    w("## All strategies by category")
    w("")
    for k, label in cats.items():
        group = [r for r in rows if r["category"] == k]
        if not group:
            continue
        w(f"### {label} ({len(group)})")
        w("")
        w("| ID | Strategy | Channel | Video | Timeframes | Trades/day | Return | PF | Max DD | Rank |")
        w("|---|---|---|---|---|---:|---:|---:|---:|---:|")
        for r in group:
            b = r["bt"] or {}
            w(f"| {r['id']} | {_cell(r['name'])[:110]} | {_cell(r['channel'])} | [{r['video']}](https://youtu.be/{r['video']}) | "
              f"{', '.join(r['timeframes'])} | {_n(b.get('perDay'))} | {_p(b.get('ret'))} | {_n(b.get('pf'))} | "
              f"{_p(b.get('dd'), 1, sign=False)} | {r['rank'] or '-'} |")
        w("")

    w("## Each strategy")
    w("")
    for r in rows:
        b = r["bt"] or {}
        up = r["uploaded"]
        up = f"{up[:4]}-{up[4:6]}-{up[6:8]}" if len(up) == 8 else (up or "unknown")
        w(f"### {r['id']} ({r['version']}) - {r['name']}")
        w("")
        w(f"- **Source:** {r['channel']}, \"{_cell(r['title'])}\" (https://youtu.be/{r['video']}), uploaded {up}"
          + (f", {r['minutes']} min" if r["minutes"] else "") + (f", language {r['language']}" if r["language"] else "") + ".")
        if r.get("origin"):
            w(f"- **Reading:** {_cell(r['origin'])}")
        w(f"- **Category:** {cats.get(r['category'], r['category'])}. **Timeframes:** {', '.join(r['timeframes'])}. "
          f"**Daily limits:** {r['limits']}. Flat by 16:55 New York (the desk is intraday).")
        if r["params"]:
            w("- **Settings:** " + ", ".join(f"{k} {v}" for k, v in r["params"].items()) + ".")
        w(f"- **Summary:** {_cell(r['summary'])}")
        stated = [x for x in r["rules"] if x["tag"] != "A"]
        ours = [x for x in r["rules"] if x["tag"] == "A"]
        if stated:
            w("- **Rules from the video** (E stated, I inferred; times open the video there):")
            for x in stated:
                t = f" [{x['t']}](https://youtu.be/{r['video']}?t={_secs(x['t'])})" if x["t"] else ""
                q = f" - \"{_cell(x['quote'])}\"" if x["quote"] else ""
                w(f"  - {x['tag']} {_cell(x['label'])}: {_cell(x['text'])}{t}{q}")
        if ours:
            w("- **Our assumptions to code it** (A; fixed before any backtest):")
            for x in ours:
                w(f"  - {_cell(x['text'])}")
        if r["gaps"]:
            w("- **What the video leaves open:** " + "; ".join(_cell(g) for g in r["gaps"]))
        if r["claims"]:
            w(f"- **Creator's claims (not verified):** {_cell(r['claims'])}")
        if r["similarNote"]:
            w(f"- **Related books, and why this is not a duplicate:** {_cell(r['similarNote'])}")
        ck = r["checks"]
        w(f"- **Code checks:** look-ahead {'ok' if ck['lookahead'] else 'FAILED'}, fills {'ok' if ck['fills'] else 'FAILED'}.")
        if b.get("trades"):
            w(f"- **Backtest:** {b['trades']} trades ({_n(b.get('perDay'))} a day), win rate {_n(b.get('wr'), 1)}%, "
              f"average {_n(b.get('avgR'), 3)}R a trade after costs (costs {_n(b.get('costR'), 3)}R a trade), PF {_n(b.get('pf'))}, "
              f"net {_rs(b.get('net'))} ({_p(b.get('ret'))}; gross {_rs(b.get('gross'))}, charges {_rs(b.get('charges'))}), "
              f"worst fall {_p(b.get('dd'), 1, sign=False)}, Sharpe {_n(b.get('sharpe'))}, average hold "
              f"{'-' if b.get('holdMin') is None else round(b['holdMin'])} min. {r['rankNote']}")
            w(f"  - By year: {_stat_line(b.get('byYear'))}.")
            w(f"  - By session (entry): {_stat_line(b.get('bySession'))}.")
            w(f"  - By gold trend (60 days): {_stat_line(b.get('byTrend'))}.")
            w(f"  - By volatility: {_stat_line(b.get('byVol'))}.")
            pub = b.get("pub")
            if pub:
                w(f"  - Before the upload ({pub['date']}): {_stat_line([('trades', pub.get('before'))])}; "
                  f"after it (out of sample): {_stat_line([('trades', pub.get('after'))])}.")
        elif r["bt"]:
            w("- **Backtest:** no trade in the test window.")
        else:
            w("- **Backtest:** not run.")
        w("")

    w(f"## Videos read but not coded ({len(not_coded)})")
    w("")
    w("| Video | Channel | Verdict | Why |")
    w("|---|---|---|---|")
    for x in not_coded:
        w(f"| [{_cell(x['title'])[:80] or x['video']}](https://youtu.be/{x['video']}) | {_cell(x['channel'])} | {x['label']} | "
          f"{_cell(x['why'])[:300]} |")
    w("")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(L)} lines): {len(rows)} strategies, {len(ranked)} ranked, {len(not_coded)} not coded")


def _secs(t: str) -> int:
    p = [int(x) for x in t.split(":") if x.strip().isdigit()]
    if len(p) == 3:
        return p[0] * 3600 + p[1] * 60 + p[2]
    if len(p) == 2:
        return p[0] * 60 + p[1]
    return p[0] if p else 0


if __name__ == "__main__":
    main()
