"""The entry rules of the 60 scalps as compiled functions, part 1 (NSC-01 .. NSC-33). Each is a line-by-line port of the live package nscalp (s01-s04.py) with its numbers as
settings. One signature for all: f(p, D, A, B, C, P, E, d0, d1, nx) -> number of signals.
p: 0 first and 1 last signal minute, 2 least and 3 most stop distance (NIFTY points), 4 target as a multiple of the risk (0: the rule's own or none), 5.. the rule's own numbers.
A, B, C: the charts (lib.TF); P: options (lib.OP); E: the signals found; days d0 .. d1 - 1; nx: a second exit list (only NSC-41 and NSC-52)."""
from collections import namedtuple
import math
import numpy as np
from numba import njit
from lib import (J, NAN, atm, bb, body, bos, box, color, cross, dmi, ema, ema_gap, engulf, ext, frange, heikin, line_break, nsw, opt_chart, order_blocks, pin, psar, quant, rma, rng, rsi, sma, sr_levels,
                 stoch, stop_by, strong, supertrend, swings, swp, swv, taken, touch, vwap_bars, way_of, atr)

# i: 0 day 1 minute 2 side 3 strike of its own contract (0: none) 4 minute of its own exit signal (999: none) 5 two lots 6 last minute of a resting buy order
# f: 0 NIFTY stop 1 NIFTY target 2 target of the second lot 3 option stop 4 option target 5 stop to cost after this many R 6 resting buy level 7 option price at the signal 8 / 9 option stop / target in points from the fill
EV = namedtuple("EV", "i f")


@njit(**J)
def push(E, p, n, d, m, s, st, tg, xs):
    if m < p[0] or m > p[1] or n >= E.i.shape[0] or (n >= 100 and E.i[n - 100, 0] == d): return n
    i, f = E.i[n], E.f[n]; i[0] = d; i[1] = m; i[2] = s; i[3] = 0; i[4] = xs; i[5] = 0; i[6] = 0; f[:] = NAN; f[0] = st; f[1] = tg; return n + 1


@njit(**J)
def go(E, p, n, D, d, m, s, lev, xs):
    """the usual entry: stop just beyond lev, target p[4] x the risk"""
    c = D.Cf[d, m]; st = stop_by(c, s, lev, p[2], p[3]); return push(E, p, n, d, m, s, st, c + s * p[4] * abs(c - st) if p[4] > 0 else NAN, xs)


@njit(**J)
def order(E, a, n):
    """the signals a .. n - 1 of one day by minute (stable)"""
    for x in range(a + 1, n):
        if E.i[x, 1] >= E.i[x - 1, 1]: continue
        ri, rf = E.i[x].copy(), E.f[x].copy(); y = x
        while y > a and E.i[y - 1, 1] > ri[1]: E.i[y] = E.i[y - 1]; E.f[y] = E.f[y - 1]; y -= 1
        E.i[y] = ri; E.f[y] = rf


@njit(**J)
def x_line(T, y, d, m, s):
    """the end of the first candle after minute m that closes on the wrong side of the line y"""
    for j in range(T.at[d, m] + 1, T.ds[d + 1]):
        if s * (T.c[j] - y[j]) < 0: return T.m[j]
    return 999


@njit(**J)
def two(E, a, n, tg2):
    """the signal just added (if it was) is for two lots"""
    if n > a: E.i[n - 1, 5] = 1; E.f[n - 1, 2] = tg2
    return n


# ---------------------------------------------------------------------------------------------------------------- s01.py
@njit(**J)
def s01(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 n3 6 n5 7 n9 8 wait
    T = A; n = 0
    for d in range(d0, d1):
        free = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0] or m0 <= free: continue
            if m0 > p[1] - T.tf: break
            for q in range(3):
                nn, k = (9, p[7]) if q == 0 else (5, p[6]) if q == 1 else (3, p[5])
                if i - nn < T.ds[d]: continue
                ok, hi, lo = box(T, i, nn, k)
                if not ok: continue
                s = 1 if T.c[i] > hi else -1 if T.c[i] < lo else 0
                if not s: continue
                a, b = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, m0, a, s, int(p[8]) * T.tf, b)
                if 0 <= m <= p[1]: n = go(E, p, n, D, d, m, s, b, 999); free = m
                break
    return n


@njit(**J)
def s02(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 wide 6 edge 7 pts 8 resting candles 9 start of the range
    T = A; n = 0; nr = int(p[8])
    for d in range(d0, d1):
        a = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[9]: continue
            if m > p[1]: break
            if a < 0: a = i
            if m < p[0] or i - a < 5: continue
            hi, lo = ext(T, -1, a, i - 1), ext(T, 1, a, i - 1); w = hi - lo
            if not w > 0 or w > p[5] * T.a14[i - 1]: continue
            s = 1 if T.c[i] > hi else -1 if T.c[i] < lo else 0
            if not s: continue
            ok = True
            for x in range(i - nr, i):
                if (T.c[x] < hi - p[6] * w) if s > 0 else (T.c[x] > lo + p[6] * w): ok = False
            if ok: c = D.Cf[d, m]; n = push(E, p, n, d, m, s, stop_by(c, s, ext(T, s, i - nr, i - 1), p[2], p[3]), c + s * p[7], 999)
    return n


@njit(**J)
def s03(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 n1 6 n2 7 body 8 closes on one side
    T, G = A, B; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); nh = int(p[8]); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            g = G.at[d, m]
            if g - nh + 1 < G.ds[d]: continue
            up = dn = True
            for x in range(g - nh + 1, g + 1):
                z = G.c[x] - D.vw[d, G.m[x]]
                if not z > 0: up = False
                if not z < 0: dn = False
            s = 1 if up else -1 if dn else 0
            if not s or not (s * (a[i] - b[i]) > 0 and s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 1]) > 0 and s * (T.c[i] - a[i]) > 0): continue
            lev = T.l[i] if s > 0 else T.h[i]
            if s * (lev - a[i]) > 0 or not (pin(T, i) == s or (color(T, i) == s and body(T, i) >= p[7] * rng(T, i))): continue
            xs = 999
            for j in range(i + 1, T.ds[d + 1]):
                if (T.c[j] < T.l[j - 1]) if s > 0 else (T.c[j] > T.h[j - 1]): xs = T.m[j]; break
            n = go(E, p, n, D, d, m, s, lev, xs)
    return n


