"""The 20 best gold strategies with their own numbers changed: 400 versions, paper traded forward on Delta's XAUTUSD (24 Dec 2026).

The owner's ask (24 Dec 2026), on the 20 tables of the study "500 optimized versions of each of the 20 best gold strategies"
(backend/research/delta_bt/opt20.py): "add these strategies for paper trading". Each table's best twenty versions of 1 Jun - 18 Dec
2026 are here, one account a version; the 20 originals already have their books on this desk. The versions were chosen on June 2009 -
May 2026 (spot gold); the tables then took the best of them on the last months, so those months flatter them. None passed a luck test
(the best of 10,000 random versions does as well): forward paper books, never approved for real money.

A version (gold_tuned_rows.ROWS) is
  the signal    one of the strategy's 8 - 12 settings of its own numbers (SIGNALS), replayed by the desk's own code with only those numbers
                changed: a premium strategy by the study modules this desk already runs, a Factory strategy by the Factory's evaluate()
                (its bars found first by the same detector over whole arrays), SF0451 by cci_versions
  the filters   the 1-hour ATR 14 over its 30-day median, the 1-hour RSI 14 inside a band, and one more of delta_bt/versions3's entry
                filters or a pair of them; the last CLOSED hour, 4 hours or UTC day before the entry
  the exits     a stop or a target at another multiple of the original's stop distance, and out after 4 to 48 hours. A paper trade that
                ends at its own stop or target then leaves the copy running, at most for the signal's 90th percentile holding time
  the copy      each kept paper trade priced as the backtest priced it: gold_versions.copy_trade (the real-money engine's copy of it)
  the money     Rs 10 lakh at 1x, every result reinvested, split into as many equal slices as the backtest used (catalog.ACCOUNT_MONEY)

The 50 best of them have a second account each at 10x (TENX; catalog.TUNED10): the same trades from its own start, ten times the size.

Every signal's replay goes on from the study's own run: flat at SIGNALS' minute, a moment the study's run was flat, so its paper trades
are the study's through 18 Dec and go forward from there. What a pass works out is kept (state.json); a later pass replays a signal only
when one of its candles has closed since, a paper trade of it is open or an order rests, and only from its last quiet day on. The hours
before October and each signal's earlier results come from gold_tuned_seed.npz (Delta's own prices, the study's store).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import cci_versions as CV
import gold_versions as GV
from gold_tuned_rows import NAMES, ROWS, SIGNALS, TEN

log = logging.getLogger("premium.gold_tuned")

MARKET, HOUR, DAY = "XAUTUSD", 3600, 86400
STATE_V = 1
SEED = Path(__file__).resolve().parent / "gold_tuned_seed.npz"
QUIET_DAYS = 6                                   # a signal's replay moves on to its last flat day at least this old
WARM_DAYS = 100                                  # days of minutes before a premium signal's replay
KEEP_S, KEEP_N = 25 * DAY, 45                    # closed paper trades kept: the copies' longest run, the last 30 a filter reads
STOP_BP = (4.0, 8.0, 16.0)                       # versions.STOP_BP["XAUTUSD"]
FEE = 0.0001                                     # sf_layer1's paper fee a side, before GST
GST = 0.18
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
T = lambda h, mi=0: h * 60 + mi                  # noqa: E731
SF_TF = {"SF0466": "30m", "SF0426": "30m", "SF0228": "30m", "SF0156": "30m", "SF0355": "45m", "SF0419": "45m", "SF0451": "45m"}


@dataclass(frozen=True)
class Version:
    id: str
    sig: str                    # strategy~setting
    exits: tuple                # ((name, value), ...) as gold_versions.changed reads them
    atr_x: float
    rsi: tuple
    filters: tuple
    vid: str

    @property
    def sid(self) -> str:
        return self.sig.split("~")[0]


def _version(r) -> Version:
    ex = {}
    if r[2] != 1.0:
        ex["stop_x"] = r[2]
    if r[3]:
        ex["target_r"] = r[3]
    if r[4]:
        ex["cap_s"] = r[4] * HOUR
    return Version(r[0], r[1], tuple(ex.items()), r[5], (r[6], r[7]), tuple(filter(None, r[8].split("+"))), r[0].rsplit("-", 1)[1])


VERSIONS = tuple(_version(r) for r in ROWS)
BY_ID = {v.id: v for v in VERSIONS}
TENX = {f"{i}-10X": dataclasses.replace(BY_ID[i], id=f"{i}-10X") for i in TEN}          # the same versions in accounts at 10x (catalog.TUNED10)
_u = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()) if s else 0       # noqa: E731
FROM = {s: _u(x[2]) for s, x in SIGNALS.items()}
HORIZON = {s: x[1] for s, x in SIGNALS.items()}
is_sf = lambda sig: sig.startswith("SF")                                             # noqa: E731
SF_SIGS = tuple(s for s in SIGNALS if is_sf(s) and not s.startswith("SF0451"))
CCI_SIGS = tuple(s for s in SIGNALS if s.startswith("SF0451"))
PREM_SIGS = tuple(s for s in SIGNALS if not is_sf(s))


# -- the premium strategies: the studies' own functions with their numbers read from p (delta_bt/opt20_rules.py) --------------------------

class Remap(dict):
    """The study's bars, but a request for one candle size gets another."""

    def __init__(self, B, a: int, b: int):
        super().__init__()
        self.B, self.a, self.b = B, a, b

    def __missing__(self, tf):
        return self.B[self.b if tf == self.a else tf]


def mods() -> SimpleNamespace:
    import research as RS
    import g50_m10 as G10
    import gv_gold as GVG
    import yc_common as YCC
    import yc_engine as YCE
    import yc_ind as I
    import zc_global_a as GA
    import zc_global_b as GB
    return SimpleNamespace(BM=RS.BM, CS=RS.CS, YS=RS.YS, YE=RS.YE, YM=RS.YM, YCS=RS.YCS, YCR=RS.YCR, G10=G10, GV=GVG, YCC=YCC, YCE=YCE, I=I,
                           GA=GA, GB=GB)


