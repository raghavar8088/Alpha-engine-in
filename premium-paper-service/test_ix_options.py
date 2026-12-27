"""The index strategies priced on the real option (ix_options), on made-up option chains in the recorder's own format:
    python test_ix_options.py          (needs mongomock; PREMIUM_REPO_ROOT=<repo> when the desk's folder is not inside it)
Paper only: a throwaway in-memory database, nothing here touches the real ledger."""
import json
import math
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="premium_ixo_"))
os.environ.update(PREMIUM_DATA_DIR=str(TMP / "data"), ZE_OPTCHAIN_DIR=str(TMP / "optchain"), IXO_BN_CHAIN_DIR=str(TMP / "optchain_bn"))
os.environ.pop("IX_OPTIONS_ENABLED", None)
HERE = Path(__file__).resolve().parent
ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or HERE.parent)
sys.path[:0] = [str(HERE), str(ROOT / "shared"), str(ROOT / "backend" / "research" / "youtube_shortlist_2026_11")]
import numpy as np  # noqa: E402
import mongomock  # noqa: E402

import research  # noqa: E402,F401  (puts the studies' folders on the path)
import catalog as C  # noqa: E402
import ix_options as X  # noqa: E402
import ledger as L  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
fails = 0


def check(what, ok):
    global fails
    fails += not ok
    print(("ok    " if ok else "FAIL  ") + what)


# ── two made-up sessions of each index ──────────────────────────────────────
D1, D2, D3 = "2026-12-21", "2026-12-22", "2026-12-23"             # 22 Dec 2026 is a NIFTY expiry day
EXPS = {"NIFTY": ["2026-12-22", "2026-12-29", "2027-01-05"], "BANKNIFTY": ["2026-12-29", "2027-01-25"]}
BASE = {"NIFTY": 25000.0, "BANKNIFTY": 62000.0}


def t_of(day, m, s=0):
    return int(datetime.fromisoformat(f"{day}T09:15:00+05:30").timestamp()) + 60 * m + s


def spot(u, day, m):                                                # a slow wave, never twice the same
    return BASE[u] * (1 + 0.004 * math.sin((m + 40 * (day > D1) + 77 * (day > D2)) / 60)) + 0.35


def mid(u, day, m, e, K, cp):
    S, left = spot(u, day, m), max((datetime.fromisoformat(e) - datetime.fromisoformat(day)).days + 1 - m / 375, 0.02)
    v = S * 0.0065 * math.sqrt(left)
    d = (S - K) * (1 if cp == "C" else -1)
    return max(d, 0) + v * math.exp(-abs(S - K) / (1.6 * v + 1)) * 0.4 + 0.5


def write(u, day, upto=375, skip=(), folder=None):
    folder = folder or X.CHAINS[u]
    folder.mkdir(parents=True, exist_ok=True)
    step, side = X.STEP[u], 10
    exps = [e for e in EXPS[u] if e >= day]
    exps = exps[:2] if u == "NIFTY" or exps[0] == day else exps[:1]
    with open(folder / f"{day}.jsonl", "w") as f:
        for m in range(upto + 1):
            if m in skip:
                continue
            S = spot(u, day, m)
            atm, rows = round(S / step) * step, []
            for i, e in enumerate(exps):
                for K in range(atm - side * step, atm + side * step + 1, step):
                    for cp in "CP":
                        p = mid(u, day, m, e, K, cp)
                        rows.append([i, float(K), cp, round(p, 2), round(p - 0.4, 2), 65, round(p + 0.4, 2), 65, 1000, 10 * m])
            f.write(json.dumps({"t": t_of(day, m, 4), "spot": S, "vix": 14.0, "exp": exps, "rows": rows}) + "\n")


for u in ("NIFTY", "BANKNIFTY"):
    for d in (D1, D2, D3):
        write(u, d)


def bars(u):
    t = [t_of(d, m) for d in (D1, D2, D3) for m in range(375)]
    return types.SimpleNamespace(t=np.array(t), o=np.array([round(spot(u, d, m), 2) for d in (D1, D2, D3) for m in range(375)]))


BARS = {u: bars(u) for u in ("NIFTY", "BANKNIFTY")}


