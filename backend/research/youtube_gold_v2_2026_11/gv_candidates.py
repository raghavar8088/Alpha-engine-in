"""Compact video candidates per channel for picking (titles only; nothing here reads a video): for each listed channel,
the uploads not covered by an earlier study, uploaded videos (not live streams) of 3 to 60 minutes whose titles name
gold and a method, most viewed first; then the most viewed method titles that do not name gold (a general method can be
read for gold, but its claims never carry over to Delta gold). Streams are counted, not listed.
    python -I gv_candidates.py [S1|S2|S3|S4|key,key] [n=12] > logs/candidates.txt
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed"
GOLD = re.compile(r"\bgold\b|xau|xaut|paxg|\bgc\b|\bmgc\b|bullion|सोना|गोल्ड", re.I)
METHOD = re.compile(r"strateg|setup|system|entry|entries|scalp|day ?trad|intraday|breakout|reversal|pattern|rules?\b|how (i|to) "
                    r"trade|model|method|technique|indicator|vwap|profile|order ?flow|session|london|new york|asian|liquidity|"
                    r"sweep|supply|demand|fair value|fvg|order block|price action|trend|\bema\b|moving average|rsi|macd|"
                    r"bollinger|fibonacci|support|resistance|candle|back ?test|orb\b|opening range", re.I)
NOISE = re.compile(r"weekly (trading )?ideas|forecast|prediction|outlook|news|update|week ahead|what to trade next|"
                   r"analysis today|live analysis|signals today|interview|podcast|q ?& ?a", re.I)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    arg = sys.argv[1] if len(sys.argv) > 1 else "S1"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    reg = json.loads((HERE / "registry" / "channels.json").read_text(encoding="utf-8"))
    cov = json.loads((HERE / "registry" / "covered.json").read_text(encoding="utf-8"))["videos"]
    rows = sorted(reg.values(), key=lambda r: r["pos"])
    if arg.startswith("S"):
        rows = [r for r in rows if r.get("section") == arg]
    else:
        keys = set(arg.split(","))
        rows = [r for r in rows if r["key"] in keys]
    for r in rows:
        f = LAB / "data" / "channels" / f"{r.get('pick')}.json"
        if not r.get("pick") or not f.exists():
            print(f"\n## {r['pos']} {r['key']}: {'no channel found' if not r.get('pick') else 'no catalogue'}")
            continue
        c = json.loads(f.read_text(encoding="utf-8"))
        es = c.get("entries", [])
        streams = sum(1 for e in es if e.get("kind") == "stream")
        vids = [e for e in es if e.get("kind") != "stream" and 3 * 60 <= (e.get("duration") or 0) <= 60 * 60]
        fresh = [e for e in vids if e["id"] not in cov]
        gold = [e for e in fresh if GOLD.search(e.get("title") or "") and METHOD.search(e.get("title") or "")]
        gold_clean = [e for e in gold if not NOISE.search(e.get("title") or "")]
        other = [e for e in fresh if not GOLD.search(e.get("title") or "") and METHOD.search(e.get("title") or "")
                 and not NOISE.search(e.get("title") or "")]
        ncov = sum(1 for e in es if e["id"] in cov)
        print(f"\n## {r['pos']} {r['key']} ({(c.get('channel') or {}).get('title')}): {len(es)} uploads ({streams} streams), "
              f"{ncov} covered; {len(gold)} gold method titles ({len(gold_clean)} not commentary), {len(other)} other method titles")
        for e in sorted(gold_clean, key=lambda e: -(e.get("views") or 0))[:n]:
            print(f"  G {e['id']} {str(e.get('published') or '')[:7]} {round((e.get('duration') or 0) / 60):>3}m {e.get('views') or 0:>8} {(e.get('title') or '')[:100]}")
        for e in sorted(other, key=lambda e: -(e.get("views") or 0))[:max(3, n // 3)]:
            print(f"  o {e['id']} {str(e.get('published') or '')[:7]} {round((e.get('duration') or 0) / 60):>3}m {e.get('views') or 0:>8} {(e.get('title') or '')[:100]}")


if __name__ == "__main__":
    main()
