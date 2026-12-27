"""The Stocks Intraday Top 10 (catalog.SIT, stocks_top.py) through the desk's own plumbing: the results its job wrote during several sessions, one after the
other, the way the desk meets them, into a throwaway in-memory database:
    SIT_TEST_RESULTS=<folder with result_<day>_<hhmm>.json> PREMIUM_SIT_START=<their first session, 09:15 IST> python test_stocks_top.py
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

SRC = os.getenv("SIT_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: SIT_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
DAY0 = json.loads(FILES[0].read_text(encoding="utf-8"))["start"]
TMP = Path(tempfile.mkdtemp(prefix="premium_sit_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_SIT_START=f"{DAY0}T03:45:00+00:00")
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
import stocks_top as T  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS, KEY = T.IDS, "NSE5S"
acc = [a for a in C.ACCOUNTS if a.source == C.SIT]
check("ten accounts on their own market key", tuple(a.id for a in acc) == IDS and all([tuple(b) for b in a.books] == [(KEY, "round 1350")] for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 and SG._start_of(KEY, a).timestamp() == S.SIT_START_T for a in acc))
check("in rupees, no borrowing, no 5x", C.MONEY[KEY].ccy == "INR" and C.MONEY[KEY].margin == 1.0 and not L._equity_intraday(KEY) and L._leverage(KEY) == 1.0)
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in("stocks_top")} == set(IDS)
      and not any(a.id in IDS for g in ("live", "index", "stocks", "global", "daily", "options") for a, _mk, _v in C.books_in(g)))
check("shown under Indian equity intraday, on the NSE feed", SG.SEGMENT[KEY] == "in_equity" and SG.FEED_OF[KEY] == "NSE" and KEY in C.LABEL)
check("the index pass is the one before it, with the ten in front", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})

db = mongomock.MongoClient().db
HOME = T.folder(S.DATA)
check("no result yet: nothing happens", CY._run_stocks_top(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
# a neighbour's book on the share pool: it must not be touched
db.premium_trades.insert_one({"_id": "other|NSE5|1", "acct": "other", "book": "other|NSE5", "mkt": "NSE5", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 1})


def at(day, hhmm):
    return datetime.fromisoformat(f"{day}T{hhmm}:00+05:30")


def nap(now, group="index", last=None):
    """The status rows as the desk writes them after a pass at `now`; last: the time of the share pools' last candle."""
    class D(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)
    SG.datetime = D
    SG.recorder_status = lambda: {}
    SG._optchain_feeds = lambda: {}
    CY.F.LIVE_LAST.clear()
    if last is not None:                                               # the pass of the share pools, every 15 minutes: it keeps the share feed's time
        CY.F.LIVE_LAST["NSE"] = int(last.timestamp())
        SG._refresh(db, "stocks", {})
    L.note_cycle(db, group, True, 1.0, {})
    SG._refresh(db, group, {})
    return {i: db.premium_meta.find_one({"_id": "status"})["books"][i][0] for i in IDS}


rows = nap(at(DAY0, "09:00"))
check("before the start every row says when it starts", {r["state"] for r in rows.values()} == {"waiting"} and "09:15" in rows["SIT-01"]["reason"], rows["SIT-01"]["reason"])
seen, moved, uneven, states, n = {}, [], 0.0, {}, 0
for k, f in enumerate(FILES):
    shutil.copy(f, HOME / "result.json")
    os.utime(HOME / "result.json", ns=((k + 1) * 10**9, (k + 1) * 10**9))
    res = json.loads(f.read_text(encoding="utf-8"))
    err = CY._run_stocks_top(db)
    if err or CY._run_stocks_top(db):
        check(f"{f.name} taken over", False, str(err))
    docs = {d["_id"]: d for d in db.premium_trades.find({"acct": {"$in": list(IDS)}})}
    [bson.encode(d) for d in docs.values()]
    bson.encode({"s": R.LAST_SIGNALS, "p": T.page(T.read(S.DATA))})
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or any(new[x] != d[x] for x in ("entry", "qty", "entry_t", "setup")) or (not d["open"] and any(new[x] != d[x] for x in ("exit", "exit_t", "reason", "pnl"))):
            moved.append((f.name, i))
    seen = docs
    if res["final"] == res["day"]:                                    # the day is over: the ledger's money is the job's own
        for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):
            uneven = max(uneven, abs(a["equity"] - res["accounts"][a["_id"]]["money"]))
        check(f"{res['day']}: everything closed and sealed", all(d["sealed"] and not d["open"] for d in docs.values()))
    now = datetime.fromisoformat(res["made"])
    now = now if now.tzinfo else at(res["day"], now.strftime("%H:%M"))
    rows = nap(now, last=now - timedelta(minutes=6) if "09:15" <= now.strftime("%H:%M") < "15:30" else None)
    for i in IDS:
        r = rows[i]
        states.setdefault(r["state"], r["reason"])
        mine = [d for d in docs.values() if d["acct"] == i and d["open"]]
        want = "in trade" if mine else "armed" if res["final"] == res["day"] else "running"
        n += 1
        if r["state"] != want or r["open"] != len(mine):
            check(f"{f.name} {i} state", False, f"{r['state']} instead of {want}: {r['reason']}")
