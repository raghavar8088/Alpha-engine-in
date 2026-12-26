"""The BTC Top Grades accounts (catalog.BTG, btc_top_grades.py) through the desk's own plumbing, replaying recorded days a few minutes at a time, the way
the desk meets them, into a throwaway in-memory database:
    BTG_TEST_DATA=<a copy of the desk's data folder: min1/DELTA_BTCUSD, funding> python test_btc_top_grades.py
Needs mongomock. Paper only: nothing here touches the real ledger."""
import json
import math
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

SRC = os.getenv("BTG_TEST_DATA")
if not SRC:
    sys.exit("skipped: BTG_TEST_DATA is not set")
START = os.getenv("BTG_TEST_START", "2026-12-21T00:00:00+00:00")
TMP = Path(tempfile.mkdtemp(prefix="premium_btg_"))
for sub in ("min1/DELTA_BTCUSD", "funding"):                          # its own copy: nothing is written into the desk's data
    shutil.copytree(Path(SRC) / sub, TMP / "data" / sub, ignore=shutil.ignore_patterns("*.tmp*"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), PREMIUM_BTG_START=START)
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402

import btc_top_grades as G  # noqa: E402
import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import hist_versions as HV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


# ── the accounts ──
acc = [a for a in C.ACCOUNTS if a.source == C.BTG]
check("twenty accounts, ten at 1x and ten at 10x", tuple(a.id for a in acc) == G.IDS and [a.books for a in acc] == [(("BTCUSD", v),) for v in ("1x", "10x") for _ in range(10)])
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("they start at BTG_START_T with Rs 10 lakh", all(SG._start_of("BTCUSD", a).timestamp() == S.BTG_START_T and C.ACCOUNT_CAPITAL.get(a.id, S.CAPITAL) == 1_000_000 for a in acc))
check("the margin is the position over its leverage", all(C.ACCOUNT_MONEY[a.id].margin == (.1 if a.id.endswith("X") else 1.0) for a in acc))
check("teams of up to 36 versions, no share above the whole account", all(len(G.team(i)[0]) <= 36 and all(0 < w <= 1 for _, w in G.team(i)[0]) for i in G.IDS))
check("a leverage for each set", [G.team(i)[1] for i in G.IDS] == [1.0] * 10 + [10.0] * 10)


# ── one trade and one account on small numbers ──
def flat(n, px=100.0):
    return [px] * n, [px] * n, [px] * n, [px] * n


def minutes(o, h, l, c, paid=0.0):
    m = types.SimpleNamespace(a=0, b=len(o), o=o, h=h, l=l, c=c, F=[paid] * len(o))
    return m


o, h, l, c = flat(6)
h[3], l[3] = 111.0, 94.0                                              # one minute that reaches the stop and the target
t = G.opened({"rr1": 2.0}, (1, 0, 0, 0, 0, 95.0, math.nan), 1, 1, 100.0, 0.0)
G.follow(t, {"rr1": 2.0}, minutes(o, h, l, c))
check("a minute that reaches both counts as the stop", (t["j"], t["why"]) == (3, G.STOP) and abs(t["net"] - (95 * (1 - G.STOP_SLIP) / (100 * (1 + G.SLIP)) * (1 - G.TAKER) - 1 - G.TAKER)) < 1e-12, str(t["net"]))
check("the target is twice the stop's distance", t["t1"] == 110.0 and t["risk"] == 5.0)
l[3] = 100.0
t = G.opened({"rr1": 2.0}, (1, 0, 0, 0, 0, 95.0, math.nan), 1, 1, 100.0, 0.0)
G.follow(t, {"rr1": 2.0}, minutes(o, h, l, c))
check("the target pays its price", (t["j"], t["why"], t["px"]) == (3, G.TARGET, 110.0))
t = G.opened({"rr1": 2.0, "mh": 2}, (1, 0, 0, 0, 0, 95.0, math.nan), 1, 1, 100.0, 0.0)
G.follow(t, {"rr1": 2.0, "mh": 2}, minutes(*flat(6)))
check("a trade that lasts too long goes out at the next minute's open", (t["j"], t["why"]) == (3, G.TIME))
check("no trade when the price is already at its stop", G.opened({"rr1": 2.0}, (1, 0, 0, 0, 0, 100.0, math.nan), 1, 1, 100.0, 0.0) is None)


