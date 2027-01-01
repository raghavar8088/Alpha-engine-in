"""The other 75 "YouTube Bitcoin" accounts (catalog.BYM; btc_youtube_more.py) through the desk's own plumbing, pass after pass, into a throwaway in-memory
database:
    python test_btc_youtube_more.py                                           made-up minutes (a fixed random walk), all accounts for a whole day, about six minutes
    BYM_TEST_PART=0/4 ...                                                    a quarter of the accounts, so that four can run side by side
    BYM_TEST_REAL=<npz with b_* e_* f_* w_*> BYM_TEST_FROM=2026-12-28T00:00 BYM_TEST_TO=2026-12-31T00:00 python test_btc_youtube_more.py      real minutes
    BYM_TEST_STEP=5                                                           a pass every five minutes instead of every 8 to 19
Needs mongomock. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their money and their start; no other list of bitcoin accounts runs them, and btc_youtube's own sixty are not among them;
2. the passes of the period as the desk meets the minutes: no errors, nothing before the start, nothing taken late, no recorded trade changes its entry,
   changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives;
4. the money: the whole account behind a trade, reinvested;
5. a gap in the desk's passes: what is at most half an hour old is taken, what is older never; without the order flow only its own strategies wait."""

import inspect
import json
import math
import os
import sys
import tempfile
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_bym_"))
HERE = Path(__file__).resolve().parent
REAL = os.getenv("BYM_TEST_REAL")
FROM, TO = os.getenv("BYM_TEST_FROM", "2027-01-06T00:00"), os.getenv("BYM_TEST_TO", "2027-01-07T00:00")
STEP, (PART, PARTS) = int(os.getenv("BYM_TEST_STEP", "0")), map(int, os.getenv("BYM_TEST_PART", "0/1").split("/"))
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_BYM_START"] = f"{FROM}:00+00:00"
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import btc_youtube as BY  # noqa: E402
import btc_youtube_more as BM  # noqa: E402
import btc_youtube_more_rows as ROWS  # noqa: E402
import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import hist_versions as HV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, ok = timezone.utc, S.BYM_START_T, True
END = int(datetime.fromisoformat(TO).replace(tzinfo=UTC).timestamp())


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.BYM]
check("75 strategies as taught, each its own account", len(mine) >= 75 and [a.id for a in mine] == [f"BYT-{s}-V000" for s in ROWS.NAMES] == [v.id for v in BM.VERSIONS]
      and len(C.BY_ID) == len(C.ACCOUNTS) and set(BM.RULES) == set(ROWS.NAMES), str(len(mine)))
check("none of them is one of btc_youtube's sixty, and each keeps its own rule", not {v.sid for v in BY.VERSIONS} & set(ROWS.NAMES)
      and all(BY.RULES[s] is BM.RULES[s] for s in ROWS.NAMES) and len({a.name for a in mine}) == len(mine))
check("the money", all((C.ACCOUNT_MONEY[a.id].notional_pct, C.ACCOUNT_MONEY[a.id].margin) == (1.0, 1.0) and a.id not in C.ACCOUNT_CAPITAL for a in mine) and S.CAPITAL == 1_000_000)
check("all on BTCUSD as taught", all(a.books == (("BTCUSD", "V000"),) for a in mine) and all(v.p is BM.RULES[v.sid][1] for v in BM.VERSIONS))
check("their start is their own, on the status page too", all(SG._start_of("BTCUSD", a).timestamp() == START for a in mine) and S.BYM_START_T != S.BYT_START_T)


def lists() -> tuple[dict, dict]:
    """What the desk's own pass hands to each of its lists: every step of the crypto pass is replaced by one that only notes its accounts."""
    ran, errs, keep = {}, {}, {}
    steps = [n for n, f in vars(CY).items() if n.startswith("_run_") and callable(f) and n != "_run_global" and {"books", "touched"} <= set(inspect.signature(f).parameters)]

    def noted(n):
        return lambda _db, *a, **_k: ran.setdefault(n, []).extend(b[0].id for b in next(x for x in a if isinstance(x, list))) or 0
    new = {(CY, n): noted(n) for n in steps}
    new.update({(F, "update_minutes"): lambda *a, **k: {"new": 0}, (F, "usdinr"): lambda: None, (F, "backfill_delta_candles"): lambda *a, **k: {}, (F, "btc_market"): lambda *a, **k: None,
                (L, "update_accounts"): lambda *a: None, (CY, "_quick_books"): lambda *a: set(), (CY, "YAHOO_EVERY_S"): 1e12,
                (CY, "_btc_replay_from"): lambda db, i, real=CY._btc_replay_from: ran.setdefault("the bitcoin books", []).append(i) or real(db, i)})
    for (o, n), f in new.items():
        keep[o, n] = getattr(o, n)
        setattr(o, n, f)
    try:
        CY._run_global(mongomock.MongoClient().db, datetime(2027, 1, 5, 6, 0, tzinfo=UTC), {}, errs, set())
    finally:
        for (o, n), f in keep.items():
            setattr(o, n, f)
    return ran, errs


