"""The six Bitcoin option-buying versions (btc_opt_versions.py) on a made-up market: a random bitcoin index, and option chains priced from
it with a bid / ask gap. Checks the desk's own way of running them (short cycles, state saved between them) and the rules every trade
must keep. No network, no real database.      python premium-paper-service/test_btc_opt.py
Needs numpy and mongomock. (Against the study itself, 24 Dec 2026: 33,166 signals at 400 moments the same, and on the quotes the desk
recorded 10 - 21 Dec 2026 every trade of the study with the same contract and entry minute.)"""
import math
import os
import random
import sys
import tempfile
import types
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_bov_")
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import btc_opt_versions as B  # noqa: E402
import catalog as C  # noqa: E402
import dx_chain as X  # noqa: E402
import dx_desk as D  # noqa: E402
import dx_engine as E  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else detail)
    if not ok:
        FAILS.append(name)


# ── the wiring ──
acc = [a for a in C.ACCOUNTS if a.source == C.BOV]
check("one account a rule, ids unique", {a.id for a in acc} == set(B.RULES) and len(C.BY_ID) == len(C.ACCOUNTS))
check("on the BTC option market only", all([m for m, _ in a.books] == ["BTC_OPT"] for a in acc))
check("they start at BOV_START_T", all(SG._start_of("BTC_OPT", a).timestamp() == S.BOV_START_T for a in acc))

# ── the market: a day-start 34 days of minutes, the quotes only for the last 3 days ──
DAY0 = 1_790_000_000 // 86400 * 86400
N = 34 * 1440
rng = np.random.default_rng(3)          # a market in which all six get signals
move = rng.standard_t(4, N) * 0.00055 * (1 + 0.8 * np.sin(np.arange(N) / 1440 * 2 * np.pi))
close = 48_000 * np.exp(np.cumsum(move - move.mean()))
open_ = np.r_[close[0], close[:-1]]
high, low = np.maximum(open_, close) * (1 + rng.random(N) * 0.0003), np.minimum(open_, close) * (1 - rng.random(N) * 0.0003)
vol = rng.gamma(2.0, 4000, N)
IDX = {DAY0 + 60 * i: (open_[i], high[i], low[i], close[i], 0.0) for i in range(N) if i % 997 or not i}      # now and then a minute is missing
PRP = {DAY0 + 60 * i: (open_[i], high[i], low[i], close[i], vol[i]) for i in range(N)}
START, END = DAY0 + 31 * 86400 + 3600, DAY0 + 34 * 86400 - 3600
S.BOV_START_T = START
clock = [0.0]


def fetch(sym, a, b):
    src = IDX if sym == B.INDEX else PRP
    return {t: src[t] for t in range(a, b + 60, 60) if t in src and t + 60 + B.FINAL_S <= clock[0]}


def price(call, s, k, y, v=0.55):
    sd = v * math.sqrt(max(y, 1e-9))
    d1 = math.log(s / k) / sd + sd / 2
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))      # noqa: E731
    return s * n(d1) - k * n(d1 - sd) if call else k * n(sd - d1) - s * n(-d1)