def one(lev, first, second, bars, late=0):
    """An account of two versions, each with one trade: (minute, stop's distance in percent)."""
    who = [k for k, (_, p) in enumerate(G.MEMBERS) if "rk" not in p][:2]
    did = {w: [] for w in who}
    for w, x in zip(who, (first, second)):
        if x:
            tr = G.opened({"rr1": 50.0}, (x[0], 0, 0, 0, 0, bars[0][x[0]] * (1 - x[1] / 100), math.nan), 1, x[0], bars[0][x[0]], 0.0)
            G.follow(tr, {"rr1": 50.0}, minutes(*bars))
            did[w].append(tr)
    a = {"C": 1.0, "pos": [], "dead": None, "n": 0, "skipped": 0, "sig": {}, "done": []}
    G.book(a, tuple((w, 1.0) for w in who), lev, did, minutes(*bars), late)
    return a


a = one(1.0, (1, 5), (3, 5), flat(8))
check("the second version finds the money in the first one's trade", (a["n"], a["skipped"], len(a["pos"])) == (1, 1, 1) and "other trades" in a["sig"]["why"])
a = one(1.0, (1, 5), None, flat(8), late=2)
check("a trade that is seen too late is not taken", (a["n"], a["skipped"]) == (0, 1) and "too late" in a["sig"]["why"])
bars = flat(8)
for k in range(4, 8):
    bars[0][k] = bars[1][k] = bars[2][k] = bars[3][k] = 89.0          # 11% down; the stop is 20% away
a = one(10.0, (1, 20), None, bars)
check("at 10x the exchange closes a buy 11% down, and the account is over", a["dead"] == 4 and a["C"] == 0 and a["done"][0]["why"] == G.FORCED and abs(sum(d["N"] * d["net"] for d in a["done"]) + 1) < 1e-9)
a = one(1.0, (1, 20), None, bars)
check("at normal size the same fall costs 11%", a["dead"] is None and abs(a["C"] + sum(x["A"] for x in a["pos"]) * 89 - (89 / (100 * (1 + G.SLIP)) - G.TAKER)) < 1e-12)

