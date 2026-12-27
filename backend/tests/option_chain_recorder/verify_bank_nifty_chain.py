"""The option-chain recorder with Bank Nifty (27 Dec 2026), against a stand-in for the broker and the instruments list. No broker, no
database, a throwaway folder:   python backend/tests/option_chain_recorder/verify_bank_nifty_chain.py"""
import asyncio
import gzip
import importlib
import json
import os
import sys
import tempfile
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="optchain_"))
os.environ["INTRADAY_DATA_DIR"] = str(TMP)
IST = timezone(timedelta(hours=5, minutes=30))
SPOT = {"99926000": 25012.4, "99926009": 62044.0, "99926017": 13.9}
EXPS = {"NIFTY": ["2026-12-29", "2027-01-05", "2027-01-12"], "BANKNIFTY": ["2026-12-29", "2027-01-25", "2027-02-23"]}
CONTRACTS = [{"asset_class": "INDEX_OPTION", "underlying_symbol": u, "expiry": e, "strike": float(k), "option_type": cp, "angel_exchange": "NFO",
              "angel_token": f"{u[0]}{i}{k}{cp[0]}"} for u, step in (("NIFTY", 50), ("BANKNIFTY", 50)) for i, e in enumerate(EXPS[u])
             for k in range({"NIFTY": 24000, "BANKNIFTY": 60500}[u], {"NIFTY": 26001, "BANKNIFTY": 63501}[u], step) for cp in ("CE", "PE")]
calls, fail = [], {"bn": False, "hang": False}


class Found:
    def __init__(self, rows):
        self.rows = rows

    def __aiter__(self):
        async def go():
            for r in self.rows:
                yield r
        return go()


def match(d, q):
    for k, v in q.items():
        x = d.get(k)
        if isinstance(v, dict):
            if "$in" in v and x not in v["$in"] or "$gte" in v and x < v["$gte"] or "$lte" in v and x > v["$lte"] or "$ne" in v and x == v["$ne"]:
                return False
        elif x != v:
            return False
    return True


class Instruments:
    async def distinct(self, field, q):
        return sorted({d[field] for d in CONTRACTS if match(d, q)})

    def find(self, q, _fields=None):
        return Found([d for d in CONTRACTS if match(d, q)])


class Angel:
    async def full_quote(self, req):
        toks = [t for ts in req.values() for t in ts]
        calls.append(toks)
        if any(t.startswith("B") for t in toks):
            if fail["bn"]:
                raise RuntimeError("the broker said no")
            if fail["hang"]:
                await asyncio.sleep(3600)
        return {t: {"ltp": SPOT[t]} if t in SPOT else {"ltp": 100.0, "bid": 99.6, "bid_qty": 65, "ask": 100.4, "ask_qty": 65, "oi": 5, "volume": 7} for t in toks}


app, core, services = types.ModuleType("app"), types.ModuleType("app.core"), types.ModuleType("app.services")
db, cal, ang = types.ModuleType("app.core.db"), types.ModuleType("app.services.market_calendar"), types.ModuleType("app.services.angel_client")
db.instruments_collection, ang.angel_client, cal.is_trading_day = Instruments(), Angel(), lambda _d: True
services.market_calendar, services.__path__, app.__path__, core.__path__ = cal, [str(ROOT / "app" / "services")], [], []
sys.modules.update({"app": app, "app.core": core, "app.core.db": db, "app.services": services, "app.services.market_calendar": cal, "app.services.angel_client": ang})
R = importlib.import_module("app.services.option_chain_recorder")
fails = 0


def check(what, ok):
    global fails
    fails += not ok
    print(("ok    " if ok else "FAIL  ") + what)


async def minutes(first, n):
    """The recorder's own loop, its clock moved on a minute at every rest."""
    clock = {"t": first}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["t"]
    real, R.datetime, R.asyncio = R.datetime, Clock, types.SimpleNamespace(**{k: getattr(asyncio, k) for k in ("to_thread", "wait_for")}, sleep=None)

    async def rest(_s):
        n[0] -= 1
        if n[0] <= 0:
            raise asyncio.CancelledError
        clock["t"] += timedelta(minutes=1)
    R.asyncio.sleep = rest
    try:
        await R.recorder_loop()
    except asyncio.CancelledError:
        pass
    R.datetime, R.asyncio = real, asyncio


