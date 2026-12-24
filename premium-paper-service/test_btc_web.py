"""The twelve further Bitcoin option buyers (btc_opt_web.py) on a made-up market: a random bitcoin index with two years of hours behind
it, and option chains priced from it with a bid / ask gap. Checks the desk's own way of running them (cycles, state saved between
them) and the rules every trade must keep. No network, no real database.      python premium-paper-service/test_btc_web.py
Needs numpy and mongomock. (Against the study itself, 24 Dec 2026: every signal of its two years the same, and on the
quotes the desk recorded 10 - 21 Dec 2026 all 34 of its trades with the same contract and entry minute.)"""
import functools
import json
import math
import os
import random
import re
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="premium_bow_"))
os.environ["PREMIUM_DATA_DIR"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import bson  # noqa: E402
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import btc_opt_versions as B  # noqa: E402
import btc_opt_web as W  # noqa: E402
import catalog as C  # noqa: E402
import dx_chain as X  # noqa: E402
import dx_desk as D  # noqa: E402
import dx_engine as E  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else detail, flush=True)
    if not ok:
        FAILS.append(name)


# ── the wiring ──
acc = [a for a in C.ACCOUNTS if a.source == C.BOW]
check("one account a rule, ids unique", {a.id for a in acc} == set(W.RULES) and len(C.BY_ID) == len(C.ACCOUNTS))
check("on the BTC option market only", all([m for m, _ in a.books] == ["BTC_OPT"] for a in acc))
check("they start at BOW_START_T", all(SG._start_of("BTC_OPT", a).timestamp() == S.BOW_START_T for a in acc))
X.read_snaps, D._seed = (lambda *a, **k: iter(())), (lambda *a: None)                  # nothing recorded, nothing asked of Delta
info = D.run(mongomock.MongoClient().db, datetime.now(timezone.utc))
check("the option books' own step leaves them alone", info["books"] == sum(a.source == C.DXO for a in C.ACCOUNTS) and not info["errors"], info)

# ── the market: hours since 1 Mar 2024, then 41 days of minutes, with quotes for the last 14 ──
SPLIT = 1_797_120_000 // 86400 * 86400                      # the first of the minutes
N = 41 * 1440
rng = np.random.default_rng(int(os.getenv("BOW_TEST_SEED", "2")))
day = np.arange(N) / 1440
drift = np.interp(day, [0, 24, 27, 32, 33.5, 36.5, 38, 41], [.02, -.01, -.01, .13, .08, .16, .08, -.06])     # down a little, up, a dip, up, down
noise = np.cumsum(rng.standard_t(4, N) * 0.0004 * (1 + 0.8 * np.sin(day * 2 * np.pi)))
noise -= np.convolve(noise, np.ones(2880) / 2880, "same")   # it stays near the drift
vol = rng.gamma(2.0, 4000, N)
for at, size in ((29.5, .035), (32.0, .03), (35.0, .04), (39.5, -.06), (40.5, -.05)):                        # four hours of a rush, on five times the volume
    i = int(at * 6) * 240
    drift += size * (np.clip((np.arange(N) - i) / 240, 0, 1) - np.clip((np.arange(N) - i - 720) / 2880, 0, 1))
    vol[i:i + 240] *= 5
close = 48_000 * np.exp(drift + noise)
open_ = np.r_[close[0], close[:-1]]
high, low = np.maximum(open_, close) * (1 + rng.random(N) * 0.0003), np.minimum(open_, close) * (1 - rng.random(N) * 0.0003)
IDX = {SPLIT + 60 * i: (open_[i], high[i], low[i], close[i], 0.0) for i in range(N) if i % 997 or not i}      # now and then a minute is missing
PRP = {SPLIT + 60 * i: (open_[i], high[i], low[i], close[i], vol[i]) for i in range(N)}
HN = (SPLIT - W.FIRST_H) // 3600
wave = np.sin(np.arange(HN) / 24 / 9) * 0.03 + np.cumsum(rng.normal(0, 0.0015, HN)) * 0.15
hc = close[0] * np.exp(wave - wave[-1])
ho = np.r_[hc[0], hc[:-1]]
OLD = {W.FIRST_H + 3600 * i: (ho[i], max(ho[i], hc[i]) * 1.002, min(ho[i], hc[i]) * .998, hc[i], 5e5) for i in range(HN)}
START, END = SPLIT + 27 * 86400 + 3600, SPLIT + N * 60 - 7200
S.BOW_START_T, clock, asked = START, [0.0], []


