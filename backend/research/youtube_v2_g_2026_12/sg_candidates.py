"""Candidate videos of each list-J channel, to pick from by hand: the YouTube search for the owner's pointer (the
channel's own results first) and the channel's uploads whose titles look like a stock-intraday method, each marked when
an earlier study already covered it (registry/covered.json; those are never read again).

    python -I sg_candidates.py G2 [max_titles=30]      -> logs/candidates_J1.txt (and printed)
    python -I sj_candidates.py key[,key]               one or more channels
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed"
sys.stdout.reconfigure(encoding="utf-8")
NOT_READ = {"video_lab_evidence", "world_market_info"}     # captions saved or cited for other topics: not a reading
STOCK = re.compile(r"stock|share|equity|cash|intraday|intra ?day|day ?trad|scalp|screen|scan|chartink|select|pick|watch ?list|"
                   r"gap|volume|vwap|orb|opening range|open ?(=|high|low)|ohl|cpr|pivot|camarilla|breakout|break ?out|breakdown|"
                   r"momentum|relative strength|sector|top gainer|gainers|losers|9[:.]?(15|20|25|30)|first (5|15|30)|candle|"
                   r"setup|strateg|system|rule|option|straddle|strangle|condor|butterfly|spread|hedg|theta|delta|gamma|premium|expiry|weekly|nifty|bank ?nifty|index|futures|f ?& ?o|ema|sma|moving average|rsi|macd|supertrend|bollinger|fibonacci|"
                   r"support|resistance|price action|inside (bar|candle)|nr ?7|52 ?week|short sell|"
                   r"शेयर|स्टॉक|इंट्राडे|ఇంట్రాడే|ஸ்டாக்|இன்ட்ரா|ഇൻട്രാ|ഓഹരി|শেয়ার|इंट्राडे", re.I)
NOISE = re.compile(r"live (trading|market|stream)|market (update|analysis|prediction)|tomorrow|news|ipo|mutual fund|"
                   r"budget|result|earnings|q[1-4]|podcast ep|vlog|giveaway|shorts?\b|#shorts|portfolio review|"
                   r"nifty prediction|bank ?nifty prediction|sip\b|long term|investment|invest\b", re.I)


def _load(name: str) -> dict:
    f = HERE / "registry" / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def covered() -> dict:
    cv = _load("covered.json").get("videos", {})
    return {v: [s for s in e["studies"] if s not in NOT_READ] for v, e in cv.items() if set(e["studies"]) - NOT_READ}


def show(keys: list[str], max_titles: int = 30) -> str:
    reg, fd, cov = _load("channels.json"), _load("find.json"), covered()
    out = []
    for k in keys:
        r = reg.get(k) or {}
        f = fd.get(k) or {}
        cid = r.get("pick")
        mark = lambda v: (" [COVERED: " + ",".join(cov[v]) + "]") if v in cov else ""  # noqa: E731
        out.append(f"\n## {r.get('pos')} {k} | {r.get('name')} | channel {cid} {r.get('pick_title')!r}"
                   f"{'' if r.get('sure', True) else '  (UNSURE: ' + str(r.get('unsure') or 'check') + ')'}")
        out.append(f"   pointer: {r.get('pointer')}")
        res = f.get("results") or []
        own = [x for x in res if x.get("channel_id") == cid]
        other = [x for x in res if x.get("channel_id") != cid]
        out.append(f"   search {f.get('query')!r}: {len(own)} of {len(res)} results from the channel")
        for x in own[:12]:
            out.append(f"    * {x['id']} {x.get('minutes', 0):>3}m {str(x.get('views') or ''):>8} {str(x.get('title'))[:110]}{mark(x['id'])}")
        if not r.get("sure", True) or len(own) < 3:
            for x in other[:10]:
                out.append(f"    o {x['id']} {x.get('minutes', 0):>3}m {str(x.get('views') or ''):>8} [{str(x.get('channel'))[:22]} {x.get('channel_id')}] {str(x.get('title'))[:90]}{mark(x['id'])}")
        cf = LAB / "data" / "channels" / f"{cid}.json" if cid else None
        if not cf or not cf.exists():
            out.append("   catalogue: none")
            continue
        c = json.loads(cf.read_text(encoding="utf-8"))
        ents = c.get("entries") or []
        hits = [e for e in ents if STOCK.search(e.get("title") or "") and not NOISE.search(e.get("title") or "")
                and 3 * 60 <= (e.get("duration") or 0) <= 100 * 60]
        hits.sort(key=lambda e: -(e.get("views") or 0))
        n_cov = sum(1 for e in hits if e["id"] in cov)
        out.append(f"   catalogue: {len(ents)} uploads, {len(hits)} method-like titles (3-100 min), {n_cov} covered")
        for e in hits[:max_titles]:
            out.append(f"    - {e['id']} {str(e.get('published') or '')[:10]:<10} {round((e.get('duration') or 0) / 60):>3}m "
                       f"{str(e.get('views') or ''):>8} {str(e.get('title'))[:105]}{mark(e['id'])}")
    return "\n".join(out)


if __name__ == "__main__":
    arg = sys.argv[1]
    mx = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    reg = _load("channels.json")
    if re.fullmatch(r"G[2-4]", arg):
        keys = [k for k, r in sorted(reg.items(), key=lambda kv: kv[1]["pos"]) if r.get("section") == arg]
        text = show(keys, mx)
        (HERE / "logs").mkdir(exist_ok=True)
        (HERE / "logs" / f"candidates_{arg}.txt").write_text(text, encoding="utf-8")
        print(text)
    else:
        print(show(arg.split(","), mx))
