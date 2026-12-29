"""Price-structure strategies, part 1: candle ranges, swing sweeps, value areas, gaps, trend lines."""
from base import *
BUF = .0002                                                             # "a little beyond" = 0.02%
def ab(V, n=20): return V.D.memo(("ab", V.tf, n), lambda: sma(np.abs(V.B.c - V.B.o), n))
_FVG = {"kb": ("gap candle bigger than (x normal body)", [1.0, 1.5, 2.0, 3.0]), "frac": ("entry depth inside the gap", [0.0, .25, .5, .75]), "te": ("limit order kept (candles)", [12, 24, 48])}

@njit(cache=True, nogil=True)
def fvg_ev(o, h, l, c, e, tf, av, EV, kb, frac, TE, buf, out):
    """After each event (0 known from, 1 pattern may start, 2 low of the move, 3 -, 4 search until, 5 target or nan): first gap up, limit order inside it."""
    k = 0; n = len(c)
    for q in range(len(EV)):
        ext = EV[q, 2]; i = max(int(EV[q, 1]) // tf + 2, 2)
        while i < n and e[i] <= EV[q, 4]:
            if e[i] > EV[q, 0] and l[i] < ext: break
            if l[i] > h[i - 2] and c[i - 1] > o[i - 1] and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
                px = l[i] - frac * (l[i] - h[i - 2]); ok = True; j = i + 1
                while j < n and e[j] <= EV[q, 0]:
                    if l[j] <= px: ok = False
                    j += 1
                if ok:
                    ts = max(e[i], int(EV[q, 0])); k = put(out, k, ts, 1, 2, px, ts + TE * tf, ext, np.nan, ext - buf * abs(ext), EV[q, 5], np.nan, np.inf, np.nan); break
            i += 1
    return k
@njit(cache=True, nogil=True)
def cisd_ev(o, h, l, c, e, tf, EV, W, TE, buf, mode, out):
    """After each event: line at the open of the last red run into the low; a close above it confirms; mode 0 = limit at the line, 1 = buy at once."""
    k = 0; n = len(c)
    for q in range(len(EV)):
        i = max(int(EV[q, 1]) // tf, 3); lo = 1e18; line = np.nan; cnt = 0
        while i < n and e[i] <= EV[q, 4]:
            if l[i] < lo:
                lo = l[i]; m = i
                if c[m] >= o[m]: m -= 1
                if c[m] >= o[m]: m -= 1
                if c[m] < o[m]:
                    while m > 1 and c[m - 1] < o[m - 1]: m -= 1
                    line = o[m]
                else: line = h[i]
            if e[i] >= EV[q, 0]:
                cnt += 1
                if c[i] > line and c[i] > o[i]:
                    sl = lo - buf * abs(lo)
                    if mode == 0: k = put(out, k, e[i], 1, 2, line, e[i] + TE * tf, lo, np.nan, sl, EV[q, 5], np.nan, np.inf, np.nan)
                    else: k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl, EV[q, 5], np.nan, np.inf, np.nan)
                    break
                if cnt > W: break
            i += 1
    return k
def EVK(kern, V, *a):
    out = np.empty((V.n + 4, 6)); k = kern(V.o, V.h, V.l, V.c, V.e, *a, out); return out[:k].copy()
@njit(cache=True, nogil=True, inline="always")
def ev(out, k, a, b, lo, x, t, tp):
    if k < len(out): out[k, 0] = a; out[k, 1] = b; out[k, 2] = lo; out[k, 3] = x; out[k, 4] = t; out[k, 5] = tp; return k + 1
    return k

# ---- candle range theory
@njit(cache=True, nogil=True)
def _crt(o, h, l, c, e, tf, W, out):
    k = 0
    for i in range(1, len(c)):
        if l[i] < l[i - 1] and l[i - 1] < c[i] < h[i - 1] and h[i] <= h[i - 1]: k = ev(out, k, e[i], e[i] - tf, l[i], h[i - 1], e[i] + W, np.nan)
    return k
@reg("A018-1", dict(ht=60, tf=5, w=60, kb=1.5, frac=0., te=24, rr1=2.0), {**_FVG, "ht": ("range candle (min)", [30, 60, 240]), "tf": (TF, [3, 5, 15]), "w": ("minutes to find the gap", [60, 120, 240])},
    "The 5-minute gap may start inside the sweep candle and must appear within an hour after it closes; its middle candle has a body above 1.5 times normal; buy at the near edge of the gap, order kept 2 hours; stop just beyond the sweep.")
def a018_1(D, p):
    def f(V): E = EVK(_crt, V.hview(p["ht"]), p["ht"], p["w"]); return K(fvg_ev, V, p["tf"], ab(V), E, p["kb"], p["frac"], p["te"], BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _crt2(o, h, l, c, e, tf, st, ph, pl, at, near, life, W, out):
    """Uptrend: a red candle near support; within `life` candles one dips below its low and closes back inside."""
    k = 0; n = len(c)
    for j in range(1, n):
        if not (st[j] > 0 and c[j] < o[j]): continue
        if near > 0 and not (l[j] - pl[j] <= near * at[j]): continue
        for i in range(j + 1, min(n, j + 1 + life)):
            if c[i] > h[j] or c[i] < l[j]: break
            if l[i] < l[j]: k = ev(out, k, e[i], e[i] - tf, l[i], h[j], e[i] + W, np.nan); break
    return k
@reg("A020-1", dict(ht=60, tf=5, pv=3, near=1.0, life=10, w=120, kb=1.5, frac=0., te=24, rr1=2.0), {**_FVG, "ht": ("range candle (min)", [30, 60, 240]), "tf": (TF, [3, 5, 15]), "pv": ("swing size for the trend", [2, 3, 5]), "near": ("distance to support (x ATR), 0 = no rule", [0., .5, 1., 2.]),
    "life": ("candles until the sweep", [1, 3, 10, 24]), "w": ("minutes to find the gap", [60, 120, 240])},
    "Trend = the last 1-hour swing (3 candles each side) that was broken by a close; support = the last swing low, within 1 ATR of the candle; sweep within 10 hours; the gap within 2 hours after it, order kept 2 hours.")
def a020_1(D, p):
    def f(V):
        H = V.hview(p["ht"]); q = H.piv(p["pv"]); s = H.struct(p["pv"]); E = EVK(_crt2, H, p["ht"], s[0], q[0], q[4], H.atr(), p["near"], p["life"], p["w"]); E = E[np.argsort(E[:, 0], kind="stable")]
        return K(fvg_ev, V, p["tf"], ab(V), E, p["kb"], p["frac"], p["te"], BUF)
    return dict(od=sides(D, p, f))
@reg("A020-2", dict(tf=60, pv=3, near=0., life=10, rr1=2.0, dirn=1), {"tf": (TF, [15, 30, 60, 240]), "pv": ("swing size for the trend", [2, 3, 5]), "near": ("distance to support (x ATR), 0 = no rule", [0., .5, 1., 2.]), "life": ("candles until the sweep", [1, 3, 10, 24])},
    "Trend = the last 1-hour swing (3 candles each side) that was broken by a close; the sweep may come within 10 candles; stop just below the sweep wick; buys only.")
def a020_2(D, p):
    def f(V):
        q = V.piv(p["pv"]); s = V.struct(p["pv"]); E = EVK(_crt2, V, p["tf"], s[0], q[0], q[4], V.atr(), p["near"], p["life"], 0); return evmk(E)
    return dict(od=sides(D, p, f))
def evmk(E, tp=None):
    od = np.full((len(E), NC), nan); od[:, 0] = E[:, 0]; od[:, 1] = 1; od[:, 2] = 0; od[:, 7] = E[:, 2] - BUF * np.abs(E[:, 2]); od[:, 8] = E[:, 5]; od[:, 10] = inf; return od

# ---- swing sweeps and the CISD line
@njit(cache=True, nogil=True)
def _swp(o, h, l, c, e, tf, pl, pli, ph, W, inside, out):
    k = 0; used = -1
    for i in range(1, len(c)):
        if pli[i] < 0 or pli[i] == used: continue
        if l[i] < pl[i]:
            if c[i] > pl[i]: k = ev(out, k, e[i], e[i] - tf, l[i], ph[i], e[i] + W * tf, np.nan); used = pli[i]
            elif not inside or c[i] < pl[i]: used = pli[i]
    return k
@reg("A018-2", dict(tf=60, pv=3, w=12, te=12, now=0, rr1=2.0), {"tf": (TF, [15, 30, 60, 240]), "pv": ("swing size", [2, 3, 5, 10]), "w": ("candles to the confirmation", [6, 12, 24]), "te": ("limit order kept (candles)", [6, 12, 24]), "now": ("enter at the confirming close, no retest", [0, 1])},
    "Swing = 3 candles each side; CISD line = open of the first candle of the last one-colour run into the sweep; confirmation and retest within 12 candles each; stop just beyond the sweep.")
def a018_2(D, p):
    def f(V): q = V.piv(p["pv"]); E = EVK(_swp, V, p["tf"], q[4], q[5], q[0], p["w"], 1); return K(cisd_ev, V, p["tf"], E, p["w"], p["te"], BUF, p["now"])
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _taps(o, h, l, c, e, tf, av, kb, life, W, out):
    """Up-gaps by a big candle; the first later candle that comes back into the gap gives the event."""
    k = 0; n = len(c)
    for i in range(22, n):
        if l[i] > h[i - 2] and c[i - 1] - o[i - 1] >= kb * av[i - 2]:
            for j in range(i + 1, min(n, i + 1 + life)):
                if l[j] <= l[i]:
                    if c[j] >= h[i - 2] - (l[i] - h[i - 2]): k = ev(out, k, e[j], e[j] - tf, l[j], h[i - 2], e[j] + W, np.nan)
                    break
    return k
@reg("A018-3", dict(ht=60, tf=15, kb=1.5, life=240, w=48, te=16, now=0, rr1=2.0, dirn=1), {"ht": ("gap chart (min)", [60, 240]), "tf": (TF, [5, 15, 30]), "kb": ("gap candle bigger than (x normal body)", [1., 1.5, 2., 3.]), "life": ("gap valid (candles)", [48, 120, 240]),
    "w": ("candles to the confirmation", [16, 48, 96]), "te": ("limit order kept (candles)", [8, 16, 32]), "now": ("enter at the confirming close, no retest", [0, 1])},
    "Gap candle body above 1.5 times normal; gap valid for 10 days; confirmation within 12 hours of the touch on the 15-minute chart; limit order kept 4 hours; stop just below the lowest price since the touch; buys only.")
def a018_3(D, p):
    def f(V): H = V.hview(p["ht"]); E = EVK(_taps, H, p["ht"], ab(H), p["kb"], p["life"], p["w"] * p["tf"]); E = E[np.argsort(E[:, 0], kind="stable")]; return K(cisd_ev, V, p["tf"], E, p["w"], p["te"], BUF, p["now"])
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _leg(o, h, l, c, e, tf, ph, phi, pl, pli, st, need, q, slq, tpq, TE, turn, out):
    """A close above the last swing high starts a leg from its low; limit at q of the pull-back from the running high, re-placed every candle; one entry per leg."""
    k = 0; on = False; lo = hi = 0.0; used = -1; t0 = 0
    for i in range(1, len(c)):
        if phi[i] >= 0 and phi[i] != used and c[i] > ph[i] and (not need or st[i - 1] >= 0):
            used = phi[i]; lo = 1e18
            for j in range(phi[i], i + 1): lo = min(lo, l[j])
            hi = -1e18
            for j in range(phi[i], i + 1): hi = max(hi, h[j])
            on = True; t0 = i
        elif on:
            px = hi - q * (hi - lo)                                            # the order that was live during this candle
            if l[i] <= px or l[i] <= lo or i - t0 > TE: on = False; continue
            hi = max(hi, h[i])
        if on:
            r = hi - lo; px = hi - q * r
            if c[i] > px: k = put(out, k, e[i], 1, 2, px, e[i] + tf, np.nan, np.nan, hi - slq * r, hi - tpq * r if tpq == tpq else np.nan, np.nan, np.inf, np.nan)
    return k
_LEG = {"pv": ("swing size", [2, 3, 5, 8, 12]), "q": ("pull-back level", [.5, .618, .705, .786]), "slq": ("stop level", [.886, 1.02, 1.1]), "te": ("setup valid (candles)", [24, 48, 96])}
def leg(D, p, need=0):
    def f(V): q = V.piv(p["pv"]); s = V.struct(p["pv"]); return K(_leg, V, p["tf"], q[0], q[1], q[4], q[5], s[0], p.get("need", need), p["q"], p["slq"], p.get("tpq", nan), p["te"], 0)
    return dict(od=sides(D, p, f))
@reg("A003-1", dict(tf=480, pv=2, q=.75, slq=1.02, tpq=0., te=90, need=0, ber=1.0), {**_LEG, "tf": (TF, [240, 360, 480, 720]), "q": ("pull-back level", [.618, .75, .8, .9]), "tpq": ("target: 0 = last high", [-.272, 0., .25]), "te": ("setup valid (candles)", [30, 90, 180]), "need": ("only with the running trend", [0, 1])},
    "Break = 8-hour close beyond the last swing (2 candles each side); limit order at the last quarter of the new range, valid 30 days; stop just beyond the range; target = the range's other end; stop to entry at 1:1.")
def a003(D, p): return leg(D, p)
@reg("A018-4", dict(tf=60, pv=5, q=.62, slq=1.02, te=48, need=1, rr1=2.0), {**_LEG, "tf": (TF, [15, 30, 60, 240]), "q": ("pull-back level", [.5, .62, .705, .79]), "need": ("only with the running trend", [0, 1])},
    "1-hour chart; trend = last broken swing (5 candles each side); limit order at the 0.62 pull-back of the newest leg, valid 48 candles; stop just beyond the swing.")
def a018_4(D, p): return leg(D, p)
@reg("B101-1", dict(tf=60, pv=5, q=.618, slq=.786, tpq=0., te=48, need=0), {**_LEG, "tf": (TF, [15, 30, 60, 240]), "slq": ("stop level", [.786, .886, 1.02]), "tpq": ("target: 0 = last high", [-.618, -.272, 0., .236]), "need": ("only with the running trend", [0, 1])},
    "1-hour chart, swings of 5 candles each side; limit order at 0.618, stop at 0.786; target = the end of the move (the speaker gives none).")
def b101_1(D, p): return leg(D, p)
@reg("A018-5", dict(tf=15, pv=2, gap=60, rr1=2.0), {"tf": (TF, [5, 15, 30, 60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "gap": ("most candles between the two swings", [30, 60, 120]), "mind": ("smallest difference %", [0., .001, .003])},
    "15-minute chart; swings of 2 candles each side, so the entry comes two candles after the swing; the same candles are compared on Ether; stop just beyond the swing.")
def a018_5(D, p):
    tf = p["tf"]; X = D.b(tf, 0, "e")
    def f(V):
        q = V.piv(p["pv"]); xl = X.l if V.sg > 0 else -X.h; return K(_smt, V, xl, q[4], q[5], q[6], q[7], p["pv"], p["gap"], p.get("mind", 0.))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _smt(o, h, l, c, e, xl, pl, pli, pl2, pl2i, R, gap, mind, out):
    k = 0; seen = -1
    for i in range(1, len(c)):
        if pli[i] == seen or pl2i[i] < 0: continue
        seen = pli[i]; a, b = pli[i], pl2i[i]
        if a - b > gap or i - a != R: continue
        x = y = 1e18
        for j in range(max(a - R, 0), a + R + 1): x = min(x, xl[j])
        for j in range(max(b - R, 0), min(b + R + 1, i + 1)): y = min(y, xl[j])
        if pl[i] > pl2[i] + mind * abs(pl[i]) and x < y - mind * abs(y): k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, pl[i] - .0002 * abs(pl[i]), np.nan, np.nan, np.inf, np.nan)
    return k

# ---- support / resistance wicks
@njit(cache=True, nogil=True)
def _untouched(o, h, l, c, e, pl, pli, ph, wick, within, TE, tf, buf, out):
    k = 0; n = len(c); lv = np.empty(400); ix = np.empty(400, np.int64); m = 0; seen = -1; sw = -1; lo = lev = 0.0
    for i in range(1, n):
        hit = -1; w = 0
        for j in range(m):                                                    # levels this candle goes through
            if l[i] < lv[j]:
                if hit < 0 or lv[j] < lev: lev = lv[j]
                hit = i
            else: lv[w] = lv[j]; ix[w] = ix[j]; w += 1
        m = w
        if hit >= 0:
            if sw < 0 or i - sw > within: lo = l[i]
            sw = i
        if sw >= 0 and i - sw <= within:
            lo = min(lo, l[i]); r = h[i] - l[i]
            if r > 0 and (min(o[i], c[i]) - l[i] >= wick * r or h[i] - max(o[i], c[i]) >= wick * r) and c[i] > lev:
                k = put(out, k, e[i], 1, 1, h[i], e[i] + TE * tf, lo, np.nan, lo - buf * abs(lo), ph[i], np.nan, np.inf, np.nan); sw = -1
        if pli[i] != seen:
            seen = pli[i]
            if m < 400 and seen >= 0:
                ok = True
                for j in range(seen + 1, i + 1):
                    if l[j] < pl[i]: ok = False
                if ok: lv[m] = pl[i]; ix[m] = i; m += 1
            elif m >= 400: m = 0
    return k
@reg("A015-1", dict(tf=60, pv=5, wick=.5, within=3, te=3, minrr=1.0), {"tf": (TF, [15, 30, 60, 240]), "pv": ("swing size", [3, 5, 8, 12]), "wick": ("wick share of the candle", [.4, .5, .6]), "within": ("candles after the sweep", [1, 3, 6]), "te": ("candles to trigger", [1, 3, 6]), "minrr": ("smallest reward", [0., 1., 1.5, 2.])},
    "Zone = a swing (5 candles each side) not touched since; a hammer or inverted hammer within 3 candles after price goes beyond it; order at that candle's break, good for 3 candles; stop just beyond the sweep; target = last opposite swing, skipped below 1:1.")
def a015(D, p):
    def f(V): q = V.piv(p["pv"]); return K(_untouched, V, q[4], q[5], q[0], p["wick"], p["within"], p["te"], p["tf"], BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _dbl(o, h, l, c, e, pl, pli, ph, tol, look, wick, buf, out):
    k = 0; P = np.empty(4000); I = np.empty(4000, np.int64); m = 0; seen = -1
    for i in range(1, len(c)):
        if pli[i] != seen:
            seen = pli[i]
            if m == 4000: P[:2000] = P[2000:].copy(); I[:2000] = I[2000:].copy(); m = 2000
            P[m] = pl[i]; I[m] = seen; m += 1
        r = h[i] - l[i]
        if r <= 0 or min(o[i], c[i]) - l[i] < wick * r: continue
        done = False; a = m - 1
        while a >= 1 and i - I[a] <= look and not done:
            b = a - 1
            while b >= 0 and i - I[b] <= look:
                if abs(P[a] - P[b]) <= tol * abs(c[i]):
                    lv = min(P[a], P[b])
                    if l[i] < lv and c[i] > lv: done = True; break
                b -= 1
            a -= 1
        if done: k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, l[i] - buf * abs(l[i]), ph[i] - .0005 * abs(ph[i]), np.nan, np.inf, np.nan)
    return k
@reg("A016-1", dict(tf=60, pv=3, tol=.004, look=100, wick=.5, minrr=1.0), {"tf": (TF, [15, 30, 60, 240]), "pv": ("swing size", [2, 3, 5, 8]), "tol": ("zone width", [.002, .004, .008]), "look": ("zone from last candles", [50, 100, 200]), "wick": ("wick share of the candle", [.4, .5, .6, .7]), "minrr": ("smallest reward", [0., 1., 1.5, 2.])},
    "Support = two swing lows (3 candles each side) within 0.4% in the last 100 candles; the wick is at least half of the candle, goes beyond the zone and closes back; stop just beyond the wick; target just before the last opposite swing, skipped below 1:1.")
def a016_1(D, p):
    def f(V): q = V.piv(p["pv"]); return K(_dbl, V, q[4], q[5], q[0], p["tol"], p["look"], p["wick"], BUF)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _fvgmid(o, h, l, c, e, tf, a, m, kb, frac, sb, cap, look, TE, out):
    k = 0
    for i in range(22, len(c)):
        if l[i] > h[i - 2] and c[i - 1] - o[i - 1] >= kb * a[i - 2] and c[i] > m[i]:
            g = l[i] - h[i - 2]; px = l[i] - frac * g; sl = h[i - 2] - sb * g; R = px - sl; t = -1e18
            for j in range(max(0, i - look), i + 1): t = max(t, h[j])
            if t < px + R or t > px + cap * R: t = px + cap * R
            k = put(out, k, e[i], 1, 2, px, e[i] + TE * tf, sl, np.nan, sl, t, np.nan, np.inf, np.nan)
    return k
@reg("A016-2", dict(tf=60, n=50, kb=1.5, frac=.5, sb=.1, cap=3.0, te=48), {"tf": (TF, [5, 15, 30, 60, 240]), "n": ("trend EMA", [20, 50, 100, 200]), "kb": ("gap candle body (x ATR)", [.8, 1., 1.5, 2.]), "frac": ("entry depth inside the gap", [0., .25, .5, .75]), "sb": ("stop beyond the gap (x gap)", [.1, .5, 1.]),
    "cap": ("largest target (x stop)", [2., 3., 4.]), "te": ("limit order kept (candles)", [24, 48, 96])}, "1-hour chart; trend = price beyond the 50 EMA; middle candle's body at least 1.5 ATR; limit order at 50% of the gap, kept 48 candles; stop 10% of the gap beyond it; target = the recent high or low, at most 1:3.")
def a016_2(D, p): return dict(od=sides(D, p, lambda V: K(_fvgmid, V, p["tf"], V.atr(), V.ema(p["n"]), p["kb"], p["frac"], p["sb"], p["cap"], 30, p["te"])))

# ---- session value areas
SESS = ((0, 540), (480, 1020), (840, 1380))
def sessions(D, pct):
    def f():
        m = D.n // 1440 + 1; d = np.arange(m, dtype=np.int64) * 1440; A = np.concatenate([d + a for a, _ in SESS]); Z = np.concatenate([d + b for _, b in SESS]); k = np.argsort(Z, kind="stable"); A, Z = A[k], Z[k]; q = Z <= D.n; A, Z = A[q], Z[q]
        r = span_profiles(D.h, D.l, D.v, A, Z, 50, pct); return Z, r[0], r[1], r[2]
    return D.memo(("sess", pct), f)
@njit(cache=True, nogil=True)
def _sva(o, h, l, c, e, v, vs, Z, hi, lo, minb, vr, far, sln, out):
    k = 0; s = -1; hit = False
    for i in range(25, len(c)):
        while s + 1 < len(Z) and Z[s + 1] <= e[i]: s += 1; hit = False
        if s < 1: continue
        if l[i] <= hi[s] and h[i] >= lo[s]: hit = True
        if not hit or not (hi[s] > hi[s - 1] and lo[s] > lo[s - 1]): continue
        if c[i] > hi[s] and c[i] > o[i] and c[i] >= h[i - 1] + minb * abs(c[i]) and v[i] < vr * vs[i] and c[i] <= hi[s] + far * (hi[s] - lo[s]):
            sl = 1e18
            for j in range(i - sln + 1, i + 1): sl = min(sl, l[j])
            k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl - .0002 * abs(sl), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A002-1", dict(tf=15, pct=.7, minb=.0003, vr=1.0, far=1.0, sln=1, rr1=2.0), {"tf": (TF, [5, 15, 30, 60]), "pct": ("value area share", [.6, .7, .8]), "minb": ("close beyond the last high by", [0., .0003, .001]), "vr": ("volume below (x average)", [.7, 1., 99.]), "far": ("distance from the value area (x height)", [.3, 1., 3.]), "sln": ("stop behind last candles", [1, 3, 5])},
    "Sessions in UTC: Asia 0-9, London 8-17, New York 14-23; value area = 70% of the volume; 'moving up' = both edges of the last finished session above those of the one before; price touched the area since; the close is at least 0.03% beyond the last candle's high (about $20) and no farther than one area height away.")
def a002(D, p):
    Z, poc, vah, val = sessions(D, p["pct"]); vs = D.vsma(p["tf"], 20)
    return dict(od=sides(D, p, lambda V: K(_sva, V, V.v, vs, Z, vah if V.sg > 0 else -val, val if V.sg > 0 else -vah, p["minb"], p["vr"], p["far"], p["sln"])))

# ---- trend line of the higher chart
@njit(cache=True, nogil=True)
def _tl(o, h, l, c, e, tf, H, ph, phi, ph2, ph2i, pl, sln, out):
    k = 0; used = -1; prev = np.nan
    for i in range(1, len(c)):
        b = e[i] // H - 1
        if b < 0 or ph2i[b] < 0: continue
        if ph[b] >= ph2[b]: continue
        s = (ph[b] - ph2[b]) / (phi[b] - ph2i[b]); f = lambda x: ph[b] + s * (x / H - 1 - phi[b])
        if phi[b] != used and c[i] > f(e[i]) and c[i - 1] <= f(e[i - 1]):
            used = phi[b]; sl = pl[b]
            if not sl < c[i]:
                sl = 1e18
                for j in range(max(0, i - sln), i + 1): sl = min(sl, l[j])
            k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl - .0002 * abs(sl), np.nan, np.nan, np.inf, np.nan)
    return k
@reg("A009-1", dict(ht=60, tf=15, pv=3, rr1=2.0, ber=1.0), {"ht": ("trend-line chart (min)", [30, 60, 240]), "tf": (TF, [5, 15, 30]), "pv": ("swing size", [2, 3, 5, 8])}, "Trend line = through the last two 1-hour swings (3 candles each side) when they fall (rise for sells); entry on the first 15-minute close across it; stop at the last 1-hour swing; target 1:2; stop to entry at 1:1.")
def a009(D, p):
    def f(V): q = V.piv(p["pv"], None, p["ht"]); return K(_tl, V, p["tf"], p["ht"], q[0], q[1], q[2], q[3], q[4], 20)
    return dict(od=sides(D, p, f))
