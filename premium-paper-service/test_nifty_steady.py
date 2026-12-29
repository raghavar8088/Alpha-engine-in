"""Steady NIFTY Strategies (catalog.NST, nifty_steady.py) through the desk's own plumbing, replaying recorded sessions the way the desk meets them, a
few minutes at a time, into a throwaway in-memory database:
    NST_TEST_CHAIN=<folder of recorded *.jsonl.gz> IDX1M_DIR=<index minutes> PREMIUM_REPO_ROOT=<repo> python test_nifty_steady.py
NST_TEST_DAYS: three sessions, the second an expiry day. Needs mongomock. Paper only: nothing here touches the real ledger."""
import gzip
import math
import os
import random
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

SRC = os.getenv("NST_TEST_CHAIN")
if not SRC:
    sys.exit("skipped: NST_TEST_CHAIN is not set")
DAYS = tuple(os.getenv("NST_TEST_DAYS", "2026-12-21 2026-12-22 2026-12-23").split())
TMP = Path(tempfile.mkdtemp(prefix="premium_nst_"))
CH = TMP / "chain"
CH.mkdir()
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), ZE_OPTCHAIN_DIR=str(CH), PREMIUM_NST_START=DAYS[0] + "T03:45:00+00:00")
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
import nifty_steady as N  # noqa: E402
import nifty_top_grade as TG  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


acc = [a for a in C.ACCOUNTS if a.source == C.NST]
books = [(a, a.books[0][0]) for a in acc]
check("one account a strategy, each in its own market", {a.id: mk for a, mk in books} == N.MARKET and len(acc) == len(N.VERSIONS), str(N.MARKET))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at NST_START_T with Rs 3,00,000", all(SG._start_of(mk, a).timestamp() == S.NST_START_T and C.ACCOUNT_CAPITAL[a.id] == N.CAPITAL == 300_000 for a, mk in books))
check("the desk runs them once, in their own pass", {(a.id, mk) for a, mk, _v in C.books_in("index") if a.source == C.NST} == {(a.id, mk) for a, mk in books} and
      'getattr(C, "TGN", None), getattr(C, "NST", None))]' in Path(CY.__file__).read_text(encoding="utf-8"))

# ── the rules on small numbers ──
check("a one-lot pair costs what Angel One charges for four orders", abs(N.fees({"sold": 150.0, "paid": 5.0, "cost": 100.0, "value": 2.0}, 65) -
      (94.4 + .0015 * 65 * 152 + 3e-5 * 65 * 105 + 1.18 * (.000355299 + 1e-6) * 65 * 257)) < .001)


def made_up(call, wing, spot=None, at="2026-12-22"):
    """A session with one sold contract (row 0) and its protection (row 1), a price a minute, bid and ask 0.10 either side."""
    ltp = np.full((2, 2, 378), np.nan)
    ltp[0, 0, :len(call)], ltp[0, 1, :len(wing)] = call, wing
    sess = types.SimpleNamespace(ltp=ltp, bid=ltp - .1, ask=ltp + .1, date=at, quote=lambda c, j, u: (float(ltp[c, j, u] - .1), float(ltp[c, j, u] + .1)) if ltp[c, j, u] > 0 else None)
    close = np.full(375, 25000.0) if spot is None else np.asarray(spot, float)
    return types.SimpleNamespace(S=sess, done=len(call) - 2, close=close, bid=lambda c, j, u: (*q, False) if (q := sess.quote(c, j, u)) else None, last=lambda c, j, u: float(ltp[c, j, u]))


V1 = N.BY_ID["NST-02"]                                                       # stop 10% over the price sold at, NIFTY target 0.4%, out at no gain after 10%
flat, w = [100.0] * 30, [5.0] * 30
p = N.run_pair(V1, made_up(flat[:12] + [111.0] * 18, w), 0, 0, 1, 1, -1, 2, 355, 94.8, 99.9, (), False)
check("a pair stops on the first price 10% over", (p["why"], p["at"], p["moved"]) == ("stop", 12, False) and abs(p["cost"] - (111 + 2 * .222)) < 1e-9 and
      abs(p["value"] - (5 - .3)) < 1e-9, str((p["at"], p["cost"], p["value"])))
