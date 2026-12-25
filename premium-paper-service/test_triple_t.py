"""The twenty "Triple T" accounts (catalog.TTT; triple_t.py) through the desk's own plumbing, pass after pass, into a throwaway in-memory
database:
    python -I test_triple_t.py                                                       made-up minutes (a fixed random walk)
    TTT_TEST_LONG=<dir with BTCUSD.npz and ETHUSD.npz> TTT_TEST_FROM=2026-08-01 TTT_TEST_TO=2026-09-01 python -I test_triple_t.py      real ones
Needs mongomock; under a minute. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their money and their start; no other list of bitcoin or ether accounts runs them;
2. the passes of the period as the desk meets the minutes, at most 19 minutes apart around every entry and at random in between:
   no errors, nothing before the start, no recorded trade changes its entry, changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives, and an account at 10x those of its twin;
4. the money: the whole account behind a trade, or ten times it; a liquidation takes all of it and the account trades no more;
5. a gap in the desk's passes is never filled in afterwards; a stored funding rate never changes."""

import io
import json
import math
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_ttt_"))
HERE = Path(__file__).resolve().parent
LONG = os.getenv("TTT_TEST_LONG")
FROM, TO = os.getenv("TTT_TEST_FROM", "2026-12-24"), os.getenv("TTT_TEST_TO", "2027-01-24")
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_TTT_START"] = f"{FROM}T00:00:00+00:00"
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import hist_versions as HV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import triple_t as TT  # noqa: E402

UTC, START, ok = timezone.utc, S.TTT_START_T, True
END = int(datetime.fromisoformat(TO).replace(tzinfo=UTC).timestamp())


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.TTT]
check("an account a rule and coin, and each again at 10x", len(mine) >= 20 and {(r.no, c, x) for r, c, x in map(TT.rule_of, (a.id for a in mine))}
      == {(no, c, x) for no in TT.RULES for c in TT.COINS for x in (1, TT.LEV)} and len(C.BY_ID) == len(C.ACCOUNTS), str(len(mine)))
check("the money", all((C.ACCOUNT_MONEY[a.id].notional_pct, C.ACCOUNT_MONEY[a.id].margin) == ((10.0, 0.1) if a.id.endswith("-10X") else (1.0, 1.0))
                       and a.id not in C.ACCOUNT_CAPITAL for a in mine))
check("each on its own coin", all(a.books == ((TT.rule_of(a.id)[1], "V0"),) for a in mine))
check("their start is their own, on the status page too", all(SG._start_of(a.books[0][0], a).timestamp() == START for a in mine))



def lists() -> tuple[dict, dict]:
    """What the desk's own pass hands to each of its lists."""
    ran = {}
    fake = {n: getattr(CY, n) for n in ("_run_market_books", "_run_yc_btc", "_run_yc_eth", "_run_hv", "_run_th4v", "_run_cci", "_run_g56", "_run_tuned", "_run_goldfut", "_run_ttt", "_run_byt")}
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
check("only their own runner runs them", set(ran.get("_run_ttt", ())) == ids and not any(ids & set(v) for n, v in ran.items() if n != "_run_ttt")
      and len(ran.get("the bitcoin books", ())) >= 1 and not errs,
      f"{ {n: len(v) for n, v in ran.items()} } {errs}")

