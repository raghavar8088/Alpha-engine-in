"""The sixty "YouTube Bitcoin" accounts (catalog.BYT; btc_youtube.py) through the desk's own plumbing, pass after pass, into a throwaway in-memory
database:
    python -I test_btc_youtube.py                                             made-up minutes (a fixed random walk), a day
    BYT_TEST_PART=0/4 ...                                                     a quarter of the accounts, so that four can run side by side
    BYT_TEST_REAL=<npz with b_* e_* f_* w_*> BYT_TEST_FROM=2026-12-17 BYT_TEST_TO=2026-12-20 python -I test_btc_youtube.py      real minutes
Needs mongomock. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their money and their start; no other list of bitcoin accounts runs them;
2. the passes of the period as the desk meets the minutes, at most 19 minutes apart: no errors, nothing before the start, no recorded trade changes
   its entry, changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives;
4. the money: the whole account behind a trade, five times it where the rule says so;
5. a gap in the desk's passes is never filled in afterwards; without the order flow only its own strategies wait; stored order flow never changes."""

import io
import json
import math
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_byt_"))
HERE = Path(__file__).resolve().parent
REAL = os.getenv("BYT_TEST_REAL")
FROM, TO = os.getenv("BYT_TEST_FROM", "2026-12-26"), os.getenv("BYT_TEST_TO", "2026-12-27")
PART, PARTS = map(int, os.getenv("BYT_TEST_PART", "0/1").split("/"))
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_BYT_START"] = f"{FROM}T00:00:00+00:00"
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import btc_youtube as BY  # noqa: E402
import btc_youtube_rows as ROWS  # noqa: E402
import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import hist_versions as HV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, ok = timezone.utc, S.BYT_START_T, True
END = int(datetime.fromisoformat(TO).replace(tzinfo=UTC).timestamp())


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.BYT]
check("fifty versions and ten as taught, each its own account", len(ROWS.BEST50) >= 50 and len(ROWS.TAUGHT) >= 10
      and [a.id for a in mine] == [v.id for v in BY.VERSIONS] and len(C.BY_ID) == len(C.ACCOUNTS), str(len(mine)))
check("each version changes only settings its strategy has", all(set(x) <= set(BY.RULES[s][1]) | {"sess", "wk", "trend", "vol", "dirn", "slm", "slf", "rr1", "rr2", "f1", "bea",
      "ber", "trk", "mh", "hs", "dmax", "tlm"} for s, _, x in ROWS.BEST50) and set(ROWS.CHANGED) == {x[0] for x in ROWS.BEST50} and {v.sid for v in BY.VERSIONS} <= set(ROWS.NAMES))
check("the money", all((C.ACCOUNT_MONEY[a.id].notional_pct, C.ACCOUNT_MONEY[a.id].margin) == (1.0, 0.2 if "A007-2" in a.id else 1.0) and a.id not in C.ACCOUNT_CAPITAL
                       for a in mine))
check("all on BTCUSD, each its own version", all(a.books == (("BTCUSD", BY.BY_ID[a.id].vid),) for a in mine))
check("their start is their own, on the status page too", all(SG._start_of("BTCUSD", a).timestamp() == START for a in mine))


def lists() -> tuple[dict, dict]:
    """What the desk's own pass hands to each of its lists."""
    ran = {}
    fake = {n: getattr(CY, n) for n in ("_run_market_books", "_run_yc_btc", "_run_yc_eth", "_run_hv", "_run_th4v", "_run_cci", "_run_g56", "_run_tuned", "_run_goldfut",
                                        "_run_gold20", "_run_ttt", "_run_byt")}
    for n in fake:
        setattr(CY, n, (lambda n: lambda db, *a, **k: ran.setdefault(n, []).extend(b[0].id for b in next(x for x in a if isinstance(x, list))) or 0)(n))
    keep = {(o, n): getattr(o, n) for o, n in ((F, "update_minutes"), (F, "usdinr"), (F, "backfill_delta_candles"), (F, "btc_market"), (L, "update_accounts"), (CY, "_quick_books"),
                                              (CY, "YAHOO_EVERY_S"), (CY, "_btc_replay_from"))}
    F.update_minutes, F.usdinr, F.backfill_delta_candles, F.btc_market = (lambda *a, **k: {"new": 0}), (lambda: None), (lambda *a, **k: {}), (lambda *a, **k: None)
    L.update_accounts, CY._quick_books, CY.YAHOO_EVERY_S = (lambda *a: None), (lambda *a: set()), 1e12
    CY._btc_replay_from = lambda db, i, real=CY._btc_replay_from: ran.setdefault("the bitcoin books", []).append(i) or real(db, i)
    errs = {}
    try:
        CY._run_global(mongomock.MongoClient().db, datetime(2027, 1, 5, 6, 0, tzinfo=UTC), {}, errs, set())
    finally:
        for n, f in fake.items():
            setattr(CY, n, f)
        for (o, n), f in keep.items():
            setattr(o, n, f)
    return ran, errs


