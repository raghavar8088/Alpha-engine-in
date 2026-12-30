"""Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying (catalog.R41, top_grade_4161.py) through the desk's own plumbing: the results its job wrote during several
recorded sessions, one after the other, the way the desk meets them, into a throwaway in-memory database:
    R41_TEST_RESULTS=<folder with result_<day>_<hhmm>.json> python test_top_grade_4161.py
The start is set to the first day of those results. Needs mongomock. Paper only: nothing here touches the real ledger."""
import copy
import json
import math
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

SRC = os.getenv("R41_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: R41_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
RES = [json.loads(f.read_text(encoding="utf-8")) for f in FILES]
whole = max((k + 1 for k, r in enumerate(RES) if r["day"] and r["final"] == r["day"]), default=0)          # up to the last finished day: a trial that was stopped in a session ends here
if not whole:
    sys.exit("these results hold no finished day")
if whole < len(RES):
    print(f"the last {len(RES) - whole} results belong to a day that was not finished: left out")
FILES, RES = FILES[:whole], RES[:whole]
SAMPLE = (Path(SRC) / "SAMPLE").exists()                              # the small hand-made results: they must show every case
DAY0 = min(d for r in RES for d in r["days"])
TMP = Path(tempfile.mkdtemp(prefix="premium_r41_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_R41_START=f"{DAY0}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import top_grade_4161 as T  # noqa: E402

ok, checks, failed = True, 0, []


def check(name, cond, detail=""):
    global ok, checks
    checks += 1
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    if not cond:
        failed.append(name)
    ok = ok and bool(cond)


IDS, KEY, LOT, CAPITAL = T.IDS, T.MARKET, 65, 1_000_000.0
ID = lambda n: IDS[n - 1]                                             # noqa: E731 - the account of the n-th place
SHARE = {ID(10): .75, ID(20): .75}                         # the others put the whole account in a trade: 99.5% of it, so that the charges are paid for
acc = [a for a in C.ACCOUNTS if a.source == C.R41]
check("twenty accounts on their own market key", tuple(a.id for a in acc) == IDS and len(IDS) == 20 and all([tuple(b) for b in a.books] == [(KEY, "R4161")] for a in acc))
check("in the order of the search's return", [r[1] for r in T.ROWS] == list(range(1, 21))
      and (x := [int(r[3].strip("+%").replace(",", "")) for r in T.ROWS]) == sorted(x, reverse=True) and x[0] == 359_461 and x[-1] == 188_210)
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("the first ten of the same list at Rs 50,000 are untouched", (r2 := [a for a in C.ACCOUNTS if a.source == C.R2K]) and len(r2) == 10
      and all(C.ACCOUNT_CAPITAL[a.id] == 50_000 and [mk for mk, _v in a.books] == ["NIFTY_OPT"] for a in r2))
check("nineteen say whose rule they share, one is new; the older sets are untouched", [r[4] for r in T.ROWS].count(None) == 1 and all(r[4] is None or r[4] in C.BY_ID and C.BY_ID[r[4]].source == "top_grade_4000" for r in T.ROWS)
      and all(sum(a.source == s for a in C.ACCOUNTS) == 20 for s in ("top_graded_scalps", "top_grade_2500", "top_grade_2750", "top_grade_2850", "top_grade_3000", "top_grade_4000")) and all(("the same rule as " + r[4] in C.BY_ID[r[0]].channel) if r[4] else "the same rule" not in C.BY_ID[r[0]].channel for r in T.ROWS))
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == CAPITAL and SG._start_of(KEY, a).timestamp() == S.R41_START_T for a in acc))
os.environ.pop("PREMIUM_R41_START")
check("the start on the server: Thu 31 Dec 2026, 09:15 IST", 'os.getenv("PREMIUM_R41_START", "2026-12-31T03:45:00+00:00")' in Path(S.__file__).read_text(encoding="utf-8"))
m = C.MONEY[KEY]
check("in rupees, no borrowing, no 5x, whole lots", m.ccy == "INR" and m.margin == 1.0 and m.lot == LOT and m.max_open == 1 and m.risk_pct == 0 and not L._equity_intraday(KEY) and L._leverage(KEY) == 1.0)
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in("top_grade_4161")} == set(IDS)
      and not any(a.id in IDS for g in {x.group for x in C.MONEY.values()} - {"top_grade_4161"} for a, _mk, _v in C.books_in(g)))
