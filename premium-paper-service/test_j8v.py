"""The ten J08 versions (catalog.J8V, backend/research/j08_versions_2026_12) through the desk's own plumbing, on made-up stocks:
    PREMIUM_REPO_ROOT=<repo> python -I test_j8v.py      (from this folder)
1. the catalog's accounts are the registry's strategies, start at J8V_START_T, and nothing else changed its start;
2. who is picked at 09:20: the burst, the gap, the body, the price, the split guard; the fills, stops, targets and halves;
3. the capped stop ("the candle's other end, at most 2% away");
4. the morning's picks are held when the evening's volumes differ, and a pass that sees too few stocks holds nothing;
5. a stock new to the list, with too few candles for a market, leaves every other study's context in place (21 Dec 2026: two
   such stocks stopped SS-03's, and with it list J's, list G's, DF-01's and DH-02's, for the evening's final pass)."""

import atexit
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["PREMIUM_DATA_DIR"] = tempfile.mkdtemp(prefix="premium_j8v_")
atexit.register(shutil.rmtree, os.environ["PREMIUM_DATA_DIR"], True)
HERE = Path.cwd()
os.environ.setdefault("PREMIUM_REPO_ROOT", str(HERE.parent))
sys.path.insert(0, str(HERE))
import numpy as np  # noqa: E402

if sys.platform == "win32" and "resource" not in sys.modules:
    import types
    sys.modules["resource"] = types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0))

import catalog as C  # noqa: E402
import cycle as CY  # noqa: E402
import feeds as F  # noqa: E402
import runner as R  # noqa: E402
import segments as SG  # noqa: E402
import settings as S  # noqa: E402
import jv_strategies as JV  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


acc = {a.id: a for a in C.ACCOUNTS if a.source == C.J8V}
check("ten accounts, the registry's ten versions", set(acc) == set(JV.SPECS) and len(acc) >= 10, f"{len(acc)}")
check("ids unique across the desk", len(C.BY_ID) == len(C.ACCOUNTS), f"{len(C.ACCOUNTS)} accounts")
check("each trades NSE5 under its version's number", all(a.books == (("NSE5", JV.SPECS[i].version),) for i, a in acc.items()))
check("they start at J8V_START_T (cycle and segments)", all(CY._yc_start(a) == (S.J8V_START_T, S.J8V_START_DATE)
      and SG._start_of("NSE5", a) == datetime.fromtimestamp(S.J8V_START_T, timezone.utc) for a in acc.values()))
check("J08-04 keeps its own start", CY._yc_start(C.BY_ID["J08-04"]) == (S.YC6B_START_T, S.YC6B_START_DATE))

# ── 25 quiet sessions of six stocks, then the day that matters (the last one) ──
N, B, LAST = 25, 75, 24
days = [d for d in (datetime(2026, 11, 2) + timedelta(days=i) for i in range(60)) if d.weekday() < 5][:N]
keys = np.array([(d - datetime(1970, 1, 1)).days for d in days], np.int64)
QUIET = {k: np.full((N, B), x) for k, x in (("o", 100.0), ("h", 100.2), ("l", 99.8), ("c", 100.0), ("v", 1000.0))}


def stock(first, after, volume=10_000.0):
    """The quiet days, then a first candle (o, h, l, c), the candles `after` it, and the last of them repeated to the close."""
    a = {k: v.copy() for k, v in QUIET.items()}
    rows = [first] + list(after)
    for b in range(B):
        for k, x in zip("ohlc", rows[min(b, len(rows) - 1)]):
            a[k][LAST, b] = x
    a["v"][LAST, 0] = volume
    return a