def _roll(fn, x, n: int) -> np.ndarray:
    """yc_ind.highest / lowest over whole arrays."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = fn(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def ru04(M):
    def fn(m, B, p, cache):
        b, c = B[p["tf"]], M.GB.ctx(m, B, p["tf"], cache)
        e = c.ema(p["ema"])
        hv, hi, lv, li, _, _ = c.pivots(p["piv"])
        out = []
        for j in range(p["ema"] + 5, len(b.c)):
            if not (np.isfinite(hv[j]) and np.isfinite(lv[j])):
                continue
            if b.c[j] > e[j] and b.c[j] > hv[j] and b.c[j - 1] <= hv[j] and b.c[hi[j]] > e[hi[j]] and lv[j] < b.c[j]:
                out.append(M.GB.sig(b, j, 1, float(lv[j]), "RU04_FRACTAL_LONG"))
            elif b.c[j] < e[j] and b.c[j] < lv[j] and b.c[j - 1] >= lv[j] and b.c[li[j]] < e[li[j]] and hv[j] > b.c[j]:
                out.append(M.GB.sig(b, j, -1, float(hv[j]), "RU04_FRACTAL_SHORT"))
        return M.GB.sorted_out(out)
    return fn, None, {"tf": 30, "ema": 200, "piv": 2}


def ts04(M):
    def fn(m, B, p, cache):
        b, w = B[p["tf"]], p["wait"]
        out = []
        for d in range(2, m.n_days):
            if not m.prev_ok[d]:
                continue
            o1, h1, l1, c1 = M.GB.Z_day(m, d - 1)
            o0, h0, l0, c0 = M.GB.Z_day(m, d - 2)
            if h1 <= h0 and l1 >= l0 and m.prev_ok[d - 1]:
                o1, h1, l1, c1 = o0, h0, l0, c0
            sup_lo, sup_hi, dem_lo, dem_hi = max(o1, c1), h1, l1, min(o1, c1)
            rows = list(M.GB.bars_of_day(b, d))
            for i, j in enumerate(rows[1:-1], start=1):
                q = rows[i - 1]
                if b.h[j] > b.h[q] and b.c[j] < b.h[q] and sup_lo <= b.h[j] <= sup_hi:
                    for t in rows[i + 1:i + 1 + w]:
                        if b.h[t] > b.h[j]:
                            break
                        if b.c[t] < b.l[j]:
                            out.append(M.GB.sig(b, t, -1, float(b.h[j]), "TS04_GOLD_SUPPLY_SWEEP_SHORT"))
                            break
                elif b.l[j] < b.l[q] and b.c[j] > b.l[q] and dem_lo <= b.l[j] <= dem_hi:
                    for t in rows[i + 1:i + 1 + w]:
                        if b.l[t] < b.l[j]:
                            break
                        if b.c[t] > b.h[j]:
                            out.append(M.GB.sig(b, t, 1, float(b.l[j]), "TS04_GOLD_DEMAND_SWEEP_LONG"))
                            break
        return M.GB.sorted_out(out)
    return fn, None, {"tf": 15, "wait": 4}


def dt01(M):
    def fn(m, B, p, cache):
        b, c, n = B[p["tf"]], M.GA.ctx(m, B, p["tf"], cache), p["ema"]
        line, sgl, _ = c.macd(*p["macd"])
        up, dn = M.GA.flags_cross(line, sgl)
        e = c.ema(n)
        out = []
        for j in range(n + 5, len(b.c)):
            if up[j] and b.c[j] > e[j]:
                out.append(M.GA.sig(b, j, 1, M.GA.recent_extreme(b, j, p["swing"], 1), "DT01_MACD_EMA100_LONG"))
            elif dn[j] and b.c[j] < e[j]:
                out.append(M.GA.sig(b, j, -1, M.GA.recent_extreme(b, j, p["swing"], -1), "DT01_MACD_EMA100_SHORT"))
        return M.GA.sorted_out(out)
    return fn, None, {"tf": 60, "ema": 100, "swing": 10, "macd": (12, 26, 9)}


def tpr01(M):
    I = M.I

    def fn(m, B, p, cache):
        b = B[p["tf"]]
        t, kn, sb = p["len"]
        tk, kj, ca, cb = I.ichimoku(b.h, b.l, b.c, t, kn, sb, kn)
        a_now, b_now = (tk + kj) / 2, (_roll(np.max, b.h, sb) + _roll(np.min, b.l, sb)) / 2
        ca0, cb0 = I.shift(ca, kn), I.shift(cb, kn)
        fin = np.isfinite(ca + cb + tk + kj + a_now + b_now + ca0 + cb0)
        fin[:kn + 1] = False
        with np.errstate(invalid="ignore"):
            ok = {1: fin & (b.c > np.maximum(ca, cb)) & (a_now > b_now) & (tk > kj) & (b.c > np.maximum(ca0, cb0)),
                  -1: fin & (b.c < np.minimum(ca, cb)) & (a_now < b_now) & (tk < kj) & (b.c < np.minimum(ca0, cb0))}
        out = []
        for j in range(sb + 2 * kn + 6, len(b.c)):
            if not (ok[1][j] or ok[-1][j]) or not M.GV._in(b, j, p["lo"], p["hi"]):
                continue
            for side in (1, -1):
                if ok[side][j] and not ok[side][j - 1]:
                    stop = (min(ca[j], cb[j]) - M.GV.TICK) if side > 0 else (max(ca[j], cb[j]) + M.GV.TICK)
                    if (float(b.c[j]) - stop) * side > 0:
                        out.append(M.GV.sig(b, j, side, float(stop), "TPR01_ICHIMOKU_" + ("LONG" if side > 0 else "SHORT")))
        return out
    return fn, None, {"tf": 15, "len": (9, 26, 52), "lo": T(2), "hi": T(15)}


def xi10(M):
    G10 = M.G10

    def fn(m, B, p, cache):
        b, D, n = B[p["tf"]], G10._daily(m, cache), p["days"]
        o, h, l, c = b.o, b.h, b.l, b.c
        out = []
        for d in range(n, len(D.c)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z - a < 2:
                continue
            pdh, pdl = float(np.max(D.h[d - n:d])), float(np.min(D.l[d - n:d]))
            ext_lo = ext_hi = np.nan
            for j in range(a, z - 1):
                if l[j] < pdl:
                    ext_lo = l[j] if not np.isfinite(ext_lo) else min(ext_lo, l[j])
                else:
                    ext_lo = np.nan
                if h[j] > pdh:
                    ext_hi = h[j] if not np.isfinite(ext_hi) else max(ext_hi, h[j])
                else:
                    ext_hi = np.nan
                if np.isfinite(ext_lo) and c[j] > pdl and c[j] > o[j] and (j == a or c[j - 1] <= pdl or l[j] < pdl):
                    if pdh > c[j]:
                        out.append(G10.sig(b, j, 1, float(ext_lo) - p["buffer_ticks"] * G10.TICK, "XI10_LONG", target_px=pdh, info={"level": pdl}))
                    ext_lo = np.nan
                elif np.isfinite(ext_hi) and c[j] < pdh and c[j] < o[j] and (j == a or c[j - 1] >= pdh or h[j] > pdh):
                    if pdl < c[j]:
                        out.append(G10.sig(b, j, -1, float(ext_hi) + p["buffer_ticks"] * G10.TICK, "XI10_SHORT", target_px=pdl, info={"level": pdh}))
                    ext_hi = np.nan
        return sorted(out, key=lambda s: (s.k, s.side))
    return fn, None, {"tf": 60, "days": 1}


def pr12(M):
    def fn(m, B, p, cache, eng, risk_pct, since_k=0, strategy="PR-12"):
        b = M.YCC.utc_bars(m, p["tf"])
        _, dirn = M.I.supertrend(b, p["n"], p["mult"])
        return M.YCE.ladder_trades(eng, b, dirn, strategy, risk_pct, since_k, None)
    return fn, None, {"tf": 240, "n": 10, "mult": 3.0}


def proxy(tf0: int):
    """A strategy that reads its numbers from p itself; only its candle size needs a proxy."""
    def make(_M):
        return "own", tf0, {"tf": tf0}
    return make


YC_FN = {"RU-04": ru04, "TS-04": ts04, "DT-01": dt01, "TPR-01": tpr01, "XI-10": xi10, "PR-12": pr12,
         "XI-03": proxy(15), "XI-13": proxy(15), "YI-08": proxy(15), "YI-24": proxy(15)}


def _sweeps(CS, B, p, cache):
    """The study's sweeps of a candle pair, worked out once a pass."""
    k = ("tuned_sweeps", p["tf"], p["htf"])
    if k not in cache:
        cache[k] = CS._htf_sweeps(B, p, cache)
    return cache[k]