p = N.run_pair(V1, made_up(flat[:12] + [80.0] * 6 + [101.0] * 12, w), 0, 0, 1, 1, -1, 2, 355, 94.8, 99.9, (), False)
check("after a 10% gain it closes at no gain", (p["why"], p["at"], p["moved"]) == ("stop", 18, True), str((p["why"], p["at"])))
down = np.full(375, 25000.0)
down[14:] = 24899.0
p = N.run_pair(V1, made_up(flat, w, down), 0, 0, 1, 1, -1, 2, 355, 94.8, 99.9, (), False)
check("NIFTY 0.4% our way is the target", (p["why"], p["at"], round(p["cost"], 2), round(p["value"], 2)) == ("target", 15, 100.1, 4.9), str((p["why"], p["at"])))
p = N.run_pair(V1, made_up(flat, w), 0, 0, 1, 1, -1, 2, 355, 94.8, 99.9, [(9, 1)], False)
check("the opposite signal closes it", (p["why"], p["at"]) == ("signal", 10), str((p["why"], p["at"])))
p = N.run_pair(V1, made_up(flat, w), 0, 0, 1, 1, -1, 2, 20, 94.8, 99.9, (), False)
check("and the clock", (p["why"], p["at"]) == ("time", 20), str((p["why"], p["at"])))
p = N.run_pair(V1, made_up(flat, w), 0, 0, 1, 1, -1, 2, 355, 94.8, 99.9, (), False)
check("an open pair is marked at what closing it costs", p["at"] is None and (round(p["cost"], 2), round(p["value"], 2)) == (100.1, 4.9))
check("a condition with an unknown number never agrees", not any(N.T.agrees(v, types.SimpleNamespace(feature=lambda n, m: math.nan), 50, s) for v in N.VERSIONS for s in (1, -1)))

S.NST_START_DATE, S.NST_START_T = datetime.fromisoformat(DAYS[0]).date(), int(datetime.fromisoformat(DAYS[0] + "T09:15:00+05:30").timestamp())
before = (datetime.fromisoformat(DAYS[0]) - timedelta(days=1)).date().isoformat()
TG.seed_end = lambda: before                                                 # as if the desk had started after that session
lines = {d: gzip.open(Path(SRC) / f"{d}.jsonl.gz", "rt", encoding="utf-8").readlines() for d in DAYS}
real_index = N.T.index_days
db = mongomock.MongoClient().db
since = datetime(2026, 8, 10).date()
seen: dict = {}
moved = first_seen_old = 0
FIXED = ("entry", "fixed_qty", "qty", "setup", "margin_inr", "sym", "side", "unit")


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
    N.T.index_days = idx
    CY.time = types.SimpleNamespace(time=lambda: now.timestamp())
    mk = {k: F.index_market(k, since, None, now)[0] for k in ("NIFTY", "BANKNIFTY")}
    errors, touched = {}, set()
    out = CY._run_nst(db, books, mk, final or max(d for d in (before,) + DAYS if d < day), now, errors, touched)
    bson.encode({"s": R.LAST_SIGNALS})                   # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    return out, errors, now


random.seed(int(os.getenv("NST_TEST_SEED", "4")))
for d in DAYS:
    marks = [m + random.randint(-3, 3) for m in range(9 * 60 + 20, 15 * 60 + 28, int(os.getenv("NST_TEST_STEP", "12")))] + [15 * 60 + 50]     # gaps of 6 to 18 minutes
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
            if old and any(old.get(f) != x.get(f) for f in FIXED):
                moved += 1
            if old:                                             # an option that is out stays out, at its price
                moved += sum(a != b for a, b in zip(old.get("legs") or [], x.get("legs") or []) if a["exit_t"])
        moved += len(set(seen) - set(docs))
        seen = docs
        if d == DAYS[1] and k == 6:                         # the index feed is gone for one cycle: nothing may be lost
            n0 = len(docs)
            _, errs, _ = cycle(d, f"{m // 60:02d}:{(m + 1) % 60:02d}", blind=True)
            check("a cycle without index minutes keeps every trade", db.premium_trades.count_documents({}) == n0 > 0, str(list(errs)[:2]))
        if d == DAYS[1] and k == 8:                         # the chain files are unreadable for one cycle
            keep = list(CH.glob("*.jsonl*"))
            hold = TMP / "hold"
            hold.mkdir(exist_ok=True)
            [shutil.move(str(p), hold) for p in keep]
            mk = {k2: F.index_market(k2, since, None, now)[0] for k2 in ("NIFTY", "BANKNIFTY")}
            n0 = db.premium_trades.count_documents({})
            CY._run_nst(db, books, mk, DAYS[0], now, {}, set())
            [shutil.move(str(p), CH) for p in hold.glob("*")]
            check("a cycle without a chain file keeps every trade", db.premium_trades.count_documents({}) == n0)