UP = (103.0, 105.0, 102.9, 104.9)                       # gap +3%, 2.1% wide, a body of 90%, closing near its high
RUN = [(104.9, 105.5, 104.5, 105.4), (105.4, 107.5, 105.3, 107.4), (107.4, 110.5, 107.3, 110.4), (110.4, 110.6, 110.2, 110.4)]
FALL = [(104.9, 105.5, 104.5, 104.6), (104.6, 104.7, 101.0, 101.2)]
pool_a = {"AAA": stock(UP, RUN), "BBB": stock(UP, FALL, 9_000.0),
          "SPLIT": stock((10.3, 10.5, 10.29, 10.49), [(10.49, 11.0, 10.4, 10.9)], 90_000.0),      # "gap" -90%: a split
          "DOJI": stock((103.0, 105.0, 101.0, 103.4), RUN, 50_000.0),                              # a body of 10%
          "QUIET": stock(UP, RUN, 900.0),                                                          # no burst
          "NOGAP": stock((100.5, 102.6, 100.4, 102.5), [(102.5, 103.0, 102.2, 102.9)], 8_000.0)}  # gap +0.5%, 2.2% wide
panel = object.__new__(F.Panel)
panel.names, panel.day_keys, panel.live, panel.live_day = list(pool_a), keys, {}, None


def markets(pool):
    return [panel.market(i, pool[n]) for i, n in enumerate(panel.names)]


ms = markets(pool_a)
day = str(ms[0].date[LAST])
pk = JV.picks(ms)
gap2 = [s for s, sp in JV.SPECS.items() if sp.gap]
check("a gap version picks the two bursts with a gap", all(sorted(pk[s][day]) == ["AAA", "BBB"] for s in gap2), str(pk["J08-04-V242"][day]))
check("the widest burst first", pk["J08-04-V485"][day] == ["AAA", "BBB"])
check("no split, no doji, no quiet stock is ever picked", not any({"SPLIT", "DOJI", "QUIET"} & set(x) for v in pk.values() for x in v.values()))
check("V485 and V442 need no gap: NOGAP is third there", JV.score(JV.snapshot(ms)[day]["NOGAP"], JV.SPECS["J08-04-V485"]) is not None
      and JV.score(JV.snapshot(ms)[day]["NOGAP"], JV.SPECS["J08-04-V242"]) is None)
check("a quiet day has no pick", all(not v[str(ms[0].date[20])] for v in pk.values()))

ctx = {"ctx": {"jv_picks": pk}}
tr = {s: {m.name: R.run_yc(s, "NSE5", m, {}, ctx)[0] for m in ms} for s in JV.SPECS}
fill = 105.0 * 1.0005 * 1.0002
one = tr["J08-04-V485"]["AAA"]
check("one trade a stock, none on the others", all(len(tr[s][n]) == (n in ("AAA", "BBB")) for s in JV.SPECS for n in panel.names))
check("in at the stop order's price, with slippage", abs(one[0].entry - fill) < 1e-9, f"{one[0].entry:.4f}")
check("V485: the stop is 2% away, the candle's other end being further", abs(one[0].stop - fill * 0.98) < 1e-9, f"{one[0].stop:.4f}")
check("V485: out at 2R", one[0].reason == "target" and abs(one[0].exit - (fill + 2 * (fill - one[0].stop))) < 1e-9)
b1 = tr["J08-04-V485"]["BBB"][0]
check("BBB: stopped in the second candle after the fill", b1.reason == "stop" and b1.exit < b1.stop and b1.exit_k - b1.entry_k == 1)
v4 = tr["J08-03-V402"]["AAA"][0]
r4 = v4.entry - v4.stop
check("V402: the stop is the candle's middle, half is booked at 2R", abs(v4.stop - (105.0 - 0.5 * 2.1)) < 1e-9
      and abs((v4.r_net * v4.risk + JV.XEngine(ms[0]).comm_pct * (v4.entry + v4.exit)) - (0.5 * 2 * r4 + 0.5 * (v4.exit - v4.entry))) < 1e-9)
