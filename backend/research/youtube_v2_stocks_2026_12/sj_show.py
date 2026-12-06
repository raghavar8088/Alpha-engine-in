"""Small views of list J's registry files.

    python -I sj_show.py cand <key> [key ...]     a resolved row's channel-search candidates
    python -I sj_show.py find <key> [key ...]     a row's video-search results (the channel's own first)
    python -I sj_show.py rows                     every row: position, key, channel id, title, how it was found
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(encoding="utf-8")


def _load(name: str) -> dict:
    f = HERE / "registry" / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def cand(keys):
    reg = _load("channels.json")
    for k in keys:
        r = reg.get(k) or {}
        print(f"== {r.get('pos')} {k} [{r.get('name')}] pick={r.get('pick')} {r.get('pick_title')!r}")
        for c in r.get("candidates") or []:
            print(f"   {c['id']} {c['title']!r} followers={c.get('followers')} score={c.get('score')} | {c.get('about', '')[:100]}")


def find(keys):
    reg, fd = _load("channels.json"), _load("find.json")
    for k in keys:
        r, f = reg.get(k) or {}, fd.get(k) or {}
        print(f"== {r.get('pos')} {k} [{r.get('name')}] channel={r.get('pick')} | {f.get('pointer')}")
        res = f.get("results") or []
        own = [x for x in res if x.get("channel_id") == r.get("pick")]
        rest = [x for x in res if x.get("channel_id") != r.get("pick")]
        for x in own + rest:
            mark = "*" if x in own else " "
            print(f" {mark} {x['id']} {x.get('minutes', 0):>3}m {str(x.get('views') or ''):>9} {str(x.get('channel'))[:24]:<24} {str(x.get('title'))[:110]}")


def rows():
    reg = _load("channels.json")
    for r in sorted(reg.values(), key=lambda x: x["pos"]):
        print(f"{r['pos']:>3} {r['key']:<24} {r.get('pick')} {str(r.get('pick_title') or ''):<34} {r.get('earlier') or ('sure' if r.get('sure') else 'CHECK')}")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"cand": cand, "find": find, "rows": lambda a: rows()}[cmd](args)
