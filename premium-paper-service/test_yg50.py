"""The YouTube 50 gold books (source youtube_gold_50) through the desk's own plumbing (run from a patched desk copy):
    python -I test_yg50.py                     research gold minutes (the look-ahead checks' data)
    PREMIUM_TEST_GOLD_DIR=<dir with DELTA_XAUTUSD/*.npz> python -I test_yg50.py     also the desk's own Delta candles
1. the catalog's YG50 accounts are the registry's strategies (ids, names, channels; gold on Delta XAUTUSD), every market
   has money rules and a segment, ids are unique across the desk, the source is a YouTube-channel source and the
   earlier gold sources keep their books;
2. every book runs through runner.run_yc (timed: the cycle replays them every two minutes), its documents have unique
   ids, the ledger sizes them; all are intraday books;
3. a book that starts mid-way starts flat;
4. the YG50 books get their own start (cycle and segments) and enter only on fresh bars like the other channel books;
5. the switches: an 'off' window drops new entries inside it, never a trade the desk already recorded; a book switched
   off with nothing open is not replayed at all; other sources are never touched."""

import os
import shutil
import sys
import tempfile
import time
from datetime import date, datetime, timezone
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_yg50_")
HERE = Path.cwd()
ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or HERE.parent)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(ROOT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend" / "research" / "youtube_channels11_2026_11"))
GOLD_DIR = os.getenv("PREMIUM_TEST_GOLD_DIR", "")
if GOLD_DIR:
    shutil.copytree(GOLD_DIR, Path(os.environ["PREMIUM_DATA_DIR"]) / "min1" / "DELTA_XAUTUSD")

import numpy as np  # noqa: E402

if sys.platform == "win32" and "resource" not in sys.modules:    # cycle.py reads its memory peak with Linux's resource
    import types
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0))

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import yc_markets as MK  # noqa: E402
import yt_markets as YM  # noqa: E402
import g50_strategies as G50  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


ys = {a.id: a for a in C.ACCOUNTS if a.source == C.YG50}
reg = {r.sid: r for r in G50._NEW}
check(f"{len(reg)} accounts, one per strategy", set(ys) == set(reg) and len(reg) >= 1, f"{len(ys)} accounts")
bad = [s for s, a in ys.items() if a.name != reg[s].name or a.channel != reg[s].chan]
check("names and channels agree with the registry", not bad, str(bad[:5]))
check("every book is gold on Delta XAUTUSD", all(a.books == (("XAUTUSD", "V0"),) for a in ys.values()))
check("every market has money rules and a segment", all(mk in C.MONEY and mk in SG.SEGMENT for a in ys.values() for mk, _ in a.books))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), f"{len(C.ACCOUNTS)} accounts")
check("YG50 is a YouTube-channel source", C.YG50 in C.YC_SOURCES and all(CY._is_yc(a) for a in ys.values()))
check("the earlier gold sources keep their books", len([a for a in C.ACCOUNTS if a.source == C.YC5]) >= 16
      and len([a for a in C.ACCOUNTS if a.source == C.YCG2]) >= 43)
check("Rs 10 lakh each", S.CAPITAL == 1_000_000)

markets = {"research gold (60 days)": MK.window("XAUUSD", 60)}
if GOLD_DIR:
    m = F.gold_market(date(2026, 9, 24))
    markets["Delta XAUTUSD (the desk's store)"] = YM._as_mkt(m, "XAUUSD", "XAUUSD", F.yt_cost("XAUUSD"))
rates = {"2026-10-01": 94.0}
for label, m in markets.items():
    print(f"-- {label}: {m.n_days} days, {len(m.t)} minutes")
    cache: dict = {}
    t_all = time.time()
    slow = []
    for sid, a in sorted(ys.items()):
        t0 = time.time()
        tr, _ = R.run_yc(sid, "XAUTUSD", m, cache, {}, None, risk_pct=C.MONEY["XAUTUSD"].risk_pct)
        dt = time.time() - t0
        docs = R.yc_docs(tr, m, sid, "XAUTUSD", R.is_overnight(sid, "XAUTUSD"), None)
        ids = [d["_id"] for d in docs]
        res = L.walk(docs, rates, "2026-12-31")
        sized = sum(1 for f in res["fields"].values() if f["qty"] > 0)
        check(f"{sid} runs and sizes", len(ids) == len(set(ids)) and np.isfinite(res["summary"]["equity"])
              and (sized > 0 or not docs), f"trades {len(docs)} sized {sized} [{dt:.2f}s]")
        if dt > 5:
            slow.append((sid, round(dt, 1)))
    print(f"   all {len(ys)} books in {time.time() - t_all:.1f}s; slower than 5 s: {slow}")
check("all are intraday books", not [s for s in ys if R.is_overnight(s, "XAUTUSD")])