v1 = tr["J08-03-V416"]["AAA"][0]
check("V416: no fill before 09:30, and none at 10:00 or later", 570 <= int(ms[0].ist[v1.entry_k]) < 600)
v7 = tr["J08-03-V070"]["AAA"][0]
check("V070: held with a trailing stop or to 15:10", v7.reason in ("trail_stop", "time") and int(ms[0].ist[v7.exit_k]) <= 909)
near = markets({**pool_a, "AAA": stock((103.0, 104.6, 103.0, 104.5), RUN)})
tn = R.run_yc("J08-04-V485", "NSE5", near[0], {}, {"ctx": {"jv_picks": JV.picks(near)}})[0][0]
check("V485: a candle under 2% deep keeps its own other end as the stop", abs(tn.stop - 103.0) < 1e-9, f"{tn.stop:.4f}")
cut = [panel.market(i, {k: np.where((np.arange(N)[:, None] == LAST) & (np.arange(B) >= 1), np.nan, v) for k, v in pool_a[n].items()})
       for i, n in enumerate(panel.names)]
pc = JV.picks(cut)
check("the picks need nothing after 09:20", all(pc[s][day] == pk[s][day] for s in JV.SPECS))
check("no trade before a later candle is there", all(not R.run_yc(s, "NSE5", m, {}, {"ctx": {"jv_picks": pc}})[0] for s in JV.SPECS for m in cut))


# ── the morning's picks are held ──
class _Meta:
    def __init__(self):
        self.doc = None

    def find_one(self, _q):
        return self.doc

    def update_one(self, _q, u, upsert=False):
        self.doc = {**(self.doc or {}), **u["$set"]}


class _DB:
    premium_meta = _Meta()


db = _DB()
live = object.__new__(F.Panel)
live.names, live.live_day, live.today_key = list(pool_a), day, int(keys[LAST])
live.a = {"c": np.stack([pool_a[n]["c"][:LAST] for n in pool_a])}
t0 = int(keys[LAST]) * 86400 - 19800 + F.OPEN_S
live.live = {n: [[t0, 1, 1, 1, 1, 1]] for n in list(pool_a)[:3]}
CY._hold_picks(db, {"jv_picks": {s: dict(v) for s, v in pk.items()}}, live)
check("half the pool in: nothing is held yet", db.premium_meta.doc is None)
live.live = {n: [[t0, 1, 1, 1, 1, 1]] for n in pool_a}
CY._hold_picks(db, {"jv_picks": {s: dict(v) for s, v in pk.items()}}, live)
check("the whole pool in: the morning's picks are written down", db.premium_meta.doc["days"][day]["J08-04-V242"] == pk["J08-04-V242"][day])
later = markets({**pool_a, "AAA": stock(UP, RUN, 1200.0)})                # the evening's candles: AAA's burst is gone
now_ = {"jv_picks": JV.picks(later)}
check("the evening's volumes alone would drop AAA", "AAA" not in now_["jv_picks"]["J08-04-V485"][day])
live.live_day, live.live = None, {}
CY._hold_picks(db, now_, live)
check("held: AAA is still that day's pick", now_["jv_picks"]["J08-04-V485"][day] == pk["J08-04-V485"][day])

# ── a stock without a market does not stop the others' contexts ──
new = {k: np.full((N, B), np.nan) for k in "ohlcv"}
for _k in "ohlcv":
    new[_k][-5:] = QUIET[_k][-5:]                                         # five sessions of candles: no market yet
full = object.__new__(F.Panel)
full.names, full.day_keys, full.live, full.live_day = ["NEW", *pool_a], keys, {}, None
full.a = {k: np.stack([new[k], *(pool_a[n][k] for n in pool_a)]) for k in "ohlcv"}
check("NEW has no market yet", full.market(0) is None and full.market(1) is not None)
S.J8V_START_DATE = ms[0].date[LAST] if hasattr(ms[0].date[LAST], "isoformat") else type(S.J8V_START_DATE).fromisoformat(day)
got = CY._yc_stock_context([(C.BY_ID[i], "NSE5", "V0", None) for i in ("SS-03", "DH-02", "J08-04", "J08-04-V485")], full, datetime.now(timezone.utc))
check("SS-03's, DH-02's, list J's and the ten's contexts are all built", all(got.get(k) for k in ("ss03", "sj_morning", "jv_picks"))
      and any("mover" in k for k in got), str(sorted(got)))
check("and the ten's picks are the same", got["jv_picks"]["J08-04-V485"].get(day) == pk["J08-04-V485"][day])

print("ALL OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
