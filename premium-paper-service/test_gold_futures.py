"""The 90 gold futures accounts at 10x (catalog.GOLDFUT, 68, and GOLDWIN, the Gold Winners' 22; gold_futures.py) through the desk's own
plumbing, pass after pass, into a throwaway in-memory database:
    python -I test_gold_futures.py                                   made-up gold minutes (a fixed random walk, day and night)
    GOLDFUT_TEST_DATA=<dir with DELTA_XAUTUSD/*.npz> GOLDFUT_TEST_FROM=2026-12-13T20:00:00 python -I test_gold_futures.py      the desk's own candles
Needs mongomock; about a minute. Paper only: nothing here touches the real ledger or the network.

1. the accounts, their money, their start; the study's settings that are not carried out are unused; gold's calendar;
2. four days of passes the way the desk meets the minutes, at most 19 minutes apart: no errors, nothing before the start,
   nothing taken more than 20 minutes late, no recorded trade changes its entry, changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives;
4. ten times the account behind a trade; a liquidation takes all of it and the account trades no more;
5. a silver close is asked once and kept; without Delta's the desk's COMEX feed moves the last one on."""

import json
import os
import shutil
import sys
import tempfile
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_goldfut_"))
HERE = Path(__file__).resolve().parent
FROM = os.getenv("GOLDFUT_TEST_FROM", "2026-12-27T23:00:00")            # their real start
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_GOLDFUT_START"] = FROM + "+00:00"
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
import gold_futures as GF  # noqa: E402
import gold_futures_rows as RW  # noqa: E402
import ledger as L  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC, START, ok = timezone.utc, S.GOLDFUT_START_T, True
STORE = DATA / "min1" / F.DELTA_STORES["XAUTUSD"]


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the accounts -------------------------------------------------------------------------------------------------------------
KINDS = (C.GOLDFUT, C.GOLDWIN)
mine = [a for a in C.ACCOUNTS if a.source in KINDS]
check("68 and 22 accounts, ids unique across the desk, the engine runs exactly these", {a.id for a in mine} == set(GF.BY_ID) and len(C.BY_ID) == len(C.ACCOUNTS)
      and [sum(a.source == k for a in mine) for k in KINDS] == [len(RW.ROWS), len(RW.WINNERS)] == [68, 22], str(len(C.ACCOUNTS)))
check("the money: ten times the account, all of it margin", all((C.ACCOUNT_MONEY[a.id].notional_pct, C.ACCOUNT_MONEY[a.id].margin) == (10.0, 0.1) for a in mine))
check("their start is their own, on the status page too", all(SG._start_of("XAUTUSD", a).timestamp() == START for a in mine))
check("not among the gold market's own books, and on gold's week", not any(a.id in C.G56_ALL_WEEK for a in mine)
      and not any(b[0].source in KINDS for b in CY._market_books([(x, mk, v, False) for x, mk, v in C.books_in("global")], "XAUUSD")))
USED = {1: {"wk": {0, 1}}, 2: {"sk": {0, 2, 3}, "ex": {1, 2, 3, 7}, "pb": {0, 1}}, 4: {"up": {0}, "sd": {0}},
        5: {"dd": {1}}, 6: {"tf": {0}, "vf": {0}, "fr": {0, 1}, "rs": {0}}, 7: {"T": {480, 1440}, "sk": {2}, "tk": {2}, "bk": {1, 2}}, 10: {"mcx": {1}}}
check("no version uses a setting that is not carried out", all(v.p[k] in s for v in GF.VERSIONS for k, s in USED.get(v.no, {}).items())
      and all(v.p["sl"] >= 0 or (v.no, v.p["sl"]) == (5, -1) for v in GF.VERSIONS if "sl" in v.p)
      and all(len(x.split()) == len(RW.SETTINGS[int(i[2:4])].split()) for i, x, _, _ in RW.ROWS + RW.WINNERS))
DAYS = {"2026-12-24": 1185, "2026-12-25": 0, "2026-12-28": 1380, "2027-01-01": 0, "2027-01-18": 1230, "2027-03-26": 0, "2027-06-18": 1140, "2027-07-05": 1230,
        "2027-11-26": 1245, "2027-12-24": 0, "2027-12-31": 1380, "2026-12-26": 0, "2026-12-27": 0, "2023-01-02": 0, "2022-12-26": 0, "2021-12-31": 1380}
