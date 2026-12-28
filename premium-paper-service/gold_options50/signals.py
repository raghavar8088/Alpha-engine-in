"""When the fifty gold option buyers want to buy: every entry rule on Delta's own gold minutes (XAUTUSD), as the study worked them out.

Eleven rules feed the fifty accounts:
  seven earlier strategies of this desk (SB-06, TS-04 on 30-minute and 1-hour candles, YI-22, XP-01, TL-02, BB-10): their paper trades, worked out by
  the desk's own code (gold_tuned.replay_premium, runner.run_bb). A paper trade's entry is the signal, and its stop gives the signal's own distance;
  the two breakout strategies of the futures list (FS07, FS08), by gold_futures.s7 and s8;
  two chart rules: G30, the break of the range that gold makes in the first minutes of its day, and G03, a pullback to a fast average in the trend of a slow one.

Gold's day runs from 18:00 to 17:00 New York (04:30 to 03:30 IST in winter). A signal belongs to the minute that begins when it is known."""

from __future__ import annotations

import importlib.util
import logging
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import gold_futures as GF
import high_grade_gold as HG

log = logging.getLogger("gold_options50")
MINUTES = 1380                                                        # a full gold day
FIRST, LAST = 5, 1370                                                 # the minutes of a gold day in which options are traded
CANDLES = (3, 5, 10, 15, 30, 60, 120, 240, 1380)

# the earlier strategies: {signal: (its own numbers that change, candle in minutes)}; every replay begins flat at FLAT, a moment the study's was flat
FLAT = "2026-12-10T22:00:01"
EARLIER = {"SB-06": ({}, 5), "XP-01": ({}, 5), "YI-22": ({}, 60), "TS-04~30m": ({"tf": 30}, 15), "TS-04~1h": ({"tf": 60}, 15), "TL-02": ({}, 15)}
FS07 = dict(zip("T ln al th sk sv tk tv bk bv sd tf".split(), (1440, 15, 25, 45, 1, 5, 1, 30, 1, 5, 0, 0)))
FS08 = dict(zip("N buf w0 w1 xm sl tp be sd tf vf wf".split(), (4, 0, 0, 1375, 1375, .5, 1.5, .5, 0, 0, 0, 0)))
FS07_FLAT = date(2026, 11, 26)                                        # the 15-day breakout may hold for weeks: flat since the day before in the study

WEEK = ("", 0, 1, 2, 3, 4, (0, 1, 2), (2, 3, 4), (1, 2, 3), (0, 4), (0, 1), (3, 4))          # a number: not on that weekday
# hours in which a part may buy: Indian minutes of the day (over 1440 after midnight), "not": outside them, "ny": New York hours
HOURS = (None, (330, 690), (540, 900), (750, 1050), (750, 1410), (1020, 1260), (1080, 1410), (1140, 1320), (1110, 1230), (1290, 1560), (780, 960),
         ("not", 1050, 1230), ("ny", 480, 720), ("ny", 570, 690), (330, 1050), (200, 1260), *(("ny", a * 60, b * 60) for a, b in (
             (18, 2), (2, 8), (8, 12), (12, 17), (2, 12), (8, 17), (18, 8), (12, 2), (3, 11))))


def in_hours(k: int, minute: int, ist0: int) -> bool:
    """minute: of the gold day; ist0: the Indian minute of the day at which the gold day began."""
    x = HOURS[k]
    if x is None:
        return True
    if x[0] == "ny":
        t, a, b = (minute + 1080) % 1440, x[1], x[2]
        return a <= t < b if a < b else t >= a or t < b
    ist = ist0 + minute
    return not x[1] <= ist < x[2] if x[0] == "not" else x[0] <= ist < x[1]


# -- gold's minutes, day by day --------------------------------------------------------------------------------------------------------------

