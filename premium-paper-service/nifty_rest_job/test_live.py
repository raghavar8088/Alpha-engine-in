"""The job (live.py) over recorded sessions, started every few minutes as on the server, against one run a day after the close.
    IDX1M_DIR=<NIFTY's minutes> ZE_OPTCHAIN_DIR=<recorded option quotes> PREMIUM_REPO_ROOT=<repository> NVR_APP=<.../premium-paper-service> \\
    python test_live.py <first day> <last day> [minutes between two runs] [folder for the results, for test_nifty_rest.py]
Checks: a trade that has been made never changes and never goes away, nothing is bought before the start, the trades are those of the whole-day runs, every book
starts from its file in every run, and a broken strategy stops no other. Paper only."""
import copy
import json
import logging
import os
import sys
import tempfile
import time
import types
from datetime import date, datetime, timedelta
from pathlib import Path

A, Z = sys.argv[1:3]
STEP, KEEP = int(sys.argv[3]) if len(sys.argv) > 3 else 5, Path(sys.argv[4]) if len(sys.argv) > 4 else None
TMP = Path(tempfile.mkdtemp(prefix="nifty_rest_"))
os.environ.update(NVR_START=A, NVR_OUT=str(TMP))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import live as L  # noqa: E402

import feeds as F  # noqa: E402  isort: skip

logging.disable(logging.ERROR)
ok, IST = True, L.IST


def check(name, cond, detail=""):
    global ok
    print("ok  " if cond else "FAIL", name, detail, flush=True)
    ok = ok and bool(cond)


FILES = {d: p for d, p in L.chain_files().items() if d <= Z}
DAYS = [d for d in sorted(FILES) if A <= d <= Z]
y, m, d = map(int, Z.split("-"))
WHOLE = F.index_market("NIFTY", date.fromisoformat(A) - timedelta(days=L.HISTORY_DAYS), None, datetime(y, m, d, 20, 0, tzinfo=IST))[0]
CHAINS: dict = {}
REAL = L.load_chain


def at_time(now: datetime):
    """The job's world at that moment: the recorder's file and NIFTY's minutes as far as they had come."""
    t = now.timestamp()

    def chain(path):
        p = str(path)
        if p not in CHAINS:
            for old in list(CHAINS)[:-2]:                                                # a few days at a time: a day's quotes are large
                del CHAINS[old]
            CHAINS[p] = REAL(path)
        c = CHAINS[p]
        n = int((c.t <= t).sum()) if c is not None else 0
        if c is None or n == len(c.t):
            return c
        c = copy.copy(c)
        c.q, c.t, c.spot, c.vix = {k: a[:n] for k, a in c.q.items()}, c.t[:n], c.spot[:n], c.vix[:n]
        return c

    def nifty(_now):
        s = WHOLE.t + 60 <= t
        return types.SimpleNamespace(date=WHOLE.date, **{k: getattr(WHOLE, k)[s] for k in ("day", "t", "o", "h", "l", "c")})

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)
    L.chain_files, L.load_chain, L.nifty, L.datetime = (lambda: {k: v for k, v in FILES.items() if k <= now.date().isoformat()}), chain, nifty, Clock


def result() -> dict:
    return json.loads((L.OUT / "result.json").read_text(encoding="utf-8"))


def trades(res: dict) -> dict:
    return {x["_id"]: x for a in res["accounts"].values() for x in a["docs"]}


