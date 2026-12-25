"""The gold month's top 20 at 10x (catalog.GOLD20; gold_top20.py) through the desk's own plumbing, pass after pass, into a throwaway in-memory
database:
    python -I test_gold_top20.py                                                                                made-up gold minutes (a fixed random walk)
    G20_TEST_MINUTES=<npz: t o h l c v> G20_TEST_FROM=2026-12-16 G20_TEST_TO=2026-12-18 python -I test_gold_top20.py                       real ones
Needs mongomock; about a minute. Paper only: nothing here touches the real ledger or the network.

1. the accounts in the table's order, their money and their own start, the Factory's and the desk's strategies behind them;
2. the money by hand: Rs 1 crore of gold a trade whatever was won or lost, the exchange closes a trade that has eaten the account, and then
   the account is empty;
3. a pass every few minutes: no errors, nothing before the start, no recorded trade changes its entry, changes after it closed or vanishes, and
   the end holds the trades of one replay in one go; CCI-R428's are its book's own; no signal is worked out twice."""

import os
import sys
import tempfile
import time as _time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_g20_"))
HERE = Path(__file__).resolve().parent
REAL = os.getenv("G20_TEST_MINUTES")
FROM, TO = os.getenv("G20_TEST_FROM", "2026-12-26"), os.getenv("G20_TEST_TO", "2026-12-28")
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_GOLD20_START"] = f"{FROM}T00:00:00+00:00"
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
import gold_top20 as GM  # noqa: E402
import gold_versions as GV  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, MK, ok = timezone.utc, S.GOLD20_START_T, "XAUTUSD", True
ts = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp())      # noqa: E731


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.GOLD20]
check("the table's twenty, in its order, ids unique across the desk", [a.id for a in mine] == [r[0] for r in C.GOLD20_STRATEGIES] and len(mine) >= 20 and len(C.BY_ID) == len(C.ACCOUNTS)
      and [GM.BOOKS[a.id].members[0] for a in mine][:3] == ["SF0426", "SF0385", "XI-10"])
check("Rs 1 crore of gold a trade on Rs 10 lakh", all(C.ACCOUNT_MONEY[a.id].value_inr == 1e7 and C.ACCOUNT_MONEY[a.id].margin == 0.05 and a.id not in C.ACCOUNT_CAPITAL for a in mine) and S.CAPITAL * GM.LEV == 1e7)
check("no other account is sized so", all(not m.value_inr for i, m in C.ACCOUNT_MONEY.items() if i not in GM.BOOKS) and all(not m.value_inr for m in C.MONEY.values()))
check("a start of their own", all(SG._start_of(MK, a).timestamp() == START for a in mine))
cat, _, _ = GV.factory()
check("the Factory's ten on the candles of its own catalogue, without a higher one", len(GM.FACTORY) >= 10 and all(cat[s].timeframe == GV.TF_OF[s] and cat[s].htf is None and s in GV.REPLAY_FROM for s in GM.FACTORY))
check("the others have a gold book on this desk", all(any(mk in ("XAUUSD", MK) for mk, _ in C.BY_ID[s].books) for s in GM.MEMBERS if s not in GM.FACTORY))
check("the Factory's and CCI's trade weekends too, the desk's own keep the gold week", {i for i, b in GM.BOOKS.items() if i in C.G56_ALL_WEEK} == {i for i, b in GM.BOOKS.items() if b.members[0].startswith(("SF", "CCI"))})
check("the gold studies' books run without them", not set(GM.NEW) & set(GV.MEMBERS) and set(GM.NEW) | {"SF0426", "SF0355"} == set(GM.FACTORY))

# -- 2. the money by hand ------------------------------------------------------------------------------------------------------------------
t0 = ts("2026-12-01T00:00:00")
n = 600
flat = np.full(n, 4000.0)
low = flat.copy()
low[130] = 3500.0                                  # 12.5% under the second trade
hand = types.SimpleNamespace(t=t0 + 60 * np.arange(n), o=flat, h=flat + 1, l=np.minimum(low, 3999.0), c=flat, v=flat)


def trade(i, j, side, net, is_open=False):
    return {"side": side, "entry_t": t0 + 60 * i, "entry": 4000.0, "stop": 4000.0 - 40 * side, "target": None, "exit_t": None if is_open else t0 + 60 * j, "mark_t": t0 + 60 * j,
            "exit": 4000.0 + side * net, "reason": "x", "unit": 40.0, "gross": net, "net": net, "open": is_open, "paper_t": t0 + 60 * i - 21, "paper_e": 4000.0, "sid": "SF0426"}


