"""NIFTY Scalps, the rounds after 270 (nifty_scalps_rounds.py) through the desk's own plumbing: the results their job wrote during several recorded sessions,
one after the other, the way the desk meets them, into a throwaway in-memory database:
    NSR_TEST_RESULTS=<folder with result_<day>_<hhmm>.json> python test_nifty_scalps_rounds.py
A round that does not exist (999, two accounts, from the second day on) is added here: it shows that a later round joins with a start of its own and that a
fault of one round stops no other. Needs mongomock. Paper only: nothing here touches the real ledger."""
import copy
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

SRC = os.getenv("NSR_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: NSR_TEST_RESULTS is not set")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
import nifty_scalps_rounds_rows as ROWS  # noqa: E402

FILES = sorted(Path(SRC).glob("result_*.json"))
RES = [json.loads(f.read_text(encoding="utf-8")) for f in FILES]
DAYS = sorted({d for r in RES for d in r["days"]})
DAY0, DAY1 = DAYS[0], DAYS[1]
KNOWN = {i for r in RES for i in r["accounts"]}
REAL = tuple((n, f"{DAY0}T03:45:00+00:00", rows) for n, _s, rows in ROWS.SETS)
assert all(r[0] in KNOWN for _n, _s, rows in REAL for r in rows), "these results are not from a trial of all the rounds"
A, B = (REAL[0][2][k][0] for k in (0, 1))                              # the two whose trades the invented round copies
COPY = {"NS999-01": A, "NS999-02": B}
ROWS.SETS = REAL + ((999, f"{DAY1}T03:45:00+00:00", tuple((i, *REAL[0][2][k][1:6], COPY[i]) for k, i in enumerate(COPY))),)
for r in RES:
    for i, j in COPY.items():
        a = r["accounts"][j]
        docs = [{**x, "acct": i, "_id": x["_id"].replace(j, i, 1)} for x in a["docs"] if x["date"] >= DAY1]
        r["accounts"][i] = {"docs": docs, "say": a["say"] if r["day"] and r["day"] >= DAY1 else ["armed", "Ready for its first session."], "error": None}
TMP = Path(tempfile.mkdtemp(prefix="premium_nsr_"))
os.environ.pop("PREMIUM_NSR_START", None)
os.environ["PREMIUM_DATA_DIR"] = str(TMP)
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import nifty_scalps_rounds as T  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


KEY, NAME = T.MARKET, T.NAME
IDS = tuple(T.ROUND)
OF = {n: tuple(r[0] for r in rows) for n, _s, rows in ROWS.SETS}                          # round -> its accounts
acc = {i: C.BY_ID[i] for i in IDS}
for n, _s, rows in REAL:
    check(f"round {n}: twenty accounts with a source of their own on the shared market key", OF[n] == tuple(f"NS{n}-{k:02d}" for k in range(1, 21)) == tuple(a.id for a in C.ACCOUNTS if a.source == f"nifty_scalps{n}")
          and all([tuple(b) for b in acc[i].books] == [(KEY, f"R{n}")] for i in OF[n]))
    check(f"round {n}: twenty different strategies of the sixty", len({r[1] for r in rows}) == 20 and {r[1] for r in rows} <= {a.id for a in C.ACCOUNTS if a.source == C.NSC})
    check(f"round {n}: each account says how much of its money a trade uses, and which older account it copies", all(r[4] in (50, 75, 100) and f"{r[4]}% of the money" in acc[r[0]].channel and (not r[6] or r[6] in C.BY_ID and r[6] in acc[r[0]].channel) for r in rows))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("the sixty originals are untouched", sum(a.source == C.NSC and [tuple(b) for b in a.books] == [("NIFTY_OPT", "V0")] for a in C.ACCOUNTS) == 60)
for name, source, book, many in (("50", C.NS50, ("NIFTY_S50", "R50"), 60), ("100", C.NS100, ("NIFTY_S100", "R100"), 10), ("270", C.NS270, ("NIFTY_S270", "R270"), 20)):
    old = [a for a in C.ACCOUNTS if a.source == source]
    check(f"the accounts of round {name} are untouched", len(old) >= many and all([tuple(b) for b in a.books] == [book] for a in old))
SHARE = {r[0]: r[4] for _n, _s, rows in ROWS.SETS for r in rows}
at = lambda day, hhmm: datetime.fromisoformat(f"{day}T{hhmm}:00+05:30")      # noqa: E731
check("Rs 1 lakh each, every round from its own start", all(C.ACCOUNT_CAPITAL.get(i) == 100_000 and SG._start_of(KEY, a) == at(DAY1 if i in COPY else DAY0, "09:15") for i, a in acc.items()))
check("in rupees, no borrowing, no 5x", C.MONEY[KEY].ccy == "INR" and C.MONEY[KEY].margin == 1.0 and not L._equity_intraday(KEY) and L._leverage(KEY) == 1.0)
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in(C.NSR)} == set(IDS)
      and not any(a.id in IDS for g in ("live", "index", "stocks", "global", "daily", "options") for a, _mk, _v in C.books_in(g)))
