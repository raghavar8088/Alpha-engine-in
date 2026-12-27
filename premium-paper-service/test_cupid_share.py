"""The five Cupid strategies (catalog.CUP, cupid_share.py) through the desk's own plumbing: 28 real sessions pass by pass, with NSE's file in the evening, into a
throwaway in-memory database:
    CUP_TEST_DATA=<sample.json> python test_cupid_share.py
Needs mongomock. Paper only: nothing here touches the real ledger, and no site is asked."""
import gzip
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta
from pathlib import Path

SRC = os.getenv("CUP_TEST_DATA")
if not SRC:
    sys.exit("skipped: CUP_TEST_DATA is not set")
X = json.loads(Path(SRC).read_text(encoding="utf-8"))
DAYS, START = sorted(X["days"]), X["start"]
TMP = Path(tempfile.mkdtemp(prefix="premium_cup_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), INTRADAY_DATA_DIR=str(TMP / "intraday"), PREMIUM_CUP_START=f"{START}T03:45:00+00:00")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import catalog as C  # noqa: E402
import cupid_share as CUP  # noqa: E402
import cycle as CY  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


IDS, KEY = CUP.IDS, "CUPID"
acc = [a for a in C.ACCOUNTS if a.source == C.CUP]
check("five accounts on their own market key", tuple(a.id for a in acc) == IDS and all([tuple(b) for b in a.books] == [(KEY, "v1")] for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("no other strategy has these ids", not any(i in getattr(R.YCS, "STRATEGIES", {}) for i in IDS))
check("Rs 10 lakh each, from their own start", all(C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == CUP.CAPITAL == 1_000_000 and SG._start_of(KEY, a).timestamp() == S.CUP_START_T for a in acc))
check("in rupees, no borrowing, no 5x", C.MONEY[KEY].ccy == "INR" and C.MONEY[KEY].margin == 1.0 and not L._equity_intraday(KEY) and L._leverage(KEY) == 1.0)
check("no pass of the desk runs them", {a.id for a, _mk, _v in C.books_in("cupid")} == set(IDS)
      and not any(a.id in IDS for g in ("live", "index", "stocks", "global", "daily", "options", "stocks_top") for a, _mk, _v in C.books_in(g)))
check("shown under Indian equity, daily, on the NSE feed", SG.SEGMENT[KEY] == "in_equity_daily" and SG.FEED_OF[KEY] == "NSE" and C.LABEL[KEY].startswith("NSE"))
check("the names are the module's", all(CUP.NAMES[a.id] in a.name for a in acc), str([a.name for a in acc]))
check("the index pass is the one before it, with the five in front", CY.GROUPS["index"] is CY.run_index_and_shares and set(CY.GROUPS) == {"live", "index", "stocks", "global", "daily"})

# ── the seed as it was on the evening before the start; no site is asked; the feed is the day's real candles up to the minute ──
with np.load(CUP.SEED) as z:
    n0 = sum(str(d) < START for d in z["d"])
    np.savez(TMP / "seed.npz", d=z["d"][:n0], p=z["p"][:n0])
CUP.SEED = TMP / "seed.npz"
asked = []


def no_site(url):
    asked.append(url)
    raise OSError("no site in this test")


CUP._get = no_site
NOW = {"t": None, "feed": True}
CY.F.today_bars = lambda _g: {"stocks": {"CUPID": [r for r in X["days"].get(NOW["t"].date().isoformat(), {"rows": []})["rows"] if r[0] <= NOW["t"].timestamp()]}} if NOW["feed"] else {}
KEPT = Path(S.DATA) / "high_grade" / "daily"
KEPT.mkdir(parents=True, exist_ok=True)
db = mongomock.MongoClient().db
L.update_accounts(db, list(IDS))                                      # what the desk does when it starts
db.premium_trades.insert_one({"_id": "other|NSE5|1", "acct": "other", "book": "other|NSE5", "mkt": "NSE5", "open": True, "sealed": False, "entry_t": 1, "pnl": 1.0, "qty": 1})


def at(day, hhmm):
    return datetime.fromisoformat(f"{day}T{hhmm}:00+05:30")


def run(day, hhmm):
    NOW["t"] = at(day, hhmm)
    return CY._run_cupid(db, NOW["t"])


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
    if last is not None:
        CY.F.LIVE_LAST["NSE"] = int(last.timestamp())
        SG._refresh(db, "stocks", {})
    L.note_cycle(db, group, True, 1.0, {})
    SG._refresh(db, group, {})
    return {i: db.premium_meta.find_one({"_id": "status"})["books"][i][0] for i in IDS}


before = (datetime.fromisoformat(START) - timedelta(days=1)).date().isoformat()
check("the evening before the start: no trade, no error", run(before, "18:00") == {} and db.premium_trades.count_documents({"acct": {"$in": list(IDS)}}) == 0)
rows = nap(at(before, "18:00"))
check("and every row says what it waits for", all(r["state"] in ("armed", "running") for r in rows.values()) and "Buys at the open" in rows["CUP-01"]["reason"], str({i: (r["state"], r["reason"][:75]) for i, r in rows.items()}))
sealed, seen, moved, late, uneven, states, n, prev = {}, {}, [], [], 0.0, {}, 0, 0.0
for k, day in enumerate(DAYS):
    for hm in ("08:50", "09:21", "10:21", "14:06", "15:21", "15:41", "20:10"):
        if hm == "20:10":
            (KEPT / f"{day}.csv.gz").write_bytes(gzip.compress(X["days"][day]["csv"].encode("latin1")))
        err = run(day, hm)
        if err or k < 3 and CY._run_cupid(db, NOW["t"]):
            check(f"{day} {hm} worked out", False, str(err))
        n += 1
        docs = {d["_id"]: d for d in db.premium_trades.find({"acct": {"$in": list(IDS)}})}
        [bson.encode(d) for d in docs.values()]
        bson.encode({"s": R.LAST_SIGNALS, "p": db.premium_meta.find_one({"_id": "status"})["cupid_share"]})
        for i, d in sealed.items():
            if docs.get(i) is None or any(docs[i][x] != d[x] for x in ("entry", "exit", "qty", "pnl", "reason")):
                moved.append((day, hm, i))
        for i, d in docs.items():
            if i not in seen and d["entry_t"] < prev - 400:
                late.append((day, hm, i))
        for i in seen:
            if i not in docs:
                moved.append((day, hm, "gone", i))
        seen, sealed, prev = docs, {i: d for i, d in docs.items() if d["sealed"]}, NOW["t"].timestamp()
        page = db.premium_meta.find_one({"_id": "status"})["cupid_share"]
        for a in db.premium_accounts.find({"_id": {"$in": list(IDS)}}):
            uneven = max(uneven, abs(a["equity"] - page["accounts"][a["_id"]]["value"]))
        if hm in ("10:21", "20:10") and (k % 9 == 0 or day in ("2026-12-16", "2026-12-22", "2026-12-23")):
            rows = nap(NOW["t"], last=NOW["t"] - timedelta(minutes=6) if hm == "10:21" else None)
            for i in IDS:
                states.setdefault((i, rows[i]["state"]), rows[i]["reason"])
                if rows[i]["open"] != sum(d["acct"] == i and d["open"] for d in docs.values()) or (rows[i]["open"] > 0) != (rows[i]["state"] == "in trade"):
                    check(f"{day} {hm} {i} state", False, f"{rows[i]['state']} {rows[i]['open']}: {rows[i]['reason']}")
print("passes", n, "| trades", len(seen), "|", {f"{k[0]} {k[1]}": v[:95] for k, v in states.items()})
check("no recorded trade changes or disappears", not moved, str(moved[:3]))
check("every trade is seen in the pass after it is made", not late, str(late[:3]))
check("the account's money on the desk is the module's to the rupee", uneven <= 1.0, f"{uneven:.2f}")
for i in CUP.SWING:
    got = [[d["date"], None if d["open"] else d["exit_date"], round(d["entry"], 2), None if d["open"] else round(d["exit"], 2), None if d["open"] else d["pnl"]] for d in sorted(seen.values(), key=lambda d: d["entry_t"]) if d["acct"] == i]
    check(f"{i}: the trades are the study's own rules'", len(got) == len(X["want"][i]) and all(g[:4] == w[:4] and (g[4] is None or abs(g[4] - w[4]) < 1) for g, w in zip(got, X["want"][i])), str(got))
check("the first-hour strategy traded and is out every evening", sum(d["acct"] == "CUP-05" for d in seen.values()) >= 5 and all(d["sealed"] and d["date"] == d["exit_date"] for d in seen.values() if d["acct"] == "CUP-05"))
check("no borrowed money: a position is never worth more than the account had", all(d["qty"] * d["entry"] <= db.premium_accounts.find_one({"_id": d["acct"]})["equity"] + 2e5 for d in seen.values())
      and all(d["qty"] * d["entry"] <= 1_000_000 for d in seen.values() if d["date"] == min(x["date"] for x in seen.values() if x["acct"] == d["acct"])))
check("the neighbour's trade is still there", db.premium_trades.count_documents({"_id": "other|NSE5|1"}) == 1)
days_asked = {datetime.strptime(u.split("_full_")[1][:8], "%d%m%Y").date().isoformat() for u in asked if "_full_" in u}
check("NSE is asked only for days whose file is not there (holidays)", not days_asked & set(DAYS), str(sorted(days_asked)))
page = db.premium_meta.find_one({"_id": "status"})["cupid_share"]
check("the page has the five, the lines and the chart", set(page["accounts"]) == set(IDS) and len(page["chart"]) == 130 and all(page["lines"].values()), f"{len(json.dumps(page)) // 1024} KB")

# ── the next session: a holiday, a feed without the share, a feed that stops ──
nxt = "2026-12-28"
run(nxt, "09:41")
rows = nap(at(nxt, "09:41"))
check("no candles anywhere: a holiday, not a fault", {r["state"] for r in rows.values()} == {"no data"}, rows["CUP-01"]["reason"])
rows = nap(at(nxt, "09:41"), last=at(nxt, "09:35"))
check("candles of other shares and none of Cupid: said", {r["state"] for r in rows.values()} == {"stale"}, rows["CUP-01"]["reason"])
rows = nap(at(nxt, "09:20"))
check("the first minutes of a session are quiet", {r["state"] for r in rows.values()} <= {"armed", "running", "in trade"})
X["days"][nxt] = {"rows": [[r[0] + 4 * 86400, *r[1:]] for r in X["days"]["2026-12-24"]["rows"]]}
run(nxt, "10:21")
rows = nap(at(nxt, "10:21"), last=at(nxt, "10:15"))
check("prices come: the rows go on", {r["state"] for r in rows.values()} <= {"armed", "running", "in trade"}, rows["CUP-05"]["reason"])
rows = nap(at(nxt, "11:00"), last=at(nxt, "10:55"))
check("candles that stop in a session are said", {r["state"] for r in rows.values()} == {"stale"}, rows["CUP-05"]["reason"])
# ── refused: a result that lost a sealed trade, one from before the start; an exception ──
same0 = sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))
same = lambda: same0 == sorted((d["_id"], d["pnl"]) for d in db.premium_trades.find({}))                                                                   # noqa: E731
real = CUP.news


def broken(change):
    def f(*a):
        res = real(*a)
        change(res)
        return res
    return f


CUP.news = broken(lambda r: (r["docs"]["CUP-05"].pop(0), r["page"].update(x=1)))
err = run(nxt, "10:21")
check("a result that lost a recorded trade is refused, nothing changes", set(err) == {f"{i}|{KEY}" for i in IDS} and same(), str(err)[:130])
CUP.news = broken(lambda r: r["docs"]["CUP-01"][0].update(date="2020-01-01"))
err = run(nxt, "10:21")
check("a trade from before the start is refused, nothing changes", "before the start" in str(err) and same())
CUP.news = lambda *a: 1 / 0
check("an exception is an error, not a crash", len(run(nxt, "10:21")) == 5 and same())
ran = []
CY.run_index = lambda _db, now: ran.append(now) or {"trades": 5, "errors": {"x": "y"}, "optchain_to": None}
info = CY.GROUPS["index"](db, at(nxt, "10:21"))
check("the index pass runs behind it, with both errors told", len(ran) == 1 and info["trades"] == 5 and info["errors"]["x"] == "y" and f"CUP-01|{KEY}" in info["errors"])
CUP.news = real
run(nxt, "10:21")
NOW["t"] = at(nxt, "10:21")
info = CY.GROUPS["index"](db, NOW["t"])
check("and unchanged when there is nothing to tell", len(ran) == 2 and info == {"trades": 5, "errors": {"x": "y"}, "optchain_to": None})
for i in IDS:
    a = db.premium_accounts.find_one({"_id": i})
    print(i, {k: a.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped", "over_limit")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
