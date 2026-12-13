"""The Indian option-buying knowledge base: what creators teach about buying NIFTY / index options (kb.json, one entry per
point, each with the speaker's own words and the moment they are spoken) plus what our own books measured (rendered from
the Index Option Buying Version 2 study's results). Every set of the 20-set plan (13 Dec 2026) adds its points here.

    python -X utf8 -I kb_build.py                 check every quote against the saved captions and write KB.md
    python -X utf8 -I kb_build.py add <file.json>  merge a set's new points (a list of entries) into kb.json, then build

An entry: {"id": "KB-0001", "set": "S01", "topic": ..., "kind": rule|fact|number|warning|claim, "claim": one sentence,
"detail": context and numbers, "use": how a strategy builder can use it, "channel", "video", "time": "HH:MM:SS",
"quote": the caption words}. Quotes are checked word for word (case, punctuation and spacing ignored) near their time.
The points are what the speakers SAY, not tested facts: the "measured" sections are the only results.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "youtube_index_v2_2026_12"
sys.path.insert(0, str(STUDY))
import iv_quotes as Q  # noqa: E402

KB = HERE / "kb.json"
MD = HERE / "KB.md"
TOPICS = ["basics", "buying vs selling", "strike selection", "expiry and contract choice", "time of day", "premium and theta",
          "greeks", "volatility", "option chain and OI", "entry timing", "stop loss", "targets and exits", "trailing",
          "position sizing and capital", "risk management", "costs and brokers", "mistakes to avoid",
          "discipline and psychology", "indicators and settings", "candles and price action", "trend and market regime",
          "recovery after losses", "tools"]
KINDS = ["rule", "fact", "number", "warning", "claim"]


def load() -> dict:
    if KB.exists():
        return json.loads(KB.read_text(encoding="utf-8"))
    return {"built": None, "entries": []}


def _hms(t: str) -> str:
    """"MM:SS" or "H:MM:SS" -> "HH:MM:SS" (the links and the quote check need it); anything else unchanged."""
    try:
        p = [int(x) for x in t.strip().split(":")]
    except ValueError:
        return t.strip()
    if not 2 <= len(p) <= 3:
        return t.strip()
    p = [0] * (3 - len(p)) + p
    return Q.hms(p[0] * 3600 + p[1] * 60 + p[2])


def check(e: dict) -> str | None:
    """None if the entry is well formed and its quote is spoken near its time, else the problem."""
    for k in ("topic", "kind", "claim", "video", "time", "quote", "channel"):
        if not str(e.get(k) or "").strip():
            return f"missing {k}"
    if e["topic"] not in TOPICS:
        return f"unknown topic {e['topic']!r}"
    if e["kind"] not in KINDS:
        return f"unknown kind {e['kind']!r}"
    if len(e["quote"].split()) < 4:
        return "quote under 4 words"
    if not Q.locate(e["video"], e["quote"]):
        return "quote not in the captions"
    if Q.exact(e["video"], e["quote"], e["time"]) is None:
        return f"quote not near {e['time']}"
    return None


def add(path: Path) -> None:
    kb = load()
    new = json.loads(path.read_text(encoding="utf-8"))
    have = {(e["video"], e["quote"]) for e in kb["entries"]}
    n = len(kb["entries"])
    added, bad = 0, []
    for e in new:
        if (e.get("video"), e.get("quote")) in have:
            continue
        e["time"] = _hms(str(e.get("time") or ""))
        why = check(e)
        if why:
            bad.append((e.get("video"), e.get("time"), why, (e.get("claim") or "")[:70]))
            continue
        n += 1
        e = {"id": f"KB-{n:04d}", **{k: e.get(k, "") for k in ("set", "topic", "kind", "claim", "detail", "use", "channel",
                                                                "video", "time", "quote")}}
        kb["entries"].append(e)
        have.add((e["video"], e["quote"]))
        added += 1
    KB.write_text(json.dumps(kb, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"added {added}, refused {len(bad)}")
    for b in bad:
        print("  refused", *b)


def measured() -> list[str]:
    """What our own NIFTY option books measured: the study's backtest per book, by timeframe and origin."""
    out = []
    try:
        import iv_spec as S
        bt = json.loads((STUDY / "results" / "backtest.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f"(measured results unavailable: {e!r})"]
    recs = {s["id"]: s for s in S.STRATEGIES}
    meta = bt.get("_meta", {})
    rows = [(k, v) for k, v in bt.items() if k != "_meta" and isinstance(v, dict) and "return_pct" in v]
    if not rows:
        return ["(no backtest rows)"]
    chain = meta.get("chain", {})
    out.append(f"Backtest of every coded book on the recorded NIFTY chain ({chain.get('first')} to {chain.get('last')}, "
               f"{chain.get('sessions')} sessions; {meta.get('sizing', '')}). A short sample: no row is evidence of an edge.")
    out.append("")
    pos = sum(1 for _k, v in rows if v["return_pct"] > 0)
    out.append(f"- {len(rows)} books, {pos} positive; median return "
               f"{median(v['return_pct'] for _k, v in rows):+.1f}%.")
    tf = defaultdict(list)
    for k, v in rows:
        r = recs.get(k) or {}
        for t in (r.get("timeframes") or ["?"])[:1]:
            tf[t].append(v["return_pct"])
    if any(t != "?" for t in tf):
        out.append("- By timeframe: " + "; ".join(f"{t}: {len(x)} book{'s' if len(x) != 1 else ''}, median {median(x):+.1f}%"
                                                  for t, x in sorted(tf.items(), key=lambda z: -len(z[1]))))
    og = defaultdict(list)                                   # creator's rules vs completed by us vs moved to NIFTY options
    for k, v in rows:
        og[(recs.get(k) or {}).get("origin", "creator")].append(v["return_pct"])
    out.append("- By origin: " + "; ".join(f"{o}: {len(x)} book{'s' if len(x) != 1 else ''}, median {median(x):+.1f}%, "
                                         f"{sum(1 for r in x if r > 0)} positive" for o, x in sorted(og.items())))
    best = sorted(rows, key=lambda z: -z[1]["return_pct"])
    out.append("- Best: " + ", ".join(f"{k} {v['return_pct']:+.1f}% ({v['trades']} trades)" for k, v in best[:5]))
    out.append("- Worst: " + ", ".join(f"{k} {v['return_pct']:+.1f}% ({v['trades']} trades)" for k, v in best[-5:]))
    return out


def build() -> None:
    kb = load()
    problems = [(e["id"], check(e)) for e in kb["entries"]]
    problems = [p for p in problems if p[1]]
    by = defaultdict(list)
    for e in kb["entries"]:
        by[e["topic"]].append(e)
    lines = ["# Indian option buying: the knowledge base", "",
             "What creators teach about buying NIFTY (index) options, one point per line with the speaker's own words and the "
             "moment they are spoken (checked against the saved captions), then what our own books measured. The points are "
             "claims and rules of thumb as taught, NOT tested facts. Built by `kb_build.py` from `kb.json`; every set of the "
             "20-set plan adds to it.", "",
             f"{len(kb['entries'])} points from {len({e['video'] for e in kb['entries']})} videos "
             f"({', '.join(f'{c} {n}' for c, n in Counter(e['channel'] for e in kb['entries']).most_common())}); "
             f"by set: {', '.join(f'{s} {n}' for s, n in sorted(Counter(e['set'] for e in kb['entries']).items()))}.", ""]
    for t in TOPICS:
        es = by.get(t)
        if not es:
            continue
        lines += [f"## {t[0].upper() + t[1:]}", ""]
        for e in es:
            d = f" {e['detail']}" if e.get("detail") else ""
            u = f" *Use:* {e['use']}" if e.get("use") else ""
            lines.append(f"- **{e['claim']}**{d}{u} ({e['kind']}; {e['channel']}, "
                         f"[{e['video']} at {e['time']}](https://www.youtube.com/watch?v={e['video']}&t="
                         f"{sum(int(x) * m for x, m in zip(e['time'].split(':'), (3600, 60, 1)))}s): \"{e['quote']}\") `{e['id']}`")
        lines.append("")
    lines += ["## Measured by our own books", ""] + measured() + [""]
    MD.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    kb["built"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    KB.write_text(json.dumps(kb, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{MD}: {len(kb['entries'])} points, {len(problems)} problems")
    for p in problems:
        print("  ", *p)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 2 and sys.argv[1] == "add":
        add(Path(sys.argv[2]))
    build()
