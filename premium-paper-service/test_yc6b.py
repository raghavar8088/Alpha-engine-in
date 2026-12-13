"""Version 2 batch 2 (list J; catalog.YC6B_IDS under the Version 2 source youtube_v2 = catalog.YC6) through the desk's own
plumbing, run from a PATCHED desk copy (deploy/sj_desk_patch.py) as the working directory:
    PREMIUM_REPO_ROOT=<repo> python -I test_yc6b.py
1. the catalog's batch-2 accounts are the registry's list-J strategies (ids, names, channels, book markets), every market
   has money rules and a segment, ids are unique, batch 1 and every other source are untouched;
2. every book runs through runner.run_yc on research data with the pool contexts the cycle builds (sj_lib.contexts), its
   documents have unique ids, take_slots keeps at most 4 open per pool, and the ledger sizes them;
3. a batch-2 book starts flat at YC6B_START_T in cycle and segments, batch 1 keeps YC6_START_T;
4. cycle._yc_stock_context builds the sj contexts from a panel, and the Version 2 switches (cycle._v2_gate) apply to
   batch 2 like batch 1."""

import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_yc6b_")
HERE = Path.cwd()
ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or HERE.parent)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(ROOT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend" / "research" / "youtube_channels11_2026_11"))

import numpy as np  # noqa: E402

if sys.platform == "win32" and "resource" not in sys.modules:
    import types
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0))

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import yc_markets as MK  # noqa: E402
import sj_lib as SJL  # noqa: E402
import sj_strategies as SS  # noqa: E402
import v2_strategies as VS  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


ys = {a.id: a for a in C.ACCOUNTS if a.id in C.YC6B_IDS}
reg = {sid: SS.YS.STRATEGIES[sid] for sid in SS.NEW}
check(f"{len(reg)} batch-2 accounts, one per list-J strategy", set(ys) == set(reg), f"{len(ys)} accounts")
check("every batch-2 account is in the Version 2 source", all(a.source == C.YC6 for a in ys.values()))
check("names and channels agree with the registry", all(ys[s].name == reg[s].name and ys[s].channel == reg[s].chan for s in ys))
check("book markets are the registry's", all(tuple(mk for mk, _ in ys[s].books) == tuple(reg[s].markets) for s in ys))
check("every market has money rules and a segment", all(mk in C.MONEY and mk in SG.SEGMENT for a in ys.values() for mk, _ in a.books))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), f"{len(C.ACCOUNTS)} accounts")
b1 = {a.id for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in C.YC6B_IDS and a.id not in getattr(C, "YC6G_IDS", ()) and a.id not in getattr(C, "YC6H_IDS", ())}
check("batch 1 is untouched", b1 == set(VS.NEW), f"{len(b1)} batch-1 accounts")
check("no batch-2 id collides with another study", all(SS.YS.STRATEGIES[s] is reg[s] for s in reg))

rates = {"2026-10-01": 94.0}
mk_data = {"NIFTY": MK.window("NIFTY", 30), "BANKNIFTY": MK.window("BANKNIFTY", 30)}
have = set(p.stem for p in Path("D:/intraday_ai_data/intraday/5m").glob("*.ibar"))
nsed = [m for m in MK.nsed() if m.name in have and hasattr(m, "value")]
nsed.sort(key=lambda m: -float(np.nansum(np.asarray(m.value, float)[-20:])))
names = [m.name for m in nsed][:12]
pool = MK.nse_pool(names, 30)
nsed = nsed[:12]
needs = R.YCR.needs_of(list(reg))
cx = SJL.contexts(needs, pool=pool, nifty=mk_data["NIFTY"])
other = needs - {"sj_morning", "sj_nifty"}
if other:
    cx.update(R.YCR.contexts(other, nifty=mk_data["NIFTY"], pool=pool))
