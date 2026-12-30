"""The High Grade Gold accounts (catalog.HGG, high_grade_gold.py) through the desk's own plumbing, replaying recorded days a few minutes at a time, the way
the desk meets them, into a throwaway in-memory database:
    HGG_TEST_DATA=<a copy of the desk's data folder: min1/DELTA_XAUTUSD, funding> python test_high_grade_gold.py [--more: accounts 11 to 20, --r2405: accounts 21 to 40, --r2550: accounts 41 to 60, --r3450: accounts 61 to 80, --r3550: accounts 81 to 100]
Needs mongomock. Paper only: nothing here touches the real ledger."""
import importlib
import json
import os
import random
import shutil
import sys
import tempfile
import time as clock
import types
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SRC = os.getenv("HGG_TEST_DATA")
if not SRC:
    sys.exit("skipped: HGG_TEST_DATA is not set")
START = os.getenv("HGG_TEST_START", "2026-12-20T23:00:00+00:00")
TMP = Path(tempfile.mkdtemp(prefix="premium_hgg_"))
for sub in ("min1/DELTA_XAUTUSD", "funding"):                         # its own copy: nothing is written into the desk's data
    shutil.copytree(Path(SRC) / sub, TMP / "data" / sub, ignore=shutil.ignore_patterns("*.tmp*"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), PREMIUM_HGG_START=START, PREMIUM_HGG_MORE_START=START, PREMIUM_HGG_R2405_START=START, PREMIUM_HGG_R2550_START=START, PREMIUM_HGG_R3450_START=START, PREMIUM_HGG_R3550_START=START)
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import catalog as C  # noqa: E402
import cci_versions as CV  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

NAME = "high_grade_gold_r3550" if "--r3550" in sys.argv else "high_grade_gold_r3450" if "--r3450" in sys.argv else "high_grade_gold_r2550" if "--r2550" in sys.argv else "high_grade_gold_r2405" if "--r2405" in sys.argv else "high_grade_gold_more" if "--more" in sys.argv else "high_grade_gold"
G = importlib.import_module(NAME)
X = getattr(G, "E", G)                                               # accounts 11 to 20 run on a second copy of the first ten's engine
ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


acc = [a for a in C.ACCOUNTS if a.source == C.HGG and (a.id in C.HGG_MORE) == ("--more" in sys.argv) and (a.id in C.HGG_R2405) == ("--r2405" in sys.argv)
       and (a.id in C.HGG_R2550) == ("--r2550" in sys.argv) and (a.id in C.HGG_R3450) == ("--r3450" in sys.argv)
       and (a.id in C.HGG_R3550) == ("--r3550" in sys.argv)]
check("ten accounts on Delta's gold", tuple(a.id for a in acc) == G.IDS and all(a.books == (("XAUTUSD", "1x"),) for a in acc))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at HGG_START_T with Rs 10 lakh", all(SG._start_of("XAUTUSD", a).timestamp() == S.HGG_START_T and C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 for a in acc))
check("no other part of the desk runs them", not [b for b in CY._market_books([(a, "XAUTUSD", "1x", True) for a in acc], "XAUUSD")])

read, fund, real_final = F._read_cols, CV.read_funding(S.DATA), F.btc_final_day
T = read(F.DELTA_STORES["XAUTUSD"], "2026-11", ("t",))[0].astype(np.int64)
END = min(int(T[-1]) + 60, S.HGG_START_T + int(float(os.getenv("HGG_TEST_DAYS", "4")) * 86400))
db, books = mongomock.MongoClient().db, [(a, "XAUTUSD", "1x", True) for a in acc]
db.premium_meta.insert_one({"_id": "fx", "rates": {"2026-12-01": 94.0, "2026-12-22": 95.5}})
X.yahoo_days = lambda s: (_ for _ in ()).throw(RuntimeError("no Yahoo in this test"))
took = []


