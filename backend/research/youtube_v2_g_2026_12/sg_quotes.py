"""Quotes of the list-G cards against the saved transcripts (Trading Video Lab evidence; Hindi captions in their
Latin-letter form, other Indian scripts as written). Every rule tagged E (stated in the video) or I (inferred from what
it says) must carry a quote that appears word for word in the transcript (case, punctuation and spacing ignored), the
match nearest the rule's first listed time within 150 seconds. A-rules (our assumptions) carry no quote.

    python -I sj_quotes.py [video ...]               check every card (or the cards named); exit 1 on a problem
    python -I sj_quotes.py find <video> "<words>"    print where the words start
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "youtube_shortlist_2026_11"))
sys.stdout.reconfigure(encoding="utf-8")
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed" / "evidence"
_W = re.compile(r"[a-z0-9ऀ-෿]+")   # Latin letters and the Indic scripts (Devanagari to Sinhala)


def _folder(video: str) -> Path | None:
    best = None
    for p in LAB.glob(video + "-*"):
        m = re.fullmatch(re.escape(video) + r"-(\d{10,})", p.name)
        if m and (p / "manifest.json").exists() and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p)
    return best[1] if best else None


@lru_cache(maxsize=None)
def words(video: str) -> tuple[list[str], list[int]]:
    """The transcript as (words, caption start second of each word): the Latin-letter form of Hindi captions and the
    original text, both, so a quote may be written in either."""
    f = _folder(video)
    if f is None:
        raise FileNotFoundError(f"no evidence for {video}")
    ws, ts = [], []
    for name in ("transcript.roman.txt", "transcript.txt"):
        src = f / name
        if not src.exists():
            continue
        for line in src.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\[(\d\d):(\d\d):(\d\d)\]\s*(.*)$", line)
            if not m:
                continue
            sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            for w in _W.findall(m.group(4).lower()):
                ws.append(w)
                ts.append(sec)
        ws.append("\u0000")                      # never matched across the two texts
        ts.append(-10**9)
    return ws, ts


def locate(video: str, quote: str) -> list[int]:
    q = _W.findall(quote.lower())
    ws, ts = words(video)
    n = len(q)
    return [ts[i] for i in range(len(ws) - n + 1) if ws[i:i + n] == q] if n else []


def hms(sec: int) -> str:
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


def sec_of(t: str) -> int:
    p = [int(x) for x in t.split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1]


def check(videos: list[str] | None = None) -> int:
    import ze_cardlib as CL
    CL.HERE = HERE
    bad = n = 0
    names = videos or sorted(p.stem for p in (HERE / "cards").glob("*.txt"))
    for vid in names:
        try:
            c = CL.parse(vid)
        except Exception as exc:  # noqa: BLE001
            bad += 1
            print(f"CARD    {vid}: cannot be parsed: {exc!r}")
            continue
        for s in c["strategies"]:
            for r in s["rules"]:
                if r["tag"] == "A":
                    continue
                n += 1
                if not r.get("quote"):
                    bad += 1
                    print(f"NOQUOTE {s['sid']} {vid}: {r['kind']} {r['text'][:80]!r}")
                    continue
                if not r["times"]:
                    bad += 1
                    print(f"NOTIME  {s['sid']} {vid}: {r['quote'][:80]!r}")
                    continue
                try:
                    at = locate(vid, r["quote"])
                except FileNotFoundError as exc:
                    bad += 1
                    print(f"NOEVID  {s['sid']} {vid}: {exc}")
                    break
                if not at:
                    bad += 1
                    print(f"MISSING {s['sid']} {vid}: {r['quote'][:90]!r}")
                elif min(abs(x - sec_of(r["times"][0])) for x in at) > 150:
                    bad += 1
                    print(f"FAR     {s['sid']} {vid}: listed {r['times'][0]}, spoken at {', '.join(hms(x) for x in at[:4])}: {r['quote'][:70]!r}")
    print(f"{n} quotes checked in {len(names)} cards, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "find":
        hits = locate(sys.argv[2], sys.argv[3])
        print(", ".join(hms(x) for x in hits) or "not found")
    else:
        sys.exit(check(sys.argv[1:] or None))