check("shown under Options & F&O, on the feed of the recorded chain", SG.SEGMENT[KEY] == "in_options" and SG.FEED_OF[KEY] == "NIFTY_OPT" and KEY in C.LABEL)
check("the index pass is the one before it, with these in front", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})

db = mongomock.MongoClient().db
HOME = T.folder(S.DATA)
check("no result yet: nothing happens", CY._run_nsr(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
# an original's trade on the same contract: it must not be touched
db.premium_trades.insert_one({"_id": "NSC-38|NIFTY_OPT|x|1|1", "acct": "NSC-38", "book": "NSC-38|NIFTY_OPT", "mkt": "NIFTY_OPT", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 65})
stamp = [10**9]


def give(res):
    """the job writes a result"""
    (HOME / "result.json").write_text(res if isinstance(res, str) else json.dumps(res))
    stamp[0] += 10**9
    os.utime(HOME / "result.json", ns=(stamp[0], stamp[0]))


def nap(now, group="index", last=None):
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
    return {i: db.premium_meta.find_one({"_id": "status"})["books"][i][0] for i in IDS}


rows = nap(at(DAY0, "09:00"))
check("before the start every row says when it starts", {r["state"] for r in rows.values()} == {"waiting"} and all("09:15" in r["reason"] for r in rows.values()) and rows["NS999-01"]["reason"] != rows[A]["reason"], rows[A]["reason"] + " | " + rows["NS999-01"]["reason"])
seen, moved, states, n, uneven = {}, [], {}, 0, 0.0
for f, res in zip(FILES, RES):
    give(res)
    err = CY._run_nsr(db)
    if err or CY._run_nsr(db):
        check(f"{f.name} taken over", False, str(err)[:200])
    docs = {d["_id"]: d for d in db.premium_trades.find({"mkt": KEY})}
    if any(len(bson.encode(d)) > 4000 for d in docs.values()):
        check("a trade fits the ledger", False)
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or new["entry"] != d["entry"] or new["entry_t"] != d["entry_t"] or (not d["open"] and (new["exit"] != d["exit"] or new["pnl"] != d["pnl"])):
            moved.append((f.name, i))
    seen = docs
    if res["day"] and res["final"] == res["day"]:
        check(f"{res['day']}: everything closed and sealed", all(d["sealed"] and not d["open"] for d in docs.values()))
    for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):                              # the desk's money is the job's own, to the rupee
        own = [x for x in docs.values() if x["acct"] == a["_id"]]
        mine = sum(x["qty"] * x["r_net"] * x["unit"] for x in own)
        uneven = max(uneven, abs(a["equity"] - 100_000 - mine))
        if any(d["skip"] or d["over_limit"] or d["paper_qty"] or d["qty"] % 65 or not 65 <= d["qty"] <= 1755 for d in own):
            check("every line is whole lots, 27 at most, and none is left out", False, a["_id"])
        spent = max([sum(x["entry"] * x["qty"] for x in own if x["entry_t"] == d["entry_t"]) for d in own] or [0])
        if spent > 1.001 * max(SHARE[a["_id"]] * 1_000, 65 * max([x["entry"] for x in own] or [0])):
            check("no trade costs more than its share of Rs 1 lakh", False, f"{a['_id']} {spent:.0f}")
    if not res["day"]:
        continue
    now = datetime.fromisoformat(res["made"])
    now = now if now.tzinfo else at(res["day"], now.strftime("%H:%M"))
    rows = nap(now, last=now - timedelta(minutes=1) if "09:15" <= now.strftime("%H:%M") < "15:30" else None)
    for i in IDS:
        r = rows[i]
        states.setdefault(r["state"], r["reason"])
        mine = [d for d in docs.values() if d["acct"] == i and d["open"]]
        today = res["day"] == now.date().isoformat()
        want = "waiting" if now < SG._start_of(KEY, acc[i]) else "in trade" if mine else "armed" if res["final"] == res["day"] else "running"
        n += 1
        if (today or res["final"] == res["day"]) and (r["state"] != want or r["open"] != len(mine)) and not (r["state"] in ("stale", "no data") and not today):
            check(f"{f.name} {i} state", False, f"{r['state']} instead of {want}: {r['reason']}")
print("results", len(FILES), "| rows looked at", n, "| trades", len(seen), "|", {k: v[:200] for k, v in states.items()})
check("trades were made", len(seen) > 5)
check("trades on every day of the results", {d["date"] for d in seen.values()} == set(DAYS))
check("the later round has no trade from before its own start, and the same ones after it", {d["date"] for d in seen.values() if d["acct"] in COPY} <= set(DAYS[1:])
      and all(sorted((x["entry_t"], x["pnl"]) for x in seen.values() if x["acct"] == i) == sorted((x["entry_t"], x["pnl"]) for x in seen.values() if x["acct"] == j and x["date"] >= DAY1) for i, j in COPY.items()))
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("the account's money on the desk is the job's to the rupee", uneven < 1.0, f"{uneven:.4f}")
check("the original's trade is still there", db.premium_trades.count_documents({"_id": "NSC-38|NIFTY_OPT|x|1|1"}) == 1)
st = db.premium_meta.find_one({"_id": "status"})
check("the page's part is small and names no failed account", len(json.dumps(st[NAME])) < 2_000 and st[NAME]["failed"] == [], str(st[NAME]))
check("bought only, inside the session, never overnight", all(d["side"] == 1 and d["exit_date"] == d["date"] and at(d["date"], "09:15").timestamp() < d["entry_t"] <= (d["exit_t"] or 9e12) and (d["exit_t"] or 0) <= at(d["date"], "15:30").timestamp() for d in seen.values()))
check("one position at a time, in two halves at most", all(sum(d["entry_t"] <= t < (d["exit_t"] or 9e12) for d in seen.values() if d["acct"] == i) <= 2 for i in IDS for t in {d["entry_t"] for d in seen.values() if d["acct"] == i}))
check("the board's totals hold them", st["segments"]["in_options"]["closed"] >= len(seen) and any(x["acct"] in IDS for x in st["segments"]["in_options"]["recent"]))

# ── a session without news from the job ──
day = RES[-1]["day"]
nxt = (datetime.fromisoformat(day) + timedelta(days=1 if datetime.fromisoformat(day).weekday() < 4 else 3)).date().isoformat()
rows = nap(at(nxt, "09:20"), last=at(nxt, "09:19"))
check("early in the next session: the day before is still shown", {r["state"] for r in rows.values()} == {"armed"}, rows[A]["reason"])
rows = nap(at(nxt, "10:30"), last=at(nxt, "10:29"))
check("a job that stays away in a session is said", {r["state"] for r in rows.values()} == {"stale"}, rows[A]["reason"])
rows = nap(at(nxt, "12:30"))
check("a holiday of the exchange is not the job's fault", {r["state"] for r in rows.values()} <= {"no data", "stale"}, rows[A]["reason"])
h = next(r for r in RES if r["day"] and r["final"] != r["day"])
sig = T.signal(h, A)
made = datetime.fromisoformat(h["made"])
late = max(made + timedelta(minutes=40), at(h["day"], "09:50"))
check("quotes that stop in a session are said", T.state(sig, late, True)[0] == "stale" and T.state(sig, late, False)[0] == "stale", T.state(sig, late, True)[1])
check("a job that brings news is believed", T.state(sig, made + timedelta(minutes=8), False) == tuple(sig["sit"]), str(sig["sit"]))
check("a day that is not closed yet is said", T.state(sig, at(h["day"], "16:30"), False)[0] == "running", T.state(sig, at(h["day"], "16:30"), False)[1])
check("nothing written yet", T.state({}, at(DAY0, "09:20"), True)[0] == "armed", T.state({}, at(DAY0, "09:20"), True)[1])
# ── the job's own error, and one strategy that fails ──
(HOME / "error.json").write_text(json.dumps({"at": f"{day}T19:00:00+05:30", "error": "OSError: no space"}))
check("an error of the job is taken over", CY._run_nsr(db) == {})
rows = nap(at(day, "20:00"))
check("and shown", db.premium_meta.find_one({"_id": "status"})[NAME]["error"] == "OSError: no space" and all("could not finish" in r["reason"] for r in rows.values()), rows[A]["reason"][:200])
(HOME / "error.json").unlink()
res = copy.deepcopy(RES[-1])
res["accounts"][B].update(say=["error", "Its rule could not be worked out in the last run (ValueError: x)."], error="ValueError: x")
give(res)
check("one failed strategy is taken over with its last good trades", CY._run_nsr(db) == {})
rows = nap(at(day, "20:05"))
check("and only its own row says so", rows[B]["state"] == "error" and {r["state"] for i, r in rows.items() if i != B} == {"armed"} and db.premium_meta.find_one({"_id": "status"})[NAME]["failed"] == [B])
give(RES[-1])
CY._run_nsr(db)
# ── a result that does not know a sealed trade, one from before the start, another account's trade, a broken file: only that round is refused ──
res = copy.deepcopy(RES[-1])
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))      # noqa: E731
FIRST = next(k for k, v in OF.items() if A in v)
i0 = next(i for i in OF[FIRST] if res["accounts"][i]["docs"])
only = lambda err, k: set(err) == {f"{i}|{KEY}" for i in OF[k]}      # noqa: E731
bad = copy.deepcopy(res)
bad["accounts"][i0]["docs"].pop(0)
give(bad)
err = CY._run_nsr(db)
check("a result that lost a recorded trade is refused for its round, nothing changes", only(err, FIRST) and same(), str(err)[:140])
bad = copy.deepcopy(res)
x = {**bad["accounts"][A]["docs"][-1], "_id": f"NS999-01|{KEY}|new|2|1", "acct": "NS999-01", "entry_t": bad["accounts"][A]["docs"][-1]["entry_t"] + 1}
bad["accounts"]["NS999-01"]["docs"].append(x)
bad["accounts"][i0]["docs"].pop(0)
give(bad)
err = CY._run_nsr(db)
check("and the other round goes on: its new trade is written", only(err, FIRST) and db.premium_trades.count_documents({"_id": x["_id"]}) == 1)
check("a result with an error is tried again at the next pass", only(CY._run_nsr(db), FIRST))
db.premium_trades.delete_one({"_id": x["_id"]})
bad = copy.deepcopy(res)
bad["accounts"][i0]["docs"].append({**bad["accounts"][i0]["docs"][0], "_id": f"{i0}|{KEY}|old|1|1", "date": "2020-01-01", "entry_t": 1, "exit_t": 2})
give(bad)
err = CY._run_nsr(db)
check("a trade from before the start is refused, nothing changes", "before the start" in str(err) and only(err, FIRST) and same())
bad = copy.deepcopy(res)
bad["accounts"].pop("NS999-02")
give(bad)
err = CY._run_nsr(db)
check("a round whose accounts are missing in the result is refused, the others go on", "missing" in str(err) and only(err, 999) and same(), str(err)[:120])
bad = copy.deepcopy(res)
bad["accounts"][next(i for i in OF[FIRST] if i != i0)]["docs"].append(dict(bad["accounts"][i0]["docs"][0]))
give(bad)
err = CY._run_nsr(db)
check("a trade in the wrong account is refused, nothing changes", "another account" in str(err) and only(err, FIRST) and same())
give("{")
check("a broken file is an error, not a crash", len(CY._run_nsr(db)) == len(IDS) and same())
# ── a day that has left the job's file stays in the ledger ──
bad = copy.deepcopy(res)
gone = bad["days"][0]
bad["days"] = bad["days"][1:]
for i in IDS:
    bad["accounts"][i]["docs"] = [x for x in bad["accounts"][i]["docs"] if x["date"] != gone]
