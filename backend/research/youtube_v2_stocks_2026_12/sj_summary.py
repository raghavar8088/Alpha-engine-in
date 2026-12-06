"""A summary of the list-J registry and the readers' logs: records by block, market, context and module; every coded id
with its channel, market and name; the not-coded counts by status; card and video counts.

    python -I sj_summary.py [--names]
"""

from __future__ import annotations

import collections
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import sj_strategies as S  # noqa: E402


def main() -> None:
    st = S.YS.STRATEGIES
    print("registered", len(S.NEW))
    blocks = collections.Counter("J1" if int(s[1:s.index("-")]) <= 25 else "J2" if int(s[1:s.index("-")]) <= 50 else
                                 "J3" if int(s[1:s.index("-")]) <= 75 else "J4" for s in S.NEW)
    print("by block", dict(sorted(blocks.items())))
    print("markets", dict(collections.Counter(tuple(st[s].markets) for s in S.NEW)))
    print("needs", dict(collections.Counter(n for s in S.NEW for n in st[s].needs)))
    print("modules", dict(collections.Counter(st[s].module for s in S.NEW)))
    print("clocks", dict(collections.Counter(str(st[s].clock) for s in S.NEW)))
    nc: dict = {}
    videos = 0
    for k in (1, 2, 3, 4):
        try:
            m = importlib.import_module(f"sj_spec_w{k}")
        except Exception as exc:  # noqa: BLE001
            print(f"sj_spec_w{k}: {exc!r}")
            continue
        videos += len(getattr(m, "VIDEOS", []))
        for sid, (status, *_rest) in getattr(m, "NOT_CODED", {}).items():
            nc.setdefault(status, []).append(sid)
    print("videos logged", videos, "| not coded:", {k: len(v) for k, v in nc.items()})
    print("cards", len(list((HERE / "cards").glob("*.txt"))))
    if "--names" in sys.argv:
        for s in S.NEW:
            r = st[s]
            print(f"{s:8s} {','.join(r.markets):10s} {r.chan[:22]:22s} {r.name[:110]}")


if __name__ == "__main__":
    main()