class Gold:
    """The days of `days` as full minute grids (a minute without a trade repeats the last price) on top of the desk's daily numbers (HG.Market)."""

    def __init__(self, M: HG.Market, days: list[int]):
        """days: places in M.D, one after the other."""
        self.M, self.days, self.k = M, days, {d: i for i, d in enumerate(days)}
        s = np.repeat(M.D[M.bD[M.n0:]], M.b - M.a) if len(M.a) else np.empty(0, np.int64)
        o, h, l, c = [], [], [], []
        self.t0, self.ist0, self.end = [], [], []
        for i, d in enumerate(days):
            x = int(M.D[d])
            a, b = np.searchsorted(s, [x, x + 1])
            t0 = day_start(x)
            m = (M.t[a:b] - t0) // 60
            prev = float(M.bC[int(np.searchsorted(M.bD, d)) - 1])
            q = np.full(MINUTES, np.nan)
            q[m] = M.c[a:b]
            ix = np.where(np.isnan(q), -1, np.arange(MINUTES))
            np.maximum.accumulate(ix, out=ix)
            q = np.where(ix >= 0, q[ix], prev)
            p = np.r_[prev, q[:-1]]
            oo, hh, ll = p.copy(), p.copy(), p.copy()
            oo[m], hh[m], ll[m] = M.o[a:b], M.h[a:b], M.l[a:b]
            o.append(oo), h.append(hh), l.append(ll), c.append(q)
            self.t0.append(t0)
            self.ist0.append((t0 + 19800) % 86400 // 60)
            self.end.append(min(LAST, int(M.end[d]) - 10))
        self.o, self.h, self.l, self.c = (np.concatenate(x) if x else np.empty(0) for x in (o, h, l, c))
        self.known = self.begun(M.last_t)                              # everything before the minute after the last stored one has happened

    def begun(self, t: float) -> int:
        """How many minutes of these days have begun by t."""
        k = 0
        for i, a in enumerate(self.t0):
            if t >= a:
                k = i * MINUTES + min(MINUTES, int(t - a) // 60 + 1)
        return k

    def unix(self, g: int) -> int:
        """The time at which minute g (day in `days` x 1380 + minute of the day) begins."""
        return self.t0[g // MINUTES] + g % MINUTES * 60

    def place(self, t: float) -> int | None:
        """The first minute that begins at or after t, or None outside gold's days."""
        for i, a in enumerate(self.t0):
            if a <= t < a + MINUTES * 60:
                return i * MINUTES + math.ceil((t - a) / 60)
        return None


def day_start(x: int) -> int:
    """18:00 New York on the evening before day x (days since 1970), in UTC seconds."""
    d = date(1970, 1, 1) + timedelta(days=x)
    return x * 86400 - 6 * 3600 - int(datetime(d.year, d.month, d.day, tzinfo=HG.ZoneInfo("America/New_York")).utcoffset().total_seconds())


# -- the two chart rules --------------------------------------------------------------------------------------------------------------------

def opening_range(G: Gold, candle: int, a: float, b: float, c: float, w: float) -> list:
    """G30: the first close beyond the range of b minutes from hour a on (after 18:00 New York), c day ranges further, within w hours."""
    tf, A, out = CANDLES[candle], int(a * 60), []
    Z = A + int(b)
    for i, d in enumerate(G.days):
        z = i * MINUTES
        if G.known < z + Z:
            continue
        hi, lo, q = G.h[z + A:z + Z].max(), G.l[z + A:z + Z].min(), c * G.M.atr[d - 1]
        for e in range((Z // tf + 1) * tf, min(int(Z + 60 * w), MINUTES) + 1, tf):          # the candle that ends at minute e
            if z + e > G.known:
                break
            C = G.c[z + e - 1]
            s = 1 if C > hi + q else -1 if C < lo - q else 0
            if s:
                L, H = G.l[z + e - tf:z + e].min(), G.h[z + e - tf:z + e].max()
                out.append((z + e, s, (C - L) / C if s > 0 else (H - C) / C))
                break
    return out


def pullback(G: Gold, candle: int, a: float, b: float, c: float) -> list:
    """G03: price comes back to average a in the trend of average b and turns; c 1: it closes beyond the last candle after a touch within three."""
    M, tf = G.M, {5: 1, 6: 2, 7: 3}[candle]                                                  # HG's 1, 2 and 4-hour candles, from its history on
    x = M.candles(tf)
    n, O, H, L, C = HG.TFM[tf], *(x[k].to_numpy(float) for k in "OHLC")
    f, g, out = HG.ema(x.C, int(a)).to_numpy(), HG.ema(x.C, int(b)).to_numpy(), []
    key = np.unique((M.bD * 10000 + M.bM // n * n))                                          # a candle's day and first minute
    for i in range(int(b) + 3, len(C)):
        d, end = int(key[i]) // 10000, min(int(key[i]) % 10000 + n, MINUTES)
        if d + 1 not in G.k and d not in G.k:
            continue
        s = 0
        if f[i] > g[i] and C[i] > g[i]:
            s = int(L[i] <= f[i] < C[i] and C[i] > O[i]) if c == 0 else int(min(L[i], L[i - 1], L[i - 2]) <= f[i] and C[i] > H[i - 1])
        elif f[i] < g[i] and C[i] < g[i]:
            s = -int(H[i] >= f[i] > C[i] and C[i] < O[i]) if c == 0 else -int(max(H[i], H[i - 1], H[i - 2]) >= f[i] and C[i] < L[i - 1])
        if s:
            day, e = (d, end) if end < MINUTES else (d + 1, 0)                              # after a day's last candle: the next day's first minute
            e = G.k[day] * MINUTES + e if day in G.k else None
            if e is not None and e <= G.known:
                out.append((e, s, (C[i] - L[i]) / C[i] if s > 0 else (H[i] - C[i]) / C[i]))
    return out


# -- the earlier strategies' paper trades ----------------------------------------------------------------------------------------------------

def tuned():
    """A second, separate copy of gold_tuned.py that works on this file's signals (as high_grade_gold.tuned does)."""
    name = "gold_options50_tuned"
    if name in sys.modules:
        return sys.modules[name]
    import gold_tuned as GT
    spec = importlib.util.spec_from_file_location(name, GT.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules[name] = X
    spec.loader.exec_module(X)
    X.SIGNALS = {s: (v[0], 0.0, FLAT) for s, v in EARLIER.items()}
    X.FROM, X.HORIZON = {s: X._u(FLAT) for s in EARLIER}, {s: 0.0 for s in EARLIER}
    X.SF_SIGS, X.CCI_SIGS, X.PREM_SIGS = (), (), tuple(EARLIER)
    X.YC_FN, X.BASE_TF = dict(X.YC_FN), dict(X.BASE_TF)
    for s, v in EARLIER.items():
        sid = s.split("~")[0]
        if sid not in X.YC_FN and sid not in X.CP_FN:
            X.YC_FN[sid], X.BASE_TF[sid] = X.proxy(v[1]), v[1]
    return X


def earlier(feeds, folder: Path, risk_pct: float) -> tuple[dict, dict]:
    """({signal: [(entry time, side, distance to its stop)]}, {signal: its error})."""
    import research as RS
    import runner as R
    X = tuned()
    sig = X.Signals(folder / "signals.json")
    gold = feeds.gold_market(X.first_day(sig))
    sig.premium(gold, RS.YM._as_mkt(gold, "XAUUSD", "XAUUSD", feeds.yt_cost("XAUUSD")), feeds.global_final_day("XAUUSD"), risk_pct)
    sig.save()
    far = lambda ep, st: abs(ep - st) / ep if st is not None and math.isfinite(st) else 0.0                      # noqa: E731
    out = {s: [(p["entry_t"], p["side"], far(p["entry"], p["stop"])) for p in sig.trades(s)] for s in EARLIER}
    errors = dict(sig.errors)
    try:                                                              # one trade a day at most, never overnight: the last weeks are enough
        g = feeds.gold_market(datetime.fromtimestamp(int(gold.t[-1]), timezone.utc).date() - timedelta(days=25))
        tr, _ = R.run_bb("BB-10", "V0", g, {})
        out["BB-10"] = [(int(g.t[t.entry_k]), int(t.side), far(float(t.entry), t.stop)) for t in tr]
    except Exception as exc:  # noqa: BLE001 - one signal's fault stops only the parts that use it
        log.exception("BB-10")
        out["BB-10"], errors["BB-10"] = [], str(exc)[:200]
    return out, errors


def breakouts(cols: tuple, since: int) -> dict:
    """FS07 and FS08 on every stored minute since October (inside gold's own days). since: the first day (since 1970) that is asked about."""
    m = GF.Market(*cols, GF.seed(), rest=False)
    a = GF.s7(m, FS07, max(int(np.searchsorted(m.D, (FS07_FLAT - date(1970, 1, 1)).days)), m.W))
    b = GF.s8(m, FS08, max(int(np.searchsorted(m.D, since)), m.W))
    return {"FS07": [(int(m.t[x["i"]]), x["side"], 0.0) for x in a], "FS08": [(int(m.t[x["i"]]), x["side"], 0.0) for x in b]}


# -- what a part may do with them -------------------------------------------------------------------------------------------------------------

class Rules:
    """Every rule's signals on the days of G: [(minute, side, distance)], and the filters of a part."""

    def __init__(self, G: Gold, given: dict):
        self.G, self.memo = G, {}
        for s, x in given.items():
            got = [(G.place(t), sd, far) for t, sd, far in x]
            self.memo[s] = sorted((e, sd, far) for e, sd, far in got if e is not None)

    def raw(self, rule: str, candle: int, nums: tuple) -> list:
        if rule not in ("G30", "G03"):
            return self.memo[rule]
        key = (rule, candle, nums)
        if key not in self.memo:
            self.memo[key] = opening_range(self.G, candle, *nums) if rule == "G30" else pullback(self.G, candle, *nums[:3])
        return self.memo[key]

    def of(self, P) -> list:
        """The part's signals in order: [minute, side, distance, may it buy]."""
        G, M, out = self.G, self.G.M, []
        n = len(G.days) * MINUTES
        for e, s, far in self.raw(P.rule, P.candle, P.nums):
            s = -s if P.side == 3 else s
            if e % MINUTES < FIRST:
                e += FIRST - e % MINUTES
            if e >= n:
                continue
            i, q = divmod(e, MINUTES)
            d, wd, wk = G.days[i], int(M.WD[G.days[i]]), WEEK[P.week]
            ok = not (P.side == 1 and s < 0 or P.side == 2 and s > 0) and q <= G.end[i] - 45 and M.end[d] >= 900
            ok = ok and in_hours(P.hours, q, G.ist0[i]) and (wd in wk if isinstance(wk, tuple) else wk == "" or wd != wk)
            if P.moves:
                ok = ok and bool(M.VOLA[P.moves][d - 1])
            if P.trend:
                ok = ok and M.TREND[P.trend][d - 1] == s
            if P.other:
                ok = ok and M.OUT[P.other][d - 1] == s
            out.append((e, int(s), float(far), bool(ok)))
        return sorted(out, key=lambda x: x[0])