def cp22(M):
    CS = M.CS

    def fn(m, B, p, cache):
        b, c, w = B[p["tf"]], CS.ctx(B, p["tf"], cache), p["wait"]
        out = []
        for (s, side, ext) in _sweeps(CS, B, p, cache):
            a = c.atr[s]
            if not np.isfinite(a) or s < 12:
                continue
            lo_i = s - 12
            if side < 0:
                start = lo_i + int(np.argmin(b.l[lo_i:s + 1]))
                reds = [k for k in range(start, s + 1) if CS.red(b, k)]
                level = min(b.o[reds[0]], b.c[reds[0]]) if reds else b.o[start]
            else:
                start = lo_i + int(np.argmax(b.h[lo_i:s + 1]))
                greens = [k for k in range(start, s + 1) if CS.green(b, k)]
                level = max(b.o[greens[0]], b.c[greens[0]]) if greens else b.o[start]
            for j in range(s + 1, min(s + 1 + w, len(b.c))):
                if not CS.same_day(b, j, s):
                    break
                if (side < 0 and b.h[j] > ext) or (side > 0 and b.l[j] < ext):
                    break
                if (side < 0 and b.c[j] < level) or (side > 0 and b.c[j] > level):
                    out.append(CS.sig(b, j, side, ext - side * 0.1 * a, "CISD"))
                    break
        out.sort(key=lambda x: x.k)
        return out
    return fn, {"tf": 5, "htf": 15, "wait": 12, "be": True}


def cp27(M):
    CS = M.CS

    def fn(m, B, p, cache):
        b, c = B[p["tf"]], CS.ctx(B, p["tf"], cache)
        out, last_h, last_l = [], [None] * len(b.c), [None] * len(b.c)
        h = l = None
        for j in range(len(b.c)):
            q = j - 2
            if q >= 0 and c.ph[q]:
                h = b.h[q]
            if q >= 0 and c.pl[q]:
                l = b.l[q]
            last_h[j], last_l[j] = h, l
        for (s, side, ext) in _sweeps(CS, B, p, cache):
            a = c.atr[s]
            if not np.isfinite(a):
                continue
            for d in range(s + 1, min(s + 13, len(b.c) - 1)):
                if not CS.same_day(b, d, s):
                    break
                if (side < 0 and b.h[d] > ext) or (side > 0 and b.l[d] < ext):
                    break
                mr = c.mr20[d]
                disp = np.isfinite(mr) and CS.rng(b, d) >= p["disp"] * mr
                if side < 0:
                    mss = last_l[d] is not None and b.c[d] < last_l[d] and CS.red(b, d)
                else:
                    mss = last_h[d] is not None and b.c[d] > last_h[d] and CS.green(b, d)
                if not (disp and mss):
                    continue
                for k in (d, d + 1):
                    g = CS.fvgs(b, k)
                    if g is None or g[0] != side:
                        continue
                    exp = int(b.i1[min(k + 24, len(b.c) - 1)])
                    _, glo, ghi = g
                    if side < 0:
                        out.append(CS.sig(b, k, -1, ext + 0.1 * a, "UNICORN", entry_limit=float(glo), expire_k=exp))
                    else:
                        out.append(CS.sig(b, k, 1, ext - 0.1 * a, "UNICORN", entry_limit=float(ghi), expire_k=exp))
                    break
                break
        out.sort(key=lambda x: x.k)
        return out
    return fn, {"tf": 5, "htf": 15, "disp": 1.5, "be": True}


CP_FN = {"CP-22": cp22, "CP-27": cp27}


def yt18(M):
    YS = M.YS

    def fn(m, B, p):
        b = B[p["tf"]]
        ho, hc = YS.I.heikin_ashi(b)
        g = hc > ho
        R, a, e = YS.rsi(b.c, p["rsi_n"]), YS.I.atr(b, 14), p["edge"]
        out = []
        for j in range(20, len(b.c)):
            if not YS.bars_ok_fx(m, b, j) or not np.isfinite(a[j]):
                continue
            if g[j] and not g[j - 1] and R[j] > 50 + e:
                out.append(YS.Signal(int(b.day[j]), int(b.i1[j]), 1, float(b.l[j] - 0.1 * a[j]), "HA_RSI"))
            elif not g[j] and g[j - 1] and R[j] < 50 - e:
                out.append(YS.Signal(int(b.day[j]), int(b.i1[j]), -1, float(b.h[j] + 0.1 * a[j]), "HA_RSI"))
        return out
    return fn, {"tf": 60, "rsi_n": 14, "edge": 0}


BASE_TF = {"RU-04": 30, "TS-04": 15, "DT-01": 60, "TPR-01": 15, "XI-10": 60, "PR-12": 240, "XI-03": 15, "XI-13": 15, "YI-08": 15, "YI-24": 15,
           "CP-22": 5, "CP-27": 5, "YT-18": 60}
RESTS = {"CP-27"}                                # its orders rest at a price: they can fill in any minute, not only after a candle


def tf_of(sig: str) -> int:
    return SIGNALS[sig][0].get("tf", BASE_TF[sig.split("~")[0]])


