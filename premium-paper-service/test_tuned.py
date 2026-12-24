"""The 400 tuned gold versions and the 50 best of them again at 10x (catalog.TUNED, TUNED10; gold_tuned.py) through the desk's own
plumbing, pass after pass, into a throwaway in-memory database:
    python -I test_tuned.py                                      made-up gold minutes (a fixed random walk, weekends included)
    TUNED_TEST_DATA=<dir with DELTA_XAUTUSD/*.npz> TUNED_TEST_FROM=2026-12-22T06:00:00 python -I test_tuned.py      the desk's own candles
Needs mongomock; about a minute. Paper only: nothing here touches the real ledger.

1. the accounts, their money, their start and their status;
2. nine hours of passes the way the desk meets the minutes, at most 19 minutes apart: no errors, nothing before the start, nothing taken
   more than 20 minutes late, no recorded trade changes its entry, changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives;
4. the accounts at 10x, which start two hours later here: from then on the same trades as their 1x accounts, ten times the size, ten
   times the result; a loss of the whole balance ends the account."""

import collections
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_tuned_"))
HERE = Path(__file__).resolve().parent
FROM = os.getenv("TUNED_TEST_FROM", "2026-12-22T06:00:00")
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_TUNED_START"] = FROM + "+00:00"
os.environ["PREMIUM_TUNED10_START"] = (datetime.fromisoformat(FROM) + timedelta(hours=2)).isoformat() + "+00:00"
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import catalog as C  # noqa: E402
import cci_versions as CV  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import gold_tuned as GT  # noqa: E402
import gold_tuned_rows as RW  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, START10, ok = timezone.utc, S.TUNED_START_T, S.TUNED10_START_T, True
STORE = DATA / "min1" / F.DELTA_STORES["XAUTUSD"]


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.TUNED]
per = collections.Counter(r[1].split("~")[0] for r in RW.ROWS)
check("400 accounts, twenty a strategy, ids unique across the desk", len(mine) == 400 and set(per.values()) == {20} and len(per) == 20
      and len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("the engine runs exactly these", set(GT.BY_ID) == {a.id for a in mine} and all(r[1] in RW.SIGNALS for r in RW.ROWS))
check("each signal is used", {r[1] for r in RW.ROWS} == set(RW.SIGNALS), str(len(RW.SIGNALS)))
check("the money: 1x in equal slices", all(C.ACCOUNT_MONEY[r[0]].notional_pct == 1.0 / r[9] and C.ACCOUNT_MONEY[r[0]].margin == 0.2 for r in RW.ROWS))
check("their start is their own, on the status page too", all(SG._start_of("XAUTUSD", a).timestamp() == START for a in mine))
big = [a for a in C.ACCOUNTS if a.source == C.TUNED10]
check("50 accounts at 10x, each beside its 1x account", len(big) == 50 and {a.id for a in big} == set(GT.TENX) == {f"{i}-10X" for i in RW.TEN} and all(i in GT.BY_ID for i in RW.TEN))
check("their money: ten times, in the same slices; at most half of it is ever margin", all(abs(C.ACCOUNT_MONEY[f"{i}-10X"].notional_pct - 10 * C.ACCOUNT_MONEY[i].notional_pct) < 1e-12
      and C.ACCOUNT_MONEY[f"{i}-10X"].margin * 10 == 0.5 for i in RW.TEN))
check("their start is their own, on the status page too", START10 == START + 7200 and all(SG._start_of("XAUTUSD", a).timestamp() == START10 for a in big))
mine += big
check("not among the gold market's own books", not any(b[0].source in (C.TUNED, C.TUNED10) for b in CY._market_books([(x, mk, v, False) for x, mk, v in C.books_in("global")], "XAUUSD")))
check("the Factory versions trade weekends, the others keep gold's week", {a.id for a in mine if a.id in C.G56_ALL_WEEK} == {a.id for a in mine if a.id.startswith("GLD-SF")})


# -- 2. forward --------------------------------------------------------------------------------------------------------------------
def made_up(seed: int) -> dict:
    """Gold minutes from 23 Sep to 26 Dec 2026, seven days a week: a random walk of about 1% a day."""
    t = np.arange(int(datetime(2026, 9, 23, tzinfo=UTC).timestamp()), int(datetime(2026, 12, 26, tzinfo=UTC).timestamp()), 60)
    r = np.random.default_rng(seed)
    c = 4000 * np.exp(np.cumsum(r.normal(0, 0.00028, len(t))))
    o = np.r_[c[0], c[:-1]]
    w = np.abs(r.normal(0, 0.00012, (2, len(t)))) * c
    return {"t": t, "o": o, "h": np.maximum(o, c) + w[0], "l": np.minimum(o, c) - w[1], "c": c, "v": r.uniform(1, 9, len(t))}


if os.getenv("TUNED_TEST_DATA"):
    shutil.copytree(Path(os.environ["TUNED_TEST_DATA"]) / F.DELTA_STORES["XAUTUSD"], STORE)
else:
    STORE.mkdir(parents=True)
    g = made_up(3)
    ym = pd.to_datetime(g["t"], unit="s").strftime("%Y-%m").to_numpy()
    for k in np.unique(ym):
        np.savez(STORE / f"{k}.npz", **{c: v[ym == k] for c, v in g.items()})

NOW, real_read, kept = [0], F._read_cols, {}


def read(name, first_ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    key = (name, first_ym, tuple(cols))
    if key not in kept:
        kept[key] = [np.asarray(x) for x in real_read(name, first_ym, cols if "t" in cols else (*cols, "t"))]
    t = kept[key][cols.index("t") if "t" in cols else -1]
    k = int(np.searchsorted(t, NOW[0] - 60, "right"))
    return tuple(x[:k] for x in kept[key][:len(cols)])


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
real_final = F.global_final_day
F._read_cols = read
F.global_final_day = lambda name, now=None: real_final(name, at())
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))

