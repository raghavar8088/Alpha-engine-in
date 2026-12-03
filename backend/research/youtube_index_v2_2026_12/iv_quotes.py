"""Quotes of the Index option buying Version 2 study against the saved transcripts (Trading Video Lab evidence; Hindi captions in
their Latin-letter form). A quote must appear word for word (case, punctuation and spacing ignored); the spec lists about where it is
spoken and the exact time is the caption where its first word is, the match nearest the listed time (within 150 s).

    python -I iv_quotes.py                      check every quote of iv_spec.py (exit 1 on a miss)
    python -I iv_quotes.py find <video> "<words>"   print where the words start
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed" / "evidence"
_W = re.compile(r"[a-z0-9ऀ-෿]+")   # Latin letters and the Indic scripts (Devanagari to Malayalam)


def _folder(video: str) -> Path | None:
    best = None
    for p in LAB.glob(video + "-*"):
        m = re.fullmatch(re.escape(video) + r"-(\d{10,})", p.name)
        if m and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p)
    return best[1] if best else None


@lru_cache(maxsize=None)
def words(video: str) -> tuple[list[str], list[int]]:
    """The transcript as (words, caption start second of each word)."""
    f = _folder(video)
    if f is None:
        raise FileNotFoundError(f"no evidence for {video}")
    man = json.loads((f / "manifest.json").read_text(encoding="utf-8"))
    src = f / ("transcript.roman.txt" if man.get("transcript", {}).get("hindi_script") and (f / "transcript.roman.txt").exists()
               else "transcript.txt")
    ws, ts = [], []
    for line in src.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\[(\d\d):(\d\d):(\d\d)\]\s*(.*)$", line)
        if not m:
            continue
        sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        for w in _W.findall(m.group(4).lower()):
            ws.append(w)
            ts.append(sec)
    return ws, ts


def locate(video: str, quote: str) -> list[int]:
    """Caption seconds at which the quote's word sequence starts (every match)."""
    q = _W.findall(quote.lower())
    ws, ts = words(video)
    n = len(q)
    return [ts[i] for i in range(len(ws) - n + 1) if ws[i:i + n] == q] if n else []


def hms(sec: int) -> str:
    return f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}"


def sec_of(t: str) -> int:
    h, m, s = (int(x) for x in t.split(":"))
    return h * 3600 + m * 60 + s


def exact(video: str, quote: str, approx: str, window: int = 150):
    """The caption second where the quote starts, nearest to the listed (approximate) time; None if the words are not
    in the transcript or every match is more than `window` seconds from it."""
    at = locate(video, quote)
    if not at:
        return None
    t = sec_of(approx)
    best = min(at, key=lambda x: abs(x - t))
    return best if abs(best - t) <= window else None


def check() -> int:
    import iv_spec as Z
    bad = n = 0
    for s in Z.STRATEGIES:
        for r in s["rules"]:
            if r["tag"] == "A" or not r.get("quote"):
                continue
            n += 1
            v, t = r["times"][0]
            at = locate(v, r["quote"])
            if not at:
                bad += 1
                print(f"MISSING {s['id']} {v}: {r['quote'][:90]!r}")
            elif exact(v, r["quote"], t) is None:
                bad += 1
                print(f"FAR     {s['id']} {v}: listed {t}, spoken at {', '.join(hms(x) for x in at[:4])}: {r['quote'][:70]!r}")
    print(f"{n} quotes checked, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "find":
        hits = locate(sys.argv[2], sys.argv[3])
        print(", ".join(hms(x) for x in hits) or "not found")
    else:
        sys.exit(check())