(ran, errs), ids = lists(), {a.id for a in mine}
check("only their own runner runs them", set(ran.get("_run_bym", ())) == ids and not any(ids & set(v) for n, v in ran.items() if n != "_run_bym")
      and len(ran.get("_run_byt", ())) >= 60 and len(ran.get("the bitcoin books", ())) >= 1 and not any("BYT" in k or "youtube_more" in k for k in errs),
      f"{ {n: len(v) for n, v in ran.items()} } {errs}")

# -- 2. forward --------------------------------------------------------------------------------------------------------------------
first = (BY.JOIN - BY.WEEK) * 60
if REAL:                                                       # b_ bitcoin and e_ ether minutes, f_ funding, w_ order flow (its t in minutes)
    z = np.load(REAL)
    M = {"BTCUSD": tuple(np.asarray(z["b_" + x]) for x in "tohlcv"), "ETHUSD": tuple(np.asarray(z["e_" + x]) for x in "tohlcv")}
    FUND, FLOW = (np.asarray(z["f_t"]), np.asarray(z["f_r"])), tuple(np.asarray(z["w_" + x], float) for x in "tdv")
else:                                                          # a random walk from the seed's last price, busier by day than by night
    r, M = np.random.default_rng(int(os.getenv("BYM_TEST_SEED", "11"))), {}
    with np.load(BY.SEED) as z:
        last = float(z["C"][-1])
    t = np.arange(first, END, 60)
    busy = 0.55 + 0.45 * np.sin((t % 86400) / 86400 * 2 * np.pi) + 0.5 * (np.sin(t / 86400 / 6) > 0)
    step = r.normal(0.000001, 0.0007, len(t)) * busy
    for coin, px, own in (("BTCUSD", last, 0.0), ("ETHUSD", last / 28, 0.0003)):
        c = np.round(px * np.exp(np.cumsum(step + r.normal(0, own, len(t)) * busy)) * 2) / 2
        o = np.r_[px, c[:-1]]
        w = np.abs(r.normal(0, 0.00025, (2, len(t)))) * c
        M[coin] = (t, o, np.round((np.maximum(o, c) + w[0]) * 2) / 2, np.round((np.minimum(o, c) - w[1]) * 2) / 2, c, r.uniform(1, 900, len(t)))
    FUND = np.arange(first, END, 3600), r.normal(0.004, 0.006, (END - first) // 3600)
    ft = np.arange(first // 300 * 5, END // 60, 5)
    fv = r.uniform(5, 400, len(ft))
    FLOW = ft.astype(float), fv * r.uniform(-1, 1, len(ft)), fv

NOW = [0]


def read(name, first_ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    x = M[next(c for c in ("BTCUSD", "ETHUSD") if F.DELTA_STORES[c] == name)]
    a, k = int(np.searchsorted(x[0], datetime.strptime(first_ym, "%Y-%m").replace(tzinfo=UTC).timestamp())), int(np.searchsorted(x[0], NOW[0] - 60, "right"))
    return tuple(x["tohlcv".index(q)][a:k] for q in cols)


def published(_d=None):
    k = int(np.searchsorted(FUND[0], NOW[0], "right"))
    return FUND[0][:k], FUND[1][:k]


def flow(_path=None):
    k = int(np.searchsorted(FLOW[0] * 60 + 300, NOW[0] - 5, "right"))
    a = int(np.searchsorted(FLOW[0], NOW[0] / 60 - BY.FLOW_DAYS * BY.DAY))
    return tuple(x[a:k] for x in FLOW)


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols, HV.read_funding, BY.read_flow, BY.update_flow = read, published, flow, lambda *a, **k: 0
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
clock = time.time
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))
run = mine[PART::PARTS]
books = [(x, mk, v, False) for x, mk, v in C.books_in("global") if x in run]

NOW[0] = last_minute = int(M["BTCUSD"][0][np.searchsorted(M["BTCUSD"][0], END) - 1])
NOW[0] += 60
whole = BM.open_pass(F, FUND, DATA, START)
whole.settled = lambda v: 0
final = {a.id: whole.run(BM.BY_ID[a.id], [], 0)[0] for a in run}
rnd = np.random.default_rng(1)
passes, x = {START - 1200, START + 60, last_minute + 60}, START + 60
while x < last_minute:                                         # the desk's passes are eight minutes apart, sixteen in NSE hours
    x += STEP * 60 if STEP else int(rnd.integers(8, 20)) * 60
    passes.add(min(x, last_minute + 60))

db, seen, errs, moved, late, early, n, took, oldest = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0, [], 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
for x in sorted(p for p in passes if p <= last_minute + 60):
    NOW[0], t0 = x, clock()
    CY._run_bym(db, books, errs, set())
    took.append(clock() - t0)
    bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.startswith("BYT")}})     # the real database refuses numpy values
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < START
        if old is None:
            bson.encode(d)
            json.dumps({k: v for k, v in d.items() if k != "_id"}, allow_nan=False)          # nor may the page meet a NaN
            late, oldest = late + (d["entry_t"] < x - BM.LATE_S), max(oldest, x - d["entry_t"])
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "unit", "sig")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n = docs, n + 1
count = {a.id: sum(d["acct"] == a.id for d in seen.values()) for a in run}
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{n} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open, {sum(bool(d['sealed']) for d in seen.values())} sealed; {errs} moved {moved} late {late} early {early}; "
      f"oldest entry when first seen {oldest // 60} minutes; a pass takes {np.median(took):.1f}s, the slowest {max(took):.1f}s")
