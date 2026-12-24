"""PR-12 with the daily trend (catalog.PR12T, pr12_trend.py) through the desk's own plumbing, a few minutes at a time, into a
throwaway in-memory database:
    python -I test_pr12t.py                              made-up gold minutes (a fixed random walk, weekends included)
    PR12T_TEST_DATA=<dir with DELTA_XAUTUSD/*.npz> python -I test_pr12t.py        also the desk's own Delta candles
Needs mongomock. Paper only: nothing here touches the real ledger.

1. the account, its money, its start and its status; an overnight book, so no other gold book's replay window moves;
2. the daily trend: closed UTC days only, 50 of them, the day itself never;
3. run forward the way the desk meets the minutes: every trade is one of PR-12's own, unchanged; all of PR-12's trades on the
   trend's side are there and none against it; nothing before the start, nothing taken more than 20 minutes late; no trade
   changes its entry, changes after it closed, or vanishes - not even when a candle is corrected and the trend with it;
4. the money: a sixth of the account in each trade, and a seventh trade at once still a sized one;
5. PR-12 and other gold books: the same trades with this book on the desk and without it."""

import os
import shutil
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="premium_pr12t_"))
HERE = Path(__file__).resolve().parent
os.environ["PREMIUM_DATA_DIR"] = str(DATA)
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
os.environ["PREMIUM_PR12T_START"] = "2026-12-20T18:00:00+00:00"
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))

import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import ledger as L  # noqa: E402
import pr12_trend as PT  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

UTC = timezone.utc
STORE = DATA / "min1" / F.DELTA_STORES["XAUTUSD"]
ID, BOOK = "PR-12-O002", "PR-12-O002|XAUTUSD"
START = S.PR12T_START_T
ok = True


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail)
    ok = ok and bool(cond)


def T(s: str) -> int:
    return int(datetime.fromisoformat(s + "+00:00").timestamp())


# -- 1. the account ----------------------------------------------------------------------------------------------------------
a = C.BY_ID[ID]
check("the account: PR-12 on Delta's gold, one book", a.source == C.PR12T and a.books == (("XAUTUSD", "O002"),))
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), str(len(C.ACCOUNTS)))
check("its start is its own, in the cycle and on the status page", SG._start_of("XAUTUSD", a).timestamp() == START)
check("an overnight book, as PR-12 is", R.is_overnight(ID, "XAUTUSD") and R.is_overnight("PR-12", "XAUTUSD"))
check("run with the gold market's books", any(b[0].id == ID for b in CY._market_books([(x, mk, v, False) for x, mk, v in C.books_in("global")], "XAUUSD")))
m_ = C.ACCOUNT_MONEY[ID]
check("a sixth of the money a trade, at 5% margin", abs(m_.notional_pct - 1 / 6) < 1e-12 and m_.margin == 0.05)

# -- 2. the daily trend ------------------------------------------------------------------------------------------------------
D0 = T("2026-01-01T00:00:00")
tt = np.arange(D0, D0 + 60 * PT.DAY, 3600)
cc = np.linspace(100.0, 160.0, len(tt))
days, sides = PT.trend(tt, cc)
check("no trend before 50 days, up in a rising market after them", len(days) == 60 and not sides[:49].any() and (sides[49:] == 1).all())
check("... down in a falling one", (PT.trend(tt, cc[::-1])[1][49:] == -1).all())
j = D0 + 55 * PT.DAY
check("at a day's first minute the day before has closed; a minute earlier it has not",
      PT.side_at(days[:55], np.array([0] * 54 + [1], np.int8), j) == 1 and PT.side_at(days[:55], np.array([0] * 54 + [1], np.int8), j - 60) == 0)
flip = sides.copy()
flip[55] = -1                                     # the running day's own trend is never used
check("the day of the trade itself never decides", PT.side_at(days, flip, j + 12 * 3600) == 1 and PT.side_at(days, flip, j + PT.DAY) == -1)
check("nothing stored: no trend", PT.side_at(*PT.trend([], []), j) == 0)
rng = np.random.default_rng(5)
walk = 4000 * np.exp(np.cumsum(rng.normal(0, 0.002, len(tt))))
dd = pd.Series(walk, index=pd.to_datetime(tt, unit="s", utc=True)).resample("1D").last()
want = np.sign(dd - dd.rolling(50, min_periods=50).mean()).fillna(0).to_numpy()
check("the same as pandas' 50-day rolling mean", (PT.trend(tt, walk)[1] == want).all())


# -- 3. forward ---------------------------------------------------------------------------------------------------------------
def made_up(seed: int) -> dict:
    """Gold minutes from 1 Oct 2026 to 1 Feb 2027, seven days a week: a random walk of about 1% a day, one market a seed."""
    t = np.arange(T("2026-10-01T00:00:00"), T("2027-02-01T00:00:00"), 60)
    r = np.random.default_rng(seed)
    c = 4000 * np.exp(np.cumsum(r.normal(0, 0.00028, len(t))))
    o = np.r_[c[0], c[:-1]]
    w = np.abs(r.normal(0, 0.00012, (2, len(t)))) * c
    return {"t": t, "o": o, "h": np.maximum(o, c) + w[0], "l": np.minimum(o, c) - w[1], "c": c, "v": np.full(len(t), 5.0)}


