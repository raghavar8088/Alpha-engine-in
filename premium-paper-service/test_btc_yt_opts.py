"""The thirteen Bitcoin option strategies of btc_yt_opts.py on a made-up market of four days: a bitcoin index, the futures' minutes, their funding, and option
chains priced from the index with a bid / ask gap, written as files the way the desk's recorders write them. Checks how the desk runs them (many short
passes, some of them broken off between the trades and the kept state) and works every trade out again by hand. No network, no real database.
      python premium-paper-service/test_btc_yt_opts.py
Needs numpy and mongomock. (Against the study itself, 1 Jan 2027: all thirteen on the study's own prices of two years, 6,487 trades and days, with the same
minutes and the same results to the fifteenth decimal. On the quotes the desk recorded from 11 to 23 Dec 2026 3,575 short passes gave the same 100 trades as
one.)"""
import gzip
import json
import logging
import math
import os
import random
import shutil
import sys
import tempfile
import types
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="premium_byo_"))
os.environ.update(PREMIUM_DATA_DIR=str(ROOT), PREMIUM_BYO_START="2026-07-31T06:10:00+00:00")          # a Friday
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import mongomock  # noqa: E402
import numpy as np  # noqa: E402

import btc_opt_versions as V  # noqa: E402
import btc_yt_opts as Y  # noqa: E402
import catalog as C  # noqa: E402
import dx_chain as X  # noqa: E402
import dx_desk as D  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else detail, flush=True)
    if not ok:
        FAILS.append(name)


def at(text):
    return int(datetime.fromisoformat(text + "+00:00").timestamp())


# ── the wiring ──
acc = [a for a in C.ACCOUNTS if a.source == C.BYO]
IDS = [a.id for a in acc]
check("one account a rule, ids unique", set(IDS) == set(Y.ROWS) and len(IDS) == 13 and len(C.BY_ID) == len(C.ACCOUNTS))
check("on the BTC option market only", all([m for m, _ in a.books] == ["BTC_OPT"] for a in acc))
check("their own start", all(SG._start_of("BTC_OPT", a).timestamp() == S.BYO_START_T == at("2026-07-31 06:10") for a in acc))
check("their own engine only, not the desk's", "BYO" in Path(D.__file__).read_text(encoding="utf-8") and "btc_yt_opts.run" in (Path(D.__file__).parent / "dx_cycle.py").read_text(encoding="utf-8"))
check("A051-1 stays out: it is DXB-05", not any("A051" in i for i in IDS) and "DXB-05" in C.BY_ID)

# ── the market: bitcoin climbs on Friday, sleeps over the weekend and falls on Monday ──
START, END, DAY0 = S.BYO_START_T, at("2026-08-03 12:45"), at("2026-07-01 00:00")
WEEKLY, MONTH, SHORT = at("2026-08-07 12:00"), at("2026-08-28 12:00"), at("2026-08-03 12:00")
N = (END + 3600 - DAY0) // 60
MIN = DAY0 + 60 * np.arange(N)
rng = np.random.default_rng(int(os.environ.get("BYO_TEST_SEED", "1")))
move = rng.standard_t(4, N) * .0004 / math.sqrt(2)
for a, b, size, way in ((DAY0, at("2026-07-31 10:30"), 1, 0), (at("2026-07-31 10:30"), at("2026-07-31 22:00"), 1, .065), (at("2026-07-31 22:00"), at("2026-08-02 21:00"), .2, 0),
                        (at("2026-08-02 21:00"), at("2026-08-03 03:30"), 1, .0), (at("2026-08-03 03:30"), at("2026-08-03 09:00"), 1, -.06), (at("2026-08-03 09:00"), END + 3600, 1, 0)):
    i = (MIN >= a) & (MIN < b)
    move[i] = (move[i] - move[i].mean()) * size + math.log(1 + way) / i.sum()
close = np.round(60_000 * np.exp(np.cumsum(move)), 1)
open_ = np.r_[close[0], close[:-1]]
IDX = {int(t): (o, max(o, c), min(o, c), c, 0.0) for t, o, c in zip(MIN, open_, close)}
fut = np.round(close * (1.0003 + rng.normal(0, .00005, N)), 1)
fo = np.r_[fut[0], fut[:-1]]
FUT = np.column_stack([MIN, fo, np.maximum(fo, fut) + 1, np.minimum(fo, fut) - 1, fut, rng.gamma(2.0, 4000, N)])
FUT = FUT[(MIN >= at("2026-07-20 00:00")) & (rng.random(N) > .01)]                                 # now and then a minute without a trade