check("shown under Options & F&O, on the feed of the recorded chain", SG.SEGMENT[KEY] == "in_options" and SG.FEED_OF[KEY] == "NIFTY_OPT" and KEY in C.LABEL)
check("the index pass is the one before it, with these in front", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})
# the ledger takes a trade's own size as it stands: with all the money, with no margin left, and after the account has multiplied
one = {"acct": ID(1), "mkt": KEY, "entry": 120.5, "unit": 120.5, "fixed_qty": 8255}
check("99.5% of the account in one trade is neither cut nor refused", L._size(one, CAPITAL, 0.0, 1.0) == (8255.0, 8255 * 120.5, None) and 8255 * 120.5 > .99 * CAPITAL)
check("nor when the account's money is already used, nor at a size of crores", L._size(one, CAPITAL, 995_000.0, 1.0)[0::2] == (8255.0, None) and L._size({**one, "fixed_qty": 650_000}, 5e7, 0.0, 1.0)[0::2] == (650_000.0, None))

db = mongomock.MongoClient().db
HOME = T.folder(S.DATA)
check("no result yet: nothing happens", CY._run_r41(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
# trades and rows of other accounts, among them the first strategy's own copy at Rs 50,000 on the same kind of contract: nothing of them may change
for i, mk in ((r2[0].id, "NIFTY_OPT"), ("NS50-01", "NIFTY_S50"), ("NSC-38", "NIFTY_OPT"), ("TGN-01", "NIFTY_OPT")):
    if i in C.BY_ID:
        db.premium_trades.insert_one({"_id": f"{i}|{mk}|x|1|1", "acct": i, "book": f"{i}|{mk}", "mkt": mk, "sym": "x", "side": 1, "date": DAY0, "exit_date": DAY0, "open": True, "sealed": False, "entry_t": 1, "exit_t": None,
                                      "entry": 100.0, "unit": 100.0, "fixed_qty": 65, "r_net": .1, "last": 110.0, "stop": None, "target": None, "setup": "", "pnl": 650.0, "qty": 65})
        db.premium_books.insert_one({"_id": f"{i}|{mk}", "sealed_through": "2026-12-01", "signal": {"n_today": 1}})
L.update_accounts(db, [d["acct"] for d in db.premium_trades.find({})])
db.premium_meta.insert_one({"_id": "sig_nifty_scalps50", "sig": "theirs", "t": 1.0})


def others():
    """everything in the database that is not ours"""
    c = [sorted(json.dumps(d, default=str, sort_keys=True) for d in t.find({}) if str(d["_id"]).split("|")[0] not in IDS and d["_id"] not in ("status", "sig_top_grade_4161")) for t in
         (db.premium_trades, db.premium_accounts, db.premium_books, db.premium_meta)]
    return c


theirs = others()
L.update_accounts(db, list(IDS))                                      # what deploy does before the first trade: one row each
check("the rows are there before the first trade, each with Rs 10 lakh", db.premium_accounts.count_documents({"_id": {"$in": list(IDS)}, "equity": CAPITAL, "capital": CAPITAL, "closed": 0}) == 20)


def at(day, hhmm):
    return datetime.fromisoformat(f"{day}T{hhmm}:00+05:30")


def nap(now, group="index", last=None, everyone=False):
    """The status rows as the desk writes them after a pass at `now`; last: the time of the recorder's last snapshot."""
    class D(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)
    SG.datetime = D
    SG.recorder_status = lambda: {}
    SG._optchain_feeds = lambda: {}
    L.note_cycle(db, group, True, 1.0, {})
    SG._refresh(db, group, {"optchain_to": int(last.timestamp())} if last else {})
    books = db.premium_meta.find_one({"_id": "status"})["books"]
    return {i: r for i, r in books.items() if i not in IDS} if everyone else {i: books[i][0] for i in IDS}


rows = nap(at(DAY0, "09:00"))
check("before the start every row says when it starts", {r["state"] for r in rows.values()} == {"waiting"} and "09:15" in rows[ID(1)]["reason"], rows[ID(1)]["reason"])
NOON = (at(DAY0, "12:00"), at(DAY0, "11:59"))
theirs_rows = nap(NOON[0], last=NOON[1], everyone=True)
written, persist = [], L.persist
L.persist = lambda *a, **k: written.append(a[1]) or persist(*a, **k)
seen, moved, states, n, uneven, wrong, was_open, passes, known = {}, [], {}, 0, 0.0, [], {}, 0, {}
look = max(1, len(FILES) // 20)                                       # the rows are looked at after about 20 of the results and after every last one of a day, the ledger after every one
for k, (f, res) in enumerate(zip(FILES, RES)):
    shutil.copy(f, HOME / "result.json")
    os.utime(HOME / "result.json", ns=((k + 1) * 10**9, (k + 1) * 10**9))
    written.clear()
    err = CY._run_r41(db)
    once = list(written)
    if err or CY._run_r41(db) or once != list(IDS) or written != once:                      # read once: the second pass writes nothing
        check(f"{f.name} taken over once", False, str(err)[:200])
    passes += 1
    docs = {d["_id"]: d for d in db.premium_trades.find({"mkt": KEY})}
    job = {x["_id"]: x for a in res["accounts"].values() for x in a["docs"]}
    known.update(job)                                                 # a day that has left the job's file stays in the ledger
    if any(len(bson.encode(d)) > 4000 for d in docs.values()):
        check("a trade fits the ledger", False)
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or any(new[g] != d[g] for g in ("entry", "entry_t", "qty")) or (not d["open"] and any(new[g] != d[g] for g in ("exit", "exit_t", "pnl"))):
            moved.append((f.name, i))
    seen = docs
    for i, x in job.items():                                          # every trade of the job: the same size, the same rupees, whole, never refused
        d = docs.get(i) or {}
        rupees = x["fixed_qty"] * x["unit"] * x["r_net"]
        if (d.get("qty") != x["fixed_qty"] or x["fixed_qty"] % LOT or abs(d.get("pnl", 9e9) - rupees) > .00501 or ("net" in x and round(d["pnl"] - x["net"], 2)) or d.get("skip") or d.get("paper_qty") or d.get("over_limit")
                or d["sealed"] != (not x["open"] and x["date"] <= (res["final"] or "")) or d["open"] != x["open"]):
            wrong.append((f.name, i))
        if x["open"]:
            was_open[i] = was_open.get(i, 0) + 1
    if res["day"] and res["final"] == res["day"]:
        check(f"{res['day']}: everything closed and sealed", all(d["sealed"] and not d["open"] for d in docs.values()) and all(db.premium_books.find_one({"_id": f"{i}|{KEY}"})["sealed_through"] == res["day"] for i in IDS), f"{len(docs)} trades")
    for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):                              # the desk's money is the job's own, to the paisa
        uneven = max(uneven, abs(a["equity"] - CAPITAL - sum(round(x["fixed_qty"] * x["unit"] * x["r_net"], 2) for x in known.values() if x["acct"] == a["_id"])))
        if a["skipped"] or a["over_limit"] or a["available_margin"] < 0:
            wrong.append((f.name, a["_id"], a["skipped"], a["over_limit"], a["available_margin"]))
    if not res["day"] or (k % look and res["final"] != res["day"]):
        continue
    now = datetime.fromisoformat(res["made"])
    now = now if now.tzinfo else at(res["day"], now.strftime("%H:%M"))
    rows = nap(now, last=now - timedelta(minutes=1) if "09:15" <= now.strftime("%H:%M") < "15:30" else None)
    for i in IDS:
        r, say = rows[i], res["accounts"][i]["say"]
        states.setdefault(r["state"], r["reason"])
        mine = [d for d in docs.values() if d["acct"] == i and d["open"]]
        n += 1
        if res["final"] != res["day"] and not "09:15" <= now.strftime("%H:%M") < "15:30":          # the bell has rung, the job has not closed the day yet
            say = ["in trade" if mine else "running", "is closed at the job's next run"]
            r = {**r, "state": say[0]} if r["state"] == "running" else r
        if r["state"] != say[0] or r["open"] != len(mine) or (say[0] == "in trade") != bool(mine) or (say[0] != "error" and say[1] not in r["reason"]):
            check(f"{f.name} {i} state", False, f"{r['state']} instead of {say[0]}, {r['open']} open instead of {len(mine)}: {r['reason']}")
L.persist = persist
print("results", len(FILES), "| rows looked at", n, "| trades", len(seen), "|", {k: v[:170] for k, v in states.items()})
check("every result was taken over once, a second look writes nothing", passes == len(FILES) and not any("taken over once" in x for x in failed), str(passes))
check("trades were made", len(seen) > 5, str(len(seen)))
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("every trade has the job's own size and rupees, none is cut, left out or refused", not wrong, str(wrong[:3]))
check("the account's money on the desk is the job's to the paisa", uneven < .006, f"{uneven:.4f}")
closed_later = [i for i in was_open if i in seen and not seen[i]["open"]]
check("open trades were seen and closed later under the same name", len(closed_later) > 0 or not (SAMPLE or was_open), f"{len(closed_later)} of {len(was_open)}")
check("bought only, inside the session, never overnight", all(d["side"] == 1 and d["exit_date"] == d["date"] and at(d["date"], "09:15").timestamp() < d["entry_t"] <= (d["exit_t"] or 9e12) and (d["exit_t"] or 0) <= at(d["date"], "15:30").timestamp() for d in seen.values()))
by = {i: sorted((d for d in seen.values() if d["acct"] == i), key=lambda d: d["entry_t"]) for i in IDS}
check("one position at a time", all(a["exit_t"] is not None and a["exit_t"] <= b["entry_t"] for x in by.values() for a, b in zip(x, x[1:])))
if SAMPLE:
    check("also when the next one is bought in the second the last one is sold", any(a["exit_t"] == b["entry_t"] for x in by.values() for a, b in zip(x, x[1:])))
# ── the money compounds: each trade is bought with what the ledger says the account has at that moment, never more, and the days add up ──
over, used, exact, chain = [], [], [], []
for i, x in by.items():
    cash = CAPITAL
    for d in x:
        top = min(SHARE.get(i, 1.0), .995) * cash
        lots, most = d["fixed_qty"] / LOT, math.floor(top / (d["unit"] * LOT) + 1e-9)
        over += [(i, d["date"], lots, most)] if lots > most else []
        exact += [lots == most]
        used.append(d["fixed_qty"] * d["unit"] / cash)
        cash = round(cash + d["pnl"], 2)
    a = db.premium_accounts.find_one({"_id": i})
    days = sorted({d["date"] for d in x})
    total = CAPITAL
    for y in days:
        total = round(total + sum(d["pnl"] for d in x if d["date"] == y), 2)
        chain.append(abs(dict(map(tuple, a["curve"]))[y] - total))
    chain.append(abs(a["equity"] - total))
    chain.append(abs(a["return_pct"] - 100 * (total / CAPITAL - 1)) / 10)
print(f"money in a trade: {min(used):.1%} to {max(used):.1%} of the account; as many lots as the money buys in {sum(exact)} of {len(exact)} trades")
check("never more in a trade than the ledger's account has at that moment (75% where the rule says so)", not over, str(over[:3]))
check("the days add up: the ledger's curve and money are the running sum of the job's days", max(chain) < .006, f"{max(chain):.4f}")
two = {i: x for i, x in by.items() if len({d["date"] for d in x}) > 1}
if SAMPLE:
    check("two days: a gain is reinvested, a loss makes the next trade smaller", all(exact) and any(d["fixed_qty"] * d["unit"] > 1.05 * CAPITAL for x in two.values() for d in x[1:]) and any(d["fixed_qty"] * d["unit"] < .7 * CAPITAL * SHARE.get(i, 1) for i, x in two.items() for d in x[1:]), f"{len(two)} accounts")
check("nothing of any other account changed", others() == theirs)
st = db.premium_meta.find_one({"_id": "status"})
check("the page's part is small and names no failed account", len(json.dumps(st["top_grade_4161"])) < 2_000 and st["top_grade_4161"]["failed"] == [], str(st["top_grade_4161"]))
check("the board's totals hold them", st["segments"]["in_options"]["closed"] >= len(seen) and any(x["acct"] in IDS for x in st["segments"]["in_options"]["recent"]))
mine_now = nap(NOON[0], last=NOON[1], everyone=True)
check("the status rows of all other accounts are as before the first result", mine_now == theirs_rows, f"{len(mine_now)} accounts")

# ── a session without news from the job ──
day = RES[-1]["day"]
nxt = (datetime.fromisoformat(day) + timedelta(days=1 if datetime.fromisoformat(day).weekday() < 4 else 3)).date().isoformat()
rows = nap(at(nxt, "09:20"), last=at(nxt, "09:19"))
check("early in the next session: the day before is still shown", {r["state"] for r in rows.values()} == {"armed"}, rows[ID(1)]["reason"])
rows = nap(at(nxt, "10:30"), last=at(nxt, "10:29"))
check("a job that stays away in a session is said", {r["state"] for r in rows.values()} == {"stale"}, rows[ID(1)]["reason"])
rows = nap(at(nxt, "12:30"))
check("a holiday of the exchange is not the job's fault", {r["state"] for r in rows.values()} <= {"no data", "stale"}, rows[ID(1)]["reason"])
h = next((r for r in RES if r["day"] and r["final"] != r["day"]), None) or {**RES[-1], "final": None, "clock": "10:30", "made": f"{day}T10:30:08+05:30"}          # a result from inside a session
sig = T.signal(h, ID(1))
made = datetime.fromisoformat(h["made"])
late = max(made + timedelta(minutes=40), at(h["day"], "09:50"))
check("quotes that stop in a session are said", T.state(sig, late, True)[0] == "stale" and T.state(sig, late, False)[0] == "stale", T.state(sig, late, True)[1])
check("a job that brings news is believed", T.state(sig, made + timedelta(minutes=8), False) == tuple(sig["sit"]), str(sig["sit"]))
check("a day that is not closed yet is said", T.state(sig, at(h["day"], "16:30"), False)[0] == "running", T.state(sig, at(h["day"], "16:30"), False)[1])
check("nothing written yet", T.state({}, at(DAY0, "09:20"), True)[0] == "armed", T.state({}, at(DAY0, "09:20"), True)[1])
# ── the job's own error, and one strategy that fails ──
(HOME / "error.json").write_text(json.dumps({"at": f"{day}T19:00:00+05:30", "error": "OSError: no space"}))
check("an error of the job is taken over", CY._run_r41(db) == {})
rows = nap(at(day, "20:00"))
check("and shown", db.premium_meta.find_one({"_id": "status"})["top_grade_4161"]["error"] == "OSError: no space" and all("could not finish" in r["reason"] for r in rows.values()), rows[ID(1)]["reason"][:200])
(HOME / "error.json").unlink()
res = copy.deepcopy(RES[-1])
res["accounts"][ID(7)].update(say=["error", "Its rule could not be worked out in the last run (ValueError: x)."], error="ValueError: x")
(HOME / "result.json").write_text(json.dumps(res))
check("one failed strategy is taken over with its last good trades", CY._run_r41(db) == {})
rows = nap(at(day, "20:05"))
check("and only its own row says so", rows[ID(7)]["state"] == "error" and {r["state"] for i, r in rows.items() if i != ID(7)} == {"armed"} and db.premium_meta.find_one({"_id": "status"})["top_grade_4161"]["failed"] == [ID(7)])
(HOME / "result.json").write_text(json.dumps(RES[-1]))
check("and the next good result clears it", CY._run_r41(db) == {} and nap(at(day, "20:10"))[ID(7)]["state"] == "armed")
# ── a result that does not know a sealed trade, one from before the start, another account's trade, one without its size, a missing account, a broken file ──
res = copy.deepcopy(RES[-1])
before = sorted((d["_id"], d["pnl"], d["qty"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"], d["qty"]) for d in db.premium_trades.find({})) and others() == theirs      # noqa: E731
i0 = next(i for i in IDS if res["accounts"][i]["docs"])


def refused(change, words):
    """a changed result must be refused as a whole, and nothing may be written"""
    bad = copy.deepcopy(res)
    change(bad["accounts"])
    (HOME / "result.json").write_text(json.dumps(bad))
    e = CY._run_r41(db)
    return set(e) == {f"{i}|{KEY}" for i in IDS} and words in str(e) and same()


check("a result that lost a recorded trade is refused, nothing changes", refused(lambda a: a[i0]["docs"].pop(0), "does not know"))
check("a trade from before the start is refused, nothing changes", refused(lambda a: a[i0]["docs"].append({**a[i0]["docs"][0], "_id": f"{i0}|{KEY}|old|1|1", "date": "2020-01-01", "entry_t": 1, "exit_t": 2}), "before the start"))
check("a trade in the wrong account is refused, nothing changes", refused(lambda a: a[next(i for i in IDS if i != i0)]["docs"].append(dict(a[i0]["docs"][0])), "another account"))
check("a trade without its own size is refused, nothing changes", refused(lambda a: a[i0]["docs"][0].update(fixed_qty=None), "without its size") and refused(lambda a: a[i0]["docs"][0].update(fixed_qty=0), "without its size"))
check("a result without one of the twenty is refused, nothing changes", refused(lambda a: a.pop(ID(20)), "accounts missing"))
(HOME / "result.json").write_text("{")
check("a broken file is an error, not a crash", len(CY._run_r41(db)) == 20 and same())
# ── a day that has left the job's file stays in the ledger ──
bad = copy.deepcopy(res)
if len(bad["days"]) > 1:
    gone = bad["days"][0]
    bad["days"] = bad["days"][1:]
    for i in IDS:
        bad["accounts"][i]["docs"] = [x for x in bad["accounts"][i]["docs"] if x["date"] != gone]
    (HOME / "result.json").write_text(json.dumps(bad))
    check("finished days the job no longer repeats stay as they are", CY._run_r41(db) == {} and same(), gone)
# ── the index pass: its own work and the other sets in the same line are untouched, whatever happens in front of them ──
ran, called = [], []
THEIRS = [x for x in CY.run_index_and_shares.__code__.co_names if x.startswith("_run_") and x != "_run_r41"]          # they read market data of their own: here only asked whether they are still called
for x in THEIRS:
    setattr(CY, x, lambda *a, name=x: called.append(name) or ({f"{name}|z": "theirs"} if len(ran) == 0 else {}))
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
(HOME / "result.json").write_text("{")
info = CY.GROUPS["index"](db, at(day, "11:00"))
check("the index pass runs behind a broken result, with all errors told", len(ran) == 1 and info["trades"] == 5 and set(info["errors"]) == {"x"} | {f"{i}|{KEY}" for i in IDS} | {f"{x}|z" for x in THEIRS} and same(), str(sorted(called)))
check("the other sets in front of the index pass are still called", {"_run_stocks_top", "_run_ns50", "_run_cupid", "_run_strongest"} <= set(called) and sorted(called) == sorted(THEIRS))
(HOME / "result.json").write_text(json.dumps(RES[-1]))
info = CY.GROUPS["index"](db, at(day, "11:05"))
check("and it is unchanged when there is nothing to tell", len(ran) == 2 and info == {"trades": 5, "errors": {"x": "y"}, "optchain_to": None} and same())
for i in sorted(two or by, key=lambda i: -len(by[i]))[:2]:
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "return_pct", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "available_margin", "skipped", "over_limit")}, a["curve"])
won = [sum(d["pnl"] for d in x if d["date"] == y) for x in by.values() for y in sorted({d["date"] for d in x})]
print(f"{len(won)} strategy days with trades, won {sum(x > 0 for x in won)}, all together Rs {sum(won):,.2f}")
shutil.rmtree(TMP, ignore_errors=True)
print(f"{checks} checks, {len(failed)} failed", failed or "")
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
