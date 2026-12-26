"""Top Grade NIFTY Options Strategies (catalog.TGN, nifty_top_grade.py) through the desk's own plumbing, replaying recorded sessions
the way the desk meets them, a few minutes at a time, into a throwaway in-memory database:
    TGN_TEST_CHAIN=<folder of recorded *.jsonl.gz> IDX1M_DIR=<index minutes> PREMIUM_REPO_ROOT=<repo> python test_nifty_top_grade.py
Needs mongomock. Paper only: nothing here touches the real ledger."""
import gzip
import math
import os
import random
import shutil
import sys
import tempfile
import types
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SRC = os.getenv("TGN_TEST_CHAIN")
if not SRC:
    sys.exit("skipped: TGN_TEST_CHAIN is not set")
TMP = Path(tempfile.mkdtemp(prefix="premium_tgn_"))
CH = TMP / "chain"
CH.mkdir()
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), ZE_OPTCHAIN_DIR=str(CH), PREMIUM_TGN_START="2026-12-22T03:45:00+00:00")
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
import nifty_top_grade as R2  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


acc = [a for a in C.ACCOUNTS if a.source == C.TGN]
check("one account a strategy", {a.id for a in acc} == set(R2.BOOKS) and len(acc) == 21, str(len(acc)))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at TGN_START_T with Rs 10,00,000", all(SG._start_of("NIFTY_OPT", a).timestamp() == S.TGN_START_T and C.ACCOUNT_CAPITAL[a.id] == R2.CAPITAL == 1_000_000 for a in acc))
check("no old book takes them", not any(a.source == C.TGN for a, _mk, _v in C.books_in("index") if a.source in (C.DW, C.NV, C.ND186)))
check("a full history file", R2.seed_end() == "2026-12-24" and len(R2.History().days) >= 40 and all(np.isfinite(R2.History().vix)))

# ── the rules on small numbers ──
check("a 10-lot trade costs what Angel One charges", abs(R2.T.fees(65_000, 78_000, 2) - (47.2 + .0015 * 78_000 + 3e-5 * 65_000 + 1.18 * (.000355299 + 1e-6) * 143_000)) < .01)
check("the time a signal is known", (R2.T.clock(3), R2.T.clock(60), R2.T.clock(345)) == ("9:19", "10:16", "15:01"))
x = np.full((2, 375, 4), np.nan)
x[0], x[1, :30] = 100, 101
x[1, 7] = 101, 109, 99, 105
B = R2.Bars(x, 15, 20)
check("only finished candles count", (B.n, B.a, B.o[-1], B.h[-1], B.l[-1], B.c[-1]) == (26, 25, 101, 109, 99, 101), str((B.n, B.a)))
check("a condition with an unknown number never agrees", not any(R2.T.agrees(v, types.SimpleNamespace(feature=lambda n, m: math.nan), 50, s) for b in R2.BOOKS.values() for v in b if v.where for s in (1, -1)))

DAYS = ("2026-12-21", "2026-12-22", "2026-12-23")
S.TGN_START_DATE, S.TGN_START_T = datetime.fromisoformat(DAYS[0]).date(), int(datetime.fromisoformat(DAYS[0] + "T09:15:00+05:30").timestamp())
R2.seed_end = lambda: "2026-12-18"                       # as if the desk had started after that session
lines = {d: gzip.open(Path(SRC) / f"{d}.jsonl.gz", "rt", encoding="utf-8").readlines() for d in DAYS}
real_index = R2.T.index_days
books, db = [(a, "NIFTY_OPT") for a in acc], mongomock.MongoClient().db
since = datetime(2026, 8, 10).date()
seen: dict = {}
moved = first_seen_old = 0


