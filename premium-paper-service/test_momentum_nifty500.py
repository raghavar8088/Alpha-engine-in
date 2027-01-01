"""Momentum in the NIFTY 500 (catalog.MOM5, momentum_nifty500.py) through the desk's own plumbing: the evening job's results of many evenings of an old year, one after
the other, the way the desk meets them, into a throwaway in-memory database:
    MOM5_TEST_RESULTS=<folder with result_<day>.json> python test_momentum_nifty500.py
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

SRC = os.getenv("MOM5_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: MOM5_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
FIRST = json.loads(FILES[0].read_text(encoding="utf-8"))["first"]
TMP = Path(tempfile.mkdtemp(prefix="premium_mom5_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_MOM5_START=f"{FIRST}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import momentum_nifty500 as MN  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS = [f"M500-0{k}" for k in range(1, 6)]
KEYS = {f"{i}|{MN.MARKET}" for i in IDS}
acc = [a for a in C.ACCOUNTS if a.source == C.MOM5]
check("five accounts, on a market key of their own", [a.id for a in acc] == IDS and all(list(a.books) == [(MN.MARKET, "v1")] for a in acc) and MN.SOURCE == C.MOM5, str([a.name for a in acc]))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not set(IDS) & set(getattr(R.YCS, "STRATEGIES", {})))
check("no other account is on their market", [a.id for a in C.ACCOUNTS for mk, _ in a.books if mk == MN.MARKET] == IDS and MN.MARKET not in CY.POOLS and MN.MARKET not in R.POOLS)
check("Rs 10 lakh in rupees, nothing borrowed", all(C.ACCOUNT_CAPITAL.get(i, S.CAPITAL) == 1_000_000 for i in IDS) and C.MONEY[MN.MARKET].ccy == "INR" and C.MONEY[MN.MARKET].margin == 1.0)
check("from their own start", all(SG._start_of(MN.MARKET, a).timestamp() == S.MOM5_START_T == MN._t(FIRST, "09:15") for a in acc))
check("no pass runs them, the index pass is the one before them", all(not set(IDS) & {a.id for a, _m, _v in C.books_in(g)} for g in CY.GROUPS) and CY.GROUPS["index"] is CY.run_index_and_shares)
check("on the equity-daily board, counted on NSE's calendar", SG.SEGMENT[MN.MARKET] == "in_equity_daily" and C.LABEL[MN.MARKET].startswith("NSE"))

db = mongomock.MongoClient().db
HOME = MN.folder(S.DATA)
check("no result yet: nothing happens", CY._run_momentum5(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, IDS)                                             # what the desk does when it starts
# a neighbour's book: it must not be touched
db.premium_trades.insert_one({"_id": "other|NSED|1", "acct": "other", "book": "other|NSED", "mkt": "NSED", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 1})


def nap(now, group="index", info=None):
    """The status rows as the desk writes them after a pass."""
    class T(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)
    SG.datetime = T
    SG.recorder_status = lambda: {}
    L.note_cycle(db, group, True, 1.0, info or {})
    SG._refresh(db, group, info or {})
    R.LAST_SIGNALS.clear()                                              # every pass of the desk is a new process
    return db.premium_meta.find_one({"_id": "status"})


rows = nap(datetime.fromisoformat("2020-01-01T20:00:00+05:30"))["books"]
check("before the first result the rows wait", all(rows[i][0]["state"] == "waiting" for i in IDS), rows[IDS[0]][0]["reason"])
seen, moved, uneven, states, wrong, size = {}, 0, 0.0, {}, [], 0
for f in FILES:
    res = json.loads(f.read_text(encoding="utf-8"))
    shutil.copy(f, HOME / "result.json")
    err = CY._run_momentum5(db)
    if err:
        check(f"{res['day']} taken over", False, str(err))
    docs = {d["_id"]: d for d in db.premium_trades.find({"acct": {"$in": IDS}})}
    [bson.encode(d) for d in docs.values()]
    bson.encode({"s": R.LAST_SIGNALS, "p": MN.page(res, {})})
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or (not d["open"] and any(new[k] != d[k] for k in ("entry", "exit", "entry_t", "exit_t", "reason", "pnl", "qty", "setup", "sym"))):
            moved += 1
        if new is not None and d["open"] and (new["entry_t"], new["setup"]) != (d["entry_t"], d["setup"]):
            moved += 1
    seen = docs
    st = nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"))
    p = st["momentum_nifty500"]
    for i in IDS:
        x, a, b = res["accounts"][i], db.premium_accounts.find_one({"_id": i}), st["books"][i][0]
        uneven = max(uneven, abs(a["equity"] - x["value"][-1][1]))
        if (a["open"], a["closed"]) != (len(x["hold"]), len(x["done"])):
            wrong.append(f"{res['day']} {i}: {a['open']}/{a['closed']} instead of {len(x['hold'])}/{len(x['done'])}")
        states.setdefault(b["state"], b["reason"])
        want = "stale" if res["problem"] else "armed" if not x["running"] else "in trade" if x["hold"] else "armed" if x["due"] and any(o["side"] == "BUY" for o in x["orders"]) else "running"
        if b["state"] != want or b["open"] != len(x["hold"]) or abs(b["pnl"] - (x["value"][-1][1] - 1e6)) > 1:
            wrong.append(f"{res['day']} {i}: row {b['state']} {b['open']} {b['pnl']}, wanted {want}")
        q = p["accounts"][i]
        if q["value"][-1] != round(x["value"][-1][1]) or q["off"] is not None or len(q["hold"]) != len(x["hold"]) or len(q["value"]) != len(p["days"]) or len(q["idle"]) != len(p["days"]) or len(p["index"]) != len(p["days"]):
            wrong.append(f"{res['day']} {i}: page {q['value'][-1]} {q['off']}")
        if any(r[0] not in p["names"] for r in (*q["list"], *q["hold"])) or any(r[1] not in p["names"] for r in q["orders"]):
            wrong.append(f"{res['day']} {i}: a share without a name")
    size = max(size, len(json.dumps(p)))
print("evenings", len(FILES), "| holdings since the start", len(seen), "| open at the end", sum(d["open"] for d in seen.values()))
for k, v in states.items():
    print("   ", k, "|", v)
check("every evening taken over, rows and page as the job says", not wrong, str(wrong[:3]))
check("each account's money on the desk is the evening job's to the rupee, every evening", uneven < 1.0, f"largest difference Rs {uneven:.4f}")
check("no recorded trade changes or disappears", moved == 0, str(moved))
check("the armed and holding rows were seen", {"armed", "in trade"} <= set(states), str(sorted(states)))
N = [n for i in IDS for n in res["accounts"][i]["notes"]]
check("part sales, dividends and splits were in it", any(abs(d["r_gross"] - (d["exit"] / d["entry"] - 1)) > .002 for d in seen.values()) and any(n["before"] != n["after"] for n in N),
      f"{sum(n['before'] != n['after'] for n in N)} splits or bonus issues, {sum(n['cash'] > 0 for n in N)} payments")
check("the neighbour's trade is still there", db.premium_trades.count_documents({"_id": "other|NSED|1"}) == 1)
check("the size of the page's part", size < 150_000, f"{size // 1024} KB at most")
one = max((d for d in seen.values() if not d["open"]), key=lambda d: d["pnl"])
print("one finished holding:", {k: one[k] for k in ("acct", "sym", "setup", "date", "exit_date", "qty", "entry", "exit", "pnl", "reason")})

# only the time of the last look changes: nothing is written again but that
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
(HOME / "result.json").write_text(json.dumps(dict(res, checked="2030-01-01 20:05")))
wrote, keep = [], L.persist
L.persist = lambda *a, **k: wrote.append(1)
check("only the last look is new: only that is renewed", CY._run_momentum5(db) == {} and not wrote and db.premium_meta.find_one({"_id": "status"})["momentum_nifty500"]["checked"] == "2030-01-01 20:05")
L.persist = keep
# nothing new for days: the rows say so
st = nap(datetime.fromisoformat(res["follow"] + "T20:00:00+05:30") + timedelta(days=2))
check("an evening job that stays away is said", all(st["books"][i][0]["state"] == "stale" for i in IDS), st["books"][IDS[0]][0]["reason"])
check("the evening after, before NSE's files are out, it is not", all(nap(datetime.fromisoformat(res["follow"] + "T18:00:00+05:30"))["books"][i][0]["state"] == "in trade" for i in IDS))
# the job's own problem
(HOME / "result.json").write_text(json.dumps(dict(res, problem="NSE's list of the NIFTY 500 could not be read (HTTP 403)")))
err = CY._run_momentum5(db)
st = nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"))
check("the job's problem is on the rows and on the page", err == {} and all(st["books"][i][0]["state"] == "stale" and "403" in st["books"][i][0]["reason"] for i in IDS) and "403" in st["momentum_nifty500"]["problem"], st["books"][IDS[1]][0]["reason"])
# a dividend the job learns of after a holding was sealed: the recorded trade stays, the page says that the two differ
late = copy.deepcopy(res)
q = late["accounts"][IDS[1]]
q["done"][0]["got"] += 100
q["done"][0]["profit"] += 100
q["value"][-1][1] += 100
(HOME / "result.json").write_text(json.dumps(late))
err = CY._run_momentum5(db)
p = db.premium_meta.find_one({"_id": "status"})["momentum_nifty500"]["accounts"]
check("a recorded holding stays as it was, the difference is said", err == {} and same() and [p[i]["off"] for i in IDS] == [None, -100, None, None, None])
# a result that does not know a sealed trade, one with a trade from before the start, a broken file: refused as a whole, for all five


def changed(i, **k):
    x = copy.deepcopy(res)
    x["accounts"][i].update(k)
    return x


a3 = res["accounts"][IDS[2]]
for what, bad in (("lost a recorded trade", changed(IDS[2], done=a3["done"][1:])), ("has a trade from before the start", changed(IDS[2], hold=[dict(a3["hold"][0], since="2019-01-01", id="2019-01-01|X"), *a3["hold"][1:]]))):
    (HOME / "result.json").write_text(json.dumps(bad))
    err = CY._run_momentum5(db)
    check(f"a result that {what} is refused, nothing changes", set(err) == KEYS and same(), str(err)[:200])
(HOME / "result.json").write_text("{")
err = CY._run_momentum5(db)
check("a broken file is an error on these rows, not a crash", set(err) == KEYS and nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"), info={"errors": err})["books"][IDS[4]][0]["state"] == "error", str(err)[:160])
# the index pass itself
called = []
for name in dir(CY):
    if name.startswith("_run_") and name != "_run_momentum5" and f"{name}(db" in Path(CY.__file__).read_text(encoding="utf-8").split("def run_index_and_shares")[1].split("\nGROUPS")[0]:
        setattr(CY, name, lambda *_a, _n=name: called.append(_n) or {})
CY.run_index = lambda _db, _now: {"trades": 5}
info = CY.GROUPS["index"](db, S.now_ist())
check("the index pass goes on when this one fails", info.get("trades") == 5 and KEYS <= set(info["errors"]) and len(called) >= 2, f"the other sets called: {len(called)}")
shutil.copy(FILES[-1], HOME / "result.json")
info = CY.GROUPS["index"](db, S.now_ist())
check("and is as before when it works", info == {"trades": 5}, str(info))
for i in IDS:
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("name", "equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