print("results", len(FILES), "| rows looked at", n, "| trades", len(seen), "|", {k: v[:170] for k, v in states.items()})
check("trades were made", len(seen) > 5)
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("the account's money on the desk is the job's to the rupee", uneven < 1.0, f"{uneven:.4f}")
check("the neighbour's trade is still there", db.premium_trades.count_documents({"_id": "other|NSE5|1"}) == 1)
st = db.premium_meta.find_one({"_id": "status"})
check("the page has the ten accounts", set(st["stocks_top"]["accounts"]) == set(IDS), str({k: v for k, v in st["stocks_top"].items() if k != "accounts"}))
check("the size of the page's part", len(json.dumps(st["stocks_top"])) < 40_000, f"{len(json.dumps(st['stocks_top'])) // 1024} KB")
used = {x["variant"] for f in FILES for a in json.loads(f.read_text(encoding="utf-8"))["accounts"].values() for x in a["docs"]}
check("every strategy that traded has a plain name", used <= set(T.NAMES), str(sorted(used - set(T.NAMES))))
a_ = {a["_id"]: a for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}})}
check("no leverage: what an account buys at once is never worth more than the account", all(
    sum(d["qty"] * d["entry"] for d in seen.values() if d["acct"] == i and d["entry_t"] <= t < (d["exit_t"] or 9e12)) <= 1.35 * 1e6
    for i in IDS for t in {d["entry_t"] for d in seen.values() if d["acct"] == i}))
check("the desk states no 5x money for them", not any(k in a_["SIT-01"] for k in ("leverage", "buying_power")) or a_["SIT-01"].get("leverage") in (None, 1, 1.0), str({k: a_["SIT-01"].get(k) for k in ("leverage", "buying_power")}))

# ── a session without news from the job ──
day = json.loads(FILES[-1].read_text(encoding="utf-8"))["day"]
nxt = (datetime.fromisoformat(day) + timedelta(days=1 if datetime.fromisoformat(day).weekday() < 4 else 3)).date().isoformat()
rows = nap(at(nxt, "09:30"), last=at(nxt, "09:25"))
check("early in the next session: the day before is still shown", {r["state"] for r in rows.values()} == {"armed"}, rows["SIT-01"]["reason"])
rows = nap(at(nxt, "10:30"), last=at(nxt, "10:25"))
check("a job that stays away in a session is said", {r["state"] for r in rows.values()} == {"stale"}, rows["SIT-01"]["reason"])
rows = nap(at(nxt, "12:30"))
check("a holiday of the exchange is not the job's fault", {r["state"] for r in rows.values()} == {"no data"}, rows["SIT-01"]["reason"])
half = next(f for f in FILES if json.loads(f.read_text(encoding="utf-8"))["final"] != json.loads(f.read_text(encoding="utf-8"))["day"])
h = json.loads(half.read_text(encoding="utf-8"))
sig = T.signal(h, "SIT-01")
made = datetime.fromisoformat(h["made"])
made = made if made.tzinfo else at(h["day"], made.strftime("%H:%M"))
late = max(made + timedelta(minutes=40), at(h["day"], "09:50"))
check("candles that stop in a session are said", T.state(sig, late, True)[0] == "stale" and T.state(sig, late, False)[0] == "stale", T.state(sig, late, True)[1])
check("the share pools' own feed does not matter while the job brings news", T.state(sig, made + timedelta(minutes=8), False) == tuple(sig["sit"]), str(sig["sit"]))
check("a day the live candles did not finish is said", T.state(sig, at(h["day"], "16:30"), False)[0] == "running", T.state(sig, at(h["day"], "16:30"), False)[1])
check("nothing written yet", T.state({}, at(DAY0, "09:20"), True)[0] == "armed", T.state({}, at(DAY0, "09:20"), True)[1])
# ── the job's own error ──
(HOME / "error.json").write_text(json.dumps({"at": f"{day}T19:00:00+05:30", "error": "the day's prices are not here yet"}))
check("an error of the job is taken over", CY._run_stocks_top(db) == {})
rows = nap(at(day, "20:00"))
check("and shown", db.premium_meta.find_one({"_id": "status"})["stocks_top"]["error"] == "the day's prices are not here yet" and all("could not finish" in r["reason"] for r in rows.values()), rows["SIT-01"]["reason"][:160])
(HOME / "error.json").unlink()
CY._run_stocks_top(db)
# ── a result that does not know a sealed trade, one from before the start, a broken file ──
res = json.loads(FILES[-1].read_text(encoding="utf-8"))
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))      # noqa: E731
bad = copy.deepcopy(res)
bad["accounts"][next(i for i in IDS if bad["accounts"][i]["docs"])]["docs"].pop(0)
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_stocks_top(db)
check("a result that lost a recorded trade is refused, nothing changes", set(err) == {f"{i}|{KEY}" for i in IDS} and same(), str(err)[:140])
bad = copy.deepcopy(res)
i0 = next(i for i in IDS if bad["accounts"][i]["docs"])
bad["accounts"][i0]["docs"].append({**bad["accounts"][i0]["docs"][0], "date": "2020-01-01", "entry_t": 1, "exit_t": 2})
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_stocks_top(db)
check("a trade from before the start is refused, nothing changes", "before the start" in str(err) and same())
(HOME / "result.json").write_text("{")
check("a broken file is an error, not a crash", len(CY._run_stocks_top(db)) == 10 and same())
# ── the index pass: its own work is untouched, whatever happens in front of it ──
ran = []
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
info = CY.GROUPS["index"](db, at(day, "11:00"))
check("the index pass runs behind a broken result, with both errors told", len(ran) == 1 and info["trades"] == 5 and info["errors"]["x"] == "y" and f"SIT-01|{KEY}" in info["errors"])
shutil.copy(FILES[-1], HOME / "result.json")
info = CY.GROUPS["index"](db, at(day, "11:05"))
check("and unchanged when there is nothing to tell", len(ran) == 2 and info == {"trades": 5, "errors": {"x": "y"}, "optchain_to": None} and same())
for i in ("SIT-01", "SIT-08"):
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped", "over_limit")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