def store(m: dict) -> None:
    shutil.rmtree(STORE, ignore_errors=True)
    STORE.mkdir(parents=True)
    ym = pd.to_datetime(m["t"], unit="s").strftime("%Y-%m").to_numpy()
    for k in np.unique(ym):
        np.savez(STORE / f"{k}.npz", **{c: v[ym == k] for c, v in m.items()})


NOW = [0]
real_read = F._read_cols
FIX: dict = {}                                    # a corrected candle: {minute: close}


def read(name, first_ym, cols):
    """The store as it stood at NOW: finished minutes only."""
    out = real_read(name, first_ym, cols)
    t = np.asarray(out[cols.index("t")])
    k = t <= NOW[0] - 60
    out = tuple(np.asarray(x)[k] for x in out)
    if FIX and "c" in cols:
        c = out[cols.index("c")].copy()
        for x, px in FIX.items():
            c[t[k] == x] = px
        out = tuple(c if q == "c" else v for q, v in zip(cols, out))
    return out


F._read_cols = read
F.global_final_day = lambda name, now=None: (lambda n: (n.date() if n.hour * 60 + n.minute >= 17 * 60 + 30 else n.date() - timedelta(days=1)).isoformat())(
    datetime.fromtimestamp(NOW[0], S.NY))
CY.time = types.SimpleNamespace(time=lambda: float(NOW[0]))


def a_pass(db, ids: tuple) -> dict:
    """One quick pass over the gold books `ids`, the whole gold market's replay window as the desk uses it."""
    books = [(x, mk, v, R.is_overnight(x.id, mk)) for x, mk, v in C.books_in("global") if x.id in ids]
    errors, touched = {}, set()
    CY._run_market_books(db, "XAUUSD", CY._market_books(books, "XAUUSD"), errors, touched, window=CY._market_books(books, "XAUUSD"))
    if touched:
        L.update_accounts(db, sorted(touched))
    bson.encode({"s": R.LAST_SIGNALS})            # the real database refuses numpy values; mongomock takes them
    [bson.encode(x) for x in db.premium_trades.find({})]
    return errors


KEY = ("entry_t", "side", "entry", "exit", "exit_t", "reason", "open", "unit", "r_net", "r_gross", "cost_r", "stop", "target", "setup", "date")


def rows(db, acct: str, since: int = 0) -> list:
    return sorted(tuple(d[k] for k in KEY) for d in db.premium_trades.find({"acct": acct}) if d["entry_t"] >= since)