book = GM.BOOKS["GLD-SF0426-10X"]
rows = [trade(10, 50, 1, 80.0), trade(100, 200, 1, 500.0), trade(300, 310, -1, 40.0)]
out = GM.tenfold(rows, hand)
led = L.walk(GV.docs(book, out, hand), {"2026-11-30": 90.0}, "2026-12-01")
f = sorted(led["fields"].items(), key=lambda kv: int(kv[0].split("|")[3]))
check("a win of 2% is 20% of the money: Rs 2 lakh", abs(f[0][1]["pnl"] - 2e5) < 1 and abs(f[0][1]["qty"] * 4000 * 90 - 1e7) < 1)
check("the fall of 12.5% takes all of it, on its own minute, before the price came back", out[1]["reason"] == "liquidated" and out[1]["exit_t"] == t0 + 60 * 130 and not out[1]["open"] and abs(f[1][1]["pnl"] + 1.2e6) < 10
      and abs(out[1]["exit"] - 4000 * (1 - 0.12 + 0.005)) < 1e-6, str((out[1]["exit"], f[1][1]["pnl"])))
check("after that the account is empty", f[2][1]["skip"] == "account empty" and f[2][1]["qty"] == 0 and -10 < led["summary"]["equity"] <= 0, str(led["summary"]["equity"]))
two = L.walk(GV.docs(book, GM.tenfold([trade(10, 50, 1, -120.0), trade(200, 250, -1, 60.0)], hand), hand), {"2026-11-30": 90.0}, "2026-12-01")
check("after a loss the next trade is Rs 1 crore again", sorted(round(x["pnl"]) for x in two["fields"].values()) == [-300000, 150000] and two["summary"]["skipped"] == {} and abs(two["summary"]["equity"] - 850000) < 1, str(two["summary"]["equity"]))
big = GM.tenfold([trade(10, 50, -1, -480.0)], hand)[0]
check("a trade can never lose more than there is", big["reason"] == "liquidated" and abs(big["net"] + 400) < .01)
still = GM.tenfold([trade(300, 599, 1, 0.0, True)], hand)[0]
check("an open trade stays open", still["open"] and still["exit_t"] is None)
shut = GM.tenfold([trade(100, 599, 1, 0.0, True)], hand)[0]
check("an open one that was wiped out on the way is closed", not shut["open"] and shut["reason"] == "liquidated")

# -- 3. forward --------------------------------------------------------------------------------------------------------------------------
desk0 = ts(CV.SINCE_YM + "-01T00:00:00")
end = ts(TO + "T00:00:00")
if REAL:
    with np.load(REAL) as z:
        k = (z["t"] >= desk0) & (z["t"] < end)
        G = {q: np.asarray(z[q])[k] for q in "tohlcv"}
else:
    t = np.arange(desk0, end, 60)
    r = np.random.default_rng(int(os.getenv("G20_TEST_SEED", "3")))
    busy = 0.6 + 0.4 * np.sin((t % 86400) / 86400 * 2 * np.pi) + 0.7 * (np.sin(t / 86400 / 5) > 0.3)
    c = 3700 * np.exp(np.cumsum(r.normal(0, 0.00035, len(t)) * busy))
    o = np.r_[3700.0, c[:-1]]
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
books = [(x, mk, v, True) for x, mk, v in C.books_in("global") if x.source == C.GOLD20]
flat_t = {s: START - 3 * 3600 for s in GM.FACTORY}              # an earlier start than the live one, and a short warm-up
runs = [0]
real_signals, real_trades, real_factory = GV.signals, GV.factory_trades, GV.factory
GV.MEMBERS = ("SF0426", "SF0355")                               # of the gold studies' own list only the two that are needed here
GV.signals = lambda m, B, path, from_t=None, sids=None: real_signals(m, B, path, flat_t, sids)
GV.factory_trades = lambda s, sig, m, b, start_t=None: real_trades(s, sig, m, b, flat_t[s])


def counted():
    cat, regime, evaluate = real_factory()

    def one(*a):
        runs[0] += 1
        return evaluate(*a)
    return cat, regime, one


GV.factory = counted
rnd = np.random.default_rng(1)
SRC = {}                                                        # made-up books of the ten desk strategies: a trade now and then, 8 dollars of stop, 12 of target, five hours
for s in GM.MEMBERS:
    if s in GM.FACTORY:
        continue
    key, x, rows = next(f"{s}|{mk}" for mk, _ in C.BY_ID[s].books if mk in ("XAUUSD", MK)), START - 86400, []
    while True:
        x += 60 * int(rnd.integers(60, 700))
        i = int(np.searchsorted(G["t"], x))
        if i >= len(G["t"]) - 2:
            break
        side, e = int(rnd.choice([-1, 1])), float(G["o"][i])
        z = min(len(G["t"]) - 1, i + 300)
        hit = np.flatnonzero((G["l"][i:z] <= e - 8) if side > 0 else (G["h"][i:z] >= e + 8))
        win = np.flatnonzero((G["h"][i:z] >= e + 12) if side > 0 else (G["l"][i:z] <= e - 12))
        q = min([z] + [i + int(a[0]) for a in (hit, win) if len(a)])
        px = e - 8 * side if len(hit) and q == i + int(hit[0]) else e + 12 * side if q < z else float(G["o"][q])
        rows.append({"book": key, "acct": s, "side": side, "entry_t": int(G["t"][i]), "entry": e, "stop": e - 8 * side, "target": e + 12 * side, "exit_t": int(G["t"][q]), "exit": px,
                     "reason": "time" if q == z else "stop" if px * side < e * side else "target", "unit": 8.0, "r_net": side * (px - e) / 8 - .1, "r_gross": side * (px - e) / 8})
        x = int(G["t"][q])
    SRC[s] = rows