# -- 2. forward --------------------------------------------------------------------------------------------------------------------
M = {}
for coin, seed in {c: TT.seed_of(c) for c in TT.COINS}.items():
    if LONG:                                                   # the study's own minutes; the seed ends where the test starts
        z = np.load(Path(LONG) / f"{coin}.npz")
        t = np.asarray(z["t"], np.int64)
        a, b = np.searchsorted(t, [START // 60, END // 60])
        M[coin] = (t[a:b] * 60, *(np.asarray(z[x][a:b], float) for x in "ohlcv"))
        cut = seed["bt"] < START // 60
        fund = (np.asarray(z["ft"], np.int64) * 60, np.asarray(z["fr"], float))
    else:                                                      # a random walk that goes on from the seed's last price, busier by day than by night
        r = np.random.default_rng(int(os.getenv("TTT_TEST_SEED", "3")) + len(M))
        t = np.arange(START, END, 60)
        busy = 0.55 + 0.45 * np.sin((t % 86400) / 86400 * 2 * np.pi) + 0.5 * (np.sin(t / 86400 / 6) > 0)
        c = float(seed["C"][-1]) * np.exp(np.cumsum(r.normal(0.000002, 0.00055, len(t)) * busy))
        o = np.r_[float(seed["C"][-1]), c[:-1]]
        w = np.abs(r.normal(0, 0.0002, (2, len(t)))) * c
        M[coin] = (t, o, np.maximum(o, c) + w[0], np.minimum(o, c) - w[1], c, r.uniform(1, 9, len(t)))
        cut = seed["bt"] < START // 60
        fund = (np.arange(START - 30 * 86400, END, 3600), np.full((END - START) // 3600 + 720, 0.004))
    M[coin + " seed"], M[coin + " fund"] = {k: x[cut] for k, x in seed.items()}, fund

NOW = [0]


def read(name, _ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    coin = next(c for c in TT.COINS if F.DELTA_STORES[c] == name)
    k = int(np.searchsorted(M[coin][0], NOW[0] - 60, "right"))
    return tuple(M[coin]["tohlcv".index(x)][:k] for x in cols)


def published(coin):
    ft, fr = M[coin + " fund"]
    k = int(np.searchsorted(ft, NOW[0], "right"))
    return ft[:k], fr[:k]


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols, TT.seed_of = read, lambda coin: M[coin + " seed"]
HV.read_funding, TT.read_funding, keep_update = (lambda _d: published("BTCUSD")), (lambda _d, coin: published(coin)), TT.update_funding
TT.update_funding = lambda *a, **k: 0
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))

NOW[0] = END + 60
books = [(x, mk, v, False) for x, mk, v in C.books_in("global") if x.source == C.TTT]
whole = TT.open_pass(F, {c: M[c + " fund"] for c in TT.COINS}, START)
final = {a.id: whole.run(a.id, {}, 0)[0] for a in mine}
last_minute = min(int(M[c][0][-1]) for c in TT.COINS)
ins = sorted({d["entry_t"] for ds in final.values() for d in ds})
outs = sorted({d["exit_t"] for ds in final.values() for d in ds if d["exit_t"]})
rnd = np.random.default_rng(1)
passes = {START - 1200, START + 60, START + 1260, last_minute + 60}
for t in ins:                                                  # around each entry as the desk does it, every 12 to 19 minutes
    x = t - 25 * 60 + int(rnd.integers(0, 12)) * 60
    while x < t + 25 * 60:
        passes.add(x)
        x += int(rnd.integers(12, 20)) * 60
for t in outs:                                                 # before and after each exit
    passes |= {t - 600, t + 60 * int(rnd.integers(1, 20))}
x = START
while x < last_minute:                                         # and all the way through
    x += int(rnd.integers(120, 420)) * 60
    passes.add(min(x, last_minute + 60))

db, seen, errs, moved, late, early, n = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "setup", "date")
for x in sorted(p for p in passes if p <= last_minute + 60):
    NOW[0] = x
    CY._run_ttt(db, books, errs, set())
    bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.startswith("TTT")}})     # the real database refuses numpy values
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < START
        if old is None:
            bson.encode(d)
            late += d["entry_t"] < x - 1200
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "unit")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n = docs, n + 1
count = {a.id: sum(d["acct"] == a.id for d in seen.values()) for a in mine}
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{n} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open; {errs} moved {moved} late {late} early {early}")
want = {d["_id"]: d for ds in final.values() for d in ds}
same = lambda a, b: all(a[k] == b[k] if not isinstance(a[k], float) else math.isclose(a[k], b[k], rel_tol=0, abs_tol=2e-5) for k in KEY)      # noqa: E731
check("the same trades as in one go", set(want) == set(seen) and all(same(want[i], seen[i]) for i in want), f"{len(want)} {count}")
check("enough of them to say so", len(want) >= 20 and len({d["reason"] for d in want.values()}) >= 3, str(sorted({d["reason"] for d in want.values()})))
twin = lambda i: [(d["entry_t"], d["side"], d["entry"], d["unit"]) for d in sorted((d for d in seen.values() if d["acct"] == i), key=lambda d: d["entry_t"])]      # noqa: E731
check("at 10x the same entries", all(twin(a.id) == twin(a.id + "-10X") for a in mine if not a.id.endswith("-10X")))

