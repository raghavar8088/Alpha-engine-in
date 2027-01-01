"""The gold studies' originals added on 1 Jan 2027 (catalog.G56C_IDS; gold_versions.py) through the desk's own plumbing, pass after pass, into a throwaway
in-memory database:
    python -I test_gold_originals.py                                                                  made-up gold minutes (a fixed random walk)
    GOR_TEST_MINUTES=<npz: t o h l c v> GOR_TEST_FROM=2026-12-12 GOR_TEST_TO=2026-12-19 python -I test_gold_originals.py         real ones
Needs mongomock; one to two minutes. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their rules, their money and their own start; every older account of the list keeps its own;
2. a pass after every 45-minute candle: no errors, nothing before the start, no recorded trade changes its entry, changes after it closed or vanishes, and the end
   holds exactly the trades of one replay in one go;
3. the strategy's changed version (O006), which was here before, trades the same whether the original has an account or not;
4. the ledger's money: the whole account behind every trade at 1x, reinvested."""

import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_gor_"))
HERE = Path(__file__).resolve().parent
REAL = os.getenv("GOR_TEST_MINUTES")
FROM, TO = os.getenv("GOR_TEST_FROM", "2027-01-02"), os.getenv("GOR_TEST_TO", "2027-01-09")
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_G56C_START"] = f"{FROM}T10:20:00+00:00"                    # in the middle of a candle, as a real start is
if REAL:
    os.environ["PREMIUM_G56_START"] = f"{FROM}T00:00:00+00:00"                  # so that the older versions beside them trade in this window too
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import catalog as C  # noqa: E402
import cci_versions as CV  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import gold_versions as GV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, ok = timezone.utc, S.G56C_START_T, True
ts = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp())      # noqa: E731


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.id in C.G56C_IDS]
old = [a for a in C.ACCOUNTS if a.source == C.G56 and a.id not in C.G56C_IDS]
check("the accounts are in the gold studies' list, ids unique across the desk", {"GLD-SF0205", "GLD-SF0324"} <= {a.id for a in mine} and all(a.source == C.G56 and a.id in GV.BY_ID for a in mine)
      and len(C.BY_ID) == len(C.ACCOUNTS), str([a.id for a in mine]))
check("the original rules: one strategy each, no filter, no changed exit, and no other original of it in the list",
      all(GV.BY_ID[a.id].members == (a.id[4:],) and not GV.BY_ID[a.id].filters and not GV.BY_ID[a.id].exits and sum(b.members == GV.BY_ID[a.id].members and b.vid == "original" for b in GV.BOOKS) == 1 for a in mine))
check("Rs 10 lakh, the whole account behind a trade at 1x, weekends too", S.CAPITAL == 1_000_000 and all(C.ACCOUNT_MONEY[a.id].notional_pct == 1.0 and a.id not in getattr(C, "ACCOUNT_CAPITAL", {}) and a.id in C.G56_ALL_WEEK for a in mine))
own = lambda a: S.G56B_START_T if a.id in C.G56B_IDS else S.G56_START_T             # noqa: E731
check("a start of their own; every older account keeps its own", all(SG._start_of("XAUTUSD", a).timestamp() == START for a in mine) and all(SG._start_of("XAUTUSD", a).timestamp() == own(a) for a in old) and len(old) >= 47, str(len(old)))
SIDS = [GV.BY_ID[a.id].members[0] for a in mine]
cat, _, _ = GV.factory()
check("in the Factory's own catalogue, on the same candles", all(cat[s].timeframe == GV.TF_OF[s] for s in SIDS), str({s: GV.TF_OF[s] for s in SIDS}))

# -- 2. forward --------------------------------------------------------------------------------------------------------------------------
desk0 = ts(CV.SINCE_YM + "-01T00:00:00")
if REAL:
    with np.load(REAL) as z:
        G = {k: np.asarray(z[k]) for k in "tohlcv"}
    k = (G["t"] >= desk0) & (G["t"] < ts(TO + "T00:00:00"))
    G = {q: x[k] for q, x in G.items()}
else:
    with np.load(GV.SEED) as z:
        p0 = float(z["c"][-1])
    t = np.arange(desk0, ts(TO + "T00:00:00"), 60)
    r = np.random.default_rng(int(os.getenv("GOR_TEST_SEED", "6")))
    busy = 0.6 + 0.4 * np.sin((t % 86400) / 86400 * 2 * np.pi) + 0.7 * (np.sin(t / 86400 / 5) > 0.3)
    c = p0 * np.exp(np.cumsum(r.normal(0, 0.00035, len(t)) * busy))
    o = np.r_[p0, c[:-1]]
    w = np.abs(r.normal(0, 0.00015, (2, len(t)))) * c
    G = {"t": t, "o": o, "h": np.maximum(o, c) + w[0], "l": np.minimum(o, c) - w[1], "c": c, "v": r.uniform(1, 9, len(t)) * busy ** 2}
NOW = [0]