def index(acct, mkt, side, day, m, out=None, day_out=None, reason="exit_signal", entry=None, exit_=None, stop=60.0, sealed=True):
    u = X.UNDER[mkt]
    e = entry if entry is not None else round(spot(u, day, m), 2) + side * X.SLIP[u]
    done = out is not None
    day_out = day_out or day
    x = exit_ if exit_ is not None else (round(spot(u, day_out, min(out, 374)), 2) - side * X.SLIP[u] if done else e)
    pts = side * (x - e) - 12
    return {"_id": f"{acct}|{mkt}|{mkt}|{t_of(day, m)}|{side}", "acct": acct, "book": f"{acct}|{mkt}", "mkt": mkt, "sym": mkt, "variant": "V0",
            "setup": "TEST", "side": side, "date": day, "entry_t": t_of(day, m), "exit_t": t_of(day_out, out) if done else None, "exit_date": day_out,
            "entry": e, "stop": e - side * stop, "target": e + side * 2 * stop, "exit": x, "last": x, "reason": reason if done else "open",
            "unit": stop, "r_net": pts / stop, "r_gross": (pts + 12) / stop, "cost_r": 12 / stop, "open": not done, "rank": None, "sealed": sealed and done}


def desk(docs, now=f"{D3}T18:00:00+05:30"):
    db = mongomock.MongoClient().db
    if docs:
        db.premium_trades.insert_many([dict(d) for d in docs])
    return db, step(db, now)


def step(db, now=f"{D3}T18:00:00+05:30"):
    ids = sorted({d["acct"] for d in db.premium_trades.find({})})
    L.update_accounts(db, ids)
    i = X.run(db, BARS, datetime.fromisoformat(now))
    L.update_accounts(db, sorted(i["touched"]))
    return i


def opt(db, d):
    return sorted(db.premium_trades.find({"of": d["_id"]}), key=lambda x: x["entry_t"])


def q(u, day, m, e, K, cp):
    p = mid(u, day, m, e, K, cp)
    return round(p - 0.4, 2), round(p + 0.4, 2)


atm = lambda u, day, m: int(math.floor(spot(u, day, m) / X.STEP[u] + 0.5) * X.STEP[u])  # noqa: E731

# ── one plain trade, by hand ─────────────────────────────────────────────
A = [a.id for a in C.ACCOUNTS if any(m == "NIFTY" for m, _ in a.books)]
B = [a.id for a in C.ACCOUNTS if any(m == "BANKNIFTY" for m, _ in a.books)]
a0, b0 = next(i for i in A if not i.startswith("LS-") and (i, "NIFTY") not in X.OWN), next(i for i in B if not i.startswith("LS-") and (i, "BANKNIFTY") not in X.OWN)
check("the markets with a recorded chain are switched over", X.markets() == ["NIFTY", "NIFTY_D", "BANKNIFTY"])
d = index(a0, "NIFTY", 1, D1, 30, 90)
db, info = desk([d])
o = opt(db, d)
K = atm("NIFTY", D1, 30)
buy, sell = q("NIFTY", D1, 30, "2026-12-22", K, "C")[1] + 0.05, q("NIFTY", D1, 90, "2026-12-22", K, "C")[0] - 0.05
x = o[0]
check("a buy signal buys the call nearest the index, of the nearest expiry", len(o) == 1 and x["sym"] == f"NIFTY 22DEC26 {K} CE" and x["side"] == 1)
check("bought at the ask and sold at the bid of the right minutes, Rs 0.05 worse each", abs(x["entry"] - buy) < 0.011 and abs(x["exit"] - sell) < 0.011)
units = x["paper_qty"]
turn = (x["entry"] + x["exit"]) * 65
cost = 40 + x["exit"] * 65 * 0.0015 + turn * (0.0003503 + 0.000001) + x["entry"] * 65 * 0.00003 + 0.18 * (40 + turn * (0.0003503 + 0.000001))
check("its P&L is the points after Angel One's charges, times its size", abs(x["pnl"] - units * (x["exit"] - x["entry"] - cost / 65)) < 0.02)
check("whole lots of 65, one at least", units >= 65 and units % 65 == 0)
check("written with qty 0: no real-money desk can copy it", x["qty"] == 0 and x["skip"] is None)
e2, _ = desk([])
e2.premium_trades.insert_one(dict(d))
os.environ["IX_OPTIONS_ENABLED"] = "0"
L.update_accounts(e2, [a0])
os.environ["IX_OPTIONS_ENABLED"] = "1"
was, isnow = e2.premium_trades.find_one({"_id": d["_id"]}), db.premium_trades.find_one({"_id": d["_id"]})
check("the index record is exactly what it was, size and money too", was == isnow and isnow["qty"] > 0)
acc = db.premium_accounts.find_one({"_id": a0})
check("the account counts the option trade only", abs(acc["equity"] - acc["capital"] - x["pnl"]) < 0.02 and acc["closed"] == 1)
check("a second cycle changes nothing", step(db)["written"] == 0 and opt(db, d) == o)

