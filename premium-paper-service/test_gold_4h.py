"""The four 4-hour gold originals of 25 Dec 2026 (catalog.G56B_IDS; gold_versions.py) through the desk's own plumbing, pass after pass, into a
throwaway in-memory database:
    python -I test_gold_4h.py                                                                     made-up gold minutes (a fixed random walk)
    G4H_TEST_MINUTES=<npz: t o h l c v> G4H_TEST_FROM=2026-10-20 G4H_TEST_TO=2026-12-19 python -I test_gold_4h.py            real ones
Needs mongomock; about a minute. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their money and their own start; the older gold books keep theirs;
2. the seed's 4-hour bars run up to the desk's own minutes without a gap, and give the bars of all minutes in one go;
3. a pass after every 4-hour candle: no errors, nothing before the start, no recorded trade changes its entry, changes after it closed or
   vanishes, and the end holds exactly the trades of one replay in one go;
4. a candle's signal is worked out once and kept; without the seed's file the other gold books go on."""

import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_g4h_"))
HERE = Path(__file__).resolve().parent
REAL = os.getenv("G4H_TEST_MINUTES")
FROM, TO = os.getenv("G4H_TEST_FROM", "2026-12-26"), os.getenv("G4H_TEST_TO", "2027-02-14")
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_G56B_START"] = f"{FROM}T00:00:00+00:00"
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

UTC, START, ok = timezone.utc, S.G56B_START_T, True
ts = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp())      # noqa: E731


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.id in C.G56B_IDS]
old = [a for a in C.ACCOUNTS if a.source == C.G56 and a.id not in C.G56B_IDS and a.id not in getattr(C, "G56C_IDS", ())]
check("four accounts of the gold studies' list, ids unique across the desk", len(mine) >= 4 and all(a.source == C.G56 and a.id in GV.BY_ID for a in mine) and len(C.BY_ID) == len(C.ACCOUNTS))
check("the whole account behind a trade, weekends too", all(C.ACCOUNT_MONEY[a.id].notional_pct == 1.0 and a.id in C.G56_ALL_WEEK for a in mine))
check("a start of their own; the older ones keep theirs", all(SG._start_of("XAUTUSD", a).timestamp() == START for a in mine) and all(SG._start_of("XAUTUSD", a).timestamp() == S.G56_START_T for a in old))
SIDS = [GV.BY_ID[a.id].members[0] for a in mine]
cat, _, _ = GV.factory()
check("on 4-hour candles in the Factory's own catalogue, with its own limits", all(cat[s].timeframe == "4h" == GV.TF_OF[s] and cat[s].htf in (None, "1d") for s in SIDS))

# -- 2. the candles --------------------------------------------------------------------------------------------------------------------
with np.load(GV.SEED) as z:
    seed = {k: z[k] for k in z.files}
desk0 = ts(CV.SINCE_YM + "-01T00:00:00")
check("the seed ends where the desk's minutes begin, without a hole", int(seed["ts"][-1]) + 14400 == desk0 and bool((np.diff(seed["ts"]) == 14400).all()), str(len(seed["ts"])))
if REAL:
    with np.load(REAL) as z:
        whole = {k: np.asarray(z[k]) for k in "tohlcv"}
    k = (whole["t"] >= desk0) & (whole["t"] < ts(TO + "T00:00:00"))
    G = {q: x[k] for q, x in whole.items()}
    every = types.SimpleNamespace(**{q: x[whole["t"] < ts(TO + "T00:00:00")] for q, x in whole.items()})
    a = types.SimpleNamespace(**G)
    check("seed and desk together are the candles of every minute", all(np.allclose(GV.bars(a, tf)[q], GV._buckets(every, tf)[q], rtol=0, atol=1e-9) for tf in GV.SEEDED for q in ("ts", "end", "o", "h", "l", "c", "v")))
else:
    t = np.arange(desk0, ts(TO + "T00:00:00"), 60)
    r = np.random.default_rng(int(os.getenv("G4H_TEST_SEED", "2")))
    busy = 0.6 + 0.4 * np.sin((t % 86400) / 86400 * 2 * np.pi) + 0.7 * (np.sin(t / 86400 / 5) > 0.3)
    c = float(seed["c"][-1]) * np.exp(np.cumsum(r.normal(0, 0.00035, len(t)) * busy))
    o = np.r_[float(seed["c"][-1]), c[:-1]]
    w = np.abs(r.normal(0, 0.00015, (2, len(t)))) * c
    G = {"t": t, "o": o, "h": np.maximum(o, c) + w[0], "l": np.minimum(o, c) - w[1], "c": c, "v": r.uniform(1, 9, len(t)) * busy ** 2}
    b = GV.bars(types.SimpleNamespace(**G), "4h")
    check("no hole between the seed and the desk's candles", bool((np.diff(b["ts"]) == 14400).all()) and len(b["ts"]) >= 600)

