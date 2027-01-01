"""The last 14 NIFTY option strategies from YouTube videos (catalog.NVR, nifty_rest.py) through the desk's own plumbing: the results its job wrote during recorded
sessions, one after the other, the way the desk meets them, into a throwaway in-memory database:
    NVR_TEST_RESULTS=<folder with result_<day>_<hhmm>.json, written by nifty_rest_job/test_live.py> python test_nifty_rest.py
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

SRC = os.getenv("NVR_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: NVR_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
RES = [json.loads(f.read_text(encoding="utf-8")) for f in FILES]
DAYS = sorted({r["day"] for r in RES if r["day"]})
TMP = Path(tempfile.mkdtemp(prefix="premium_rest_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_NVR_START=f"{DAYS[0]}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import nifty_rest as T  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok, STEP = True, int(os.getenv("NVR_TEST_STEP", "5"))


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS, KEY = T.IDS, T.MARKET
acc = [a for a in C.ACCOUNTS if a.source == C.NVR]
check("fourteen accounts on their own market keys, thirteen buy and one sells", tuple(a.id for a in acc) == IDS and len(IDS) == 14 and sorted(KEY.values()).count("NIFTY_NVR") == 13
      and all([tuple(b) for b in a.books] == [(KEY[a.id], "V0")] for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
nv = [a for a in C.ACCOUNTS if a.source == C.NV]
check("the strategies of the same study that were there before are untouched", len(nv) >= 72 and {mk for a in nv for mk, _v in a.books} == {"NIFTY_OPT", "NIFTY_OPTS"}
      and {a.id for a in nv} == {a.id for a, _mk, _v in C.books_in("index") if a.source == C.NV}, str(len(nv)))
import nifty_videos_more as NM  # noqa: E402

check("none of the fourteen is one of them", not {i[3:] for i in IDS} & {r.sid for r in NM.RULES}, str(len(NM.RULES)))
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 and SG._start_of(KEY[a.id], a).timestamp() == S.NVR_START_T for a in acc))
check("in rupees, no borrowing, no 5x", all(C.MONEY[k].ccy == "INR" and C.MONEY[k].lot == 65 and not L._equity_intraday(k) and L._leverage(k) == 1.0 for k in set(KEY.values())))
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in(T.GROUP)} == set(IDS)
      and not any(a.id in IDS for g in ("live", "index", "stocks", "global", "daily", "options") for a, _mk, _v in C.books_in(g)))
check("shown under Options & F&O, on the feed of the recorded chain", all(SG.SEGMENT[k] == "in_options" and SG.FEED_OF[k] == "NIFTY_OPT" and k in C.LABEL for k in set(KEY.values())))
check("the index pass is the one before it, with these behind it", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})
check("every rule in words of its own, naming its channel", len({a.name for a in acc}) == 14 and all(len(a.name) > 60 and "(YouTube)" in a.channel for a in acc))

db = mongomock.MongoClient().db
HOME = T.folder(S.DATA)
check("no result yet: nothing happens", CY._run_rest(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
# a trade of another strategy of that study on the same contract: it must not be touched
db.premium_trades.insert_one({"_id": "NV-088-1|NIFTY_OPT|x|1|1", "acct": "NV-088-1", "book": "NV-088-1|NIFTY_OPT", "mkt": "NIFTY_OPT", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 65})
MINE = {"mkt": {"$in": sorted(set(KEY.values()))}}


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


def put(res, k=0):
    (HOME / "result.json").write_text(json.dumps(res) if isinstance(res, dict) else res)
    if k:
        os.utime(HOME / "result.json", ns=(k * 10**9, k * 10**9))


rows = nap(at(DAYS[0], "09:00"))
check("before the start every row says when it starts", {r["state"] for r in rows.values()} == {"waiting"} and "09:15" in rows["NV-007-1"]["reason"], rows["NV-007-1"]["reason"])
seen, moved, states, n, uneven, lots = {}, [], {}, 0, 0.0, {}
for k, (f, res) in enumerate(zip(FILES, RES)):
    shutil.copy(f, HOME / "result.json")
    os.utime(HOME / "result.json", ns=((k + 1) * 10**9, (k + 1) * 10**9))
    err = CY._run_rest(db)
    if err or CY._run_rest(db):
        check(f"{f.name} taken over", False, str(err)[:200])
    docs = {d["_id"]: d for d in db.premium_trades.find(MINE)}
    if any(len(bson.encode(d)) > 4000 for d in docs.values()):
        check("a trade fits the ledger", False)
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or any(new[x] != d[x] for x in ("entry", "entry_t", "qty", "side", "sym", "setup")) or (not d["open"] and any(new[x] != d[x] for x in ("exit", "exit_t", "pnl", "reason"))):
            moved.append((f.name, i))
    seen = docs
    if any(d["sealed"] == d["open"] for d in docs.values()):
        check("a finished trade is sealed at once, an open one is not", False, f.name)
    want = {x["_id"] for i in IDS for x in res["accounts"][i]["docs"]}
    if not want <= set(docs) or any(docs[x]["open"] for x in set(docs) - want):
        check("the ledger holds what the result holds", False, f.name)
    for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):                              # the desk's money is the job's own, to the rupee
        its = [x for x in docs.values() if x["acct"] == a["_id"]]
        uneven = max(uneven, abs(a["equity"] - 1_000_000 - sum(x["fixed_qty"] * x["r_net"] * x["unit"] for x in its)))
        if any(d["skip"] or d["qty"] != d["fixed_qty"] or d["qty"] % 65 for d in its):
            check("every line has the job's own size in whole lots and none is left out", False, a["_id"])
        lots[a["_id"]] = max(lots.get(a["_id"], 0), sum(d["qty"] // 65 for d in its if d["open"]))
    if not res["day"] or (k % STEP and not res["over"]):          # the rows of the whole desk take a while: not after every result
        continue
    now = datetime.fromisoformat(res["made"])
    rows = nap(now, last=now - timedelta(minutes=1) if "09:15" <= now.strftime("%H:%M") < "15:30" else None)
    for i in IDS:
        r = rows[i]
        states.setdefault(r["state"], r["reason"])
        mine = [d for d in docs.values() if d["acct"] == i and d["open"]]
        n += 1
        if r["state"] != ("in trade" if mine else "armed" if res["over"] else "running") or r["open"] != len(mine):
            check(f"{f.name} {i} state", False, f"{r['state']}: {r['reason']}")
print("results", len(FILES), "| sessions", len(DAYS), "| rows looked at", n, "| trades", len(seen), "|", {k: v[:200] for k, v in states.items()})
check("trades were made on every day and by most of the accounts", {d["date"] for d in seen.values()} == set(DAYS) and len({d["acct"] for d in seen.values()}) >= 10, f"{len(seen)} trades, {len({d['acct'] for d in seen.values()})} accounts")
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("the account's money on the desk is the job's to the rupee", uneven < 1.0, f"{uneven:.4f}")
check("the other strategy's trade is still there", db.premium_trades.count_documents({"_id": "NV-088-1|NIFTY_OPT|x|1|1", "open": True}) == 1)
st = db.premium_meta.find_one({"_id": "status"})
check("the page's part is small and names no failed account", len(json.dumps(st[T.GROUP])) < 2_000 and st[T.GROUP]["failed"] == [], str(st[T.GROUP]))
check("inside the session, never before the start", all(at(d["date"], "09:15").timestamp() <= d["entry_t"] < (d["exit_t"] or 9e12) and (d["exit_t"] or 0) <= at(d["exit_date"], "15:31").timestamp()
                                                        and d["entry_t"] >= S.NVR_START_T for d in seen.values()))
check("bought by thirteen, sold by one", all(d["side"] == (-1 if KEY[d["acct"]] == "NIFTY_NVRS" else 1) for d in seen.values()) and {d["side"] for d in seen.values()} == {1, -1})
night = [d for d in seen.values() if d["exit_date"] > d["date"]]
check("positions are carried over nights, as taught", len(night) > 0 and {d["acct"] for d in night} <= {"NV-007-1", "NV-007-2", "NV-024-1", "NV-040-1", "NV-055-2"}, str(sorted({d["acct"] for d in night})))
print("most lots held at once:", {i: v for i, v in lots.items() if v > 1})
sold = [d for d in seen.values() if d["side"] < 0]
check("a sold option states the money it blocks, a bought one the premium", all((d["margin_inr"] is not None) == (d["side"] < 0) for d in seen.values()) and max(d["margin_inr"] for d in sold) > 100_000,
      f"Rs {max(d['margin_inr'] for d in sold):,.0f}")
held = [RES[k] for k in range(len(RES)) if any(x["open"] for x in RES[k]["accounts"]["NV-024-1"]["docs"])]
if held:
    T2 = mongomock.MongoClient().db
    L.persist(T2, "NV-024-1", "NIFTY_NVRS", T.documents(held[-1], "NV-024-1"), DAYS[0], "9999-12-31", True)
    L.update_accounts(T2, ["NV-024-1"])
    a = T2.premium_accounts.find_one({"_id": "NV-024-1"})
    check("the account with sold options shows what they block", 100_000 < a["margin_used"] < 400_000 and a["open"] >= 1, f"Rs {a['margin_used']:,.0f} for {a['open']} sold options")
check("the board's totals hold them", st["segments"]["in_options"]["closed"] >= sum(not d["open"] for d in seen.values()) and any(x["acct"] in IDS for x in st["segments"]["in_options"]["recent"]))

# ── a session without news from the job ──
day, LASTR = RES[-1]["day"], RES[-1]
nxt = (datetime.fromisoformat(day) + timedelta(days=1 if datetime.fromisoformat(day).weekday() < 4 else 3)).date().isoformat()
open_ = {d["acct"] for d in seen.values() if d["open"]}
closed_ = next(i for i in IDS if i not in open_)
check("the last result is a finished session", LASTR["over"], str((LASTR["day"], LASTR["clock"])))
rows = nap(at(nxt, "09:20"), last=at(nxt, "09:19"))
check("early in the next session: the day before is still shown", {r["state"] for i, r in rows.items() if i not in open_} == {"armed"} and all(rows[i]["state"] == "in trade" for i in open_), rows[closed_]["reason"])
rows = nap(at(nxt, "10:30"), last=at(nxt, "10:29"))
check("a job that stays away in a session is said", {r["state"] for r in rows.values()} == {"stale"}, rows[closed_]["reason"])
check("and a position that is held is still named", all("Holds" in rows[i]["reason"] or "Has sold" in rows[i]["reason"] for i in open_), rows[next(iter(open_))]["reason"] if open_ else "none held")
rows = nap(at(nxt, "12:30"))
check("a holiday of the exchange is not the job's fault", {r["state"] for r in rows.values()} <= {"no data", "stale"}, rows[closed_]["reason"])
h = next(r for r in RES if r["day"] and not r["over"] and "09:20" < r["clock"] < "14:00")
sig = T.signal(h, next(i for i in IDS if h["accounts"][i]["say"][0] == "running"))
made = datetime.fromisoformat(h["made"])
late = max(made + timedelta(minutes=40), at(h["day"], "09:50"))
check("quotes that stop in a session are said", T.state(sig, late, True)[0] == "stale" and T.state(sig, late, False)[0] == "stale", T.state(sig, late, True)[1])
check("a job that brings news is believed", T.state(sig, made + timedelta(minutes=8), False) == tuple(sig["sit"]), str(sig["sit"]))
check("a day that is not closed yet is said", T.state(sig, at(h["day"], "16:30"), False)[0] == "running", T.state(sig, at(h["day"], "16:30"), False)[1])
check("nothing written yet", T.state({}, at(DAYS[0], "09:20"), True)[0] == "armed", T.state({}, at(DAYS[0], "09:20"), True)[1])
first = {"made": h["made"], "at": h["at"], "day": None, "clock": None, "over": True, "since": None, "accounts": {i: {"docs": [], "say": ["armed", "Ready for its first session."], "error": None} for i in IDS}}
check("its first file, written before the first session", T.state(T.signal(first, "NV-007-1"), at(DAYS[0], "09:20"), True) == ("armed", "Ready for its first session."))
# ── the job's own error, and one strategy that fails ──
(HOME / "error.json").write_text(json.dumps({"at": f"{day}T19:00:00+05:30", "error": "OSError: no space"}))
check("an error of the job is taken over", CY._run_rest(db) == {})
rows = nap(at(day, "20:00"))
check("and shown", db.premium_meta.find_one({"_id": "status"})[T.GROUP]["error"] == "OSError: no space" and all("could not finish" in r["reason"] for r in rows.values()), rows[closed_]["reason"][:200])
(HOME / "error.json").unlink()
res = copy.deepcopy(LASTR)
res["accounts"]["NV-063-1"].update(say=["error", "Its rule could not be worked out in the last run (x); it tries again at the next one. The trades are those of its last good run."], error="ValueError: x")
put(res)
check("one failed strategy is taken over with its last good trades", CY._run_rest(db) == {})
rows = nap(at(day, "20:05"))
check("and only its own row says so", rows["NV-063-1"]["state"] == "error" and "error" not in {r["state"] for i, r in rows.items() if i != "NV-063-1"} and db.premium_meta.find_one({"_id": "status"})[T.GROUP]["failed"] == ["NV-063-1"])
put(LASTR)
CY._run_rest(db)
# ── a result that does not know a sealed trade, one from before the start, another account's trade, one twice, a broken file ──
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))      # noqa: E731
i0 = next(i for i in IDS if any(not x["open"] for x in LASTR["accounts"][i]["docs"]))
j0 = next(k for k, x in enumerate(LASTR["accounts"][i0]["docs"]) if not x["open"])
ALL = {f"{i}|{KEY[i]}" for i in IDS}


def refused(name, change, words):
    bad = copy.deepcopy(LASTR)
    change(bad["accounts"])
    put(bad)
    err = CY._run_rest(db)
    check(f"{name} is refused, nothing changes", set(err) == ALL and words in str(err) and same(), next(iter(err.values()), "taken over")[:110])


refused("a result that lost a recorded trade", lambda a: a[i0]["docs"].pop(j0), "does not know")
h0 = next(i for i in IDS if any(x["open"] for x in LASTR["accounts"][i]["docs"]))
refused("a result that lost a held position", lambda a: a[h0].update(docs=[x for x in a[h0]["docs"] if not x["open"]]), "does not know")
refused("a result that opens a finished trade again", lambda a: a[i0]["docs"][j0].update(open=True, exit_t=None), "does not know")
refused("a trade from before the start", lambda a: a[i0]["docs"].append({**a[i0]["docs"][j0], "_id": f"{i0}|{KEY[i0]}|old|1|1", "date": "2020-01-01", "entry_t": 1, "exit_t": 2}), "before the start")
refused("a result without one of the fourteen", lambda a: a.pop("NV-371-2"), "missing")
refused("a trade in the wrong account", lambda a: a[next(i for i in IDS if i != i0)]["docs"].append(dict(a[i0]["docs"][j0])), "another account")
refused("a trade that is there twice", lambda a: a[i0]["docs"].append(dict(a[i0]["docs"][j0])), "twice")
put("{")
check("a broken file is an error, not a crash", set(CY._run_rest(db)) == ALL and same())
# ── a day that has left the job's file stays in the ledger ──
bad = copy.deepcopy(LASTR)
bad["since"] = DAYS[-1]
for i in IDS:
    bad["accounts"][i]["docs"] = [x for x in bad["accounts"][i]["docs"] if x["open"] or x["exit_date"] >= DAYS[-1]]
put(bad)
check("finished days the job no longer repeats stay as they are", CY._run_rest(db) == {} and same(), f"before {DAYS[-1]}")
# ── the index pass: its own work is untouched, whatever happens behind it ──
ran = []
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
put("{")
info = CY.GROUPS["index"](db, at(day, "11:00"))
check("the index pass runs with a broken result behind it, both errors told", len(ran) == 1 and info["trades"] == 5 and info["errors"]["x"] == "y" and f"{i0}|{KEY[i0]}" in info["errors"])
put(LASTR)
info = CY.GROUPS["index"](db, at(day, "11:05"))
check("and unchanged when there is nothing to tell", len(ran) == 2 and info["trades"] == 5 and info["errors"]["x"] == "y" and not any("NIFTY_NVR" in k for k in info["errors"]) and same())
for i in IDS:
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "skipped", "over_limit")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
