"""TRL-10 (catalog.TRL; trade_room.py) through the desk's own plumbing, pass after pass, into a throwaway in-memory database:
    TRL_TEST_REAL=<npz of BTCUSD minutes: t o h l c> python -I test_trade_room.py          every trade since TRL_TEST_FROM (default 1 Feb 2026)
    TRL_TEST_PART=0/2 ...                                                                  half of the days, so that two can run side by side
Needs mongomock. Paper only: nothing here touches the real ledger or the network.

1. the account, its money and its start; no other list of bitcoin accounts runs it;
2. the passes around every trade as the desk meets the minutes, 8 to 19 minutes apart: no errors, nothing before the start, nothing late, no recorded
   trade changes its entry, changes after it closed or vanishes;
3. the end holds exactly the trades one replay in one go gives;
4. the money: 1% of the account lost at the stop, reinvested;
5. a signal the desk missed is never filled in afterwards, and it does not block the next one;
6. what the page says about the account."""

import json
import math
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROM = os.getenv("TRL_TEST_FROM", "2026-02-01")
PART, PARTS = map(int, os.getenv("TRL_TEST_PART", "0/1").split("/"))
os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_trl_")
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_TRL_START"] = f"{FROM}T00:00:00+00:00"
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
import trade_room as TR  # noqa: E402

UTC, START, ok = timezone.utc, S.TRL_START_T, True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


