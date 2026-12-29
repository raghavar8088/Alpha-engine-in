"""Price-structure strategies, part 2: trend lines, weekly levels, dawn range, 1-minute gaps, order blocks, New York range."""
from strat_b import *

# ---- helpers on levels
@njit(cache=True, nogil=True)
def _lvl(l, c, e, H, pl, pli, age, tol, out):
    """Per candle: the higher-chart swing low (not yet closed below, younger than `age` minutes) that this candle's low touches; nan if none. Second row: when it was made (bar)."""
    P = np.empty(300); T = np.empty(300, np.int64); m = 0; b0 = -1; seen = -1
    for i in range(len(c)):
        out[0, i] = np.nan; out[1, i] = np.nan; b = e[i] // H - 1; best = -1; w = 0
        for j in range(m):
            if l[i] <= P[j] * (1 + tol) if P[j] > 0 else l[i] <= P[j] * (1 - tol):
                if c[i] >= P[j] and (best < 0 or P[j] < P[best]): best = j
        if best >= 0: out[0, i] = P[best]; out[1, i] = T[best]
        for j in range(m):
            if c[i] >= P[j] and e[i] - (T[j] + 1) * H <= age: P[w] = P[j]; T[w] = T[j]; w += 1
        m = w
        while b0 < b:
            b0 += 1
            if pli[b0] != seen:
                seen = pli[b0]
                if seen >= 0 and c[i] >= pl[b0]:
                    if m == 300: P[:200] = P[100:300].copy(); T[:200] = T[100:300].copy(); m = 200
                    P[m] = pl[b0]; T[m] = seen; m += 1
    return out
def levels(V, H, pv, days, tol):
    def f(): q = V.piv(pv, None, H); return _lvl(V.l, V.c, V.e, H, q[4], q[5], int(days * 1440), tol, np.empty((2, V.n)))
    return V.D.memo(("lvl", V.tf, V.sg, H, pv, days, tol), f)
def prevday(V, k=1, per=1440, off=0):
    """High and low (in the view) of the k-th last finished day, as known at each candle's close."""
    def f():
        B = V.D.b(per, off); hi, lo = (B.h, B.l) if V.sg > 0 else (-B.l, -B.h); i = (V.e - 1 - off) // per - k; g = lambda x: np.where(i >= 0, x[np.clip(i, 0, len(x) - 1)], nan); return g(hi), g(lo)
    return V.D.memo(("pday", V.tf, V.sg, k, per, off), f)

# ---- 200 EMA + trend line
@njit(cache=True, nogil=True)
def _tl2(o, h, l, c, e, m, ma, ph, phi, ph2, ph2i, minr, maxage, buf, out):
    k = 0; used = -1
    for i in range(1, len(c)):
        if ph2i[i] < 0 or ph[i] >= ph2[i] or phi[i] == used or i - ph2i[i] > maxage: continue
        s = (ph[i] - ph2[i]) / (phi[i] - ph2i[i]); a = ph[i] + s * (i - phi[i]); b = ph[i] + s * (i - 1 - phi[i])
        if c[i] > a and c[i - 1] <= b:
            used = phi[i]
            if c[i] > m[i] and c[i] > ma[i] and c[i] > o[i] and ph2[i] - c[i] >= minr * (c[i] - l[i]): k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, l[i] - buf * abs(l[i]), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A021-1", dict(tf=15, n=200, pv=5, minr=2.0, xn=20, age=200, ber=1.0), {"tf": (TF, [5, 15, 30, 60]), "n": ("long EMA", [100, 200]), "pv": ("swing size", [3, 5, 8]), "minr": ("room to the last top (x stop)", [0., 1., 2.]), "xn": ("exit EMA", [9, 20, 50]), "age": ("line no older than (candles)", [100, 200, 400])},
    "Trend line = through the last two falling swing highs (5 candles each side); entry when a 15-minute candle closes across it, with 1:2 room to the older top; stop behind that candle; stop to entry at 1:1, then out on a close across the 20 EMA (the speaker only says he trails).")
def a021_1(D, p):
    c = D.b(p["tf"]).c; x = D.ema(p["tf"], p["xn"])
    def f(V): q = V.piv(p["pv"]); return K(_tl2, V, V.ema(p["n"]), V.ema(p["xn"]), q[0], q[1], q[2], q[3], p["minr"], p["age"], .0003)
    return dict(od=sides(D, p, f), tf=p["tf"], xl=c < x, xs=c > x)
