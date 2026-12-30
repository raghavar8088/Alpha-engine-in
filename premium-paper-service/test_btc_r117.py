"""The Top 20 BTC Options, Round 117 accounts (the package btc_r117) on the desk's own recorded quotes, with a database in memory. Needs mongomock.
R117_TEST_DATA = the folder with btc_index_1m, btc_index_1h.npz and optchain_delta (only read); R117_TEST_END = the unix minute to stop at (now, if left
out); R117_TEST_DAYS = how far back to begin; R117_TEST_SEED = another set of passes.
One long pass and many short ones, some broken off before they are kept, must give the same trades, accounts and signals; every account's money must be
the money the desk's ledger works out from its trades; and the catalog must hold the twenty with their start."""
import logging, os, random, shutil, sys, tempfile, time
from pathlib import Path

DATA, DAYS, SEED = Path(os.getenv("R117_TEST_DATA", "/data/premium")), float(os.getenv("R117_TEST_DAYS", "0.5")), int(os.getenv("R117_TEST_SEED", "1"))
END = int(os.getenv("R117_TEST_END") or time.time() - 120) // 60 * 60
START = END - int(DAYS * 86400)

import mongomock
import numpy as np

import catalog as C
import ledger as L
import segments as S
import settings
from btc_r117 import book as B, desk as D
from btc_r117.names import NAMES, SOURCE, VERSIONS

logging.disable(logging.CRITICAL)
rng, real_index, real_save, now_ = random.Random(SEED), D.index, D.save, [0]
D.LATE_S = 10 ** 9                       # a test begins in the past: nothing counts as late here


def index_until(data):
    """the index as it was at that moment: the minutes up to then, the hourly volumes sometimes two hours behind"""
    k = real_index(data)
    n, h = (now_[0] - k.t0) // 60, np.load(data / "btc_index_1h.npz")["m"]
    m = np.column_stack([k.t[:n], k.o[:n], k.h[:n], k.l[:n], k.c[:n], k.v[:n]])
    return B.Index(m, h[h[:, 0] + 3600 <= now_[0] - rng.choice([0, 0, 7200])])


def broken(*_a):
    raise OSError("broken off")


def go(times, breaks):
    out, db, n, slow = Path(tempfile.mkdtemp(prefix="r117_")), mongomock.MongoClient()["t"], 0, 0.0
    db.premium_meta.insert_one({"_id": "fx", "rates": {"2026-12-01": 94.0, B.day_of(END): 94.5}})
    for t in times:
        now_[0], a, most = t, time.time(), 720 if len(times) > 1 else 10 ** 9
        if breaks and t < END and rng.random() < 0.15:
            D.save = broken
            try:
                D.one_pass(db, DATA, out, t, START, most)
            except OSError:
                pass
            D.save = real_save
            continue
        while True:
            r = D.one_pass(db, DATA, out, t, START, most)
            assert not r["errors"], r["errors"]
            if not r["more"]:
                break
        n, slow = n + 1, max(slow, time.time() - a)
    when = ("updated_at", "signal_at")               # the clock time of the pass that wrote a record
    got = tuple({d["_id"]: {k: v for k, v in d.items() if k not in when} for d in c.find()} for c in (db.premium_trades, db.premium_accounts, db.premium_books))
    shutil.rmtree(out)
    print(f"{n} pass{'es' if n > 1 else ''}, slowest {slow:.1f} s: {len(got[0])} trades, {sum(bool(x['open']) for x in got[0].values())} open")
    return got


def main():
    mine = [a for a in C.ACCOUNTS if a.source == C.BO117]
    assert C.BO117 == SOURCE and [a.id for a in mine] == list(NAMES) == list(B.ACCOUNTS) and len(mine) == 20 and len(B.RULES) == 351
    assert all(S._start_of("BTC_OPT", a).timestamp() == settings.BO117_START_T for a in mine) and all(B.ACCOUNTS[i]["version"] == VERSIONS[i] for i in NAMES)
    D.index = index_until
    t, times = START - 240, []
    while t < END:
        t = min(t + rng.choice([60, 300, 300, 300, 420, 900, 1800, 3600]), END)
        times.append(t)
    one, many = go([END], False), go(times, True)
    bad = [[k for k in a.keys() | b.keys() if a.get(k) != b.get(k)] for a, b in zip(one, many)]
    print("different trades, accounts, signals:", [len(x) for x in bad], bad[0][:2])
    rates, off = {"2026-12-01": 94.0, B.day_of(END): 94.5}, []
    for i in NAMES:
        w, m = L.walk([d for d in many[0].values() if d["acct"] == i], rates, B.day_of(END), 1e6), many[1][i]
        off += [(i, k, v, m[k]) for k, v in w["summary"].items() if k in ("equity", "realised", "unrealised", "closed", "open", "wins") and abs(v - m[k]) > 0.0101]
    print("money that is not the ledger's:", len(off), off[:2])
    return 1 if any(bad) or off or not one[0] else 0


if __name__ == "__main__":
    sys.exit(main())