m = markets["research gold (60 days)"]
t_mid = int(m.t[len(m.t) // 2])
for sid in sorted(ys)[:: max(1, len(ys) // 6)]:
    tr, _ = R.run_yc(sid, "XAUTUSD", m, {}, {}, None, since_t=t_mid)
    check(f"{sid} starts flat at its start minute", all(int(m.t[t.entry_k]) >= t_mid for t in tr), f"{len(tr)} trades")

start = datetime.fromtimestamp(S.YG50_START_T, timezone.utc)
for sid in sorted(ys)[:3]:
    a = C.BY_ID[sid]
    check(f"{sid} starts at YG50_START_T (cycle and segments)", CY._yc_start(a) == (S.YG50_START_T, S.YG50_START_DATE)
          and SG._start_of("XAUTUSD", a) == start)
check("a YC5 book keeps its own start", CY._yc_start(C.BY_ID["AF-03"]) == (S.YC5_START_T, S.YC5_START_DATE))
check("a Gold Version 2 book keeps its own start", CY._yc_start(C.BY_ID["TNU-01"]) == (S.YCG2_START_T, S.YCG2_START_DATE))
acct = C.BY_ID[sorted(ys)[0]]
now = datetime.now(timezone.utc)
blank = {"open": 0, "open_since": None}
live = {"state": "live", "reason": "Last bar now.", "short": ""}
st, why = SG._book_state(acct, "XAUTUSD", f"{acct.id}|XAUTUSD", blank, live, {"n_today": 0}, {}, {}, now)
check("a live market: running from the start, waiting before it", st == ("running" if now >= start else "waiting"), why)


class _Coll:
    def __init__(self, rows=None, one=None, unsealed=0):
        self.rows, self.one, self.unsealed = rows or [], one, unsealed

    def find(self, *_a, **_k):
        return [{"_id": i} for i in self.rows]

    def find_one(self, *_a, **_k):
        return self.one

    def count_documents(self, *_a, **_k):
        return self.unsealed


class _DB:
    def __init__(self, known, ctl=None, unsealed=0):
        self.premium_trades = _Coll(known, unsealed=unsealed)
        self.premium_meta = _Coll(one=ctl)


t_now = int(datetime.now(timezone.utc).timestamp())
old, fresh = t_now - 6 * 3600, t_now - 60
docs = [{"_id": "known", "entry_t": old}, {"_id": "late", "entry_t": old}, {"_id": "fresh", "entry_t": fresh}]
kept = [d["_id"] for d in CY._fresh_only(_DB(["known"]), acct, "XAUTUSD", docs)]
check("new entries only on fresh bars (a known trade stays)", kept == ["known", "fresh"], str(kept))
docs2 = [{"_id": "known", "entry_t": t_now - 100}, {"_id": "new_in", "entry_t": t_now - 50}, {"_id": "new_before", "entry_t": t_now - 500}]
none = [d["_id"] for d in CY._yg50_gate(_DB(["known"]), acct, "XAUTUSD", docs2)]
check("no switch document: every entry is taken", none == ["known", "new_in", "new_before"], str(none))
master = {"master": {"off": [[t_now - 200, None]]}}
got = [d["_id"] for d in CY._yg50_gate(_DB(["known"], master), acct, "XAUTUSD", docs2)]
check("master switch off: a new entry inside the window is dropped, the recorded trade and earlier entries stay",
      got == ["known", "new_before"], str(got))
own = {"books": {acct.id: {"off": [[t_now - 600, t_now - 300]]}}}
got = [d["_id"] for d in CY._yg50_gate(_DB([], own), acct, "XAUTUSD", docs2)]
check("a strategy's own window drops only entries inside it", got == ["known", "new_in"], str(got))
for other_id in ("AF-03", "TNU-01"):
    other = C.BY_ID[other_id]
    got = [d["_id"] for d in CY._yg50_gate(_DB([], master), other, "XAUTUSD", docs2)]
    check(f"the switches never touch {other.source} books ({other_id})", got == ["known", "new_in", "new_before"], str(got))
    check(f"{other_id} is never idled by the YG50 switches", not CY._yg50_idle(_DB([], master), other, "XAUTUSD"))
check("switched off, nothing open: not replayed", CY._yg50_idle(_DB([], master, unsealed=0), acct, "XAUTUSD"))
check("switched off, a trade still open: replayed (its exits run)", not CY._yg50_idle(_DB([], master, unsealed=1), acct, "XAUTUSD"))
check("switched on: replayed", not CY._yg50_idle(_DB([], None), acct, "XAUTUSD"))
closed_win = {"master": {"off": [[t_now - 600, t_now - 300]]}}
check("an off window that has ended: replayed", not CY._yg50_idle(_DB([], closed_win), acct, "XAUTUSD"))
print("ALL OK" if ok else "FAILURES")
sys.exit(0 if ok else 1)