def replay_premium(sig: str, gold, ym, caches: dict, since_t: int, final: str, risk_pct: float) -> list[dict]:
    """One signal's own paper trades from since_t on, flat before it: layer1.run_book with the strategy's record in the study's table
    swapped for the changed one while it runs. Nothing else of this process sees the change, and no status line is written."""
    import runner as R
    sid, chg = sig.split("~")[0], SIGNALS[sig][0]
    M = mods()
    last_day = str(gold.date[-1])
    live_day = last_day if last_day > final else None
    if sid in YC_FN:
        tab, st = M.YCS.STRATEGIES, M.YCS.STRATEGIES[sid]
        fn, a, base = YC_FN[sid](M)
        p = {**st.params, **base, **chg}
        if fn == "own":
            f0, x0, tf = st.fn, st.exits, p.pop("tf")
            fn = (lambda m, B, q, c: f0(m, Remap(B, a, tf), q, c)) if tf != a else f0
            ex = (lambda m, B, q, c: x0(m, Remap(B, a, tf), q, c)) if tf != a else x0
        else:
            ex = st.exits
        cache = {q: b for q, b in caches.setdefault("yc", {}).items() if isinstance(q, int)}     # bars are shared, indicators are not
        tab[sid] = dataclasses.replace(st, fn=fn, exits=ex, params=p)
        try:
            tr, _rej, _S = M.YCR.run(sid, "XAUUSD", ym, cache, {}, None, since_t, risk_pct)
        finally:
            tab[sid] = st
        caches["yc"].update({q: b for q, b in cache.items() if isinstance(q, int)})
        return R.yc_docs(tr, gold, sid, MARKET, R.is_overnight(sid, MARKET), live_day)
    if sid in CP_FN:
        st, cache = M.CS.STRATEGIES[sid], caches.setdefault("cp", {})
        fn, base = CP_FN[sid](M)
        p = {**base, **chg}
        e = dict(st.exits)
        if not p["be"]:
            e.pop("be_at_frac")
        st = dataclasses.replace(st, fn=fn, params={k: {**q, **p} for k, q in st.params.items()}, exits=e)
        B = R._bars(ym, M.CS.tfs_of(st, "XAUUSD"), cache)
        S = M.CS.signals(st, "XAUUSD", ym, B, cache, None)
        ex, lim, clock = M.CS.exits_for(st), st.limits, st.exit_clock["XAUUSD"]
    else:
        st, cache = M.YS.STRATEGIES[sid], caches.setdefault("yt", {})
        fn, base = yt18(M)
        p = {**base, **chg}
        st = dataclasses.replace(st, fn=fn, variants=tuple(dataclasses.replace(x, sig=p) if x.tag == "S1" else x for x in st.variants))
        st._mk = "XAUUSD"
        v = next(x for x in st.variants if x.tag == "S1")
        B = R._bars(ym, sorted(set(st.tfs) | {p["tf"]}), cache)
        S = st.fn(ym, B, v.sig)
        ex, lim, clock = M.YS.exits_for(st, v, ym, B), st.limits, st.exit_clock["XAUUSD"]
    S = [s for s in S if int(ym.t[min(s.k + 1, len(ym.t) - 1)]) >= since_t]
    if not S:
        return []
    eng, ke = M.YE.Engine(ym), R.live_k_end(ym, M.YE.forced_exit_rows(ym, *clock))
    tr, _rej = M.YE.run_book(eng, S, ex, lim, ke, sid, "S1" if sid == "YT-18" else "V0")
    return R.docs_from(tr, gold, sid, "XAUUSD", R.is_overnight(sid, "XAUUSD"), live_day)


# -- the Strategy Factory strategies: catalogue entries with other numbers, and which bars can hold a setup (delta_bt/opt20_rules.py) -------

CONF = {"volume": lambda v: {"mult": v, "window": 20}, "adx": lambda v: {"min": v}, "ema_trend": lambda v: {"period": v}, "atr_expansion": lambda v: {}}


def sf_entry(base, sig: str):
    """The Factory's catalogue entry with this signal's numbers ("conf" replaces the listed confirmations, None = without it)."""
    chg = SIGNALS[sig][0]
    num = {q: v for q, v in chg.items() if q != "conf"}
    conf = [(n, dict(q)) for n, q in base.confirmations]
    for n, v in chg.get("conf", {}).items():
        old = [i for i, (x, _q) in enumerate(conf) if x == n]
        if v is None:
            conf = [x for x in conf if x[0] != n]
        elif old:
            conf[old[0]] = (n, CONF[n](v))
        else:
            conf.append((n, CONF[n](v)))
    return dataclasses.replace(base, strategy_id=sig, params={**base.params, **num}, confirmations=conf)


def _view(x: np.ndarray, W: int) -> np.ndarray:
    return np.lib.stride_tricks.sliding_window_view(np.ascontiguousarray(x, float), W).T          # [minute of the window, window]


def _sum(v: np.ndarray) -> np.ndarray:
    """Python 3.12's sum() of floats (compensated), row by row."""
    hi, lo = v[0].copy(), np.zeros(v.shape[1])
    for x in v[1:]:
        t = hi + x
        lo += np.where(np.abs(hi) >= np.abs(x), (hi - t) + x, (x - t) + hi)
        hi = t
    return hi + lo


def _ema2(c: np.ndarray, W: int, n: int) -> tuple:
    """indicators.ema(last W closes, n): its last value and the one before it, for every window."""
    v, k = _view(c, W), 2 / (n + 1)
    p = q = _sum(v[:n]) / n
    for x in v[n:]:
        q, p = p, x * k + p * (1 - k)
    return p, q


def _tr(h, l, c, W: int) -> np.ndarray:
    H, Lo, C = _view(h, W), _view(l, W), _view(c, W)
    return np.maximum(np.maximum(H[1:] - Lo[1:], np.abs(H[1:] - C[:-1])), np.abs(Lo[1:] - C[:-1]))


def _atr_last(h, l, c, W: int, n: int) -> np.ndarray:
    t = _tr(h, l, c, W)
    p = _sum(t[:n]) / n
    for x in t[n:]:
        p = (p * (n - 1) + x) / n
    return p


def _st2(h, l, c, W: int, n: int, mult: float) -> tuple:
    """detectors._supertrend's direction on the last bar of every window and on the one before it."""
    t, H, Lo, C = _tr(h, l, c, W), _view(h, W), _view(l, W), _view(c, W)
    a = _sum(t[:n]) / n
    d = prev = np.ones(H.shape[1], np.int8)
    up = dn = None
    for i in range(W):
        if i > n:
            a = (a * (n - 1) + t[i - 1]) / n
        mid = (H[i] + Lo[i]) / 2
        u, w = mid + mult * a, mid - mult * a
        if up is None:
            up, dn = u, w
        else:
            up, dn = np.where(C[i - 1] <= up, np.minimum(u, up), u), np.where(C[i - 1] >= dn, np.maximum(w, dn), w)
        prev, d = d, np.where(C[i] > up, 1, np.where(C[i] < dn, -1, d)).astype(np.int8)
    return d, prev


