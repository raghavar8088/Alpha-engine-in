"""Writes the picks of each category from the ranked search hits (g50_rank): the top `n` method titles per category,
at most two a channel across all categories, minus titles in a language the Lab cannot read, proprietary buy/sell
indicators and stock-only lessons. Columns: video, category, channel, minutes, title.
    python -I g50_pick.py scalping=90 intraday=70 price_action=30 breakout=30 smc=30 [--wave 2]
A later wave skips every video an earlier picks file already lists.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import g50_rank as RK  # noqa: E402

SKIP = re.compile(r"tamil|telugu|malayalam|kannada|bangla|bengali|urdu|indonesia|strategi\b|estrategia|arabic|sinhala|"
                  r"nepali|marathi|gujarati|punjabi|buy ?sell indicator|buy & sell|pinpoints|indicator ever created|"
                  r"best .{0,20}indicator on tradingview|swing trading stocks|option(s)? (buying|selling)|nifty|"
                  r"banknifty|bitcoin only|binary", re.I)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = [a for a in sys.argv[1:] if "=" in a]
    wave = sys.argv[sys.argv.index("--wave") + 1] if "--wave" in sys.argv else "1"
    want = {a.split("=")[0]: int(a.split("=")[1]) for a in args}
    have = set()
    for f in sorted((HERE / "catalogue").glob("picks*.tsv")):
        have |= {l.split("\t")[0] for l in f.read_text(encoding="utf-8").splitlines()[1:] if l.strip()}
    rows = RK.ranked(RK.load())
    seen: dict = {}
    out: dict = {c: [] for c in want}
    for score, h in rows:
        c = h["channel"]
        if h["id"] in have:
            seen[c] = seen.get(c, 0) + 1
            continue
        if SKIP.search(h["title"]) or seen.get(c, 0) >= 2 or h["cat"] not in want or len(out[h["cat"]]) >= want[h["cat"]]:
            continue
        seen[c] = seen.get(c, 0) + 1
        out[h["cat"]].append(h)
    for cat, hs in out.items():
        if not hs:
            continue
        p = HERE / "catalogue" / (f"picks_{cat}.tsv" if wave == "1" else f"picks_{cat}_w{wave}.tsv")
        lines = ["video\tcategory\tchannel\tminutes\ttitle"] + [
            f"{h['id']}\t{cat}\t{h['channel']}\t{h['minutes']}\t{h['title']}" for h in hs]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(cat, len(hs), "->", p.name)


if __name__ == "__main__":
    main()
