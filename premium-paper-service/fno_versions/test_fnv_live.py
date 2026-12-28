"""The paper job on made-up sessions: what it must get right, checked against sums done by hand. usage: python test_fnv_live.py (nothing outside a temporary folder is touched)"""
import json, os, sys, tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="fnv_"))
os.environ.update(FNV_START="2026-12-28", FNV_OUT=str(TMP / "out"), ZE_OPTCHAIN_DIR=str(TMP / "nf"), IXO_BN_CHAIN_DIR=str(TMP / "bn"), INDEX_1M_DIR=str(TMP / "ix"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import fnv_core as K
import fnv_live as F

bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what, more if not ok else "")


D1, D2, EXP = "2026-12-28", "2026-12-30", "2026-12-29"          # 29 Dec left out: a session's file may be missing
EX2 = "2027-01-05"


def chain(folder, day, mid, exps, step, minutes=range(376), spot=lambda k: 25000. + k):
    """a session in which every option's price is mid(strike, 'C'/'P', minute), bid and ask 1 rupee around it"""
    (TMP / folder).mkdir(exist_ok=True)
    with open(TMP / folder / f"{day}.jsonl", "w") as fh:
        for k in minutes:
            s = spot(k)
            atm = round(s / step) * step
            rows = [[e, float(atm + i * step), c, mid(atm + i * step, c, k), mid(atm + i * step, c, k) - 1, 100, mid(atm + i * step, c, k) + 1, 100, 1, 1] for e in range(len(exps)) for i in range(-10, 11) for c in "CP"]
            fh.write(json.dumps(dict(t=F.open_t(day) + 60 * k + 6, spot=s, vix=12., exp=exps, rows=rows)) + "\n")
        fh.write('{"t": 1, "spot"')                               # the line being written now


# the call rises by one rupee a minute from 100 until 10:15, then falls by one a minute; the put the other way round
wave = lambda k: k if k <= 60 else 120 - k
nf = lambda strike, c, k: max(100. + (wave(k) if c == "C" else -wave(k)) - (strike - 25000) * (.5 if c == "C" else -.5) * .1, 5.)
chain("nf", D1, nf, [EXP, EX2], 50)
chain("nf", D2, lambda s, c, k: 80. if c == "C" else 60., [EX2], 50)

E = K.EXITS
find = lambda **w: next(i for i, e in enumerate(E) if all(abs(float(e[j]) - v) < 1e-6 for j, v in dict(zip(range(7), (w.get("s", 9.), w.get("g", 9.), w.get("ta", 9.), w.get("tb", 0.), w.get("be", 9.), w.get("m", 999), w.get("k", 1)))).items()))
none = 0
late = next(i for i, f in enumerate(K.FILTERS) if tuple(f) == (105, 999, 0, 0, 0, 99))
one = next(i for i, f in enumerate(K.FILTERS) if tuple(f) == (0, 999, 0, 0, 0, 1))
picks = [[none, 2, find(g=.20)], [none, 2, find(g=.40, k=0)], [none, 2, find(s=.15, k=0)], [none, 2, find(m=30)], [none, 3, find(m=30)], [late, 2, find()], [one, 2, find(m=30)], [none, 2, find()], [none, 2, find(k=0)], [none, 0, find(s=.25, g=.40, m=60)]]
conf = dict(rows=[["AA-1", "NIFTY_OPT", 1_000_000], ["BB-1", "NIFTY", 1_000_000], ["CC-1", "NIFTY_OPT", 50_000], ["DD-1", "NIFTY_OPTS", 1_000_000]], picks=[picks] * 4)
t = lambda day, k, s=6: F.open_t(day) + 60 * k + s
ask, bid = (lambda s, c, k: nf(s, c, k) + 1.05), (lambda s, c, k: nf(s, c, k) - 1.05)
W = dict(rank=None, no_quote=None, fixed_qty=None)
docs = {d["_id"]: d for d in [
    dict(_id="a1", acct="AA-1", mkt="NIFTY_OPT", sym="NIFTY 29DEC26 25000 CE", side=1, entry_t=t(D1, 10), exit_t=t(D1, 100), entry=ask(25000, "C", 10), exit=bid(25000, "C", 100), open=False, unit=20., reason="time", **W),
    dict(_id="a2", acct="AA-1", mkt="NIFTY_OPT", sym="NIFTY 29DEC26 25100 PE", side=1, entry_t=t(D1, 120), exit_t=t(D1, 200), entry=ask(25100, "P", 120), exit=bid(25100, "P", 200), open=False, unit=20., reason="target", **W),
    # an index strategy's spread, held on: a call bought and one 200 further out sold, recorded at the net price
    dict(_id="b1", acct="BB-1", mkt="NIFTY_IXO", sym="NIFTY 05JAN27 25000 CE / 25200 CE sold", side=1, entry_t=t(D1, 30), exit_t=t(D2, 50), entry=ask(25000, "C", 30) - bid(25200, "C", 30), exit=78.95 - 81.05, open=False, unit=10., reason="stop", **W),
    # its own lots
    dict(_id="c1", acct="CC-1", mkt="NIFTY_OPT", sym="NIFTY 29DEC26 25000 CE", side=1, entry_t=t(D1, 20), exit_t=t(D1, 22), entry=ask(25000, "C", 20), exit=bid(25000, "C", 22), open=False, unit=9., reason="stop", rank=None, no_quote=None, fixed_qty=130.),
    # an option sold
    dict(_id="d1", acct="DD-1", mkt="NIFTY_OPTS", sym="NIFTY 29DEC26 25100 PE", side=-1, entry_t=t(D1, 5), exit_t=t(D1, 300), entry=bid(25100, "P", 5), exit=ask(25100, "P", 300), open=False, unit=50., reason="time", **W)]}


def run(until, final=False):
    F.OUT.mkdir(parents=True, exist_ok=True)
    book = F.Book(until)
    S, made, b = F.one_run(F.as_of(docs, until), book, conf, until, final)
    if made is not None:
        F.publish(S, made, book, b, until, 0., final)
    return S, made, b


def of(N, a):
    return [i for i in range(len(N["a"])) if N["a"][i] == a]


S, N, b = run(t(D1, 375) + 3600)
O, V = N["o"], N["v"]
i = of(O, 0)
q = 7 * 65                                                       # 1% of 10 lakh at 20 rupees a unit: 7 lots
net = lambda e, x, q, sd=1: int(round(sd * (x - e) * q - (K.fees(e, x, q) if sd > 0 else K.fees(x, e, q))))
e, x = round(ask(25000, "C", 10), 2), round(bid(25000, "C", 100), 2)
check("the original's own trades, at the desk's size, on a fresh account", len(i) == 2 and O["qty"][i[0]] == q and O["pnl"][i[0]] == net(e, x, q) and O["xt"][i[0]] == t(D1, 100), (O["qty"][i], O["pnl"][i]))
v = {n: of(V, n) for n in range(40)}
g = lambda n, j=0: v[n][j]
hit = next(k for k in range(11, 101) if bid(25000, "C", k) >= 1.2 * e)
check("a target of 20%: out at the first minute that shows it, at that minute's price", V["xt"][g(0)] == t(D1, hit, 0) and V["ex"][g(0)] == round(bid(25000, "C", hit), 2) and V["why"][g(0)] == "target", (V["xt"][g(0)], hit))
hit = next(k for k in range(11, 366) if bid(25000, "C", k) >= 1.4 * e)
check("without the original's own exit the target comes later", V["xt"][g(1)] == t(D1, hit, 0) and V["why"][g(1)] == "target")
hit = next(k for k in range(11, 366) if bid(25000, "C", k) <= .85 * e)
check("a stop of 15%", V["xt"][g(2)] == t(D1, hit, 0) and V["why"][g(2)] == "stop")
check("out after 30 minutes", V["xt"][g(3)] == t(D1, 40, 0) and V["why"][g(3)] == "time limit")
check("one strike further out: its own contract at its own price", V["strike"][g(4)] == 25050 and V["en"][g(4)] == round(ask(25050, "C", 10), 2) and V["strike"][g(4, 1)] == 25050 and V["cp"][g(4, 1)] == -1, (V["strike"][v[4]], V["en"][v[4]]))
check("only signals from 11:00", [int(x) for x in V["t"][v[5]]] == [t(D1, 120)])
check("one signal a day", len(v[6]) == 1 and V["t"][g(6)] == t(D1, 10))
check("the original as it is", [int(x) for x in V["xt"][v[7]]] == [t(D1, 100, 0), t(D1, 200, 0)] and V["why"][g(7)] == "time")
check("held to 3:20 pm; the next signal comes while it still runs, after the original was out: not taken", len(v[8]) == 1 and V["xt"][g(8)] == t(D1, 365, 0) and V["why"][g(8)] == "day end")
check("risk of 1%: stop 15% of the premium", V["qty"][g(2)] == int(10000 // (.15 * V["en"][g(2)] * 65)) * 65, V["qty"][g(2)])
j = of(O, 1)
check("a spread is two legs, each at its own price", len(j) == 2 and O["side"][j].tolist() == [1, -1] and O["strike"][j].tolist() == [25000, 25200] and O["en"][j].tolist() == [round(ask(25000, "C", 30), 2), round(bid(25200, "C", 30), 2)] and O["qty"][j[0]] == O["qty"][j[1]], O["en"][j])
check("held on: open on its first day, marked at the last price", (O["xt"][j] == 0).all() and O["ex"][j[0]] == round(bid(25000, "C", 375), 2))
check("a version of it too, both legs the same size", (V["xt"][v[17]] == 0).all() and len(v[17]) == 2 and V["qty"][v[17][0]] == V["qty"][v[17][1]] and V["why"][v[17][0]] == "open")
check("held to 3:20 pm it is out the same day", (V["xt"][v[18]] == t(D1, 365, 0)).all() and len(v[18]) == 2)
check("the strategy's own lots", O["qty"][of(O, 2)].tolist() == [130] and V["qty"][v[27]].tolist() == [130])
k = of(O, 3)
check("an option sold: money the other way round, 20 times the premium blocked", O["pnl"][k[0]] == net(O["en"][k[0]], O["ex"][k[0]], O["qty"][k[0]], -1) and O["qty"][k[0]] == 3 * 65, O["qty"][k])
m = V["qty"][v[38]][0]
check("a version that sells blocks 9% of the contract", m == min(int(10000 // (.5 * V["en"][v[38][0]] * 65)), int(1e6 // (.09 * 25100 * 65))) * 65, m)
# minute by minute: nothing shown may change later
import shutil
shutil.rmtree(F.OUT)
seen, moved = {}, 0
for k in list(range(9, 376, 7)) + [375]:
    S, N, b = run(t(D1, k, 40))
    for s in "ov":
        T = N[s]
        for y in range(len(T["a"])):
            key = (s, int(T["a"][y]), int(T["t"][y]), int(T["strike"][y]), int(T["side"][y]))
            now = tuple(T[c][y].item() if hasattr(T[c][y], "item") else T[c][y] for c in ("en", "ex", "xt", "qty", "pnl", "why"))
            old = seen.get(key)
            moved += old is not None and (old[0] != now[0] or old[3] != now[3] or (old[2] != 0 and old != now))
            seen[key] = now
check("run after run through the day: no entry, size or finished trade ever changes", moved == 0 and len(seen) > 40, (moved, len(seen)))
S, N, b = run(t(D1, 375) + 7200, True)
check("the evening closes the day, but not the account that still holds", S["o"].day.tolist() == [F.num(D1), F.num(D1) - 1, F.num(D1), F.num(D1)] and S["v"].day[17] == F.num(D1) - 1 and S["v"].day[18] == F.num(D1))
S, N, b = run(t(D2, 60))
j = of(N["o"], 1)
check("the next session: the held spread is out where the original was", N["o"]["xt"][j].tolist() == [t(D2, 50)] * 2 and N["o"]["ex"][j].tolist() == [78.95, 81.05], N["o"]["ex"][j])
S, N, b = run(t(D2, 375) + 7200, True)
one_way = {s: (S[s].T["pnl"].sum(), len(S[s].T["a"]), S[s].cash.copy()) for s in "ov"}
shutil.rmtree(F.OUT)
S, N, b = run(t(D2, 375) + 7200, True)
check("one run from scratch gives the same accounts", all(one_way[s][0] == S[s].T["pnl"].sum() and one_way[s][1] == len(S[s].T["a"]) and np.allclose(one_way[s][2], S[s].cash) for s in "ov") and np.allclose(S["o"].cash - S["o"].caps, np.bincount(S["o"].T["a"], S["o"].T["pnl"], 4)))
import gzip
H, w = (json.loads(gzip.decompress((F.OUT / f).read_bytes())) for f in ("v_hist.bin", "status.bin"))
check("the page's files add up", sum(H["pnl"]) == int(S["v"].T["pnl"].sum()) == sum(H["dy"]["p"]) and sum(H["trades"]) == len(S["v"].T["a"]) == sum(H["dy"]["n"]) and w["final"] == D2 and sum(len(json.loads(gzip.decompress((F.OUT / f"v_t{k}.bin").read_bytes()))["a"]) for k in range(F.SHARDS["v"])) == len(S["v"].T["a"]))
# a strategy that sells a part at its first target: the record keeps the last sale's price, its profit (r_net, after the study engine's costs) has both sales
rec = lambda en, ex, made, gross=.1, **w: {**dict(_id="h", acct="AA-1", mkt="NIFTY_OPT", sym="NIFTY 29DEC26 25000 CE", side=1, entry_t=t(D1, 10), exit_t=t(D1, 100), entry=en, exit=ex, open=False, unit=20., reason="target",
                                              r_net=(made - 2 * F.COMM - F.PCT * (en + ex)) / 20, r_gross=(made + gross) / 20), **W, **w}
e, x = ask(25000, "C", 10), bid(25000, "C", 100)
mean = (140 + x) / 2
two = rec(e, x, mean - e)                                         # half at 140, the rest at x
check("sold in two parts: the average price", abs(F.in_parts(two) - mean) < 1e-6 and abs(F.in_parts({**two, "open": True, "exit_t": None}) - mean) < 1e-6)
check("sold at once: its own price", F.in_parts(rec(100., 110., 10.)) is None)
check("a book that writes its average price itself, with charges of its own", F.in_parts({**rec(100., 110., 10., 0.), "r_net": .3}) is None and F.in_parts({**two, "fixed_qty": 65}) is None)
check("an option sold and bought back in two parts", abs(F.in_parts({**rec(100., 90., 15.), "side": -1}) - 85) < 1e-6)
book = F.Book(t(D1, 375) + 3600)
book.days = [D1]
same, further, held = [[[none, j, find(k=k)]] * 10 for j, k in ((2, 1), (3, 1), (2, 0))]
L = F.Legs([two, {**two, "_id": "h2", "acct": "BB-1", "mkt": "NIFTY_OPT"}, {**two, "_id": "h3", "acct": "CC-1"}], {("AA-1", "NIFTY_OPT"): 0, ("BB-1", "NIFTY_OPT"): 1, ("CC-1", "NIFTY_OPT"): 2}, D1, book, [D1])
X = F.versions(L, F.table([same, further, held]), *F.sessions(L, book, [D1], K.LAST), [D1])
w = {n: [i for i in range(len(X["a"])) if X["a"][i] // 10 == n][0] for n in (0, 1, 2)}
check("a version that leaves with the original has its average price and says so", abs(X["ex"][w[0]] - mean) < .006 and X["why"][w[0]] == "target" + F.IN_PARTS, (X["ex"][w[0]], X["why"][w[0]]))
check("at another strike it sells its own contract at once", X["why"][w[1]] == "target" and X["ex"][w[1]] == round(bid(25050, "C", 100), 2), (X["ex"][w[1]], X["why"][w[1]]))
check("held to its own end: nothing of the original's sales", X["why"][w[2]] == "day end" and X["ex"][w[2]] == round(bid(25000, "C", 365), 2), (X["ex"][w[2]], X["why"][w[2]]))
out = K.walk(1e6, [(t(D1, 10), t(D1, 100), 20., 0, 0, 100., [(100., 115., 1, 3)])])[1][0]
check("its charges are those of three orders", out[1] == [int(round(15 * out[0] - K.fees(100., 115., out[0], 3)))] and K.fees(100., 115., 65, 3) - K.fees(100., 115., 65) > 23, out)

# a contract the recorder no longer follows
r = F.Recorded(TMP / "nf" / f"{D1}.jsonl", D1, 0, 1e12)
b_, a_ = r.quotes((F.num(EXP), 24000, 1))
check("a strike the recorder does not follow is read from the nearest it does", np.isclose(a_[0], nf(24500, "C", 0) + 1 + 500) and np.isclose(b_[0], nf(24500, "C", 0) - 1 + 500))
# the index's path: the day's first print, then each finished minute's close; the recorder's reading where a bar is missing; nothing written down changes
DX = "2027-01-04"
chain("nf", DX, lambda s, c, k: 100., [EX2], 50)
rec = F.Recorded(TMP / "nf" / f"{DX}.jsonl", DX, 0, 1e12)
bars = {k: (30000. + k, 30001. + k) for k in range(375) if k != 40}
given = {}
F.index_bars = lambda day, until: {0: {k: b for k, b in given.items() if F.open_t(day) + 60 * (k + 1) <= until}, 1: {}}
given.update({k: b for k, b in bars.items() if k < 30})
p1 = F.index_path(DX, F.open_t(DX) + 60 * 32 + 5, [rec, None])          # minutes 30 and 31 are late: the recorder stands in for 31 and 32
check("the index: the first print, then the closes, the recorder where a bar is late", p1[0, 0] == 30000. and p1[0, 1] == 30001. and p1[0, 30] == 30030. and p1[0, 31] == 25031. and p1[0, 32] == 25032. and np.isnan(p1[0, 33:]).all() and np.isnan(p1[1]).all())
given.update(bars)
p2 = F.index_path(DX, F.open_t(DX) + 60 * 60, [rec, None])
check("a late bar takes its stand-in's place, a missing one keeps it", p2[0, 31] == 30031. and p2[0, 41] == 25041. and p2[0, 60] == 30060.)
given.update({k: (1., 1.) for k in range(60)})
p3 = F.index_path(DX, F.open_t(DX) + 60 * 375 + 7200, [rec, None])
check("what a run has written down is never changed", (p3[0, :61] == p2[0, :61]).all() and p3[0, 375] == 30375.)
(TMP / "ix" / "NIFTY").mkdir(parents=True)
with gzip.open(TMP / "ix" / "NIFTY" / f"{D1}.csv.gz", "wt") as fh:
    fh.write("ts,open,high,low,close,volume\n" + "".join(f"{F.open_t(D1) + 60 * k},{100 + k},0,0,{200 + k},0\n" for k in range(375)))
import importlib
importlib.reload(F)
x = F.index_bars(D1, F.open_t(D1) + 60 * 10)
check("a past day is read from the app's own store, only what was finished by then", x[0] == {k: (100. + k, 200. + k) for k in range(10)} and x[1] == {})
import io
import time
today = F.iso_day(time.time())
say = {n: [[F.open_t(today) + 60 * k, v + k, 0, 0, v + k + .5, 0] for k in range(20)] for n, v in (("NIFTY", 25000.), ("BANKNIFTY", 55000.))}
F.urllib.request.urlopen = lambda *a, **k: io.BytesIO(json.dumps(say).encode())
x = F.index_bars(today, F.open_t(today) + 60 * 10)
check("today's bars come from the app, both indexes in one answer", x == {u: {k: (v + k, v + k + .5) for k in range(10)} for u, v in ((0, 25000.), (1, 55000.))})
shutil.rmtree(TMP)
print("ALL PASSED" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
