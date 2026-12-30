"""The accounts BTF-11 to BTF-20 (the package btc_fut20) on the desk's own stored minutes, with a database in memory. Needs numba and mongomock.
BTF_TEST_DATA = the folder with min1/DELTA_BTCUSD, funding and btc_youtube (only read); BTF_TEST_END = the UTC minute to stop at (now, if left out);
BTF_TEST_DAYS = how far back to begin; BTF_TEST_PASSES = how many passes; BTF_TEST_SEED = another set of passes.
Many passes, some broken off before they are kept, must give the same trades and money as one long pass; what began while the job stood still is not
taken; a sealed trade can never vanish; every account's money must be the money the desk's ledger works out from its trades; and the catalog must hold
the accounts with their start. BTF_TEST_SET=25 checks the twenty accounts BT25-01 to BT25-20 (the package btc_fut25) in the same way, 27, 30 and so on
those of btc_fut27, btc_fut30."""
import importlib, logging, os, random, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path

import mongomock
import numpy as np

import catalog as C
import ledger as L
import segments as S
import settings
from btc_fut20 import book as B, desk as K, market as M

SET = os.getenv("BTF_TEST_SET", "20")
if SET != "20":
    importlib.import_module(f"btc_fut{SET}.desk")                        # puts its twenty accounts in place of the ten
IDS, NAMES, SOURCE = K.IDS, K.NAMES, K.SOURCE

DATA, DAYS, N, SEED = Path(os.getenv("BTF_TEST_DATA", "/data/premium")), float(os.getenv("BTF_TEST_DAYS", "2")), int(os.getenv("BTF_TEST_PASSES", "8")), int(os.getenv("BTF_TEST_SEED", "1"))
END = int(datetime.fromisoformat(os.environ["BTF_TEST_END"]).replace(tzinfo=timezone.utc).timestamp()) // 60 if os.getenv("BTF_TEST_END") else int(time.time()) // 60 - 2
START = max(END - int(DAYS * 1440), M.FLOW_JOIN)                        # earlier minutes come from the seed
DAYS = (END - START) / 1440
logging.disable(logging.CRITICAL)
rng, now_, seed_, minutes, flow, save = random.Random(SEED), [0], M.seed(), M.desk_minutes, M.desk_flow, K.save
M.seed = lambda: seed_
RATES = {"2026-11-01": 88.0, "2026-12-01": 89.0, "2026-12-20": 93.0}


def minutes_until(data, first, last):
    """the minutes as they were at that moment, the newest one sometimes not the final one"""
    c = [x[:max(now_[0] - first, 0)].copy() for x in minutes(data, first, last)]
    if len(c[3]) > 3 and rng.random() < 0.5:
        c[3][-1] *= rng.choice([1.0004, 0.9996])
        c[1][-1], c[2][-1] = max(c[1][-1], c[3][-1]), min(c[2][-1], c[3][-1])
    return c