@njit(**J)
def _side04(T, e, v, j):
    return 1 if T.c[j] > max(e[j], v[j]) else -1 if T.c[j] < min(e[j], v[j]) else 0


@njit(**J)
def s04(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 n 6, 7 flat 8 wait
    T = A; e, v = ema(T.c, int(p[5])), vwap_bars(D, T); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - T.tf: break
            s = _side04(T, e, v, i)
            if not s or _side04(T, e, v, i - 1) == s or color(T, i) != s: continue
            r = T.a14[i]
            if abs(e[i] - e[i - 3]) < p[6] * r and abs(e[i] - v[i]) < p[7] * r: continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, m0, top, s, int(p[8]) * T.tf, end)
            if m < 0: continue
            xs = 999
            for j in range(T.at[d, m] + 1, T.ds[d + 1]):
                if s * (T.c[j] - e[j]) < 0 and color(T, j) == -s: xs = T.m[j]; break
            n = go(E, p, n, D, d, m, s, end, xs)
    return n


@njit(**J)
def s05(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 big 6 only outside yesterday's range
    T = A; v = vwap_bars(D, T); n = 0
    for d in range(d0, d1):
        H, L = D.dH[d - 1], D.dL[d - 1]
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = (1 if T.c[i] > H else -1 if T.c[i] < L else 0) if p[6] > 0 else (1 if T.c[i] > v[i] else -1)
            if not s or engulf(T, i) != s or not s * (T.c[i] - v[i]) > 0 or rng(T, i) > p[5] * T.a14[i - 1]: continue
            far = min(v[i], T.l[i], T.l[i - 1]) if s > 0 else max(v[i], T.h[i], T.h[i - 1])
            if s * (T.c[i] - far) + 1 > p[3]: continue
            n = go(E, p, n, D, d, m, s, far, 999)
    return n


@njit(**J)
def s06(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 n of the slow chart 6 n of the fast chart
    T, G = A, B; gh, gl, h, l = ema(G.h, int(p[5])), ema(G.l, int(p[5])), ema(T.h, int(p[6])), ema(T.l, int(p[6])); n = 0; way = np.zeros(len(G.c), np.int64); w = 0
    for i in range(len(G.c)):
        if G.c[i] > gh[i]: w = 1
        elif G.c[i] < gl[i]: w = -1
        way[i] = w
    st, far = np.zeros(2, np.int64), np.zeros(2)
    for d in range(d0, d1):
        st[:] = 0; far[:] = NAN
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            for z in range(2):
                s = 1 - 2 * z; good, wrong = (T.c[i] > h[i], T.c[i] < l[i]) if s > 0 else (T.c[i] < l[i], T.c[i] > h[i]); low = T.l[i] if s > 0 else T.h[i]
                if wrong: st[z] = 1; continue
                if st[z] == 0: continue
                if st[z] == 1:
                    if good: st[z] = 2; far[z] = low
                    continue
                far[z] = min(far[z], low) if s > 0 else max(far[z], low)
                if color(T, i) == -s: st[z] = 3
                elif st[z] == 3 and good and color(T, i) == s:
                    st[z] = 0; g = G.at[d, m]
                    if way[g] == s: n = two(E, n, go(E, p, n, D, d, m, s, min(far[z], l[i]) if s > 0 else max(far[z], h[i]), x_line(T, l if s > 0 else h, d, m, s)), NAN)
    return n


@njit(**J)
def s07(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 tallest first candle 6 tolerance 7 how deep it may come back
    T = A; n = 0
    for d in range(d0, d1):
        f = T.ds[d]; n0 = n
        if T.t0[f] != 0: continue
        hi, lo = T.h[f], T.l[f]
        if hi - lo > p[5]: continue
        tol = p[6] * hi
        for z in range(2):
            s = 1 - 2 * z; lev = hi if s > 0 else lo; mid = lev - s * p[7] * (hi - lo); st = 0; top = back = NAN
            for i in range(f + 1, T.ds[d + 1]):
                m = T.m[i]
                if m > p[1]: break
                far, near, c = (T.h[i], T.l[i], T.c[i]) if s > 0 else (T.l[i], T.h[i], T.c[i])
                if st and s * (c - mid) < 0: st = 0; continue
                if st == 0:
                    if s * (c - lev) > 0: st = 1; top = far
                elif st == 1:
                    if s * (near - lev) <= tol: st = 2; back = near
                    else: top = max(top, far) if s > 0 else min(top, far)
                else:
                    back = min(back, near) if s > 0 else max(back, near)
                    if s * (c - top) > 0: n = go(E, p, n, D, d, m, s, back, 999); st = 1; top = far
        order(E, n0, n)
    return n


@njit(**J)
def s08(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 RSI length 6 line 7 SAR step 8 SAR most
    T = A; o, h, l, c = heikin(T.o, T.h, T.l, T.c); r = rsi(c, int(p[5])); sar, dr = psar(h, l, p[7], p[8]); n = 0; sd = np.zeros(len(c), np.int64)
    for i in range(len(c)): sd[i] = 1 if r[i] > p[6] and c[i] > o[i] and l[i] > sar[i] and dr[i] > 0 else -1 if r[i] < 100 - p[6] and c[i] < o[i] and h[i] < sar[i] and dr[i] < 0 else 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - T.tf: break
            s = sd[i]
            if not s or sd[i - 1] == s: continue
            lev, end = (h[i], l[i]) if s > 0 else (l[i], h[i]); m = taken(D, d, m0, lev, s, T.tf, NAN)
            if m < 0: continue
            n = go(E, p, n, D, d, m, s, end, min(max(m0 + T.tf, m + 1), 374) if i + 1 < T.ds[d + 1] and s * (c[i + 1] - lev) <= 0 else 999)
    return n


@njit(**J)
def s09(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5, 6 Supertrend 7 RSI length 8 half gap of the RSI lines
    T = A; o, h, l, c = heikin(T.o, T.h, T.l, T.c); v = vwap_bars(D, T); dr = supertrend(h, l, c, int(p[5]), p[6])[1]; r = rsi(c, int(p[7])); up, dn = 50 + p[8], 50 - p[8]; n = 0
    sd = np.zeros(len(c), np.int64)
    for i in range(len(c)): sd[i] = 1 if c[i] > o[i] and c[i] > v[i] and dr[i] > 0 and r[i] > up else -1 if c[i] < o[i] and c[i] < v[i] and dr[i] < 0 and r[i] < dn else 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = sd[i]
            if not s or sd[i - 1] == s: continue
            xs = 999
            for j in range(i + 1, T.ds[d + 1]):
                for q in range(T.t0[j], min(T.t0[j] + T.tf, 375)):
                    if (D.L[d, q] < l[j - 1]) if s > 0 else (D.H[d, q] > h[j - 1]): xs = q; break
                if xs < 999: break
                if (c[j] < o[j] or r[j] < dn) if s > 0 else (c[j] > o[j] or r[j] > up): xs = T.m[j]; break
            n = go(E, p, n, D, d, m, s, l[i] if s > 0 else h[i], xs)
    return n


@njit(**J)
def s10(p, D, A, B, C, P, E, d0, d1, nx):                                    # 5 n1 6 n2 7 slope 8 over how many candles
    T = A; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); k = int(p[8]); n = 0
    for d in range(d0, d1):
        last = 0
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            if last and last * (T.c[i] - b[i]) < 0: last = 0
            s = 0
            for z in (1, -1):
                if z * (a[i] - b[i]) > 0 and z * (a[i] - a[i - 1]) > 0 and z * (b[i] - b[i - k]) >= p[7] * T.a14[i] and z * (T.c[i] - a[i]) > 0 and color(T, i) == z: s = z; break
            if not s or s == last: continue
            last = s; n = go(E, p, n, D, d, m, s, T.l[i] if s > 0 else T.h[i], x_line(T, b, d, m, s))
    return n


# ---------------------------------------------------------------------------------------------------------------- s02.py
@njit(**J)
def s201(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 quiet 6 candles 7 big 8 body 9 small 10 pts 11 wait
    T = A; n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            if T.m[i] < p[0] - T.tf: continue
            if T.m[i] > p[1] - T.tf: break
            s = strong(T, i, p[8], p[7])
            if not s: continue
            ok, hi, lo = box(T, i, int(p[6]), p[5])
            if not ok or not s * (T.c[i] - (hi if s > 0 else lo)) > 0: continue
            for j in range(i + 1, i + 1 + int(p[11])):
                if j >= T.ds[d + 1] or s * (T.c[j] - (T.h[i] + T.l[i]) / 2) < 0: break
                if color(T, j) == -s and rng(T, j) <= p[9] * rng(T, i):
                    m = T.m[j]; c = D.Cf[d, m]; n = push(E, p, n, d, m, s, stop_by(c, s, T.l[i] if s > 0 else T.h[i], p[2], p[3]), c + s * p[10], 999); break
    return n


@njit(**J)
def s203(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 start 6 length 7 option points
    T = A; a, b = int(p[5]), int(p[5] + p[6]); n = 0
    for d in range(d0, d1):
        if not np.isfinite(D.C[d, b - 1]): continue
        hi, lo = frange(D, d, a, b)
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < max(p[0], b + T.tf - 1): continue
            if m > p[1]: break
            s = 1 if T.c[i] > hi else -1 if T.c[i] < lo else 0
            if s:
                a0 = n; n = go(E, p, n, D, d, m, s, T.l[i - 1] if s > 0 else T.h[i - 1], 999)
                if n > a0: E.f[n - 1, 9] = p[7] if p[7] > 0 else NAN
                break
    return n


@njit(**J)
def s204(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 RSI length 6 back 7 body
    T = A; v, r = vwap_bars(D, T), rsi(T.c, int(p[5])); n = 0
    for d in range(d0, d1):
        used = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if T.c[i] > v[i] else -1 if T.c[i] < v[i] else 0
            if not s or not s * (r[i] - 50) > 0 or color(T, i) != s or body(T, i) < p[7] * rng(T, i): continue
            a = max(i - int(p[6]), T.ds[d], used + 1); dip = q = -1
            for x in range(i - 1, a - 1, -1):
                if dip < 0 and s * (r[x] - 50) < 0: dip = x
                if q < 0 and color(T, x) == -s: q = x
            if dip < 0 or q < 0 or not s * (T.c[i] - (T.h[q] if s > 0 else T.l[q])) > 0: continue
            used = i; n = go(E, p, n, D, d, m, s, ext(T, s, min(q, dip), i), 999)
    return n


@njit(**J)
def _sweep(T, S, x, s):
    lv = swv(T, S, x - 1, -s, 0); return lv == lv and ((T.l[x] < lv < T.c[x]) if s > 0 else (T.h[x] > lv > T.c[x]))


@njit(**J)
def s205(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 swing 6 points from the block 7 look back 8, 9 strong candle
    T = A; S = swings(T, int(p[5])); look = int(p[7]); OB = (order_blocks(T, S, 1, look), order_blocks(T, S, -1, look)); n = 0; used = np.zeros(2, np.int64)
    for d in range(d0, d1):
        used[:] = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            for z in range(2):
                s = 1 - 2 * z
                if not (pin(T, i) == s or engulf(T, i) == s or strong(T, i, p[8], p[9]) == s): continue
                j = -1
                for x in range(i, max(i - 3, T.ds[d] - 1, used[z]), -1):
                    if _sweep(T, S, x, s): j = x; break
                if j < 0: continue
                end = ext(T, s, j, i); c = T.c[i]; lo, hi, q0, dead, cnt = OB[z]; hit = False
                for y in range(cnt[i] - 1, -1, -1):
                    if q0[y] < i - look: break
                    if dead[y] > i and q0[y] < j and ((end <= hi[y] + p[6] and c > lo[y]) if s > 0 else (end >= lo[y] - p[6] and c < hi[y])): hit = True; break
                if not hit: continue
                cf = D.Cf[d, m]; st = stop_by(cf, s, end, p[2], p[3]); need = p[4] * abs(c - st); used[z] = i; tg = NAN
                for y in range(12):
                    v = swv(T, S, i, s, y)
                    if v == v and s * (v - c) >= need and (tg != tg or s * (tg - v) > 0): tg = v
                n = push(E, p, n, d, m, s, st, tg if tg == tg else c + s * need, 999)
    return n


@njit(**J)
def s206(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 which candle 6 n 7 tall 8, 9 share of its height
    T = A; a = sma(T.c, int(p[6])); n = 0
    for d in range(d0, d1):
        f = -1; n0 = n
        for i in range(T.ds[d], T.ds[d + 1]):
            if T.t0[i] == (int(p[5]) - 1) * T.tf: f = i; break
        if f < 0: continue
        hi, lo = T.h[f], T.l[f]; h = (hi - lo) * (p[9] if hi - lo > p[7] else p[8])
        for s in (1, -1):
            for i in range(f + 1, T.ds[d + 1]):
                m = T.m[i]
                if m > p[1]: break
                if s * (T.c[i] - (hi if s > 0 else lo)) > 0 and s * (T.c[i] - a[i]) > 0: n = go(E, p, n, D, d, m, s, T.c[i] - s * h, x_line(T, a, d, m, s)); break
        order(E, n0, n)
    return n


@njit(**J)
def _cross207(P, k, cp, K, p, X, out):
    """minutes at which the later of the two crosses came, with the turning low before"""
    out[:] = NAN; off, ok = opt_chart(P, k, cp, K, X)
    if not ok: return
    N = off + 375; o, h, l, c = X[0, :N], X[1, :N], X[2, :N], X[3, :N]; a, b = ema_gap(c, int(p[7])), ema_gap(c, int(p[8])); x = ema_gap(c, int(p[9])) - ema_gap(c, int(p[10])); y = ema_gap(x, int(p[11])); near = int(p[12])
    for e in range(1, N):
        if not (a[e] > b[e] and a[e - 1] <= b[e - 1]): continue
        z = -1
        for q in range(max(e - near, 1), min(e + near, N - 1) + 1):
            if x[q] > y[q] and x[q - 1] <= y[q - 1]: z = q
        if z < 0: continue
        for i in range(max(e, z), min(max(e, z) + 2, N)):
            if i < off or not (a[i] > b[i] and x[i] > y[i] and c[i] > a[i] and c[i] > o[i]): continue
            q = max(e - 1, 1)
            while q > 1 and not (l[q] <= l[q - 1] and l[q] < l[q + 1]): q -= 1
            low = np.inf
            for w in range(q, i + 1):
                if l[w] < low: low = l[w]
            out[i - off] = low; break


@njit(**J)
def s207(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 Supertrend 7, 8 averages 9, 10, 11 MACD 12 near 13 least 14 most
    dr = supertrend(A.h, A.l, A.c, int(p[5]), p[6])[1]; X = np.empty((4, 750)); mk = P.nK.max(); R = np.empty((2, mk, 375)); done = np.zeros((2, mk), np.uint8); n = 0
    for d in range(d0, d1):
        k = d - d0; done[:] = 0
        for m in range(int(p[0]), int(min(p[1], 374)) + 1):
            if not np.isfinite(D.C[d, m]): continue
            s = int(dr[A.at[d, m]])
            if not s: continue
            K = atm(D.Cf[d, m]); cp = 0 if s > 0 else 1; j = (K - P.k0[k]) // 50
            if not 0 <= j < P.nK[k]: continue
            if not done[cp, j]: _cross207(P, k, cp, K, p, X, R[cp, j]); done[cp, j] = 1
            low = R[cp, j, m]
            if low != low: continue
            c = P.px[P.row[k] + cp * P.nK[k] + j, m, 3] * .05
            if not c > 0: continue
            st = c - min(max(c - low, p[13] * c), p[14] * c); a = n; n = push(E, p, n, d, m, s, NAN, NAN, 999)
            if n > a: E.i[a, 3] = K; E.f[a, 3] = st; E.f[a, 4] = c + p[4] * (c - st) if p[4] > 0 else NAN; E.f[a, 7] = c
    return n


@njit(**J)
def _chart208(P, k, cp, K, p, X, hi, low, ex):
    hi[:] = NAN; ex[:] = 0; off, ok = opt_chart(P, k, cp, K, X)
    if not ok: return
    N = off + 375; o, h, l, c = X[0, :N], X[1, :N], X[2, :N], X[3, :N]; a, b = ema_gap(c, int(p[5])), ema_gap(c, int(p[6])); w = int(p[7]); g = int(p[11])
    for i in range(off, N): ex[i - off] = c[i] < a[i]
    for i in range(max(off + 1, 12), N):
        if not (c[i] > o[i] and c[i - 1] < o[i - 1]): continue
        q = i - 1
        while q > i - 4 and c[q - 1] < o[q - 1]: q -= 1
        if q - w < 0: continue
        ok = a[i] - b[i] > a[i - g] - b[i - g]
        for x in range(q - w, i + 1):
            if not a[x] > b[x] or (l[x] <= b[x] and h[x] >= a[x]): ok = False
        if not ok: continue
        lo = np.inf
        for x in range(q, i + 1):
            if l[x] < lo: lo = l[x]
        hi[i - off] = h[i]; low[i - off] = lo


@njit(**J)
def s208(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 candles since the cross 8 minutes the order rests 9 least 10 most 11 gap compared with
    X = np.empty((4, 750)); mk = P.nK.max(); R, L = np.empty((2, mk, 375)), np.empty((2, mk, 375)); ex = np.zeros((2, mk, 375), np.uint8); done = np.zeros((2, mk), np.uint8); n = 0
    for d in range(d0, d1):
        k = d - d0; done[:] = 0
        for m in range(int(p[0]), int(min(p[1], 374)) + 1):
            if not np.isfinite(D.C[d, m]): continue
            K = atm(D.Cf[d, m]); j = (K - P.k0[k]) // 50
            if not 0 <= j < P.nK[k]: continue
            for cp in range(2):
                if not done[cp, j]: _chart208(P, k, cp, K, p, X, R[cp, j], L[cp, j], ex[cp, j]); done[cp, j] = 1
                hi = R[cp, j, m]
                if hi != hi: continue
                st = hi - min(max(hi - L[cp, j, m], p[9] * hi), p[10] * hi); xs = 999
                for q in range(m + 2, 375):
                    if ex[cp, j, q]: xs = q; break
                a = n; n = push(E, p, n, d, m, 1 - 2 * cp, NAN, NAN, xs)
                if n > a:
                    E.i[a, 3] = K; E.i[a, 6] = m + int(p[8]); E.f[a, 3] = st; E.f[a, 6] = hi + .05; E.f[a, 7] = hi
                    if p[4] > 0: E.f[a, 4] = hi + p[4] * (hi - st)
    return n


@njit(**J)
def s209(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 wait 8 no trades at noon 9 0 as taught, 1 always held, 2 always a target
    T = A; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); n = 0
    for d in range(d0, d1):
        w = np.zeros(11)
        for q in range(11): h, l, c = D.dH[d - 11 + q], D.dL[d - 11 + q], D.dC[d - 11 + q]; w[q] = 2 * abs((h + l + c) / 3 - (h + l) / 2)
        hold = w[10] < w[:10].mean() if p[9] == 0 else p[9] == 1; free = -1
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - 1: break
            s = -color(T, i); j = i - 1
            if not s or m0 <= free or color(T, j) != s or not (s * (T.c[j] - a[j]) > 0 and s * (T.c[j] - b[j]) > 0): continue
            lev, end = (T.h[j], min(T.l[i], T.l[j])) if s > 0 else (T.l[j], max(T.h[i], T.h[j])); m = taken(D, d, m0, lev, s, int(p[7]) * T.tf, end)
            if m < 0 or m > p[1] or (p[8] > 0 and 105 <= m < 195): continue
            free = m; c = D.Cf[d, m]; st = stop_by(c, s, end, p[2], p[3])
            n = push(E, p, n, d, m, s, st, NAN, x_line(T, b, d, m, s)) if hold else push(E, p, n, d, m, s, st, c + s * max(p[4], .5) * abs(c - st), 999)
    return n


# ---------------------------------------------------------------------------------------------------------------- s03.py
@njit(**J)
def s302(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 tolerance
    T = A; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); n = 0
    for d in range(d0, d1):
        s = 0; done = True; away = False
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            x = cross(a, b, i)
            if x: s = x; done = away = False
            if done or not s: continue
            if away and color(T, i) == s and color(T, i - 1) == -s and s * (a[i] - b[i]) > 0 and s * T.c[i] - max(s * a[i], s * b[i]) > 0:
                near = ext(T, s, i - 1, i)
                if s * (near - b[i]) <= p[7] * b[i]: done = True; n = go(E, p, n, D, d, m, s, near, 999); continue
            if ((T.l[i] - b[i]) if s > 0 else (b[i] - T.h[i])) > 0: away = True
    return n


@njit(**J)
def s303(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 long average 6, 7 bands 8 Stochastic 9 its line 10 tight 11 candles
    T = A; e = ema(T.c, int(p[5])); lo, mid, hi = bb(T.c, int(p[6]), p[7]); k, dd = stoch(T.h, T.l, T.c, int(p[8]), 3, 3); w = hi - lo; aw = sma(w, 100); nl = int(p[11]); n = 0
    for d in range(d0, d1):
        last = -9
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if T.c[i] > e[i] else -1 if T.c[i] < e[i] else 0
            if not s or i - last < 3 or not lo[i] < T.c[i] < hi[i]: continue
            ok = True; dip = turn = False
            for j in range(i - nl + 1, i + 1):
                if not s * (T.c[j] - e[j]) > 0: ok = False
                if s * ((T.l[j] - lo[j]) if s > 0 else (T.h[j] - hi[j])) < 0: dip = True
                if cross(k, dd, j) == s and ((k[j] < p[9]) if s > 0 else (k[j] > 100 - p[9])): turn = True
            if not (ok and dip and turn) or not s * (k[i] - dd[i]) > 0 or w[i] < p[10] * aw[i] or not s * (mid[i] - T.c[i]) > 0: continue
            last = i; c = D.Cf[d, m]; st = stop_by(c, s, ext(T, s, i - nl + 1, i), p[2], p[3]); r = p[4] * abs(c - st)
            n = two(E, n, push(E, p, n, d, m, s, st, mid[i] if r == 0 else c + s * r, x_line(T, e, d, m, s)), (hi[i] if s > 0 else lo[i]) if r == 0 else c + 2 * s * r)
    return n


@njit(**J)
def ut_bot(T, key, k):
    a = atr(T.h, T.l, T.c, k); t = 0.0; N = len(T.c); y = np.zeros(N, np.int64)
    for i in range(1, N):
        q = a[i] * key if a[i] == a[i] else 0.0; c, b, pt = T.c[i], T.c[i - 1], t
        t = max(pt, c - q) if c > pt and b > pt else min(pt, c + q) if c < pt and b < pt else c - q if c > pt else c + q
        if i > k: y[i] = 1 if c > t and b <= pt else -1 if c < t and b >= pt else 0
    return y


@njit(**J)
def s306(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 key 6 ATR 7 average 8 wait 9 no signals 10:00 - 11:30
    T = A; u, e = ut_bot(T, p[5], int(p[6])), ema(T.c, int(p[7])); n = 0
    for d in range(d0, d1):
        s = q = 0
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            if u[i]: s, q = u[i], i
            if not s: continue
            if i - q > p[8]: s = 0; continue
            if s * (T.c[i] - e[i]) > 0:
                if p[9] == 0 or m < 45 or m >= 135: n = go(E, p, n, D, d, m, s, T.l[q] if s > 0 else T.h[q], 999)
                s = 0
    return n


@njit(**J)
def s307(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 far 7 body 8 size
    T = A; e = ema(T.c, int(p[5])); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - T.tf: break
            s = color(T, i); w = T.a14[i]
            if not s or body(T, i) < p[7] * rng(T, i) or rng(T, i) < p[8] * w: continue
            near = e[i] - T.h[i] if s > 0 else T.l[i] - e[i]
            if not near > 0 or s * (e[i] - T.c[i]) < p[6] * w: continue
            m = taken(D, d, m0, T.h[i] if s > 0 else T.l[i], s, T.tf, NAN)
            if m < 0 or not s * (e[i] - D.Cf[d, m]) > 0: continue
            xs = 999; reach = -1
            for q in range(i + 1, T.ds[d + 1]):
                if reach >= 0 and T.m[q] > m0 + T.tf and T.m[q] > m and color(T, q) == -s and ((T.l[q] <= e[q]) if s > 0 else (T.h[q] >= e[q])): xs = T.m[q]; break
                if reach < 0 and s * ((T.h[q] if s > 0 else T.l[q]) - e[q]) >= 0: reach = q
            c = D.Cf[d, m]; st = stop_by(c, s, ext(T, s, i - 1, i), p[2], p[3]); n = two(E, n, push(E, p, n, d, m, s, st, e[i] if p[4] == 0 else c + s * p[4] * abs(c - st), xs), NAN)
    return n


@njit(**J)
def s308(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 tolerance
    T = A; a, b, v = ema(T.c, int(p[5])), ema(T.c, int(p[6])), vwap_bars(D, T); n = 0
    for d in range(d0, d1):
        last = -9
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if a[i] > b[i] > v[i] else -1 if a[i] < b[i] < v[i] else 0
            if not s or i - last < 3 or not s * (T.c[i] - b[i]) > 0: continue
            near = ext(T, s, i - 1, i)
            if s * (near - b[i]) > p[7] * b[i] or not (pin(T, i) == s or engulf(T, i) == s): continue
            far = min(v[i], near) if s > 0 else max(v[i], near)
            if s * (T.c[i] - far) + 1 > p[3]: continue
            last = i; n = go(E, p, n, D, d, m, s, far, 999)
    return n


@njit(**J)
def s309(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6, 7 Supertrend 8 candles for the stop
    T = A; e = ema(T.c, int(p[5])); line, dr = supertrend(T.h, T.l, T.c, int(p[6]), p[7]); c = T.c; n = 0
    for d in range(d0, d1):
        sign = 0; used = True; o1 = o2 = NAN                                 # the Supertrend's last line while it was up / down
        for i in range(max(T.ds[d] - 60, 1), T.ds[d + 1]):
            if dr[i] > 0: o1 = line[i]
            elif dr[i] < 0: o2 = line[i]
            x = 1 if c[i] > e[i] and c[i - 1] <= e[i - 1] and c[i] > c[i - 1] else -1 if c[i] < e[i] and c[i - 1] >= e[i - 1] and c[i] < c[i - 1] else 0
            if x: sign = x; used = False
            s = sign
            if i < T.ds[d] or used or not s or not s * (c[i] - e[i]) > 0 or not s * dr[i] > 0 or s * (c[i] - (o2 if s > 0 else o1)) <= 0: continue
            used = True; m = T.m[i]
            if m < p[0] or m > p[1]: continue
            xs = 999
            for j in range(i + 1, T.ds[d + 1]):
                if s * dr[j] < 0: xs = T.m[j]; break
            n = go(E, p, n, D, d, m, s, ext(T, s, i - int(p[8]) + 1, i), xs)
    return n


@njit(**J)
def s310(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 swing 6 big 7 candles for the retest 8 tolerance
    T = A; S = swings(T, int(p[5])); n = 0
    for d in range(d0, d1):
        n0 = n
        for i in range(T.ds[d], T.ds[d + 1]):
            if T.m[i] < p[0]: continue
            if T.m[i] > p[1]: break
            for s in (1, -1):
                lev = bos(T, S, i, s)
                if lev != lev: continue
                a, b = swv(T, S, i, -s, 0), swv(T, S, i, -s, 1)
                if not s * (a - b) > 0: continue
                j = i
                if s * (T.c[i] - (T.l[i] if s > 0 else T.h[i])) + 1 > p[6]:
                    j = -1
                    for x in range(i + 1, min(i + 1 + int(p[7]), T.ds[d + 1])):
                        if s * (T.c[x] - lev) < -p[8] * lev: break
                        if ((T.l[x] <= lev * (1 + p[8])) if s > 0 else (T.h[x] >= lev * (1 - p[8]))) and s * (T.c[x] - lev) > 0 and color(T, x) == s: j = x; break
                    if j < 0: continue
                n = go(E, p, n, D, d, T.m[j], s, T.l[j] if s > 0 else T.h[j], 999)
        order(E, n0, n)
    return n


# ---------------------------------------------------------------------------------------------------------------- s04.py
@njit(**J)
def s402(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 minutes of the range 6 pullback
    T = A; r = int(p[5]); n = 0
    for d in range(d0, d1):
        hi, lo = frange(D, d, 0, r); n0 = n
        if not hi > lo: continue
        for s in (1, -1):
            lev = hi if s > 0 else lo; top = back = NAN
            for i in range(T.ds[d], T.ds[d + 1]):
                m = T.m[i]
                if m < r: continue
                if m > p[1]: break
                far, near = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i])
                if top != top:
                    if s * (far - lev) > 0: top = far
                    continue
                if back == back and s * (far - top) > 0: n = go(E, p, n, D, d, m, s, back, 999); top = far; back = NAN; continue
                if s * (far - top) > 0: top = far; continue
                if back == back: back = min(back, near) if s > 0 else max(back, near)
                elif s * (top - near) >= p[6] * T.a14[i]: back = near
        order(E, n0, n)
    return n


@njit(**J)
def s403(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 long average 6, 7 Supertrend 8 wait 9 swing of the trail
    T = A; e = ema(T.c, int(p[5])); dr = supertrend(T.h, T.l, T.c, int(p[6]), p[7])[1]; k = int(p[9]); S = swings(T, k); n = 0
    for d in range(d0, d1):
        q = -1; qs = 0
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            s = 1 if T.c[i] > e[i] and dr[i] > 0 else -1 if T.c[i] < e[i] and dr[i] < 0 else 0
            if not s: q = -1; continue
            if (1 if T.c[i - 1] > e[i - 1] and dr[i - 1] > 0 else -1 if T.c[i - 1] < e[i - 1] and dr[i - 1] < 0 else 0) != s: q, qs = i, s; continue
            if q < 0 or qs != s: continue
            if i - q > p[8]: q = -1; continue
            if not s * (T.c[i] - (T.h[q] if s > 0 else T.l[q])) > 0: continue
            end = T.l[q] if s > 0 else T.h[q]; q = -1; c = D.Cf[d, m]; st = stop_by(c, s, end, p[2], p[3]); lev = st; xs = 999
            for j in range(i + 1, T.ds[d + 1]):                              # during candle j: the swing points confirmed by the end of the candle before
                if j - 1 > i:
                    x = swp(S, j - 1, -s, 0)
                    if x >= 0 and x + k == j - 1: v = T.l[x] if s > 0 else T.h[x]; lev = v if s * (v - lev) > 0 else lev
                if lev == st: continue
                for y in range(T.t0[j], min(T.t0[j] + T.tf, 375)):
                    if (D.L[d, y] < lev) if s > 0 else (D.H[d, y] > lev): xs = y; break
                if xs < 999: break
            n = push(E, p, n, d, m, s, st, c + s * p[4] * abs(c - st) if p[4] > 0 else NAN, xs)
    return n


@njit(**J)
def s405(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 tolerance
    T = A; n = 0
    for d in range(d0, d1):
        f = T.ds[d]; s = -color(T, f)
        if T.t0[f] != 0 or not s: continue
        lev = T.h[f] if s > 0 else T.l[f]; tol = p[5] * lev; gone = False
        for i in range(f + 1, T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            good = s * (T.c[i] - lev) > 0 and color(T, i) == s; x = T.l[i] if s > 0 else T.h[i]
            if not gone: gone = good; continue
            if good and s * (T.c[i - 1] - lev) > 0 and s * (x - lev) <= tol: n = go(E, p, n, D, d, m, s, min(x, lev) if s > 0 else max(x, lev), 999)
    return n


@njit(**J)
def s406(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 scale of the twelve averages 6 RSI length 7 line 8 wait
    T = A; N = len(T.c); r = rsi(T.c, int(p[6])); a0, a1, b0, b1 = np.full(N, np.inf), np.full(N, -np.inf), np.full(N, np.inf), np.full(N, -np.inf); n = 0; f0 = 0
    for q in (3, 5, 8, 10, 12, 15, 30, 35, 40, 45, 50, 60):
        k = max(int(q * p[5] + .5), 2); y = ema(T.c, k); f0 = max(f0, k)
        if q < 20: a0 = np.minimum(a0, y); a1 = np.maximum(a1, y)
        else: b0 = np.minimum(b0, y); b1 = np.maximum(b1, y)
    for d in range(d0, d1):
        r1 = r2 = True
        for i in range(max(T.ds[d] - 60, f0 + 1), T.ds[d + 1]):
            if r[i] < 50: r1 = True
            if r[i] > 50: r2 = True
            s = 1 if a0[i] > b1[i] and r[i] > p[7] else -1 if a1[i] < b0[i] and r[i] < 100 - p[7] else 0
            if not s or not (r1 if s > 0 else r2): continue
            if s > 0: r1 = False
            else: r2 = False
            if i < T.ds[d]: continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, T.m[i], top, s, int(p[8]) * T.tf, end)
            if m >= 0: n = go(E, p, n, D, d, m, s, end, 999)
    return n


@njit(**J)
def s407(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 double average 6, 7 averages 8 swing
    T = A; e1 = ema(T.c, int(p[5])); dm = 2 * e1 - ema(e1, int(p[5])); a, b = ema(T.c, int(p[6])), ema(T.c, int(p[7])); S = swings(T, int(p[8])); n = 0; used = np.zeros(2, np.int64)
    for d in range(d0, d1):
        used[:] = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if T.c[i] > dm[i] and a[i] > b[i] else -1 if T.c[i] < dm[i] and a[i] < b[i] else 0
            if not s: continue
            q, w = swp(S, i, -s, 0), swp(S, i, -s, 1); z = 0 if s > 0 else 1
            if w < T.ds[d] or q == used[z]: continue
            new, old = (T.l[q], T.l[w]) if s > 0 else (T.h[q], T.h[w])
            if s * (new - old) <= 0: continue
            neck = ext(T, -s, w, q)
            if s * (T.c[i] - neck) <= 0: continue
            used[z] = q; ok = True
            for x in range(q + 1, i):
                if s * (T.c[x] - neck) > 0: ok = False; break
            if not ok: continue
            xs = 999
            for j in range(i + 1, T.ds[d + 1]):
                if s * (T.c[j] - a[j]) < 0 and s * (T.c[j] - b[j]) < 0: xs = T.m[j]; break
            n = two(E, n, go(E, p, n, D, d, m, s, new, xs), NAN)
    return n


@njit(**J)
def s408(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 tolerance 6 wait
    T, G = A, B; n = 0
    for d in range(d0, d1):
        tol = p[5] * D.dC[d - 1]; n0 = n
        for s in (1, -1):
            lev = D.dH[d - 1] if s > 0 else D.dL[d - 1]; g = -1
            for i in range(G.ds[d], G.ds[d + 1]):
                if G.m[i] > p[1]: break
                if s * (G.c[i] - lev) > 0: g = i; break
            if g < 0: continue
            free = -1
            for i in range(T.ds[d], T.ds[d + 1]):
                m = T.m[i]
                if m > p[1] - T.tf + 1: break
                if m <= G.m[g] or m <= free or not s * (T.c[i] - lev) > 0: continue
                e = engulf(T, i) == s
                if not (e or pin(T, i) == s): continue
                j = i - 1 if e and i - 1 >= T.ds[d] else i
                if s * (ext(T, s, j, i) - lev) > tol: continue
                top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); q = taken(D, d, m, top, s, min(T.tf * int(p[6]), int(p[1]) - m), end)
                if q >= 0: free = q; n = go(E, p, n, D, d, q, s, end, 999)
        order(E, n0, n)
    return n


@njit(**J)
def _add409(E, p, n, D, T, d, i, s, end):
    m = T.m[i]; ref = D.Cf[d, m]; lev = NAN; xs = 999
    for j in range(i + 1, T.ds[d + 1]):
        x = T.l[j - 1] if s > 0 else T.h[j - 1]
        if j - 1 > i and s * (x - ref) > 0 and not s * (x - lev) <= 0: lev = x
        if lev == lev:
            for q in range(T.t0[j], min(T.t0[j] + T.tf, 375)):
                if (D.L[d, q] < lev) if s > 0 else (D.H[d, q] > lev): xs = q; break
            if xs < 999: break
    return two(E, n, go(E, p, n, D, d, m, s, end, xs), NAN)


@njit(**J)
def s409(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 full 7 part 8 wait
    T = A; e = ema(T.c, int(p[5])); n = 0
    for d in range(d0, d1):
        q = -1; qs = 0; qe = 0.0
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if T.c[i] > e[i] else -1
            if s * (T.c[i - 1] - e[i - 1]) <= 0:
                q = -1; r = rng(T, i)
                if not r > 0: continue
                k = min((T.h[i] - e[i]) if s > 0 else (e[i] - T.l[i]), r) / r; end = T.l[i] if s > 0 else T.h[i]
                if k >= p[6]: n = _add409(E, p, n, D, T, d, i, s, end)
                elif k >= p[7]: q, qs, qe = i, s, end
            elif q >= 0 and qs == s and i - q <= p[8]:
                if s * (T.c[i] - (T.h[q] if s > 0 else T.l[q])) > 0: n = _add409(E, p, n, D, T, d, i, s, qe); q = -1
    return n


@njit(**J)
def s410(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6, 7 averages 8 flat 9 body 10 size
    T = A; a, b, c = ema(T.c, int(p[5])), ema(T.c, int(p[6])), sma(T.c, int(p[7])); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 > p[1] - T.tf: break
            s = strong(T, i, p[9], p[10])
            if not s or m0 < 3 or abs(c[i] - c[i - 5]) > p[8] * T.a14[i]: continue
            if not ((T.l[i] > max(a[i], b[i], c[i])) if s > 0 else (T.h[i] < min(a[i], b[i], c[i]))): continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, m0, top, s, T.tf, end)
            if m >= 0: n = go(E, p, n, D, d, m, s, end, 999)
    return n