# -- 4. the money --------------------------------------------------------------------------------------------------------------------
L.update_accounts(db, sorted(ids))
fx = {d["_id"]: d for d in db.premium_trades.find({})}
bad = []
for a in mine:
    doc = db.premium_accounts.find_one({"_id": a.id}) or {}
    cash, lev = float(S.CAPITAL), TT.rule_of(a.id)[2]
    for d in sorted((d for d in fx.values() if d["acct"] == a.id and not d["open"]), key=lambda d: d["exit_t"]):
        cash *= 1 + lev * d["r_net"] * d["unit"] / d["entry"]
    got = doc["capital"] + doc["realised"]
    if abs(got / cash - 1) > 1e-3:
        bad.append((a.id, round(got), round(cash)))
check("the ledger's money is the backtest's: the whole account a trade, reinvested", not bad, str(bad[:4]))
k = whole.coins["BTCUSD"]
i = len(k.t) // 2
crash = {q: np.array(getattr(k, q)) for q in "ohlc"}
px = float(k.o[i])
for q in "ohlc":
    getattr(k, q)[i + 30:] *= 0.8
x = {"i": i, "side": 1, "in": px, "fee": TT.TAKER, "stop": px * .97, "now": px * .97, "j": i + 60, "out": float(k.o[i + 60]), "why": "stop"}
p1, p10 = TT.priced(k, x, 1), TT.priced(k, x, 10)
for q in "ohlc":
    getattr(k, q)[:] = crash[q]
check("a fall of a fifth takes the whole account at 10x, about 9.5% against it", p10["why"] == "liquidated" and p10["net"] * 10 <= -1 and 0.09 < 1 - p10["out"] / px < 0.1
      and -0.3 < p1["net"] < -0.1 and p1["why"] == "stop", f"{p10['net']:.6f} {p10['out'] / px:.4f} {p1['net']:.4f}")
one = mongomock.MongoClient().db
ten = next(a for a in mine if a.id.endswith("BTC-10X"))
for z, p in ((i, p10), (i + 2000, {**p1, "t": int(k.t[i + 2060])})):
    d = whole.doc(ten.id, "BTCUSD", f"{ten.id}|{z}", {**x, "i": z}, p)
    one.premium_trades.insert_one({**d, "sealed": True})
L.update_accounts(one, [ten.id])
rows = {d["_id"]: d for d in one.premium_trades.find({})}
acc = one.premium_accounts.find_one({"_id": ten.id}) or {}
check("and it trades no more", float(acc.get("equity") or 0) <= 1.0 and not (rows[f"{ten.id}|{i + 2000}"].get("qty") or 0), f"{acc.get('equity')} {rows[f'{ten.id}|{i + 2000}'].get('skip')}")

# -- 5. a gap in the passes; the funding store ------------------------------------------------------------------------------------------
a = max((a for a in mine if not a.id.endswith("-10X")), key=lambda a: count[a.id])
ds = sorted(final[a.id], key=lambda d: d["entry_t"])
gap, db2, errs2 = ds[len(ds) // 2], mongomock.MongoClient().db, {}
NOW[0] = gap["entry_t"] + 3600                                 # the desk comes back an hour after the entry
CY._run_ttt(db2, books, errs2, set())
check("an entry that the desk missed is not taken afterwards", not db2.premium_trades.find_one({"_id": gap["_id"]}) and not errs2)
now, calls = 1_800_000_000, []
rows = [{"time": now // 3600 * 3600 - h * 3600, "open": 0.01 * (h + 1)} for h in range(5)]
real_open = TT.urllib.request.urlopen


def reply(req, timeout=0):
    calls.append(req.full_url)
    return io.BytesIO(json.dumps({"result": rows}).encode())


TT.urllib.request.urlopen, TT.update_funding = reply, keep_update
del TT.read_funding
import importlib  # noqa: E402

importlib.reload(TT)
TT.urllib.request.urlopen = reply
n1 = TT.update_funding(DATA, "ETHUSD", "https://x", "a", now)
rows = [{"time": r["time"], "open": 9.0} for r in rows] + [{"time": now // 3600 * 3600 + 3600, "open": 0.5}]
n2, n3 = TT.update_funding(DATA, "ETHUSD", "https://x", "a", now + 60), TT.update_funding(DATA, "ETHUSD", "https://x", "a", now + 3600)
t, o = TT.read_funding(DATA, "ETHUSD")
TT.urllib.request.urlopen = real_open
check("a funding rate is asked once an hour and never changed", (n1, n2, n3, len(calls)) == (5, 0, 1, 2) and o.tolist() == [0.05, 0.04, 0.03, 0.02, 0.01, 0.5]
      and bool((np.diff(t) == 3600).all()), f"{(n1, n2, n3, len(calls))} {o.tolist()}")
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
