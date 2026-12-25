"""The NIFTY option videos (catalog.NV, nifty_videos.py and nifty_videos_more.py) through the desk's own plumbing: recorded sessions
replayed the way the desk meets them, a few minutes at a time, into a throwaway in-memory database:
    NV_TEST_CHAIN=<folder of recorded *.jsonl.gz> IDX1M_DIR=<index minutes> PREMIUM_REPO_ROOT=<repo> python test_nifty_videos.py
16 - 23 Dec 2026: a week that opens after an expiry, the expiry (Tue 22) and the first day of the next week. NV_TEST_PART=1/3 (2/3,
3/3) runs a third of the rules, so three can run side by side. Needs mongomock. Paper only: nothing here touches the real ledger.
(Against the study itself: over 5 Oct - 17 Dec 2026 the same option and day, at most 3 minutes apart, for 457 of the first twelve
rules' 494 legs, 671 of the next 29 rules' 782 and 138 of the last four's 166. The rest are gaps in one of the two records - 18, 23 and
30 Nov - and options chosen or bought at a price that this record knows once a minute: 173-1, on candles of the options themselves, has 32 of 51.)"""
import gzip
import os
import random
import shutil
import sys
import tempfile
import types
from datetime import date, datetime, timezone
from pathlib import Path

SRC = os.getenv("NV_TEST_CHAIN")
if not SRC:
    sys.exit("skipped: NV_TEST_CHAIN is not set")
TMP = Path(tempfile.mkdtemp(prefix="premium_nv_"))
CH = TMP / "chain"
CH.mkdir()
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), ZE_OPTCHAIN_DIR=str(CH), PREMIUM_NV_START="2026-12-16T03:45:00+00:00")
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
import nifty_videos as NV  # noqa: E402
import nifty_videos_more as NM  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


acc = [a for a in C.ACCOUNTS if a.source == C.NV]
books = [(a, mk) for a in acc for mk, _v in a.books]
big_only = {r[0] for r in C.NV_TEN_ONLY}
check("an account a rule, on the market of its rule, and one of ten lots for those of C.NV_TEN; four have only that one",
      {(a.id, mk) for a, mk in books} == {(r.id, r.market) for r in NM.RULES if r.sid not in big_only} | {(f"NV-{i}{NM.TEN}", NM.BY_ID[f"NV-{i}"].market) for i in C.NV_TEN}
      and big_only < set(C.NV_TEN) and len(acc) == len(NM.RULES) - len(big_only) + len(C.NV_TEN) and len(NM.BY_ID) == len(NM.RULES))