def _psar2(h, l, W: int, step: float, top: float) -> tuple:
    """indicators.psar's direction on the last bar of every window and on the one before it."""
    H, Lo = _view(h, W), _view(l, W)
    n = H.shape[1]
    rise, sar, ep, af = np.ones(n, bool), Lo[0].copy(), H[0].copy(), np.full(n, step)
    prev = rise
    for i in range(1, W):
        prev = rise
        s = sar + af * (ep - sar)
        j = i - 2 if i >= 2 else i - 1
        s = np.where(rise, np.minimum(np.minimum(s, Lo[i - 1]), Lo[j]), np.maximum(np.maximum(s, H[i - 1]), H[j]))
        flip = np.where(rise, Lo[i] < s, H[i] > s)
        more = ~flip & np.where(rise, H[i] > ep, Lo[i] < ep)
        ext = np.where(rise, H[i], Lo[i])                               # the new extreme of a running trend
        sar = np.where(flip, ep, s)
        ep = np.where(flip, np.where(rise, Lo[i], H[i]), np.where(more, ext, ep))
        af = np.where(flip, step, np.where(more, np.minimum(af + step, top), af))
        rise = rise ^ flip
    return rise, prev


def setup_bars(st, B: dict, W: int) -> np.ndarray:
    """The bars on which the strategy's detector can fire, from the same windows of W closed bars it is shown (a superset:
    the ties within a hair are kept, and the Factory's own evaluate() then decides)."""
    h, l, c, n = B["h"], B["l"], B["c"], len(B["c"])
    p, eps = st.params, 1e-6
    out = np.zeros(n, bool)
    if n < W:
        return out
    i = np.arange(W - 1, n)
    if st.detector == "donchian_fast":
        k = p.get("period", 20)
        hh, ll = _view(h, k).max(axis=0), _view(l, k).min(axis=0)            # window ending at bar k-1+x
        at = i - 2 - (k - 1)
        out[i] = (c[i] > hh[at]) | (c[i] < ll[at])
    elif st.detector == "keltner_break":
        k, mu = p.get("period", 20), p.get("mult", 2.0)
        mid, a = _ema2(c, W, k)[0], _atr_last(h, l, c, W, k)
        out[i] = np.abs(c[i] - mid) > mu * a - eps
    elif st.detector == "inside_bar":
        rg = h - l
        ins = (h[i - 1] <= h[i - 2]) & (l[i - 1] >= l[i - 2]) & (rg[i - 2] > 0) & (rg[i - 1] <= rg[i - 2] * p.get("max_inside", 0.7))
        out[i] = ins & ((c[i] > h[i - 2]) | (c[i] < l[i - 2]))
    elif st.detector == "ema_cross":
        (f1, f2), (s1, s2) = _ema2(c, W, p["fast"]), _ema2(c, W, p["slow"])
        out[i] = ((f2 <= s2 + eps) & (f1 > s1 - eps)) | ((f2 >= s2 - eps) & (f1 < s1 + eps))
    elif st.detector == "supertrend_flip":
        d, e = _st2(h, l, c, W, p["period"], p["mult"])
        out[i] = d != e
    elif st.detector == "psar_flip":
        d, e = _psar2(h, l, W, p["step"], p["max_step"])
        out[i] = d != e
    else:
        raise ValueError(st.detector)
    return out


# -- each signal's paper trades: what is kept, what is worked out again ------------------------------------------------------------------

KEYS = ("side", "entry_t", "entry", "stop", "target", "exit_t", "reason", "r", "pid")
_pack = lambda ps: [[p[k] for k in KEYS] for p in ps]                                # noqa: E731
_unpack = lambda rows: [dict(zip(KEYS, r)) for r in rows]                            # noqa: E731


def _papers(docs: list[dict]) -> list[dict]:
    """Ledger documents of the desk's own code as the paper trades the study read."""
    good = lambda x: float(x) if x is not None and float(x) > 0 else None              # noqa: E731
    out = [{"side": int(d["side"]), "entry_t": int(d["entry_t"]), "entry": float(d["entry"]), "stop": good(d.get("stop")),
            "target": good(d.get("target")), "exit_t": None if d["open"] else int(d["exit_t"]), "reason": "open" if d["open"] else str(d["reason"]),
            "r": None if d["open"] or d.get("r_net") is None else float(d["r_net"]), "pid": d["_id"]} for d in docs]
    return sorted(out, key=lambda p: (p["entry_t"], p["side"], p["pid"]))


def _factory_papers(sid: str, ps: list[dict], m, b: dict) -> list[dict]:
    """The Factory's paper trades with their result in stop distances (sf_layer1.close). A stop-out is called "stop" here: in this
    study it frees a copy whose stop or target was changed, as a premium strategy's does."""
    out = []
    for p in ps:
        s, e, x = p["side"], p["entry"], None
        if p["exit_t"] is not None:
            if p["reason"] == "max_hold":
                x = float(m.o[CV._row(m, p["exit_t"])]) - s * CV.HALF
            elif p["reason"] == "target":
                x = p["_target"]
            else:
                o = float(b["o"][int(np.searchsorted(b["end"], p["exit_t"] - GV.SEEN_S))])
                x = o if s * (o - p["_stop"]) < 0 else p["_stop"]
        risk = max(abs(e - p["_stop"]), CV.TICK)
        out.append({"side": s, "entry_t": p["entry_t"], "entry": e, "stop": p["stop"], "target": p["target"], "exit_t": p["exit_t"],
                    "reason": "stop" if p["reason"] == "stoploss" else p["reason"],
                    "r": None if x is None else (s * (x - e) - 2 * e * FEE * (1 + GST)) / risk, "pid": p["pid"]})
    return out


def _kept(ps: list[dict], now: int) -> list[dict]:
    """The closed paper trades still needed: those a copy may still follow, and the last ones the results filters read."""
    return [p for i, p in enumerate(ps) if i >= len(ps) - KEEP_N or p["exit_t"] >= now - KEEP_S]


def _move(st: dict, live: list[dict], starts: list[int], shift: int, began) -> list[dict]:
    """Moves a signal's replay on to the last of `starts` at which it was flat (every earlier trade closed before it); `began`: when a
    trade's order was placed. Returns the trades from there on."""
    for t0 in reversed(starts):
        if t0 + shift <= st["from"]:
            break
        old = [p for p in live if began(p) < t0]
        if any(p["exit_t"] is None or p["exit_t"] >= t0 for p in old) or any(began(p) == t0 for p in live):
            continue
        st["closed"] = st["closed"] + old
        st["from"] = t0 + shift
        return [p for p in live if began(p) >= t0]
    return live