def cycle(day, hhmm, blind=False, final=None):
    """One desk cycle at that moment: the chain file and the index minutes hold only what had arrived."""
    now = datetime.fromisoformat(f"{day}T{hhmm}:20+05:30")
    n = sum(1 for x in lines[day] if int(x[x.index('"t":') + 4:].lstrip().split(",")[0].split(".")[0]) <= now.timestamp())
    (CH / f"{day}.jsonl").write_text("".join(lines[day][:n]), encoding="utf-8")
    upto = now.hour * 60 + now.minute - 555

    def idx(m):
        out = {d: x for d, x in real_index(m).items() if d < day or (d == day and not blind)}
        if day in out:
            out[day] = out[day].copy()
            out[day][max(upto, 0):] = float("nan")
        return out
    R2.T.index_days = idx
    CY.time = types.SimpleNamespace(time=lambda: now.timestamp())
    mk = {k: F.index_market(k, since, None, now)[0] for k in ("NIFTY", "BANKNIFTY")}
    errors, touched = {}, set()
    out = CY._run_tgn(db, books, mk, final or max(d for d in ("2026-12-18",) + DAYS if d < day), now, errors, touched)
    bson.encode({"s": R.LAST_SIGNALS})                   # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    return out, errors, now


random.seed(int(os.getenv("TGN_TEST_SEED", "4")))
for d in DAYS:
    marks = [m + random.randint(-3, 3) for m in range(9 * 60 + 20, 15 * 60 + 28, int(os.getenv("TGN_TEST_STEP", "12")))] + [15 * 60 + 50]     # gaps of 6 to 18 minutes
    for k, m in enumerate(marks):
        out, errors, now = cycle(d, f"{m // 60:02d}:{m % 60:02d}")
        if errors:
            print("errors", d, m, errors)
            ok = False
        docs = {x["_id"]: x for x in db.premium_trades.find({})}
        for i, x in docs.items():
            old = seen.get(i)
            if old is None and x["entry_t"] < now.timestamp() - 1200:
                first_seen_old += 1
            if old and not old["open"] and any(old[f] != x[f] for f in ("exit", "exit_t", "reason", "pnl")):
                moved += 1
            if old and any(old[f] != x[f] for f in ("entry", "fixed_qty", "qty")):
                moved += 1
        moved += len(set(seen) - set(docs))
        seen = docs
        if d == DAYS[1] and k == 12:                        # the index feed is gone for one cycle: nothing may be lost
            n0 = len(docs)
            _, errs, _ = cycle(d, f"{m // 60:02d}:{(m + 1) % 60:02d}", blind=True)
            check("a cycle without index minutes keeps every trade", db.premium_trades.count_documents({}) == n0, str(list(errs)[:2]))
        if d == DAYS[1] and k == 14:                        # the chain files are unreadable for one cycle
            keep = list(CH.glob("*.jsonl*"))
            hold = TMP / "hold"
            hold.mkdir(exist_ok=True)
            [shutil.move(str(p), hold) for p in keep]
            mk = {k2: F.index_market(k2, since, None, now)[0] for k2 in ("NIFTY", "BANKNIFTY")}
            n0 = db.premium_trades.count_documents({})
            CY._run_tgn(db, books, mk, "2026-12-21", now, {}, set())
            [shutil.move(str(p), CH) for p in hold.glob("*")]
            check("a cycle without a chain file keeps every trade", db.premium_trades.count_documents({}) == n0)
docs = list(db.premium_trades.find({}))
check("no trade changed after it was written, none vanished", moved == 0, str(moved))
check("no trade was written more than 20 minutes late", first_seen_old == 0)
check("no entry before the start", all(x["entry_t"] >= S.TGN_START_T for x in docs))
check("trades on every day", all(sum(x["date"] == d for x in docs) >= 1 for d in DAYS), f"{len(docs)} trades")
check("the lots the strategy chose, never refused", all(x.get("qty") == x["fixed_qty"] and x["fixed_qty"] % 65 == 0 and not x.get("skip") for x in docs))
check("all closed by 15:26 IST", all(not x["open"] and datetime.fromtimestamp(x["exit_t"], S.IST).strftime("%H:%M") <= "15:26" for x in docs))
check("exits after entries", all(x["exit_t"] > x["entry_t"] for x in docs))
check("one trade at a time in each book", all(not (a["entry_t"] < b["exit_t"] and b["entry_t"] < a["exit_t"]) for a in docs for b in docs
                                            if a is not b and a["acct"] == b["acct"]))
money = {a.id: 1_000_000.0 for a in acc}
paid = True
for x in sorted(docs, key=lambda x: x["entry_t"]):
    paid = paid and x["entry"] * x["fixed_qty"] <= money[x["acct"]] + .01
    money[x["acct"]] += x["pnl"]