LISTED = {}                                                    # symbol -> its first minute
SNAPS = []
for t in range(START - 3000, END, 60):
    if t % 86400 == 7 * 3600:                                  # one minute of quotes is missing every day
        continue
    s = float(close[(t - DAY0) // 60 - 1])
    q = []
    for e in range(4):
        exp = (t // 86400 + e) * 86400 + 12 * 3600
        if exp <= t or exp - t > 3 * 86400:
            continue
        for k in range(int(s * .93 // 400) * 400, int(s * 1.07), 400):
            for call in (True, False):
                sym = f"{'C' if call else 'P'}-BTC-{k}-{E.datetime.fromtimestamp(exp, E.timezone.utc):%d%m%y}"
                LISTED.setdefault(sym, t)
                m = price(call, s, k, (exp - t) / 31_536_000)
                bid, ask = round(m * .985 - .5, 1), round(m * 1.015 + .5, 1)
                q.append([sym, bid if bid > 0 else None, ask, 9e3, 9e3, round(m, 4), .55, None, None])
    SNAPS.append({"t": t, "at": t + 4, "s": s, "q": q})
AT = {x["t"]: x for x in SNAPS}
X.read_snaps = lambda und, a, b=None, root=None: (x for x in SNAPS if a <= x["t"] <= (b if b is not None else END))
real_day = SNAPS[-1]["t"]


def replay(folder, steps):
    """Every trade of the six after cycles at the given times; the states and minutes in `folder`."""
    D.STATE, B.STORE = Path(os.environ["PREMIUM_DATA_DIR"]) / folder / "state", Path(os.environ["PREMIUM_DATA_DIR"]) / folder / "min"
    db = mongomock.MongoClient().db
    errors = {}
    for now in steps:
        clock[0] = now
        errors.update(B.run(db, now, fetch)["errors"])
    keep = ("_id", "sym", "side", "entry_t", "exit_t", "entry", "exit", "stop", "target", "reason", "open", "qty", "pnl", "vol_cap", "setup")
    return sorted(({k: d.get(k) for k in keep} | {"T": d["info"]["T"], "d": d["info"]["d"], "leg": d["legs"][0], "acct": d["acct"]}
                   for d in db.premium_trades.find({})), key=lambda d: d["_id"]), errors, db


late, D.LATE_S = D.LATE_S, 10 ** 9
one, err1, db1 = replay("one", [END + 60])
D.LATE_S = late
pick = random.Random(3)
steps, now = [], START - 400.0
while now < END:
    steps.append(now)
    now += pick.choice([60, 120, 120, 121, 240, 600, 1100])
many, err2, db2 = replay("many", steps + [END + 60])
check("no errors", not err1 and not err2, (err1, err2))
check("all six traded", {d["acct"] for d in one} == set(B.RULES), sorted({d["acct"] for d in one}))
check("short cycles give the same trades as one pass", one == many, next(((a, b) for a, b in zip(one, many) if a != b), (len(one), len(many))))

# ── what every trade must keep ──
k = B.candles(END + 60, fetch=fetch)
for d in one:
    r, leg = B.RULES[d["acct"]], d["leg"]
    typ, _, strike, exp = E.parse(leg["sym"])
    sig = B.signals(r, k)
    j = int(np.searchsorted(sig["T"], d["T"]))
    good = sig["T"][j] == d["T"] and sig["d"][j] == d["d"] and (typ == "C") == (d["d"] > 0)
    fill = min(t for t in range(d["T"] + 60, d["T"] + 400, 60) if t in AT and t > min(u for u in range(d["T"], d["T"] + 240, 60) if u in AT))
    good &= d["entry_t"] == fill and d["entry"] == next(x[2] for x in AT[fill]["q"] if x[0] == leg["sym"])
    good &= exp - d["T"] >= r.min_hours * 3600 and d["T"] >= START and d["T"] - LISTED[leg["sym"]] >= B.LISTED_S
    if not d["open"]:
        good &= d["exit_t"] <= max(d["T"] + r.hold * 60, d["entry_t"]) + 180 and d["exit_t"] <= exp - r.before * 60 + 180
        good &= d["exit"] == (next(x[1] for x in AT[d["exit_t"]]["q"] if x[0] == leg["sym"]) or 0)
        mark = lambda t: next(x[5] for x in AT[t]["q"] if x[0] == leg["sym"])      # noqa: E731,B023
        before = max(t for t in AT if t < d["exit_t"])
        if d["reason"] == "stop":
            good &= mark(before) <= d["entry"] * (1 - r.stop / 100)
        if d["reason"] == "target":
            good &= mark(before) >= d["entry"] * (1 + r.target / 100)
        if r.stop and d["reason"] not in ("stop",):
            good &= all(mark(t) > d["entry"] * (1 - r.stop / 100) for t in range(d["entry_t"] + 60, before, 60) if t in AT)
    good &= d["vol_cap"] == (2000 if d["entry"] < 10 else 7500) and d["setup"].endswith(f"BTC {k.close_at(d['entry_t'] - 60):,.0f}")
    if not good:
        check(f"rules kept by {d['_id']}", False, d)
        break
else:
    check(f"every one of {len(one)} trades keeps its rules", True)
check("one trade at a time", all(a["exit_t"] is not None and a["exit_t"] <= b["entry_t"] for a, b in zip(one, one[1:]) if a["acct"] == b["acct"]))
a = db1.premium_accounts.find_one({"_id": "S029-V185"})
first = min((d for d in one if d["acct"] == "S029-V185"), key=lambda d: d["entry_t"])
check("1% of the account in premium a trade", 0.985 <= first["qty"] * first["entry"] * 0.001 * 94 / 10_000 <= 1.0 or first["qty"] == first["vol_cap"], first["qty"])
check("the account shows", a["source"] == C.BOV and a["capital"] == 1_000_000 and a["closed"] + a["open"] == sum(d["acct"] == "S029-V185" for d in one))

# ── faults ──
clock[0] = END + 60


def down(sym, a_, b_):
    raise OSError("Delta is not answering")


B.STORE = Path(os.environ["PREMIUM_DATA_DIR"]) / "none"
info = B.run(mongomock.MongoClient().db, END + 60, down)
check("no candles at all: said on every row, nothing raised", len(info["errors"]) == 6 and all("Delta" in v for v in info["errors"].values()), info)
db = mongomock.MongoClient().db
D.STATE, B.STORE = (Path(os.environ["PREMIUM_DATA_DIR"]) / "late" / x for x in ("state", "min"))
B.run(db, END + 60, fetch)
check("quotes a day old open nothing", all(d["T"] > END - 1500 for d in db.premium_trades.find({}, {"info": 1}) for d in [d["info"]]))
S.BOV_START_T = END + 7200
info = B.run(db, END + 60, fetch)
check("before the start: waiting", info.get("waiting") == 6 and not info["errors"], info)
print("FAILED: " + ", ".join(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