def fetch(sym, a, b):
    src = IDX if sym == B.INDEX else PRP
    return {t: src[t] for t in range(a, b + 60, 60) if t in src and t + 60 + B.FINAL_S <= clock[0]}


def minute_hour(t):
    i = (t - SPLIT) // 60
    return float(open_[i]), float(high[i:i + 60].max()), float(low[i:i + 60].min()), float(close[i + 59]), float(vol[i:i + 60].sum())


def fetch_hours(sym, a, b):
    asked.append((sym, a, b))
    return {t: OLD[t] if t < SPLIT else minute_hour(t) for t in range(a, b + 3600, 3600)}


def price(call, s, k, y, v=0.55):
    sd = v * math.sqrt(max(y, 1e-9))
    d1 = math.log(s / k) / sd + sd / 2
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))      # noqa: E731
    return s * n(d1) - k * n(d1 - sd) if call else k * n(sd - d1) - s * n(-d1)


def spot_at(t):
    return float(close[(t - SPLIT) // 60 - 1])


def quoted(t):
    return START - 3000 <= t < END and t % 86400 != 7 * 3600      # one minute of quotes is missing every day


@functools.lru_cache(None)
def row(t, sym):
    """[symbol, bid, ask, sizes, mark, ...] of a contract at minute t."""
    typ, _, k, exp = E.parse(sym)
    m = price(typ == "C", spot_at(t), k, (exp - t) / 31_536_000)
    bid = round(m * .985 - .5, 1)
    return [sym, bid if bid > 0 else None, round(m * 1.015 + .5, 1), 9e3, 9e3, round(m, 4), .55, None, None]


STEP = 1000
EXPS = [SPLIT + 86400 * i + 43200 for i in range(27, 41 + 60)]
KIND = {e: ((x := datetime.fromtimestamp(e, timezone.utc)).weekday() == 4, x.weekday() == 4 and (x + timedelta(days=7)).month != x.month) for e in EXPS}
NAME = {e: datetime.fromtimestamp(e, timezone.utc).strftime("%d%m%y") for e in EXPS}


@functools.lru_cache(None)
def listed(t):
    """The strikes Delta lists at minute t: three around the price, for the next days, the next Fridays and the ends of the next months."""
    k0 = round(spot_at(t) / STEP) * STEP
    es = [e for e in EXPS if 0 < e - t < 1.6 * 86400 or (e > t and KIND[e][0] and e - t < 9.5 * 86400) or (e > t and KIND[e][1] and e - t < 56 * 86400)]
    return tuple(f"{c}-BTC-{k}-{NAME[e]}" for e in es for k in (k0 - STEP, k0, k0 + STEP) for c in "CP")


ENGINES: list = []


class Seen(B.BookEngine):
    def __init__(self, *a):
        super().__init__(*a)
        ENGINES.append(self)


B.BookEngine = Seen


def read(und, a, b=None, root=None):
    """The recorded minutes: what is listed, and what a book holds or has ordered, as the desk's recorder keeps them."""
    for t in range(-(-a // 60) * 60, min(END if b is None else b, END) + 60, 60):
        if quoted(t):
            held = {x.sym for e in ENGINES if e.pos for x in e.pos.legs} | {x[0] for e in ENGINES for o in e.orders if o.kind == "open" for x in o.legs}
            yield {"t": t, "at": t + 4, "s": spot_at(t), "q": [row(t, q) for q in sorted(held.union(listed(t))) if E.parse(q)[3] > t]}


X.read_snaps = read


def replay(folder, steps):
    """Every trade after cycles at the given times; the hours in `folder`, the states and the minutes' day files in memory."""
    W.HOURS = TMP / folder / "h.npz"
    MEM.clear()
    STATES.clear()
    db, errors = mongomock.MongoClient().db, {}
    for now in steps:
        clock[0] = now
        ENGINES.clear()
        errors.update(W.run(db, now, fetch, fetch_hours)["errors"])
    keep = ("_id", "sym", "side", "entry_t", "exit_t", "entry", "exit", "stop", "target", "reason", "open", "qty", "pnl", "vol_cap", "setup", "info")
    docs = list(db.premium_trades.find({}))
    [bson.encode(d) for d in docs]                           # the real database refuses numpy values
    return sorted(({k: d.get(k) for k in keep} | {"leg": d["legs"][0], "acct": d["acct"]} for d in docs), key=lambda d: d["_id"]), errors, db


MEM, STATES = {}, {}                                         # as text, like the files that test_btc_opt.py checks
B._read_day, B._write_day = (lambda root, d: MEM.get(d)), (lambda root, d, m: MEM.__setitem__(d, m))
D._load = lambda acct, mk, slot=None: json.loads(STATES[acct]) if acct in STATES else None
D._save = lambda acct, mk, slot, st: STATES.__setitem__(acct, json.dumps(st))
D.LATE_S = 10 ** 9                                           # the late rule has its own check below
one, err1, db1 = replay("one", [END + 60])
check("no errors", not err1, err1)
count = {a: sum(d["acct"] == a for d in one) for a in W.RULES}
check("every one traded", all(count.values()), count)
print("     trades", sum(count.values()), "reasons", sorted({d["reason"] for d in one}), flush=True)
pick = random.Random(3)
steps, now = [], START - 400.0
while now < END:
    steps.append(now)
    now += pick.choice([60, 121, 600, 14400, 21600, 28800, 36000])
many, err2, _ = replay("many", steps + [END + 60])
check(f"{len(steps) + 1} cycles give the same trades as one pass", one == many and not err2,
      next(((a, b) for a, b in zip(one, many) if a != b), (len(one), len(many), err2)))

# ── the hours ──
m = np.load(TMP / "many" / "h.npz")["m"]
want = np.array([(t, *(OLD[t] if t < SPLIT else minute_hour(t))) for t in m[:, 0].astype(int)])
flat = np.array([all(SPLIT + 60 * i in IDX for i in range((int(t) - SPLIT) // 60, (int(t) - SPLIT) // 60 + 60)) if t >= SPLIT else True for t in m[:, 0]])
check("hours from 1 Mar 2024 without a gap", m[0, 0] == W.FIRST_H and np.all(np.diff(m[:, 0]) == 3600) and m[-1, 0] == (END + 60) // 3600 * 3600 - 3600)
check("the minutes' own hours", np.allclose(m[flat, 1:], want[flat, 1:], rtol=2e-7), int((~np.isclose(m[flat, 1:], want[flat, 1:], rtol=2e-7)).sum()))
n_asked = len(asked)
W.hours(B.candles(END + 60, fetch=fetch), fetch_hours)
check("Delta is asked for old hours only once", len(asked) == n_asked)
W.HOURS.write_bytes(b"broken")
again = W.hours(B.candles(END + 60, fetch=fetch), fetch_hours)
check("an unreadable file is read again from Delta", np.allclose(again[:, 1:5], m[:, 1:5], rtol=2e-7) and len(asked) > n_asked)

# ── what every trade must keep ──
k = B.candles(END + 60, fetch=fetch)
bars = W.Bars(k, m)
SIG = {a: W.signals(r, bars) for a, r in W.RULES.items()}


for d in one:
    r, leg, q = W.RULES[d["acct"]], d["leg"], d["info"]
    typ, _, strike, exp = E.parse(leg["sym"])
    sig, T = SIG[d["acct"]], q["T"]
    j = int(np.searchsorted(sig["T"], T))
    good = sig["T"][j] == T and sig["d"][j] == q["d"] and (typ == "C") == (q["d"] > 0) and T >= START
    seen = min(u for u in range(T, T + 240, 60) if quoted(u))
    fill = min(t for t in range(seen + 60, seen + 400, 60) if quoted(t))
    spot = k.close_at(T - 60)
    good &= d["entry_t"] == fill and d["entry"] == row(fill, leg["sym"])[2]
    fits = [e for e in EXPS if (e - T >= 6 * 3600 if r.expiry == "daily" else KIND[e][0] and e - T >= 2 * 86400 if r.expiry == "weekly"
                                else KIND[e][1] and e - T >= 20 * 86400)]
    old = listed(max(u for u in range(T - 2400, T - 1799, 60) if quoted(u)))           # listed half an hour before the signal
    near = [abs(E.parse(q)[2] - spot) for q in listed(seen) if q in old and q[0] == typ and E.parse(q)[3] == exp]
    good &= exp == min(fits) and leg["sym"] in old and abs(strike - spot) == min(near)
    btc, dr = k.close_at(d["entry_t"] - 60), q["d"]
    away = r.atr_stop * sig["atr"][j] if r.atr_stop else max((btc - sig["lo"][j]) if dr > 0 else (sig["hi"][j] - btc), btc * .0005) if r.bar_stop else None
    ends = min(T + r.hold * 60, exp - r.before * 60)
    if r.opposite:
        raw = sig["down" if dr > 0 else "up"]
        ends = min([ends] + [int(x) for x in raw[raw > T][:1]])

    def trigger(t):
        """Why the trade must end at the look of minute t, or None."""
        now_btc, mk = k.close_at(t - 60), row(t, leg["sym"])[5]
        if away is not None and dr * (now_btc - btc) <= -away:
            return "bitcoin stop"
        if away is not None and r.rr and dr * (now_btc - btc) >= r.rr * away:
            return "bitcoin target"
        if r.stop and mk <= d["entry"] * (1 - r.stop / 100):
            return "stop"
        return "target" if r.target and mk >= d["entry"] * (1 + r.target / 100) else "time" if t >= ends else None
    last = d["exit_t"] if not d["open"] else END
    looks = [t for t in range(d["entry_t"] + 60, last, 60) if quoted(t)]
    first = next((t for t in looks if trigger(t)), None)
    if d["open"]:
        good &= first is None or first == looks[-1]
    else:
        why = trigger(first) if first else None
        good &= first == looks[-1] and d["exit"] == (row(d["exit_t"], leg["sym"])[1] or 0)
        good &= d["reason"] == why if why != "time" else d["reason"].startswith(("held", "opposite", "30 minutes"))
    good &= d["vol_cap"] == (2000 if d["entry"] < 10 else 7500)
    tail = re.search(r"BTC ([\d,]+)$", d["setup"])               # what the page's Rs 50,000 column reads (btcOpt10x.ts)
    good &= bool(tail) and int(tail[1].replace(",", "")) == round(btc) and ("bitcoin stop" in d["setup"]) == (away is not None)
    if not good:
        check(f"rules kept by {d['_id']}", False, d)
        break
else:
    check(f"every one of {len(one)} trades keeps its rules, minute by minute", True)
check("one trade at a time", all(a["exit_t"] is not None and a["exit_t"] <= b["entry_t"] for a, b in zip(one, one[1:]) if a["acct"] == b["acct"]))
days = [d["info"]["T"] // 86400 for d in one if d["acct"] == "S042-V093"]
check("the opening range trades once a day", len(days) == len(set(days)) >= 5, days)
a = db1.premium_accounts.find_one({"_id": "S202-V273"})
check("the account shows", a["source"] == C.BOW and a["capital"] == 1_000_000 and a["closed"] + a["open"] == count["S202-V273"], a)

# ── faults ──
clock[0] = END + 60


def down(*_a):
    raise OSError("Delta is not answering")


FULL = dict(MEM)
MEM.clear()
W.HOURS = TMP / "none.npz"
info = W.run(mongomock.MongoClient().db, END + 60, down, fetch_hours)
check("no candles at all: said on every row, nothing raised", len(info["errors"]) == len(acc) and all("Delta" in v for v in info["errors"].values()), info)
MEM.update(FULL)
info = W.run(mongomock.MongoClient().db, END + 60, fetch, lambda s_, a_, b_: {t: v for t, v in fetch_hours(s_, a_, b_).items() if t % 7200})
check("old hours with holes are refused, and nothing is stored", len(info["errors"]) == len(acc) and not W.HOURS.exists(), info)
D.LATE_S, W.HOURS = 1200, TMP / "one" / "h.npz"
ENGINES.clear()
STATES.clear()
db = mongomock.MongoClient().db
W.run(db, END + 60, fetch, fetch_hours)
check("quotes a day old open nothing", all(d["info"]["T"] > END - 1500 for d in db.premium_trades.find({})))
S.BOW_START_T = END + 7200
info = W.run(db, END + 60, fetch, fetch_hours)
check("before the start: waiting", info.get("waiting") == len(acc) and not info["errors"], info)
print("FAILED: " + ", ".join(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