FIXED = ("entry", "entry_t", "side", "fixed_qty", "date", "sym", "setup", "unit")
done, seen, gone, moved, errors, spent, runs, early = {}, {}, [], [], [], [], 0, 0
times = [f"{x // 60:02d}:{x % 60:02d}" for x in range(9 * 60 + 13, 15 * 60 + 52, STEP)] + ["17:22", "19:22"]
for day in DAYS:
    for hm in times:
        now = datetime.fromisoformat(f"{day}T{hm}:31+05:30")
        at_time(now)
        t0 = time.perf_counter()
        r = L.run()
        spent.append(time.perf_counter() - t0)
        runs += 1
        res = result()
        errors += [(day, hm, i, a["error"]) for i, a in res["accounts"].items() if a["error"]] + ([(day, hm, "the run")] if r else [])
        cur = trades(res)
        keep = lambda x: res["since"] is None or x["exit_date"] >= res["since"] or x["open"]                                      # noqa: E731
        gone += [(day, hm, k) for k, x in seen.items() if k not in cur and keep(x)]
        moved += [(day, hm, k) for k, x in seen.items() if k in cur and any(x[f] != cur[k][f] for f in FIXED)]
        moved += [(day, hm, k, "finished trade changed") for k, x in done.items() if k in cur and x != cur[k]]
        early += sum(x["entry_t"] < datetime.fromisoformat(f"{A}T09:15:00+05:30").timestamp() for x in cur.values())
        if KEEP and (hm in ("17:22",) or hm.endswith(("18", "38", "58"))):
            KEEP.mkdir(parents=True, exist_ok=True)
            (KEEP / f"result_{day}_{hm.replace(':', '')}.json").write_text(json.dumps(res), encoding="utf-8")
        done.update({k: x for k, x in cur.items() if not x["open"]})
        seen.update(cur)
print(f"{len(DAYS)} sessions, {runs} runs, {1000 * sum(spent) / len(spent):.0f} ms each (longest {max(spent):.1f} s, without loading the files)")
check("no run failed and no strategy stopped", not errors, str(errors[:3]))
check("no trade went away", not gone, str(gone[:3]))
check("no trade changed", not moved, str(moved[:3]))
check("nothing was bought before the start", not early)
stepwise, held = dict(done), {k: x for k, x in seen.items() if x["open"] and k not in done}

L.OUT = TMP / "whole"
L.OUT.mkdir()
whole: dict = {}
for day in DAYS:
    at_time(datetime.fromisoformat(f"{day}T19:22:31+05:30"))
    L.LATE_S = 10 ** 9
    L.run()
    whole.update(trades(result()))
a, b = {k: x for k, x in whole.items() if not x["open"]}, stepwise
same = sum(k in b and all(x[f] == b[k][f] for f in (*FIXED, "exit", "exit_t", "reason", "r_net")) for k, x in a.items())
check("the same finished trades as in one run a day", same == len(a) == len(b), f"{same} of {len(a)} and {len(b)}")
check("the same open trades", {k for k, x in whole.items() if x["open"]} == set(held), str(len(held)))
n = {i: (sum(x["acct"] == i for x in b.values()), sum(L.rupees(x) for x in b.values() if x["acct"] == i)) for i in (r.id for r in L.R.RULES)}
print("finished trades and rupees by account:", {i: (c, round(v)) for i, (c, v) in n.items()})

L.OUT = TMP / "broken"                                        # one strategy that fails: the others go on, and it goes on from its own file afterwards
L.OUT.mkdir()
L.LATE_S = 1200
rule = L.R.BY_ID["NV-019-1"]
real_at = rule.at
at_time(datetime.fromisoformat(f"{DAYS[0]}T11:03:31+05:30"))
L.run()
first = trades(result())
object.__setattr__(rule, "at", lambda *a: 1 / 0)
at_time(datetime.fromisoformat(f"{DAYS[0]}T11:08:31+05:30"))
L.run()
x = result()["accounts"]
check("a strategy that fails keeps its trades and says so", x[rule.id]["error"] and x[rule.id]["say"][0] == "error" and not any(v["error"] for i, v in x.items() if i != rule.id)
      and x[rule.id]["docs"] == [t for t in first.values() if t["acct"] == rule.id])
object.__setattr__(rule, "at", real_at)
at_time(datetime.fromisoformat(f"{DAYS[0]}T11:13:31+05:30"))
L.run()
x = result()["accounts"]
check("and goes on in the next run", not any(v["error"] for v in x.values()))
(L.OUT / "books" / f"{rule.id}.json").unlink()
at_time(datetime.fromisoformat(f"{DAYS[0]}T11:18:31+05:30"))
L.run()
check("a lost file is never started anew", "gone" in (result()["accounts"][rule.id]["error"] or ""))
print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
