"""Batch 3 picks (4 Dec 2026): the searched videos (registry/search_S*.json) no study has read yet, scored by their
titles alone - how much a title promises a stated method (strategy / setup / rules, an indicator or a clock time, entry /
stop / target words, option buying) against what the batches before found to hold no testable rule (live sessions,
tomorrow's levels, selling and spreads, P&L vlogs, courses) - and the best written to catalogue/picks_S6.tsv, at most a
few per channel. Nothing here judges a method: every pick is read from its captions afterwards.

    python -I iv_pick.py                 show the score table and what would be picked
    python -I iv_pick.py --write [n=420] [per_channel=6]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "catalogue" / "picks_S6.tsv"

STRONG = re.compile(r"strateg|setup|system|\brules?\b|scalp|backtest|\balgo|formula|method|technique|trick|स्ट्रेटेजी|रणनीति|सेटअप|"
                    r"உத்தி|వ్యూహం|ತಂತ್ರ|തന്ത്രം", re.I)
TOOLS = re.compile(r"\bema\b|\bsma\b|moving average|vwap|super ?trend|\brsi\b|macd|\badx\b|\bcpr\b|pivot|bollinger|stochastic|"
                   r"ichimoku|alligator|heikin|renko|fibonacci|camarilla|\borb\b|opening range|breakout|candle|price action|"
                   r"inside bar|engulf|open interest|\boi\b|\bpcr\b|trendline|support|resistance|\bgap\b|pullback|parabolic|"
                   r"donchian|\bcci\b|\batr\b|first candle|previous day|premium", re.I)
PRECISE = re.compile(r"\bentry\b|\bexit\b|stop ?loss|\bsl\b|\btarget|trail|risk reward|risk to reward|win ?rate|accuracy|"
                     r"backtested|rule based|rule-based|mechanical|exact|step by step", re.I)
OPTION = re.compile(r"option buy|options buy|option scalp|options scalp|option trading|options trading|\bcall\b|\bput\b|\bce\b|\bpe\b|"
                    r"ऑप्शन|hero|zero", re.I)
CLOCK = re.compile(r"\b(9|10|11|12|1|2|3)[:.]\d\d\b|\b\d{1,2} ?(min|minute|mins|minutes)\b|\b\d ?(am|pm)\b", re.I)
HARD = re.compile(r"option sell|options sell|selling|seller|strangle|iron condor|calendar|spread|hedg|credit|theta decay|covered call|"
                  r"short straddle|🔴|\blive\b|tomorrow|prediction|analysis for|market analysis|\bnews\b|budget|\bipo\b|swing|"
                  r"positional|long term|investment|mutual fund|crypto|bitcoin|forex|\bgold\b|commodity|crude|stocks? to buy|"
                  r"multibagger|psycholog|mindset|motivat|journey|full course|free course|complete course|\bvlog|funny|"
                  r"day \d+ of|challenge|interview|basics of|what is |for beginners in|kya hai|क्या है", re.I)
SOFT = re.compile(r"lakh|crore|₹|\brs\.? ?\d|p&l|\bpnl\b|profit of|income|salary|podcast|webinar|workshop|masterclass|course|"
                  r"secret|100%|guarantee|jackpot", re.I)
BANK = re.compile(r"bank ?nifty|बैंक निफ्टी|sensex|fin ?nifty|midcap", re.I)
NIFTY = re.compile(r"(?<!bank )(?<!bank)(?<!fin )(?<!fin)nifty|निफ्टी(?<!बैंक निफ्टी)", re.I)
STOCK = re.compile(r"\bstocks?\b|equity|share market|शेयर", re.I)


def score(v: dict) -> tuple[int, str]:
    t = v.get("title") or ""
    if HARD.search(t):
        return -99, "hard:" + HARD.search(t).group(0).lower()
    d = v.get("duration")
    if d is not None and (d < 240 or d > 5400):
        return -99, "length"
    s, why = 0, []
    if STRONG.search(t):
        s += 3; why.append("method")
    n_tools = len({m.lower() for m in TOOLS.findall(t)})
    if n_tools:
        s += min(2 * n_tools, 6); why.append(f"tools{n_tools}")
    if PRECISE.search(t):
        s += 3; why.append("precise")
    if OPTION.search(t):
        s += 2; why.append("option")
    if CLOCK.search(t):
        s += 2; why.append("clock")
    if NIFTY.search(t):
        s += 1; why.append("nifty")
    if BANK.search(t) and not NIFTY.search(t):
        s -= 4; why.append("other-index")
    if STOCK.search(t) and not (OPTION.search(t) or NIFTY.search(t)):
        s -= 3; why.append("stocks")
    n_soft = len(SOFT.findall(t))
    if n_soft:
        s -= min(2 * n_soft, 4); why.append(f"soft{n_soft}")
    if d is None:
        s -= 1
    elif d > 3600:
        s -= 2; why.append("long")
    s += min(len(v.get("queries") or []) - 1, 3)
    return s, "+".join(why)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower()) or "unknown"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    write = "--write" in argv
    nums = [int(a) for a in argv if a.isdigit()]
    n_max = nums[0] if nums else 420
    per_ch = nums[1] if len(nums) > 1 else 6
    covered = set(json.loads((HERE / "registry" / "covered.json").read_text(encoding="utf-8")).get("videos") or {})
    picked, last_pos = set(), 0
    for f in sorted((HERE / "catalogue").glob("picks_S*.tsv")):
        if f.name == OUT.name:
            continue
        for line in f.read_text(encoding="utf-8").splitlines()[1:]:
            c = line.split("\t")
            if len(c) >= 3 and re.fullmatch(r"[\w-]{11}", c[0]):
                picked.add(c[0])
                last_pos = max(last_pos, int(c[2]) if c[2].isdigit() else 0)
    pool: dict = {}
    for f in sorted((HERE / "registry").glob("search_S*.json")):
        for vid, v in (json.loads(f.read_text(encoding="utf-8")).get("videos") or {}).items():
            if vid in pool:
                pool[vid]["queries"] = sorted(set(pool[vid]["queries"]) | set(v.get("queries") or []))
            else:
                pool[vid] = dict(v, queries=list(v.get("queries") or []), found=f.stem[-2:])
    cand = [v for v in pool.values() if v["id"] not in covered and v["id"] not in picked and not v.get("covered")]
    scored = sorted(((score(v), v) for v in cand), key=lambda x: (-x[0][0], -(x[1].get("views") or 0)))
    dist = Counter(max(min(s, 12), -1) if s > -99 else -99 for (s, _w), _v in scored)
    print(f"searched {len(pool)}, read or picked before {len(pool) - len(cand)}, candidates {len(cand)}")
    print("score distribution:", sorted(dist.items(), reverse=True))
    print("hard reasons:", Counter(w for (s, w), _v in scored if s == -99).most_common(12))
    out, per = [], Counter()
    for (s, why), v in scored:
        if s < 6 or len(out) >= n_max:
            continue
        key = slug(v.get("channel"))
        if key != "unknown" and per[key] >= per_ch:
            continue
        per[key] += 1
        out.append((v, s, why, key))
    print(f"picks: {len(out)} from {len(per)} channels (score >= 6, at most {per_ch} a channel, {n_max} at most)")
    print("minutes:", Counter("4-12" if (v.get("duration") or 0) < 720 else "12-30" if v["duration"] < 1800 else "30-60" if v["duration"] < 3600 else "60-90"
                              for v, *_ in out).most_common())
    if not write:
        for v, s, why, key in out[:25] + out[-15:]:
            print(f"{s:>3} {why:32} {int((v.get('duration') or 0) // 60):>3}m {v['id']} | {(v.get('channel') or '?')[:20]:20} | {v['title'][:90]}")
        return
    lines = ["video\tkey\tpos\treason"]
    for n, (v, s, why, key) in enumerate(out, 1):
        title = re.sub(r"\s+", " ", v["title"]).strip()[:92]
        lines.append(f"{v['id']}\t{key}\t{last_pos + n}\tsearch: {title} ({v.get('channel') or '?'}; score {s}; {len(v['queries'])} queries)")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("written", OUT, len(out))


if __name__ == "__main__":
    main()
