"""Times the list-J NSE stock books inside the premium-paper container on its own panel (the stocks pass's 280 stocks x
56 sessions), before they join the stocks pass (900 s limit; 225-250 s today). Read-only: no database, no file written;
runner.note_signals keeps its notes in this process's memory only.

    docker cp <dir with sj_*.py and this file> <container>:/tmp/sjt
    docker exec -w /app/premium-paper-service <container> python /tmp/sjt/sj_box_timing.py /tmp/sjt [last N sessions]

since_t: none (every session of the panel, the bound for a book ~11 weeks old) or the start of the last N sessions."""

import os
import sys
import time
from datetime import date

sys.path.insert(0, "/app/premium-paper-service")
os.chdir("/app/premium-paper-service")
import research  # noqa: E402,F401  (the desk's research paths)

sys.path.insert(0, sys.argv[1])
import feeds as F  # noqa: E402
import runner as R  # noqa: E402
import settings as ST  # noqa: E402
import sj_lib as SJL  # noqa: E402
import sj_strategies as SJS  # noqa: E402


def main() -> None:
    now = ST.now_ist()
    t0 = time.time()
    panel = F.Panel(None, now)
    t_panel = time.time() - t0
    stock = [s for s in SJS.NEW if {"NSE5", "NSE15"} & set(R.YCS.STRATEGIES[s].markets)]
    books = [(s, mk) for s in stock for mk in R.YCS.STRATEGIES[s].markets if mk in ("NSE5", "NSE15")]
    needs = R.YCR.needs_of(stock)
    since = None
    if len(sys.argv) > 2:
        k = int(panel.day_keys[-int(sys.argv[2])])
        since = k * 86400 - 19800 + 9 * 3600 + 15 * 60
    t0 = time.time()
    pool = [x for x in (panel.market(i) for i in range(len(panel.names))) if x is not None] if "sj_morning" in needs else None
    nf = F.index_market("NIFTY", date(2026, 9, 1), None, now)[0] if "sj_nifty" in needs else None
    ctx = SJL.contexts(needs, pool=pool, nifty=nf)
    t_ctx = time.time() - t0
    del pool
    per = {b: 0.0 for b in books}
    ntr = {b: 0 for b in books}
    err: dict = {}
    t0 = time.time()
    for i in range(len(panel.names)):
        m = panel.market(i)
        if m is None:
            continue
        cache: dict = {}
        for b in books:
            t1 = time.time()
            try:
                tr, _ = R.run_yc(b[0], b[1], m, cache, {"ctx": ctx}, since_t=since)
                ntr[b] += len(tr)
            except Exception as exc:  # noqa: BLE001
                err.setdefault(b, repr(exc)[:200])
            per[b] += time.time() - t1
    t_books = time.time() - t0
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except Exception:  # noqa: BLE001
        peak = -1
    print(f"panel {len(panel.names)} stocks x {len(panel.days)} sessions ({panel.days[0]}..{panel.days[-1]}) loaded in "
          f"{t_panel:.1f}s; since {'all' if since is None else sys.argv[2] + ' sessions'}")
    print(f"contexts {sorted(needs)} {t_ctx:.1f}s; {len(books)} books {t_books:.1f}s; peak {peak} MB; errors {len(err)}")
    for b, s in sorted(per.items(), key=lambda kv: -kv[1])[:12]:
        print(f"  {b[0]} {b[1]} {s:.1f}s trades {ntr[b]}")
    for b, e in err.items():
        print("  ERROR", b, e)


if __name__ == "__main__":
    main()