# -- 3. forward --------------------------------------------------------------------------------------------------------------------------
NOW = [0]


def read(_name, _ym, cols):
    k = int(np.searchsorted(G["t"], NOW[0] - 60, "right"))
    return tuple(G[c][:k] for c in cols)


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols = read
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))
GV.TF_OF = {s: "4h" for s in SIDS}                             # only their own signals and paper trades
GV.MEMBERS = tuple(SIDS)
books = [(x, mk, v, True) for x, mk, v in C.books_in("global") if x.id in C.G56B_IDS]
flat = {s: min(GV.REPLAY_FROM[s], START - 14400) for s in SIDS} if REAL else dict(GV.REPLAY_FROM)
real_signals, real_trades = GV.signals, GV.factory_trades
if REAL:                                                       # an earlier start than the live one: its replay starts flat before it
    GV.signals = lambda m, B, path, from_t=None: real_signals(m, B, path, flat)
    GV.factory_trades = lambda s, sig, m, b, start_t=None: real_trades(s, sig, m, b, flat[s])
last = int(G["t"][-1]) + 60
rnd = np.random.default_rng(1)
passes = [START - 7200] + [x + 60 * int(rnd.integers(1, 20)) for x in range(START // 14400 * 14400, last - 1200, 14400)] + [last]
db, seen, errs, moved, late, early = mongomock.MongoClient().db, {}, {}, 0, 0, 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
for x in passes:
    NOW[0] = x
    CY._run_g56(db, books, errs, set())
    bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.split("|")[0] in C.G56B_IDS}})
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        was = seen.get(i)
        early += d["entry_t"] < START
        if was is None:
            bson.encode(d)
            late += d["entry_t"] < x - 1200
        else:
            moved += any(was[k] != d[k] for k in ("entry_t", "side", "entry", "target", "unit")) or (not was["open"] and any(was[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen = docs
count = {a.id: sum(d["acct"] == a.id for d in seen.values()) for a in mine}
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{len(passes)} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open; {errs} moved {moved} late {late} early {early}")
m = CV.market(F._read_cols, "")
B = {tf: GV.bars(m, tf) for tf in GV.TF_S}
kept = GV.signals(m, B, DATA / "gold56" / "signals.json")
fresh = GV.signals(m, B, None)
papers = {s: GV.factory_trades(s, fresh[s], m, B["4h"]) for s in SIDS}
want = {d["_id"]: d for a in mine for d in GV.docs(GV.BY_ID[a.id], GV.run(GV.BY_ID[a.id], papers, m, CV.read_funding(DATA), START)[0], m)}
gone = {i for i, d in want.items() if i not in seen}
check("the same trades as in one go", set(seen) <= set(want) and all(all(want[i][k] == seen[i][k] for k in KEY) for i in seen) and all(want[i]["entry_t"] - int(want[i]["_id"].split("|")[3]) > 0 for i in gone),
      f"{len(want)} {count}")
check("enough of them to say so", len(seen) >= 8 and sum(v > 0 for v in count.values()) >= 3)
check("a candle's signal is kept as it was first worked out", kept == fresh, str({s: len(v) for s, v in kept.items()}))
L.update_accounts(db, sorted(a.id for a in mine))
bad = []
for a in mine:
    cash = float(S.CAPITAL)
    for d in sorted((d for d in seen.values() if d["acct"] == a.id and not d["open"]), key=lambda d: d["exit_t"]):
        cash *= 1 + d["r_net"] * d["unit"] / d["entry"]
    doc = db.premium_accounts.find_one({"_id": a.id})
    if abs((doc["capital"] + doc["realised"]) / cash - 1) > 2e-3:
        bad.append((a.id, doc["realised"], cash))
check("the ledger's money: the whole account a trade, reinvested", not bad, str(bad))

# -- 4. without the seed -----------------------------------------------------------------------------------------------------------------
GV.SEED = DATA / "no such file.npz"
errs2, db2 = {}, mongomock.MongoClient().db
CY._run_g56(db2, books, errs2, set())
check("without the seed's file nothing breaks", not errs2, str(errs2))
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