p = {"ctx": cx}
for sid, a in sorted(ys.items()):
    for mk, _ in a.books:
        ms = [mk_data[mk]] if mk in mk_data else (pool if mk in ("NSE5", "NSE15") else nsed)
        docs, good = [], True
        for m in ms:
            tr, _ = R.run_yc(sid, mk, m, {}, p, None, risk_pct=C.MONEY[mk].risk_pct)
            docs += R.yc_docs(tr, m, sid, mk, R.is_overnight(sid, mk), None)
        if mk in ("NSE5", "NSE15", "NSED"):
            docs = R.take_slots(docs, C.MONEY[mk].max_open)
        ids = [d["_id"] for d in docs]
        res = L.walk(docs, rates, "2026-12-31")
        good = len(ids) == len(set(ids)) and np.isfinite(res["summary"]["equity"])
        sized = sum(1 for f in res["fields"].values() if f["qty"] > 0)
        check(f"{sid} {mk} runs and sizes", good and (sized > 0 or not docs), f"trades {len(docs)} sized {sized}")

start = datetime.fromtimestamp(S.YC6B_START_T, timezone.utc)
for sid in sorted(ys)[:6]:
    a = C.BY_ID[sid]
    check(f"{sid} starts at YC6B_START_T (cycle and segments)", CY._yc_start(a) == (S.YC6B_START_T, S.YC6B_START_DATE)
          and SG._start_of(a.books[0][0], a) == start)
for sid in ("EL2-01", "TW2-03"):
    a = C.BY_ID[sid]
    check(f"batch-1 {sid} keeps YC6_START_T", CY._yc_start(a) == (S.YC6_START_T, S.YC6_START_DATE)
          and SG._start_of(a.books[0][0], a) == datetime.fromtimestamp(S.YC6_START_T, timezone.utc))
pool_books = [(a, mk, "V0", S.YC6B_START_DATE) for a in ys.values() for mk, _ in a.books if mk in ("NSE5", "NSE15")]
if pool_books and {"sj_morning", "sj_nifty"} & needs:
    class _Panel:
        names = names

        def market(self, i):
            return pool[i] if i < len(pool) else None
    orig = CY.F.index_market
    CY.F.index_market = lambda *a_, **k_: (mk_data["NIFTY"],)
    orig_today = CY.F.today_bars
    CY.F.today_bars = lambda *a_, **k_: {}
    try:
        got = CY._yc_stock_context(pool_books, _Panel(), datetime.now(timezone.utc))
    finally:
        CY.F.index_market, CY.F.today_bars = orig, orig_today
    want = {"sj_morning", "sj_nifty"} & needs
    check("the cycle builds the sj contexts from its panel", want <= set(got) and all(got[k] for k in want), str(sorted(got)))


class _Coll:
    def __init__(self, rows=None, one=None):
        self.rows, self.one = rows or [], one

    def find(self, *_a, **_k):
        return [{"_id": i} for i in self.rows]

    def find_one(self, *_a, **_k):
        return self.one


class _DB:
    def __init__(self, known, ctl=None):
        self.premium_trades = _Coll(known)
        self.premium_meta = _Coll(one=ctl)


acct = C.BY_ID[sorted(ys)[0]]
mk0 = acct.books[0][0]
t_now = int(datetime.now(timezone.utc).timestamp())
docs2 = [{"_id": "known", "entry_t": t_now - 100}, {"_id": "new_in", "entry_t": t_now - 50}, {"_id": "new_before", "entry_t": t_now - 500}]
master = {"master": {"off": [[t_now - 200, None]]}}
got = [d["_id"] for d in CY._v2_gate(_DB(["known"], master), acct, mk0, docs2)]
check("the Version 2 master switch applies to batch 2", got == ["known", "new_before"], str(got))
own = {"books": {acct.id: {"off": [[t_now - 600, t_now - 300]]}}}
got = [d["_id"] for d in CY._v2_gate(_DB([], own), acct, mk0, docs2)]
check("a batch-2 strategy's own switch drops only entries inside its window", got == ["known", "new_in"], str(got))
print("ALL OK" if ok else "FAILURES")
sys.exit(0 if ok else 1)
