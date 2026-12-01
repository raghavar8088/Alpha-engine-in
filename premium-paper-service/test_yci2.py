"""The Index option buying Version 2 books (source youtube_index_v2) through the desk's own plumbing (run from a patched
desk copy; ZE_OPTCHAIN_DIR = a copy of the recorded NIFTY option chain):
    ZE_OPTCHAIN_DIR=D:/intraday_ai_data/optchain_iv2 python -I test_yci2.py
1. the catalog's YCI2 accounts are the registry's strategies (ids, names, channels; every book on NIFTY_OPT), every market
   has money rules and a segment, ids are unique across the desk, the source is a YouTube-channel source, and the
   older option books (the channel shortlist's NIFTY_OPT books) are untouched;
2. every book runs through runner.run_yc on the recorded chain with the strategies' context, its documents have unique
   ids and the ledger sizes them;
3. a book that starts mid-way starts flat;
4. the YCI2 books get their own start (cycle and segments alike), run in cycle._run_iv2 (never in _run_options), and
   enter only on fresh minutes;
5. the Version 2 switches: an 'off' window drops new entries inside it, never a trade the desk already recorded, and
   never another source's book;
6. cycle._run_iv2 itself, over a stub database: documents written for every book, no errors."""

import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_yci2_")
os.environ.setdefault("PREMIUM_YCI2_START", "2026-11-02T03:45:00+00:00")   # inside the recorded chain, so part 6 has trades
HERE = Path.cwd()
ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or HERE.parent)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(ROOT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend" / "research" / "youtube_channels11_2026_11"))

import numpy as np  # noqa: E402

if sys.platform == "win32" and "resource" not in sys.modules:    # cycle.py reads its memory peak with Linux's resource
    import types
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0))

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import iv_opt as IV  # noqa: E402
import iv_strategies as IS  # noqa: E402
import ze_opt as O  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


ys = {a.id: a for a in C.ACCOUNTS if a.source == C.YCI2}
reg = {r.sid: r for r in IS._NEW}
check(f"{len(reg)} accounts, one per strategy", set(ys) == set(reg), f"{len(ys)} accounts")
bad = [s for s, a in ys.items() if a.name != reg[s].name or a.channel != reg[s].chan]
check("names and channels agree with the registry", not bad, str(bad[:5]))
check("every book trades the recorded NIFTY option chain", all(a.books == (("NIFTY_OPT", "V0"),) for a in ys.values()))
check("every market has money rules and a segment", all(mk in C.MONEY and mk in SG.SEGMENT for a in ys.values() for mk, _ in a.books))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), f"{len(C.ACCOUNTS)} accounts")
check("YCI2 is a YouTube-channel source", C.YCI2 in C.YC_SOURCES and all(CY._is_yc(a) for a in ys.values()))
older = [a.id for a in C.ACCOUNTS if a.source == C.YC3 and a.books == (("NIFTY_OPT", "V0"),)]
check("the shortlist's six NIFTY_OPT books are untouched", sorted(older) == ["AA-01", "DH-12", "IM-02", "QM-01", "QM-02", "RK-01"],
      str(sorted(older)))
check("Rs 10 lakh each", S.CAPITAL == 1_000_000)
check("the index group runs them", all(b[0].id in ys for b in C.books_in("index") if b[0].source == C.YCI2)
      and len([b for b in C.books_in("index") if b[0].source == C.YCI2]) == len(ys))

days = O.load_days()
check("a recorded chain to test on", len(days) >= 10, f"{len(days)} sessions in {O.CHAIN_DIR}")
ctx, picks = IV.CONTEXT(days)
pool = O.pool_of(days, picks)
for sid in sorted(ys):
    docs = []
    for m in pool:
        tr, _ = R.run_yc(sid, "NIFTY_OPT", m, {}, {"ctx": ctx})
        docs += R.yc_docs(tr, m, sid, "NIFTY_OPT", False, None)
    docs = R.take_slots(docs, C.MONEY["NIFTY_OPT"].max_open)
    ids = [d["_id"] for d in docs]
    res = L.walk(docs, {}, "2026-12-31")
    sized = sum(1 for f in res["fields"].values() if (f["qty"] or f.get("paper_qty") or 0) > 0)
    check(f"{sid} runs and sizes", len(ids) == len(set(ids)) and np.isfinite(res["summary"]["equity"]) and (sized > 0 or not docs),
          f"trades {len(docs)} sized {sized} equity {res['summary']['equity']:,.0f}")

