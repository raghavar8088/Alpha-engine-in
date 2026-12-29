"""Remaining strategies: big candles, order flow, value areas inside the day, session sweeps, gap + CISD family, trend lines, New York box, daily swing trades."""
from strat_d import *
import strat_d
globals().update({k: v for k, v in vars(strat_d).items() if k.startswith('_') and not k.startswith('__')})

# ---- 4-hour big candles (videos 007) and Supertrend with a ladder (010-2): own simulators, same costs
@njit(cache=True, nogil=True)
def _big(o, h, l, c, F, bo, bh, bl, bc, tf, w0, w1, lo, hi, f0, r4, boost, nloss, dirn, gL, gS, out):
    n = min(len(c), w1); k = 0; losses = 0; i = max(w0 // tf, 1); free = w0
    while i < len(bc):
        m0 = (i + 1) * tf
        if m0 >= n: break
        b = bc[i] / bo[i] - 1; sd = 1.0 if b > 0 else -1.0; g = m0 // 30
        if m0 < free or not (lo < abs(b) < hi) or (dirn == 1 and sd < 0) or (dirn == 2 and sd > 0) or not (gL[min(g, len(gL) - 1)] if sd > 0 else gS[min(g, len(gS) - 1)]): i += 1; continue
        stop = bl[i] if sd > 0 else bh[i]; mult = boost if losses >= nloss else 1.0
        E = np.zeros(2); W = np.zeros(2); T = np.full(2, np.nan); H = np.zeros(2); E[0] = o[m0] * (1 + sd * SM); W[0] = f0; ne = 1
        if r4 > 0: T[0] = o[m0] + sd * r4 * abs(o[m0] - stop); H[0] = f0 / 2
        got = -W[0] * FT; fnd = 0.0; worst = 0.0; m = m0; e0 = E[0]; xm = n - 1; px = 0.0; done = False; risk = abs(o[m0] - stop) / o[m0]
        while m < n:
            if m > m0 and m % tf == 0:
                j = m // tf - 1; q = bc[j] / bo[j] - 1
                if sd * q > lo:
                    s2 = bl[j] if sd > 0 else bh[j]
                    if sd * (s2 - stop) > 0: stop = s2
                    if ne == 1 and f0 < 1:
                        E[1] = o[m] * (1 + sd * SM); W[1] = 1 - f0; ne = 2; got -= W[1] * FT
                        if r4 > 0: T[1] = o[m] + sd * r4 * abs(o[m] - stop); H[1] = W[1] / 2
            if m > m0 and m < n: fnd += sd * (W[0] + W[1]) * (F[m] - F[m - 1])
            adv = l[m] if sd > 0 else h[m]; fav = h[m] if sd > 0 else l[m]; z = got - fnd
            for q2 in range(ne): z += W[q2] * sd * (adv / E[q2] - 1)
            if z < worst: worst = z
            if sd * (stop - adv) >= 0:
                px = stop
                if m > m0 and sd * (stop - o[m]) > 0: px = o[m]
                px *= 1 - sd * SS; xm = m; done = True; break
            for q2 in range(ne):
                if T[q2] == T[q2] and H[q2] > 0 and sd * (fav - T[q2]) >= 0: got += H[q2] * (sd * (T[q2] / E[q2] - 1) - FT * T[q2] / E[q2]); W[q2] -= H[q2]; H[q2] = 0
            m += 1
        if not done: px = c[n - 1] * (1 - sd * SM)
        for q2 in range(ne): got += W[q2] * (sd * (px / E[q2] - 1) - FT * px / E[q2])
        r = (got - fnd) * mult; losses = 0 if r > 0 else losses + 1
        if k < len(out): out[k, 0] = m0; out[k, 1] = xm; out[k, 2] = sd; out[k, 3] = e0; out[k, 4] = px; out[k, 5] = r; out[k, 6] = worst * mult; out[k, 7] = 6 if done else 5; out[k, 8] = risk; out[k, 9] = stop; k += 1
        free = xm + 1; i = xm // tf
        if (i + 1) * tf <= xm: i += 1
    return out[:k]
def special_big(D, p, w0, w1):
    tf = p["tf"]; B = D.b(tf); gL, gS = gate(D, p.get("sess", 0), p.get("wk", 0), p.get("trend", 0), p.get("vol", 0)); return _big(D.o, D.h, D.l, D.c, D.F, B.o, B.h, B.l, B.c, tf, w0, w1, p["lo"], p["hi"], p["f0"], p.get("r4", 0.), p.get("boost", 1.), p.get("nl", 5), p.get("dirn", 0), gL, gS, np.empty((D.n // tf + 8, 10)))
_BG = {"tf": (TF, [60, 120, 240, 480, 1440]), "lo": ("candle body above", [.005, .0075, .01, .015, .02]), "hi": ("candle body below", [.02, .03, .05, 9.]), "f0": ("first part of the position", [.5, 1.])}
_SD = ("rr1", "slm", "slf", "ber", "trk", "mh")
@reg("A007-1", dict(tf=240, lo=.01, hi=.03, f0=.5), _BG, "Exactly as taught: 4-hour candles with a 1-3% body, half the account at the next open, the other half after the next same-colour candle above 1%; stop behind the signal candle, moved behind each new such candle; stop on touch.", drop=_SD, kind="special")
def a007_1(D, p): return dict(sim=special_big)
@reg("A007-2", dict(tf=240, lo=.01, hi=.03, f0=.5, r4=4., boost=5., nl=5), {**_BG, "r4": ("half of each part closed at (x stop)", [2., 3., 4., 6.]), "boost": ("size after a losing row (x)", [1., 2., 3., 5.]), "nl": ("losing trades in a row", [3, 5, 7])}, "As taught: the basic version plus half of each part closed at 1:4, and five times the size (5x the account) after five losses in a row, until a trade wins.", drop=_SD, kind="special")
def a007_2(D, p): return dict(sim=special_big)
@njit(cache=True, nogil=True)
def _ladder(o, h, l, c, F, d, tf, w0, w1, step, small, tp, reent, dirn, gL, gS, out):
    n = min(len(c), w1); k = 0; free = w0; i = max(w0 // tf, 1); NL = int(round(tp / step)) if tp < 5 else 50
    opn = np.zeros(64, np.bool_)
    while i < len(d):
        m0 = (i + 1) * tf
        if m0 >= n: break
        sd = float(d[i]); g = m0 // 30; new = d[i] != d[i - 1]
        if m0 < free or sd == 0 or not (new or reent) or (dirn == 1 and sd < 0) or (dirn == 2 and sd > 0) or not (gL[min(g, len(gL) - 1)] if sd > 0 else gS[min(g, len(gS) - 1)]): i += 1; continue
        raw = o[m0]; ep = raw * (1 + sd * SM); got = -FT; opn[:] = False; fnd = 0.0; ns = 0; worst = 0.0; m = m0; xm = n - 1; why = 5; px = 0.0; ended = False
        while m < n:
            if m > m0:
                fnd += (sd - sd * small * ns) * (F[m] - F[m - 1])
                if m % tf == 0 and d[m // tf - 1] == -sd: px = o[m] * (1 - sd * SM); xm = m; why = 3; ended = True; break
            fav = h[m] if sd > 0 else l[m]; adv = l[m] if sd > 0 else h[m]
            for q in range(1, min(NL, 63)):                                      # small opposite trades: opened at +q steps, closed one step back
                a = raw * (1 + sd * q * step); b = a * (1 - sd * step)
                if opn[q]:
                    if sd * (b - adv) > 0: got += small * (sd * (a - b) / a - FT * b / a); opn[q] = False; ns -= 1
                elif m > m0 and sd * (fav - a) > 0: got -= small * FM; opn[q] = True; ns += 1
            z = got - fnd + sd * (adv / ep - 1)
            for q in range(1, min(NL, 63)):
                if opn[q]: a = raw * (1 + sd * q * step); z += small * sd * (a - adv) / a
            if z < worst: worst = z
            if tp < 5 and sd * (fav - raw * (1 + sd * tp)) >= 0: px = raw * (1 + sd * tp); xm = m; why = 2; ended = True; break
            m += 1
        if not ended: px = c[n - 1] * (1 - sd * SM)
        got += sd * (px / ep - 1) - FT * px / ep
        for q in range(1, min(NL, 63)):
            if opn[q]: a = raw * (1 + sd * q * step); x = px * (1 + sd * 2 * SM) if why != 2 else px; got += small * (sd * (a - x) / a - FT * x / a)
        if k < len(out): out[k, 0] = m0; out[k, 1] = xm; out[k, 2] = sd; out[k, 3] = ep; out[k, 4] = px; out[k, 5] = got - fnd; out[k, 6] = worst; out[k, 7] = why; out[k, 8] = np.nan; k += 1
        free = xm if why == 3 else xm + 1; i = max(i + 1, (free + tf - 1) // tf - 1)
    return out[:k]
def special_ladder(D, p, w0, w1):
    tf = p["tf"]; d = D.st(tf, p["n"], p["m"])[1]; gL, gS = gate(D, p.get("sess", 0), p.get("wk", 0), p.get("trend", 0), p.get("vol", 0)); return _ladder(D.o, D.h, D.l, D.c, D.F, d, tf, w0, w1, p["step"], p["small"], p["tp"], p["re"], p.get("dirn", 0), gL, gS, np.empty((D.n // tf + 8, 9)))
@reg("A010-2", dict(tf=240, n=10, m=3.0, step=.01, small=.1, tp=.10, re=1), {"tf": (TF, [60, 120, 240, 480, 1440]), "n": ("ATR length", [7, 10, 14, 20]), "m": ("Supertrend factor", [2., 2.5, 3., 4., 5.]), "step": ("ladder step", [.005, .01, .02]), "small": ("size of each small trade", [.05, .1, .2]), "tp": ("target %", [.05, .1, .15, .2]), "re": ("enter again after the target", [0, 1])},
    "Supertrend 10 / 3 on 4 hours with the whole account; at every further 1% in favour an opposite trade of a tenth of the size, closed 1% back and opened again; everything closed at 10% or when the Supertrend turns; both on the same Bitcoin perpetual (the video uses two pairs).", drop=_SD, kind="special")
def a010_2(D, p): return dict(sim=special_ladder)

# ---- order blocks with a sweep and a pin bar
@njit(cache=True, nogil=True)
def _obz(o, h, l, c, ph, phi, zt, zl):
    used = -1; a = b = np.nan
    for i in range(1, len(c)):
        if a == a and c[i] < b: a = b = np.nan
        if phi[i] >= 0 and phi[i] != used and c[i] > ph[i]:
            used = phi[i]; x = phi[i]
            for j in range(phi[i], i + 1):
                if l[j] < l[x]: x = j
            z = x
            while z > x - 10 and z > 0 and c[z] >= o[z]: z -= 1
            if c[z] < o[z]: a = h[z]; b = min(l[x], l[z])
        zt[i] = a; zl[i] = b
    return zt, zl
def obzone(V, H, pv):
    def f(): W = V.hview(H); q = W.piv(pv); a, b = _obz(W.o, W.h, W.l, W.c, q[0], q[1], np.full(W.n, nan), np.full(W.n, nan)); return V.D.htf(V.tf, a, H), V.D.htf(V.tf, b, H)
    return V.D.memo(("obz", V.tf, V.sg, H, pv), f)
@reg("A121-2", dict(tf=5, ht=15, pv=5, mp=2, wick=.5, te=3, rr1=3.0, ber=1.0, dirn=1), {"tf": (TF, [5, 15]), "ht": ("zone chart (min)", [15, 60, 240]), "pv": ("swing size", [3, 5, 8]), "mp": ("minor swing size", [1, 2, 3]), "wick": ("wick share of the candle", [0., .35, .5, .65]), "te": ("candles to trigger", [2, 3, 6])},
    "Order block = the last red 15-minute candle before a move that broke a swing high (5 candles each side); a small 5-minute low is swept inside it; pin bar with half its length as wick, order above its high for 3 candles; stop below it; target 1:3 (none is given); stop to entry at 1:1; buys only.")
def a121(D, p):
    def f(V):
        a, b = obzone(V, p["ht"], p["pv"]); m = V.piv(p["mp"])[4]; L = (V.l <= a) & (V.c > b) & (V.l < lag(m)) & (V.c > lag(m)) & (V.c > V.o) & bpin(V, p["wick"]); return mk(V, L, V.l - BUF * np.abs(V.l), typ=1, px=V.h, bars=p["te"], cdn=V.l)
    return dict(od=sides(D, p, f))

# ---- bias ideas of video 129
@reg("A129-1", dict(tf=1440, hold=1, slx=0), {"tf": (TF, [240, 480, 720, 1440]), "hold": ("candles held at most", [1, 2, 3, 5]), "slx": ("stop: 0 yesterday's far side, 1 its middle", [0, 1]), "body": ("strong candle: body share", [0., .5, .7])},
    "Entry at 5:30 am India when yesterday closed beyond the high or low of the day before; stop at yesterday's other extreme (none is given); out after 24 hours.", drop=("sess", "mh"))
def a129_1(D, p):
    def f(V): r = V.h - V.l; L = (V.c > lag(V.h)) & (V.c - V.o >= p.get("body", 0.) * r); s = V.l if not p["slx"] else (V.h + V.l) / 2; return mk(V, L, s - BUF * np.abs(s), tx=V.e + p["hold"] * V.tf - 1.0)
    return dict(od=sides(D, p, f))
@reg("A129-2", dict(tf=60, pv=10, mn=0., within=2, age=20160, hold=0), {**_TR, "tf": (TF, [15, 60, 240]), "pv": ("swing size", [5, 8, 10, 15]), "within": ("closes back within (candles)", [1, 2, 4]), "age": ("level no older than (min)", [4320, 10080, 20160])},
    "Level = the last 1-hour swing (10 candles each side); swept and closed back inside within 2 candles: trade at that close; stop beyond the sweep; target = the last opposite swing (2 times the stop if that is closer than 1:1); stop and target are not given.")
def a129_2(D, p): return a054_1(D, p)
@njit(cache=True, nogil=True)
def _lsweep(o, h, l, c, e, L, id_, ok, within, body, slm, sln, buf, tx, out):
    """First poke below a level (once per id), closed back above within `within` candles: buy at that close."""
    k = 0; used = -1.0; s = 0; ext = lv = 0.0; t = 0; cur = -1.0
    for i in range(1, len(c)):
        if not L[i] == L[i]: continue
        if id_[i] != cur: cur = id_[i]; s = 0; lv = L[i]
        if s == 0 and cur != used and l[i] < lv and c[i - 1] >= lv: s = 1; ext = l[i]; t = i; used = cur
        if s == 1:
            ext = min(ext, l[i])
            if i - t >= within: s = 0; continue
            if c[i] > lv and c[i] > o[i] and c[i] - o[i] >= body * (h[i] - l[i]):
                s = 0
                if ok[i]:
                    x = ext
                    if slm == 1: x = min(l[i], ext if sln else l[i])
                    k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, x - buf * abs(x), np.nan, np.nan, tx[i], np.nan)
    return k
SES2 = ((0, 540), (420, 960), (780, 1320))
def lastsess(V):
    """High and low (in the view) of the last finished session (Asia 0-9, London 7-16, New York 13-22 UTC) and its number."""
    def f():
        D = V.D; m = D.n // 1440 + 1; d = np.arange(m, dtype=np.int64) * 1440; A = np.concatenate([d + a for a, _ in SES2]); Z = np.concatenate([d + b for _, b in SES2]); k = np.argsort(Z, kind="stable"); A, Z = A[k], Z[k]; q = Z <= D.n; A, Z = A[q], Z[q]; S = 15
        B = V.hview(S); hi = np.array([B.h[a // S:z // S].max() for a, z in zip(A, Z)]); lo = np.array([B.l[a // S:z // S].min() for a, z in zip(A, Z)]); i = np.searchsorted(Z, V.e, side="right") - 1; g = lambda x: np.where(i >= 0, x[np.maximum(i, 0)], nan); return g(hi), g(lo), i.astype(np.float64)
    return V.D.memo(("lses", V.tf, V.sg), f)
@reg("A129-3", dict(tf=15, within=2, body=0., rr1=2.0), {"tf": (TF, [5, 15, 30]), "within": ("closes back within (candles)", [1, 2, 4, 8]), "body": ("strong candle: body share", [0., .3, .5])},
    "Sessions in UTC: Asia 0-9, London 7-16, New York 13-22; the first poke beyond the last finished session's high or low that closes back inside within 2 candles; stop beyond the poke; target 1:2 (stop, target and entry are not given).")
def a129_3(D, p):
    def f(V): hi, lo, i = lastsess(V); return K(_lsweep, V, lo, i, np.ones(V.n, bool), p["within"], p["body"], 0, 0, BUF, np.full(V.n, inf))
    return dict(od=sides(D, p, f))

# ---- order flow (Binance perpetual's buy minus sell volume)
def fl(V): d, v = V.D.flow(V.tf); return V.sg * d, v
_OF = {"tf": (TF, [5, 15, 30, 60, 240]), "sw": ("stop behind last candles", [2, 4, 8, 16])}
@reg("A348-1", dict(tf=15, n=4, x=.05, sw=4, rr1=2.0), {**_OF, "n": ("candles in a row", [3, 4, 5, 6]), "x": ("one-sided by at least (share of volume)", [0., .05, .1, .15])},
    "Delta = Binance perpetual taker buys minus sells, 15-minute candles; four candles in a row with sellers ahead (together at least 5% of volume), but the close is not lower than before them: buy; stop below those candles; target 1:2 (entry, stop and target are not given).")
def a348_1(D, p):
    def f(V): d, v = fl(V); n = p["n"]; L = (rsum(d < 0, n) == n) & (rsum(d, n) <= -p["x"] * rsum(v, n)) & (V.c >= lag(V.c, n)); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("A348-2", dict(tf=15, x=1.0, sw=4, rr1=2.0), {**_OF, "x": ("first delta at least (x normal)", [.5, 1., 1.5, 2.5])},
    "Same delta; three candles of shrinking selling (the first at least normal size), then a candle with buyers ahead: buy; stop below the four candles; target 1:2 (not given).")
def a348_2(D, p):
    def f(V): d, v = fl(V); a = V.D.memo(("ad", V.tf), lambda: sma(np.abs(np.nan_to_num(d)), 50)); L = (lag(d, 3) < lag(d, 2)) & (lag(d, 2) < lag(d)) & (lag(d) < 0) & (d > 0) & (-lag(d, 3) >= p["x"] * lag(a, 4)); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("A348-6", dict(tf=15, pv=3, gap=60, rr1=2.0), {"tf": (TF, [5, 15, 30, 60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "gap": ("most candles between the two swings", [30, 60, 120])},
    "Same delta, added up over time; price makes a lower swing low (3 candles each side) while the running delta is higher than at the last low: buy when the swing is confirmed; stop below it; target 1:2 (not given).")
def a348_6(D, p):
    def f(V):
        d, v = fl(V); cv = np.cumsum(np.nan_to_num(d)); ok = np.isfinite(d); q = V.piv(p["pv"]); a, b = q[5], q[7]; new = (a != lag(a, 1, -1)) & (b >= 0) & (np.arange(V.n) - a == p["pv"]) & (a - b <= p["gap"]) & ok
        L = new & (q[4] < q[6]) & (cv[np.maximum(a, 0)] > cv[np.maximum(b, 0)]); return mk(V, L, q[4] - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _devva(h, l, v, tf, pct, rb, n):
    """Volume profile of the day so far at each candle's close: poc, vah, val (rows of rb x price)."""
    out = np.full((3, n), np.nan); H = np.zeros(4000)
    for i in range(n):
        a = i * tf; q = a % 1440
        if q == 0:
            w = rb * (h[a] + l[a]) / 2; base = (h[a] + l[a]) / 2 - 2000 * w; H[:] = 0; x0 = 3999; x1 = 0; tot = 0.0
        for m in range(a, a + tf):
            x = min(max(int((l[m] - base) / w), 0), 3999); y = min(max(int((h[m] - base) / w), 0), 3999); z = v[m] / (y - x + 1)
            for k in range(x, y + 1): H[k] += z
            x0 = min(x0, x); x1 = max(x1, y); tot += v[m]
        if tot <= 0: continue
        p = x0
        for k in range(x0, x1 + 1):
            if H[k] > H[p]: p = k
        s = H[p]; x = y = p
        while s < pct * tot and (x > x0 or y < x1):
            dn = H[x - 1] if x > x0 else -1.0; up = H[y + 1] if y < x1 else -1.0
            if up >= dn: y += 1; s += up
            else: x -= 1; s += dn
        out[0, i] = base + (p + .5) * w; out[1, i] = base + (y + 1) * w; out[2, i] = base + x * w
    return out
def devva(V, pct):
    q = V.D.memo(("dva", V.tf, pct), lambda: _devva(V.D.h, V.D.l, V.D.v, V.tf, pct, .0005, V.n)); return (q[0], q[1], q[2]) if V.sg > 0 else (-q[0], -q[2], -q[1])
@reg("A348-4", dict(tf=15, pct=.7, frm=240, sw=2, rr1=2.0), {"tf": (TF, [5, 15, 30]), "pct": ("value area share", [.6, .7, .8]), "frm": ("minutes after 5:30 am India", [120, 240, 480]), "sw": ("stop behind last candles", [1, 2, 4, 8]), "poc": ("target the busiest price", [0, 1])},
    "Profile of the day so far (from 5:30 am India, 70% value area), from 4 hours after its start; a 15-minute candle dips to the lower edge and closes back above it in the right colour: buy; stop below the last 2 candles; target 1:2 (not given).")
def a348_4(D, p):
    def f(V):
        poc, vah, val = devva(V, p["pct"]); v1 = lag(val); L = (V.l <= v1) & (V.c > v1) & (V.c > V.o) & (lag(V.c) > v1) & (V.e % 1440 >= p["frm"] + V.tf); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c), lag(poc) if p.get("poc") else nan)
    return dict(od=sides(D, p, f))
@reg("B037-3", dict(tf=15, pct=.7, frm=240, x=.05, ber=1.0), {"tf": (TF, [5, 15, 30]), "pct": ("value area share", [.6, .7, .8]), "frm": ("minutes after 5:30 am India", [120, 240, 480]), "x": ("one-sided by at least (share of volume)", [0., .05, .1])},
    "Balanced day = busiest price of the day so far in the middle 40% of its value area; heavy selling (5% of volume over two candles, Binance delta) below the lower edge, then a candle with buyers ahead closes back inside: buy; stop below; target = the area's other edge; stop to entry at 1:1.")
def b037_3(D, p):
    def f(V):
        poc, vah, val = (lag(x) for x in devva(V, p["pct"])); d, v = fl(V); w = vah - val; bal = np.abs(poc - (vah + val) / 2) <= .2 * w; d2 = lag(rsum(np.nan_to_num(d), 2)); v2 = lag(rsum(np.nan_to_num(v), 2))
        L = bal & (V.lo(3) < val) & (V.c > val) & (V.c > V.o) & (d > 0) & (d2 <= -p["x"] * v2) & (lag(V.c) <= val + .15 * w) & (V.e % 1440 >= p["frm"]); return mk(V, L, V.lo(3) - BUF * np.abs(V.c), vah)
    return dict(od=sides(D, p, f))
def candleprof(D, tf, pct):
    def f(): m = D.n // tf; a = np.arange(m, dtype=np.int64) * tf; r = span_profiles(D.h, D.l, D.v, a, a + tf, 12, pct); return r[0], r[1], r[2]
    return D.memo(("cprof", tf, pct), f)
@reg("B037-1", dict(tf=5, pct=.7, te=2, vw=1, rr1=1.0), {"tf": (TF, [5, 15, 30, 60]), "pct": ("value area share", [.6, .7, .8]), "te": ("limit order kept (candles)", [1, 2, 4]), "vw": ("only on the right side of the day's VWAP", [0, 1])},
    "Value area of each 5-minute candle from its one-minute bars; it lies above that of the candle before, the candle is green and buyers are ahead (Binance delta), price above the day's VWAP; limit order at its busiest price for 2 candles; stop below its value area; target 1:1.")
def b037_1(D, p):
    poc, vah, val = candleprof(D, p["tf"], p["pct"]); w = D.vwap(p["tf"])[0]
    def f(V):
        P, H, Lw = (poc, vah, val) if V.sg > 0 else (-poc, -val, -vah); d, v = fl(V); L = (H > lag(H)) & (Lw > lag(Lw)) & (V.c > V.o) & (d > 0) & (P < V.c)
        if p["vw"]: L &= V.c > V.sg * w
        return mk(V, L, Lw - BUF * np.abs(V.c), typ=2, px=P, bars=p["te"])
    return dict(od=sides(D, p, f))
@reg("B171-1", dict(tf=15, sw=4, rr1=2.0, mv=0.), {**_OF, "mv": ("price fell at least (x ATR)", [0., .5, 1.])}, "Binance delta over three candles: price still closes lower, but selling shrinks and turns into buying: buy at the third close; stop below the last 4 candles; target 1:2 (entry, stop and target are not given).")
def b171_1(D, p):
    def f(V): d, v = fl(V); L = (lag(d, 2) < lag(d)) & (lag(d) < d) & (lag(d, 2) < 0) & (d > 0) & (V.c < lag(V.c, 3)) & (lag(V.c, 3) - V.c >= p["mv"] * V.atr()); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("B171-2", dict(tf=15, vr=2.0, x=.1, body=.3, sw=1, rr1=2.0), {**_OF, "vr": ("volume (x average)", [1.5, 2., 3.]), "x": ("one-sided by at least (share of volume)", [.05, .1, .2]), "body": ("body at most (share of the candle)", [.2, .3, .5]), "sw": ("stop behind last candles", [1, 3, 6])},
    "One 15-minute candle with twice the normal volume and sellers ahead by 10% of it (Binance), but a body below 30% of its range: buy at its close; stop below it; target 1:2 (not given).")
def b171_2(D, p):
    def f(V): d, v = fl(V); a = V.D.memo(("av", V.tf), lambda: sma(np.nan_to_num(v), 50)); r = V.h - V.l; L = (v >= p["vr"] * lag(a)) & (d <= -p["x"] * v) & (np.abs(V.c - V.o) <= p["body"] * r); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("B171-3", dict(tf=15, tn=12, mv=2.0, vr=.6, x=.05, sw=6, rr1=2.0), {**_OF, "tn": ("trend over candles", [8, 12, 24]), "mv": ("trend at least (x ATR)", [1.5, 2., 3.]), "vr": ("volume below (x average)", [.5, .6, .8])},
    "A fall of at least 2 ATR over 12 candles, then two 15-minute candles with volume below 60% of normal and nearly balanced delta (Binance): buy; stop below the last 6 candles; target 1:2 (not given).")
def b171_3(D, p):
    def f(V): d, v = fl(V); a = V.D.memo(("av", V.tf), lambda: sma(np.nan_to_num(v), 50)); q = (v < p["vr"] * lag(a)) & (np.abs(d) <= p["x"] * v); L = q & lag(q, 1, False).astype(bool) & ~lag(q, 2, False).astype(bool) & (lag(V.c, p["tn"]) - V.c >= p["mv"] * V.atr()); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))

# ---- lines and candles of the day
@reg("A375-1", dict(tf=3, first=6, te=3, near=.0005, maxs=.01, rr1=2.0), {"tf": (TF, [3, 5, 15]), "first": ("profile over the first minutes", [6, 15, 30, 60]), "te": ("candles to trigger", [1, 3, 6]), "near": ("candle starts within this distance of the line", [.0005, .001, .003, 9.]), "maxs": ("largest stop %", [.005, .01, .02])},
    "Line = busiest price of the first 6 minutes after 5:30 am India, used all day; a green 3-minute candle that starts at the line closes above it, order at its high for 3 candles; stop at its low; target 1:2 (not given); stops above 1% are skipped.", minutes=True)
def a375(D, p):
    def g(): m = D.n // 1440 + 1; a = np.arange(m, dtype=np.int64) * 1440; a = a[a + p["first"] <= D.n]; return span_profiles(D.h, D.l, D.v, a, a + p["first"], 20, .7)[0]
    line = D.memo(("fpoc", p["first"]), g)
    def f(V):
        d = (V.e - 1) // 1440; x = V.sg * line[np.minimum(d, len(line) - 1)]; q = V.e % 1440; L = (V.c > x) & (V.c > V.o) & (V.l <= x + p["near"] * np.abs(x)) & ((V.e - 1) % 1440 + 1 - V.tf >= p["first"]) & (V.h - V.l <= p["maxs"] * np.abs(V.c)); return mk(V, L, V.l - .0001 * np.abs(V.l), typ=1, px=V.h, bars=p["te"], cdn=V.l)
    return dict(od=sides(D, p, f))
@reg("A418-3", dict(tf=15, pv=10, kb=1.2, hold=1440, dirn=1), {"tf": (TF, [5, 15, 30, 60, 240]), "pv": ("swing size", [5, 10, 20]), "kb": ("breakout body (x ATR)", [.8, 1.2, 2.]), "hold": ("longest hold (min)", [480, 1440, 4320])},
    "Resistance = last 15-minute swing high (10 candles each side); a candle with a body of at least 1.2 ATR closes above it and leaves a gap: buy at the next candle's close; stop just below the gap; out after 24 hours (no target is given); buys only.", drop=("mh",))
def a418_3(D, p):
    def f(V):
        q = V.piv(p["pv"]); lv = lag(q[0]); b = lag(V.c) - lag(V.o); L = (b >= p["kb"] * lag(V.atr(), 2)) & (lag(V.c) > lv) & (lag(V.c, 2) <= lv) & (V.l > lag(V.h, 2)); s = lag(V.h, 2); return mk(V, L, s - .0003 * np.abs(s), tx=V.e + float(p["hold"]))
    return dict(od=sides(D, p, f))
@reg("A442-1", dict(tf=5, N=10, ka=2.0, wk_=.1, te=5, lev=.5, rr1=1.0, f1=.5, bea=1, tlm=2), {"tf": (TF, [3, 5, 15, 60]), "N": ("biggest of the last candles", [5, 10, 20]), "ka": ("or candle at least (x ATR)", [1.5, 2., 3.]), "wk_": ("closing wick at most (share)", [.05, .1, .2]), "te": ("candles to trigger", [2, 5, 10]), "lev": ("stop at this share of the candle", [.5, .75, 1.]), "f1": ("part closed at target 1", [.5, 1.]), "tlm": ("trail behind each candle after target 1", [0, 2])},
    "5-minute chart; signal candle = bigger than the last 10 or at least 2 ATR, with a closing wick of at most 10%; order at its high for 5 candles; stop just below its middle; half out at 1:1, stop to entry, rest trailed behind each finished candle.")
def a442(D, p):
    B = D.b(p["tf"])
    def f(V): r = V.h - V.l; mx = V.D.memo(("mxr", V.tf, p["N"]), lambda: hhv(V.B.h - V.B.l, p["N"])); L = (V.c > V.o) & ((r > lag(mx)) | (r >= p["ka"] * lag(V.atr()))) & (V.h - V.c <= p["wk_"] * r) & (r > 0); s = V.h - p["lev"] * r; return mk(V, L, s - BUF * np.abs(s), typ=1, px=V.h, bars=p["te"], cdn=s)
    return dict(od=sides(D, p, f), tf=p["tf"], tl=B.l, ts=B.h)
@njit(cache=True, nogil=True)
def _noon(o, h, l, c, e, tf, s0, ln, end, half, sln, buf, out):
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(n // nb + 1):
        a = d * nb + s0 // tf; z = a + ln // tf
        if z >= n: break
        hi = -1e18; lo = 1e18
        for b in range(a, z): hi = max(hi, h[b]); lo = min(lo, l[b])
        if c[z - 1] >= o[a]: continue                                       # buys need a falling candle (sells a rising one)
        for b in range(z, min(n, d * nb + end // tf)):
            if c[b] > hi:
                s = 1e18
                for j in range(b - sln + 1, b + 1): s = min(s, l[j])
                k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, s - buf * abs(s), np.nan, np.nan, (d * nb) * tf + end, np.nan); break
    return k
@reg("A464-1", dict(tf=5, s0=435, ln=30, end=1110, sln=2, rr1=3.0), {"tf": (TF, [5, 15]), "s0": ("candle starts (min after 5:30 am India)", [0, 120, 435, 450, 480, 720, 780, 840]), "ln": ("candle length (min)", [15, 30, 60]), "end": ("closed at (min after 5:30 am India)", [720, 1110, 1425]), "sln": ("stop behind last candles", [1, 2, 4, 8])},
    "Candle 12:45-1:15 pm India; red candle and a 5-minute close above its high: buy; green candle and a close below its low: sell; stop behind the last two 5-minute candles; target 1:3 (not given); closed at midnight; the speaker's Renko indicator is left out.", drop=("sess", "mh"))
def a464(D, p):
    def f(V): od = K(_noon, V, p["tf"], p["s0"], p["ln"], max(p["end"], p["s0"] + p["ln"] + 60), 0, p["sln"], BUF); return od
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _zones(o, h, l, c, e, tf, L, R, look, gapk, slk, tgt, out):
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(21, n // nb + 1):
        z = d * nb
        if z >= n + 0 and z > n: break
        op = c[z - 1]; adr = 0.0
        for q in range(d - 20, d):
            hi = -1e18; lo = 1e18
            for b in range(q * nb, (q + 1) * nb): hi = max(hi, h[b]); lo = min(lo, l[b])
            adr += (hi - lo) / 20
        dem = sup = np.nan; b = z - 1 - R
        while b > max(L, z - look) and not (dem == dem and sup == sup):
            if not dem == dem and l[b] < op:
                ok = True
                for j in range(b - L, b + R + 1):
                    if l[j] < l[b]: ok = False; break
                if ok: dem = l[b]
            if not sup == sup and h[b] > op:
                ok = True
                for j in range(b - L, b + R + 1):
                    if h[j] > h[b]: ok = False; break
                if ok: sup = h[b]
            b -= 1
        if not (dem == dem and sup == sup) or sup - dem < gapk * adr: continue
        k = put(out, k, e[z - 1], 1, 2, dem, e[z - 1] + 1440, np.nan, np.nan, dem - slk * adr, op if tgt == 0 else sup, np.nan, e[z - 1] + 1439, np.nan)
    return k
@reg("A482-2", dict(tf=15, pv=10, look=480, gapk=.5, slk=.3, tgt=1), {"tf": (TF, [15, 60]), "pv": ("swing size", [5, 10, 20]), "look": ("swings from last candles", [200, 480]), "gapk": ("zones at least apart (x daily range)", [.3, .5, 1.]), "slk": ("stop (x daily range)", [.15, .3, .6]), "tgt": ("target: 0 the open, 1 the other zone", [0, 1])},
    "At 5:30 am India: demand = the last 15-minute swing low (10 candles each side) below the open, supply = the last swing high above it, at least half a normal daily range apart; limit orders at both for the day; stop 0.3 daily ranges beyond; target = the other zone; closed after 24 hours (entry, stop and target are not given).", drop=("sess", "mh"))
def a482_2(D, p): return dict(od=sides(D, p, lambda V: K(_zones, V, p["tf"], p["pv"], p["pv"], p["look"], p["gapk"], p["slk"], p["tgt"])))

# ---- gap + CISD family (videos 019, 005, 067)
def gapzone(V, H, kb):
    def f():
        W = V.hview(H); a = ab(W); g = np.zeros(W.n, bool); g[2:] = (W.l[2:] > W.h[:-2]) & (W.c[1:-1] - W.o[1:-1] >= kb * np.nan_to_num(a[:-2], nan=1e18)); x = np.full(V.n, nan); return _areas(V.h, V.l, V.c, V.e, W.l[g], W.h[np.flatnonzero(g) - 2], W.e[g], x, x, 0., np.zeros(V.n, bool))
    return V.D.memo(("gapz", V.tf, V.sg, H, kb), f)
@reg("B005-1", dict(tf=5, ht=60, gt=15, pv=3, kb=1.0, sp=3, f1=.5, bea=1, rr2=3.0, dirn=2), {"tf": (TF, [3, 5, 15]), "ht": ("bias chart (min)", [60, 240]), "gt": ("gap chart (min)", [5, 15, 60]), "pv": ("bias swing size", [2, 3, 5, 8]), "kb": ("gap candle bigger than (x normal body)", [1., 1.5, 2.]), "sp": ("stop swing size (15 min)", [2, 3, 5]), "f1": ("part closed at target 1", [.5, 1.]), "rr2": ("second target", [3., 4., 6.])},
    "Bias = the last broken 1-hour swing (3 candles each side) was a low; price rises into an open 15-minute gap and a red 5-minute candle closes: sell; stop above the last 15-minute swing high; half out at the last 15-minute low, stop to entry, rest at 1:3; sells only.")
def b005(D, p):
    def f(V):
        st = V.htf(V.struct(p["pv"], None, p["ht"])[0].astype(np.float64), p["ht"]); z = rsum(gapzone(V, max(p["gt"], p["tf"]), p["kb"]), 3) > 0; q = V.piv(p["sp"], None, 15); s, t = V.htf(q[4], 15), V.htf(q[0], 15); s = np.where(s < V.lo(3), s, V.lo(3)); L = (st > 0) & z & (V.c < V.o * 0 + V.c + 1) & (V.c > V.o) & (lag(V.c) <= lag(V.o)) & (t > V.c)
        return mk(V, L, s - BUF * np.abs(V.c), t)
    return dict(od=sides(D, p, f))
_CG = {"tf": (TF, [15, 30, 60, 240]), "kb": ("gap candle bigger than (x normal body)", [1., 1.5, 2., 3.]), "life": ("gap valid (candles)", [30, 60, 120, 240]), "w": ("candles to the confirmation", [6, 12, 24]), "te": ("limit order kept (candles)", [6, 12, 24])}
@reg("B019-1", dict(tf=60, pv=3, kb=1.5, life=120, w=12, te=12, now=0, rr1=2.0), {**_CG, "pv": ("trend swing size", [2, 3, 5, 8]), "now": ("enter at the confirming close, no retest", [0, 1])},
    "1-hour chart; trend = last broken swing (3 candles each side); gap by a candle with 1.5 times the normal body, first touch within 120 candles; line at the open of the last run against the trend; a close across it, then a limit order at the line for 12 candles; stop beyond the swing; target 1:2.")
def b019_1(D, p):
    def f(V):
        E = EVK(_taps, V, p["tf"], ab(V), p["kb"], p["life"], p["w"] * p["tf"] * 2); st = V.struct(p["pv"])[0]; E = E[st[(E[:, 1] // p["tf"]).astype(np.int64) - 1] > 0] if len(E) else E; E = E[np.argsort(E[:, 0], kind="stable")]; return K(cisd_ev, V, p["tf"], E, p["w"], p["te"], BUF, p["now"])
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _cisdev(o, h, l, c, e, tf, N, st, W, run, life, out):
    """In a downtrend: new low of N candles after a fast fall; a close above the open of that fall confirms; the event starts the search for the gap."""
    k = 0; x = -1; line = np.nan
    for i in range(N, len(c)):
        new = True
        for j in range(i - N, i):
            if l[j] < l[i]: new = False; break
        if new:
            m = i
            if c[m] >= o[m]: m -= 1
            z = m
            while z > 1 and c[z - 1] < o[z - 1]: z -= 1
            if c[m] < o[m] and m - z + 1 >= run and st[i] < 0: x = i; line = o[z]
            else: x = -1
            continue
        if x >= 0:
            if i - x > W: x = -1
            elif c[i] > line: k = ev(out, k, e[i], e[x] - tf, l[x], np.nan, e[i] + life * tf, np.nan); x = -1
    return k
@reg("B019-2", dict(tf=60, N=20, pv=3, run=2, w=24, find=6, kb=1.0, frac=0., te=48, rr1=2.0, dirn=1), {**_FVG, "tf": (TF, [15, 30, 60, 240]), "N": ("low of the last candles", [10, 20, 40]), "pv": ("trend swing size", [2, 3, 5]), "run": ("falling candles before the low", [1, 2, 3]), "w": ("candles to the confirmation", [12, 24, 48])},
    "1-hour chart in a downtrend; after a low made by at least 2 falling candles in a row, a close above the start of that fall confirms the turn; limit order at the gap left by the rise, kept 48 candles; stop below the low; target 1:2; buys only.")
def b019_2(D, p):
    def f(V): E = EVK(_cisdev, V, p["tf"], p["N"], V.struct(p["pv"])[0], p["w"], p["run"], p["find"]); return K(fvg_ev, V, p["tf"], ab(V), E, p["kb"], p["frac"], p["te"], BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _invgap(o, h, l, c, e, tf, av, kb, life, W, TE, mode, buf, out):
    """mode 0: a gap down that a close breaks upward becomes support; mode 1: it must also overlap a new gap up (balanced range). CISD line must be passed too."""
    k = 0; n = len(c); G = np.empty(60, np.int64); m = 0
    for i in range(22, n):
        w = 0
        for a in range(m):
            g = G[a]
            if i - g > life: continue
            top = l[g - 2]; bot = h[g]; hit = False; zt = 0.0
            if mode == 0: hit = c[i] > top; zt = top
            else:
                if l[i] > h[i - 2] and i - 2 >= g - 1:
                    lo2 = max(bot, h[i - 2]); hi2 = min(top, l[i])
                    if hi2 > lo2: hit = True; zt = hi2
            if not hit: G[w] = g; w += 1; continue
            x = g
            for j in range(g, i + 1):
                if l[j] < l[x]: x = j
            q = x
            if c[q] >= o[q]: q -= 1
            if c[q] >= o[q]: q -= 1
            if c[q] < o[q]:
                while q > 1 and c[q - 1] < o[q - 1]: q -= 1
                line = o[q]
            else: line = h[x]
            b = i
            while b < min(n, i + W):
                if l[b] < l[x]: break
                if b > i and l[b] <= zt: break                                    # first tap came before the confirmation
                if c[b] > line and c[b] > zt:
                    k = put(out, k, e[b], 1, 2, zt, e[b] + TE * tf, l[x], np.nan, l[x] - buf * abs(l[x]), np.nan, np.nan, np.inf, np.nan); break
                b += 1
        m = w
        if h[i] < l[i - 2] and o[i - 1] - c[i - 1] >= kb * av[i - 2] and m < 60: G[m] = i; m += 1
    return k
@reg("B019-3", dict(tf=60, kb=1.5, life=60, w=12, te=24, rr1=2.0), {**_CG, "te": ("limit order kept (candles)", [12, 24, 48])},
    "1-hour chart; a gap down (candle body 1.5 times normal) is broken by a close above it within 60 candles and price also closes above the start of the last fall: limit order at the top of the broken gap for 24 candles, first touch only; stop below the low; target 1:2.")
def b019_3(D, p): return dict(od=sides(D, p, lambda V: od_sort(K(_invgap, V, p["tf"], ab(V), p["kb"], p["life"], p["w"], p["te"], 0, BUF))))
@reg("B019-4", dict(tf=60, kb=1.0, life=60, w=12, te=24, rr1=2.0, dirn=1), {**_CG, "te": ("limit order kept (candles)", [12, 24, 48])},
    "1-hour chart; a gap down and a later gap up overlap: the shared zone; after a close above the start of the last fall, limit order at the zone's top for 24 candles; stop below the low between them; target 1:2; buys only.")
def b019_4(D, p): return dict(od=sides(D, p, lambda V: od_sort(K(_invgap, V, p["tf"], ab(V), p["kb"], p["life"], p["w"], p["te"], 1, BUF))))
def od_sort(od): return od[np.argsort(od[:, 0], kind="stable")]
@njit(cache=True, nogil=True)
def _grab(o, h, l, c, e, tf, pl, pli, ph, sph, sphi, within, W, TE, frac, slm, buf, out):
    k = 0; used = -1; n = len(c); s = 0; x = 0; lv = 0.0; t = 0
    for i in range(3, n):
        if s == 0 and pli[i] >= 0 and pli[i] != used and l[i] < pl[i]: used = pli[i]; s = 1; lv = pl[i]; x = i; t = i
        if s == 1:
            if l[i] < l[x]: x = i
            if c[i] > lv: s = 2; t = i
            elif i - t > within: s = 0
            else: continue
        if s == 2:
            if l[i] < l[x]: s = 0; continue
            if i - t > W: s = 0; continue
            if sphi[i] >= 0 and c[i] > sph[i]:
                s = 0
                for g in range(i, x + 1, -1):
                    if l[g] > h[g - 2] and g - 2 >= x - 1:
                        px = l[g] - frac * (l[g] - h[g - 2]); bad = False
                        for j in range(g + 1, i + 1):
                            if l[j] <= px: bad = True
                        if bad: continue
                        sl = (h[g - 2] - .1 * (l[g] - h[g - 2])) if slm == 0 else l[x]; sl -= buf * abs(sl); tp = ph[i]
                        if not (tp == tp and tp - px >= px * 0 + (px - sl)): tp = px + 3 * (px - sl)
                        k = put(out, k, e[i], 1, 2, px, e[i] + TE * tf, l[x], np.nan, sl, tp, np.nan, np.inf, np.nan); break
    return k
@reg("B067-1", dict(tf=60, pv=5, sp=3, within=5, w=48, te=48, frac=.5, slm_=0), {"tf": (TF, [15, 30, 60, 240]), "pv": ("zone swing size", [3, 5, 8, 12]), "sp": ("small swing size", [2, 3, 5]), "within": ("back above the zone within (candles)", [2, 5, 10]), "w": ("candles to the structure change", [24, 48, 96]), "te": ("limit order kept (candles)", [24, 48]), "frac": ("entry depth inside the gap", [0., .25, .5]), "slm_": ("stop: 0 beyond the gap, 1 beyond the grab", [0, 1])},
    "1-hour chart; false break of the last swing low (5 candles each side) closed back within 5 candles, then a close above the last small swing high (3 candles) within 48; limit order at the middle of the gap the rise left, kept 48 candles; stop just below the gap; target = the last swing high (1:3 if that is closer than 1:1).")
def b067(D, p):
    def f(V): q = V.piv(p["pv"]); s = V.piv(p["sp"]); return K(_grab, V, p["tf"], q[4], q[5], q[0], s[0], s[1], p["within"], p["w"], p["te"], p["frac"], p["slm_"], BUF)
    return dict(od=sides(D, p, f))

# ---- strong breaks
@reg("B062-1", dict(tf=5, N=36, tch=2, kb=1.5, xn=9, rr1=3.0), {"tf": (TF, [3, 5, 15, 60]), "N": ("level from last candles", [24, 36, 72]), "tch": ("touches at least", [1, 2, 3]), "kb": ("breakout body (x ATR)", [1., 1.5, 2., 2.5]), "xn": ("exit EMA", [9, 20, 50]), "xon": ("out on a close beyond the EMA", [0, 1])},
    "Bitcoin itself instead of Bank NIFTY options; level = the high of the last 36 five-minute candles, touched at least twice; broken by a candle with a body of 1.5 ATR: buy; stop behind that candle; target 1:3; out on a close below the 9 EMA.")
def b062_1(D, p):
    tf, N = p["tf"], p["N"]; c, m = D.b(tf).c, D.ema(tf, p["xn"]); on = p.get("xon", 1)
    def f(V):
        hi, lo = V.hi(N), V.lo(N); t = V.D.memo(("tchh", tf, V.sg, N), lambda: _touch1(V.h, N, hi, lo, np.zeros(V.n))); L = (V.c > lag(hi)) & (V.c - V.o >= p["kb"] * lag(V.atr())) & (t >= p["tch"]); return mk(V, L, V.l - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f), tf=tf, xl=c < m if on else E0b, xs=c > m if on else E0b)
@njit(cache=True, nogil=True)
def _touch1(h, N, hi, lo, out):
    for i in range(N, len(h)):
        w = hi[i - 1] - lo[i - 1]; a = 0; u = False
        for j in range(i - N, i):
            x = h[j] >= hi[i - 1] - .15 * w
            if x and not u: a += 1
            u = x
        out[i] = a
    return out
@reg("B062-2", dict(tf=5, red=5, kb=1.0, sw=6, rr1=4.0, dirn=1), {"tf": (TF, [3, 5, 15, 60, 240]), "red": ("falling candles in a row", [3, 4, 5, 6]), "kb": ("green candle body (x ATR)", [.5, 1., 1.5]), "sw": ("stop behind last candles", [1, 3, 6])}, "Bitcoin itself; five red 5-minute candles in a row, then a green one with a body of at least 1 ATR: buy; stop below those candles; target 1:4 (50 points for a 12-point stop in the video); buys only.")
def b062_2(D, p):
    def f(V): n = p["red"]; L = lag(rsum(V.c < V.o, n) == n, 1, False).astype(bool) & (V.c - V.o >= p["kb"] * lag(V.atr())); return mk(V, L, V.lo(p["sw"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("B104-3", dict(tf=5, pv=12, vr=1.5, body=0., rr1=2.0), {"tf": (TF, [5, 15, 30, 60, 240]), "pv": ("swing size", [5, 8, 12, 20]), "vr": ("volume above (x average)", [1., 1.5, 2., 3.]), "body": ("strong candle: body share", [0., .4, .7]), "sln": ("stop behind last candles", [1, 3, 6])},
    "Level = last 5-minute swing (12 candles each side); a close beyond it with volume above 1.5 times its 20-candle average: trade at that close; stop behind the candle; target 1:2 (level, stop and target are not given).")
def b104_3(D, p):
    vs = D.vsma(p["tf"], 20)
    def f(V):
        q = V.piv(p["pv"]); L = (V.c > q[0]) & (lag(V.c) <= q[0]) & (V.v >= p["vr"] * lag(vs)) & (V.c - V.o >= p["body"] * (V.h - V.l)) & (V.c > V.o); return mk(V, L, V.lo(p.get("sln", 1)) - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _tline(ph, phi, ph2, ph2i, down, out):
    """Value at each candle of the line through the last two swings, only if it slopes the wanted way."""
    for i in range(len(ph)):
        out[i] = np.nan
        if ph2i[i] < 0 or (ph[i] >= ph2[i] if down else ph[i] <= ph2[i]): continue
        out[i] = ph[i] + (ph[i] - ph2[i]) / (phi[i] - ph2i[i]) * (i - phi[i])
    return out
@reg("B088-1", dict(tf=60, pv=5, tlm=1), {"tf": (TF, [15, 30, 60, 240, 480]), "pv": ("swing size", [3, 5, 8, 12])}, "1-hour chart; falling line through the last two lower swing highs (5 candles each side): a close above it is the entry; the rising line through the last two higher swing lows is the stop, moved up with the line candle by candle; no trade when there is no such line below price.")
def b088(D, p):
    tf, pv = p["tf"], p["pv"]
    def lines(V): q = V.piv(pv); return V.D.memo(("tl2", tf, V.sg, pv), lambda: (_tline(q[0], q[1], q[2], q[3], True, np.empty(V.n)), _tline(q[4], q[5], q[6], q[7], False, np.empty(V.n))))
    def f(V):
        dn, up = lines(V); ref = V.piv(pv)[1]; L = (V.c > dn) & (lag(V.c) <= lag(dn)) & (up < V.c); return mk(V, L, up)
    a = lines(View(D, tf, 1))[1]; b = -lines(View(D, tf, -1))[1]; return dict(od=sides(D, p, f), tf=tf, tl=a, ts=b)
@reg("B090-1", dict(tf=1440, drop=.15, n=5, vr=2.0, wait=10, tlm=1, dirn=1), {"tf": (TF, [240, 720, 1440]), "drop": ("fall at least", [.06, .1, .15, .2]), "n": ("within candles", [3, 5, 8, 12]), "vr": ("volume above (x average)", [1., 1.5, 2.]), "wait": ("candles to the turn", [5, 10, 20])},
    "Panic = Bitcoin falls at least 15% within 5 days with a day of twice the normal volume; buy when a day closes above the high of the day before, within 10 days; stop at the low of the fall, then moved under each finished day's low; buys only.", drop=("sess", "rr1", "trk"))
def b090_1(D, p):
    tf = p["tf"]; B = D.b(tf); vs = D.vsma(tf, 20)
    def f(V): n = p["n"]; pan = (1 - V.l / lag(V.hi(n)) >= p["drop"]) if V.sg > 0 else (V.l / lag(V.hi(n)) - 1 >= p["drop"]); pan &= rsum(V.v >= p["vr"] * lag(vs), n) > 0; rec = rsum(pan, p["wait"]) > 0; L = lag(rec, 1, False).astype(bool) & (V.c > lag(V.h)) & (lag(V.c) <= lag(V.h, 2)); return mk(V, L, V.lo(p["wait"]) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f), tf=tf, tl=B.l, ts=B.h)
@reg("B090-2", dict(tf=1440, n=90, tlm=1, tr=0, dirn=1), {"tf": (TF, [240, 480, 1440]), "n": ("high of the last candles", [30, 60, 90, 120, 180]), "tr": ("trail: 0 last low, 1 20-average", [0, 1])}, "Buy when a day closes above the highest price of the last 90 days; stop below that day's low, then moved under each finished day's low; buys only (no share news for Bitcoin).", drop=("sess", "rr1", "trk"))
def b090_2(D, p):
    tf = p["tf"]; B = D.b(tf); s = D.sma(tf, 20)
    def f(V): hi = lag(V.hi(p["n"])); L = (V.c > hi) & (lag(V.c) <= lag(hi)) & (np.arange(V.n) > p["n"]); return mk(V, L, V.l - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f), tf=tf, tl=s if p["tr"] else B.l, ts=s if p["tr"] else B.h)

# ---- New York box, 0.618 break, volume nodes
@njit(cache=True, nogil=True)
def _nybox(o, h, l, c, e, tf, NY, first, last, slm, buf, out):
    k = 0; n = len(c)
    for d in range(len(NY)):
        a = NY[d] // tf; z = a + first // tf; end = min(n, (NY[d] + last) // tf)
        if z >= n: break
        if not c[z - 1] > o[a]: continue
        q = -1
        for b in range(a, z):
            if c[b] < o[b] and (q < 0 or h[b] > h[q]): q = b
        if q < 0: continue
        T, B = h[q], l[q]; brk = False
        for b in range(z, end):
            if c[b] < B: break
            if not brk:
                if c[b] > T: brk = True
                continue
            if l[b] <= T and c[b] > o[b] and c[b] > (T + B) / 2:
                s = l[b] if slm == 0 else min(l[b], B); k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, s - buf * abs(s), np.nan, np.nan, np.inf, np.nan); break
    return k
@reg("B095-1", dict(tf=1, first=5, last=90, slm_=0, rr1=2.0), {"tf": (TF, [1, 3, 5]), "first": ("first minutes after 9:30 New York", [5, 15, 30]), "last": ("minutes after 9:30 New York", [60, 90, 180, 390]), "slm_": ("stop: 0 entry candle, 1 the box", [0, 1])},
    "9:30-9:35 New York on the 1-minute chart; rising 5 minutes: box the red candle with the highest high; a close above it, then a pull-back into the box and a green candle: buy; stop below that candle; target 1:2; first 90 minutes only.", drop=("sess",), minutes=True)
def b095(D, p): return dict(od=sides(D, p, lambda V: K(_nybox, V, p["tf"], ny_opens(1), max(p["first"] - p["first"] % p["tf"], p["tf"]), p["last"], p["slm_"], BUF)))
@njit(cache=True, nogil=True)
def _brk618(o, h, l, c, e, pl, pli, q, sq, TE, out):
    k = 0; used = -1; on = False; hi = lo = 0.0; t = 0
    for i in range(1, len(c)):
        if pli[i] >= 0 and pli[i] != used and c[i] < pl[i]:
            used = pli[i]; hi = -1e18; lo = 1e18
            for j in range(pli[i], i + 1): hi = max(hi, h[j]); lo = min(lo, l[j])
            on = True; t = i; continue
        if not on: continue
        if l[i] < lo: lo = l[i]; t = i
        w = hi - lo
        if i - t > TE: on = False; continue
        if c[i] > lo + q * w: on = False; k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, lo + sq * w, np.nan, np.nan, np.inf, np.nan) if c[i] < hi else k
    return k
@reg("B101-2", dict(tf=60, pv=5, q=.618, sq=.382, te=96, rr1=2.0), {"tf": (TF, [15, 30, 60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "q": ("broken level", [.5, .618, .705, .786]), "sq": ("stop level", [0., .236, .382, .5]), "te": ("setup valid (candles)", [48, 96, 200])},
    "1-hour chart; leg down that broke the last swing low (5 candles each side); a close back above its 61.8% level: buy (mirrored for sells); stop at the 38.2% level; target 1:2 (entry, stop and target are not given).")
def b101_2(D, p): return dict(od=sides(D, p, lambda V: (lambda q: K(_brk618, V, q[4], q[5], p["q"], p["sq"], p["te"]))(V.piv(p["pv"]))))
def nodes(V, thr, mx):
    """Yesterday's low-volume nodes (price rows with little volume between busier rows), sorted in the view, padded with nan."""
    def f():
        poc, vah, val, lo, w, H = V.D.days(); m = len(poc); R = np.full((m, mx), nan)
        for d in range(m):
            v = H[d]; t = thr * v.max(); r = [(v[k], k) for k in range(2, len(v) - 2) if v[k] <= t and v[k] <= v[k - 1] and v[k] <= v[k + 1] and v[k] <= v[k - 2] and v[k] <= v[k + 2]]; r = sorted(r)[:mx]; x = sorted(V.sg * (lo[d] + (k + .5) * w[d]) for _, k in r); R[d, :len(x)] = x
        return R
    return V.D.memo(("nodes", V.sg, thr, mx), f)
@njit(cache=True, nogil=True)
def _node(o, h, l, c, e, R, t0, t1, sln, body, buf, out):
    k = 0
    for i in range(1, len(c)):
        x = e[i] % 1440; d = (e[i] - 1) // 1440 - 1
        if x < t0 or x > t1 or d < 0 or d >= len(R) or c[i] <= o[i] or c[i] - o[i] < body * (h[i] - l[i]): continue
        for a in range(R.shape[1]):
            v = R[d, a]
            if not v == v: break
            if c[i] > v and c[i - 1] <= v:
                s = 1e18
                for j in range(i - sln + 1, i + 1): s = min(s, l[j])
                s -= buf * abs(s); t = np.nan
                for b in range(a + 1, R.shape[1]):
                    if R[d, b] == R[d, b] and R[d, b] - c[i] >= c[i] - s: t = R[d, b]; break
                if not t == t: t = c[i] + 2 * (c[i] - s)
                k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, s, t, np.nan, np.inf, np.nan); break
    return k
@reg("B104-1", dict(tf=5, thr=.35, mx=5, t0=630, t1=930, sln=1, body=.5), {"tf": (TF, [5, 15, 30]), "thr": ("node volume at most (x busiest row)", [.2, .35, .5]), "mx": ("nodes per day", [3, 5, 8]), "t0": ("from (min after 5:30 am India)", [0, 420, 630]), "t1": ("until (min after 5:30 am India)", [930, 1200, 1439]), "sln": ("stop behind last candles", [1, 3, 6]), "body": ("strong candle: body share", [0., .5, .7])},
    "Profile of the day before (from 5:30 am India, 60 rows); low-volume node = a dip below 35% of the busiest row, at most 5; a strong 5-minute candle closes across it between 4 and 9 pm India; stop behind the candle; target = the next node at least 1:1 away, else 1:2.", drop=("sess",))
def b104_1(D, p): return dict(od=sides(D, p, lambda V: K(_node, V, nodes(V, p["thr"], p["mx"]), p["t0"], p["t1"], p["sln"], p["body"], BUF)))
@reg("B104-2", dict(tf=5, within=6, body=0., rr1=2.0), {"tf": (TF, [5, 15, 30]), "within": ("closes back within (candles)", [3, 6, 12, 24]), "body": ("strong candle: body share", [0., .3, .5]), "pct": ("-", [.7])},
    "Line = the busiest price of the day before; 5-minute chart: price breaks it and closes back within 6 candles: trade in that direction, once a day and side; stop beyond the trap; target 1:2 (the speaker names the next low-volume node).")
def b104_2(D, p):
    def f(V): poc = dayprof(V, .7)[0]; return K(_lsweep, V, poc, ((V.e - 1) // 1440).astype(np.float64), np.ones(V.n, bool), p["within"], p["body"], 0, 0, BUF, np.full(V.n, inf))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _nysweep(o, h, l, c, e, tf, NY, bias, w0, w1, xo, both, buf, out):
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(len(NY)):
        z = d * nb
        if z + nb > n + nb - 1: break
        A = 1e18; L = 1e18
        for b in range(z, min(n, z + 360 // tf)): A = min(A, l[b])
        for b in range(z + 420 // tf, min(n, z + 660 // tf)): L = min(L, l[b])
        swA = swL = False
        for b in range(z + 660 // tf, min(n, (NY[d] + w1) // tf)):
            if l[b] < A: swA = True
            if l[b] < L: swL = True
            if e[b] <= NY[d] + w0: continue
            if bias[b] > 0 and c[b] > o[b] and ((swA and c[b] > A) or (swL and c[b] > L)):
                k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, l[b] - buf * abs(l[b]), np.nan, np.nan, NY[d] + xo, np.nan); break
    return k
@reg("B105-1", dict(tf=15, pv=3, w0=-150, w1=-90, xo=150, rr1=2.0), {"tf": (TF, [5, 15]), "pv": ("bias swing size (4 hours)", [2, 3, 5]), "w1": ("last entry (min from 9:30 New York)", [-90, 0, 60]), "xo": ("closed at (min from 9:30 New York)", [150, 390])},
    "Bias = last broken 4-hour swing (3 candles each side); between 7 and 8 am New York price has taken the Asia (0-6 UTC) or London (7-11 UTC) low and a green 15-minute candle closes above it: buy; stop below that candle; target 1:2; out at noon New York.", drop=("sess", "mh"))
def b105(D, p):
    def f(V): s = V.htf(V.struct(p["pv"], None, 240)[0].astype(np.float64), 240); return K(_nysweep, V, p["tf"], ny_opens(1), np.nan_to_num(s), p["w0"], p["w1"], p["xo"], 1, BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _pdbrk(o, h, l, c, e, tf, H, first, look, tol, wick, buf, out):
    k = 0; n = len(c); day = -1; s = 0; t = 0
    for i in range(1, n):
        d = (e[i] - 1) // 1440
        if d != day: day = d; s = 0
        if not H[i] == H[i]: continue
        x = e[i] - d * 1440
        if s == 0 and x <= first and x % 15 == 0 and c[i] > H[i]: s = 1; t = i; continue
        if s == 1:
            if c[i] < H[i] - .004 * abs(H[i]) or (i - t) * tf > look: s = 2; continue
            if l[i] <= H[i] + tol * abs(H[i]) and c[i] >= H[i]:
                eng = c[i] > o[i] and c[i - 1] < o[i - 1] and c[i] >= o[i - 1]; r = h[i] - l[i]; ham = r > 0 and min(o[i], c[i]) - l[i] >= wick * r
                if eng or ham: s = 2; q = min(l[i], l[i - 1]) if eng else l[i]; k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, q - buf * abs(q), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("B106-1", dict(tf=5, first=150, look=720, tol=.001, wick=.6, rr1=2.0, f1=.5, bea=1, rr2=3.0), {"tf": (TF, [5, 15]), "first": ("break within (min after 5:30 am India)", [60, 150, 480, 1440]), "look": ("retest within (min)", [240, 720, 1440]), "tol": ("retest within", [.0005, .001, .002]), "wick": ("wick share of the candle", [.5, .6, .7]), "f1": ("part closed at target 1", [.5, 1.]), "rr2": ("second target", [3., 4., 6.])},
    "Bitcoin's day starts at 5:30 am India: a 15-minute close beyond yesterday's high in its first 2.5 hours, then a 5-minute hammer or engulfing candle at that line; stop below the candle (the red one of an engulfing); half out at 1:2, stop to entry, rest at 1:3.", drop=("sess",))
def b106(D, p): return dict(od=sides(D, p, lambda V: K(_pdbrk, V, p["tf"], prevday(V)[0], p["first"], p["look"], p["tol"], p["wick"], BUF)))
@reg("B119-1", dict(tf=5, per=1440, tol=.0005, wick=.5, rr1=2.0), {"tf": (TF, [5, 15, 30, 60]), "per": ("levels of the last (min)", [1440, 10080]), "tol": ("level width", [.0003, .0005, .001, .002]), "wick": ("wick share of the candle", [.4, .5, .65])},
    "Yesterday's high and low (day from 5:30 am India) on the 5-minute chart; a pin bar (wick half its length) or engulfing candle that touches the level and closes on the right side of it; stop behind it; target 1:2 (entry, stop and target are not given).")
def b119_1(D, p):
    off = 5 * 1440 if p["per"] == 10080 else 0
    def f(V): lo = prevday(V, 1, p["per"], off)[1]; L = (V.l <= lo + p["tol"] * np.abs(lo)) & (V.c > lo) & (V.c > V.o) & (bpin(V, p["wick"]) | bengulf(V)); return mk(V, L, np.minimum(V.l, lag(V.l)) - BUF * np.abs(V.l))
    return dict(od=sides(D, p, f))
@reg("B119-2", dict(tf=15, per=10080, wick=.5, rr1=2.0), {"tf": (TF, [5, 15, 30, 60]), "per": ("candle (min)", [1440, 10080]), "wick": ("wick share of the candle", [.4, .5, .65]), "inn": ("stop: 0 beyond the wick zone, 1 behind the candle", [0, 1])},
    "Zones = the lower and upper wick of last week's candle (week from Monday 5:30 am India); a 15-minute pin bar or engulfing candle in the zone; stop beyond the week's extreme; target 1:2 (entry, stop and target are not given).")
def b119_2(D, p):
    per = p["per"]; off = 5 * 1440 if per == 10080 else 0; B = D.b(per, off)
    def f(V):
        j = (V.e - 1 - off) // per - 1; g = lambda x: np.where(j >= 0, x[np.clip(j, 0, B.n - 1)], nan); lo = g(B.l if V.sg > 0 else -B.h); bd = g(np.minimum(B.o, B.c) if V.sg > 0 else -np.maximum(B.o, B.c))
        L = (V.l <= bd) & (V.l > lo) & (V.c > V.o) & (bpin(V, p["wick"]) | bengulf(V)); return mk(V, L, (V.l if p.get("inn") else lo) - BUF * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("B145-1", dict(tf=30, kb=1.0, q=.5, te=1, rr1=2.0), {"tf": (TF, [15, 30, 60, 240]), "kb": ("first candle's body (x ATR)", [.5, 1., 1.5, 2.]), "q": ("entry level in the box", [.382, .5, .618]), "te": ("candles to fill", [1, 2, 3])},
    "30-minute chart; first candle's body at least 1 ATR, the second closes in the same direction; limit order at the middle of the range of both while the third candle forms; stop beyond the range; target 1:2.")
def b145(D, p):
    def f(V): hi, lo = V.hi(2), V.lo(2); L = (lag(V.c) - lag(V.o) >= p["kb"] * lag(V.atr(), 2)) & (V.c > V.o); px = hi - p["q"] * (hi - lo); return mk(V, L & (px < V.c), lo - BUF * np.abs(lo), typ=2, px=px, bars=p["te"])
    return dict(od=sides(D, p, f))