def lines(folder, day):
    p = TMP / folder / f"{day}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


D1, D2 = "2026-12-28", "2026-12-29"
at = lambda d, hm: datetime.fromisoformat(f"{d}T{hm}:04+05:30")  # noqa: E731
asyncio.run(minutes(at(D1, "10:00"), [3]))
n, b = lines("optchain", D1), lines("optchain_bn", D1)
check("NIFTY is recorded as before: two expiries, ATM +-10 strikes, 84 contracts, every minute", len(n) == 3 and all(
    r["exp"] == EXPS["NIFTY"][:2] and len(r["rows"]) == 84 and r["spot"] == SPOT["99926000"] and r["vix"] == 13.9 for r in n))
check("Bank Nifty beside it: its nearest expiry, ATM +-10 strikes of 100, 42 contracts, every minute", len(b) == 3 and all(
    r["exp"] == EXPS["BANKNIFTY"][:1] and len(r["rows"]) == 42 and r["spot"] == SPOT["99926009"] for r in b)
    and sorted({x[1] for x in b[0]["rows"]}) == [61000.0 + 100 * i for i in range(21)])
check("the same row format as NIFTY's", all(len(x) == 10 for x in b[0]["rows"]) and b[0]["rows"][0] == [0, 61000.0, "C", 100.0, 99.6, 65, 100.4, 65, 5, 7])
bn = [c for c in calls if any(t.startswith("B") for t in c)]
check("one request a minute for it, inside the broker's 50 instruments", len(bn) == 3 and all(len(c) <= 50 for c in bn))
asyncio.run(minutes(at(D2, "10:00"), [2]))
b = lines("optchain_bn", D2)
check("on its expiry day the next expiry too", len(b) == 2 and b[0]["exp"] == EXPS["BANKNIFTY"][:2] and len(b[0]["rows"]) == 84)
fail["bn"] = True
asyncio.run(minutes(at(D2, "11:00"), [3]))
check("the broker refuses Bank Nifty: NIFTY goes on, the fault is counted", len(lines("optchain", D2)) == 5 and len(lines("optchain_bn", D2)) == 2
      and R.bn_status["errors"] == 3 and R.status["errors"] == 0)
fail.update(bn=False, hang=True)
wait, R._record_bn.__globals__["asyncio"] = asyncio.wait_for, asyncio


async def slow():
    real = asyncio.wait_for
    asyncio.wait_for = lambda c, _t: real(c, 0.05)
    try:
        await R._record_bn(at(D2, "12:00"))
    finally:
        asyncio.wait_for = real
asyncio.run(slow())
check("a request that never answers is given up", R.bn_status["errors"] == 4)
fail["hang"] = False
asyncio.run(minutes(at(D2, "15:36"), [1]))
check("both files are compressed after the close", all((TMP / f / f"{D2}.jsonl.gz").exists() and not (TMP / f / f"{D2}.jsonl").exists() for f in ("optchain", "optchain_bn"))
      and len(gzip.open(TMP / "optchain_bn" / f"{D2}.jsonl.gz", "rt").read().splitlines()) == 2)
sys.path[:0] = [str(ROOT / "research" / "youtube_shortlist_2026_11"), *(str(p) for p in (ROOT / "research").iterdir() if p.is_dir())]
try:
    import ze_opt as O
    c = O.load_day(TMP / "optchain_bn" / f"{D2}.jsonl.gz")
    check("the paper desk's reader reads the file", c.date == D2 and c.exp == EXPS["BANKNIFTY"][:2] and len(c.q) == 84 and c.q[("2026-12-29", 62000.0, "C")][0][1] == 99.6)
except ImportError as exc:
    print("skip  the paper desk's reader:", exc)
print("ALL PASSED" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