mid_day = days[len(days) // 2]
t_mid = int(mid_day.t[len(mid_day.t) // 2])
for sid in sorted(ys):
    n = 0
    flat = True
    for m in pool:
        tr, _ = R.run_yc(sid, "NIFTY_OPT", m, {}, {"ctx": ctx}, since_t=t_mid)
        n += len(tr)
        flat = flat and all(int(m.t[t.entry_k]) >= t_mid for t in tr)
    check(f"{sid} starts flat at its start minute", flat, f"{n} trades after it")

start = datetime.fromtimestamp(S.YCI2_START_T, timezone.utc)
for sid in sorted(ys):
    a = C.BY_ID[sid]
    check(f"{sid} starts at YCI2_START_T (cycle and segments)", CY._yc_start(a) == (S.YCI2_START_T, S.YCI2_START_DATE)
          and SG._start_of("NIFTY_OPT", a) == start)
check("a shortlist NIFTY_OPT book keeps its own start", CY._yc_start(C.BY_ID["IM-02"]) == (S.YC3J_START_T, S.YC3J_START_DATE))
acct = C.BY_ID["DDN-01"]
now = datetime.now(timezone.utc)
blank = {"open": 0, "open_since": None}
live = {"state": "live", "reason": "Last bar now.", "short": ""}
st, why = SG._book_state(acct, "NIFTY_OPT", "DDN-01|NIFTY_OPT", blank, live, {"n_today": 0}, {}, {}, max(now, start))
check("a live chain without a setup is running", st == "running", why)
closed = {"state": "closed", "reason": "NSE is closed.", "short": "NSE closed (opens 09:15 IST, Monday to Friday)."}
st, why = SG._book_state(acct, "NIFTY_OPT", "DDN-01|NIFTY_OPT", blank, closed, {}, {}, {}, max(now, start))
check("a closed market arms the book for the open", st == "armed", why)


class _Coll:
    def __init__(self, rows=None, one=None):
        self.rows, self.one = rows or [], one
        self.written = []

    def find(self, *_a, **_k):
        return [{"_id": i} for i in self.rows]

    def find_one(self, *_a, **_k):
        return self.one


class _DB:
    def __init__(self, known, ctl=None):
        self.premium_trades = _Coll(known)
        self.premium_meta = _Coll(one=ctl)


t_now = int(datetime.now(timezone.utc).timestamp())
old, fresh = t_now - 6 * 3600, t_now - 60
docs = [{"_id": "known", "entry_t": old}, {"_id": "late", "entry_t": old}, {"_id": "fresh", "entry_t": fresh}]
kept = [d["_id"] for d in CY._iv2_fresh(_DB(["known"]), acct, "NIFTY_OPT", docs)]
check("new entries only on fresh minutes (a known trade stays)", kept == ["known", "fresh"], str(kept))
docs2 = [{"_id": "known", "entry_t": t_now - 100}, {"_id": "new_in", "entry_t": t_now - 50}, {"_id": "new_before", "entry_t": t_now - 500}]
none = [d["_id"] for d in CY._yci2_gate(_DB(["known"]), acct, "NIFTY_OPT", docs2)]
check("no switch document: every entry is taken", none == ["known", "new_in", "new_before"], str(none))
master = {"master": {"off": [[t_now - 200, None]]}}
got = [d["_id"] for d in CY._yci2_gate(_DB(["known"], master), acct, "NIFTY_OPT", docs2)]
check("master switch off: a new entry inside the window is dropped, the recorded trade and earlier entries stay",
      got == ["known", "new_before"], str(got))
own = {"books": {"DDN-01": {"off": [[t_now - 600, t_now - 300]]}}}
got = [d["_id"] for d in CY._yci2_gate(_DB([], own), acct, "NIFTY_OPT", docs2)]
check("a strategy's own window drops only entries inside it", got == ["known", "new_in"], str(got))
other = C.BY_ID["IM-02"]
got = [d["_id"] for d in CY._yci2_gate(_DB([], master), other, "NIFTY_OPT", docs2)]
check("the switches never touch other sources' books", got == ["known", "new_in", "new_before"], str(got))

# 6. the run function over a stub database (the ledger's persist is replaced by a recorder of what would be written)
written: dict = {}
real_persist = L.persist
L.persist = lambda db, acct_id, market, docs_, replay_from, final_, overnight: written.setdefault(acct_id, len(docs_)) or len(docs_)
real_fresh = CY._iv2_fresh
CY._iv2_fresh = lambda db, a, market, docs_: docs_            # replaying past sessions: nothing would be fresh
try:
    first = date.fromisoformat(days[len(days) // 3].date)
    books = [(a, "NIFTY_OPT", "V0", first) for a in ys.values()]
    errors: dict = {}
    touched: set = set()
    n, last_t = CY._run_iv2(_DB([]), books, None, days[-1].date, errors, touched)
    check("cycle._run_iv2 runs every book without errors", not errors and touched == set(ys), f"{n} documents, errors {errors}")
    check("cycle._run_iv2 writes the books' trades from their start", n > 0 and sum(written.values()) == n, str(written))
    check("cycle._run_iv2 reports the chain's last snapshot", last_t == int(days[-1].t[-1]))
finally:
    L.persist = real_persist
    CY._iv2_fresh = real_fresh
print("ALL OK" if ok else "FAILURES")
sys.exit(0 if ok else 1)
