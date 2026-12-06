"""How long the list-J books take on a desk-sized pool, the way the paper desk's stocks pass runs them: every stock of the
local 5-minute store (about 268) over the last DAYS sessions, the pool contexts built once, one cache per stock shared by
every book (as cycle._stock_pass does), each book timed on its own. The desk's whole stocks pass has a 900-second limit
(it took 225-250 s on 4 Dec 2026 with about 50 pool books), so the new books' total must leave room.
Counts and seconds only: no result is measured.

    python -I sj_timing.py [days=56] [SID,SID,...]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import sj_strategies as SS  # noqa: E402
import sj_lib as SJL  # noqa: E402

import yc_markets as MK  # noqa: E402
import yc_run as R  # noqa: E402
from yc_strategies import STRATEGIES  # noqa: E402


def main() -> None:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 56
    only = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
    sids = [s for s in SS.NEW if (only is None or s in only) and set(STRATEGIES[s].markets) & {"NSE5", "NSE15"}]
    names = sorted(p.stem for p in Path("D:/intraday_ai_data/intraday/5m").glob("*.ibar")
                   if p.stem not in ("FINNIFTY", "INDIAVIX") and not p.stem.startswith("NIFTY"))
    t0 = time.time()
    pool = MK.nse_pool(names, days)
    print(f"pool {len(pool)} stocks x {days} sessions loaded in {time.time() - t0:.1f}s", flush=True)
    needs = R.needs_of(sids)
    t1 = time.time()
    nifty = MK.window("NIFTY", days) if "sj_nifty" in needs else None
    cx = SJL.contexts(needs, pool=pool, nifty=nifty)
    other = needs - {"sj_morning", "sj_nifty"}
    if other:
        cx.update(R.contexts(other, nifty=MK.window("NIFTY", days), pool=pool))
    print(f"contexts {sorted(cx)} in {time.time() - t1:.1f}s", flush=True)
    p = {"ctx": cx}
    caches = {m.name: {} for m in pool}
    total = 0.0
    rows = []
    for sid in sids:
        st = STRATEGIES[sid]
        mk = st.markets[0]
        t2 = time.time()
        n_tr = 0
        for m in pool:
            tr, _, _ = R.run(sid, mk, m, caches[m.name], p, None)
            n_tr += len(tr)
        dt = time.time() - t2
        total += dt
        rows.append((dt, sid, n_tr))
        print(f"{sid:8s} {dt:6.1f}s  trades {n_tr}", flush=True)
    rows.sort(reverse=True)
    print(f"\n{len(sids)} pool books: {total:.0f}s in all (+ contexts); slowest: " +
          ", ".join(f"{s} {d:.1f}s" for d, s, _ in rows[:8]))


if __name__ == "__main__":
    main()