def forward(label: str, end: int) -> None:
    NOW[0] = end
    full = F.gold_market(S.PAPER_START - timedelta(days=CY.GLOBAL_WARM_DAYS))
    ym = CY.YM._as_mkt(full, "XAUUSD", "XAUUSD", F.yt_cost("XAUUSD"))
    tr, _, _ = R.YCR.run("PR-12", "XAUUSD", ym, {}, None, None, S.YC_START_T, C.MONEY["XAUTUSD"].risk_pct)
    ev = sorted({int(full.t[k]) for x in tr for k in (x.entry_k, x.exit_k) if START <= int(full.t[k]) < end})
    last_close = [x for x in range(START // PT.DAY * PT.DAY, end, PT.DAY) if x > START]
    r = np.random.default_rng(1)
    marks = sorted({START - 600, START, START + 120, end} | {x + 60 + 60 * int(q) for x in ev for q in r.integers(0, 4, 2)}
                   | {x + 60 for x in last_close} | {int(x) // 60 * 60 for x in np.linspace(START, end, 25)})
    marks = [x for x in marks if x <= end]
    missed = {ev[len(ev) // 2]} if ev else set()                  # around one of them the desk is down for half an hour
    marks = [x for x in marks if not any(y <= x < y + 1800 for y in missed)]
    db, seen, moved, late, early, errs = mongomock.MongoClient().db, {}, 0, 0, 0, {}
    for x in marks:
        NOW[0] = x
        errs.update(a_pass(db, ("PR-12", ID)))
        docs = {d["_id"]: d for d in db.premium_trades.find({"acct": ID})}
        for i, d in docs.items():
            old = seen.get(i)
            early += d["entry_t"] < START
            if old is None:
                late += d["entry_t"] < x - 1200
                continue
            moved += old["entry"] != d["entry"] or (not old["open"] and any(old[k] != d[k] for k in KEY))
        moved += len(set(seen) - set(docs))
        seen = docs
    check(f"{label}: no errors in {len(marks)} passes", not errs, str(errs)[:200])
    check(f"{label}: no trade changed or vanished, none early, none late", (moved, late, early) == (0, 0, 0), str((moved, late, early)))
    own, base = rows(db, ID), rows(db, "PR-12", START)
    check(f"{label}: every trade is PR-12's own, unchanged", set(own) <= set(base) and len(own) > 0, f"{len(own)} of PR-12's {len(base)}")
    t, c = read(F.DELTA_STORES["XAUTUSD"], "2026-10", ("t", "c"))
    dc = pd.Series(c, index=pd.to_datetime(t, unit="s", utc=True)).resample("1D").last().dropna()
    sig = np.sign(dc - dc.rolling(50, min_periods=50).mean())
    side = lambda x: float(sig.get(pd.Timestamp(x, unit="s", tz="UTC").floor("1D") - pd.Timedelta(days=1), 0) or 0)      # noqa: E731
    should = [q for q in base if q[1] == side(q[0])]
    lost = [q for q in should if q not in own]
    check(f"{label}: all of PR-12's trades with the trend, none against it", not [q for q in own if q not in should]
          and all(any(y <= q[0] < y + 1800 for y in missed) for q in lost), f"{len(should)} with it, {len(base) - len(should)} against; missed while the desk was down {len(lost)}")
    up = {q[1] for q in own}
    acc = db.premium_accounts.find_one({"_id": ID})
    check(f"{label}: the account closed and holds what its trades say", acc["closed"] + acc["open"] == len(own) and acc["capital"] == S.CAPITAL,
          f"{acc['closed']} closed, {acc['open']} open, {acc['realised']:,.0f} rupees, sides {sorted(up)}")
    # a corrected candle turns the daily trend over: what is recorded stays, nothing old is added
    held = {d["_id"] for d in db.premium_trades.find({"acct": ID})}
    day0 = (NOW[0] // PT.DAY) * PT.DAY - 60
    FIX.update({x: (1.0 if side(NOW[0]) > 0 else 1e6) for x in range(day0 - 30 * PT.DAY, day0 + 60, PT.DAY)})
    dys, sds = PT.trend(*read(F.DELTA_STORES["XAUTUSD"], PT.SINCE_YM, ("t", "c")))
    turned = PT.side_at(dys, sds, NOW[0]) != side(NOW[0])
    keep_market = F.gold_market
    F.gold_market = lambda since: full                             # only the trend's daily closes are corrected, not PR-12's minutes
    a_pass(db, ("PR-12", ID))
    F.gold_market = keep_market
    FIX.clear()
    check(f"{label}: a corrected candle that turns the trend changes no record", turned and {d["_id"] for d in db.premium_trades.find({"acct": ID})} == held)


for sd in (3, 8, 21):
    store(made_up(sd))
    forward(f"made-up market {sd}", T("2027-01-20T00:00:00"))

# -- 4. the money --------------------------------------------------------------------------------------------------------------
db = mongomock.MongoClient().db
legs = [{"_id": f"x{i}", "acct": ID, "book": BOOK, "mkt": "XAUTUSD", "sym": "XAUTUSD", "side": 1, "entry_t": START + 60 * i, "exit_t": None,
         "date": "2026-12-21", "exit_date": "2026-12-21", "entry": 4000.0, "stop": None, "target": None, "exit": 4000.0, "unit": 80.0,
         "r_net": 0.0, "open": True, "last": 4000.0, "setup": "LADDER_GRID", "rank": None, "sealed": False} for i in range(7)]
db.premium_trades.insert_many(legs)
L.update_accounts(db, [ID])
got = list(db.premium_trades.find({}))
worth = [d["qty"] * d["entry"] * d["rate"] for d in got]
check("a sixth of Rs 10 lakh in each trade, and a seventh at once is still sized", len(got) == 7 and all(abs(w - S.CAPITAL / 6) < 5 for w in worth),
      f"{worth[0]:,.0f} rupees each")

# -- 5. the rest of the gold market ------------------------------------------------------------------------------------------------
store(made_up(3))
others = ("PR-12", "TL-02", "RU-02", "YT-14", "BB-08", "CP-22", "TNU-02")
out = []
for ids in (others, (*others, ID)):
    d2 = mongomock.MongoClient().db
    for x in (T("2026-12-22T09:00:00"), T("2026-12-23T15:00:00")):
        NOW[0] = x
        e = a_pass(d2, ids)
        check(f"{len(ids)} gold books: no errors", not e, str(e)[:200])
    out.append({o: rows(d2, o) for o in others})
check("the other gold books' trades are the same with this book and without it", out[0] == out[1], str({k: len(v) for k, v in out[0].items()}))

# -- the desk's own candles, when given --------------------------------------------------------------------------------------------
if os.getenv("PR12T_TEST_DATA"):
    shutil.rmtree(STORE, ignore_errors=True)
    shutil.copytree(Path(os.environ["PR12T_TEST_DATA"]) / F.DELTA_STORES["XAUTUSD"], STORE)
    NOW[0] = 2 ** 40
    lt = int(real_read(F.DELTA_STORES["XAUTUSD"], "2026-10", ("t",))[0][-1])
    START = S.PR12T_START_T = T("2026-11-27T10:00:00")             # 50 closed days are stored from 23 Sep on
    forward("Delta's own candles", lt)

shutil.rmtree(DATA, ignore_errors=True)
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