check("gold's holidays and early closes", all(GF.shuts((date.fromisoformat(d) - date(1970, 1, 1)).days) == m for d, m in DAYS.items()))


# -- 2. forward --------------------------------------------------------------------------------------------------------------------
def made_up(seed: int) -> dict:
    """Gold minutes from October to the end of 2026, seven days a week: a random walk of about 1.5% a day."""
    t = np.arange(int(datetime(2026, 10, 1, tzinfo=UTC).timestamp()), int(datetime(2027, 1, 1, tzinfo=UTC).timestamp()), 60)
    r = np.random.default_rng(seed)
    c = 3900 * np.exp(np.cumsum(r.normal(0, 0.0004, len(t))))
    o = np.r_[c[0], c[:-1]]
    w = np.abs(r.normal(0, 0.00015, (2, len(t)))) * c
    return {"t": t, "o": o, "h": np.maximum(o, c) + w[0], "l": np.minimum(o, c) - w[1], "c": c, "v": r.uniform(1, 9, len(t))}


if os.getenv("GOLDFUT_TEST_DATA"):
    shutil.copytree(Path(os.environ["GOLDFUT_TEST_DATA"]) / F.DELTA_STORES["XAUTUSD"], STORE)
else:
    STORE.mkdir(parents=True)
    g = made_up(int(os.getenv("GOLDFUT_TEST_SEED", "5")))
    ym = pd.to_datetime(g["t"], unit="s").strftime("%Y-%m").to_numpy()
    for k in np.unique(ym):
        np.savez(STORE / f"{k}.npz", **{c: v[ym == k] for c, v in g.items()})

NOW, real_read, kept, asked = [0], F._read_cols, {}, []


def read(name, first_ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    key = (name, first_ym, tuple(cols))
    if key not in kept:
        kept[key] = [np.asarray(x) for x in real_read(name, first_ym, cols if "t" in cols else (*cols, "t"))]
    t = kept[key][cols.index("t") if "t" in cols else -1]
    k = int(np.searchsorted(t, NOW[0] - 60, "right"))
    return tuple(x[:k] for x in kept[key][:len(cols)])


def silver(_feeds, end):
    """Delta's silver, made up: one price for each close."""
    asked.append(end)
    return 42.0 + (end // 86400 * 7919 % 100) / 50


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols, GF._delta_silver = read, silver
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))

books = [(x, mk, v, True) for x, mk, v in C.books_in("global") if x.source in KINDS]
db, seen, errs, moved, late, early, n = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
rnd = np.random.default_rng(1)
x = START - 1200
while x < START + 96 * 3600:
    NOW[0] = x
    CY._run_goldfut(db, books, errs, set())
    bson.encode({"s": R.LAST_SIGNALS})                # the real database refuses numpy values; mongomock takes them
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < START
        if old is None:
            bson.encode(d)
            late += d["entry_t"] < x - 1200
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "target", "unit")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n, last = docs, n + 1, x
    x += int(rnd.integers(12, 20)) * 60
check(f"no errors in {n} passes", not errs, str(errs)[:300])
check("nothing before the start, nothing late, no trade changed or vanished", (moved, late, early) == (0, 0, 0), str((moved, late, early)))
kept_closes = json.loads((DATA / "gold_futures" / "silver.json").read_text()) if asked else {}
check("each close's silver asked once and kept", len(asked) == len(set(asked)) == len(kept_closes), str(len(asked)))

# -- 3. one replay in one go ---------------------------------------------------------------------------------------------------------
NOW[0] = last
one = GF.open_pass(F, CV.read_funding(S.DATA), DATA / "gold_futures" / "silver.json", START)
want = {d["_id"]: d for v in GF.VERSIONS for d in one.run(v, {}, 0)[0]}
other = [k for k in set(want) | set(seen) if k not in want or k not in seen or any(want[k][c] != seen[k][c] for c in KEY)]
won = {i for i, *_ in RW.WINNERS}
print("     of them the Gold Winners' own:", sum(d["acct"] in won for d in seen.values()), "trades of", len({d["acct"] for d in seen.values()} & won), "accounts; by strategy",
      {n: sum(d["acct"][:4] == n for d in seen.values()) for n in sorted({d["acct"][:4] for d in seen.values()})})
