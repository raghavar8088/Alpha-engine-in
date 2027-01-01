"""The 84 accounts of the package btc_scalps on the desk's own stored minutes, with a database in memory. Needs mongomock. Run it in the service's folder:
    B45_TEST_DATA=<folder with min1/DELTA_BTCUSD and funding, only read> python test_btc_scalps.py
B45_TEST_END = the UTC minute to stop at (the last stored one, if left out); B45_TEST_HOURS = how far back to begin; B45_TEST_SEED = other moments.
Many passes at odd moments, some broken off between two writes, must give the same trades and money as one long pass; what began while the job stood still is
not taken, and a trade that was open then is followed on; a sealed trade never changes; every account's money must be the money the desk's ledger works out
from its trades; a fault in one account leaves it as it was and stops no other; the catalog holds the accounts with their start, and no pass of the desk runs them."""
import logging, os, random, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

import bson
import mongomock
import numpy as np

import btc_youtube as B
import catalog as C
import ledger as L
import segments as S
import settings
from btc_scalps import desk as K, engine as E, rows as R, start as ST

HERE, DATA, HOURS = Path(__file__).parent, Path(os.getenv("B45_TEST_DATA", "/data/premium")), float(os.getenv("B45_TEST_HOURS", "10"))
rng = random.Random(int(os.getenv("B45_TEST_SEED", "1")))
first, cols, fund, flow = E.stored(DATA)
END = int(datetime.fromisoformat(os.environ["B45_TEST_END"]).replace(tzinfo=timezone.utc).timestamp()) // 60 if os.getenv("B45_TEST_END") else first + len(cols[0])
START, RATES = END - int(HOURS * 60), {"2026-11-01": 88.0, "2026-12-01": 89.0, "2026-12-20": 93.0}
with np.load(B.SEED) as z:
    SEED = {k: z[k] for k in z.files}
logging.disable(logging.CRITICAL)

# -- the accounts ----------------------------------------------------------------------------------------------------------------------------
mine = [a for a in C.ACCOUNTS if a.source == R.SOURCE]
assert C.B45 == R.SOURCE and len(mine) == 84 and [a.id for a in mine] == [v.id for v in E.ACCOUNTS] == [r[0] for r in R.ROWS] and len({a.id for a in C.ACCOUNTS}) == len(C.ACCOUNTS)
assert all(a.id.startswith("B45-") and a.books == (("BTCUSD", v.vid),) for a, v in zip(mine, E.ACCOUNTS)) and not any(a.id.startswith("B45-") for a in C.ACCOUNTS if a.source != R.SOURCE)
assert len({a.name for a in mine}) == 84 and all(S._start_of("BTCUSD", a).timestamp() == settings.B45_START_T == ST.START_T for a in mine)
assert all(C.ACCOUNT_MONEY[a.id].margin == 1.0 and C.ACCOUNT_MONEY[a.id].notional_pct == 1.0 for a in mine)
out = (HERE / "cycle.py").read_text(encoding="utf-8").split("btc_books = [", 1)[1].split("if btc_books:", 1)[0]
assert 'getattr(C, "B45", None)' in out, "the desk's own pass would run these accounts too"
assert all(v.sid in E.FN or v.sid in E.OLD for v in E.SCALPS) and all(len(E.HOURS) > v.x.get("hours", 0) for v in E.ACCOUNTS)
print("the catalog holds the 84 accounts; they begin", ST.START)


# -- the passes ------------------------------------------------------------------------------------------------------------------------------
def database():
    db = mongomock.MongoClient()["b45_test"]
    db.premium_meta.insert_one({"_id": "fx", "rates": RATES})
    return db


