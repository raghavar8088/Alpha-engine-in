"""ND-186 and its versions (catalog.ND186, nd186_versions.py) through the desk's own plumbing, replaying recorded sessions the way
the desk meets them, a few minutes at a time, into a throwaway in-memory database:
    ND186_TEST_CHAIN=<folder of recorded *.jsonl.gz> IDX1M_DIR=<index minutes> PREMIUM_REPO_ROOT=<repo> python test_nd186.py
Needs mongomock. Paper only: nothing here touches the real ledger."""
import gzip
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timezone
from pathlib import Path

SRC = os.getenv("ND186_TEST_CHAIN")
if not SRC:
    sys.exit("skipped: ND186_TEST_CHAIN is not set")
TMP = Path(tempfile.mkdtemp(prefix="premium_nd186_"))
CH = TMP / "chain"
CH.mkdir()
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), ZE_OPTCHAIN_DIR=str(CH), PREMIUM_ND186_START="2026-12-22T05:00:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import ledger as L  # noqa: E402
import nd186_versions as ND  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


acc = [a for a in C.ACCOUNTS if a.source == C.ND186]
check("28 accounts, one per version", {a.id for a in acc} == set(ND.BY_ID) and len(acc) >= 28)
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at ND186_START_T", all(SG._start_of("NIFTY_OPT", a).timestamp() == S.ND186_START_T for a in acc))
check("nothing before the start is history of the store's own", not (S.DATA / "nd186").exists())

DAYS = ("2026-12-22", "2026-12-23")
lines = {d: gzip.open(Path(SRC) / f"{d}.jsonl.gz", "rt", encoding="utf-8").readlines() for d in DAYS}
for d in ("2026-12-18", "2026-12-21"):
    shutil.copy(Path(SRC) / f"{d}.jsonl.gz", CH)
real_index = ND._index_day
books, db = [(a, "NIFTY_OPT") for a in acc], mongomock.MongoClient().db
since = datetime(2026, 8, 10).date()
seen: dict = {}
moved = first_seen_old = sold_early = 0
hits: list = []


def cycle(day, hhmm, blind=False, final=None):
    """One desk cycle at that moment: the chain file and the index minutes hold only what had arrived."""
    now = datetime.fromisoformat(f"{day}T{hhmm}:20+05:30")
    n = sum(1 for x in lines[day] if int(x[x.index('"t":') + 4:].lstrip().split(",")[0].split(".")[0]) <= now.timestamp())
    (CH / f"{day}.jsonl").write_text("".join(lines[day][:n]), encoding="utf-8")
    upto = now.hour * 60 + now.minute - 555

    def idx(m, d):
        x = real_index(m, d)
        if x is None or d > day or (blind and d == day):
            return None
        if d == day:
            x = x.copy()
            x[upto:] = float("nan")
        return x
    ND._index_day = idx
    CY.time = types.SimpleNamespace(time=lambda: now.timestamp())
    mk = {k: F.index_market(k, since, None, now)[0] for k in ("NIFTY", "BANKNIFTY")}
    errors, touched = {}, set()
    out = CY._run_nd186(db, books, mk, final or "2026-12-21", now, errors, touched)
    bson.encode({"s": R.LAST_SIGNALS})                   # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    return out, errors, now


import random  # noqa: E402