# ── the other rules ───────────────────────────────────────────────────
s = index(a0, "NIFTY", -1, D1, 30, 90)
o = opt(desk([s])[0], s)
check("a sell signal buys the put", o[0]["sym"] == f"NIFTY 22DEC26 {K} PE" and o[0]["side"] == 1)
ed = index(a0, "NIFTY", 1, D2, 30, 90)
o = opt(desk([ed])[0], ed)
check("on expiry day the next expiry is bought", o[0]["sym"].startswith("NIFTY 29DEC26"))
st = index(a0, "NIFTY", 1, D1, 30, 90, reason="stop", exit_=round(spot("NIFTY", D1, 90), 2) - 17.3)
o = opt(desk([st])[0], st)
check("a level reached inside a minute is priced on the next minute's quote", o[0]["exit_t"] == t_of(D1, 91))
hd = index(a0, "NIFTY", 1, D1, 300, 60, D3)
o = opt(desk([hd])[0], hd)
check("held past its expiry: sold at 15:10 that day, and the next expiry bought then",
      [(r["reason"], r["exit_t"]) for r in o] == [("expiry", t_of(D2, 355)), ("exit_signal", t_of(D3, 60))] and o[1]["sym"].startswith("NIFTY 29DEC26")
      and o[1]["entry_t"] == t_of(D2, 355) and o[0]["_id"] != o[1]["_id"])
for (sid, u), (kind, v) in X.OWN.items():
    d = index(sid, u, 1, D1, 40, 70)
    r = opt(desk([d])[0], d)
    k = atm(u, D1, 40)
    want = {"itm": f" {k - v} CE", "otm": f" {k + v} CE", "spread": f" {k} CE / {k + v} CE sold", "prem": " CE"}[kind]
    check(f"{sid} on {u} keeps its own strike rule ({kind} {v}): {r[0]['sym'] if r else None}", len(r) == 1 and r[0]["sym"].endswith(want))
    if kind == "prem":
        own = float(r[0]["sym"].split()[-2])
        ask = {kk: q(u, D1, 40, "2026-12-22", kk, "C")[1] for kk in range(k - 500, k + 1, 50)}
        check("   the option whose price is nearest it", own == min(ask, key=lambda kk: abs(ask[kk] - v)))
b = index(b0, "BANKNIFTY", 1, D1, 30, 90)
o = opt(desk([b])[0], b)
check("Bank Nifty: its own nearest expiry, strikes of 100, lots of 30",
      o[0]["sym"] == f"BANKNIFTY 29DEC26 {atm('BANKNIFTY', D1, 30)} CE" and o[0]["paper_qty"] % 30 == 0 and o[0]["paper_qty"] >= 30)
both = [index(a, m, 1, D1, 30, 90) for a in B if a in A for m in ("NIFTY", "BANKNIFTY")][:2]
db, _ = desk(both)
acc = db.premium_accounts.find_one({"_id": both[0]["acct"]})
check("an account on both indices: both option trades in one account",
      acc["closed"] == 2 and abs(acc["equity"] - acc["capital"] - sum(r["pnl"] for y in both for r in opt(db, y))) < 0.03)
day = index("SS-01", "NIFTY_D", -1, D1, 0, 0, D3, "stop", exit_=round(spot("NIFTY", D3, 120), 2) + 1.0)
o = opt(desk([day])[0], day)
check("a daily strategy: in at the open, out when the index reached its stop", o[0]["entry_t"] == t_of(D1, 0) and o[-1]["exit_date"] == D3 and o[-1]["reason"] == "stop")