docs = list(db.premium_trades.find({}))
sold = [x for x in docs if x["side"] < 0]
check("no trade changed after it was written, none vanished", moved == 0, str(moved))
check("no trade was written more than 20 minutes late", first_seen_old == 0)
check("no entry before the start", all(x["entry_t"] >= S.NST_START_T for x in docs))
check("trades", len(docs) >= 3 and len(sold) >= 1, f"{len(docs)} trades, {len(sold)} of them sold positions: {sorted(x['_id'].split('|')[0] + ' ' + x['date'] for x in docs)}")
check("always one lot, never refused", all(x.get("qty") == x["fixed_qty"] == 65 and not x.get("skip") for x in docs))
check("all closed by 15:26 IST", all(not x["open"] and datetime.fromtimestamp(x["exit_t"], S.IST).strftime("%H:%M") <= "15:26" for x in docs))
check("exits after entries", all(x["exit_t"] > x["entry_t"] for x in docs))
check("one position at a time in each account", all(not (a["entry_t"] < b["exit_t"] and b["entry_t"] < a["exit_t"]) for a in docs for b in docs if a is not b and a["acct"] == b["acct"]))
check("the three expiry-day strategies trade on expiry day only", all(x["date"] == DAYS[1] for x in docs if x["acct"] in ("NST-01", "NST-02", "NST-05")))
check("a sold position is one line that blocks its money", all(x["mkt"] == "NIFTY_OPTS" and 50_000 < x["margin_inr"] < 160_000 and len(x["legs"]) in (2, 4) for x in sold) and
      all(x["mkt"] == "NIFTY_OPT" and "margin_inr" not in x for x in docs if x["side"] > 0), str([round(x["margin_inr"]) for x in sold]))
check("its name tells every option", all(sorted(w for w in x["sym"].replace(",", "").split() if w.isdigit()) == sorted(g["sym"].split()[2] for g in x["legs"]) and " sold " in x["sym"] for x in sold), str([x["sym"] for x in sold]))
check("its options add up to it", all(abs(sum(g["side"] * g["entry"] for g in x["legs"]) + x["entry"]) < .03 and abs(sum(g["side"] * g["exit"] for g in x["legs"]) + x["exit"]) < .03 for x in sold))
check("the money is the prices less the charges", all(abs(65 * x["side"] * (x["exit"] - x["entry"]) - x["pnl"] - (sum(N.fees({"sold": a["entry"], "paid": b["entry"], "cost": a["exit"], "value": b["exit"]}, 65)
      for a, b in zip(x["legs"][::2], x["legs"][1::2])) if x["side"] < 0 else N.T.fees(65 * x["entry"], 65 * x["exit"], 2))) < 1.5 for x in docs), str([round(x["pnl"]) for x in docs]))
# the whole sessions at once give the same trades and money
N.T.index_days = real_index
days = __import__("ze_opt").load_days()
a = TG.Pass(days, {k: F.index_market(k, since, None, datetime.now(timezone.utc))[0] for k in ("NIFTY", "BANKNIFTY")}, DAYS[0], TMP / "again", {}, "2026-12-26")
want = {x["_id"]: x for b, mk in books for x in N.run(a, b.id, S.NST_START_T)[0]}
got = {x["_id"]: x for x in docs}
check("the same trades as one replay of the finished sessions", set(want) == set(got), f"{len(set(want) ^ set(got))} differ")
both = set(want) & set(got)
check("the same exits and money", all(want[i][f] == got[i][f] for i in both for f in ("exit", "exit_t", "reason")) and
      all(abs(want[i]["r_net"] * want[i]["unit"] * 65 - got[i]["pnl"]) < 0.02 for i in both), f"{len(both)} trades")
# sealing, then the next pass reads only what is new
cycle(DAYS[-1], "17:45", final=DAYS[-1])
n0 = db.premium_trades.count_documents({})
check("sealed in the evening", db.premium_trades.count_documents({"sealed": True}) == n0 == len(docs))
cycle(DAYS[-1], "17:55", final=DAYS[-1])
check("a later pass adds and removes nothing", db.premium_trades.count_documents({}) == n0)
for i in sorted({x["acct"] for x in docs}):
    ac = db.premium_accounts.find_one({"_id": i})
    mine = sum(x["pnl"] for x in docs if x["acct"] == i)
    check(f"{i}: an account at Rs 3,00,000", ac["capital"] == 300_000 and abs(ac["equity"] - 300_000 - mine) < 0.02 and abs(ac["return_pct"] - mine / 3_000) < 0.01 and
          ac["closed"] == sum(x["acct"] == i for x in docs), f"{ac['equity']} {ac['return_pct']}% {ac['closed']} trades")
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
soon = S.NST_START_T
S.NST_START_T = int(datetime.now(timezone.utc).timestamp()) + 86400
SG.refresh(db, "index", info)
r = db.premium_meta.find_one({"_id": "status"})["books"]["NST-01"][0]
check("before the start it waits", r["state"] == "waiting" and r["reason"].startswith("Starts "), r["reason"])
S.NST_START_T = soon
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
