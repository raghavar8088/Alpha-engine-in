"""The Version 2 books (source youtube_v2 = catalog.YC6) through the desk's own plumbing, run from a PATCHED desk copy
(deploy/v2_desk_patch.py) as the working directory:
    PREMIUM_REPO_ROOT=<repo> python -I test_yc6.py
1. the catalog's YC6 accounts are the registry's strategies (ids, names, channels, book markets: option sellers on
   NIFTY_OPTS), every market has money rules and a segment, ids are unique, the other sources are untouched;
2. every non-option book runs through runner.run_yc on research data, its documents have unique ids and the ledger sizes
   them; the option books run on the recorded chain through the NIFTY_OPTS -> NIFTY_OPT rules mapping and a sold option
   blocks a SPAN-like margin;
3. a book that starts mid-way starts flat; YC6 books get their own start in cycle and segments;
4. the Version 2 switches drop new entries inside an 'off' window, never a recorded trade, never another source's."""

import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_yc6_")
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
import v2_strategies as VS  # noqa: E402
import v2_opt as OP  # noqa: E402
import ze_opt as O  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


ys = {a.id: a for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in getattr(C, "YC6B_IDS", ()) and a.id not in getattr(C, "YC6G_IDS", ()) and a.id not in getattr(C, "YC6H_IDS", ())}   # batch 1 only
reg = {sid: VS.YS.STRATEGIES[sid] for sid in VS.NEW}
check(f"{len(reg)} accounts, one per strategy", set(ys) == set(reg), f"{len(ys)} accounts")
check("names and channels agree with the registry",
      all(ys[s].name == reg[s].name and ys[s].channel == reg[s].chan for s in ys))
want = {s: (("NIFTY_OPTS",) if s in VS.SELL_BOOK else ("NIFTY_OPT",)) if "NIFTY_OPT" in r.markets
        else tuple(C.YC2_BOOK_MARKET.get(m, m) for m in r.markets) for s, r in reg.items()}
check("book markets: sellers on NIFTY_OPTS, gold on XAUTUSD", all(tuple(mk for mk, _ in ys[s].books) == want[s] for s in ys))
check("every market has money rules and a segment", all(mk in C.MONEY and mk in SG.SEGMENT for a in ys.values() for mk, _ in a.books))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), f"{len(C.ACCOUNTS)} accounts")
check("YC6 is a YouTube-channel source", C.YC6 in C.YC_SOURCES and all(CY._is_yc(a) for a in ys.values()))
check("the gold sources are untouched", len([a for a in C.ACCOUNTS if a.source == C.YC5]) == 16      # Gold Version 2's batch 2
      and len([a for a in C.ACCOUNTS if a.source == C.YCG2 and a.id not in getattr(C, "YCG2B_IDS", ())]) == 18)  # has its own ids
check("the bought-option money is unchanged", C.MONEY["NIFTY_OPT"].margin == 1.0 and C.MONEY["NIFTY_OPTS"].margin == 20.0)

rates = {"2026-10-01": 94.0}
mk_data = {"NIFTY": MK.window("NIFTY", 30), "BANKNIFTY": MK.window("BANKNIFTY", 30), "XAUTUSD": MK.window("XAUUSD", 30)}
nsed = MK.nsed(limit=6)
have = set(p.stem for p in Path("D:/intraday_ai_data/intraday/5m").glob("*.ibar"))
pool = MK.nse_pool([m.name for m in nsed if m.name in have][:4], 30)
for sid, a in sorted(ys.items()):
    for mk, _ in a.books:
        if mk in ("NIFTY_OPT", "NIFTY_OPTS"):
            continue
        ms = [mk_data[mk]] if mk in mk_data else (pool if mk in ("NSE5", "NSE15") else nsed)
        n_docs = sized = 0
        good = True
        for m in ms:
            tr, _ = R.run_yc(sid, mk, m, {}, {}, None, risk_pct=C.MONEY[mk].risk_pct)
            docs = R.yc_docs(tr, m, sid, mk, R.is_overnight(sid, mk), None)
            ids = [d["_id"] for d in docs]
            res = L.walk(docs, rates, "2026-12-31")
            good = good and len(ids) == len(set(ids)) and np.isfinite(res["summary"]["equity"])
            n_docs += len(docs)
            sized += sum(1 for f in res["fields"].values() if f["qty"] > 0)
        check(f"{sid} {mk} runs and sizes", good and (sized > 0 or not n_docs), f"trades {n_docs} sized {sized}")