# ── the live day ────────────────────────────────────────────────────
live = index(a0, "NIFTY", 1, D3, 30)
write("NIFTY", D3, 29)
db, i = desk([live], f"{D3}T09:45:30+05:30")
check("its minute's quote is not recorded yet: nothing is written, nothing is lost", not opt(db, live) and not i["why"])
write("NIFTY", D3, 33)
step(db, f"{D3}T09:49:00+05:30")
o = opt(db, live)
check("then it is open, marked at the last bid", len(o) == 1 and o[0]["open"] and o[0]["exit_t"] is None
      and abs(o[0]["last"] - q("NIFTY", D3, 33, "2026-12-29", atm("NIFTY", D3, 30), "C")[0]) < 0.011)
acc = db.premium_accounts.find_one({"_id": a0})
check("and it is the account's open position", acc["open"] == 1 and acc["positions"][0]["sym"] == o[0]["sym"] and acc["positions"][0]["qty"] == o[0]["paper_qty"])
db.premium_trades.delete_one({"_id": live["_id"]})
step(db, f"{D3}T09:50:00+05:30")
check("an index trade the replay withdrew takes its option record with it", db.premium_trades.count_documents({}) == 0)
write("NIFTY", D3, skip=range(100, 140))
gap = index(a0, "NIFTY", 1, D3, 110, 200)
db, i = desk([gap])
o = opt(db, gap)
check("no quotes in those minutes: a trade not taken, with the reason, and not tried again", len(o) == 1 and o[0]["skip"] == "no option quotes in those minutes"
      and not o[0]["paper_qty"] and step(db)["written"] == 0)
late = index(a0, "NIFTY", 1, D3, 60, 110)
o = opt(desk([late])[0], late)
check("no quotes when the index trade ends: sold on the first quote after", o[0]["exit_t"] == t_of(D3, 140))
write("NIFTY", D3)
broken = {**index(a0, "NIFTY", 1, D1, 50, 60), "entry": None}
fine = index(a0, "NIFTY", 1, D1, 70, 80)
db = mongomock.MongoClient().db
db.premium_trades.insert_many([broken, fine])
i = X.run(db, BARS, datetime.fromisoformat(f"{D3}T18:00:00+05:30"))
check("one broken record stops no other", len(opt(db, fine)) == 1 and not opt(db, broken) and len(i["why"]) == 1)

# ── the switch, and a market without a chain ──────────────────────────────
db, _ = desk([index(a0, "NIFTY", 1, D1, 30, 90)])
os.environ["IX_OPTIONS_ENABLED"] = "0"
L.update_accounts(db, [a0])
drop = lambda a: {k: v for k, v in a.items() if k not in ("updated_at",)}  # noqa: E731
check("IX_OPTIONS_ENABLED=0: the account is what it was before", X.markets() == [] and drop(db.premium_accounts.find_one({"_id": a0})) == drop(e2.premium_accounts.find_one({"_id": a0})))
os.environ["IX_OPTIONS_ENABLED"] = "1"
keep = X.CHAINS["BANKNIFTY"]
X.CHAINS["BANKNIFTY"] = TMP / "none"
db, _ = desk(both)
acc = db.premium_accounts.find_one({"_id": both[0]["acct"]})
y = db.premium_trades.find_one({"_id": both[1]["_id"]})
check("Bank Nifty's chain not recorded: its index trade is still counted beside NIFTY's option trade", X.markets() == ["NIFTY", "NIFTY_D"] and not opt(db, both[1])
      and abs(acc["equity"] - acc["capital"] - y["pnl"] - opt(db, both[0])[0]["pnl"]) < 0.03)
X.CHAINS["BANKNIFTY"] = keep

# ── the page's rows ───────────────────────────────────────────────────
sys.modules.setdefault("runner", types.SimpleNamespace(LAST_SIGNALS={}))
import segments as SG  # noqa: E402

db, _ = desk(both)
SG._refresh(db, "index", {})
st = db.premium_meta.find_one({"_id": "status"})
rows = {r["mkt"]: r for r in st["books"][both[0]["acct"]]}
check("the row keeps its market and counts the option trade", st["as_option"] == ["BANKNIFTY", "NIFTY", "NIFTY_D"] and all(
    rows[y["mkt"]]["trades"] == 1 and abs(rows[y["mkt"]]["pnl"] - opt(db, y)[0]["pnl"]) < 0.02 and "options" in rows[y["mkt"]]["market"] for y in both))
rec = st["segments"]["in_options"]["recent"]
check("the latest trades are the option ones, once each", len(rec) == 2 and all(r["sym"].endswith("E") and not X.is_ixo(r["mkt"]) for r in rec))
print("ALL PASSED" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
