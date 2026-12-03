"""Ranks the batch-2 search hits for picking by title (nothing here opens a video): titles that name a method, a rule set
or a test score up, forecasts, signals, live sessions and news are left out; at most `per` videos a channel.
    python -I gv_rank_b2.py [search_b2.json,search_b2w2.json] [n=90] [per=2]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOOD = re.compile(r"strateg|rules?\b|setup|system|scalp|backtest|back test|entry|exit|stop ?loss|step by step|explained|"
                  r"how (i|to) trade|method|model|formula|indicator|ema|rsi|macd|vwap|bollinger|supertrend|breakout|range|"
                  r"pullback|retest|session|orb|fvg|fair value|order block|heikin|pivot|fibonacci|stochastic|ichimoku|"
                  r"donchian|keltner|sar|adx|cci", re.I)
BAD = re.compile(r"forecast|prediction|analysis (for|today)|today|signals?\b|live (trading|stream|session)|news|week ahead|"
                 r"tomorrow|price (update|alert)|outlook|interview|podcast|motivation|crash|rally|target \$?\d{4}|"
                 r"\b20\d\d price\b|will gold|why gold|gold rate|buy gold|invest", re.I)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = (sys.argv[1] if len(sys.argv) > 1 else "search_b2.json").split(",")
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 90
    per = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    hits: dict = {}
    for f in files:
        p = HERE / "catalogue" / f
        if not p.exists():
            continue
        for h in json.loads(p.read_text(encoding="utf-8"))["hits"]:
            e = hits.setdefault(h["id"], {**h, "queries": []})
            e["queries"] = sorted(set(e["queries"]) | set(h["queries"]))
    rows = []
    for h in hits.values():
        t = h["title"]
        if BAD.search(t) or not GOOD.search(t):
            continue
        score = len(GOOD.findall(t)) + 2 * len(h["queries"]) + min(3.0, (h["views"] or 0) / 100000)
        rows.append((score, h))
    rows.sort(key=lambda x: -x[0])
    seen: dict = {}
    k = 0
    for score, h in rows:
        c = h["channel"]
        if seen.get(c, 0) >= per:
            continue
        seen[c] = seen.get(c, 0) + 1
        k += 1
        print(f"{h['id']} {h['minutes']:>3}m {h['views'] or 0:>8} q{len(h['queries'])} | {c[:24]:24} | {h['title'][:95]}")
        if k >= n:
            break
    print(f"({len(hits)} hits, {len(rows)} method titles, {len(seen)} channels shown)")


if __name__ == "__main__":
    main()