(ran, errs), ids = lists(), {a.id for a in mine}
check("only their own runner runs them", set(ran.get("_run_byt", ())) == ids and not any(ids & set(v) for n, v in ran.items() if n != "_run_byt")
      and len(ran.get("the bitcoin books", ())) >= 1 and not errs, f"{ {n: len(v) for n, v in ran.items()} } {errs}")

# -- 2. forward --------------------------------------------------------------------------------------------------------------------
first = (BY.JOIN - BY.WEEK) * 60
if REAL:                                                       # b_ bitcoin and e_ ether minutes, f_ funding, w_ order flow (its t in minutes)
    z = np.load(REAL)
    M = {"BTCUSD": tuple(np.asarray(z["b_" + x]) for x in "tohlcv"), "ETHUSD": tuple(np.asarray(z["e_" + x]) for x in "tohlcv")}
    FUND, FLOW = (np.asarray(z["f_t"]), np.asarray(z["f_r"])), tuple(np.asarray(z["w_" + x], float) for x in "tdv")
else:                                                          # a random walk from the seed's last price, busier by day than by night
    r, M = np.random.default_rng(int(os.getenv("BYT_TEST_SEED", "7"))), {}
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
keep_read, keep_update, keep_flow = F._read_cols, BY.update_flow, BY.read_flow
F._read_cols, HV.read_funding, BY.read_flow, BY.update_flow = read, published, flow, lambda *a, **k: 0
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))
run = mine[PART::PARTS]
books = [(x, mk, v, False) for x, mk, v in C.books_in("global") if x in run]

NOW[0] = last_minute = int(M["BTCUSD"][0][np.searchsorted(M["BTCUSD"][0], END) - 1])
NOW[0] += 60
whole = BY.open_pass(F, FUND, DATA, START)
whole.settled = lambda v: 0
final = {a.id: whole.run(BY.BY_ID[a.id], [], 0)[0] for a in run}
rnd = np.random.default_rng(1)
passes, x = {START - 1200, START + 60, last_minute + 60}, START + 60
while x < last_minute:                                         # the desk's passes are eight minutes apart, one can be missed
    x += int(rnd.integers(8, 20)) * 60
    passes.add(min(x, last_minute + 60))