def flow_until(data, first, end):
    """the order flow, up to nine minutes behind"""
    a, b = flow(data, first, end)
    k = max((now_[0] - rng.choice([1, 4, 9]) - first) // 5, 0)
    a[k:], b[k:] = np.nan, np.nan
    return a, b


M.desk_minutes, M.desk_flow = minutes_until, flow_until


def database():
    db = mongomock.MongoClient()["btf_test"]
    db.premium_meta.insert_one({"_id": "fx", "rates": RATES})
    return db


def one(db, out, minute, hole=False, broken=False):
    now_[0] = minute
    st = K.load(out)
    if st and not hole:                                               # the test's passes are hours apart; only the hole that is tested counts as one
        st["upto"] = max(st["upto"], minute - M.LATE)
        save(out, st)

    def off(*_a):
        raise OSError("broken off")
    K.save = off if broken else save
    try:
        return K.one_pass(db, DATA, out, minute * 60 + 30.0, START * 60)
    except OSError:
        return None
    finally:
        K.save = save


def closed(db):
    skip = ("last", "sealed")
    return {d["_id"]: {k: v for k, v in d.items() if k not in skip} for d in db.premium_trades.find({"open": False})}


with tempfile.TemporaryDirectory() as tmp:
    tmp, many, long = Path(tmp), database(), database()
    times = sorted({START - 3, START + 2, END, *(rng.randrange(START, END) for _ in range(N))})
    for t in times:
        if rng.random() < 0.3 and t != END:
            one(many, tmp / "many", t, broken=True)
        r = one(many, tmp / "many", t)
        assert r["errors"] == {} and r["sealed_changed"] == 0, r
    one(long, tmp / "long", START - 3)
    one(long, tmp / "long", END)
    a, b = closed(many), closed(long)
    assert a.keys() == b.keys() and all(abs(a[k]["pnl"] - b[k]["pnl"]) < 0.02 and a[k]["exit_t"] == b[k]["exit_t"] for k in a), (len(a), len(b))
    print(f"{len(times)} passes and one long pass: the same {len(a)} finished trades, {many.premium_trades.count_documents({'open': True})} open")

    today, worst = datetime.fromtimestamp(END * 60 + 30, K.IST).date().isoformat(), 0.0
    for k in IDS:                                                      # the desk's ledger over the same trades
        w, x = L.walk(list(many.premium_trades.find({"acct": k})), RATES, today)["summary"], many.premium_accounts.find_one({"_id": k})
        worst = max(worst, abs(w["equity"] - x["equity"]), abs(w["realised"] - x["realised"]))
        assert all(w[q] == x[q] for q in ("closed", "open", "wins", "capital")) and worst < 0.05 and not w["skipped"] and not w["over_limit"], (k, w, x)
        assert x["margin_used"] <= max(x["capital"] + x["realised"], 0) * 1.25                 # never more than the money when a trade opens
    print(f"the ledger finds the same money in all {len(IDS)} accounts (largest difference Rs {worst:.2f})")

    hole = database()                                                   # the job stands still for half of the time
    a, b = START + int(DAYS * 1440 * 0.25), START + int(DAYS * 1440 * 0.75)
    for t, h in ((START + 2, False), (a, False), (b, True), (END, False)):
        r = one(hole, tmp / "hole", t, hole=h)
    began = [d["entry_t"] // 60 for d in hole.premium_trades.find()]
    assert r["gaps"] == 1 and not any(a <= m < b - M.LATE for m in began), "a trade that began while the job stood still was taken"
    d = hole.premium_trades.find_one({})
    hole.premium_trades.insert_one({**d, "_id": d["_id"] + "x", "sealed": True})
    for what, out in (("a sealed trade the replay does not have", tmp / "hole"), ("trades without the kept state", tmp / "none")):
        try:
            one(hole, out, END)
        except RuntimeError as x:
            print("refused:", what, "-", x)
        else:
            raise AssertionError(what)

first, start = {"20": (C.BTF, settings.BTF_START_T), "25": (C.BT25, settings.BT25_START_T), "27": (C.BT27, settings.BT27_START_T),
                "30": (C.BT30, settings.BT30_START_T),
                "305": (C.BT305, settings.BT305_START_T),
                "40": (C.BT40, settings.BT40_START_T),
                "425": (C.BT425, settings.BT425_START_T)}[SET]
mine = [a for a in C.ACCOUNTS if a.source == first]
assert SOURCE == first and [a.id for a in mine] == list(IDS) and len(IDS) == (10 if SET == "20" else 20) and all(NAMES[a.id] == a.name for a in mine)
assert all(S._start_of("BTCUSD", a).timestamp() == start and C.ACCOUNT_MONEY[a.id].margin == 1.0 for a in mine)
assert sum(a.id in IDS for a in C.ACCOUNTS) == len(IDS)                    # no other set uses these ids
print(f"the catalog holds the {len(IDS)} accounts; versions", len(B.VERSIONS))
sys.exit(0)
