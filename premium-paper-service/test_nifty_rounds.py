"""Rounds 1000 and 1900 of the NIFTY option search (catalog.R1000 and R1900, nifty_rounds.py) through the desk's own plumbing: the results its job wrote during two
recorded sessions, one after the other, the way the desk meets them, into a throwaway in-memory database:
    NR_TEST_RESULTS=<folder with result_<day>_<hhmm>.json> python test_nifty_rounds.py
Needs mongomock. Paper only: nothing here touches the real ledger."""
import copy
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

SRC = os.getenv("NR_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: NR_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
RES = [json.loads(f.read_text(encoding="utf-8")) for f in FILES]
DAY0 = min(d for r in RES for d in r["days"])
DAY1 = min(d for r in RES for d in r["days"] if d > DAY0)
TMP = Path(tempfile.mkdtemp(prefix="premium_rounds_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_NR_START=f"{DAY0}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import nifty_rounds as T  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok, STEP = True, int(os.getenv("NR_TEST_STEP", "5"))


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS, KEY = T.IDS, T.MARKET
acc = [a for a in C.ACCOUNTS if a.source in T.SOURCES]
check("forty accounts on their own market key", tuple(a.id for a in acc) == IDS == tuple(f"R{r}-{k:02d}" for r in (1000, 1900) for k in range(1, 21))
      and all([tuple(b) for b in a.books] == [(KEY, a.id[:5])] and a.id.startswith(T.SOURCES[a.source]) for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("Top 10 NIFTY Strategies are untouched", sum(a.source == C.R2K and [mk for mk, _v in a.books] == ["NIFTY_OPT"] and C.ACCOUNT_CAPITAL[a.id] == 50_000 for a in C.ACCOUNTS) == 10)
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 and SG._start_of(KEY, a).timestamp() == S.NR_START_T for a in acc))
check("in rupees, no borrowing, no 5x", C.MONEY[KEY].ccy == "INR" and C.MONEY[KEY].margin == 1.0 and not L._equity_intraday(KEY) and L._leverage(KEY) == 1.0)
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in(T.GROUP)} == set(IDS)
      and not any(a.id in IDS for g in ("live", "index", "stocks", "global", "daily", "options") for a, _mk, _v in C.books_in(g)))
check("shown under Options & F&O, on the feed of the recorded chain", SG.SEGMENT[KEY] == "in_options" and SG.FEED_OF[KEY] == "NIFTY_OPT" and KEY in C.LABEL)
check("the index pass is the one before it, with these in front", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})