def desk_books(db):
    """The ten strategies' own books as they stand now: entered before now, still open when their exit is ahead."""
    db.premium_trades.delete_many({"acct": {"$in": list(SRC)}})
    for s, rows in SRC.items():
        for q in rows:
            if q["entry_t"] + 60 <= NOW[0]:
                is_open = q["exit_t"] + 60 > NOW[0]
                now = float(G["c"][int(np.searchsorted(G["t"], NOW[0] - 60, "right")) - 1])
                g = q["side"] * (now - q["entry"]) / 8
                db.premium_trades.insert_one({**q, "_id": f"{q['book']}|{q['entry_t']}", "open": is_open, "sealed": False, **({"exit_t": None, "exit": now, "reason": "open", "r_net": g - .1, "r_gross": g} if is_open else {})})


last = int(G["t"][-1]) + 60
passes = [START - 3600]
while passes[-1] < last - 1200:
    passes.append(max(passes[-1], START - 600) + 60 * int(rnd.integers(6, 19)) + int(rnd.integers(0, 59)))
passes.append(last)
db, seen, errs, moved, late, early, secs = mongomock.MongoClient().db, {}, {}, 0, 0, 0, []
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
for x in passes:
    NOW[0] = x
    desk_books(db)
    a = _time.perf_counter()
    CY._run_gold20(db, books, errs, set())
    secs.append(_time.perf_counter() - a)
    bson.encode({"s": {k: v for k, v in R.LAST_SIGNALS.items() if k.split("|")[0] in GM.BOOKS}})
    docs = {d["_id"]: d for d in db.premium_trades.find({"acct": {"$in": list(GM.BOOKS)}})}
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
      f"{len(passes)} passes, {len(seen)} trades, {sum(d['open'] for d in seen.values())} open; {errs} moved {moved} late {late} early {early}; a pass {np.median(secs):.2f}s, the longest {max(secs):.2f}s")
n_runs = runs[0]
m = CV.market(F._read_cols, "")
fund = CV.read_funding(DATA)
desk_books(db)
seen_books = lambda key: list(db.premium_trades.find({"book": key}))      # noqa: E731
(DATA / "one_go").mkdir()
papers = GM.papers(m, DATA / "one_go", seen_books)
want = {d["_id"]: d for a in mine for d in GM.run(a.id, papers, m, fund, START, (), 0)[0]}
gone = {i for i in want if i not in seen}
check("the same trades as in one go", set(seen) <= set(want) and all(all(want[i][k] == seen[i][k] for k in KEY) for i in seen) and all(want[i]["entry_t"] >= last - 1200 or want[i]["entry_t"] - int(want[i]["_id"].split("|")[3]) > 600 for i in gone),
      f"{len(want)} against {len(seen)}; only in one go: {sorted(gone)[:3]}")
check("every signal worked out once", runs[0] == 2 * n_runs, f"{n_runs} then {runs[0] - n_runs}")
check("enough of them to say so", len(seen) >= 40 and sum(v > 0 for v in count.values()) >= 14, str(count))
r428 = sorted((d for d in seen.values() if d["acct"] == "GLD-CCI-R428-10X"), key=lambda d: d["entry_t"])
own = [q for q in SRC["CCI-R428"] if START <= q["entry_t"] and q["entry_t"] + 60 <= last]
check("CCI-R428's are its book's own trades, once", [d["entry_t"] for d in r428] == [q["entry_t"] for q in own] and all(abs(d["r_net"] * d["unit"] - q["r_net"] * 8) < 1e-4 for d, q in zip(r428, own) if not d["open"]), str(len(r428)))
kept = {p.name for p in (DATA / "gold56").glob("*.json")}
check("the signals of the two lists are kept apart", kept == {"signals.json", "month_top20.json"}, str(kept))
L.update_accounts(db, sorted(a.id for a in mine))
bad = []
for a in mine:
    ds = [d for d in seen.values() if d["acct"] == a.id]
    doc = db.premium_accounts.find_one({"_id": a.id})
    money = float(S.CAPITAL) + sum(1e7 * d["r_net"] * d["unit"] / d["entry"] for d in ds)
    if abs(doc["equity"] - money) > 5 and not doc["skipped"]:
        bad.append((a.id, doc["equity"], money))
check("the ledger's money: Rs 1 crore a trade, added up", not bad, str(bad))
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