def spot(t):
    """The index known at minute t: the close of the minute before."""
    return float(np.float32(close[(t - 60 - DAY0) // 60]))


def price(typ, s, k, years, v=.45):
    sd = v * math.sqrt(max(years, 1e-9))
    d1 = math.log(s / k) / sd + sd / 2
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))      # noqa: E731
    return s * n(d1) - k * n(d1 - sd) if typ > 0 else k * n(sd - d1) - s * n(-d1)


DEAD = [(at("2026-08-01 12:31"), at("2026-08-01 12:32")), (at("2026-08-03 12:31"), END)]           # minutes in which nobody quotes: two, and a long one
GONE = {at("2026-08-02 12:30"), at("2026-08-02 12:31")}                                            # minutes that were not recorded
SKEW = at("2026-08-01 15:00")                                                                      # from then on the puts of Monday's expiry are dearer than its calls
LINES = {}
for t in range(START - 7200, END + 60, 60):
    if t in GONE or (t % 180 and t % 1800 >= 420):                                                 # every minute around the full and half hours, else every third
        continue
    s, q = spot(t), []
    days = [e for e in range(t // 86400 * 86400 + 43200, t + 5 * 86400, 86400) if e > t][:3]
    for e in sorted({*days, WEEKLY, MONTH}):
        for k in range(45_000, 82_000, 3_000) if e == MONTH else range(56_000, 69_000, 1_000):
            for typ in (1, -1):
                m = price(typ, s, k, (e - t) / 31_536_000, .45 if e != SHORT or t < SKEW else .36 if typ > 0 else .5)
                live = not any(a <= t <= b for a, b in DEAD)
                bid, ask = round(m * .99 - 1, 1), round(m * 1.01 + 1, 1)
                q.append([Y.symbol(typ, k, e), bid if live and bid > 0 else None, ask if live else None, 9e3, 9e3, round(m, 4), .45, None, None])
    LINES[t] = json.dumps({"t": t, "at": t + 4.1, "s": s, "q": q}, separators=(",", ":"))
TAPE, SHELF = ROOT / "optchain_delta" / "BTC", ROOT / "shelf"
TAPE.mkdir(parents=True)
SHELF.mkdir()
DAYS = {d: "".join(x + "\n" for t, x in LINES.items() if t // 86400 == d).encode() for d in sorted({t // 86400 for t in LINES})}
for d_, x_ in DAYS.items():
    (SHELF / f"{d_}.jsonl").write_bytes(x_)
    (SHELF / f"{d_}.jsonl.gz").write_bytes(gzip.compress(x_, 1))


def files(now):
    """The quotes as dx_chain.py leaves them: finished days zipped, today's file plain."""
    for d in DAYS:
        for end in (".jsonl", ".jsonl.gz"):
            f, want = TAPE / f"{Y.utc(d * 86400):%Y-%m-%d}{end}", d == now // 86400 if end == ".jsonl" else d < now // 86400
            if want != f.exists():
                os.replace(*((SHELF / f"{d}{end}", f) if want else (f, SHELF / f"{d}{end}")))
hours = np.arange(START // 3600 * 3600 - 130 * 86400, START - 3599, 3600)                          # the stored hours end at the start: later ones come from the minutes
h1 = np.array([close[(t + 3540 - DAY0) // 60] if t >= DAY0 else 58_000 + (t - hours[0]) / 7000 for t in hours])
np.savez(ROOT / "btc_index_1h.npz", m=np.column_stack([hours, h1, h1, h1, h1, h1]))
(ROOT / "funding").mkdir()
fh_ = [t for t in range(START // 3600 * 3600 - 86400, END, 3600) if t % 50400]                     # some hours are missing in Delta's answer
(ROOT / "funding" / "FUNDING_BTCUSD.json").write_text(json.dumps({"t": fh_, "o": [round(.01 + .004 * math.sin(t / 9e3), 6) for t in fh_]}))
RATES = {"2026-07-30": 90.0, "2026-07-31": 90.5, "2026-08-01": 91.0}                                # rupees for a dollar; no new rate at the weekend
clock = [0.0]


def fetch(_sym, a, b):
    return {t: IDX[t] for t in range(a, b + 60, 60) if t in IDX and t + 60 + V.FINAL_S <= clock[0]}


real_candles, OHLC = V.candles, np.array([IDX[int(t)][:4] for t in MIN])
(ROOT / "min1" / "DELTA_BTCUSD").mkdir(parents=True)


def candles(now, root=None, fetch=None):
    """btc_opt_versions.candles without its files (they are tried once, at the end)."""
    a, n = int(now) // 86400 * 86400 - V.KEEP_DAYS * 86400, (int(now - V.FINAL_S) // 60 * 60 - DAY0) // 60
    i = (a - DAY0) // 60
    return V.Candles(a, *(OHLC[i:n, k] for k in range(4)), np.zeros(n - i))


V.candles = candles


def stores(now, done=[0]):      # noqa: B006
    """What the desk's other jobs have written by now: the index's minutes, and the futures' up to ten minutes late."""
    clock[0] = now
    files(now)
    if (upto := (now - 20) // 540 * 540) == done[0]:
        return
    done[0], m, cut = upto, FUT[FUT[:, 0] < upto], at("2026-08-01 00:00")
    for name, x in (("2026-07", m[m[:, 0] < cut]), ("2026-08", m[m[:, 0] >= cut])):
        f = ROOT / "min1" / "DELTA_BTCUSD" / f"{name}.npz"
        f.unlink(missing_ok=True)
        if len(x):
            np.savez(f, **{c: x[:, i] for i, c in enumerate("tohlcv")})


def state():
    return json.loads((D.STATE / "btc_youtube_options.json").read_text())["s"]


def replay(folder, steps, broken=()):
    """Every trade after passes at the given times. Before the passes in `broken` the one before is broken off: its trades are written, its state is not."""
    D.STATE = X.STATE_DIR = ROOT / folder
    db, errors, keep = mongomock.MongoClient().db, {}, Y._keep
    db.premium_meta.insert_one({"_id": "fx", "rates": RATES})

    def no_keep(*_):
        raise OSError("the disk is full")
    for n, now in enumerate(steps):
        stores(now)
        if n in broken:
            Y._keep = no_keep
            try:
                Y.run(db, now)
            except OSError:
                pass
            Y._keep = keep
        for _ in range(3 if Y.LATE_S > 1e6 else 1):                                                # one pass reads at most 1,500 lines
            errors.update(Y.run(db, now)["errors"])
    return {d["_id"]: d for d in db.premium_trades.find({})}, errors, db


pick = random.Random(4)
STEPS, now_ = [], START - 400.0
while now_ < END:
    STEPS.append(now_)
    now_ += pick.choice([130, 420, 660, 900, 1080])
STEPS.append(END + 60)
LATE = Y.LATE_S, Y.LATE_PERP_S


def both(name):
    """The market once in one pass and once in many short ones."""
    Y.LATE_S = Y.LATE_PERP_S = 10 ** 9
    a = replay(name + "_one", [END + 60])
    Y.LATE_S, Y.LATE_PERP_S = LATE
    b = replay(name + "_many", STEPS, broken=range(3, len(STEPS), 37))
    check(f"{name}: no errors", not a[1] and not b[1], (a[1], b[1]))
    off = [(k, {x: (a[0].get(k, {}).get(x), b[0].get(k, {}).get(x)) for x in {*a[0].get(k, {}), *b[0].get(k, {})} if a[0].get(k, {}).get(x) != b[0].get(k, {}).get(x)})
           for k in sorted({*a[0], *b[0]}) if a[0].get(k) != b[0].get(k)]
    check(f"{name}: {len(STEPS)} short passes, some of them broken off, give the same {len(a[0])} trades as one pass", not off and len(a[0]) > 0, off[:3])
    return b


# ── by hand ──
@lru_cache(64)
def quotes(t):
    return {q[0]: q for q in json.loads(LINES[t])["q"]}


TIMES = sorted(LINES)
later = lambda t: next(x for x in TIMES if x > t)      # noqa: E731
mean30 = lambda e: float(np.mean([spot(e - 60 * i) for i in range(30)]))      # noqa: E731
fee = lambda px, s: 1.18 * min(.0001 * s, .035 * px)      # noqa: E731
last_fee = lambda v, s: 1.18 * min(.00015 * s, .05 * v)      # noqa: E731


def by_hand(d, cash):
    """(contracts, rupees) of an option trade from its legs, the recorded lines and the index; a text if a price is not the recorded one."""
    s0, usd = d["info"]["btc"], 0.0
    for g in d["legs"]:
        typ, k, e = Y.parse(g["sym"])
        q = quotes(g["entry_t"])[g["sym"]]
        if g["entry"] != (q[2] if g["side"] > 0 else q[1]):
            return f"{g['sym']} opened at {g['entry']}, recorded {q}"
        usd -= g["side"] * g["entry"] + fee(g["entry"], s0 if g["entry_t"] == d["entry_t"] else spot(g["entry_t"]))
        if g["why"] == "expiry":
            z = mean30(e)
            x = max(typ * (z - k), 0.0)
            cost = last_fee(x, z)
        else:
            q = quotes(g["exit_t"])[g["sym"]]
            x = q[1] if g["side"] > 0 else q[2]
            x = (0.0 if g["side"] > 0 else q[5]) if x is None else x
            cost = fee(x, spot(g["exit_t"]))
        if abs(g["exit"] - x) > 1e-6:
            return f"{g['sym']} closed at {g['exit']}, should be {x}"
        usd += g["side"] * x - cost
    n = int(cash / d["rate"] / s0 / .001 + 1e-9)
    return n, n * .001 * usd * d["rate"]


def walk(name, trades, db):
    """Every account from its first rupee."""
    st, bad = state(), []
    for i in IDS:
        cash, free = 1_000_000.0, 0
        mine = sorted((d for d in trades.values() if d["acct"] == i), key=lambda d: d["entry_t"])
        for d in mine:
            if d["entry_t"] < START or d["entry_t"] < free or d["qty"] != d["fixed_qty"] or d.get("skip"):
                bad.append((d["_id"], "before the start, or before the last one was over, or not its own size"))
            if d["open"]:
                continue
            free = d["exit_t"]
            if Y.ROWS[i]["kind"] != "cover":
                x = by_hand(d, cash)
                if isinstance(x, str) or x[0] != d["qty"] or abs(x[1] - d["pnl"]) > .02 or d["rate"] != RATES[max(r for r in RATES if r <= d["date"])]:
                    bad.append((d["_id"], x, d["qty"], d["pnl"]))
            cash = round(cash + d["pnl"], 2)
        a = db.premium_accounts.find_one({"_id": i})
        if abs(cash - st[i]["cash"]) > .005 or abs(a["capital"] + a["realised"] - cash) > .005 or a["closed"] + a["open"] != len(mine):
            bad.append((i, cash, st[i]["cash"], a["capital"] + a["realised"], a["closed"], a["open"], len(mine)))
    check(f"{name}: every trade worked out by hand gives the same rupees, and the ledger the same money as the engine", not bad, bad[:4])
    open_ = {g["sym"] for d in trades.values() if d["open"] for g in d["legs"] if g["exit_t"] is None}
    check(f"{name}: what is held stays recorded whatever its strike ({len(open_)} options)", open_ and open_ <= X.held_symbols(), open_ - X.held_symbols())


def of(trades, sid):
    return sorted((d for d in trades.values() if d["acct"] == "BYO-" + sid), key=lambda d: d["entry_t"])


def legs(d):
    return [(g["side"], *Y.parse(g["sym"])[:2], g["why"]) for g in d["legs"]]


def main():
    trades, _, db = both("the rules")
    walk("the rules", trades, db)
    began = {i[4:]: len(of(trades, i[4:])) for i in IDS}
    print("    trades:", began)
    check("the daily, weekly and monthly rules all traded at their time",
          all(began[x] for x in ("A001-1", "A005-1", "A013-1", "A024-1", "A024-2", "A052-4", "A058-1", "A291-1", "A422-1", "A422-2")) and not any(began[x] for x in ("A037-1", "A250-1", "A250-2")), began)
    st = state()

    d = of(trades, "A001-1")[0]
    near = lambda s: min(range(56_000, 69_000, 1_000), key=lambda k: (abs(k - s), k))      # noqa: E731
    T = at("2026-07-31 18:30")
    good = d["entry_t"] == T + 60 and [g[:3] for g in legs(d)] == [(1, 1, near(spot(T))), (1, -1, near(spot(T)))] and {Y.parse(g["sym"])[2] for g in d["legs"]} == {WEEKLY}
    for g in d["legs"]:
        seen = [t for t in TIMES if d["entry_t"] < t < (g["exit_t"] or END + 60)]
        half = [t for t in seen if quotes(t)[g["sym"]][5] <= .5 * g["entry"]]
        good &= half == ([seen[-1]] if g["exit_t"] else [])
    check("A001-1: both options of the week bought on Friday at midnight, each sold a minute after it has lost half", good and any(g["exit_t"] for g in d["legs"]), d)

    d, T = of(trades, "A005-1")[0], at("2026-08-02 21:00")
    s, e = spot(T), SHORT
    c, p = min(k for k in range(56_000, 69_000, 1_000) if k > s), max(k for k in range(56_000, 69_000, 1_000) if k < s)
    worth = [t for t in TIMES if T + 60 < t <= T + 21_600 and any(quotes(t)[g["sym"]][5] >= 1.5 * sum(x["entry"] for x in d["legs"]) for g in d["legs"])]
    check("A005-1: the first call and put out of the money after a quiet weekend, sold together", d["entry_t"] == T + 60 and [g[:3] for g in legs(d)] == [(1, 1, c), (1, -1, p)]
          and d["exit_t"] == (later(worth[0]) if worth else T + 21_600) and {g["exit_t"] for g in d["legs"]} == {d["exit_t"]}, (d, worth[:1]))

    four = [d["entry_t"] for d in of(trades, "A422-2")]
    check("A422-2: sold a minute after 18:00 India, on Saturday after two minutes without a quote, on Sunday after two that were not recorded, on Monday not at all",
          four == [at("2026-07-31 12:31"), at("2026-08-01 12:33"), at("2026-08-02 12:33")] and st["BYO-A422-2"]["notes"] == {"entry dropped: no quote": 1}
          and all([g[0] for g in legs(d)] == [-1, -1] and d["reason"] == "expiry" for d in of(trades, "A422-2")), (four, st["BYO-A422-2"]["notes"]))

    d, T = of(trades, "A422-1")[0], at("2026-07-31 12:30")
    F = {int(r[0]): r for r in FUT}
    o = lambda t: float(F[t][1]) if t in F else float(F[max(x for x in F if x < t)][4])      # noqa: E731
    p0, p1, ix, b = o(T), float(F[max(x for x in F if x < T + 86400)][4]), spot(T), 0.0
    b = int(1_000_000 / 90.5 / p0 / .001 + 1e-9) * .001
    nb, sym, z = round(b * p0 / ix / .001) * .001, Y.symbol(1, near(ix), at("2026-08-01 12:00")), mean30(at("2026-08-01 12:00"))
    got = quotes(T + 60)[sym][1]
    pay = max(z - near(ix), 0.0)
    fund = sum(.01 + .004 * math.sin(max(x for x in fh_ if x <= t) / 9e3) for t in (at("2026-07-31 16:00"), at("2026-08-01 00:00"), at("2026-08-01 08:00"))) / 100
    usd = b * (p1 - p0) + nb * (got - pay - fee(got, ix) - last_fee(pay, z)) - b * p0 * (.00059 + .0001 + fund)
    check("A422-1: the first day of the covered call by hand: futures, the call, fees, slip and funding", d["entry_t"] == T and d["exit_t"] == T + 86400 and abs(d["pnl"] - usd * 90.5) < .05, (d, usd * 90.5))

    d = of(trades, "A013-1")
    check("A013-1: a tenth of the money; all futures sold once they stand 5% higher, and the call bought back", len(d) >= 3 and round(d[0]["info"]["held_btc"] * 1000) == int(1_000_000 / 90.5 / 10 / o(at("2026-07-31 10:00")) / .001)
          and "all futures sold" in d[1]["setup"] and "bought back" in d[1]["setup"] and d[2]["setup"].startswith("futures bought"), [(x["setup"], x["info"]) for x in d])

    for sid in ("A024-1", "A024-2", "A058-1"):
        d, T = of(trades, sid)[0], at("2026-08-01 12:00")
        q = [quotes(T)[g["sym"]][5] for g in d["legs"]]
        check(f"{sid}: sold on the 1st at 17:30 India on the month's last Friday, call and put for about the same premium", d["entry_t"] == T + 60 and {Y.parse(g["sym"])[2] for g in d["legs"]} == {MONTH}
              and [g[:2] for g in legs(d)][:2] == [(-1, 1), (-1, -1)] and .4 < q[0] / q[1] < 2.5 and len(d["legs"]) >= (4 if sid == "A024-2" else 2), (legs(d), q))

    # ── a month in two days: the same monthly rules with their expiry on Monday ──
    ends, rows = Y.month_ends, {i: dict(r) for i, r in Y.ROWS.items()}
    Y.month_ends = lambda t: [SHORT]
    for i, new in {"A024-1": {"cap": .05, "tgt": None, "stop": None}, "A058-1": {"cap": .05, "tgt": None, "stop": None}, "A024-2": {"cap": .05}, "A037-1": {"before": 2, "dc": .04, "dp": .04}, "A250-1": {"before": 2}, "A250-2": {"before": 2}}.items():
        Y.ROWS["BYO-" + i]["p"] = {**Y.ROWS["BYO-" + i]["p"], **new}
    short, _, db2 = both("a short month")
    Y.month_ends = ends
    walk("a short month", short, db2)
    six = {x: of(short, x) for x in ("A024-1", "A024-2", "A037-1", "A058-1", "A250-1", "A250-2")}
    check("a short month: all six traded once and are over", all(len(x) == 1 and not x[0]["open"] and x[0]["entry_t"] == at("2026-08-01 12:01") for x in six.values()), {k: len(x) for k, x in six.items()})
    check("a short month: what is held to the end is paid out on the index's last half hour", all(six[x][0]["reason"] == "expiry" and six[x][0]["exit_t"] == SHORT for x in ("A037-1", "A250-1")))
    k = near(spot(at("2026-08-01 12:00")) * 1.04)
    check("a short month: A250-1 sells both at one strike 4% ahead, upwards while bitcoin is over its 20-day average", [g[:3] for g in legs(six["A250-1"][0])] == [(-1, 1, k), (-1, -1, k)], (legs(six["A250-1"][0]), k))
    moved = [x for x in six.values() if x[0]["info"]["moves"]]
    good = bool(moved)
    for (d,) in moved:
        for g in d["legs"]:
            if g["why"] == "moved nearer":                                                         # the cheap side was worth a third of the other at a full hour
                t = max(x for x in TIMES if x < g["exit_t"])
                live = [x for x in d["legs"] if x["side"] < 0 and x["entry_t"] <= t and (x["exit_t"] or END) > t]
                mine, other = quotes(t)[g["sym"]][5], next(quotes(t)[x["sym"]][5] for x in live if x["sym"] != g["sym"])
                new = next(x for x in d["legs"] if x["entry_t"] == g["exit_t"] and x["sym"][0] == g["sym"][0])
                good &= t % 3600 < 180 and other >= 3 * mine and abs(quotes(t)[new["sym"]][5] - other) <= abs(mine - other)
    check(f"a short month: the cheap side is moved nearer at three to one ({sum(d['info']['moves'] for (d,) in moved)} moves)", good, [(d["acct"], d["legs"]) for (d,) in moved][:1])
    print("    how they ended:", {k: x[0]["reason"] for k, x in six.items() if x})
    for i, r in rows.items():
        Y.ROWS[i] = r

    # ── faults ──
    logging.disable(logging.CRITICAL)
    stores(END + 60)
    lost = D.STATE / "btc_youtube_options.json"
    was = {d["_id"]: d for d in db2.premium_trades.find({})}
    lost.rename(lost.with_suffix(".away"))
    try:
        Y.run(db2, END + 60)
        check("a lost state is refused", False)
    except RuntimeError as exc:
        check("a lost state is refused, the trades stay", "nothing is changed" in str(exc) and was == {d["_id"]: d for d in db2.premium_trades.find({})}, exc)
    late, _, _ = replay("late", [END + 60])
    check("minutes seen too late open nothing", all(d["entry_t"] >= END - (Y.LATE_PERP_S if Y.needs_perp(d["acct"]) else Y.LATE_S) for d in late.values()), [d["_id"] for d in late.values()][:5])

    to = lambda t: [x for x in STEPS if x < at(t)]      # noqa: E731
    daily = Y.Book._daily
    Y.Book._daily = lambda *_: 1 / 0
    _, err, db3 = replay("one_fails", to("2026-07-31 15:30"))
    Y.Book._daily = daily
    a = state()
    check("one account that fails is named and waits, the others go on", set(err) == {"BYO-A422-2|BTC_OPT"} and "division" in err["BYO-A422-2|BTC_OPT"] and db3.premium_trades.find_one({"acct": "BYO-A422-1"}) is not None
          and a["BYO-A422-2"]["seen"] < at("2026-07-31 12:31") and a["BYO-A001-1"]["seen"] >= at("2026-07-31 15:00"), err)
    for now in [x for x in STEPS if at("2026-07-31 15:30") <= x < at("2026-07-31 16:30")]:
        stores(now)
        err = Y.run(db3, now)["errors"]
    a = state()
    check("once it works again it catches up by itself, and does not buy or sell hours later", not err and a["BYO-A422-2"]["seen"] == a["BYO-A001-1"]["seen"] and not a["BYO-A422-2"]["pos"]
          and a["BYO-A422-2"]["notes"] == {"entry dropped: decided on a late minute": 1}, (err, a["BYO-A422-2"]))
    Y.Perp, perp = None, Y.Perp
    _, err, db3 = replay("no_futures", to("2026-07-31 15:30"))
    Y.Perp = perp
    a = state()
    check("without the futures' minutes only the three rules that need them wait", {x[:-8] for x in err} == {i for i in IDS if Y.needs_perp(i)} and db3.premium_trades.find_one({"acct": "BYO-A422-2"}) is not None
          and a["BYO-A001-1"]["seen"] >= at("2026-07-31 15:00") and a["BYO-A013-1"]["seen"] < START, err)
    D.STATE = ROOT / "torn"
    db3, keep, now = mongomock.MongoClient().db, Y._keep, at("2026-07-31 12:33") + 20
    stores(now)
    Y.run(db3, START)
    Y._keep = lambda *_: 1 / 0
    try:
        Y.run(db3, now)
    except ZeroDivisionError:
        pass
    Y._keep, n = keep, db3.premium_trades.count_documents({})
    stores(now + 3600)
    Y.run(db3, now + 3600)
    check("a pass broken off after an entry and repeated an hour later leaves no trade behind that the account does not know",
          n >= 1 and all(d["_id"] == f"{d['acct']}|BTC_OPT|{state()[d['acct']]['pos']['at'] if state()[d['acct']]['pos'] else state()[d['acct']]['cov']['day']['T']}" for d in db3.premium_trades.find({"open": True})),
          (n, [d["_id"] for d in db3.premium_trades.find({})]))
    V.candles, V.STORE, few = real_candles, ROOT / "min", [x for x in STEPS if x < START + 5400]
    clock[0] = few[0]
    for now in few:
        clock[0] = now
        V.candles(now, fetch=fetch)                                                                # btc_opt_versions.run does this just before
    f = TAPE / f"{Y.utc(START):%Y-%m-%d}.jsonl"
    whole = f.read_bytes()
    f.write_bytes(b"".join(x + b"\n" for x in whole.splitlines() if int(x[5:15]) < few[-1]) + whole[:3000])      # a line that is still being written
    a = replay("files", few[-1:])[0]
    k, j = V.candles(few[-1], fetch=lambda *_: {}), candles(few[-1])
    check("the index's minutes come from btc_opt_versions' store, nothing is asked for", k.t0 == j.t0 and k.upto == j.upto and np.array_equal(k.c, j.c) and state()["BYO-A422-2"]["seen"] > few[-1] - 200, (k.t0, j.t0, k.upto, j.upto, len(a)))
    V.candles = candles
    D.STATE, S.BYO_START_T = ROOT / "before", END + 7200
    db4 = mongomock.MongoClient().db
    info = Y.run(db4, END + 60)
    check("before the start: flat, the accounts already show", info["waiting"] == 13 and not info["errors"] and db4.premium_trades.count_documents({}) == 0 and db4.premium_accounts.count_documents({}) == 13, info)


try:
    main()
finally:
    shutil.rmtree(ROOT, ignore_errors=True)
print("FAILED: " + ", ".join(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