db = mongomock.MongoClient().db
HOME = T.folder(S.DATA)
check("no result yet: nothing happens", CY._run_rounds(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
# a trade of Top 10 NIFTY Strategies on the same contract: it must not be touched
db.premium_trades.insert_one({"_id": "R2K-01|NIFTY_OPT|x|1|1", "acct": "R2K-01", "book": "R2K-01|NIFTY_OPT", "mkt": "NIFTY_OPT", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 65})


def at(day, hhmm):
    return datetime.fromisoformat(f"{day}T{hhmm}:00+05:30")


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
check("before the start every row says when it starts", {r["state"] for r in rows.values()} == {"waiting"} and "09:15" in rows["R1000-01"]["reason"], rows["R1000-01"]["reason"])
seen, moved, states, n, uneven = {}, [], {}, 0, 0.0
for k, (f, res) in enumerate(zip(FILES, RES)):
    shutil.copy(f, HOME / "result.json")
    os.utime(HOME / "result.json", ns=((k + 1) * 10**9, (k + 1) * 10**9))
    err = CY._run_rounds(db)
    if err or CY._run_rounds(db):
        check(f"{f.name} taken over", False, str(err)[:200])
    docs = {d["_id"]: d for d in db.premium_trades.find({"mkt": KEY})}
    if any(len(bson.encode(d)) > 4000 for d in docs.values()):
        check("a trade fits the ledger", False)
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or new["entry"] != d["entry"] or new["entry_t"] != d["entry_t"] or new["qty"] != d["qty"] or (not d["open"] and (new["exit"] != d["exit"] or new["pnl"] != d["pnl"])):
            moved.append((f.name, i))
    seen = docs
    if res["day"] and res["final"] == res["day"]:
        check(f"{res['day']}: everything closed and sealed", all(d["sealed"] and not d["open"] for d in docs.values()))
    for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):                              # the desk's money is the job's own, to the rupee
        mine = sum(x["fixed_qty"] * x["r_net"] * x["unit"] for x in docs.values() if x["acct"] == a["_id"])
        uneven = max(uneven, abs(a["equity"] - 1_000_000 - mine))
        if any(d["skip"] or d["qty"] != d["fixed_qty"] or d["qty"] % 65 for d in docs.values() if d["acct"] == a["_id"]):
            check("every line has the job's own size in whole lots and none is left out", False, a["_id"])
    if not res["day"] or (k % STEP and res["final"] != res["day"]):          # the rows of the whole desk take a while: not after every result
        continue
    now = datetime.fromisoformat(res["made"])
    now = now if now.tzinfo else at(res["day"], now.strftime("%H:%M"))
    rows = nap(now, last=now - timedelta(minutes=1) if "09:15" <= now.strftime("%H:%M") < "15:30" else None)
    for i in IDS:
        r = rows[i]
        states.setdefault(r["state"], r["reason"])
        mine = [d for d in docs.values() if d["acct"] == i and d["open"]]
        today = res["day"] == now.date().isoformat()
        want = {"in trade"} if mine else {"armed"} if res["final"] == res["day"] else {"running", "armed"}      # armed in a session: its rules leave the day out
        n += 1
        if (today or res["final"] == res["day"]) and (r["state"] not in want or r["open"] != len(mine)) and not (r["state"] in ("stale", "no data") and not today):
            check(f"{f.name} {i} state", False, f"{r['state']} instead of {want}: {r['reason']}")
print("results", len(FILES), "| rows looked at", n, "| trades", len(seen), "|", {k: v[:200] for k, v in states.items()})
check("trades were made on both days, in both lists", len(seen) > 20 and {(d["date"], d["variant"]) for d in seen.values()} == {(d, v) for d in (DAY0, DAY1) for v in ("R1000", "R1900")}, str(len(seen)))
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("the account's money on the desk is the job's to the rupee", uneven < 1.0, f"{uneven:.4f}")
use = [d["entry"] * d["qty"] / (1_000_000 + sum(x["pnl"] for x in seen.values() if x["acct"] == d["acct"] and x["exit_t"] <= d["entry_t"])) for d in seen.values()]
check("never more bought than the account had right before", max(use) <= 1.0, f"{100 * min(use):.1f}% to {100 * max(use):.1f}% of the account in a trade")
check("the other strategy's trade is still there", db.premium_trades.count_documents({"_id": "R2K-01|NIFTY_OPT|x|1|1", "open": True}) == 1)
st = db.premium_meta.find_one({"_id": "status"})
check("the page's part is small and names no failed account", len(json.dumps(st[T.GROUP])) < 2_000 and st[T.GROUP]["failed"] == [], str(st[T.GROUP]))
check("bought only, inside the session, never overnight", all(d["side"] == 1 and d["exit_date"] == d["date"] and at(d["date"], "09:15").timestamp() < d["entry_t"] <= (d["exit_t"] or 9e12) and (d["exit_t"] or 0) <= at(d["date"], "15:30").timestamp() for d in seen.values()))
check("one position at a time", all(sum(d["entry_t"] <= t < (d["exit_t"] or 9e12) for d in seen.values() if d["acct"] == i) <= 1 for i in IDS for t in {d["entry_t"] for d in seen.values() if d["acct"] == i}))
name = {a.id: a.name for a in acc}
both = {a: b for a in IDS[:20] for b in IDS[20:] if name[a] == name[b]}
key = lambda i: sorted((d["sym"], d["entry_t"], d["exit_t"], d["entry"], d["exit"], d["qty"]) for d in seen.values() if d["acct"] == i)      # noqa: E731
check("the ten strategies in both lists make the same trades in both", len(both) == 10 and all(key(a) == key(b) for a, b in both.items()), str(both))
check("thirty different strategies, each with words of its own", len(set(name.values())) == 30)
check("the board's totals hold them", st["segments"]["in_options"]["closed"] >= len(seen) and any(x["acct"].startswith(("R1000-", "R1900-")) for x in st["segments"]["in_options"]["recent"]))

# ── a session without news from the job ──
day = RES[-1]["day"]
nxt = (datetime.fromisoformat(day) + timedelta(days=1 if datetime.fromisoformat(day).weekday() < 4 else 3)).date().isoformat()
rows = nap(at(nxt, "09:20"), last=at(nxt, "09:19"))
check("early in the next session: the day before is still shown", {r["state"] for r in rows.values()} == {"armed"}, rows["R1000-01"]["reason"])
rows = nap(at(nxt, "10:30"), last=at(nxt, "10:29"))
check("a job that stays away in a session is said", {r["state"] for r in rows.values()} == {"stale"}, rows["R1000-01"]["reason"])
rows = nap(at(nxt, "12:30"))
check("a holiday of the exchange is not the job's fault", {r["state"] for r in rows.values()} <= {"no data", "stale"}, rows["R1000-01"]["reason"])
h = next(r for r in RES if r["day"] and r["final"] != r["day"])
sig = T.signal(h, "R1000-01")
made = datetime.fromisoformat(h["made"])
late = max(made + timedelta(minutes=40), at(h["day"], "09:50"))
check("quotes that stop in a session are said", T.state(sig, late, True)[0] == "stale" and T.state(sig, late, False)[0] == "stale", T.state(sig, late, True)[1])
check("a job that brings news is believed", T.state(sig, made + timedelta(minutes=8), False) == tuple(sig["sit"]), str(sig["sit"]))
check("a day that is not closed yet is said", T.state(sig, at(h["day"], "16:30"), False)[0] == "running", T.state(sig, at(h["day"], "16:30"), False)[1])
check("nothing written yet", T.state({}, at(DAY0, "09:20"), True)[0] == "armed", T.state({}, at(DAY0, "09:20"), True)[1])
# ── the job's own error, and one strategy that fails ──
(HOME / "error.json").write_text(json.dumps({"at": f"{day}T19:00:00+05:30", "error": "OSError: no space"}))
check("an error of the job is taken over", CY._run_rounds(db) == {})
rows = nap(at(day, "20:00"))
check("and shown", db.premium_meta.find_one({"_id": "status"})[T.GROUP]["error"] == "OSError: no space" and all("could not finish" in r["reason"] for r in rows.values()), rows["R1000-01"]["reason"][:200])
(HOME / "error.json").unlink()
res = copy.deepcopy(RES[-1])
res["accounts"]["R1900-07"].update(say=["error", "Its rule could not be worked out in the last run (ValueError: x)."], error="ValueError: x")
(HOME / "result.json").write_text(json.dumps(res))
check("one failed strategy is taken over with its last good trades", CY._run_rounds(db) == {})
rows = nap(at(day, "20:05"))
check("and only its own row says so", rows["R1900-07"]["state"] == "error" and {r["state"] for i, r in rows.items() if i != "R1900-07"} == {"armed"} and db.premium_meta.find_one({"_id": "status"})[T.GROUP]["failed"] == ["R1900-07"])
(HOME / "result.json").write_text(json.dumps(RES[-1]))
CY._run_rounds(db)
# ── a result that does not know a sealed trade, one from before the start, another account's trade, a broken file ──
res = copy.deepcopy(RES[-1])
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))      # noqa: E731
i0 = next(i for i in IDS if res["accounts"][i]["docs"])
bad = copy.deepcopy(res)
bad["accounts"][i0]["docs"].pop(0)
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_rounds(db)
check("a result that lost a recorded trade is refused, nothing changes", set(err) == {f"{i}|{KEY}" for i in IDS} and same(), str(err)[:140])
bad = copy.deepcopy(res)
bad["accounts"][i0]["docs"].append({**bad["accounts"][i0]["docs"][0], "_id": f"{i0}|{KEY}|old|1|1", "date": "2020-01-01", "entry_t": 1, "exit_t": 2})
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_rounds(db)
check("a trade from before the start is refused, nothing changes", "before the start" in str(err) and same())
bad = copy.deepcopy(res)
bad["accounts"].pop("R1900-20")
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_rounds(db)
check("a result without one of the forty is refused, nothing changes", "missing" in str(err) and len(err) == 40 and same(), str(err)[:120])
bad = copy.deepcopy(res)
bad["accounts"][next(i for i in IDS if i != i0)]["docs"].append(dict(bad["accounts"][i0]["docs"][0]))
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_rounds(db)
check("a trade in the wrong account is refused, nothing changes", "another account" in str(err) and same())
(HOME / "result.json").write_text("{")
check("a broken file is an error, not a crash", len(CY._run_rounds(db)) == 40 and same())
# ── a day that has left the job's file stays in the ledger ──
bad = copy.deepcopy(res)
gone = bad["days"][0]
bad["days"] = bad["days"][1:]
for i in IDS:
    bad["accounts"][i]["docs"] = [x for x in bad["accounts"][i]["docs"] if x["date"] != gone]
(HOME / "result.json").write_text(json.dumps(bad))
check("finished days the job no longer repeats stay as they are", CY._run_rounds(db) == {} and same(), gone)
# ── the index pass: its own work is untouched, whatever happens in front of it ──
ran = []
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
(HOME / "result.json").write_text("{")
info = CY.GROUPS["index"](db, at(day, "11:00"))
check("the index pass runs behind a broken result, with both errors told", len(ran) == 1 and info["trades"] == 5 and info["errors"]["x"] == "y" and f"R1000-01|{KEY}" in info["errors"])
(HOME / "result.json").write_text(json.dumps(RES[-1]))
info = CY.GROUPS["index"](db, at(day, "11:05"))
check("and unchanged when there is nothing to tell", len(ran) == 2 and info["trades"] == 5 and info["errors"]["x"] == "y" and not any(KEY in k for k in info["errors"]) and same())
for i in ("R1000-01", "R1000-20", "R1900-20"):
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped", "over_limit")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
