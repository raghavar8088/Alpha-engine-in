"""Ranks the search hits of one category for picking by title (nothing here opens a video): titles that name a method,
a rule set or a test score up; forecasts, signals, live sessions, news and funded-account diaries are left out; at most
`per` videos a channel across all categories. A video found by several categories is listed under the one whose queries
found it most often (ties: the rarer category).
    python -I g100_rank.py <category|all> [n=60] [per=2]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATS = ("smc", "breakout", "price_action", "intraday", "scalping")       # rarer first: ties go to the rarer category
GOOD = re.compile(r"strateg|rules?\b|setup|system|scalp|backtest|back test|tested|entry|exit|stop ?loss|step by step|"
                  r"explained|how (i|to) trade|method|model|formula|indicator|ema|rsi|macd|vwap|bollinger|supertrend|"
                  r"breakout|range|pullback|retest|session|orb|fvg|fair value|order block|heikin|pivot|fibonacci|"
                  r"stochastic|ichimoku|donchian|keltner|sar|adx|cci|engulf|pin ?bar|inside bar|trend ?line|"
                  r"supply|demand|liquidity|sweep|killzone|silver bullet|crt|judas|breaker|turtle soup|power of 3|"
                  r"moving average|crossover|divergence|candle|momentum|1 ?min|5 ?min|15 ?min|m1\b|m5\b|m15\b", re.I)
BAD = re.compile(r"forecast|prediction|analysis (for|today)|today|signals?\b|live (trading|stream|session|trade)|news|"
                 r"week ahead|tomorrow|price (update|alert)|outlook|interview|podcast|motivation|crash|rally|"
                 r"target \$?\d{4}|\b20\d\d price\b|will gold|why gold|gold rate|buy gold|invest|payout|challenge|"
                 r"funded|\$\d+k? (to|into)|turned \$|made \$|profit in|recap|vlog|day in the life|psychology|"
                 r"mindset|robot|\bea\b|expert advisor|\bbot\b|copy trad|telegram|giveaway|weekly|daily analysis|"
                 r"nfp|cpi|fomc|#shorts", re.I)
LATIN = re.compile(r"[A-Za-z]")


def readable(title: str) -> bool:
    """English or Hindi titles only (the Lab reads English captions and Hindi ones in Latin letters)."""
    letters = [ch for ch in title if ch.isalpha()]
    if not letters:
        return False
    latin = sum(1 for ch in letters if ch.isascii())
    deva = sum(1 for ch in letters if "ऀ" <= ch <= "ॿ")
    return (latin + deva) / len(letters) >= 0.9


def load() -> dict:
    """Every search file of this study (catalogue/search_<cat>-<wave>.json, the YouTube 50's own searches included as
    search_<cat>-g50*.json), each folded into its category; videos any study already picked or read
    (registry/covered.json) are dropped here, whenever their search ran."""
    covered = json.loads((HERE / "registry" / "covered.json").read_text(encoding="utf-8"))["videos"]
    hits: dict = {}
    for p in sorted((HERE / "catalogue").glob("search_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        cat = str(d.get("category", "")).split("-")[0]
        if cat not in CATS:
            continue
        for h in d["hits"]:
            if h["id"] in covered:
                continue
            e = hits.setdefault(h["id"], {**h, "queries": [], "cats": {}})
            e["queries"] = sorted(set(e["queries"]) | set(h["queries"]))
            e["cats"][cat] = e["cats"].get(cat, 0) + len(h["queries"])
    for e in hits.values():
        e["cat"] = max(CATS, key=lambda c: (e["cats"].get(c, 0), -CATS.index(c)))
    return hits


def ranked(hits: dict) -> list:
    rows = []
    for h in hits.values():
        t = h["title"]
        if BAD.search(t) or not GOOD.search(t) or not readable(t):
            continue
        gold = 1.5 if re.search(r"gold|xau", t, re.I) else 0.0
        score = len(set(m.lower() for m in GOOD.findall(t))) + 2 * len(h["queries"]) + min(3.0, (h["views"] or 0) / 100000) + gold
        rows.append((score, h))
    rows.sort(key=lambda x: -x[0])
    return rows


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cat = sys.argv[1] if len(sys.argv) > 1 else "all"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    per = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    hits = load()
    rows = ranked(hits)
    seen: dict = {}
    shown: dict = {}
    for score, h in rows:
        c = h["channel"]
        if seen.get(c, 0) >= per:
            continue
        if cat != "all" and h["cat"] != cat:
            continue
        if shown.get(h["cat"], 0) >= n:
            continue
        seen[c] = seen.get(c, 0) + 1
        shown[h["cat"]] = shown.get(h["cat"], 0) + 1
        print(f"{h['id']}\t{h['cat']}\t{h['minutes']}m\t{h['views'] or 0}\tq{len(h['queries'])}\t{c[:26]}\t{h['title'][:100]}")
    print(f"# {len(hits)} hits, {len(rows)} method titles; shown {shown}", file=sys.stderr)


if __name__ == "__main__":
    main()
