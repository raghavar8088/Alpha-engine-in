"""One scan's price side in its own process:  python -m app.services.bull_run.job <in.json> <out.json>

The engine starts this, waits for it and reads <out.json>. Running it apart keeps its peak memory (ten years of daily
prices for every NSE stock, and the indicator arrays) out of the long-lived backend process: it is all returned to
the system when this process exits.
"""

from __future__ import annotations

import json
import sys
import time


def main(inp: str, outp: str) -> int:
    t0 = time.time()
    from app.services.bull_run import compute, store
    cfg = json.load(open(inp, encoding="utf-8"))
    renames = store.load_renames()
    M = store.load_matrix(renames)
    if not M["dates"]:
        raise SystemExit("the price store is empty")
    actions = store.load_actions(M["dates"][0])
    res = compute.compute_tech(M, actions, cfg.get("sector_of") or {}, cfg.get("index_closes") or {},
                               cfg.get("parent_ath") or {})
    res["header"]["job_seconds"] = round(time.time() - t0, 1)
    tmp = outp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(res, fh, separators=(",", ":"), default=lambda o: o.isoformat() if hasattr(o, "isoformat") else
                  (o.item() if hasattr(o, "item") else str(o)))
    import os
    os.replace(tmp, outp)
    print(f"ok {len(res['stocks'])} stocks in {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