def cycle(at, wait=60):
    """One pass that starts `wait` seconds after minute `at`."""
    now = float(at + wait)

    def cut(name, first, cols):
        x = read(name, first, ("t", *cols))
        k = int(np.searchsorted(x[0], at))
        return tuple(y[:k] for y in x[1:])
    F._read_cols = cut
    CV.read_funding = lambda _dir: tuple(x[fund[0] < at] for x in fund)
    F.btc_final_day = lambda _now=None: real_final(datetime.fromtimestamp(now, timezone.utc))
    CY.time = types.SimpleNamespace(time=lambda: now)
    errors, touched = {}, set()
    t0 = clock.time()
    CY._run_hgg(db, books, errors, touched, NAME)
    took.append(clock.time() - t0)
    bson.encode({"s": R.LAST_SIGNALS})                                # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    errors.pop(f"{NAME} macro", None)
    if errors:
        check("no errors in a pass", False, str(errors))
    return touched


check("before the start nothing happens", cycle(S.HGG_START_T - 1800) == set() and db.premium_trades.count_documents({}) == 0)
random.seed(4)
at, seen, state, moved, late_seen = S.HGG_START_T, {}, None, 0, 0
while at < END:
    at = min(at + 60 * random.randint(5, 13), END)
    cycle(at)
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        late_seen += old is None and d["entry_t"] < at - 1300
        if old and any(old[f] != d[f] for f in ("entry", "entry_t", "fixed_qty", "side", "setup")) or old and not old["open"] and any(old[f] != d[f] for f in ("exit", "exit_t", "reason", "r_net")):
            moved += 1
            print("changed", old, d)
    moved += len(set(seen) - set(docs))
    seen = docs
state = json.loads(db.premium_meta.find_one({"_id": G.STATE_ID})["state"])
print("passes", len(took), "| seconds a pass: first", round(took[1], 1), "usual", round(float(np.median(took)), 2), "longest", round(max(took), 2), "| trades", len(seen), "open", sum(d["open"] for d in seen.values()))
check("no recorded trade changes or disappears", moved == 0, str(moved))
check("no trade is taken that the desk saw too late", late_seen == 0, str(late_seen))
check("trades were made", len(seen) >= 10)
rows = {x["_id"]: x for x in db.premium_accounts.find({"_id": {"$in": list(G.IDS)}})}
check("the page's money is the account's own", all(abs(rows[i]["realised"] / 1e6 + 1 - state["a"][i]["C"]) < .004 for i in G.IDS), str({i: (round(rows[i]["realised"]), round(1e6 * state["a"][i]["C"] - 1e6)) for i in G.IDS}))
by = {}
[by.setdefault(d["acct"], []).append(d) for d in seen.values()]
check("one trade at a time, never above the account's money", all(all(a["exit_t"] is not None and a["exit_t"] <= b["entry_t"] for a, b in zip(q, q[1:])) and all(d["fixed_qty"] * d["entry"] * 94 <= 1.25e6 for d in q)
      for q in (sorted(x, key=lambda d: d["entry_t"]) for x in by.values())))
one = G.new_state(S.HGG_START_T)
F._read_cols = lambda name, first, cols: tuple(y[:int(np.searchsorted(read(name, first, ("t",))[0], END))] for y in read(name, first, cols))
p = G.Pass(F, TMP / "again", tuple(x[fund[0] < END] for x in fund), C.MONEY["XAUTUSD"].risk_pct, END + 60.0)
G.advance(one, p.M, p.signals)
check("one long pass makes the same trades and the same money", all(abs(one["a"][i]["C"] - state["a"][i]["C"]) < 1e-9 and one["a"][i]["n"] == state["a"][i]["n"] for i in G.IDS), str({i: one["a"][i]["n"] for i in G.IDS}))
check("every account has its status", all(f"{i}|XAUTUSD" in R.LAST_SIGNALS for i in G.IDS), str(R.LAST_SIGNALS[f"{G.IDS[0]}|XAUTUSD"]))
before = {d["_id"]: d["r_net"] for d in db.premium_trades.find({})}
db.premium_meta.delete_one({"_id": G.STATE_ID})
errors, touched = {}, set()
CY._run_hgg(db, books, errors, touched, NAME)
check("without the kept state nothing is changed and the desk says so", NAME in errors and not touched and before == {d["_id"]: d["r_net"] for d in db.premium_trades.find({})}, str(errors))
for i in G.IDS[:3]:
    print(i, {k: rows[i].get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct")})
if "--yahoo" in sys.argv:                                             # the real daily numbers, read once
    import high_grade_gold as Y
    Y = importlib.reload(Y)
    print("Yahoo", {s: Y.yahoo_days(s)[-2:] for s, _ in Y.YAHOO})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