# ── the desk, a few minutes at a time ──
ALL = tuple(np.asarray(x) for x in F._read_cols(F.DELTA_STORES["BTCUSD"], F._ym(G.JOIN * 60), ("t", "o", "h", "l", "c")))
funds, real_final = HV.read_funding(S.DATA), F.btc_final_day
END = min(int(ALL[0][-1]) // 60 + 1, S.BTG_START_T // 60 + int(float(os.getenv("BTG_TEST_DAYS", "2")) * 1440))
db, books = mongomock.MongoClient().db, [(a, "BTCUSD", a.books[0][1], True) for a in acc]
db.premium_meta.insert_one({"_id": "fx", "rates": {"2026-12-01": 94.0, "2026-12-22": 95.5}})
took, late_seen, moved, uneven, big = [], 0, 0, 0.0, 0


def cycle(minute, wait=1):
    """One pass that starts `wait` minutes after the last stored minute."""
    now = (minute + wait) * 60.0
    k = int(np.searchsorted(ALL[0], minute * 60))
    F._read_cols = lambda name, first, cols: tuple(x[:k] for x in ALL)
    HV.read_funding = lambda _dir: tuple(x[funds[0] < minute * 60] for x in funds)
    F.btc_final_day = lambda _now=None: real_final(datetime.fromtimestamp(now, timezone.utc))
    CY.time = types.SimpleNamespace(time=lambda: now)
    errors, touched = {}, set()
    t0 = clock.time()
    CY._run_btg(db, books, errors, touched)
    took.append(clock.time() - t0)
    bson.encode({"s": R.LAST_SIGNALS})                                # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    if touched:
        L.update_accounts(db, sorted(touched))
    if errors:
        check("no errors in a pass", False, str(errors))
    return touched


check("before the start nothing happens", cycle(S.BTG_START_T // 60 - 30) == set() and db.premium_trades.count_documents({}) == 0)
random.seed(int(os.getenv("BTG_TEST_SEED", "4")))
step, at, seen, state = int(os.getenv("BTG_TEST_STEP", "10")), S.BTG_START_T // 60, {}, None
while at < END:
    at = min(at + random.randint(step - 3, step + 3), END)
    cycle(at)
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        if old is None and d["entry_t"] < (at - 20) * 60:
            late_seen += 1
        if old and any(old[f] != d[f] for f in ("entry", "fixed_qty", "side", "setup")) or old and not old["open"] and any(old[f] != d[f] for f in ("exit", "exit_t", "reason", "r_net")):
            moved += 1
    moved += len(set(seen) - set(docs))
    seen = docs
    if kept := db.premium_meta.find_one({"_id": G.STATE_ID}):
        state, big = json.loads(kept["state"]), max(big, len(kept["state"]))
        for x in db.premium_accounts.find({"_id": {"$in": list(G.IDS)}}, {"equity": 1}):
            a = state["a"][x["_id"]]
            uneven = max(uneven, abs(x["equity"] / 1e6 - 1 - sum(d["r_net"] * d["unit"] * d["fixed_qty"] * d["rate"] for d in docs.values() if d["acct"] == x["_id"]) / 1e6))
print("passes", len(took), "| seconds a pass: usual", round(float(np.median(took)), 2), "longest", round(max(took), 2), "| state", big // 1024, "KB | trades", len(seen), "open", sum(d["open"] for d in seen.values()))
check("no recorded trade changes or disappears", moved == 0, str(moved))
check("no trade is taken that the desk saw too late", late_seen == 0, str(late_seen))
check("the account's money is the sum of its trades", uneven < 1e-7, str(uneven))
check("trades were made", len(seen) > 20)

# the same days in one pass
m = G.open_market(F, HV.read_funding(None))
whole = G.new_state(S.BTG_START_T // 60)
G.advance(whole, m, END)
same = all(abs(whole["a"][i]["C"] / state["a"][i]["C"] - 1) < 1e-9 and whole["a"][i]["n"] == state["a"][i]["n"] and len(whole["a"][i]["pos"]) == len(state["a"][i]["pos"]) for i in G.IDS)
check("one long pass makes the same trades and the same money", same, str({i: whole["a"][i]["n"] for i in G.IDS}))
rows = {x["_id"]: x for x in db.premium_accounts.find({"_id": {"$in": list(G.IDS)}})}
last = float(m.cols[3][END - 1 - m.first])
worth = {}
for i in G.IDS:
    a = state["a"][i]
    worth[i] = a["C"] + sum(x["A"] for x in a["pos"]) * last - sum(x["G"] for x in a["pos"]) * state["paid"]
diff = {i: rows[i]["equity"] / 1e6 - worth[i] for i in G.IDS}       # the page counts what selling the open trades would cost: at most 0.07% of each position
check("the page's money is the account's own, less the cost of selling what is open", all(-.0008 * (10 if i.endswith("X") else 1) * 1.6 < d <= 1e-6 for i, d in diff.items()), str({k: round(v, 5) for k, v in list(diff.items())[::5]}))
check("every account has its status", all(f"{i}|BTCUSD" in R.LAST_SIGNALS for i in G.IDS), str(R.LAST_SIGNALS["BTG-01|BTCUSD"]))

# a pass that breaks off before the state is saved is done again; a lost state is never started anew in silence
before = {d["_id"]: d["r_net"] for d in db.premium_trades.find({})}
db.premium_meta.replace_one({"_id": G.STATE_ID}, {"_id": G.STATE_ID, "state": json.dumps(state), "at": 0})
db.premium_meta.delete_one({"_id": G.STATE_ID})
errors, touched = {}, set()
CY._run_btg(db, books, errors, touched)
check("without the kept state nothing is changed and the desk says so", "btc_top_grades" in errors and not touched and before == {d["_id"]: d["r_net"] for d in db.premium_trades.find({})}, str(errors))
for i in ("BTG-01", "BTG-01-10X"):
    r = rows[i]
    print(i, {k: r.get(k) for k in ("equity", "realised", "unrealised", "closed", "open", "win_rate", "max_dd_pct", "margin_used", "exposure", "skipped")})
shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