class Signals:
    """Every signal's paper trades, from what the last pass kept."""

    def __init__(self, path: Path | None, use=None):
        self.path, self.fresh, self.ran, self.errors = path, False, [], {}
        self.use = set(SIGNALS) if use is None else set(use)
        self.st: dict = {}
        if path is not None and path.exists():
            try:
                d = json.loads(path.read_text())
                self.st = d["sig"] if d.get("v") == STATE_V else {}
            except (ValueError, KeyError):
                self.st = {}
        with np.load(SEED, allow_pickle=False) as z:
            r = z["results"]
            for i, s in enumerate(z["signals"].tolist()):
                if s in self.use and s not in self.st:
                    self.st[s] = {"from": FROM[s], "bar": 0, "closed": [], "live": [], "before": r[r[:, 0] == i][:, 1:].tolist()}
        for s in self.use:
            self.st.setdefault(s, {"from": FROM[s], "bar": 0, "closed": [], "live": [], "before": []})

    def save(self) -> None:
        if self.path is None or not self.fresh:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"v": STATE_V, "sig": self.st}, separators=(",", ":")))
        tmp.replace(self.path)

    def _set(self, sig: str, live: list[dict], bar: int, now: int) -> None:
        st = self.st[sig]
        st["closed"] = _pack(_kept(_unpack(st["closed"]) if st["closed"] and isinstance(st["closed"][0], list) else st["closed"], now))
        st["live"], st["bar"] = _pack(live), int(bar)
        self.fresh = True
        self.ran.append(sig)

    def trades(self, sig: str) -> list[dict]:
        """The paper trades in order, each with its place in its UTC day and what the results filters read (versions.paper_features)."""
        st = self.st[sig]
        ps = sorted(_unpack(st["closed"]) + _unpack(st["live"]), key=lambda p: (p["entry_t"], p["side"], p["pid"]))
        GV._numbered(ps)
        done = sorted([(x, r) for x, r in st["before"]] + [(p["exit_t"], p["r"] or 0.0) for p in ps if p["exit_t"] is not None], key=lambda x: x[0])
        xt, r = np.array([x for x, _ in done], float), np.array([x for _, x in done], float)
        cs = np.concatenate([[0.0], np.cumsum(r)])
        for p in ps:
            j = int(np.searchsorted(xt, p["entry_t"], side="left"))                   # closed strictly before the entry
            p["loss1"] = j >= 1 and r[j - 1] < 0
            p["loss2"] = p["loss1"] and j >= 2 and r[j - 2] < 0
            for n in (10, 30):
                p[f"eq{n}"] = (cs[j] - cs[j - n]) / n if j >= n else math.nan
        return ps

    # the Factory's strategies: worked out once a closed bar

    def factory(self, m) -> None:
        now, B = int(m.t[-1]), {}
        cat = regime_of = evaluate = None
        for sig in (s for s in SF_SIGS + CCI_SIGS if s in self.use):
            sid, st = sig.split("~")[0], self.st[sig]
            tf = SF_TF[sid]
            try:
                if tf not in B:
                    B[tf] = GV.bars(m, tf)
                b, W, sec = B[tf], GV.WINDOW[tf], GV.TF_S[tf]
                z = int(np.searchsorted(b["end"], now - GV.SEEN_S, side="right"))       # closed, and their entry minute is here
                bar = int(b["end"][z - 1])
                if bar <= st["bar"]:
                    continue
                if sid == "SF0451":
                    live = CV.paper_trades(SIGNALS[sig][0]["cci"], m, st["from"])
                else:
                    if cat is None:
                        cat, regime_of, evaluate = GV.factory()
                        from app.services.strategy_factory.primitives import RegimeState
                        any_regime = RegimeState(primary="unknown")
                    e = sf_entry(cat[sid], sig)
                    found = {int(k): tuple(v) for k, v in st.get("sig", {}).items()}
                    a = int(np.searchsorted(b["end"], max(st["bar"] + 1, st["from"]), side="left"))
                    lo = max(0, a - W + 1)
                    can = setup_bars(e, {k: b[k][lo:z] for k in ("h", "l", "c")}, W)
                    for i in (np.flatnonzero(can) + lo).tolist():
                        if i < a or i + 1 < W:
                            continue
                        close_t, sl, htf = int(b["end"][i]), GV._objs(b, i - W + 1, i + 1), None
                        if e.htf:
                            if e.htf not in B:
                                B[e.htf] = GV.bars(m, e.htf)
                            j = int(np.searchsorted(B[e.htf]["end"], close_t, side="right"))
                            htf = GV._objs(B[e.htf], j - GV.HTF_LIMIT, j)
                        try:
                            g, _ = evaluate(e, sl, MARKET, "DELTA", htf, regime_of(sl) if e.regimes else any_regime)
                        except Exception:  # noqa: BLE001 - as the tab: one error costs one signal
                            g = None
                        if g is not None:
                            found[close_t] = (1 if g.side == "BUY" else -1, float(g.stop), float(g.target))
                    live = GV.factory_trades(sid, found, m, {k: x[:z] for k, x in b.items()}, st["from"])
                live = _factory_papers(sid, live, m, b)
                began = lambda p, q=sec: int(p["pid"].split("|")[2]) + q               # noqa: E731 - the close of its signal bar
                st["closed"] = _unpack(st["closed"])
                first = st["from"] // DAY * DAY
                live = _move(st, live, [t for t in range(first, now - QUIET_DAYS * DAY, DAY)], 0, began)
                if sid != "SF0451":
                    st["sig"] = {str(k): v for k, v in sorted(found.items()) if k >= st["from"]}
                self._set(sig, live, bar, now)
            except Exception as exc:  # noqa: BLE001 - one signal's fault stops its own versions only
                log.exception("%s", sig)
                self.errors[sig] = f"{type(exc).__name__}: {exc}"[:200]
                if st["closed"] and isinstance(st["closed"][0], dict):
                    st["closed"] = _pack(st["closed"])

    # the premium strategies: replayed when a candle has closed, a trade is open or an order rests

    def premium(self, gold, ym, final: str, risk_pct: float) -> None:
        M, caches, now = mods(), {"yc": {}}, int(gold.t[-1])
        n, ends = len(ym.t), {}
        for sig in (s for s in PREM_SIGS if s in self.use):
            sid, st, tf = sig.split("~")[0], self.st[sig], tf_of(sig)
            try:
                if (sid == "PR-12", tf) not in ends:
                    if sid == "PR-12":
                        b = M.YCC.utc_bars(ym, tf)
                    else:
                        b = caches["yc"].setdefault(tf, M.BM.bars(ym, tf))
                    z = int(np.searchsorted(b.i1, n - 1, side="left"))                 # candles with a later minute here
                    ends[(sid == "PR-12", tf)] = int(ym.t[int(b.i1[z - 1])]) if z else 0
                bar = ends[(sid == "PR-12", tf)]
                if bar <= st["bar"] and sid not in RESTS and not any(r[KEYS.index("exit_t")] is None for r in st["live"]):
                    continue
                live = _papers(replay_premium(sig, gold, ym, caches, st["from"], final, risk_pct))
                st["closed"] = _unpack(st["closed"])
                if sid == "PR-12":                                                     # a ladder ends where the next one starts
                    core = sorted({p["entry_t"] for p in live if p["entry_t"] in {q["exit_t"] for q in live if q["reason"] == "flip"}})
                    for t0 in reversed([t for t in core if st["from"] < t <= now - QUIET_DAYS * DAY]):
                        old = [p for p in live if p["entry_t"] < t0]
                        if all(p["exit_t"] is not None and p["exit_t"] <= t0 for p in old):
                            st["closed"], st["from"] = st["closed"] + old, t0
                            live = [p for p in live if p["entry_t"] >= t0]
                            break
                else:
                    days = gold.t[gold.d0]
                    live = _move(st, live, [int(t) for t in days[days <= now - QUIET_DAYS * DAY]], 1, lambda p: p["entry_t"])
                self._set(sig, live, bar, now)
            except Exception as exc:  # noqa: BLE001
                log.exception("%s", sig)
                self.errors[sig] = f"{type(exc).__name__}: {exc}"[:200]
                if st["closed"] and isinstance(st["closed"][0], dict):
                    st["closed"] = _pack(st["closed"])


