"""The 20 strongest shares (catalog.STRONG, strongest_shares.py) through the desk's own plumbing: the evening job's results of many evenings of an old year, one after the
other, the way the desk meets them, into a throwaway in-memory database:
    STRONG_TEST_RESULTS=<folder with result_<day>.json> python test_strongest_shares.py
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

SRC = os.getenv("STRONG_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: STRONG_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
FIRST = json.loads(FILES[0].read_text(encoding="utf-8"))["first"]
TMP = Path(tempfile.mkdtemp(prefix="premium_top20_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_STRONG_START=f"{FIRST}T03:45:00+00:00")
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
import strongest_shares as SS  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


ID, KEY = "TOP20-01", "TOP20-01|NSE20"
acc = [a for a in C.ACCOUNTS if a.source == C.STRONG]
check("one account, on a market key of its own", [a.id for a in acc] == [ID] and list(acc[0].books) == [(SS.MARKET, "v1")] and SS.SOURCE == C.STRONG)
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has this id", ID not in getattr(R.YCS, "STRATEGIES", {}))
check("no other account is on its market", [a.id for a in C.ACCOUNTS for mk, _ in a.books if mk == SS.MARKET] == [ID] and SS.MARKET not in CY.POOLS and SS.MARKET not in R.POOLS)
check("Rs 10 lakh in rupees, nothing borrowed", C.ACCOUNT_CAPITAL.get(ID, S.CAPITAL) == 1_000_000 and C.MONEY[SS.MARKET].ccy == "INR" and C.MONEY[SS.MARKET].margin == 1.0)
check("from its own start", SG._start_of(SS.MARKET, acc[0]).timestamp() == S.STRONG_START_T == SS._t(FIRST, "09:15"))
check("no pass runs it, the index pass is the one before it", all(ID not in {a.id for a, _m, _v in C.books_in(g)} for g in CY.GROUPS) and CY.GROUPS["index"] is CY.run_index_and_shares)
check("on the equity-daily board, counted on NSE's calendar", SG.SEGMENT[SS.MARKET] == "in_equity_daily" and C.LABEL[SS.MARKET].startswith("NSE"))

db = mongomock.MongoClient().db
HOME = SS.folder(S.DATA)
check("no result yet: nothing happens", CY._run_strongest(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, [ID])                                            # what the desk does when it starts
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


row = nap(datetime.fromisoformat("2020-01-01T20:00:00+05:30"))["books"][ID][0]
check("before the first result the row waits", row["state"] == "waiting", row["reason"])
seen, moved, uneven, states, wrong, size = {}, 0, 0.0, {}, [], 0
for f in FILES:
    res = json.loads(f.read_text(encoding="utf-8"))
    shutil.copy(f, HOME / "result.json")
    err = CY._run_strongest(db)
    if err:
        check(f"{res['day']} taken over", False, str(err))
    docs = {d["_id"]: d for d in db.premium_trades.find({"acct": ID})}
    [bson.encode(d) for d in docs.values()]
    bson.encode({"s": R.LAST_SIGNALS, "p": SS.page(res)})
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or (not d["open"] and any(new[k] != d[k] for k in ("entry", "exit", "entry_t", "exit_t", "reason", "pnl", "qty", "setup", "sym"))):
            moved += 1
        if new is not None and d["open"] and (new["entry_t"], new["setup"]) != (d["entry_t"], d["setup"]):
            moved += 1
    seen = docs
    a = db.premium_accounts.find_one({"_id": ID})
    uneven = max(uneven, abs(a["equity"] - res["value"][-1][1]))
    if (a["open"], a["closed"]) != (len(res["hold"]), len(res["done"])) or a["open"] > SS.PLACES + sum(h["waits"] for h in res["hold"]):      # a locked share's sale waits
        wrong.append(f"{res['day']}: {a['open']}/{a['closed']} instead of {len(res['hold'])}/{len(res['done'])}")
    st = nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"))
    b, p = st["books"][ID][0], st["strongest_shares"]
    states.setdefault(b["state"], b["reason"])
    want = "in trade" if res["hold"] else "armed" if res["orders"] else "running" if res["running"] else "waiting"
    if b["state"] != want or b["open"] != len(res["hold"]) or abs(b["pnl"] - (res["value"][-1][1] - 1e6)) > 1:
        wrong.append(f"{res['day']}: row {b['state']} {b['open']} {b['pnl']}, wanted {want}")
    if p["value"][-1][1] != round(res["value"][-1][1]) or p["board_off"] is not None or len(p["hold"]) != len(res["hold"]):
        wrong.append(f"{res['day']}: page {p['value'][-1]} {p['board_off']}")
    size = max(size, len(json.dumps(p)))
print("evenings", len(FILES), "| holdings since the start", len(seen), "| open at the end", sum(d["open"] for d in seen.values()), "|", {k: v[:210] for k, v in states.items()})
check("every evening taken over, row and page as the job says", not wrong, str(wrong[:3]))
check("the account's money on the desk is the evening job's to the rupee, every evening", uneven < 1.0, f"largest difference Rs {uneven:.4f}")
check("no recorded trade changes or disappears", moved == 0, str(moved))
check("the waiting, armed and holding rows were all seen", {"waiting", "armed", "in trade"} <= set(states), str(sorted(states)))
check("part sales, dividends and splits were in it", any(d["fixed_qty"] and abs(d["r_gross"] - (d["exit"] / d["entry"] - 1)) > .002 for d in seen.values()) and any(n["before"] != n["after"] for n in res["notes"]),
      f"{sum(n['before'] != n['after'] for n in res['notes'])} splits or bonus issues, {sum(n['cash'] > 0 for n in res['notes'])} payments")
check("the neighbour's trade is still there", db.premium_trades.count_documents({"_id": "other|NSED|1"}) == 1)
check("the size of the page's part after a year", size < 60_000, f"{size // 1024} KB")
one = max((d for d in seen.values() if not d["open"]), key=lambda d: d["pnl"])
print("one finished holding:", {k: one[k] for k in ("sym", "setup", "date", "exit_date", "qty", "entry", "exit", "pnl", "reason")})

# only the time of the last look changes: nothing is written again but that
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
(HOME / "result.json").write_text(json.dumps(dict(res, checked="2030-01-01 20:05")))
wrote, keep = [], L.persist
L.persist = lambda *a, **k: wrote.append(1)
check("only the last look is new: only that is renewed", CY._run_strongest(db) == {} and not wrote and db.premium_meta.find_one({"_id": "status"})["strongest_shares"]["checked"] == "2030-01-01 20:05")
L.persist = keep
# nothing new for days: the row says so
st = nap(datetime.fromisoformat(res["follow"] + "T20:00:00+05:30") + timedelta(days=2))
check("an evening job that stays away is said", st["books"][ID][0]["state"] == "stale", st["books"][ID][0]["reason"])
check("the evening after, before NSE's files are out, it is not", nap(datetime.fromisoformat(res["follow"] + "T18:00:00+05:30"))["books"][ID][0]["state"] == "in trade")
# the job's own problem
(HOME / "result.json").write_text(json.dumps(dict(res, problem="NSE refused the request (HTTP 403)")))
err = CY._run_strongest(db)
st = nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"))
check("the job's problem is on the row and on the page", err == {} and st["books"][ID][0]["state"] == "stale" and "403" in st["books"][ID][0]["reason"] and "403" in st["strongest_shares"]["problem"], st["books"][ID][0]["reason"])
# a dividend the job learns of after the holding was sealed: the recorded trade stays, the page says that the two differ
late = copy.deepcopy(res)
late["done"][0]["got"] += 100
late["done"][0]["profit"] += 100
late["value"][-1][1] += 100
(HOME / "result.json").write_text(json.dumps(late))
err = CY._run_strongest(db)
check("a recorded holding stays as it was, the difference is said", err == {} and before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({})) and db.premium_meta.find_one({"_id": "status"})["strongest_shares"]["board_off"] == -100)
# a result that does not know a sealed trade, one with a trade from before the start, a broken file: refused as a whole
for what, bad in (("lost a recorded trade", dict(res, done=res["done"][1:])), ("has a trade from before the start", dict(res, hold=[dict(res["hold"][0], since="2019-01-01", id="2019-01-01|X"), *res["hold"][1:]]))):
    (HOME / "result.json").write_text(json.dumps(bad))
    err = CY._run_strongest(db)
    check(f"a result that {what} is refused, nothing changes", KEY in err and before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({})), str(err))
(HOME / "result.json").write_text("{")
err = CY._run_strongest(db)
check("a broken file is an error on this row, not a crash", KEY in err and nap(datetime.fromisoformat(res["day"] + "T20:00:00+05:30"), info={"errors": err})["books"][ID][0]["state"] == "error", str(err))
# the index pass itself
CY.run_index, CY._run_stocks_top, CY._run_cupid = lambda _db, _now: {"trades": 5}, lambda _db: {}, lambda _db, _now: {}
info = CY.GROUPS["index"](db, S.now_ist())
check("the index pass goes on when this one fails", info.get("trades") == 5 and KEY in info["errors"], str(info))
shutil.copy(FILES[-1], HOME / "result.json")
info = CY.GROUPS["index"](db, S.now_ist())
check("and is as before when it works", info == {"trades": 5}, str(info))
a = db.premium_accounts.find_one({"_id": ID})
print(ID, {k: a.get(k) for k in ("name", "equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
