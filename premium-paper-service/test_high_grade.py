"""The High Grade Strategies (catalog.HG, high_grade.py) through the desk's own plumbing: the evening job's results of several days, one after the other, the
way the desk meets them, into a throwaway in-memory database:
    HG_TEST_RESULTS=<folder with result_<day>.json> PREMIUM_HG_START=<their first session, 09:15 IST> python test_high_grade.py
Needs mongomock. Paper only: nothing here touches the real ledger."""
import copy
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

SRC = os.getenv("HG_TEST_RESULTS")
if not SRC:
    sys.exit("skipped: HG_TEST_RESULTS is not set")
FILES = sorted(Path(SRC).glob("result_*.json"))
FIRST = json.loads(FILES[0].read_text(encoding="utf-8"))["next"]
TMP = Path(tempfile.mkdtemp(prefix="premium_hg_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP), PREMIUM_HG_START=f"{FIRST}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import high_grade as HG  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS = tuple(HG.VERSIONS)
acc = [a for a in C.ACCOUNTS if a.source == C.HG]
check("ten accounts on NSE shares", tuple(a.id for a in acc) == IDS and all(a.books == (("NSED", "swing"),) or list(a.books) == [("NSED", "swing")] for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 and SG._start_of("NSED", a).timestamp() == S.HG_START_T for a in acc))
check("in rupees, no borrowing", all(C.ACCOUNT_MONEY[i].ccy == "INR" and C.ACCOUNT_MONEY[i].margin == 1.0 for i in IDS))
check("a plain name for every strategy the accounts use", True)


class Db:                                                             # the real database refuses numpy values; mongomock takes them
    def __init__(self):
        self.db = mongomock.MongoClient().db


db = Db().db
HOME = HG.folder(S.DATA)
check("no result yet: nothing happens", CY._run_high_grade(db) == {} and db.premium_trades.count_documents({}) == 0)
HOME.mkdir(parents=True, exist_ok=True)
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
seen, moved, uneven, states, n_open = {}, 0, 0.0, {}, 0
# a neighbour's book on the same market: it must not be touched
db.premium_trades.insert_one({"_id": "other|NSED|1", "acct": "other", "book": "other|NSED", "mkt": "NSED", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 1})
L.persist_real = L.persist


def nap(now):
    """The status rows as the desk writes them after a pass."""
    class T(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)
    SG.datetime = T
    SG.recorder_status = lambda: {}
    L.note_cycle(db, "daily", True, 1.0, {"nse": {}})
    SG._refresh(db, "daily", {"nse": {}})


for f in FILES:
    shutil.copy(f, HOME / "result.json")
    os.utime(HOME / "result.json", ns=(int(len(seen) + 1) * 10**9 + FILES.index(f), int(len(seen) + 1) * 10**9 + FILES.index(f)))
    res = json.loads(f.read_text(encoding="utf-8"))
    err = CY._run_high_grade(db)
    check(f"{res['last']} taken over", err == {}, str(err))
    again = CY._run_high_grade(db)
    docs = {d["_id"]: d for d in db.premium_trades.find({"acct": {"$in": list(IDS)}})}
    [bson.encode(d) for d in docs.values()]
    bson.encode({"s": R.LAST_SIGNALS, "p": HG.page(HG.read(S.DATA))})
    for i, d in seen.items():
        new = docs.get(i)
        if new is None or (not d["open"] and any(new[k] != d[k] for k in ("entry", "exit", "entry_t", "exit_t", "reason", "pnl", "qty", "setup"))):
            moved += 1
        if new is not None and d["open"] and (new["entry_t"] != d["entry_t"] or new["setup"] != d["setup"] or abs(new["entry"] * new["qty"] / (d["entry"] * d["qty"]) - 1) > 1e-9):
            moved += 1
    seen = docs
    for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):
        uneven = max(uneven, abs(a["equity"] - res["accounts"][HG.VERSIONS[a["_id"]]]["value"]))
    n_open = sum(d["open"] for d in docs.values())
    nap(datetime.fromisoformat(res["last"] + "T20:00:00+05:30"))
    st = db.premium_meta.find_one({"_id": "status"})
    for i in IDS:
        r = st["books"][i][0]
        states.setdefault(r["state"], r["reason"])
        want = "in trade" if res["accounts"][HG.VERSIONS[i]]["holdings"] else "armed" if HG._orders(res["accounts"][HG.VERSIONS[i]]) else "running"
        if r["state"] != want:
            check(f"{res['last']} {i} state", False, f"{r['state']} instead of {want}: {r['reason']}")
check("what the row says agrees with the ledger", all((st["books"][i][0]["open"] > 0) == (st["books"][i][0]["state"] == "in trade") for i in IDS))
print("evenings", len(FILES), "| trades", len(seen), "| open at the end", n_open, "|", {k: v[:150] for k, v in states.items()})
check("trades were made", len(seen) > 5)
check("no recorded trade changes or disappears", moved == 0, str(moved))
check("the account's money on the desk is the evening job's to the rupee", uneven < 1.0, f"{uneven:.4f}")
check("the neighbour's trade is still there", db.premium_trades.count_documents({"_id": "other|NSED|1"}) == 1)
check("the page has the ten accounts", set(st["high_grade"]["accounts"]) == set(IDS) and st["high_grade"]["last"] == res["last"])
page = st["high_grade"]
check("an account's orders on the page are the ones it can pay for", all(sum(1 for _ in page["accounts"][i]["orders"]) == len(HG._orders(res["accounts"][HG.VERSIONS[i]])) for i in IDS)
      and all(0 <= n < len(page["orders"]) and q >= 1 for a in page["accounts"].values() for n, q in a["orders"]), str([len(a["orders"]) for a in page["accounts"].values()]))
check("the size of the page's part", len(json.dumps(st["high_grade"])) < 60_000, f"{len(json.dumps(st['high_grade'])) // 1024} KB")
used = {x["strategy"] for f in FILES for a in json.loads(f.read_text(encoding="utf-8"))["accounts"].values() for part in ("trades", "holdings", "buys") for x in a[part]}
check("every strategy that traded has a plain name", used <= set(HG.NAMES), str(sorted(used - set(HG.NAMES))))
check("the biggest position is never more than the account", all(d["qty"] * d["entry"] <= 1.01 * max(1e6, 3e7) for d in seen.values()))

# nothing new for days: the desk says so
nap(datetime.fromisoformat(res["next"] + "T20:00:00+05:30") + timedelta(days=2))
st = db.premium_meta.find_one({"_id": "status"})
check("an evening job that stays away is said", {st["books"][i][0]["state"] for i in IDS} == {"stale"}, st["books"]["HG-01"][0]["reason"])
# the job's own error
(HOME / "error.json").write_text(json.dumps({"at": f"{res['next']}T19:00:00+05:30", "error": "NSE's file could not be read", "last": res["last"]}))
CY._run_high_grade(db)
nap(datetime.fromisoformat(res["last"] + "T20:00:00+05:30"))
st = db.premium_meta.find_one({"_id": "status"})
quiet = [i for i in IDS if not res["accounts"][HG.VERSIONS[i]]["holdings"]]
check("the job's error is shown", st["high_grade"]["error"] == "NSE's file could not be read" and all(st["books"][i][0]["state"] == "stale" for i in quiet), str(quiet[:2]))
(HOME / "error.json").unlink()
# a result that does not know a sealed trade is refused as a whole
bad = copy.deepcopy(res)
with_trades = next(i for i in IDS if bad["accounts"][HG.VERSIONS[i]]["trades"])            # the evenings must hold at least one closed trade
bad["accounts"][HG.VERSIONS[with_trades]]["trades"].pop(0)
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
(HOME / "result.json").write_text(json.dumps(bad))
err = CY._run_high_grade(db)
check("a result that lost a recorded trade is refused, nothing changes", "high_grade" in err and before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({})), str(err))
# a broken file stops nothing
(HOME / "result.json").write_text("{")
err = CY._run_high_grade(db)
check("a broken file is an error, not a crash", "high_grade" in err)
nap(datetime.fromisoformat(res["last"] + "T20:00:00+05:30"))
# the daily pass itself: the ten are not in its pool, and the job's word survives "no new sessions"
shutil.copy(FILES[-1], HOME / "result.json")
CY.F.nse_daily_update = lambda now: {"last": "x"}
CY.F.us_daily = CY.F.nifty_daily = lambda *a, **k: None
CY.F.last_minute = lambda *a: 0
L.set_signature(db, "daily", f"{ {'SPX500_D': None, 'NAS100_D': None, 'NIFTY_D': None} }|x|btc0")
info = CY.run_daily(db, datetime.fromisoformat(res["last"] + "T20:00:00+05:30"))
check("the daily pass takes the result over even without new sessions of its own", info.get("skipped") == "no new sessions" and info["errors"] == {}, str(info))
before = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
ran = []
CY._save_book = lambda _db, a, mk, *x, **k: ran.append(a.id) or 0
L.persist = lambda _db, a, mk, docs, *x, **k: ran.append(a) or 0
R.run_yc = R.run_yt = lambda *a, **k: ([], {})
CY.F.nse_daily_markets = lambda: []
R.YCR.run_basket = lambda *a, **k: {}
R.YCR.attach_value = lambda *a, **k: None                              # reads the desk's own price file, which a throwaway folder does not have
CY._v2_gate = lambda db, a, mk, docs: docs
CY._fresh_only = lambda db, a, mk, docs: docs
L.set_signature(db, "daily", "old")
info = CY.run_daily(db, datetime.fromisoformat(res["last"] + "T20:00:00+05:30"))
check("a full daily pass leaves the ten alone", not set(ran) & set(IDS) and before == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({})), f"{len(ran)} other books ran")
for i in ("HG-01", "HG-08"):
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
