"""Price-structure strategies, part 3: level reactions, break and retest, day-bias trades, stacked EMAs, volume-profile days, traps, New York gaps."""
from strat_c import *
import strat_b, strat_c
globals().update({k: v for m in (strat_b, strat_c) for k, v in vars(m).items() if k.startswith('_') and not k.startswith('__')})
BR = {"tol": ("retest within", [.0005, .001, .002, .004]), "look": ("candles to the retest", [12, 24, 48])}

def strongc(V, body=.5): r = V.h - V.l; return (r > 0) & (V.c > V.o) & (V.c - V.o >= body * r)
@reg("A041-1", dict(tf=15, ht=60, pv=5, days=5, tol=.0015, sw=3, rr1=1.0, f1=.5, bea=1, far=3.0), {"tf": (TF, [5, 15, 60]), "ht": ("level chart (min)", [60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "days": ("levels from last days", [3, 5, 10]), "tol": ("level width", [.0008, .0015, .003]), "sw": ("stop behind last candles", [1, 3, 6]), "f1": ("part closed at target 1", [.5, 1.]), "far": ("second target at most (x stop)", [2., 3., 5.])},
    "Levels = yesterday's high and low and 1-hour swings (5 candles each side) of 5 days; the last broken swing on 15 minutes and on 1 hour must point the same way; confirmation = a candle of the right colour closing in its better half; stop behind the last 3 candles; half out at 1:1, stop to entry, rest at yesterday's far level or 1:3.")
def a041_1(D, p):
    tf = p["tf"]
    def f(V):
        lv = levels(V, p["ht"], p["pv"], p["days"], p["tol"])[0]; ph, pl = prevday(V); t = p["tol"] * np.abs(V.c); near = (lv == lv) | ((V.l <= pl + t) & (V.c > pl)) | ((V.l <= ph + t) & (V.c > ph))
        s15 = V.struct(5)[0]; s60 = V.D.htf(tf, V.struct(3, None, p["ht"])[0].astype(np.float64), p["ht"]); L = near & (s15 > 0) & (s60 > 0) & strongc(V, .3) & (V.c >= (V.h + V.l) / 2) & (V.c > lag(V.c))
        sl = V.lo(p["sw"]) - BUF * np.abs(V.c); r = V.c - sl; t2 = np.where(ph > V.c + 1.5 * r, np.minimum(ph, V.c + p["far"] * r), V.c + p["far"] * r); return mk(V, L, sl, tp2=t2)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _retest(o, h, l, c, e, L, id_, at, ok, maxc, tol, look, sln, sm, buf, pts, tpts, out):
    """First close beyond a level (once per level), then the first right-coloured candle that comes back to it and closes beyond it."""
    k = 0; used = -1; n = len(c)
    for i in range(20, n):
        if not L[i] == L[i] or id_[i] == used or not (c[i] > L[i]): continue
        if not c[i - 1] <= L[i]:
            if id_[i] != id_[i - 1]: used = id_[i]                             # already beyond it when it became known
            continue
        used = id_[i]
        if h[i] - l[i] > maxc * at[i]: continue
        v = L[i]
        for j in range(i + 1, min(n, i + 1 + look)):
            if c[j] < v - tol * abs(v): break
            if l[j] <= v + tol * abs(v) and c[j] > v and c[j] > o[j] and (sm == 0 or c[j] - o[j] >= sm * (h[j] - l[j])):
                if ok[j]:
                    s = 1e18
                    for b in range(j - sln + 1, j + 1): s = min(s, l[b])
                    s -= buf * abs(s); t = np.nan
                    if pts > 0: s = c[j] - pts; t = c[j] + tpts
                    k = put(out, k, e[j], 1, 0, np.nan, 0, np.nan, np.nan, s, t, np.nan, np.inf, np.nan)
                break
    return k
def lev1h(V, H, pv): q = V.piv(pv, None, H); D = V.D; return D.memo(("lh", V.tf, V.sg, H, pv), lambda: (D.htf(V.tf, q[0], H), D.htf(V.tf, q[1].astype(np.float64), H, 0, -1.)))
_RT = {**BR, "tf": (TF, [5, 15, 30]), "ht": ("level chart (min)", [30, 60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "sln": ("stop behind last candles", [1, 3, 5, 10])}
def retest(D, p, okf=None, pts=0., tpts=0.):
    def f(V): L, i = lev1h(V, p["ht"], p["pv"]); ok = okf(V) if okf else np.ones(V.n, bool); return K(_retest, V, L, i, V.atr(), ok, p.get("maxc", 1e9), p["tol"], p["look"], p["sln"], p.get("sm", 0.), BUF, pts, tpts)
    return dict(od=sides(D, p, f))
@reg("A041-2", dict(tf=15, ht=60, pv=5, maxc=2.5, tol=.001, look=24, sln=1, rr1=2.0), {**_RT, "maxc": ("breakout candle at most (x ATR)", [1.5, 2.5, 4., 99.])},
    "Level = last 1-hour swing (5 candles each side); a 15-minute close beyond it by a candle no bigger than 2.5 ATR; retest within 6 hours that touches the level and closes back in the right colour; stop behind the retest candle; target 1:2.")
def a041_2(D, p): return retest(D, p)
@reg("A045-1", dict(tf=15, ht=60, pv=5, t4=240, tol=.001, look=48, sln=1, rr1=1.5, f1=.5, bea=1, rr2=3.0, dirn=2), {**_RT, "t4": ("trend chart (min)", [60, 240, 1440]), "f1": ("part closed at target 1", [.5, 1.]), "rr2": ("second target", [2., 3., 5.])},
    "Trend = last broken 4-hour swing (3 candles each side) points down; support = last 1-hour swing low, broken by a 15-minute close; retest within 12 hours by a red candle that touches it; stop above that candle; half out at 1:1.5, stop to entry, rest at 1:3; sells only.")
def a045(D, p): return retest(D, p, lambda V: V.D.htf(V.tf, V.struct(3, None, p["t4"])[0].astype(np.float64), p["t4"]) > 0)
@reg("A060-3", dict(tf=15, ht=60, pv=5, tol=.001, look=24, sln=1, pt=1000., st=500.), {**_RT, "pt": ("target (points)", [500., 700., 1000., 1500.]), "st": ("stop (points)", [400., 500., 600., 800.])},
    "Levels = last 1-hour swings (5 candles each side); a 15-minute close beyond, then a retest within 6 hours; stop 500 points, target 1,000 points (middle of the numbers named).", drop=("rr1", "slm", "slf"))
def a060_3(D, p): return retest(D, p, None, p["st"], p["pt"])
@reg("A064-1", dict(tf=5, ht=60, pv=5, n=200, tol=.001, look=36, sln=1, rr1=2.0, f1=.5, rr2=3.0), {**_RT, "tf": (TF, [3, 5, 15]), "n": ("long EMA", [100, 200]), "f1": ("part closed at target 1", [.5, 1.]), "rr2": ("second target", [3., 4., 6.]), "bea": ("stop to entry after target 1", [0, 1])},
    "Levels = last 1-hour swings (5 candles each side); 5-minute close beyond with price on the right side of the 200 EMA; retest within 3 hours; stop behind the entry candle; half out at 1:2, rest at 1:3.")
def a064(D, p): return retest(D, p, lambda V: V.c > V.ema(p["n"]))

# ---- day bias after yesterday's false break (videos 042-x)
def dayflag(V):
    """True on days that follow a day which broke the low of the day before and closed back above it."""
    def f(): B = V.hview(1440); x = np.zeros(B.n); x[1:] = (B.l[1:] < B.l[:-1]) & (B.c[1:] > B.l[:-1]); return V.D.htf(V.tf, x, 1440, 0, 0.) > 0
    return V.D.memo(("dflag", V.tf, V.sg), f)
@njit(cache=True, nogil=True)
def _sms(o, h, l, c, e, ok, mpl, mpli, bph, bpl, two, qual, pdh, buf, out):
    k = 0; s = 0; ext = 0.0; x = 0; lev = 0.0; cnt = 0; used = -1
    for i in range(5, len(c)):
        if mpli[i] >= 0 and mpli[i] != used and l[i] < mpl[i]:
            used = mpli[i]
            if bph[i] > bpl[i] and l[i] < (bph[i] + bpl[i]) / 2 and l[i] > bpl[i] - (bph[i] - bpl[i]): s = 1; ext = l[i]; x = i; lev = h[i]; cnt = 0; continue
        if s == 1:
            if l[i] < ext: ext = l[i]; x = i; lev = h[i]; cnt = 0; continue
            if i - x > 60: s = 0; continue
            if cnt == 0 and c[i] <= lev:
                if h[i] > lev: lev = h[i]
                continue
            cnt = cnt + 1 if c[i] > lev else 0
            if cnt >= two:
                s = 0
                if ok[i] and c[i] < bph[i]:
                    sl = ext - buf * abs(ext); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl, np.nan, pdh[i] if pdh[i] > c[i] + 1.6 * (c[i] - sl) else c[i] + 2.5 * (c[i] - sl), np.inf, np.nan)
    return k
def kill(V, w): return np.ones(V.n, bool) if not w else tod(V, 420, 600) | tod(V, 720, 900)
@reg("A042-1", dict(tf=5, mp=2, bp=5, bt=15, two=2, win=1, rr1=1.5, f1=.5, bea=1, day=1, dirn=1), {"tf": (TF, [3, 5, 15]), "mp": ("minor swing size", [1, 2, 3]), "bp": ("big swing size", [3, 5, 8]), "bt": ("big swing chart (min)", [15, 60]), "two": ("closes above the first high", [1, 2]), "win": ("only 12:30-3:30 and 5:30-8:30 pm India", [0, 1]), "f1": ("part closed at target 1", [.5, 1.]), "day": ("only after yesterday's false break", [0, 1])},
    "Bullish day = yesterday broke the low of the day before and closed back above it; 15-minute move = last swing low to swing high (5 candles each side); a minor 5-minute low in its lower half is swept, then two 5-minute closes above the first high after it; stop below the sweep; half out at 1:1.5, stop to entry, rest at yesterday's high; London and New York hours; buys only.")
def a042_1(D, p):
    def f(V):
        m = V.piv(p["mp"]); q = V.piv(p["bp"], None, p["bt"]); H = p["bt"]; ok = kill(V, p["win"]) & (dayflag(V) if p["day"] else True); return K(_sms, V, ok, m[4], m[5], V.htf(q[0], H), V.htf(q[4], H), p["two"], 0, prevday(V)[0], BUF)
    return dict(od=sides(D, p, f))
def okfilter(od, V, ok): return od if not len(od) else od[ok[(od[:, 0].astype(np.int64)) // V.tf - 1]]
@reg("A042-2", dict(tf=15, pv=5, q=.618, slq=1.02, tpq=0., te=48, day=1, win=0, dirn=1), {**_LEG, "tf": (TF, [5, 15, 30, 60]), "q": ("pull-back level", [.5, .618, .705, .786]), "tpq": ("target: 0 = last high", [-.272, 0., .236]), "win": ("only 12:30-3:30 and 5:30-8:30 pm India", [0, 1]), "day": ("only after yesterday's false break", [0, 1])},
    "Golden zone = 0.618 of the newest 15-minute leg (swings of 5 candles each side) on a bullish day; limit order re-placed as the high moves up, valid 12 hours; stop below the leg; target = its high (the previous day's high is often the same); buys only.")
def a042_2(D, p):
    def f(V): q = V.piv(p["pv"]); s = V.struct(p["pv"]); od = K(_leg, V, p["tf"], q[0], q[1], q[4], q[5], s[0], 0, p["q"], p["slq"], p["tpq"], p["te"], 0); return okfilter(od, V, kill(V, p["win"]) & (dayflag(V) if p["day"] else True))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _leglev(o, h, l, c, e, tf, ph, phi, m1, half, TE, buf, ok, out):
    """Leg as in _leg; limit at the first level under its middle: a small swing low or the top of a gap."""
    k = 0; on = False; lo = hi = 0.0; used = -1; t0 = x = 0; px = -1e18
    for i in range(3, len(c)):
        if on and (l[i] <= px or l[i] <= lo or i - t0 > TE): on = False
        if phi[i] >= 0 and phi[i] != used and c[i] > ph[i]:
            used = phi[i]; x = phi[i]; hi = -1e18
            for j in range(phi[i], i + 1):
                if l[j] < l[x]: x = j
                hi = max(hi, h[j])
            lo = l[x]; on = True; t0 = i
        elif on: hi = max(hi, h[i])
        px = -1e18
        if on:
            mid = hi - half * (hi - lo)
            for j in range(x + 1, i):
                if m1[j] and l[j] < mid and l[j] > lo:
                    good = True
                    for b in range(j + 1, i + 1):
                        if l[b] < l[j]: good = False; break
                    if good and l[j] > px: px = l[j]
                if j >= x + 2 and l[j] > h[j - 2] and l[j] < mid:
                    good = True
                    for b in range(j + 1, i + 1):
                        if l[b] <= l[j]: good = False; break
                    if good and l[j] > px: px = l[j]
            if px > lo and c[i] > px and ok[i]: k = put(out, k, e[i], 1, 2, px, e[i] + tf, np.nan, np.nan, lo - buf * abs(lo), hi, np.nan, np.inf, np.nan)
    return k
@reg("A042-3", dict(tf=15, pv=5, half=.5, te=48, day=1, win=0, minrr=0.0, dirn=1), {"tf": (TF, [5, 15, 30, 60]), "pv": ("swing size", [3, 5, 8, 12]), "half": ("level below", [.4, .5, .618]), "te": ("setup valid (candles)", [24, 48, 96]), "day": ("only after yesterday's false break", [0, 1]), "win": ("only 12:30-3:30 and 5:30-8:30 pm India", [0, 1]), "minrr": ("smallest reward", [0., 1., 1.5])},
    "Same bullish day; limit order at the first level under the middle of the newest 15-minute leg: a small swing low or an open gap; stop below the leg; target = its high; valid 12 hours; buys only.")
def a042_3(D, p):
    def f(V):
        q = V.piv(p["pv"]); m1 = np.zeros(V.n, bool); m1[1:-1] = (V.l[1:-1] < V.l[:-2]) & (V.l[1:-1] <= V.l[2:]); return K(_leglev, V, p["tf"], q[0], q[1], m1, p["half"], p["te"], BUF, kill(V, p["win"]) & (dayflag(V) if p["day"] else True))
    return dict(od=sides(D, p, f))
@reg("A042-4", dict(tf=1440, hold=1, up=0, dirn=1), {"tf": (TF, [240, 720, 1440]), "hold": ("candles held at most", [1, 2, 3, 5]), "up": ("the signal candle must be green", [0, 1])}, "Entry at the day's open (5:30 am India); stop below the false-break candle; target = its high; out after 24 hours; buys only.", drop=("sess", "mh"))
def a042_4(D, p):
    def f(V):
        L = np.zeros(V.n, bool); L[1:] = (V.l[1:] < V.l[:-1]) & (V.c[1:] > V.l[:-1])
        if p["up"]: L &= V.c > V.o
        return mk(V, L, V.l - BUF * np.abs(V.l), V.h, tx=V.e + p["hold"] * V.tf - 1.0)
    return dict(od=sides(D, p, f))

# ---- stacked EMAs + Fibonacci (videos 046-x)
@njit(cache=True, nogil=True)
def _stack(o, h, l, c, e, a, b, d, ph, phi, ph2, pl, pli, pl2, q, mode, near, buf, hhhl, out):
    k = 0; key = -1; hi = 0.0; hi_i = 0; done = False
    for i in range(5, len(c)):
        if pli[i] < 0: continue
        if pli[i] != key:
            key = pli[i]; hi = -1e18; done = False
            for j in range(key, i + 1):
                if h[j] > hi: hi = h[j]; hi_i = j
        elif h[i] > hi: hi = h[i]; hi_i = i; done = False
        if done or not (a[i] > b[i] > d[i]) or (hhhl and not (hi > ph[i] and pl[i] > pl2[i])): continue
        w = hi - pl[i]; lev = hi - q * w
        if w <= 0 or l[i] > lev or i == hi_i: continue
        if l[i] < pl[i]: done = True; continue
        gl = gh = np.nan
        if mode:                                                               # an open gap of the leg must hold the level
            for g in range(max(key + 2, 2), hi_i + 1):
                if l[g] > h[g - 2] and h[g - 2] - near * abs(lev) <= lev <= l[g] + near * abs(lev):
                    ok = True
                    for j in range(g + 1, i + 1):
                        if c[j] < (l[g] + h[g - 2]) / 2: ok = False; break
                    if ok: gl = h[g - 2]; gh = l[g]
            if not gl == gl: continue
            if mode == 2 and not (gl - near * abs(lev) <= d[i] <= gh + near * abs(lev)): continue
        if c[i] > o[i] and c[i] >= (lev if mode == 0 else (gl + gh) / 2):
            sl = pl[i] if mode == 0 else min(gl, l[i]); done = True
            k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl - buf * abs(sl), np.nan, np.nan, np.inf, np.nan)
    return k
_ST = {"tf": (TF, [3, 5, 15, 60]), "xt": ("exit chart (min)", [15, 30, 60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "q": ("pull-back level", [.382, .5, .618, .705]), "xr": ("exit when RSI passes", [60, 65, 70, 75, 80]), "hh": ("needs a new higher high and higher low", [0, 1])}
def stack(D, p, mode):
    tf = p["tf"]; xt = max(p["xt"], tf); r = D.htf(tf, D.rsi(xt, 14), xt)
    def f(V): q = V.piv(p["pv"]); return K(_stack, V, V.ema(20), V.ema(50), V.ema(200), q[0], q[1], q[2], q[4], q[5], q[6], p["q"], mode, p.get("near", .0005), BUF, p["hh"])
    return dict(od=sides(D, p, f), tf=tf, xl=r > p["xr"], xs=r < 100 - p["xr"])
@reg("A046-1", dict(tf=5, xt=15, pv=5, q=.618, xr=70, hh=1), _ST, "Swings of 5 candles each side on the 5-minute chart; EMA 20 / 50 / 200 in order; a candle touches the 0.618 pull-back and closes back above it; stop below the leg; the speaker's exit indicator is hidden, so the exit is the 15-minute RSI 14 above 70 (below 30 for sells).")
def a046_1(D, p): return stack(D, p, 0)
@reg("A046-2", dict(tf=5, xt=15, pv=5, q=.618, xr=70, hh=1, near=.0005), {**_ST, "near": ("gap and level within", [.0005, .001, .002])}, "As the first setup, but the 0.618 level must lie in an open gap of the leg that no candle has closed half through; stop below the gap; same exit.")
def a046_2(D, p): return stack(D, p, 1)
@reg("A046-3", dict(tf=5, xt=15, pv=5, q=.618, xr=70, hh=1, near=.0015, dirn=1), {**_ST, "near": ("gap, level and EMA 200 within", [.001, .0015, .003, .006])}, "As the second setup, and the 200 EMA must be at the same price (within 0.15%); stop below the gap; same exit; buys only.")
def a046_3(D, p): return stack(D, p, 2)

# ---- the day's extreme, pin bars, power candles, boxes
@njit(cache=True, nogil=True)
def _dayhi(o, h, l, c, e, tf, old, mind, buf, out):
    k = 0; nb = 1440 // tf; hi = 0.0; x = 0; red = np.nan
    for i in range(1, len(c)):
        if c[i] < o[i]: red = c[i]
        q = i % nb
        if q == 0: hi = h[i]; x = i; continue
        if h[i] >= hi: hi = h[i]; x = i
        if i - x >= old and q * tf >= mind and q < nb - 1 and red == red and red < hi: k = put(out, k, e[i], 1, 1, hi, e[i] + tf, np.nan, np.nan, red - buf * abs(red), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A049-2", dict(tf=5, old=12, mind=360, rr1=1.0, trk=1.0, trf=.5, dirn=2), {"tf": (TF, [5, 15, 30]), "old": ("the low is at least this many candles old", [6, 12, 24]), "mind": ("minutes since 5:30 am India", [180, 360, 600]), "trk": ("trail (x stop)", [nan, .5, 1.0, 1.5, 2.5]), "trf": ("trail starts at (x stop)", [.5, 1., 2.])},
    "Order at the day's low once it is an hour old and the day 6 hours old; stop above the body of the last green 5-minute candle; small target 1:1 with a trailing stop of one risk from half a risk of profit on; sells only.")
def a049(D, p): return dict(od=sides(D, p, lambda V: K(_dayhi, V, p["tf"], p["old"], p["mind"], BUF)))
@reg("A050-1", dict(tf=15, ht=60, pv=3, ret=.38, wick=.6, rr1=2.0), {"tf": (TF, [5, 15, 30, 60]), "ht": ("trend chart (min)", [60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "ret": ("pull-back at least", [.25, .38, .5, .62]), "wick": ("wick share of the candle", [.5, .6, .7])},
    "Points 1-4 = the last two 1-hour highs and lows both rising (3 candles each side); 5th point = a pull-back of at least 38%; pin bar = wick at least 60% of a 15-minute candle; stop behind the pin bar; target 1:2; one trade per swing.")
def a050_1(D, p):
    def f(V):
        H = p["ht"]; q = V.piv(p["pv"], None, H); g = lambda x: V.htf(x.astype(np.float64), H, 0); ph, phi, ph2, pl, pli, pl2 = (g(q[j]) for j in (0, 1, 2, 4, 5, 6))
        L = (ph > ph2) & (pl > pl2) & (phi > pli) & (V.l <= ph - p["ret"] * (ph - pl)) & (V.l > pl) & bpin(V, p["wick"]) & (V.c < ph); i = np.flatnonzero(L); k = phi[i]; first = np.r_[True, k[1:] != k[:-1]] if len(i) else np.zeros(0, bool); M = np.zeros(V.n, bool); M[i[first]] = True
        return mk(V, M, V.l - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _touches(h, l, N, edge, hi, lo, out):
    for i in range(N, len(h)):
        a = b = 0; w = hi[i - 1] - lo[i - 1]; ua = ub = False
        for j in range(i - N, i):
            x = h[j] >= hi[i - 1] - edge * w; y = l[j] <= lo[i - 1] + edge * w
            if x and not ua: a += 1
            if y and not ub: b += 1
            ua, ub = x, y
        out[i] = min(a, b)
    return out
@reg("A050-2", dict(tf=15, ht=60, pv=3, kb=1.5, body=.7, N=40, box=6.0, rr1=2.0), {"tf": (TF, [5, 15, 30, 60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "kb": ("power candle body (x ATR)", [1., 1.5, 2., 2.5]), "body": ("body share", [.6, .7, .8]), "N": ("box length (candles)", [20, 40, 80]), "box": ("box height at most (x ATR)", [4., 6., 9.]), "sln": ("stop behind last candles", [1, 3, 5])},
    "Power candle = body at least 1.5 ATR and 70% of its range on the 15-minute chart; it must close beyond the last 1-hour swing with the 1-hour trend, or out of a 40-candle box with 3 touches on each side; stop behind the candle; target 1:2 (none is given).")
def a050_2(D, p):
    tf = p["tf"]; N = p["N"]
    def f(V):
        a = V.atr(); L0, i0 = lev1h(V, max(p["ht"], tf), p["pv"]); st = V.D.htf(tf, V.struct(p["pv"], None, max(p["ht"], tf))[0].astype(np.float64), max(p["ht"], tf)); pw = (V.c - V.o >= p["kb"] * lag(a)) & (V.c - V.o >= p["body"] * (V.h - V.l))
        hi, lo = V.hi(N), V.lo(N); tch = V.D.memo(("tch", tf, V.sg, N), lambda: _touches(V.h, V.l, N, .2, hi, lo, np.zeros(V.n))); bx = (V.c > lag(hi)) & (lag(hi) - lag(lo) <= p["box"] * lag(a)) & (tch >= 3); tr = (st > 0) & (V.c > L0) & (lag(V.c) <= L0)
        return mk(V, pw & (bx | tr), V.lo(p.get("sln", 1)) - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f))
@reg("A050-3", dict(tf=15, pv=5, tol=.003, wick=.5, edge=.15, minh=.004), {"tf": (TF, [5, 15, 30, 60]), "pv": ("swing size", [3, 5, 8]), "tol": ("equal highs and lows within", [.0015, .003, .006]), "wick": ("wick share of the candle", [.4, .5, .6]), "edge": ("distance to the edge (share of the box)", [.1, .15, .25]), "minh": ("smallest box %", [0., .004, .008])},
    "Box = the last two swing highs and the last two swing lows (5 candles each side) each within 0.3%; pin bar (wick half of the candle) at an edge that closes inside; stop behind it; target = the other side of the box.")
def a050_3(D, p):
    def f(V):
        q = V.piv(p["pv"]); t = p["tol"] * np.abs(V.c); hi, lo = np.minimum(q[0], q[2]), np.minimum(q[4], q[6]); w = hi - lo
        L = (np.abs(q[0] - q[2]) <= t) & (np.abs(q[4] - q[6]) <= t) & (w >= p["minh"] * np.abs(V.c)) & (V.l <= lo + p["edge"] * w) & (V.c > lo) & (V.c < lo + .5 * w) & bpin(V, p["wick"]); return mk(V, L, V.l - BUF * np.abs(V.l), hi)
    return dict(od=sides(D, p, f))

# ---- yesterday's volume profile (videos 052-x)
def dayarr(V, pct):
    """Per finished day, in the view: poc, vah, val, high, low, shape (+1 P: bulk at the top after a rise, -1 b, 0 D, 9 neither)."""
    def f():
        D = V.D; poc, vah, val, lo, w, _ = D.days(pct); B = D.b(1440); m = min(len(poc), B.n); poc, vah, val = poc[:m], vah[:m], val[:m]; pos = (poc - B.l[:m]) / np.maximum(B.h[:m] - B.l[:m], 1e-9); s = np.where((pos > 2 / 3) & (B.c[:m] > B.o[:m]), 1., np.where((pos < 1 / 3) & (B.c[:m] < B.o[:m]), -1., np.where((pos >= 1 / 3) & (pos <= 2 / 3), 0., 9.)))
        return (poc, vah, val, B.h[:m], B.l[:m], s) if V.sg > 0 else (-poc, -val, -vah, -B.l[:m], -B.h[:m], np.where(np.abs(s) == 1, -s, s))
    return V.D.memo(("dayarr", V.sg, pct), f)
def dayprof(V, pct):
    """The same for yesterday at each candle, plus: did today open inside yesterday's value area?"""
    def f():
        A = dayarr(V, pct); m = len(A[0]); i = (V.e - 1) // 1440; j = i - 1; r = [np.where(j >= 0, x[np.clip(j, 0, m - 1)], nan) for x in A]; op = V.sg * V.D.o[np.minimum(i * 1440, V.D.n - 1)]
        return (*r, (op <= r[1]) & (op >= r[2]))
    return V.D.memo(("dprof", V.tf, V.sg, pct), f)
def once_a_day(V, L):
    i = np.flatnonzero(L); d = (V.e[i] - 1) // 1440; M = np.zeros(V.n, bool)
    if len(i): M[i[np.r_[True, d[1:] != d[:-1]]]] = True
    return M
_VP = {"tf": (TF, [5, 15, 30, 60]), "pct": ("value area share", [.6, .7, .8]), "sw": ("stop behind last candles", [2, 3, 6, 12])}
@reg("A052-1", dict(tf=15, pct=.7, sw=3, way=0, ins=1, rr1=2.0, dmax=1), {**_VP, "way": ("both 0 / dip 1 / breakout 2", [0, 1, 2]), "ins": ("today opens inside the area", [0, 1])},
    "Profile of the day from 5:30 am India, 70% value area; P day = busiest price in the top third and a rising day, b day = the reverse; entry on a turn from the busiest price (two candles hold the dip) or after two 15-minute closes beyond the area; stop behind the last 3 candles; target 1:2; one trade a day.")
def a052_1(D, p):
    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"]); m = V.lo(3); dip = (m <= poc) & (V.l > m) & (lag(V.l) > m) & (V.c > poc) & (V.c > V.o) & (V.c < vah); two = (V.c > vah) & (lag(V.c) > vah) & (lag(V.c, 2) <= vah)
        L = (s == 1) & (ins if p["ins"] else True) & (dip if p["way"] == 1 else two if p["way"] == 2 else dip | two); return mk(V, once_a_day(V, L), V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("A052-2", dict(tf=15, pct=.7, sw=3, vr=1.0, minrr=0., dmax=1), {**_VP, "vr": ("volume above (x average)", [0., 1., 1.5]), "minrr": ("smallest reward", [0., 1., 1.5])},
    "After a P or b day (as above) two 15-minute closes beyond the value area against yesterday's move, the second with volume above its 20-candle average; stop behind the last 3 candles; target = the start of yesterday's move (its far extreme); one trade a day.")
def a052_2(D, p):
    vs = D.vsma(p["tf"], 20)
    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"]); L = (s == -1) & (V.c > vah) & (lag(V.c) > vah) & (lag(V.c, 2) <= vah) & (V.h > lag(V.h)) & (V.v >= p["vr"] * vs) & (V.c < hi); return mk(V, once_a_day(V, L), V.lo(p["sw"]) - BUF * np.abs(V.c), hi)
    return dict(od=sides(D, p, f))
@reg("A052-3", dict(tf=15, pct=.7, slh=.35, tgt=0, conf=0), {"pct": ("value area share", [.6, .7, .8]), "tf": (TF, [15, 30]), "slh": ("stop (x area height)", [.2, .35, .5, .8]), "tgt": ("target: 0 busiest price, 1 other edge", [0, 1]), "conf": ("wait for a turning candle", [0, 1])},
    "After a D day (busiest price in the middle third) with today's open inside the area: limit orders at both edges for the whole day; stop 35% of the area's height beyond the edge; target = the busiest price.")
def a052_3(D, p):
    tf = p["tf"]
    def f(V):
        poc, vah, val, hi, lo, s, ins = dayprof(V, p["pct"]); w = vah - val; ok = (s == 0) & ins; tg = vah if p["tgt"] else poc
        if p["conf"]: return mk(V, once_a_day(V, ok & (V.l <= val) & (V.c > val) & (V.c > V.o)), val - p["slh"] * w, tg, tx=((V.e - 1) // 1440 + 1) * 1440.0 - 1)
        A = dayarr(V, p["pct"]); m = len(A[0]); d = np.arange(1, min(m, (V.D.n - 1) // 1440) + 1); op = V.sg * V.D.o[d * 1440]; P, H, W0, sh = A[0][d - 1], A[1][d - 1], A[2][d - 1], A[5][d - 1]; q = (sh == 0) & (op <= H) & (op >= W0); d, P, H, W0 = d[q], P[q], H[q], W0[q]
        od = np.full((len(d), NC), nan); t = d * 1440.0; od[:, 0] = t; od[:, 1] = 1; od[:, 2] = 2; od[:, 3] = W0; od[:, 4] = t + 1440; od[:, 7] = W0 - p["slh"] * (H - W0); od[:, 8] = H if p["tgt"] else P; od[:, 10] = t + 1439; return od
    return dict(od=sides(D, p, f))

# ---- traps: failed breaks
@njit(cache=True, nogil=True)
def _trap(o, h, l, c, e, tf, pl, pli, ph, mn, within, age, hold, minrr, buf, out):
    k = 0; used = -1; s = 0; lv = ext = 0.0; t0 = 0; held = 0
    for i in range(1, len(c)):
        if s == 0 and pli[i] >= 0 and pli[i] != used and l[i] < pl[i] - mn * abs(pl[i]):
            used = pli[i]
            if (i - pli[i]) * tf <= age: s = 1; lv = pl[i]; ext = l[i]; t0 = i; held = 0
            else: continue
        if s == 1:
            ext = min(ext, l[i])
            if i - t0 > within: s = 0; continue
            if c[i] > lv:
                held += 1
                if held > hold:
                    sl = ext - buf * abs(ext); t = ph[i]; s = 0
                    if not (t == t and t - c[i] >= minrr * (c[i] - sl)): t = c[i] + max(minrr, 1.0) * 2 * (c[i] - sl) if minrr > 0 else np.nan
                    k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl, t, t + (t - c[i]) * .8 if t == t else np.nan, np.inf, np.nan)
            else: held = 0
    return k
_TR = {"tf": (TF, [3, 5, 15, 60]), "pv": ("swing size", [5, 8, 12, 20]), "mn": ("break at least", [0., .0002, .0008]), "within": ("reclaim within (candles)", [3, 6, 12, 24]), "age": ("level no older than (min)", [720, 1440, 4320]), "hold": ("holding candles after the reclaim", [0, 1, 2])}
@reg("A054-1", dict(tf=5, pv=12, mn=.0002, within=12, age=1440, hold=0), _TR, "Level = the last 5-minute swing (12 candles each side) of the last 24 hours; broken by at least 0.02% and closed back within an hour: buy at that close; stop below the low of the move; target = the last opposite swing (2 times the stop if that is closer than 1:1).")
def a054_1(D, p): return dict(od=sides(D, p, lambda V: (lambda q: K(_trap, V, p["tf"], q[4], q[5], q[0], p["mn"], p["within"], p["age"], p["hold"], 1.0, BUF))(V.piv(p["pv"]))))
@reg("A065-1", dict(tf=15, pv=5, mn=.0002, within=12, age=4320, hold=1, f1=.65, bea=1), {**_TR, "tf": (TF, [5, 15, 30, 60]), "pv": ("swing size", [3, 5, 8, 12]), "f1": ("part closed at target 1", [.5, .65, 1.])}, "Level = the last 15-minute swing (5 candles each side) of 3 days; broken and closed back within 3 hours, then one more candle holds: buy at its close; stop below the low; 65% out at the last opposite swing, stop to entry, rest at the next level up.")
def a065_1(D, p): return a054_1(D, p)
@njit(cache=True, nogil=True)
def _afterfail(o, h, l, c, e, tf, ph, phi, pl, pli, sl5, body, age, need, sweep, buf, tm, out):
    """A failed break of a swing low within `age` minutes, then a strong close above the last swing high."""
    k = 0; used = -1; tf_ = -10**9; brk = False; bl = np.nan; bi = 0; usedp = -1
    for i in range(1, len(c)):
        if pli[i] >= 0 and l[i] < pl[i] and pli[i] != usedp: usedp = pli[i]; brk = True; bl = pl[i]; bi = i
        if brk and c[i] > bl:
            if i - bi <= 24: tf_ = i
            brk = False
        r = h[i] - l[i]; strong = r > 0 and c[i] - o[i] >= body * r
        if need == 0:
            if phi[i] >= 0 and phi[i] != used and c[i] > ph[i]:
                used = phi[i]
                if strong and c[i - 1] <= ph[i] and (i - tf_) * tf <= age:
                    s = sl5[i] if sl5[i] < c[i] else l[i]; s -= buf * abs(s); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, s, c[i] + tm * (c[i] - s), np.nan, np.inf, np.nan)
    return k
@reg("A054-2", dict(tf=5, pv=12, body=.6, age=1440, rr1=2.0, dirn=1), {"tf": (TF, [5, 15, 60]), "pv": ("swing size", [5, 8, 12, 20]), "sp": ("stop swing size", [3, 5, 8]), "body": ("strong candle: body share", [.5, .6, .75]), "age": ("failed break within (min)", [360, 1440, 4320])},
    "Level = the last 5-minute swing high (12 candles each side); a support must have been broken and won back in the last 24 hours; entry on a strong close (body 60% of the candle) above the level; stop below the last small swing low (5 candles); target 1:2 as the next level; buys only.")
def a054_2(D, p):
    def f(V): q = V.piv(p["pv"]); s = V.piv(p.get("sp", 5)); return K(_afterfail, V, p["tf"], q[0], q[1], q[4], q[5], s[4], p["body"], p["age"], 0, 0, BUF, 2.0)
    return dict(od=sides(D, p, f))
@reg("A065-2", dict(tf=15, pv=5, body=.5, age=2880, sweep=1, rr1=2.0, dirn=1), {"tf": (TF, [5, 15, 30, 60]), "pv": ("swing size", [3, 5, 8, 12]), "sp": ("stop swing size", [2, 3, 5]), "body": ("strong candle: body share", [.3, .5, .7]), "age": ("second break within (min)", [1440, 2880, 5760]), "sweep": ("a swing low must be taken in between", [0, 1])},
    "Resistance = last 15-minute swing high (5 candles each side); first break fails (price closes back below), price falls through a swing low, then a strong 15-minute close above the same resistance within 2 days; stop below the last swing low; target 1:2; buys only.")
def a065_2(D, p):
    def f(V): q = V.piv(p["pv"]); s = V.piv(p.get("sp", 3)); return K(_afterfail2, V, p["tf"], q[0], q[1], q[4], q[5], s[4], p["body"], p["age"], p["sweep"], BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _afterfail2(o, h, l, c, e, tf, ph, phi, pl, pli, sl5, body, age, sweep, buf, out):
    """Level broken once (wick or close), closed back below, a swing low taken, then a strong close above the level again. Uses only finished candles."""
    k = 0; used = -1; R = np.nan; s = 0; t0 = 0; dip = False; lowp = np.nan
    for i in range(1, len(c)):
        if s == 0 or (s > 0 and phi[i] != used and phi[i] >= 0 and h[i] > ph[i] and ph[i] > R):
            if phi[i] >= 0 and phi[i] != used and h[i] > ph[i]:
                used = phi[i]; R = ph[i]; s = 1; t0 = i; dip = False; lowp = pl[i]
                if c[i] < R: s = 2
                continue
        if s == 1:
            if c[i] < R: s = 2
            elif i - t0 > 6: s = 0
        elif s == 2:
            if l[i] < lowp or (pli[i] > t0 and l[i] < pl[i]): dip = True
            if (i - t0) * tf > age: s = 0; continue
            if c[i] > R:
                r = h[i] - l[i]
                if (dip or not sweep) and r > 0 and c[i] - o[i] >= body * r:
                    x = sl5[i] if sl5[i] < c[i] else l[i]; x -= buf * abs(x); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, x, np.nan, np.nan, np.inf, np.nan); s = 0
                elif not dip and sweep: s = 1; t0 = i
                else: s = 0
    return k
@njit(cache=True, nogil=True)
def _reclaim(o, h, l, c, e, L, within, look, tol, body, buf, out):
    k = 0; s = 0; ext = lv = 0.0; t = 0
    for i in range(1, len(c)):
        if not L[i] == L[i]: continue
        if L[i] != lv: s = 0; lv = L[i]
        if s == 0:
            if l[i] < lv and c[i - 1] >= lv: s = 1; ext = l[i]; t = i
            if s == 1 and c[i] > lv: s = 2; t = i
            continue
        if s == 1:
            ext = min(ext, l[i])
            if c[i] > lv: s = 2; t = i
            elif i - t > within: s = 3
        elif s == 2:
            ext = min(ext, l[i])
            if i - t > look: s = 3; continue
            if c[i] < lv: s = 1; t = i; continue
            if l[i] <= lv + tol * abs(lv) and c[i] > o[i] and c[i] - o[i] >= body * (h[i] - l[i]): k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, ext - buf * abs(ext), np.nan, np.nan, np.inf, np.nan); s = 3
    return k
@reg("A056-1", dict(tf=5, within=12, look=24, tol=.001, body=.6, rr1=3.0), {"tf": (TF, [5, 15, 30]), "within": ("reclaim within (candles)", [6, 12, 24]), "look": ("candles to the retest", [12, 24, 48]), "tol": ("retest within", [.0005, .001, .002]), "body": ("strong candle: body share", [.4, .6, .75]), "per": ("level: day / week (min)", [1440, 10080])},
    "5-minute chart; yesterday's low (day from 5:30 am India) is broken and won back by a close within an hour; within 2 hours a strong candle (body 60%) touches the level again and closes above it; stop below the false break; target 1:3; one trade per level and day.")
def a056(D, p):
    per = p.get("per", 1440); off = 5 * 1440 if per == 10080 else 0; return dict(od=sides(D, p, lambda V: K(_reclaim, V, prevday(V, 1, per, off)[1], p["within"], p["look"], p["tol"], p["body"], BUF)))

# ---- New York opening gap (videos 059-x)
@njit(cache=True, nogil=True)
def _nygap(o, h, l, c, e, tf, NY, rl, last, mode, TE, frac, slm, av, kb, buf, out):
    k = 0; n = len(c)
    for d in range(len(NY)):
        a = NY[d] // tf; z = a + rl // tf; end = min(n, (NY[d] + last) // tf)
        if z >= n: break
        hi = -1e18
        for b in range(a, z): hi = max(hi, h[b])
        g = -1
        for i in range(z + 1, end):
            if g < 0:
                if l[i] > h[i - 2] and h[i - 2] <= hi and c[i - 1] > hi and l[i] > hi - (l[i] - h[i - 2]) and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
                    g = i
                    if mode == 1:
                        px = l[i] - frac * (l[i] - h[i - 2]); s = l[i - 2] if slm == 0 else h[i - 2]; s -= buf * abs(s)
                        k = put(out, k, e[i], 1, 2, px, min(e[i] + TE * tf, NY[d] + last), np.nan, np.nan, s, np.nan, np.nan, np.inf, np.nan); break
                    ext = 1e18; ent = -1
                continue
            if c[i] < h[g - 2]: break
            if l[i] <= l[g]: 
                ext = min(ext, l[i])
                if c[i] < o[i] or ent < 0: ent = i
            if ent >= 0 and i > ent and c[i] > o[i] and c[i] > max(o[ent], c[ent]):
                ext = min(ext, l[i]); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, ext - buf * abs(ext), np.nan, np.nan, np.inf, np.nan); break
    return k
_NG = {"last": ("minutes after 9:30 New York", [60, 90, 180, 390]), "kb": ("gap candle bigger than (x normal body)", [0., 1., 2.])}
@reg("A059-1", dict(tf=1, rl=5, last=90, kb=0., rr1=3.0), {**_NG, "tf": (TF, [1, 3, 5]), "rl": ("first range (min)", [5, 15, 30])}, "9:30-9:35 New York range; on the 1-minute chart the first gap that runs through its edge; price comes back into the gap and a candle closes beyond the body of the candle that entered it; stop at the lowest price of that dip; target 1:3; only the first 90 minutes.", drop=("sess",), minutes=True)
def a059_1(D, p): return dict(od=sides(D, p, lambda V: K(_nygap, V, p["tf"], ny_opens(1), p["rl"] - p["rl"] % p["tf"] if p["rl"] >= p["tf"] else p["tf"], p["last"], 0, 0, 0., 0, ab(V), p["kb"], BUF)))
@reg("A059-2", dict(tf=5, rl=15, last=390, kb=0., frac=0., slm_=0, te=99, rr1=2.0), {**_NG, "tf": (TF, [3, 5, 15]), "rl": ("first range (min)", [15, 30, 60]), "frac": ("entry depth inside the gap", [0., .25, .5]), "slm_": ("stop: 0 first candle, 1 the gap", [0, 1]), "te": ("limit order kept (candles)", [12, 36, 99])},
    "9:30-9:45 New York range; the first 5-minute gap through its edge until 4 pm New York; limit order at the gap's near edge; stop under the first of the three gap candles; target 1:2.", drop=("sess",))
def a059_2(D, p): return dict(od=sides(D, p, lambda V: K(_nygap, V, p["tf"], ny_opens(1), p["rl"], p["last"], 1, p["te"], p["frac"], p["slm_"], ab(V), p["kb"], BUF)))

# ---- spikes out of a range (videos 060-x), scalp at the start candle, flips
@njit(cache=True, nogil=True)
def _fade(o, h, l, c, e, at, N, w, kb, slp, buf, out):
    k = 0; last = -100
    for i in range(N + 20, len(c)):
        if o[i] - c[i] < kb * at[i - 1] or i - last < N: continue
        hi = -1e18; lo = 1e18
        for b in range(i - N, i): hi = max(hi, h[b]); lo = min(lo, l[b])
        if hi - lo > w * abs(c[i]) or c[i] >= lo: continue
        last = i; k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, c[i] - slp * abs(c[i]), lo, hi, np.inf, np.nan)
    return k
@reg("A060-1", dict(tf=5, N=36, w=.008, kb=2.5, slp=.015, f1=.5, bea=1, dirn=2), {"tf": (TF, [5, 15, 30]), "N": ("range length (candles)", [24, 36, 72]), "w": ("range at most %", [.005, .008, .012, .02]), "kb": ("spike body (x ATR)", [2., 2.5, 3.5]), "slp": ("stop %", [.0075, .01, .015, .025]), "f1": ("part closed at target 1", [.5, 1.])},
    "Range = 3 hours of 5-minute candles no wider than 0.8%; a green candle with a body of at least 2.5 ATR closes above it: sell; stop 1.5% (about 750 points in the video); half out at the range's top, stop to entry, rest at its bottom; sells only.", drop=("rr1", "slm", "slf"))
def a060_1(D, p): return dict(od=sides(D, p, lambda V: K(_fade, V, V.atr(), p["N"], p["w"], p["kb"], p["slp"], BUF)))
@njit(cache=True, nogil=True)
def _fast618(o, h, l, c, e, mv, nb, q, back, TE, buf, tpq, out):
    k = 0; s = 0; lo = hi = 0.0; hi_i = 0; tch = False; ml = 0.0
    for i in range(nb, len(c)):
        if s == 0:
            x = 1e18
            for b in range(i - nb, i + 1): x = min(x, l[b])
            if h[i] - x >= mv * abs(x): s = 1; lo = x; hi = h[i]; hi_i = i; tch = False
            continue
        if h[i] > hi and not tch: hi = h[i]; hi_i = i; continue
        w = hi - lo
        if i - hi_i > TE or l[i] <= lo or h[i] > hi: s = 0; continue
        if l[i] <= hi - q * w: ml = l[i] if not tch else min(ml, l[i]); tch = True
        if tch and c[i] > hi - back * w and c[i] > o[i]:
            sl = min(ml, hi - q * w - .0012 * abs(c[i])); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl - buf * abs(sl), hi - tpq * w, np.nan, np.inf, np.nan); s = 0
    return k
@reg("A060-2", dict(tf=15, mv=.02, nb=8, q=.618, back=.5, te=48, tpq=0., dirn=1), {"tf": (TF, [5, 15, 30, 60]), "mv": ("fast move at least", [.01, .015, .02, .03]), "nb": ("within candles", [4, 8, 16]), "q": ("pull-back level", [.5, .618, .705]), "back": ("entry back above", [.382, .5, .55]), "tpq": ("target: 0 = the high", [-.618, -.272, 0.]), "te": ("setup valid (candles)", [24, 48, 96])},
    "Fast move = at least 2% within two hours; price falls to its 61.8% level, then a green 15-minute candle closes back above the 50% level; stop below the 61.8% line and the dip; target = the high of the move; buys only.")
def a060_2(D, p): return dict(od=sides(D, p, lambda V: K(_fast618, V, p["mv"], p["nb"], p["q"], p["back"], p["te"], BUF, p["tpq"])))
@njit(cache=True, nogil=True)
def _startc(o, h, l, c, e, tf, ph, phi, TE, buf, minleg, out):
    k = 0; used = -1
    for i in range(3, len(c)):
        if phi[i] < 0 or phi[i] == used or not c[i] > ph[i]: continue
        used = phi[i]; x = phi[i]
        for j in range(phi[i], i + 1):
            if l[j] < l[x]: x = j
        z = x
        while z < i and c[z] <= o[z]: z += 1
        px = h[z]
        if c[i] <= px or c[i] - l[x] < minleg * abs(c[i]): continue
        good = True
        for j in range(z + 2, i + 1):
            if l[j] <= px: good = False
        if good: k = put(out, k, e[i], 1, 2, px, e[i] + TE * tf, l[x], np.nan, l[x] - buf * abs(l[x]), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A063-1", dict(tf=5, pv=3, te=60, minleg=0., rr1=2.0), {"tf": (TF, [3, 5, 15, 30]), "pv": ("swing size", [2, 3, 5, 8, 12]), "te": ("limit order kept (candles)", [24, 60, 120]), "minleg": ("smallest move %", [0., .003, .006, .01])},
    "Swings of 3 candles each side, broken by a close on the 5-minute chart; line = the high of the first green candle of the move (low of the first red one for sells); limit order there, kept 5 hours; stop beyond the swing; target 1:2.")
def a063(D, p): return dict(od=sides(D, p, lambda V: (lambda q: K(_startc, V, p["tf"], q[0], q[1], p["te"], BUF, p["minleg"]))(V.piv(p["pv"]))))
@reg("A066-2", dict(tf=1440, te=3, dirn=1), {"tf": (TF, [240, 480, 1440]), "te": ("limit order kept (candles)", [1, 3, 5]), "hs": ("-", [nan])}, "Flip = a green daily candle that closes above the previous day's high; limit order at that high, kept 3 days; stop below the flip candle; out when a day closes below the previous day's low (no exit is given); buys only.", drop=("sess",))
def a066(D, p):
    tf = p["tf"]; B = D.b(tf)
    def f(V):
        ph = lag(V.h); L = (V.c > V.o) & (V.c > ph); x = mk(V, L, V.l - BUF * np.abs(V.l), typ=2, px=ph, bars=p["te"], cdn=V.l); return x
    return dict(od=sides(D, p, f), tf=tf, xl=B.c < lag(B.l), xs=B.c > lag(B.h))
@njit(cache=True, nogil=True)
def _inside(o, h, l, c, e, tf, dh, dl_, life, tgt, buf, out):
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(2, len(dh) + 1):
        if not (dh[d - 1] < dh[d - 2] and dl_[d - 1] > dl_[d - 2]): continue
        H, L, T = dh[d - 1], dl_[d - 1], dh[d - 2]; brk = False; ext = 1e18
        for b in range(d * nb, min(n, (d + life) * nb)):
            if not brk:
                if h[b] > H: break
                if l[b] < L: brk = True; ext = l[b]
            else:
                if h[b] >= H: break
                ext = min(ext, l[b])
            if brk: k = put(out, k, e[b], 1, 1, H, e[b] + tf, np.nan, np.nan, ext - buf * abs(ext), T if tgt == 0 else np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A067-1", dict(tf=15, life=5, tgt=0), {"tf": (TF, [15, 60]), "life": ("days after the inside day", [1, 2, 3, 5]), "tgt": ("target: 0 the day before's extreme, 1 x stop", [0, 1]), "rr1": ("target (x stop)", [nan, nan, 1., 1.5, 2., 3.])},
    "Yesterday's range lies inside the day before's; after one side is broken, an order waits at the other side for up to 5 days; stop beyond the extreme of the first break; target = the day before yesterday's high (low for sells).", drop=("sess",))
def a067(D, p):
    q = dict(p); 
    def f(V): B = V.hview(1440); return K(_inside, V, p["tf"], B.h, B.l, p["life"], 0, BUF)
    return dict(od=sides(D, q, f))