check("ten lots start with Rs 20 lakh, one lot with Rs 10 lakh", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == (2e6 if a.id.endswith(NM.TEN) else 1e6) for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at NV_START_T", all(SG._start_of(mk, a).timestamp() == S.NV_START_T for a, mk in books))

PART, OF = (int(x) for x in os.getenv("NV_TEST_PART", "1/1").split("/"))
mine = {r.id for i, r in enumerate(NM.RULES) if i % OF == PART - 1}
books = [(a, mk) for a, mk in books if NM.rule_of(a.id)[0].id in mine]
acc = [a for a, _ in books]
WEEK, DAYS = ("2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21"), ("2026-12-22", "2026-12-23")
shutil.copy(Path(SRC) / "2026-12-15.jsonl.gz", CH)
lines = {d: gzip.open(Path(SRC) / f"{d}.jsonl.gz", "rt", encoding="utf-8").readlines() for d in WEEK + DAYS}
stamps = {d: [int(x[x.index('"t":') + 4:].lstrip().split(",")[0].split(".")[0]) for x in v] for d, v in lines.items()}
WHOLE = F.index_market("NIFTY", date(2026, 11, 23), None, datetime(2026, 12, 24, tzinfo=timezone.utc))[0]
real_late = CY.YC2_LATE_S


def cycle(db, day, hhmm, late=True, blind=False):
    """One desk cycle at that moment: the chain file and NIFTY's minutes hold only what had arrived."""
    now = datetime.fromisoformat(f"{day}T{hhmm}:20+05:30")
    if day in lines:
        (CH / f"{day}.jsonl").write_text("".join(lines[day][:sum(t <= now.timestamp() for t in stamps[day])]), encoding="utf-8")
    end = datetime.fromisoformat(f"{day}T09:15:00+05:30").timestamp() if blind else now.timestamp() // 60 * 60
    n = int((WHOLE.t < end).sum())
    m = types.SimpleNamespace(**{k: getattr(WHOLE, k)[:n] for k in "tohlc"}, day=WHOLE.day[:n], date=WHOLE.date[:int(WHOLE.day[n - 1]) + 1])
    CY.time = types.SimpleNamespace(time=lambda: now.timestamp())
    CY.YC2_LATE_S = real_late if late else {"index": 10 ** 9}
    errors, touched = {}, set()
    out = CY._run_nv(db, books, m, now, errors, touched)
    bson.encode({"s": R.LAST_SIGNALS})                   # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    return out, errors, now


KEEP = ("entry", "entry_t", "exit", "exit_t", "reason", "r_net", "unit", "stop", "target", "setup", "open", "side", "fixed_qty")
trades = lambda db: {x["_id"]: x for x in db.premium_trades.find({})}                 # noqa: E731
db = mongomock.MongoClient().db
for d in WEEK:                                           # the week before, a day at a time
    errs = cycle(db, d, "15:50", late=False)[1]
    ok = ok and not errs
held = {i: x for i, x in trades(db).items() if x["open"]}
WEEKLY = {a.id for a in acc if a.id.startswith("NV-196") or a.id == "NV-001-1"}
check("the new week's straddles, strangle and condor are held", {x["acct"] for x in held.values()} >= WEEKLY - {"NV-001-1"}, f"{len(held)} legs open")
one_lot = next((a.id for a in acc if a.id + NM.TEN in C.BY_ID), acc[0].id)          # the book whose own file is taken away for a cycle

random.seed(int(os.getenv("NV_TEST_SEED", "4")))
seen, moved, old_news = trades(db), 0, 0
for d in DAYS:
    marks = [m + random.randint(-3, 3) for m in range(9 * 60 + 22, 15 * 60 + 25, 14)] + [15 * 60 + 50]        # gaps of 8 to 20 minutes
    for k, m in enumerate(marks):
        out, errors, now = cycle(db, d, f"{m // 60:02d}:{m % 60:02d}")
        if errors:
            print("errors", d, m, errors)
            ok = False
        docs = trades(db)
        for i, x in docs.items():
            old = seen.get(i)
            old_news += old is None and x["entry_t"] < now.timestamp() - 1260
            moved += bool(old) and ((not old["open"] and any(old[f] != x[f] for f in KEEP)) or any(old[f] != x[f] for f in ("entry", "fixed_qty", "qty"))
                                    or (old["stop"] != x["stop"] and not (x["side"] > 0 and x["stop"] > (old["stop"] or 0))))        # a trailing stop only rises
        moved += len(set(seen) - set(docs))
        seen = docs
        if d == DAYS[1] and k == 10:                        # NIFTY's minutes, then the chain file, are gone for one cycle
            errs = cycle(db, d, f"{m // 60:02d}:{(m + 1) % 60:02d}", blind=True)[1]
            check("a cycle without NIFTY's minutes keeps every trade", trades(db).keys() == docs.keys(), str(errs)[:120])
            hold = TMP / "hold"
            hold.mkdir()
            [shutil.move(str(p), hold) for p in list(CH.glob("*"))]
            CY._run_nv(db, books, WHOLE, now, errs, set())
            [shutil.move(str(p), CH) for p in list(hold.glob("*"))]
            check("a cycle without a chain file keeps every trade", trades(db).keys() == docs.keys())
        if d == DAYS[1] and k == 11:                        # a book's own file is gone: it stops and says so, its trades stay
            f = TMP / "data" / "nv" / f"{one_lot}.json"
            text = f.read_text(encoding="utf-8")
            f.unlink()
            errs = cycle(db, d, f"{m // 60:02d}:{(m + 1) % 60:02d}")[1]
            had = any(x["acct"] == one_lot for x in docs.values())
            check("a lost state file is said on both its accounts' rows and loses nothing", trades(db).keys() >= docs.keys()
                  and {x.split("|")[0] for x in errs} == ({one_lot, one_lot + NM.TEN} & {a.id for a in acc} if had else set()), str(errs)[:120])
            f.write_text(text, encoding="utf-8")
got = trades(db)
check("no trade changed after it was written, none vanished", moved == 0, str(moved))
check("no order was filled more than 20 minutes late", old_news == 0, str(old_news))
check("no entry before the start", all(x["entry_t"] >= S.NV_START_T for x in got.values()))
LOTS = {a.id: 10 if a.id.endswith(NM.TEN) else 1 for a in acc}
check("one lot a leg (ten in a ten-lot account), never refused", all(x["qty"] == x["fixed_qty"] == NV.LOT * LOTS[x["acct"]] and not x.get("skip") for x in got.values()),
      f"{len(got)} legs of {len({x['acct'] for x in got.values()})} accounts")
SAME = ("sym", "side", "entry", "entry_t", "exit", "exit_t", "reason", "stop", "target", "setup", "open", "unit")
by = lambda i: sorted(tuple(x[f] for f in SAME) for x in got.values() if x["acct"] == i)                       # noqa: E731
check("a ten-lot account holds exactly the trades of its one-lot account", all(by(i) == by(i.removesuffix(NM.TEN)) for i in LOTS if i.endswith(NM.TEN) and i.removesuffix(NM.TEN) in LOTS),
      str(sum(len(by(i)) for i in LOTS if i.endswith(NM.TEN))))
check("a finished leg is sealed at once, an open one is not", all(bool(x.get("sealed")) != x["open"] for x in got.values()))
out = {i: got[i] for i in held if i in got}
check("the week's sold options were bought back at 15:15 on the expiry day", len(out) == len(held) and all(
    datetime.fromtimestamp(x["exit_t"], S.IST).strftime("%d %H:%M") == "22 15:15" for x in out.values() if x["acct"].startswith("NV-196")))
new = [x for x in got.values() if x["open"] and x["acct"] in WEEKLY]
check("and the next week's sold on Wednesday", {x["acct"] for x in new} >= WEEKLY - {"NV-001-1"} and all(x["date"] == DAYS[1] for x in new), f"{len(new)} legs open")
for i, x in got.items():
    s, end = x["side"], x["last"] if x["open"] else x["exit"]
    q = 65 * LOTS[x["acct"]]
    want = s * (end - x["entry"]) * q - NV.fees((x["entry"] if s > 0 else end) * q, (end if s > 0 else x["entry"]) * q)
    if abs(x["r_net"] * x["unit"] * q - want) > 0.011 * q or (not x["open"] and abs(x["pnl"] - want) > 0.011 * q):
        check(f"money of {i}", False, f"{x.get('pnl')} {want}")
        break
else:
    check("every leg's money is price x its size less Angel's charges on that size", True)

again = mongomock.MongoClient().db                         # the finished sessions, each at once, on their own place
keep_data, S.DATA = S.DATA, TMP / "again"
for d in WEEK + DAYS:
    ok = ok and not cycle(again, d, "15:50", late=False)[1]
S.DATA = keep_data
one = trades(again)
check("the same trades as one pass over each finished session", one.keys() == got.keys(), str(sorted(one.keys() ^ got.keys()))[:300])
bad = [(i, f, one[i][f], got[i][f]) for i in one.keys() & got.keys() for f in KEEP if one[i][f] != got[i][f]]
check("the same prices, times, reasons and money", not bad, str(bad[:3]))

info = {"trades": 0, "errors": {}, "bars_to": int(datetime.fromisoformat(f"{DAYS[1]}T15:29:00+05:30").timestamp()), "optchain_to": None}
L.note_cycle(db, "index", True, 1.0, info)
SG.refresh(db, "index", info)
st = db.premium_meta.find_one({"_id": "status"})
bson.encode(st)
rows = {a.id: (st.get("books") or {}).get(a.id) or [{}] for a in acc}
check("a status row for every account", all(r[0].get("state") in ("armed", "in trade", "running", "live", "stale", "no data", "closed") and r[0].get("reason") for r in rows.values()),
      str({r[0].get("state") for r in rows.values()}))
soon, S.NV_START_T = S.NV_START_T, int(datetime.now(timezone.utc).timestamp()) + 86400
SG.refresh(db, "index", info)
r = db.premium_meta.find_one({"_id": "status"})["books"][acc[0].id][0]
check("before the start it waits", r["state"] == "waiting" and r["reason"].startswith("Starts "), r["reason"])
S.NV_START_T = soon

late_db, S.DATA = mongomock.MongoClient().db, TMP / "late"   # a desk that comes up at 11:30 takes nothing older than 20 minutes
S.NV_START_DATE = date(2026, 12, 23)
out, errors, now = cycle(late_db, DAYS[1], "11:30")
n = trades(late_db)
check("a desk that starts at 11:30 takes nothing from before 11:10", not errors and all(x["entry_t"] >= now.timestamp() - 1200 for x in n.values()), f"{len(n)} trades")
CY.time = __import__("time")
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