books = [(x, mk, v, True) for x, mk, v in C.books_in("global") if x.source in (C.TUNED, C.TUNED10)]
db, seen, errs, moved, late, early, n = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
rnd = np.random.default_rng(1)
x = START - 300
while x < START + 9 * 3600:
    NOW[0] = x
    CY._run_tuned(db, books, errs, set())
    bson.encode({"s": R.LAST_SIGNALS})                # the real database refuses numpy values; mongomock takes them
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < (START10 if d["acct"].endswith("-10X") else START)
        if old is None:
            bson.encode(d)
            late += d["entry_t"] < x - 1200
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "stop", "target")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n, last = docs, n + 1, x
    x += int(rnd.integers(12, 20)) * 60
check(f"no errors in {n} passes", not errs, str(errs)[:300])
check("nothing before the start, nothing late, no trade changed or vanished", (moved, late, early) == (0, 0, 0), str((moved, late, early)))

# -- 3. one replay in one go ---------------------------------------------------------------------------------------------------------
one = GT.open_pass(CV.market(F._read_cols, F.DELTA_STORES["XAUTUSD"]), CV.read_funding(S.DATA), F, None, START, C.MONEY["XAUTUSD"].risk_pct)
want, later = {}, one.since(START10)
for v in GT.VERSIONS:
    want.update({d["_id"]: d for d in one.run(v, {}, 0)[0]})
for v in GT.TENX.values():
    want.update({d["_id"]: d for d in later.run(v, {}, 0)[0]})
same = [k for k in KEY if k not in ("setup", "date")]
other = [k for k in set(want) | set(seen) if k not in want or k not in seen or any(want[k][c] != seen[k][c] for c in same)]
check("the same trades as one replay in one go", not other and len(seen) > 0, f"{len(seen)} trades of {len({d['acct'] for d in seen.values()})} versions, "
      f"{sum(not d['open'] for d in seen.values())} closed; different {len(other)} {other[:3]}")

# -- 4. the accounts at 10x ----------------------------------------------------------------------------------------------------------
by = collections.defaultdict(list)
for d in seen.values():
    by[d["acct"]].append(d)
bare = lambda ds, t0=0: sorted(tuple(d[k] for k in KEY) for d in ds if d["entry_t"] >= t0)      # noqa: E731
check("the same trades as their 1x accounts from their own start on", all(bare(by[f"{i}-10X"]) == bare(by[i], START10) for i in RW.TEN),
      f"{sum(len(by[f'{i}-10X']) for i in RW.TEN)} trades at 10x, {sum(len(by[i]) for i in RW.TEN)} at 1x")
db.premium_trades.delete_many({})
i, leg = RW.TEN[0], dict(mkt="XAUTUSD", sym="XAUTUSD", side=1, date="2026-12-22", exit_date="2026-12-22", stop=None, target=None, unit=40.0, open=False,
                         last=4000.0, setup="buy", rank=None, sealed=True, reason="stop")
for a in (i, f"{i}-10X"):                         # +1%, -0.5%, then a 12% loss of price in one trade
    db.premium_trades.insert_many([{**leg, "_id": f"{a}|{k}", "acct": a, "book": f"{a}|XAUTUSD", "entry": 4000.0, "exit": 4000.0 * (1 + x), "r_net": 100 * x,
                                    "entry_t": START10 + 600 * k, "exit_t": START10 + 600 * k + 300} for k, x in enumerate((0.01, -0.005, -0.12, 0.01))])
L.update_accounts(db, [i, f"{i}-10X"])
t1, t10 = (sorted(db.premium_trades.find({"acct": a}), key=lambda d: d["entry_t"]) for a in (i, f"{i}-10X"))
A1, A10 = (db.premium_accounts.find_one({"_id": a}) for a in (i, f"{i}-10X"))
check("ten times the size and the result: +1% and -0.5% make +10% and -5%", abs(t10[0]["qty"] / t1[0]["qty"] - 10) < 1e-3 and abs(t10[0]["pnl"] - 1e5) < 5
      and abs(t10[1]["pnl"] + 1.1e6 * 0.05) < 5, f"{t10[0]['pnl']:,.0f} and {t10[1]['pnl']:,.0f} rupees")
check("a loss of the whole balance ends the account at 10x, not at 1x", t10[3]["skip"] == "account empty" and A10["equity"] < 0 and not t1[3]["skip"] and A1["equity"] > 8.8e5,
      f"{A10['equity']:,.0f} against {A1['equity']:,.0f}")
shutil.rmtree(DATA, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
