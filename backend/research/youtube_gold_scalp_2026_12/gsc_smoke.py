"""Smoke test of the gold scalping list's strategies while they are coded: does each one fire, how often, how do its trades end?
Counts only - no P&L, no win rate - so nothing here can steer a rule toward a result (the backtest is gsc_backtest.py,
run once on the finished v1 rules).

    python -I gsc_smoke.py SID[,SID...] [days=250]
    (GSC_ONLY=gsc_m01 python -I gsc_smoke.py GS04-1   imports just that module while others are still being written)
"""

from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import gsc_strategies as ZG  # noqa: E402
import yc_markets as MK  # noqa: E402
import yc_run as YR  # noqa: E402


def main() -> None:
    sids = sys.argv[1].split(",") if len(sys.argv) > 1 else ZG.NEW
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 250
    m = MK.window("XAUUSD", days)
    print(f"XAUUSD last {days} gold days: {len(m.t):,} minutes, {m.n_days} days")
    cache: dict = {}
    for sid in sids:
        t0 = time.time()
        tr, rej, S = YR.run(sid, "XAUUSD", m, cache)
        dt = time.time() - t0
        n_days = len({t.day for t in tr})
        sides = Counter("long" if t.side > 0 else "short" for t in tr)
        why = Counter(t.reason for t in tr)
        held = sorted(t.rows_held for t in tr)
        med = held[len(held) // 2] if held else 0
        stops = sorted(abs(t.entry - t.stop) for t in tr)
        mstop = stops[len(stops) // 2] if stops else 0.0
        print(f"{sid}: {len(S)} signals -> {len(tr)} trades on {n_days} days ({len(tr) / max(1, m.n_days):.2f}/day), "
              f"{dict(sides)}, exits {dict(why)}, median hold {med} min, median stop ${mstop:.2f}, "
              f"refused {dict(rej) if isinstance(rej, dict) else rej}  [{dt:.1f}s]")


if __name__ == "__main__":
    main()