check("never more than the account's own money in a trade", paid, str({k[-2:]: round(v) for k, v in money.items()}))
# the whole sessions at once give the same trades, with the same lots and money
R2.T.index_days = real_index
days = __import__("ze_opt").load_days()
a = R2.Pass(days, {k: F.index_market(k, since, None, datetime.now(timezone.utc))[0] for k in ("NIFTY", "BANKNIFTY")}, DAYS[0], TMP / "again", {}, "2026-12-24")
want = {x["_id"]: x for b, mk in books for x in a.run(b.id, mk, S.TGN_START_T)[0]}
got = {x["_id"]: x for x in docs}
check("the same trades as one replay of the finished sessions", set(want) == set(got), f"{len(set(want) ^ set(got))} differ")
both = set(want) & set(got)
check("the same lots, exits and money", all(want[i][f] == got[i][f] for i in both for f in ("fixed_qty", "exit", "exit_t", "reason")) and
      all(abs(want[i]["r_net"] * want[i]["unit"] * want[i]["fixed_qty"] - got[i]["pnl"]) < 0.02 for i in both), f"{len(both)} trades")
# sealing, then the next pass reads only what is new
cycle(DAYS[-1], "17:45", final=DAYS[-1])
n0 = db.premium_trades.count_documents({})
check("sealed in the evening", db.premium_trades.count_documents({"sealed": True}) == n0 == len(docs))
cycle(DAYS[-1], "17:55", final=DAYS[-1])
check("a later pass adds and removes nothing", db.premium_trades.count_documents({}) == n0)
for i in {x["acct"] for x in docs}:
    ac = db.premium_accounts.find_one({"_id": i})
    mine = sum(x["pnl"] for x in docs if x["acct"] == i)
    check(f"{i}: an account at Rs 10,00,000", ac["capital"] == 1_000_000 and abs(ac["equity"] - 1_000_000 - mine) < 0.02 and abs(ac["return_pct"] - mine / 10_000) < 0.01, f"{ac['equity']} {ac['return_pct']}%")
# the status panel: every account has its row, with plain values the real database takes
info = {"trades": 0, "errors": {}, "bars_to": int(datetime.fromisoformat(f"{DAYS[-1]}T15:29:00+05:30").timestamp()), "optchain_to": None}
L.note_cycle(db, "index", True, 1.0, info)
SG.refresh(db, "index", info)
st = db.premium_meta.find_one({"_id": "status"})
bson.encode(st)
rows = {a.id: (st.get("books") or {}).get(a.id) or [{}] for a in acc}
check("a status row for every account", all(r[0].get("state") in ("armed", "running", "live", "stale", "no data", "closed") and r[0].get("reason") for r in rows.values()),
      str({r[0].get("state") for r in rows.values()}))
check("with its trades and money", all(rows[i][0]["trades"] == sum(x["acct"] == i for x in docs) and
                                       abs(rows[i][0]["pnl"] - sum(x["pnl"] for x in docs if x["acct"] == i)) < 0.05 for i in rows))
soon = S.TGN_START_T
S.TGN_START_T = int(datetime.now(timezone.utc).timestamp()) + 86400
SG.refresh(db, "index", info)
r = db.premium_meta.find_one({"_id": "status"})["books"]["TGN-01"][0]
check("before the start it waits", r["state"] == "waiting" and r["reason"].startswith("Starts "), r["reason"])
S.TGN_START_T = soon
# a desk that comes back after an hour takes no old entry, and the day goes on from there
db = mongomock.MongoClient().db
shutil.rmtree(TMP / "data", ignore_errors=True)
for h in ("11:30", "11:36", "12:00", "13:00", "15:50"):
    out, errors, now = cycle(DAYS[1], h)
    if h == "11:30":
        new = list(db.premium_trades.find({}))
        check("a desk that starts at 11:30 takes nothing from before 11:10", all(x["entry_t"] >= now.timestamp() - 1200 for x in new), f"{len(new)} trades")
        first = {x["_id"] for x in new}
    ok = ok and not errors
check("and keeps what it took", first <= {x["_id"] for x in db.premium_trades.find({})}, f"{db.premium_trades.count_documents({})} trades by the close")
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
