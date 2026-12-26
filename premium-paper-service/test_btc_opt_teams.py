"""The ten Top Performers BTC options accounts (btc_opt_teams.py) on the desk's own recorded quotes, with a database in memory. Needs mongomock.
TPO_TEST_DATA = the folder with btc_index_1m, btc_index_1h.npz and optchain_delta (only read: they are copied); TPO_TEST_DAYS = how far back to begin.
One long pass and many short ones must give the same trades, and the ledger's money must equal the engine's."""
import logging, os, random, shutil, sys, tempfile, time
from pathlib import Path

SRC, DAYS = Path(os.getenv("TPO_TEST_DATA", "/data/premium")), float(os.getenv("TPO_TEST_DAYS", "0.5"))
NOW = int(time.time()) // 60 * 60 - 120
START = NOW - int(DAYS * 86400)
from datetime import datetime, timezone
os.environ["PREMIUM_TPO_START"] = datetime.fromtimestamp(START, timezone.utc).isoformat()

import mongomock

import btc_opt_teams as T
import btc_opt_versions as B
import btc_opt_web as W
import catalog as C
import dx_chain as X
import dx_desk as D

logging.disable(logging.CRITICAL)
X.OUT = SRC / "optchain_delta"


def go(name, times, late):
    d = Path(tempfile.mkdtemp(prefix="tpo_"))
    shutil.copytree(SRC / "btc_index_1m", d / "m")
    shutil.copy(SRC / "btc_index_1h.npz", d / "h.npz")
    B.STORE, W.HOURS, D.STATE, D.LATE_S = d / "m", d / "h.npz", d / "s", late
    db, slow, sig = mongomock.MongoClient()["t"], 0.0, 0.0
    db.premium_meta.insert_one({"_id": "fx", "rates": {"2026-12-01": 94.0}})
    for t in times:
        a = time.time()
        r = T.run(db, t)
        assert not r["errors"], r["errors"]
        slow, sig = max(slow, time.time() - a), max(sig, r.get("signals_s") or 0)
    st = T._load()
    acc = {a["_id"]: a for a in db.premium_accounts.find()}
    assert sorted(acc) == sorted(T.IDS)
    for i in T.IDS:
        assert abs(1e6 + acc[i]["realised"] - st["a"][i]["C"]) < 0.5 and not acc[i]["skipped"], (i, acc[i]["realised"], st["a"][i]["C"], acc[i]["skipped"])
        assert acc[i]["open"] == len(st["a"][i]["pos"])
    docs = {x["_id"]: x for x in db.premium_trades.find()}
    print(f"{name}: {len(times)} passes, slowest {slow:.1f} s (signals {sig:.1f} s), {len(docs)} trades, {sum(x['open'] for x in docs.values())} open, state {(D.STATE / T.STATE).stat().st_size // 1024} KB")
    shutil.rmtree(d)
    return docs


def main():
    assert len(T.IDS) == 10 and [a.id for a in C.ACCOUNTS if a.source == C.TPO] == list(T.IDS)
    random.seed(4)
    t, times = START + 60, []
    while t < NOW:
        times.append(t)
        t += random.choice([120, 120, 180, 240])
    n = int(os.getenv("TPO_TEST_PASSES", "60"))                      # the last ones short, what comes before in one piece
    a, b = go("one pass", [NOW], 10 ** 9), go("short passes", times[-n:] + [NOW], 10 ** 9)
    key = lambda x: tuple(x[k] for k in ("entry_t", "exit_t", "entry", "exit", "fixed_qty", "reason", "setup", "r_net", "open"))
    bad = [k for k in a.keys() | b.keys() if k not in a or k not in b or key(a[k]) != key(b[k])]
    print("the same trades:", len(a) - len(bad), "of", len(a.keys() | b.keys()), bad[:3])
    try:
        import resource
        print("peak memory", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, "MB")
    except ImportError:
        pass
    return 1 if bad or not a else 0


if __name__ == "__main__":
    sys.exit(main())