@njit(cache=True, nogil=True)
def _stretch(o, h, l, c, e, m, st, tol, look, ph, phi, ph2, ph2i, pl, pli, pl2, pl2i, buf, out):
    """Written for buys (falls far below the EMA); the strategy uses it upside down."""
    k = 0; used = -1
    for i in range(1, len(c)):
        if ph2i[i] < 0 or pl2i[i] < 0 or pli[i] == used: continue
        if i - pl2i[i] > look or abs(pl[i] - pl2[i]) > tol * abs(c[i]) or not min(pl[i], pl2[i]) < m[i] - st * abs(m[i]) or ph[i] >= ph2[i]: continue
        s = (ph[i] - ph2[i]) / (phi[i] - ph2i[i])
        if c[i] > ph[i] + s * (i - phi[i]) and c[i] < m[i]:
            used = pli[i]; sl = min(pl[i], pl2[i]); k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl - buf * abs(sl), m[i], np.nan, np.inf, np.nan)
    return k
@reg("A021-2", dict(tf=15, n=200, st=.03, tol=.005, pv=5, look=100, dirn=2), {"tf": (TF, [15, 30, 60, 240]), "n": ("long EMA", [100, 200]), "st": ("stretched beyond the EMA by", [.015, .02, .03, .05]), "tol": ("double-top width", [.003, .005, .01]), "pv": ("swing size", [3, 5, 8]), "look": ("pattern inside last candles", [60, 100, 200])},
    "Stretched = more than 3% above the 200 EMA; double top = two swing highs within 0.5% in the last 100 candles; entry when a candle closes below the line through the last two rising swing lows; stop above the top; target = the 200 EMA; sells only.")
def a021_2(D, p):
    def f(V): q = V.piv(p["pv"]); return K(_stretch, V, V.ema(p["n"]), p["st"], p["tol"], p["look"], *q, .0003)
    return dict(od=sides(D, p, f))