check("the same trades as one replay in one go", not other and len(seen) >= 10, f"{len(seen)} trades of {len({d['acct'] for d in seen.values()})} accounts, "
      f"{sum(not d['open'] for d in seen.values())} closed; different {len(other)} {other[:3]}")
check("in gold's own days", all(one.m.seen[np.searchsorted(one.m.t, d["entry_t"])] for d in seen.values()))

# -- 4. the money ----------------------------------------------------------------------------------------------------------------------
t = START // 60 * 60 + 60 * np.arange(3 * 1440)
c = np.full(len(t), 4000.0)
c[1000:2000] = 4040.0                             # +1%, then a fall of 12% that ends 11% down
c[2000:2200] = 3520.0
c[2200:] = 3560.0
o = np.r_[c[0], c[:-1]]
m = GF.Market(t, o, np.maximum(o, c), np.minimum(o, c), c, GF.seed())
leg = lambda i, j: {"i": i, "side": 1, "ep": float(m.o[i]), "st": 0.0, "now": 0.0, "tg": 0.0, "atr": 40.0, "order": False, "j": j, "xp": float(m.o[j]), "why": "time",      # noqa: E731
                    "close": False}
P, v, none = GF.Pass(m, (np.empty(0, np.int64), np.empty(0)), int(t[0])), GF.VERSIONS[0], db.premium_trades.delete_many({})
for k, x in enumerate((leg(10, 1500), leg(1600, 2400), leg(2500, 2600))):
    db.premium_trades.insert_one({**P.doc(v, f"t{k}", x), "sealed": True})
L.update_accounts(db, [v.id])
a, b, z = sorted(db.premium_trades.find({"acct": v.id}), key=lambda d: d["entry_t"])
A = db.premium_accounts.find_one({"_id": v.id})
fees = 10 * 2 * CV.FEE + 10 * 6 * 0.00005 + 0.0006
check("+1% makes about +10% after costs", abs(a["pnl"] / 1e6 - (0.1 - fees)) < 0.001 and a["qty"] * a["entry"] * a["rate"] / 1e7 > 0.99999, f"{a['pnl']:,.0f} rupees")
check("liquidated about 9.5% down, before the bottom", b["reason"] == "liquidated" and 0.094 < 1 - b["exit"] / b["entry"] < 0.0956 and b["exit_t"] == int(t[2000]), f"{b['exit']:.1f}")
check("the whole account is gone and trades no more", -20 < A["equity"] <= 0 and z["skip"] == "account empty" and z["qty"] == 0, f"{A['equity']:.2f}")

# -- 5. silver ---------------------------------------------------------------------------------------------------------------------------
NOW[0], path, d0 = last, DATA / "silver_test.json", one.m
first = GF.silver_closes(d0, F, path)
GF._delta_silver = lambda _f, _e: 1 / 0            # Delta does not answer
days = sorted(first)
if len(days) > 1:                                  # none is due before 23 Dec 2026: the study's own ratio runs to there
    check("a stored close never changes", GF.silver_closes(d0, F, path) == first == {int(k): v for k, v in json.loads(path.read_text()).items()})
    d = one.m.W + int(np.searchsorted(one.m.D[one.m.W:], days[-1]))
    ends = [int(one.m.t[one.m.de[q] - 1]) for q in (d - 1, d)]
    comex = DATA / "min1" / GF.SILVER_BACKUP
    comex.mkdir(parents=True, exist_ok=True)
    np.savez(comex / "2026-12.npz", t=np.array([ends[0] - 600, ends[1] - 600]), c=np.array([40.0, 41.0]))
    kept.clear()
    path.write_text(json.dumps({str(k): first[k] for k in days[:-1]}))
    again = GF.silver_closes(d0, F, path)
    check("without Delta's, COMEX silver moves the last close on", abs(again[days[-1]] / first[days[-2]] - 41 / 40) < 1e-6, f"{again[days[-1]]:.3f}")
shutil.rmtree(DATA, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