def one(db, now: float, broken=False, late=1200, accounts=E.ACCOUNTS):
    """One pass at `now`; the desk's minutes are one to four minutes behind it."""
    m = min(int(now) // 60 - rng.randint(1, 4), END)
    P, keep = E.market(first, tuple(x[:m - first] for x in cols), SEED, fund, flow, START), K.LATE_S
    K.LATE_S = late
    try:
        if broken:                                                    # the trades are written, the accounts are not
            real = db.premium_accounts.bulk_write
            db.premium_accounts.bulk_write = lambda *_a, **_k: (_ for _ in ()).throw(OSError("broken off"))
            try:
                K.one_pass(db, P, now, accounts)
            except OSError:
                return None
            finally:
                db.premium_accounts.bulk_write = real
            raise AssertionError("the pass did not break off")
        r = K.one_pass(db, P, now, accounts)
        assert r["errors"] == {} and r["accounts"] == len(accounts), r["errors"]
        return r
    finally:
        K.LATE_S = keep


def trades(db, **q):
    return {d["_id"]: d for d in db.premium_trades.find(q)}


SAME = ("entry_t", "exit_t", "side", "reason", "entry", "exit", "net", "qty", "pnl", "open")
many, long, t, n, seen = database(), database(), START * 60 - 200, 0, {}
while t < END * 60 + 250:
    if rng.random() < 0.15:
        one(many, t, broken=True)
    one(many, t)
    have, n = trades(many), n + 1
    assert all(have.get(k) == d for k, d in seen.items()), "a sealed trade was changed or taken back"
    seen, t = {k: d for k, d in have.items() if d["sealed"]}, t + rng.choice([60, 300, 300, 300, 420, 900])
E_ = random.Random(0); rng, keep = E_, rng
rng.randint = lambda a, b: a
for db in (many, long):
    one(db, END * 60 + 65, late=1200 if db is many else 10 ** 9)
a, b = trades(many), trades(long)
assert a.keys() == b.keys(), (sorted(a.keys() ^ b.keys())[:6], len(a), len(b))
bad = [(k, q, a[k][q], b[k][q]) for k in a for q in SAME if a[k][q] != b[k][q] and not (isinstance(a[k][q], float) and abs(a[k][q] - b[k][q]) < 0.02)]
assert not bad, bad[:4]
assert a and min(d["entry_t"] for d in a.values()) >= START * 60 and all(d["entry_t"] >= START * 60 for d in a.values())
print(f"{n} passes and one long pass: the same {len(a)} trades, {sum(d['open'] for d in a.values())} open; {len(seen)} sealed ones were never touched")

today = datetime.fromtimestamp(END * 60 + 65, K.IST).date().isoformat()
for v in E.ACCOUNTS:                                                  # the desk's ledger over the same trades
    w, x = L.walk(list(many.premium_trades.find({"acct": v.id})), RATES, today), many.premium_accounts.find_one({"_id": v.id})
    off = {q: (w["summary"][q], x[q]) for q in w["summary"] if w["summary"][q] != x[q] and not (isinstance(x[q], float) and abs(w["summary"][q] - x[q]) < 0.02)}
    assert not off and len(w["positions"]) == len(x["positions"]) and len(w["curve"]) == len(x["curve"]), (v.id, off)
    assert all(abs(f["qty"] - a[k]["qty"]) < 1e-9 and abs(f["pnl"] - a[k]["pnl"]) < 0.011 and f["skip"] is None for k, f in w["fields"].items()), v.id
    assert x["available_margin"] >= -0.01 and x["source"] == R.SOURCE and many.premium_books.find_one({"_id": f"{v.id}|BTCUSD"})["signal"]["n_today"] >= 0
for name in ("premium_trades", "premium_accounts", "premium_books"):    # what the real database takes: no numpy numbers
    for d in many[name].find():
        bson.encode(d)
print("the desk's ledger finds the same money in all 84 accounts")

# -- a dry pass, the job stands still, a fault, another start ----------------------------------------------------------------------------------
dry, P = database(), E.market(first, cols, SEED, fund, flow, END - 15)
r = K.one_pass(dry, P, END * 60 + 65.0, dry=True)
assert r["errors"] == {} and r["accounts"] == 84 and not any(dry[x].count_documents({}) for x in ("premium_trades", "premium_accounts", "premium_books")), "a dry pass has written"
rng, hole = keep, database()
a0, a1 = START * 60 + int(HOURS * 900), START * 60 + int(HOURS * 2700)
for t in (*range(START * 60 + 300, a0 + 1, 300), a1, a1 + 300):
    one(hole, t)
h = trades(hole)
assert not [k for k, d in h.items() if a0 < d["entry_t"] < a1 - 1200], "a trade that began while the job stood still was taken"
was = {k: d for k, d in h.items() if d["entry_t"] <= a0 - 600 and k in b and d["exit_t"] and d["exit_t"] > a0}
assert all(h[k]["exit_t"] == b[k]["exit_t"] and h[k]["reason"] == b[k]["reason"] for k in was if b[k]["exit_t"])
print(f"the job stood still for {(a1 - a0) / 3600:.1f} hours: nothing that began then was taken, {len(was)} open trades were followed on to the right exit")
real, sick = E.orders, E.SCALPS[5]
E.orders = lambda D, s, since: 1 / 0 if s is sick else real(D, s, since)
P, before = E.market(first, cols, SEED, fund, flow, START), many.premium_accounts.find_one({"_id": sick.id})
r = K.one_pass(many, P, END * 60 + 125.0)
E.orders = real
assert set(r["errors"]) <= {f"{sick.id}|BTCUSD"} and r["accounts"] >= 83 and many.premium_accounts.find_one({"_id": sick.id})["equity"] == before["equity"]
env = {**os.environ, "B45_TRIAL_START": "1", "FACTORY_MONGO_URL": "mongodb://127.0.0.1:1", "PREMIUM_MONGO_DB": "alpha_engine_premium"}
q = subprocess.run([sys.executable, "-m", "btc_scalps.desk"], cwd=HERE, env=env, capture_output=True, text=True)
assert q.returncode and "only for a dry pass or a trial database" in q.stderr, q.stderr[-300:]
print("a fault in one account stops no other; a dry pass writes nothing; another start is refused on the desk's own database\nall passed")
