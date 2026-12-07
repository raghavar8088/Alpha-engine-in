"""The Version 2 books inside the premium-paper container, on the desk's own data. Read-only: no database, no file written
(runner.note_signals keeps its notes in memory only).

  1. imports the desk from SVC (research.py follows PREMIUM_REPO_ROOT, so a SHADOW tree can be tested before anything
     live is touched);
  2. batch 1 (source youtube_v2, not in YC6B_IDS): every book run the way the desk's passes run it - stock books on the
     stocks pass's panel (280 stocks x 56 sessions) with the cycle's own contexts, index books on NIFTY / BANKNIFTY
     minutes, NSED books on the NSE daily markets - and its trade counts printed as `COUNTS1 {json}` (the deploy compares
     them before and after: batch 1 must not change);
  3. batch 2 (catalog.YC6B_IDS, when the patched catalog is loaded): the account count, the source, and every book run
     the same way; every error printed; `B2_BOX_TEST OK` only when nothing failed.

    docker exec -w <svc> -e PREMIUM_REPO_ROOT=<root> -e SVC=<svc> <container> python <dir>/sg_box_test.py [expected]

List G (sg_box_test.py): batch 1 = youtube_v2 outside YC6B_IDS and YC6G_IDS (COUNTS1), batch 2 = YC6B_IDS, list J's live
books (COUNTS2: must not change either), batch 3 = YC6G_IDS (list G + late list-J books): every book run, every error
printed, the books with no trade listed, `B3_BOX_TEST OK` only when nothing failed.
"""

import json
import os
import sys
import time
from datetime import date, timedelta

SVC = os.environ.get("SVC", "/app/premium-paper-service")
sys.path.insert(0, SVC)
os.chdir(SVC)

import research  # noqa: E402,F401  (the desk's research paths; with the patch, the list-J registry too)
import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import runner as R  # noqa: E402
import settings as ST  # noqa: E402
from research import YM  # noqa: E402


def run_books(ids: set, now) -> tuple[dict, dict, float]:
    counts: dict = {}
    errors: dict = {}
    t0 = time.time()
    stock = [(a, mk, v, None) for a, mk, v in C.books_in("stocks") if a.id in ids and mk != "VWAP"]
    if stock:
        panel = F.Panel(None, now)
        ctx = CY._yc_stock_context(stock, panel, now)
        for i in range(len(panel.names)):
            m = panel.market(i)
            if m is None:
                continue
            cache: dict = {}
            for a, mk, _v, _s in stock:
                try:
                    tr, _ = R.run_yc(a.id, mk, m, cache, {"ctx": ctx}, since_t=None)
                    counts[f"{a.id}|{mk}"] = counts.get(f"{a.id}|{mk}", 0) + len(tr)
                except Exception as exc:  # noqa: BLE001
                    errors.setdefault(f"{a.id}|{mk}", f"{m.name}: {exc!r}"[:200])
    index = [(a, mk, v) for a, mk, v in C.books_in("index") if a.id in ids and mk in ("NIFTY", "BANKNIFTY")]
    if index:
        since = now.date() - timedelta(days=60)
        mk_ = {n: F.index_market(n, since, None, now) for n in ("NIFTY", "BANKNIFTY")}
        yt_m = {n: YM._as_mkt(mk_[n][0], n, n, YM.COSTS[n]) for n in mk_}
        for a, mk, _v in index:
            try:
                comp = yt_m.get("BANKNIFTY") if "BANKNIFTY" in R.YCS.STRATEGIES[a.id].needs else None
                tr, _ = R.run_yc(a.id, mk, yt_m[mk], {}, other=comp, since_t=None)
                counts[f"{a.id}|{mk}"] = len(tr)
            except Exception as exc:  # noqa: BLE001
                errors[f"{a.id}|{mk}"] = repr(exc)[:200]
    daily = [(a, mk, v) for a, mk, v in C.books_in("daily") if a.id in ids and mk == "NSED"]
    if daily:
        markets = F.nse_daily_markets()
        R.YCR.attach_value(markets, F.NSE_FILE)
        for m in markets:
            cache = {}
            for a, mk, _v in daily:
                if R.YCS.STRATEGIES[a.id].kind == "basket":
                    continue
                try:
                    tr, _ = R.run_yc(a.id, mk, m, cache, since_t=None)
                    counts[f"{a.id}|{mk}"] = counts.get(f"{a.id}|{mk}", 0) + len(tr)
                except Exception as exc:  # noqa: BLE001
                    errors.setdefault(f"{a.id}|{mk}", f"{m.name}: {exc!r}"[:200])
    return counts, errors, time.time() - t0


def main() -> int:
    now = ST.now_ist()
    b2 = set(getattr(C, "YC6B_IDS", ()))
    b3 = set(getattr(C, "YC6G_IDS", ()))
    b1 = {a.id for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in b2 and a.id not in b3}
    bad = False
    for name, ids, tag in (("batch 1", b1, "COUNTS1"), ("batch 2", b2, "COUNTS2")):
        c, e, t = run_books(ids, now)
        print(f"{name}: {len(ids)} accounts, {len(c)} books run in {t:.0f}s, trades {sum(c.values())}, errors {len(e)}")
        print(tag + " " + json.dumps(c, sort_keys=True))
        for k, v in e.items():
            print("  ERROR", name, k, v)
        bad = bad or bool(e)
    if b3:
        expected = int(sys.argv[1]) if len(sys.argv) > 1 else None
        src_ = {a.source for a in C.ACCOUNTS if a.id in b3}
        print(f"batch 3: {len(b3)} accounts (expected {expected}), sources {sorted(src_)}, start {ST.YC6G_START_T}")
        if (expected is not None and len(b3) != expected) or src_ != {C.YC6} or b3 & b2:
            bad = True
        c3, e3, t3 = run_books(b3, now)
        print(f"batch 3: {len(c3)} books run in {t3:.0f}s, trades {sum(c3.values())}, errors {len(e3)}")
        for k, v in e3.items():
            print("  ERROR batch 3", k, v)
        keep_file = os.environ.get("KEEP3", "")
        if keep_file and os.path.exists(keep_file):          # a top-up: the books already deployed must not change
            keep = {x.strip() for x in open(keep_file, encoding="ascii") if x.strip()}
            print("COUNTS3 " + json.dumps({k: v for k, v in c3.items() if k.split("|")[0] in keep}, sort_keys=True))
            missing = sorted(keep - b3)
            if missing:
                print("  ERROR batch 3: deployed accounts missing:", " ".join(missing))
                bad = True
        none = sorted(k for k, v in c3.items() if v == 0)
        print(f"batch 3 books with no trade on the desk's data ({len(none)}): {' '.join(none)}")
        bad = bad or bool(e3)
        if not bad:
            print("B3_BOX_TEST OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