# -- 1. the account ------------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == C.TRL]
check("one account of its own, on BTCUSD", [a.id for a in mine] == ["TRL-10"] and mine[0].books == (("BTCUSD", "V0"),) and len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("sized as its market, Rs 10 lakh", "TRL-10" not in C.ACCOUNT_MONEY and "TRL-10" not in C.ACCOUNT_CAPITAL and C.MONEY["BTCUSD"].risk_pct == 0.01 and S.CAPITAL == 1_000_000)
check("its start is its own, on the status page too", SG._start_of("BTCUSD", mine[0]).timestamp() == START)
check("no other study's strategy has its name", "TRL-10" not in R.YCS.STRATEGIES and not R.is_overnight("TRL-10", "BTCUSD") and not CY._is_yc(mine[0]))


def lists() -> tuple[dict, dict]:
    """What the desk's own pass hands to each of its lists."""
    ran = {}
    fake = {n: getattr(CY, n) for n in dir(CY) if n.startswith("_run_") and n != "_run_global"}          # every runner the pass has, later ones too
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


ran, errs = lists()
check("only its own runner runs it", ran.get("_run_trl") == ["TRL-10"] and not any("TRL-10" in v for n, v in ran.items() if n != "_run_trl")
      and len(ran.get("the bitcoin books", ())) >= 1 and len(ran.get("_run_byt", ())) >= 60 and not errs, f"{ {n: len(v) for n, v in ran.items()} } {errs}")

# -- 2. forward on real minutes ----------------------------------------------------------------------------------------------------------
with np.load(os.environ["TRL_TEST_REAL"]) as z:
    M = tuple(np.asarray(z[x]) for x in "tohlc")
hours = np.arange(int(M[0][0]) // 3600 * 3600, int(M[0][-1]), 3600)
FUND = hours, np.random.default_rng(3).normal(0.004, 0.006, len(hours))
NOW = [0]


def read(name, first_ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    a, k = int(np.searchsorted(M[0], datetime.strptime(first_ym, "%Y-%m").replace(tzinfo=UTC).timestamp())), int(np.searchsorted(M[0], NOW[0] - 60, "right"))
    return tuple(M["tohlc".index(q)][a:k] for q in cols)


def published(_d=None):
    k = int(np.searchsorted(FUND[0], NOW[0], "right"))
    return FUND[0][:k], FUND[1][:k]


at = lambda: datetime.fromtimestamp(NOW[0], UTC)      # noqa: E731
F._read_cols, HV.read_funding = read, published
F.btc_final_day = lambda now=None: (at() - timedelta(days=1 if at().hour * 60 + at().minute >= 30 else 2)).date().isoformat()
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))
books = [(a, mk, v, False) for a, mk, v in C.books_in("global") if a.id == "TRL-10"]

NOW[0] = int(M[0][-1]) + 60
whole = TR.open_tape(F, FUND, START)
seen_all = whole.setups(START)
rows = whole.run(START, {}, 0)[0]
days = sorted({d["entry_t"] // 86400 for d in rows})[PART::PARTS]
other = sorted({int(whole.t[x["i"]]) // 86400 for x in seen_all if x["why"]} - {d["entry_t"] // 86400 for d in rows})[PART::PARTS]
other = other[::max(len(other) // 8, 1)]                       # and some days on which every signal was refused
rnd, passes = np.random.default_rng(1 + PART), {START - 1200, START + 60}
for day in days + other:
    ends = [d["exit_t"] for d in rows if d["entry_t"] // 86400 == day]
    x, stop = day * 86400 + 12 * 3600 + 1800, (max(ends) if ends else day * 86400 + 18 * 3600) + 2 * 3600
    while x < stop:                                            # the desk's passes are eight minutes apart, one can be missed
        passes.add(min(x + int(rnd.integers(0, 60)), int(M[0][-1]) + 60))
        x += int(rnd.integers(8, 20)) * 60
    passes.add((day + 1) * 86400 + 12 * 3600)                   # the next day's noon: the trade is sealed by then

db, seen, errs, moved, late, early, opened, refused, n = mongomock.MongoClient().db, {}, {}, 0, 0, 0, 0, set(), 0
KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "stop", "target", "setup", "date")
for x in sorted(p for p in passes if p <= int(M[0][-1]) + 60):
    NOW[0] = x
    CY._run_trl(db, books, errs, set())
    sig = R.LAST_SIGNALS["TRL-10|BTCUSD"]
    bson.encode({"s": sig})                                    # the real database refuses numpy values
    if sig["today"] and sig["taken"] is False:
        refused.add(sig["why"])
    docs = {d["_id"]: d for d in db.premium_trades.find({})}
    for i, d in docs.items():
        old = seen.get(i)
        early += d["entry_t"] < START
        opened += bool(d["open"])
        if old is None:
            bson.encode(d)
            json.dumps({k: v for k, v in d.items() if k != "_id"}, allow_nan=False)          # nor may the page meet a NaN
            late += d["entry_t"] < x - 1200
        else:
            moved += any(old[k] != d[k] for k in ("entry_t", "side", "entry", "unit", "stop", "target")) or (not old["open"] and any(old[k] != d[k] for k in KEY))
    moved += len(set(seen) - set(docs))
    seen, n = docs, n + 1
check("passes without an error, nothing early, late, changed or gone", not errs and not moved and not late and not early,
      f"{n} passes, {len(seen)} trades, seen open {opened} times, {sum(bool(d['sealed']) for d in seen.values())} sealed; {errs} moved {moved} late {late} early {early}")
want = {d["_id"]: d for d in rows if d["entry_t"] // 86400 in days}
same = lambda a, b: all(a[k] == b[k] if not isinstance(a[k], float) or b[k] is None else math.isclose(a[k], b[k], rel_tol=0, abs_tol=2e-5) for k in KEY)      # noqa: E731
odd = sorted(set(want) ^ set(seen)) + [i for i in set(want) & set(seen) if not same(want[i], seen[i])]
check("the same trades as in one go", not odd, f"{len(want)} {odd[:4]}")
check("enough of them to say so", len(want) >= 8 and {"stop", "time"} <= {d["reason"] for d in want.values()} and opened > 50, str(sorted({d["reason"] for d in want.values()})))
check("a refused signal says why", refused <= {"the 4-hour, daily and hourly averages do not all point down", "a trade is still open", "its stop would be under 0.06% or over 6% away"}
      and len(refused) >= 1, str(sorted(refused)))

# -- 4. the money --------------------------------------------------------------------------------------------------------------------
db.premium_meta.insert_one({"_id": "fx", "rates": {"2026-01-01": 92.0}})
L.update_accounts(db, ["TRL-10"])
doc, cash, bad = db.premium_accounts.find_one({"_id": "TRL-10"}), float(S.CAPITAL), []
for d in sorted(db.premium_trades.find({"open": False}), key=lambda d: d["entry_t"]):
    q = math.floor(0.01 * cash / (d["unit"] * 92.0) / 0.001 + 1e-9) * 0.001
    q = min(q, math.floor(cash / (0.10 * d["entry"] * 92.0) / 0.001 + 1e-9) * 0.001)
    bad += [d["_id"]] if abs(q - d["qty"]) > 1e-9 or abs(d["pnl"] - q * d["r_net"] * d["unit"] * 92.0) > 0.02 else []
    cash += d["pnl"]
check("1% of the account lost at the stop, reinvested", not bad and abs(doc["capital"] + doc["realised"] - cash) < 0.05 and not doc["skipped"] and not doc["over_limit"],
      f"{doc['closed']} closed, Rs {doc['realised']:.0f}, {bad[:3]}")

# -- 5. a signal the desk missed -----------------------------------------------------------------------------------------------------
gap, db2, errs2 = rows[len(rows) // 2], mongomock.MongoClient().db, {}
NOW[0] = gap["entry_t"] + 3600                                 # the desk comes back an hour after the entry
CY._run_trl(db2, books, errs2, set())
check("an entry that the desk missed is not taken afterwards", not db2.premium_trades.find_one({"_id": gap["_id"]}) and not errs2)
NOW[0] = int(M[0][-1]) + 60
blocked = [(a, b) for a, b in zip(seen_all, seen_all[1:]) if not a["why"] and b["why"] == "a trade is still open"]
if blocked:
    a, b = (int(whole.t[x["i"]]) for x in blocked[0])
    after = {int(whole.t[x["i"]]): x["why"] for x in whole.setups(START, lambda t: t == a)}
    check("and it does not block the next one", after[a] == "its minute reached the desk too late" and after[b] is None)
else:
    print("     (no two signals of one day in this window to try it on)")

# -- 6. the page ---------------------------------------------------------------------------------------------------------------------
live = {"state": "live", "reason": "", "short": ""}
blank = {"open": 0, "open_since": None}
wait = SG._book_state(mine[0], "BTCUSD", "TRL-10|BTCUSD", blank, live, {}, {}, {}, datetime.fromtimestamp(START - 60, UTC))
no = SG._book_state(mine[0], "BTCUSD", "TRL-10|BTCUSD", blank, live, {"today": True, "last_t": START, "taken": False, "why": "a trade is still open"}, {}, {}, datetime.fromtimestamp(START + 60, UTC))
quiet = SG._book_state(mine[0], "BTCUSD", "TRL-10|BTCUSD", blank, live, {}, {}, {}, datetime.fromtimestamp(START + 60, UTC))
check("the page's words", wait[0] == "waiting" and no[0] == "live" and "was not taken: a trade is still open." in no[1] and quiet[0] == "live", f"{wait[1]} / {no[1]} / {quiet[1]}")
print("ALL OK" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
