"""Smoke run of the Version 2 option books over the recorded NIFTY chain: signals and trades per strategy (counts and
reasons only; nothing here is a result). ZE_OPTCHAIN_DIR picks the chain copy.
    python -I iv_smoke.py [SID,SID]
"""
from __future__ import annotations

import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("ZE_OPTCHAIN_DIR", "D:/intraday_ai_data/optchain_iv2")

import iv_strategies as IS  # noqa: E402
import iv_opt as OP  # noqa: E402
import yc_run as R  # noqa: E402
import ze_opt as O  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else set(IS.NEW)
    t0 = time.time()
    days = O.load_days()
    print(f"{len(days)} chain days {days[0].date} .. {days[-1].date} in {time.time() - t0:.1f} s ({O.CHAIN_DIR})", flush=True)
    t0 = time.time()
    ctx, picks = OP.CONTEXT(days)
    pool = O.pool_of(days, picks)
    print(f"context + pool in {time.time() - t0:.1f} s: {len(pool)} contract-days; legs/picks per sid:",
          {s: sum(len(v) for v in ctx[s].values()) for s in OP.SIDS}, flush=True)
    for sid in IS.NEW:
        if sid not in only:
            continue
        t0 = time.time()
        n_sig, trades, rej = 0, [], Counter()
        for m in pool:
            tr, rj, S = R.run(sid, "NIFTY_OPT", m, {}, {"ctx": ctx}, None)
            n_sig += len(S)
            trades += tr
            rej.update(rj)
        reasons = Counter(t.reason for t in trades)
        wins = sum(1 for t in trades if t.r_net > 0)
        print(f"{sid}: {n_sig} signals, {len(trades)} trades ({wins} net winners), exits {dict(reasons)}, "
              f"rejects {dict(rej.most_common(4))} [{time.time() - t0:.1f} s]", flush=True)


if __name__ == "__main__":
    main()