days = O.load_days()
ctx, picks = OP.CONTEXT(days)
opool = O.pool_of(days, picks)
for sid, a in sorted(ys.items()):
    mk = a.books[0][0]
    if mk not in ("NIFTY_OPT", "NIFTY_OPTS"):
        continue
    docs = []
    for m in opool:
        tr, _ = R.run_yc(sid, mk, m, {}, {"ctx": ctx}, None)
        docs += R.yc_docs(tr, m, sid, mk, False, None)
    docs = R.take_slots(docs, C.MONEY[mk].max_open)
    res = L.walk(docs, rates, "2026-12-31")
    ids = [d["_id"] for d in docs]
    sides = {d["side"] for d in docs}
    side_ok = sides <= ({-1} if mk == "NIFTY_OPTS" else {1})
    check(f"{sid} {mk} runs on the recorded chain and sizes", len(ids) == len(set(ids)) and side_ok and docs
          and all(d["sym"].startswith("NIFTY ") for d in docs), f"trades {len(docs)} sides {sides}")
d0 = {"_id": "x", "mkt": "NIFTY_OPTS", "entry": 150.0, "unit": 45.0, "side": -1}
q, marg, why = L._size(d0, 1_000_000.0, 0.0, 1.0)
check("a sold NIFTY option blocks about Rs 1.95 lakh a lot", q > 0 and abs(marg / (q / 65) - 195_000) < 1, f"qty {q} margin {marg}")

m = mk_data["NIFTY"]
t_mid = int(m.t[len(m.t) // 2])
for sid in ("EL2-01", "PC2-02", "MC2-02"):
    tr, _ = R.run_yc(sid, "NIFTY", m, {}, {}, None, since_t=t_mid)
    check(f"{sid} starts flat at its start minute", all(int(m.t[t.entry_k]) >= t_mid for t in tr), f"{len(tr)} trades")
start = datetime.fromtimestamp(S.YC6_START_T, timezone.utc)
for sid in ("EL2-01", "TW2-03", "OP2-01", "TW2-02"):
    a = C.BY_ID[sid]
    check(f"{sid} starts at YC6_START_T (cycle and segments)", CY._yc_start(a) == (S.YC6_START_T, S.YC6_START_DATE)
          and SG._start_of(a.books[0][0], a) == start)
check("a YCG2 book keeps its own start", CY._yc_start(C.BY_ID["TNU-01"]) == (S.YCG2_START_T, S.YCG2_START_DATE))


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


acct = C.BY_ID["PC2-01"]
t_now = int(datetime.now(timezone.utc).timestamp())
docs2 = [{"_id": "known", "entry_t": t_now - 100}, {"_id": "new_in", "entry_t": t_now - 50}, {"_id": "new_before", "entry_t": t_now - 500}]
none = [d["_id"] for d in CY._v2_gate(_DB(["known"]), acct, "NIFTY", docs2)]
check("no switch document: every entry is taken", none == ["known", "new_in", "new_before"], str(none))
master = {"master": {"off": [[t_now - 200, None]]}}
got = [d["_id"] for d in CY._v2_gate(_DB(["known"], master), acct, "NIFTY", docs2)]
check("master off: a new entry inside the window is dropped, recorded and earlier ones stay", got == ["known", "new_before"], str(got))
own = {"books": {"PC2-01": {"off": [[t_now - 600, t_now - 300]]}}}
got = [d["_id"] for d in CY._v2_gate(_DB([], own), acct, "NIFTY", docs2)]
check("a strategy's own window drops only entries inside it", got == ["known", "new_in"], str(got))
got = [d["_id"] for d in CY._v2_gate(_DB([], master), C.BY_ID["TNU-01"], "XAUTUSD", docs2)]
check("the switches never touch other sources' books", got == ["known", "new_in", "new_before"], str(got))
print("ALL OK" if ok else "FAILURES")
sys.exit(0 if ok else 1)