want = {d["_id"]: d for ds in final.values() for d in ds}
same = lambda a, b: all(a[k] == b[k] if not isinstance(a[k], float) or b[k] is None else math.isclose(a[k], b[k], rel_tol=0, abs_tol=2e-5) for k in KEY)      # noqa: E731
odd = sorted(set(want) ^ set(seen)) + [i for i in set(want) & set(seen) if not same(want[i], seen[i])]
check("the same trades as in one go", not odd, f"{len(want)} by {sum(c > 0 for c in count.values())} accounts {odd[:4]}")
check("enough of them to say so", len(want) >= 30 // PARTS and len({d["reason"] for d in want.values()}) >= 3, str(sorted({d["reason"] for d in want.values()})))

# -- 4. the money --------------------------------------------------------------------------------------------------------------------
L.update_accounts(db, sorted(a.id for a in run))
fx = {d["_id"]: d for d in db.premium_trades.find({})}
bad, made = [], 0.0
for a in run:
    doc = db.premium_accounts.find_one({"_id": a.id}) or {}
    cash = float(S.CAPITAL)
    for d in sorted((d for d in fx.values() if d["acct"] == a.id and not d["open"]), key=lambda d: d["exit_t"]):
        cash *= 1 + d["r_net"] * d["unit"] / d["entry"]
    got = doc["capital"] + doc["realised"]
    made += doc["realised"]
    if abs(got / cash - 1) > 1e-3 or doc["skipped"] or doc["over_limit"]:
        bad.append((a.id, round(got), round(cash), doc["skipped"], doc["over_limit"]))
check("the ledger's money is the study's: the whole account a trade, reinvested", not bad, f"{bad[:4]} closed trades made Rs {made:,.0f} together")

# -- 5. a gap in the passes; the order flow ------------------------------------------------------------------------------------------
a = max(run, key=lambda a: count[a.id])
ds = sorted(final[a.id], key=lambda d: d["entry_t"])
gap = ds[len(ds) // 2]
for minutes, taken in ((25, True), (60, False)):               # the desk comes back 25 minutes, and an hour, after the entry
    db2, errs2, NOW[0] = mongomock.MongoClient().db, {}, gap["entry_t"] + minutes * 60
    CY._run_bym(db2, [b for b in books if b[0].id == a.id], errs2, set())
    got = db2.premium_trades.find_one({"_id": gap["_id"]})
    check(f"an entry {minutes} minutes old is {'still' if taken else 'never'} taken", bool(got) is taken and not errs2, a.id)


def down(*_a, **_k):
    raise OSError("no order flow today")


NOW[0] = last_minute + 60
BY.update_flow, BY.read_flow, errs3 = down, (lambda _p: tuple(np.empty(0) for _ in "tdv")), {}
CY._run_bym(mongomock.MongoClient().db, books, errs3, set())
check("without the order flow the others go on", errs3 == {"feed Binance order flow": "no order flow today"}, str(errs3))
BY.open_pass, errs4, before = down, {}, {d["_id"]: d for d in db.premium_trades.find({})}
CY._run_bym(db, books, errs4, set())
check("a fault in the step is noted and changes nothing", set(errs4) == {"btc_youtube_more"} and before == {d["_id"]: d for d in db.premium_trades.find({})}, str(errs4))
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