def read(_name, _ym, cols):
    k = int(np.searchsorted(G["t"], NOW[0] - 60, "right"))
    return tuple(G[c][:k] for c in cols)


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols = read
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))
THERE = tuple(s for s in SIDS if s in getattr(GV, "KEPT_THERE", ()))                 # kept with the month's top 20 (gold_top20.py)
GV.TF_OF = {s: GV.TF_OF[s] for s in SIDS}                                            # only their own signals and paper trades
GV.MEMBERS = tuple(s for s in SIDS if s not in THERE)
if THERE:
    import gold_top20 as GM
    GM.NEW = THERE
if REAL:                                                       # an earlier start than the live one: a replay that begins later goes back to a day before it
    GV.REPLAY_FROM.update({s: min(GV.REPLAY_FROM[s], START - 86400) for s in SIDS})
sisters = [a for a in C.ACCOUNTS if a.source == C.G56 and a not in mine and GV.BY_ID[a.id].members[0] in SIDS and len(GV.BY_ID[a.id].members) == 1]
pick = lambda accs: [(x, mk, v, True) for x, mk, v in C.books_in("global") if x in accs]       # noqa: E731
last = int(G["t"][-1]) + 60
rnd = np.random.default_rng(1)
passes = [START - 7200, START - 600] + [x + 60 * int(rnd.integers(2, 14)) for x in range(START // 2700 * 2700, last - 900, 2700)] + [last]
passes = sorted({x for x in passes if x <= last})
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")


def forward(accs, folder):
    """The passes of the desk for these accounts, into a database and a folder of their own."""
    S.DATA = DATA / folder
    db, seen, errs, moved, late, early = mongomock.MongoClient().db, {}, {}, 0, 0, 0
    books = pick(accs)
    for x in passes:
        NOW[0] = x
        CY._run_g56(db, books, errs, set())
        docs = {d["_id"]: d for d in db.premium_trades.find({})}
        for i, d in docs.items():
            was = seen.get(i)
            early += d["acct"] in C.G56C_IDS and d["entry_t"] < START
            if was is None:
                bson.encode(d)
                late += d["entry_t"] < x - 1200
            else:
                moved += any(was[k] != d[k] for k in ("entry_t", "side", "entry", "target", "unit")) or (not was["open"] and any(was[k] != d[k] for k in KEY))
        moved += len(set(seen) - set(docs))
        seen = docs
    return db, seen, errs, moved, late, early


db, seen, errs, moved, late, early = forward(mine + sisters, "a")
bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.split("|")[0] in C.G56C_IDS}})
count = {a.id: sum(d["acct"] == a.id for d in seen.values()) for a in mine}
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{len(passes)} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open; {errs} moved {moved} late {late} early {early}")
m = CV.market(F._read_cols, "")
B = {tf: GV.bars(m, tf) for tf in GV.TF_S}
fresh = GV.signals(m, B, None, sids=tuple(SIDS))
papers = {s: GV.factory_trades(s, fresh[s], m, B[GV.TF_OF[s]]) for s in SIDS}
want = {d["_id"]: d for a in mine for d in GV.docs(GV.BY_ID[a.id], GV.run(GV.BY_ID[a.id], papers, m, CV.read_funding(S.DATA), START)[0], m)}
got = {i: d for i, d in seen.items() if d["acct"] in C.G56C_IDS}
gone = {i for i in want if i not in got}
check("the same trades as in one go", set(got) <= set(want) and all(all(want[i][k] == got[i][k] for k in KEY) for i in got) and all(want[i]["entry_t"] - int(want[i]["_id"].split("|")[3]) > 0 for i in gone),
      f"{len(want)} in one go, {count}; not taken because the price came back inside its stop and target later than the desk's 20 minutes: {len(gone)}")
check("no trade was entered on paper before the start", all(int(i.split("|")[3]) >= START for i in got) and any(p["entry_t"] < START for s in SIDS for p in papers[s]))
check("enough of them to say so", all(v >= 5 for v in count.values()), str(count))
L.update_accounts(db, sorted(a.id for a in mine))
bad = []
for a in mine:
    cash = float(S.CAPITAL)
    for d in sorted((d for d in got.values() if d["acct"] == a.id and not d["open"]), key=lambda d: d["exit_t"]):
        cash *= 1 + d["r_net"] * d["unit"] / d["entry"]
    doc = db.premium_accounts.find_one({"_id": a.id})
    if doc["capital"] != 1_000_000 or abs((doc["capital"] + doc["realised"]) / cash - 1) > 2e-3:
        bad.append((a.id, doc["capital"], doc["realised"], cash))
check("the ledger's money: the whole account a trade, reinvested", not bad, str(bad))

# -- 3. their older sisters ---------------------------------------------------------------------------------------------------------------
_db, alone, errs2, *_ = forward(sisters, "b")
check("the changed version that was here before trades the same with and without the original beside it", not errs2 and alone == {i: d for i, d in seen.items() if d["acct"] not in C.G56C_IDS}, f"{len(alone)} trades of {[a.id for a in sisters]}")
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