give(bad)
check("finished days the job no longer repeats stay as they are", CY._run_nsr(db) == {} and same(), gone)
# ── the index pass: its own work is untouched, whatever happens in front of it ──
ran = []
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
CY._run_cupid = lambda _db, _now: {}                                  # the five Cupid strategies trade on these days themselves (since 28 Dec 2026): their own test looks after them
give("{")
info = CY.GROUPS["index"](db, at(day, "11:00"))
check("the index pass runs behind a broken result, with both errors told", len(ran) == 1 and info["trades"] == 5 and info["errors"]["x"] == "y" and f"{A}|{KEY}" in info["errors"])
real, L.set_signature = L.set_signature, lambda *_a: (_ for _ in ()).throw(RuntimeError("the database went away"))
give(RES[-1])
info = CY.GROUPS["index"](db, at(day, "11:03"))
check("and behind a database that goes away in the middle", len(ran) == 2 and "went away" in str(info["errors"].get(f"{A}|{KEY}")) and same())
L.set_signature = real
info = CY.GROUPS["index"](db, at(day, "11:05"))
check("and unchanged when there is nothing to tell", len(ran) == 3 and info == {"trades": 5, "errors": {"x": "y"}, "optchain_to": None} and same())
for i in (OF[FIRST][0], OF[FIRST][-1], "NS999-01"):
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped", "over_limit")})
won = [sum(d["qty"] * d["r_net"] * d["unit"] for d in seen.values() if d["acct"] == i and d["date"] == x) for i in IDS if i not in COPY for x in DAYS]
print(f"{len(won)} strategy days, won {sum(x > 0 for x in won)}, all together Rs {sum(won):,.0f}")
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