# ---- last week's level, false break
@njit(cache=True, nogil=True)
def _weekfalse(o, h, l, c, e, tf, dc, dl_, WO, R, life, hold, out):
    k = 0; n = len(c); nd = len(dc)
    for w in range(1, nd // 7 + 1):
        d0 = 5 + 7 * w                                                       # Monday
        if d0 >= nd: break
        PL = 1e18; PH = -1e18
        for b in range((d0 - 7) * 1440 // tf, d0 * 1440 // tf): PL = min(PL, l[b]); PH = max(PH, h[b])
        lo = 1e18; T = -1
        for d in range(d0, min(d0 + 7, nd)):
            lo = min(lo, dl_[d])
            if lo < PL and dc[d] > PL: T = (d + 1) * 1440; break
        if T < 0: continue
        x = d0 * 1440 // tf; hb = T // tf
        for b in range(d0 * 1440 // tf, hb):
            if l[b] < l[x]: x = b
        lev = np.nan; j = x + 1
        while j + R < n and e[j + R] <= T + life:                             # first swing high after the low
            ok = True
            for q in range(max(x, j - R), j + R + 1):
                if q != j and h[q] >= h[j]: ok = False; break
            if ok: lev = h[j]; break
            j += 1
        if not lev == lev: continue
        i = j + R; ext = l[x]
        for b in range(j + 1, min(n, (T + life) // tf)):
            if b >= hb and l[b] < ext: break
            if c[b] > lev and b >= j + R:
                ts = max(e[b], T)
                if e[b] < T and not c[hb - 1] > lev: continue
                k = put(out, k, ts, 1, 0, np.nan, 0, np.nan, np.nan, ext - .0003 * abs(ext), np.nan, PH, ts + hold, np.nan); break
    return k
@reg("A022-1", dict(tf=60, R=2, life=4320, hold=10080, rr1=1.0, f1=.5, bea=1), {"tf": (TF, [15, 30, 60, 240]), "R": ("swing size", [1, 2, 3, 5]), "life": ("days to the structure break", [1440, 2880, 4320]), "hold": ("longest hold (days)", [2880, 5760, 10080]), "f1": ("part closed at target 1", [0.33, .5, 1.])},
    "Week from Monday 5:30 am India; after the daily close back inside, the first 1-hour swing (2 candles each side) after the extreme must be broken by a close within 3 days (at once if it already is); stop beyond the week's extreme; half out at 1:1, stop to entry, rest at the other end of last week; closed after 7 days at the latest.", drop=("mh",))
def a022(D, p):
    B = D.b(1440)
    def f(V): dc, dl = (B.c, B.l) if V.sg > 0 else (-B.c, -B.h); return K(_weekfalse, V, p["tf"], dc, dl, 0, p["R"], p["life"], p["hold"])
    return dict(od=sides(D, p, f))

# ---- India dawn range (3:00-5:30 am)
@njit(cache=True, nogil=True)
def _dawn(o, h, l, c, e, tf, a, clr, mn, t1, t2, mode, wick, buf, out):
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(1, n // nb + 1):
        z = d * nb; s = z - a // tf; hi = -1e18; lo = 1e18
        for b in range(s, z): hi = max(hi, h[b]); lo = min(lo, l[b])
        w = hi - lo
        if w < mn * abs(c[z - 1]) or abs(c[z - 1] - o[s]) < clr * w: continue
        up = c[z - 1] > o[s]; mid = (hi + lo) / 2; brk = False; red = False; x = lo; plo = 0.0
        if mode < 2 and not up: continue
        for b in range(z, min(n, z + t2 // tf)):
            late = e[b] > z * tf + t1
            if mode == 0:
                if c[b] < mid or c[b] < lo: 
                    if late: break
                    continue
                r = h[b] - l[b]; eng = c[b] > o[b] and c[b - 1] < o[b - 1] and c[b] >= o[b - 1]
                if late and l[b] <= mid + .15 * w and c[b] < hi and (eng or (r > 0 and c[b] > o[b] and min(o[b], c[b]) - l[b] >= wick * r)):
                    k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, l[b] - .25 * (c[b] - l[b]), hi, np.nan, np.inf, np.nan); break
            elif mode == 1:
                if not brk:
                    if c[b] > hi: brk = True; red = False
                    continue
                if c[b] < lo: break
                if c[b] < o[b]: plo = l[b] if not red else min(plo, l[b]); red = True
                elif red:
                    plo = min(plo, l[b])
                    if c[b] > h[b - 1] and late: k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, plo - buf * abs(plo), np.nan, np.nan, np.inf, np.nan); break
            else:
                x = min(x, l[b])
                if x < lo and c[b] > lo and late and c[b] < hi: k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, x - buf * abs(x), np.nan, hi, np.inf, np.nan); break
    return k
_DAWN = {"tf": (TF, [5, 15]), "a": ("range minutes before 5:30 am", [150, 180, 240]), "clr": ("clear move (share of the range)", [0., .3, .5, .7]), "mn": ("smallest range %", [0., .003, .005, .01]), "t2": ("last entry (min after 5:30 am)", [150, 210, 330]), "f1": ("part closed at target 1", [.5, 1.])}
def dawn(D, p, mode): return dict(od=sides(D, p, lambda V: K(_dawn, V, p["tf"], p["a"], p["clr"], p["mn"], 60, p["t2"], mode, .5, BUF)))
@reg("A026-1", dict(tf=15, a=150, clr=.3, mn=.003, t2=150, f1=.5, bea=1, rr2=3.0), {**_DAWN, "rr2": ("second target", [2., 3., 5.])},
    "Range 3:00-5:30 am India, skipped below 0.3% or without a clear move; entry 6:30-8:00 am on a hammer or engulfing candle that touches the 50% line and closes above it; stop below the candle plus a quarter; half out at the range's end, stop to entry, rest at 1:3.", drop=("rr1", "sess"))
def a026_1(D, p): return dawn(D, p, 0)
@reg("A026-2", dict(tf=15, a=150, clr=.3, mn=.003, t2=210, f1=.5, bea=1, rr1=1.0, rr2=3.0), {**_DAWN, "rr2": ("second target", [2., 3., 5.])},
    "Same range; a close beyond it in its own direction, then a pull-back candle, then a close beyond the candle before, 6:30-9:00 am; stop behind the pull-back; half out at 1:1, stop to entry, rest at 1:3 (stop and targets are not given).", drop=("sess",))
def a026_2(D, p): return dawn(D, p, 1)
@reg("A026-3", dict(tf=15, a=150, clr=0., mn=.003, t2=210, f1=.5, bea=1, rr1=1.0), _DAWN, "Same range; price goes beyond one edge and a candle closes back inside, 6:30-9:00 am; stop beyond the extreme; half out at 1:1, stop to entry, rest at the other edge (stop and targets are not given).", drop=("sess",))
def a026_3(D, p): return dawn(D, p, 2)

# ---- change of character + gap in the pull-back zone (1 minute)
@njit(cache=True, nogil=True)
def _areas(h, l, c, e, gt, gb, ge, pdh, pdl, tol, out):
    """Per minute: does price touch an open up-gap of the higher chart or yesterday's high / low?"""
    T = np.empty(64); B = np.empty(64); m = 0; g = 0
    for i in range(len(c)):
        hit = l[i] <= pdl[i] + tol * abs(c[i]) and h[i] >= pdl[i] - tol * abs(c[i]) or l[i] <= pdh[i] + tol * abs(c[i]) and h[i] >= pdh[i] - tol * abs(c[i]); w = 0
        for j in range(m):
            if l[i] <= T[j]: hit = True
            if l[i] > B[j]: T[w] = T[j]; B[w] = B[j]; w += 1
        m = w
        while g < len(ge) and ge[g] <= e[i]:
            if m == 64: T[:48] = T[16:64].copy(); B[:48] = B[16:64].copy(); m = 48
            T[m] = gt[g]; B[m] = gb[g]; m += 1; g += 1
        out[i] = hit
    return out
def areas(V, H, kb=1.5):
    def f():
        W = V.hview(H); a = ab(W); g = np.zeros(W.n, bool); g[2:] = (W.l[2:] > W.h[:-2]) & (W.c[1:-1] - W.o[1:-1] >= kb * np.nan_to_num(a[:-2], nan=1e18)); ph, pl = prevday(V)
        return _areas(V.h, V.l, V.c, V.e, W.l[g], W.h[np.flatnonzero(g) - 2], W.e[g], ph, pl, .0002, np.zeros(V.n, bool))
    return V.D.memo(("areas", V.tf, V.sg, H, kb), f)
@njit(cache=True, nogil=True)
def _choch(o, h, l, c, e, tf, evx, fl, pli, ok, q0, q1, slm, TE, maxleg, buf, out):
    k = 0
    for i in range(3, len(c)):
        if evx[i] != 1 or fl[i] != 1 or not ok[i]: continue
        a = max(i - maxleg, 2); x = i
        for j in range(i, a - 1, -1):
            if l[j] < l[x]: x = j
        hi = -1e18
        for j in range(x, i + 1): hi = max(hi, h[j])
        w = hi - l[x]
        if w <= 0: continue
        for g in range(i, x + 1, -1):                                            # newest gap whose middle lies in the wanted part of the pull-back
            if l[g] > h[g - 2] and g - 2 >= x - 1:
                px = (l[g] + h[g - 2]) / 2; q = (hi - px) / w
                if q < q0 or q > q1: continue
                bad = False
                for j in range(g + 1, i + 1):
                    if l[j] <= px: bad = True
                if bad: continue
                sl = l[x] if slm == 0 else min(l[g - 1], l[g - 2])
                k = put(out, k, e[i], 1, 2, px, e[i] + TE * tf, sl, np.nan, sl - buf * abs(sl), np.nan, np.nan, np.inf, hi); break
    return k
@reg("A028-1", dict(tf=1, ht=15, pv=3, near=60, q0=.5, q1=1.0, slm_=0, te=60, rr1=4.0), {"tf": (TF, [1, 3, 5]), "ht": ("gap chart (min)", [15, 30, 60]), "pv": ("swing size", [3, 5, 8]), "near": ("minutes since the area was touched", [30, 60, 120]), "q0": ("pull-back at least", [.38, .5, .618]), "slm_": ("stop: 0 behind the low, 1 behind the gap", [0, 1]), "te": ("limit order kept (candles)", [30, 60, 120])},
    "Areas = open 15-minute gaps and yesterday's high and low, touched in the last hour; 1-minute swing = 3 candles each side; limit order at the middle of the newest gap that lies in the cheaper half of the move, kept 1 hour; stop beyond the swept low; target 1:4; stop to entry when the move's end breaks.", minutes=True)
def a028(D, p):
    def f(V):
        s = V.struct(p["pv"]); q = V.piv(p["pv"]); k = max(1, p["near"] // p["tf"]); ok = rsum(areas(V, p["ht"]), k) > 0
        return K(_choch, V, p["tf"], s[1], s[2], q[5], ok, p["q0"], p["q1"], p["slm_"], p["te"], 120, BUF)
    return dict(od=sides(D, p, f))
def ny_ok(V, a, b):
    """Candle closes between a and b minutes after 9:30 New York."""
    n = ny_opens(1); d = np.clip(V.e // 1440, 0, len(n) - 1); x = V.e - n[d]; return (x > a) & (x <= b)
@reg("A030-1", dict(tf=1, pv=3, win=120, q0=.45, q1=.70, slm_=1, te=60, rr1=4.0), {"tf": (TF, [1, 3, 5]), "pv": ("swing size", [2, 3, 5, 8]), "win": ("minutes after 9:30 New York", [60, 120, 240, 390]), "q0": ("pull-back at least", [.3, .45, .5]), "q1": ("pull-back at most", [.62, .7, .85, 1.]), "slm_": ("stop: 0 behind the low, 1 behind the gap", [0, 1]), "te": ("limit order kept (candles)", [30, 60, 120])},
    "9:30-11:30 New York time; swings of 3 candles each side on the 1-minute chart; limit order at the middle of the gap when it lies at 45-70% of the pull-back, kept 1 hour; stop just outside the candles that made the gap; target 1:4; stop to entry when the move's end breaks.", drop=("sess",), minutes=True)
def a030(D, p):
    def f(V): s = V.struct(p["pv"]); q = V.piv(p["pv"]); return K(_choch, V, p["tf"], s[1], s[2], q[5], ny_ok(V, 0, p["win"]), p["q0"], p["q1"], p["slm_"], p["te"], 120, BUF)
    return dict(od=sides(D, p, f))

# ---- demand / supply zones
@njit(cache=True, nogil=True)
def _ob(o, h, l, c, e, tf, ph, phi, st, mpl, mpli, need, TE, slz, buf, out):
    """After a break of structure: zone = last red candle before the move; needs a newer minor low above it (to be swept); limit at the zone's top."""
    k = 0; used = -1; act = False; zt = zl = 0.0; x = 0; t0 = 0; sent = False
    for i in range(3, len(c)):
        if act:
            if l[i] <= zt or i - t0 > TE: act = False
            elif not sent and mpli[i] > x and mpl[i] > zt:
                sent = True; k = put(out, k, e[i], 1, 2, zt, e[t0] + TE * tf, zl, np.nan, zl - buf * abs(zl), np.nan, np.nan, np.inf, np.nan)
        if phi[i] >= 0 and phi[i] != used and c[i] > ph[i]:
            used = phi[i]
            if need and st[i - 1] < 0: continue
            x = phi[i]
            for j in range(phi[i], i + 1):
                if l[j] < l[x]: x = j
            z = x
            while z > x - 10 and z > 0 and c[z] >= o[z]: z -= 1
            if c[z] >= o[z]: continue
            zt = h[z] if h[z] < c[i] else o[z]; zl = min(l[x], l[z]) if slz == 0 else l[z]
            if not zt < l[i]: continue
            act = True; sent = not need_minor(need); t0 = i
            if sent: k = put(out, k, e[i], 1, 2, zt, e[i] + TE * tf, zl, np.nan, zl - buf * abs(zl), np.nan, np.nan, np.inf, np.nan)
    return k
@njit(cache=True, nogil=True, inline="always")
def need_minor(x): return x < 2
@reg("A029-1", dict(tf=15, pv=5, mp=2, need=1, te=100, rr1=2.0), {"tf": (TF, [5, 15, 60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "mp": ("minor swing size", [1, 2, 3]), "need": ("with trend 1 / any 0 / no sweep needed 2", [0, 1, 2]), "te": ("zone valid (candles)", [50, 100, 200])},
    "15-minute chart, swings of 5 candles each side, break by a close; zone = the last opposite candle before the move; a newer minor low (2 candles each side) must lie above the zone, so it is swept on the way in; limit order at the zone, valid 100 candles; stop beyond the zone; target 1:2.")
def a029_1(D, p):
    def f(V): q = V.piv(p["pv"]); m = V.piv(p["mp"]); s = V.struct(p["pv"]); return K(_ob, V, p["tf"], q[0], q[1], s[0], m[4], m[5], p["need"], p["te"], 0, BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _boxgap(o, h, l, c, e, tf, at, N, bk, kb, TE, slm, frac, out):
    k = 0
    for i in range(N + 20, len(c)):
        j = i - 1; a = at[j - 1]
        if c[j] - o[j] < kb * a or not l[i] > h[i - 2]: continue
        hi = -1e18; lo = 1e18
        for b in range(j - N, j): hi = max(hi, h[b]); lo = min(lo, l[b])
        if hi - lo > bk * a or c[j] <= hi: continue
        g = l[i] - h[i - 2]; px = l[i] - frac * g; sl = h[i - 2] - .1 * g if slm == 0 else l[j] - .0002 * abs(l[j]); k = put(out, k, e[i], 1, 2, px, e[i] + TE * tf, sl, np.nan, sl, np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A029-2", dict(tf=15, N=20, bk=4.0, kb=1.5, te=20, slm_=0, frac=0., rr1=2.0), {"tf": (TF, [5, 15, 60, 240]), "N": ("range length (candles)", [10, 20, 40]), "bk": ("range height at most (x ATR)", [3., 4., 6.]), "kb": ("breakout body (x ATR)", [1., 1.5, 2.]), "te": ("limit order kept (candles)", [10, 20, 40]), "slm_": ("stop: 0 beyond the gap, 1 beyond the candle", [0, 1]), "frac": ("entry depth inside the gap", [0., .25, .5])},
    "15-minute chart; range = 20 candles no higher than 4 ATR; breakout candle's body at least 1.5 ATR; limit order at the gap's edge, kept 20 candles; stop just beyond the gap; target 1:2.")
def a029_2(D, p): return dict(od=sides(D, p, lambda V: K(_boxgap, V, p["tf"], V.atr(), p["N"], p["bk"], p["kb"], p["te"], p["slm_"], p["frac"])))
@njit(cache=True, nogil=True)
def _eqzone(o, h, l, c, e, evx, pl, pli, pl2, pl2i, tol, rev, life, tries, buf, out):
    k = 0; n = len(c)
    for i in range(3, n):
        if evx[i] != 1: continue
        x = i
        for j in range(max(0, i - rev), i + 1):
            if l[j] < l[x]: x = j
        a = pl[x - 1] if x > 0 else np.nan; b = pl2[x - 1] if x > 0 else np.nan
        if not (a == a and b == b) or abs(a - b) > tol * abs(a) or not (l[x] < min(a, b)): continue
        zt, zl = h[x], l[x]; t = 0; away = False
        for j in range(i + 1, min(n, i + 1 + life)):
            if c[j] < zl: break
            if l[j] > zt: away = True
            if away and l[j] <= zt and c[j] > o[j] and c[j] > c[j - 1]:
                s = min(l[j], l[j - 1]); k = put(out, k, e[j], 1, 0, np.nan, 0, np.nan, np.nan, s - buf * abs(s), np.nan, np.nan, np.inf, np.nan); t += 1; away = False
                if t >= tries: break
    return k
@reg("A029-3", dict(tf=60, pv=3, tol=.0015, rev=10, life=100, tries=2, rr1=3.0), {"tf": (TF, [5, 15, 60, 240]), "pv": ("swing size", [2, 3, 5]), "tol": ("equal lows within", [.0015, .003, .006]), "rev": ("turn within (candles)", [10, 20, 40]), "life": ("zone valid (candles)", [50, 100, 200]), "tries": ("tries per zone", [1, 2])},
    "1-hour chart; two swing lows within 0.15% are taken out and price breaks the last swing high within 10 candles: the lowest candle is the zone, valid 100 candles; entry on the first rising candle in the zone; stop behind that candle; target 1:3; two tries.")
def a029_3(D, p):
    def f(V): q = V.piv(p["pv"]); s = V.struct(p["pv"]); return K(_eqzone, V, s[1], q[4], q[5], q[6], q[7], p["tol"], p["rev"], p["life"], p["tries"], BUF)
    return dict(od=sides(D, p, f))
@reg("A032-1", dict(tf=15, ht=60, pv=5, days=10, tol=.002, wick=.5, te=4, rr1=2.0), {"tf": (TF, [5, 15, 30, 60]), "ht": ("zone chart (min)", [60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "days": ("zone from last days", [5, 10, 30]), "tol": ("zone width", [.001, .002, .004]), "wick": ("wick share of the candle", [.35, .5, .65]), "te": ("candles to trigger", [2, 4, 8])},
    "Zones = 1-hour swings (5 candles each side) of the last 10 days that no 15-minute candle has closed beyond, 0.2% wide; rejection candle = right colour with a wick of half its length; order at its break, good for 4 candles; stop behind the candle; target 1:2.")
def a032(D, p):
    def f(V): lv = levels(V, p["ht"], p["pv"], p["days"], p["tol"])[0]; L = (lv == lv) & (V.c > V.o) & bpin(V, p["wick"]); return mk(V, L, V.l - BUF * np.abs(V.l), typ=1, px=V.h, bars=p["te"], cdn=V.l)
    return dict(od=sides(D, p, f))

# ---- clock ranges
@njit(cache=True, nogil=True)
def _orb(o, h, l, c, e, tf, s0, ln, last, touch, slm, both, out):
    """Daily range [s0, s0+ln) minutes after 0:00 UTC; the first close (or touch) beyond it, for this side only if the other side did not break first."""
    k = 0; n = len(c); nb = 1440 // tf
    for d in range(n // nb + 1):
        a = d * nb + s0 // tf; z = a + ln // tf
        if z >= n: break
        hi = -1e18; lo = 1e18
        for b in range(a, z): hi = max(hi, h[b]); lo = min(lo, l[b])
        if not hi > lo: continue
        sl = (hi + lo) / 2 if slm == 0 else lo
        if touch: k = put(out, k, e[z - 1], 1, 1, hi, e[z - 1] + last, lo if not both else np.nan, np.nan, sl, np.nan, np.nan, np.inf, np.nan); continue
        for b in range(z, min(n, z + last // tf)):
            if c[b] < lo and not both: break
            if c[b] > hi: k = put(out, k, e[b], 1, 0, np.nan, 0, np.nan, np.nan, sl, np.nan, np.nan, np.inf, np.nan); break
    return k
@reg("A034-1", dict(tf=5, s0=825, ln=15, last=1440 - 840, touch=0, slm_=0, rr1=2.0, dmax=1), {"tf": (TF, [5, 15]), "s0": ("range starts (min after 5:30 am India)", [0, 420, 480, 810, 825, 840, 870]), "ln": ("range length (min)", [15, 30, 60, 120]), "touch": ("enter on touch 1 / close 0", [0, 1]), "slm_": ("stop: 0 middle, 1 other side", [0, 1])},
    "Range = 7:15-7:30 pm India time all year; entry on the first 5-minute close beyond it, one trade a day; stop at the middle of the range; target 1:2; no fixed closing time.", drop=("sess",))
def a034(D, p): return dict(od=sides(D, p, lambda V: K(_orb, V, p["tf"], p["s0"], p["ln"], p["last"], p["touch"], p["slm_"], 0)))
@njit(cache=True, nogil=True)
def _sunday(o, h, l, c, e, st, w0, tp, sl, pct, hold, out):
    k = 0; n = len(c)
    for w in range(n // 10080 + 1):
        a = 3 * 1440 + w * 10080                                                 # Saturday 0:00 UTC (4 Jan 2020 is a Saturday)
        s = a + 1440 + st; a = s - w0
        if a < 0: continue
        if s > n: break
        hi = -1e18; lo = 1e18
        for m in range(a, s): hi = max(hi, h[m]); lo = min(lo, l[m])
        P = abs(hi) if pct else 1.0
        k = put(out, k, s, 1, 1, hi, s + hold, lo, np.nan, hi - sl * P, hi + tp * P, np.nan, s + hold, np.nan)
    return k
@reg("A036-2", dict(st=990, w0=2430, pt=1000.0, sl=500.0, pct=0, hold=1440), {"st": ("Sunday start (min after 5:30 am)", [720, 990, 1200]), "w0": ("range = last minutes", [720, 1440, 2430]), "pct": ("points 0 / per cent 1", [0]), "pt": ("target (points)", [500., 1000., 1500., 2500.]), "sl": ("stop (points)", [300., 500., 800., 1500.]), "hold": ("longest hold (min)", [720, 1440, 2880])},
    "Zone = the whole weekend range up to Sunday 10 pm India; order at its break, one side only; target 1,000 points; stop 500 points (not given); closed after 24 hours.", drop=("rr1", "slm", "slf", "sess", "wk", "mh"))
def a036_2(D, p):
    d = p.get("dirn", 0); r = []
    for sg in ((1,) if d == 1 else (-1,) if d == 2 else (1, -1)): V = View(D, 1, sg); r.append(flipback(K(_sunday, V, p["st"], p["w0"], p["pt"], p["sl"], p["pct"], p["hold"]), sg))
    return dict(od=merge(r))

# ---- 1-hour line-chart swing, 5-minute trigger
@njit(cache=True, nogil=True)
def _fibline(o, h, l, c, e, H, ph, phi, pl, pli, sph, sphi, day, z0, z1, brk, slq, tpq, out):
    k = 0; key = -1; on = False; hi = lo = 0.0; mn = 1e18; t0 = 0
    for i in range(1, len(c)):
        b = e[i] // H - 1
        if b < 0 or phi[b] < 0 or pli[b] < 0: continue
        if phi[b] > pli[b] and phi[b] != key:
            key = phi[b]; hi, lo = ph[b], pl[b]; on = hi > lo; mn = 1e18; t0 = -1
            j = i
            while j > 0 and e[j] > (key + 1) * H: mn = min(mn, c[j]); j -= 1          # closes since the swing high
            if mn < hi - z0 * (hi - lo): t0 = i
        if not on: continue
        mn = min(mn, c[i]); w = hi - lo
        if c[i] > hi or mn < hi - brk * w: on = False; continue
        if t0 < 0 and c[i] <= hi - z0 * w: t0 = i
        if t0 >= 0 and sphi[i] >= t0 - 20 and c[i] > sph[i] and c[i - 1] <= sph[i] and c[i] <= hi - (z0 - .15) * w and (day[i] > 0 or day[i] == 9):
            k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, hi - slq * w, hi - tpq * w, np.nan, np.inf, np.nan); on = False
    return k
def daydir(V, L=1):
    """Daily line chart: +1 when its last two highs and lows rise, -1 when both fall (else unchanged)."""
    def f():
        q = V.D.piv(1440, L, L, True); s = np.where((q[0] > q[2]) & (q[4] > q[6]), 1.0, np.where((q[0] < q[2]) & (q[4] < q[6]), -1.0, 0.0)); last = 0.0
        for i in range(len(s)):
            if s[i] == 0: s[i] = last
            last = s[i]
        return V.D.htf(V.tf, s, 1440)
    return V.sg * V.D.memo(("ddir", V.tf, L), f)
@reg("A039-1", dict(tf=5, ht=60, pv=3, sp=3, z0=.5, brk=.786, slq=.886, tpq=0., day=1), {"tf": (TF, [3, 5, 15]), "ht": ("swing chart (min)", [60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "sp": ("small swing size", [2, 3, 5]), "z0": ("zone starts at", [.382, .5, .618]), "brk": ("setup dead beyond", [.65, .786, .886]), "slq": ("stop level", [.886, 1.02]), "tpq": ("target: 0 = end of the swing", [-.272, 0., .236]), "day": ("with the daily direction", [0, 1])},
    "Line chart = closing prices; 1-hour swing of 3 closes each side; after a 5-minute close inside the 0.5-0.618 zone, buy when a 5-minute close breaks the last small swing high; stop at 0.886; target = the end of the swing; only with the daily line chart's direction.")
def a039(D, p):
    def f(V):
        q = V.piv(p["pv"], None, p["ht"], True); s = V.piv(p["sp"], None, None, True); d = daydir(V) if p["day"] else np.full(V.n, 9.0); return K(_fibline, V, p["ht"], q[0], q[1], q[4], q[5], s[0], s[1], d, p["z0"], 1.0, p["brk"], p["slq"], p["tpq"])
    return dict(od=sides(D, p, f))