random.seed(4)
for d in DAYS:
    marks = [m + random.randint(-3, 3) for m in range(9 * 60 + 25, 15 * 60 + 25, 12)] + [15 * 60 + 50]        # gaps of 6 to 18 minutes
    for k, m in enumerate(marks):
        out, errors, now = cycle(d, f"{m // 60:02d}:{m % 60:02d}")
        check_err = {k2: v for k2, v in errors.items()}
        if check_err:
            print("errors", d, m, check_err)
            ok = False
        docs = {x["_id"]: x for x in db.premium_trades.find({})}
        for i, x in docs.items():
            old = seen.get(i)
            if old is None and x["entry_t"] < now.timestamp() - 1200:
                first_seen_old += 1
            if old and not old["open"] and (old["exit"], old["exit_t"], old["reason"]) != (x["exit"], x["exit_t"], x["reason"]):
                moved += 1
            if old and old["entry"] != x["entry"]:
                moved += 1
        moved += len(set(seen) - set(docs))
        seen = docs
        if d == DAYS[1] and k == 12:                        # the index feed is gone for one cycle: nothing may be lost
            n0 = len(docs)
            _, errs, _ = cycle(d, f"{m // 60:02d}:{(m + 1) % 60:02d}", blind=True)
            check("a cycle without index minutes keeps every trade", db.premium_trades.count_documents({}) == n0, str(list(errs)[:2]))
        if d == DAYS[1] and k == 14:                        # the chain file is unreadable for one cycle
            keep = list(CH.glob("*.jsonl*"))
            hold = TMP / "hold"
            hold.mkdir(exist_ok=True)
            [shutil.move(str(p), hold) for p in keep]
            mk = {k2: F.index_market(k2, since, None, now)[0] for k2 in ("NIFTY", "BANKNIFTY")}
            n0 = db.premium_trades.count_documents({})
            CY._run_nd186(db, books, mk, "2026-12-21", now, {}, set())
            [shutil.move(str(p), CH) for p in hold.glob("*")]
            check("a cycle without a chain file keeps every trade", db.premium_trades.count_documents({}) == n0)
docs = list(db.premium_trades.find({}))
check("no trade changed after it was written, none vanished", moved == 0, str(moved))
check("no trade was written more than 20 minutes late", first_seen_old == 0)
check("no entry before the start", all(x["entry_t"] >= S.ND186_START_T for x in docs))
check("some trades on both days", all(sum(x["date"] == d for x in docs) > 5 for d in DAYS), f"{len(docs)} trades")
check("exactly one lot each", all((x.get("qty") or x.get("paper_qty")) == 65 for x in docs))
check("all closed by 15:11 IST", all(not x["open"] and datetime.fromtimestamp(x["exit_t"], S.IST).strftime("%H:%M") <= "15:11" for x in docs))
one = docs[0]
check("the money is one lot's, after charges", abs(one["pnl"] - ((one["exit"] - one["entry"]) * 65 - ND.fees(one["entry"], one["exit"]))) < 0.6, f"{one['pnl']}")
check("one trade at a time in each book", all(not (a["entry_t"] < b["exit_t"] and b["entry_t"] < a["exit_t"]) for a in docs for b in docs if a is not b and a["acct"] == b["acct"]))
# the whole session at once gives the same trades, except those that could only be seen late
db2 = mongomock.MongoClient().db
a = ND.Pass(__import__("ze_opt").load_days(), {k: F.index_market(k, since, None, datetime.now(timezone.utc))[0] for k in ("NIFTY", "BANKNIFTY")},
            DAYS[0], TMP / "again", {}, "2026-12-24")
want = {x["_id"] for b, mk in books for x in a.run(ND.BY_ID[b.id], mk, S.ND186_START_T)[0]}
check("the same trades as one replay of the finished sessions", want == {x["_id"] for x in docs}, f"{len(want ^ {x['_id'] for x in docs})} differ")
# sealing, then the next pass reads only what is new
cycle(DAYS[1], "17:45", final=DAYS[1])
n0 = db.premium_trades.count_documents({})
check("sealed in the evening", db.premium_trades.count_documents({"sealed": True}) == n0 and L.sealed_through(db, "ND-186", "NIFTY_OPT") == DAYS[1])
cycle(DAYS[1], "17:55", final=DAYS[1])
check("a later pass adds and removes nothing", db.premium_trades.count_documents({}) == n0)
ac = db.premium_accounts.find_one({"_id": "ND-186"})
check("an account at Rs 10 lakh", ac["capital"] == 1_000_000 and abs(ac["equity"] - 1_000_000 - sum(x["pnl"] for x in docs if x["acct"] == "ND-186")) < 1)
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