# -- the entry filters: the last CLOSED hour, 4 hours and UTC day (versions.market_features, versions2.features2, opt20.fmask) --------------

class Hours:
    """The filters' numbers over every hour: the seed's hours before the desk's minutes, then the minutes."""

    def __init__(self, m):
        g = pd.DataFrame({"k": m.t // HOUR * HOUR, "h": m.h, "l": m.l, "c": m.c}).groupby("k", sort=True)
        h = pd.DataFrame({"h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()})
        with np.load(SEED, allow_pickle=False) as z:
            old = pd.DataFrame({k: z[f"hour_{k}"] for k in ("h", "l", "c")}, index=z["hour_t"])
        h = pd.concat([old[old.index < h.index[0]], h])
        hi, lo, cl = h["h"], h["l"], h["c"]
        ew = lambda s, n: s.ewm(span=n, adjust=False).mean().where(np.arange(len(s)) >= n)                # noqa: E731
        tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
        d = cl.diff()
        up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        with np.errstate(invalid="ignore", divide="ignore"):
            rsi = 100 - 100 / (1 + up / dn)
        rsi.iloc[:14] = np.nan
        roll = atr.rolling(720, min_periods=240)
        self.h1 = self._arr({"c": cl, "atr": atr, "med": roll.median(), "q33": roll.quantile(1 / 3), "q67": roll.quantile(2 / 3), "rsi": rsi,
                             "e20": ew(cl, 20), "e50": ew(cl, 50), "e200": ew(cl, 200), "c24": cl.shift(24),
                             "h24": hi.rolling(24, min_periods=24).max(), "l24": lo.rolling(24, min_periods=24).min()}, cl.index)
        c4 = cl.groupby(cl.index // (4 * HOUR) * (4 * HOUR)).last()
        self.h4 = self._arr({"c": c4, "e50": ew(c4, 50), "e200": ew(c4, 200)}, c4.index)
        cd = cl.groupby(cl.index // DAY * DAY).last()
        self.d1 = self._arr({"c": cd, "s20": cd.rolling(20, min_periods=20).mean(), "s50": cd.rolling(50, min_periods=50).mean()}, cd.index)

    @staticmethod
    def _arr(cols: dict, index) -> dict:
        return {"t": index.to_numpy(np.int64), **{k: v.to_numpy(float) for k, v in cols.items()}}

    def at(self, t: int) -> dict:
        """Every number at the entry minute t (NaN where its history is too short)."""
        out = {}
        for tag, A, sec in (("", self.h1, HOUR), ("4", self.h4, 4 * HOUR), ("d", self.d1, DAY)):
            i = int(np.searchsorted(A["t"], t - sec, side="right")) - 1
            out.update({k + tag: float(v[i]) if i >= 0 else math.nan for k, v in A.items() if k != "t"})
        return out


WHY = {"atr": "gold was not moving enough (1-hour ATR 14 against its 30-day median)", "rsi": "the 1-hour RSI 14 was outside its band",
       "F01": "this version only sells", "F02": "outside its hours", "F04": "no entries on that UTC weekday",
       "F05": "the 1-hour EMA 200 trend was not on its side", "F06": "the 4-hour EMA 50 trend was not on its side",
       "F07": "the daily trend (20-day average) was not on its side", "F08": "gold was moving more than usual (1-hour ATR 14 over its 30-day median)",
       "F09": "price's distance from the 1-hour EMA 20 was not right", "F10": "price was not in the right third of the last 24 hours' range",
       "F12": "its stop was too near", "F13": "not among the first signals of the UTC day", "F14": "after losing paper trades",
       "F15": "its last paper trades together lost", "N01": "the 1-hour EMA 50 trend was not on its side",
       "N02": "the 4-hour EMA 200 trend was not on its side", "N03": "the daily trend (50-day average) was not on its side",
       "N04": "the 1-hour RSI 14 was not on the trade's side of 50", "N06": "the last 24 hours' move was the other way",
       "N07": "the last 24 hours' move was the same way", "N08": "gold was not moving its usual amount",
       "N13": "price was not in the middle third of the last 24 hours' range"}


def allowed(x: str, p: dict, f: dict) -> bool:
    """One entry filter of versions.masks / versions2.masks2. A number that is missing refuses, as there."""
    k, v = x.split("|")
    s, h = p["side"], p["entry_t"] % DAY // HOUR
    if k == "F01":
        return s > 0 if v == "long" else s < 0
    if k == "F02":
        return int(v[1:3]) <= h < int(v[4:6])
    if k == "F04":
        return (p["entry_t"] // DAY + 3) % 7 != DAYS.index(v[5:])
    if k in ("F05", "F06", "F07", "N01", "N02", "N03"):
        a, b = {"F05": ("c", "e200"), "F06": ("c4", "e504"), "F07": ("cd", "s20d"), "N01": ("c", "e50"), "N02": ("c4", "e2004"), "N03": ("cd", "s50d")}[k]
        gap = s * (f[a] - f[b])
        return gap < 0 if v == "against" else gap > 0
    if k == "F08":
        return f["atr"] > f["med"] if v == "high" else f["atr"] < f["med"]
    if k == "F09":
        far = abs(f["c"] - f["e20"]) / f["atr"]
        return far > 1.0 if v == "far" else far <= 1.0
    if k in ("F10", "N13"):
        w = f["h24"] - f["l24"]
        pos = (f["c"] - f["l24"]) / w if w else math.nan
        if k == "N13":
            return 1 / 3 < pos < 2 / 3
        return pos >= 2 / 3 if (s > 0) == (v == "breakout") else pos <= 1 / 3
    if k == "F12":
        return p["stop"] is not None and abs(p["entry"] - p["stop"]) / p["entry"] * 1e4 >= STOP_BP[int(v[3:]) - 1]
    if k == "F13":
        return p["nday"] < int(v[5:])
    if k == "F14":
        return not p["loss1" if v == "after1" else "loss2"]
    if k == "F15":
        return not p[v] <= 0                                                          # too few closed trades yet: taken
    if k == "N04":
        return f["rsi"] > 50 if s > 0 else f["rsi"] < 50
    if k in ("N06", "N07"):
        gap = s * (f["c"] - f["c24"])
        return gap > 0 if k == "N06" else gap < 0
    if k == "N08":
        return f["q33"] <= f["atr"] <= f["q67"]
    raise ValueError(x)


def refused(v: Version, p: dict, f: dict) -> str | None:
    """Why this version leaves the paper trade out, or None."""
    if v.atr_x and not f["atr"] / f["med"] > v.atr_x:
        return "atr"
    if v.rsi != (0, 100) and not v.rsi[0] <= f["rsi"] <= v.rsi[1]:
        return "rsi"
    return next((x.split("|")[0] for x in v.filters if not allowed(x, p, f)), None)


# -- the books ------------------------------------------------------------------------------------------------------------------------------

class Pass:
    """One pass: the market once, every signal's paper trades, then one book after another."""

    def __init__(self, m, fund: tuple, sig: Signals, start_t: int):
        self.m, self.fund, self.sig, self.start_t = m, fund, sig, start_t
        self.hours, self.papers, self.at, self.copies = Hours(m), {}, {}, {}

    def since(self, start_t: int) -> "Pass":
        """This pass for books that start at another minute: the market, the filters' numbers and the priced copies are shared."""
        p = object.__new__(Pass)
        p.__dict__.update(self.__dict__)
        p.start_t, p.papers = start_t, {}
        return p

    def signal(self, s: str) -> list[dict]:
        if s in self.sig.errors:
            raise RuntimeError(f"{s}: {self.sig.errors[s]}")
        if s not in self.papers:
            self.papers[s] = [p for p in self.sig.trades(s) if p["entry_t"] >= self.start_t]
        return self.papers[s]

    def run(self, v: Version, have: dict, late: float) -> tuple[list[dict], dict]:
        """(ledger documents, the latest signal's fate for the page). `have`: {the book's recorded trades: sealed?}. A sealed trade is left as
        it is; a trade the desk has not recorded yet is taken only on fresh minutes (entered at `late` or after)."""
        ps, ex, out, why = self.signal(v.sig), dict(v.exits), [], None
        for i, p in enumerate(ps):
            last, _id = i == len(ps) - 1, "|".join([v.id, MARKET, *p["pid"].split("|")[-2:]])
            if have.get(_id):
                continue
            if _id not in have and not last and p["exit_t"] is not None and p["entry_t"] + max(HORIZON[v.sig], p["exit_t"] - p["entry_t"]) + HOUR < late:
                continue                                                               # over long ago: it could not be entered now
            f = self.at.setdefault(p["entry_t"], None) or self.at.__setitem__(p["entry_t"], self.hours.at(p["entry_t"])) or self.at[p["entry_t"]]
            no = refused(v, p, f)
            if no is not None:
                why = WHY[no] if last else why
                continue
            k = (v.sig, v.exits, p["pid"])
            if k not in self.copies:                                                   # several versions share a signal and its exits
                self.copies[k] = GV.copy_trade(p, ex, HORIZON[v.sig], GV.LAG["SF" if is_sf(v.sig) else "premium"], self.m, self.fund)
            c, wait = self.copies[k]
            if c is None:
                why = wait if last else why
                continue
            if _id in have or c["entry_t"] >= late:
                out.append(self.doc(v, _id, c))
        if not ps:
            return out, {}
        today = int(self.m.t[-1]) // DAY
        day = [p["entry_t"] // DAY for p in ps]
        return out, {"last_t": ps[-1]["entry_t"], "taken": why is None, "why": why, "today": day[-1] == today, "n_today": sum(d == today for d in day)}

    def doc(self, v: Version, _id: str, c: dict) -> dict:
        """A ledger document, per ounce, keyed by the PAPER trade it copies."""
        num = lambda x: None if x is None or not math.isfinite(x) else round(float(x), 6)       # noqa: E731
        day = lambda t: datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()         # noqa: E731
        return {"_id": _id, "acct": v.id, "book": f"{v.id}|{MARKET}", "mkt": MARKET, "sym": MARKET, "variant": v.vid,
                "setup": "buy" if c["side"] > 0 else "sell", "side": int(c["side"]), "date": day(c["entry_t"]), "entry_t": int(c["entry_t"]),
                "exit_t": None if c["open"] else int(c["exit_t"]), "exit_date": day(c["mark_t"]), "entry": num(c["entry"]), "stop": num(c["stop"]),
                "target": num(c["target"]), "exit": num(c["exit"]), "reason": c["reason"], "unit": num(c["unit"]), "r_net": num(c["net"] / c["unit"]),
                "r_gross": num(c["gross"] / c["unit"]), "cost_r": num((c["gross"] - c["net"]) / c["unit"]), "open": bool(c["open"]),
                "last": num(self.m.c[-1]), "rank": None}


def first_day(sig: Signals) -> date:
    """The first day of minutes the premium replays need."""
    t = min(sig.st[s]["from"] for s in PREM_SIGS if s in sig.use)
    return datetime.fromtimestamp(t, timezone.utc).date() - timedelta(days=WARM_DAYS)


def open_pass(m, fund: tuple, feeds, path: Path | None, start_t: int, risk_pct: float, use=None) -> Pass:
    """Every signal brought up to the last minute and kept, ready to run the books. `feeds`: the desk's feeds module."""
    import research as RS
    sig = Signals(path, use)
    sig.factory(m)
    if any(s in sig.use for s in PREM_SIGS):
        gold = feeds.gold_market(first_day(sig))
        if gold is not None:
            sig.premium(gold, RS.YM._as_mkt(gold, "XAUUSD", "XAUUSD", feeds.yt_cost("XAUUSD")), feeds.global_final_day("XAUUSD"), risk_pct)
    sig.save()
    return Pass(m, fund, sig, start_t)