db, seen, errs, moved, late, early, n = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
for x in sorted(p for p in passes if p <= last_minute + 60):
    NOW[0] = x
    CY._run_byt(db, books, errs, set())
    bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.startswith("BYT")}})     # the real database refuses numpy values
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < START
        if old is None:
            bson.encode(d)
            json.dumps({k: v for k, v in d.items() if k != "_id"}, allow_nan=False)          # nor may the page meet a NaN
            late += d["entry_t"] < x - 1200
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "unit", "sig")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n = docs, n + 1
count = {a.id: sum(d["acct"] == a.id for d in seen.values()) for a in run}
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{n} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open, {sum(bool(d['sealed']) for d in seen.values())} sealed; {errs} moved {moved} late {late} early {early}")
want = {d["_id"]: d for ds in final.values() for d in ds}
same = lambda a, b: all(a[k] == b[k] if not isinstance(a[k], float) or b[k] is None else math.isclose(a[k], b[k], rel_tol=0, abs_tol=2e-5) for k in KEY)      # noqa: E731
odd = sorted(set(want) ^ set(seen)) + [i for i in set(want) & set(seen) if not same(want[i], seen[i])]
check("the same trades as in one go", not odd, f"{len(want)} by {sum(c > 0 for c in count.values())} accounts {odd[:4]}")
check("enough of them to say so", len(want) >= 30 // PARTS and len({d["reason"] for d in want.values()}) >= 3, str(sorted({d["reason"] for d in want.values()})))

# -- 4. the money --------------------------------------------------------------------------------------------------------------------
L.update_accounts(db, sorted(a.id for a in run))
fx = {d["_id"]: d for d in db.premium_trades.find({})}
bad = []
for a in run:
    doc = db.premium_accounts.find_one({"_id": a.id}) or {}
    cash = float(S.CAPITAL)
    for d in sorted((d for d in fx.values() if d["acct"] == a.id and not d["open"]), key=lambda d: d["exit_t"]):
        cash *= 1 + d.get("size_x", 1.0) * d["r_net"] * d["unit"] / d["entry"]
    got = doc["capital"] + doc["realised"]
    if abs(got / cash - 1) > 1e-3 or doc["skipped"] or doc["over_limit"]:
        bad.append((a.id, round(got), round(cash), doc["skipped"], doc["over_limit"]))
check("the ledger's money is the study's: the whole account a trade, reinvested", not bad, str(bad[:4]))
one, big = mongomock.MongoClient().db, next(a for a in mine if a.id.startswith("BYT-A007-2"))
t0, px, book = START, 50_000.0, []
for k in range(7):                                             # five losing trades, then one at five times the account, then a normal one
    book.append({"_id": f"{big.id}|{k}", "acct": big.id, "book": f"{big.id}|BTCUSD", "mkt": "BTCUSD", "sym": "BTCUSD", "setup": "buy", "side": 1, "date": FROM, "entry_t": t0 + k * 7200,
                 "exit_t": t0 + k * 7200 + 3600, "exit_date": FROM, "entry": px, "stop": px * .98, "target": None, "exit": px * (.98 if k < 5 else 1.04), "reason": "stop",
                 "unit": px * .02, "r_net": -1.0 if k < 5 else 2.0, "open": False, "last": px, "rank": None, "sealed": True, **({"size_x": 5.0} if k == 5 else {})})
one.premium_trades.insert_many(book)
L.update_accounts(one, [big.id])
doc = one.premium_accounts.find_one({"_id": big.id})
check("five times the account where the rule says so", abs((doc["capital"] + doc["realised"]) / (S.CAPITAL * .98 ** 5 * 1.2 * 1.04) - 1) < 1e-4 and not doc["skipped"], str(doc["realised"]))
NOW[0] = END + 60
v = next(v for v in BY.VERSIONS if v.id == big.id)
sizes = [x.get("size", 1.0) for _, _, x in whole.found(v, whole.signals(v), whole.first + BY.WEEK, 5, [])][:1]
check("and it says so after five losing trades in a row", sizes in ([5.0], []), str(sizes))

# -- 5. a gap in the passes; the order flow ------------------------------------------------------------------------------------------
a = max(run, key=lambda a: count[a.id])
ds = sorted(final[a.id], key=lambda d: d["entry_t"])
gap, db2, errs2 = ds[len(ds) // 2], mongomock.MongoClient().db, {}
NOW[0] = gap["entry_t"] + 3600                                 # the desk comes back an hour after the entry
CY._run_byt(db2, [b for b in books if b[0].id == a.id], errs2, set())
check("an entry that the desk missed is not taken afterwards", not db2.premium_trades.find_one({"_id": gap["_id"]}) and not errs2, a.id)


def down(*_a, **_k):
    raise OSError("no order flow today")


BY.update_flow, BY.read_flow, errs3 = down, (lambda _p: tuple(np.empty(0) for _ in "tdv")), {}
db3 = mongomock.MongoClient().db
CY._run_byt(db3, books, errs3, set())
check("without the order flow the others go on", errs3 == {"feed Binance order flow": "no order flow today"}, str(errs3))
BY.update_flow, BY.read_flow = keep_update, keep_flow
now, asked, real_open = 1_800_000_030, [], BY.urllib.request.urlopen


def reply(req, timeout=0):
    asked.append(req.full_url)
    since = int(req.full_url.split("startTime=")[1].split("&")[0]) // 1000
    return io.BytesIO(json.dumps([[s * 1000, "1", "1", "1", "1", str(2.0 + len(asked)), 0, "0", 0, "1.5", "0", "0"] for s in range(since, now + 301, 300)][:1500]).encode())


BY.urllib.request.urlopen = reply
path = DATA / "flow" / "flow_5m.json"
n1 = BY.update_flow(path, "a", now)
one_t, one_d, one_v = BY.read_flow(path)
n2, n3 = BY.update_flow(path, "a", now + 60), BY.update_flow(path, "a", now + 320)
two_t, two_d, two_v = BY.read_flow(path)
BY.urllib.request.urlopen = real_open
check("the order flow: finished candles only, asked once, never changed", n1 == len(one_t) > 1000 and (n2, len(asked)) == (0, 2) and n3 == 1 and one_t[-1] * 60 + 300 <= now - 5
      and np.array_equal(two_t[:len(one_t)], one_t) and np.array_equal(two_v[:len(one_t)], one_v) and bool((np.diff(two_t) == 5).all()) and one_d[0] == 0.0, f"{(n1, n2, n3, len(asked))}")
F._read_cols = keep_read
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
