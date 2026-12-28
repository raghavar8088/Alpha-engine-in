"""The entry rules of the 60 scalps as compiled functions, part 2 (NSC-34 .. NSC-60, ports of s05-s07.py), and the coin toss used as a yardstick. See sig1.py."""
import math
import numpy as np
from numba import njit
from lib import (J, NAN, atm, bb, body, bos, box, color, cross, dmi, ema, ema_gap, engulf, ext, frange, line_break, nsw, opt_chart, order_blocks, pin, psar, quant, rng, rsi, sma, sr_levels, stop_by,
                 strong, supertrend, swings, swp, swv, taken, touch, vwap_bars, way_of)
from sig1 import EV, go, order, push, two, x_line


@njit(**J)
def pivots(D, d, kind, L):
    """yesterday's pivot lines into L: 0 Fibonacci (P, +-.382 .618 1), 1 classic (P, R1-3, S1-3), 2 Camarilla (P, H1-H3, L1-L3)"""
    h, l, c = D.dH[d - 1], D.dL[d - 1], D.dC[d - 1]; P = (h + l + c) / 3; r = h - l; L[0] = P
    if kind == 0:
        for q, f in enumerate((.382, .618, 1.0)): L[1 + q] = P + f * r; L[4 + q] = P - f * r
    elif kind == 1: L[1] = 2 * P - l; L[2] = P + r; L[3] = h + 2 * (P - l); L[4] = 2 * P - h; L[5] = P - r; L[6] = l - 2 * (h - P)
    else:
        for q, f in enumerate((12.0, 6.0, 4.0)): L[1 + q] = c + r * 1.1 / f; L[4 + q] = c - r * 1.1 / f


# ---------------------------------------------------------------------------------------------------------------- s05.py
@njit(**J)
def s501(p, D, A, B, C, P, E, d0, d1, nx):                                   # stop = p[2] points; 5 average 6 kind of pivots
    T = A; e = ema(T.c, int(p[5])); L = np.empty(7); n = 0
    for d in range(d0, d1):
        pivots(D, d, int(p[6]), L)
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            for s in (1, -1):
                if not s * (T.c[i] - e[i]) > 0: continue
                hit = False
                for x in L:
                    if s * (T.c[i] - x) > 0 and s * (T.c[i - 1] - x) <= 0: hit = True; break
                if hit: n = go(E, p, n, D, d, m, s, D.Cf[d, m], 999); break
    return n


@njit(**J)
def _reacted(G, S, i, w0, tol, ex, buf):
    """does ex lie in a zone where the slow chart turned at least twice"""
    n = 0
    for side in (1, -1):
        for c in range(nsw(S, i, side) - 1, -1, -1):
            q = S.hp[c] if side > 0 else S.lp[c]
            if q < w0: break
            if n < len(buf): buf[n] = G.h[q] if side > 0 else G.l[q]; n += 1
    if n < 2: return False
    x = np.sort(buf[:n]); a = 0
    for q in range(1, n + 1):
        if q == n or x[q] - x[a] > tol:
            if q - a > 1 and x[a] - tol / 2 <= ex <= x[q - 1] + tol / 2: return True
            a = q
    return False


@njit(**J)
def s502(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 tolerance 6 move 7 wait (minutes) 8 sessions 9 candles in a row
    T, G = A, B; S = swings(G, 1); buf = np.empty(600); n = 0; nr = int(p[9])
    for d in range(d0, d1):
        n0 = n; w0 = G.ds[max(d - int(p[8]), 0)] + 1
        for s in (1, -1):
            run = 0; line = xt = start = far = NAN
            for i in range(max(T.ds[d] - 30, 1), T.ds[d + 1]):
                low = T.l[i] if s > 0 else T.h[i]
                if color(T, i) == -s:
                    run += 1
                    if run == 1: start = T.c[i - 1]; far = low
                    far = min(far, low) if s > 0 else max(far, low)
                    if run >= nr: line = start; xt = far
                else: run = 0
                if line != line: continue
                xt = min(xt, low) if s > 0 else max(xt, low)
                if not s * (T.c[i] - line) > 0: continue
                lv, ex, line = line, xt, NAN; m = T.m[i]
                if i < T.ds[d] or abs(lv - ex) < p[6] * T.a14[i] or m > p[1] - 1: continue
                if not _reacted(G, S, G.at[d, m], w0, p[5] * T.c[i], ex, buf): continue
                q = touch(D, d, m, lv, s, int(p[7]), ex)
                if q >= 0: n = go(E, p, n, D, d, q, s, ex, 999)
        order(E, n0, n)
    return n


@njit(**J)
def s503(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 gap 8 wait 9 stop (option points), target p[4] x that
    X = np.empty((4, 750)); n = 0; marks = np.array([5, 45, 105, 165, 225, 285, 331])
    for d in range(d0, d1):
        k = d - d0; n0 = n
        for z in range(6):
            a, b = marks[z], marks[z + 1]; c0 = D.Cf[d, a - 1]
            if c0 != c0: break
            K = int(np.rint(c0 / 50)) * 50
            for cp in range(2):
                off, ok = opt_chart(P, k, cp, K, X)
                if not ok: continue
                N = off + 375; l, c = X[2, :N], X[3, :N]; x, y = ema_gap(c, int(p[5])), ema_gap(c, int(p[6])); up = -1
                for m in range(a, b):
                    i = off + m
                    if i < 1 or not np.isfinite(c[i]): continue
                    if cross(x, y, i) > 0: up = m; continue
                    if x[i] <= y[i] or m - up > p[8]: up = -1
                    if up >= 0 and l[i] <= x[i - 1] and x[i] - y[i] <= p[7]:
                        up = -1; a0 = n; n = push(E, p, n, d, m, 1 - 2 * cp, NAN, NAN, 999)
                        if n > a0: E.i[a0, 3] = K; E.f[a0, 7] = c[i]; E.f[a0, 8] = p[9]; E.f[a0, 9] = p[4] * p[9] if p[4] > 0 else NAN
        order(E, n0, n)
    return n


@njit(**J)
def s504(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 wide 6 wick 7 near 8 candles 9 least long wicks on each side
    T, G = A, B; S = swings(G, 2); nn = int(p[8]); n = 0
    for d in range(d0, d1):
        w0 = G.ds[max(d - 5, 0)] + 2
        for i in range(T.ds[d] + nn, T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            ok, hi, lo = box(T, i, nn, p[5])
            if not ok: continue
            s = 1 if T.c[i] > hi else -1 if T.c[i] < lo else 0
            if not s: continue
            nu = nd = 0; ju = jd = -1
            for r in range(i - nn, i):
                w = rng(T, r)
                if T.h[r] - max(T.o[r], T.c[r]) >= p[6] * w: nu += 1; ju = r
                if min(T.o[r], T.c[r]) - T.l[r] >= p[6] * w: nd += 1; jd = r
            if nu < p[9] or nd < p[9]: continue
            g = G.at[d, T.m[i - 1]]; tol = p[7] * T.c[i]; a, b = lo - tol, hi + tol; hit = a <= D.dH[d - 1] <= b or a <= D.dL[d - 1] <= b
            for side in (1, -1):
                if hit: break
                for c in range(nsw(S, g, side) - 1, -1, -1):
                    q = S.hp[c] if side > 0 else S.lp[c]
                    if q < w0: break
                    x = G.h[q] if side > 0 else G.l[q]
                    if a <= x <= b: hit = True; break
            if hit: n = go(E, p, n, D, d, m, s, T.l[jd] if s > 0 else T.h[ju], 999)
    return n


@njit(**J)
def s505(p, D, A, B, C, P, E, d0, d1, nx):                                   # target: p[4] 0 the next line, else x the risk; 5 wide (%) 6 candles for the pullback 7 pause at noon 8 kind of lines (1 classic, 2 Camarilla)
    T = A; L = np.empty(4); Z = np.empty(7); g0 = np.zeros(4, np.int64); gr = np.zeros(4, np.int64); n = 0
    for d in range(d0, d1):
        h, l, c0 = D.dH[d - 1], D.dL[d - 1], D.dC[d - 1]; pv = (h + l + c0) / 3; a = (h + l) / 2; b = 2 * pv - a; BC, TC = min(a, b), max(a, b); n0 = n
        if not TC - BC <= p[5] / 100 * c0: continue
        pivots(D, d, int(p[8]), Z)
        for s in (1, -1):
            L[0] = TC if s > 0 else BC
            for q in range(3): L[1 + q] = Z[1 + q] if s > 0 else Z[4 + q]
            g0[:] = -1
            for i in range(T.ds[d], T.ds[d + 1]):
                m = T.m[i]; c = T.c[i]; hit = False
                if m > p[1]: break
                for k in range(4):
                    x = L[k]
                    if s * (c - x) <= 0: g0[k] = -1; continue
                    if s * (T.c[i - 1] - x) <= 0 and color(T, i) == s:
                        if k == 0: hit = True
                        else: g0[k] = i; gr[k] = 0
                    elif g0[k] >= 0:
                        if i - g0[k] > p[6]: g0[k] = -1
                        elif color(T, i) == -s: gr[k] = 1
                        elif gr[k] and color(T, i) == s: hit = True; g0[k] = -1
                if not hit or m < p[0] or (p[7] > 0 and 105 < m < 194): continue
                cf = D.Cf[d, m]; st = stop_by(cf, s, T.l[i] if s > 0 else T.h[i], p[2], p[3]); r = abs(c - st); tg = NAN
                if p[4] > 0: tg = cf + s * p[4] * r
                else:
                    for k in range(4):
                        if s * (L[k] - c) >= r: tg = L[k]; break
                if tg == tg: n = push(E, p, n, d, m, s, st, tg, 999)
        order(E, n0, n)
    return n


@njit(**J)
def s508(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 minutes of the range 6 near 7 wait (minutes) 8 swing of the slow chart 9 sessions
    T, G = A, B; k0 = int(p[8]); S = swings(G, k0); R = int(p[5]); n = 0
    for d in range(d0, d1):
        hi, lo = frange(D, d, 0, R); n0 = n; w0 = G.ds[max(d - int(p[9]), 0)] + k0
        if hi != hi: continue
        for s in (-1, 1):                                                    # the direction of the trade, against the break
            edge = hi if s < 0 else lo; xt = NAN; last = -1; done = False
            for i in range(T.ds[d], T.ds[d + 1]):
                m = T.m[i]
                if m < R + 1: continue
                if m > p[1]: break
                far = T.h[i] if s < 0 else T.l[i]
                if xt != xt and -s * (far - edge) <= 0: continue
                if xt == xt and done and s * (T.c[i] - edge) > 0: xt = NAN; last = -1; done = False; continue
                if xt != xt or -s * (far - xt) > 0: xt = far; done = False
                if color(T, i) == -s: last = i
                if last < 0: last = i - 1
                if done or last == i: continue
                lev = T.l[last] if s < 0 else T.h[last]
                if not s * (T.c[i] - lev) > 0: continue
                g = G.at[d, m]; tol = p[6] * T.c[i]; hit = False
                for c in range(nsw(S, g, -s) - 1, -1, -1):
                    q = S.hp[c] if s < 0 else S.lp[c]
                    if q < w0: break
                    x = -s * (xt - (G.h[q] if s < 0 else G.l[q]))
                    if -tol <= x <= 2 * tol: hit = True; break
                if hit:
                    q = touch(D, d, m, lev, s, int(p[7]), xt)
                    if q >= 0: n = go(E, p, n, D, d, q, s, xt, 999)
                done = True
        order(E, n0, n)
    return n


@njit(**J)
def s509(p, D, A, B, C, P, E, d0, d1, nx):                                   # target 1 and 2 x p[4] x the risk; 5, 6 Supertrend 7 fractal 8 buffer 9 which fractal
    T = A; dr = supertrend(T.h, T.l, T.c, int(p[5]), p[6])[1]; k = int(p[7]); S = swings(T, k); n = 0
    for d in range(d0, d1):
        base = T.ds[d - 1]; t = -1; s = cnt = 0; lev = NAN; over = True
        for i in range(base + 1, T.ds[d + 1]):
            if dr[i] and dr[i - 1] and dr[i] != dr[i - 1]: t = i; s = int(dr[i]); cnt = 0; lev = NAN; over = False
            if t < 0 or over: continue
            if lev == lev and i >= T.ds[d] and s * ((T.h[i] if s > 0 else T.l[i]) - lev) > 0:
                over = True; m = T.m[i]; x = swv(T, S, i, -s, 0)
                if x != x: continue
                c = D.Cf[d, m]; st = stop_by(c, s, x * (1 - s * p[8]), p[2], p[3]); r = abs(c - st); f = p[4] if p[4] > 0 else 1.0
                n = two(E, n, push(E, p, n, d, m, s, st, c + s * f * r, 999), c + 2 * s * f * r); continue
            if i - k >= max(t, base + k) and cnt < p[9]:
                q = swp(S, i, s, 0)
                if q == i - k:
                    cnt += 1
                    if cnt == p[9]: lev = (T.h[q] if s > 0 else T.l[q]) * (1 + s * p[8])
    return n


# ---------------------------------------------------------------------------------------------------------------- s06.py
@njit(**J)
def s601(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 bands 7 look 8 swing of the line 9 slack of the level 10 trailed from this minute on; B: the chart of the levels
    T, G = A, B; lo, mid, hi = bb(T.c, int(p[5]), p[6]); S, S3 = swings(T, int(p[8])), swings(G, 3); lev = np.empty(500); n = 0
    for d in range(d0, d1):
        n0 = n
        for s in (1, -1):
            j = -1; far = NAN; nl = 0; jm = 0
            for i in range(T.ds[d], T.ds[d + 1]):
                m = T.m[i]
                if m > p[1]: break
                end = T.l[i] if s > 0 else T.h[i]
                if (T.l[i] <= lo[i]) if s > 0 else (T.h[i] >= hi[i]): far = end if j < 0 else min(far, end) if s > 0 else max(far, end); j = i; jm = m; nl = -1
                if j < 0: continue
                if i - j > p[7]: j = -1; continue
                far = min(far, end) if s > 0 else max(far, end)
                if m < p[0] or not (line_break(T, S, i, s) or line_break(T, S, i - 1, s)): continue
                if nl < 0: nl = sr_levels(D, G, S3, d, jm, lev)             # the levels as they stood when the band was touched
                hit = False
                for x in lev[:nl]:
                    if (far - p[9] <= x < T.c[i]) if s > 0 else (T.c[i] < x <= far + p[9]): hit = True; break
                if not hit: continue
                xs = 999
                for g in range(i + 1, T.ds[d + 1]):                          # from p[10] minutes on: the end of the candle before the running one
                    for q in range(max(T.t0[g], m + int(p[10])), min(T.t0[g] + T.tf, 375)):
                        if (D.L[d, q] < T.l[g - 1]) if s > 0 else (D.H[d, q] > T.h[g - 1]): xs = q; break
                    if xs < 999: break
                n = go(E, p, n, D, d, m, s, ext(T, s, i - 1, i), xs); j = -1
        order(E, n0, n)
    return n


@njit(**J)
def s602(p, D, A, B, C, P, E, d0, d1, nx):                                   # A: the slow chart; 5 wait (minutes) 6 swing; p[4] 0: to the next level, else x the risk
    G = A; k = int(p[6]); S = swings(G, k); S3 = swings(G, 3); w = way_of(G, S); lev = np.empty(500); n = 0
    for d in range(d0, d1):
        n0 = n; w0 = G.ds[max(d - 5, 0)] + k
        for i in range(G.ds[d], G.ds[d + 1]):
            m0 = G.m[i]
            if m0 < p[0] - 1: continue
            if m0 > p[1] - 1: break
            s = w[i]
            if not s: continue
            xt = G.l[i] if s > 0 else G.h[i]; c = G.c[i]; hit = False
            for y in range(nsw(S, i - 1, -s)):                               # swing points known before this candle, then yesterday's end
                a = S.lp[y] if s > 0 else S.hp[y]
                if a < w0: continue
                x = G.l[a] if s > 0 else G.h[a]
                if not ((xt <= x < c) if s > 0 else (c < x <= xt)): continue
                if i - a > 1 and s * (ext(G, s, a + 1, i - 1) - x) <= 0: continue
                hit = True; break
            if not hit:
                x = D.dL[d - 1] if s > 0 else D.dH[d - 1]
                if ((xt <= x < c) if s > 0 else (c < x <= xt)) and (i == G.ds[d] or s * (ext(G, s, G.ds[d], i - 1) - x) > 0): hit = True
            if not hit: continue
            for m in range(m0 + 1, int(min(m0 + p[5], p[1], 374)) + 1):
                x = D.C[d, m]
                if x != x: continue
                if s * (x - xt) < 0: break
                if s * (x - c) > 0:
                    st = stop_by(x, s, xt, p[2], p[3]); r = abs(x - st); t = NAN
                    if p[4] > 0: t = x + s * p[4] * r
                    else:
                        for q in range(sr_levels(D, G, S3, d, m, lev)):
                            if s * (lev[q] - x) > r and (t != t or s * (t - lev[q]) > 0): t = lev[q]
                        if t != t: t = x + s * r
                    y = D.O[d, 0]; z = y
                    for q in range(0, m + 1):
                        v = D.H[d, q] if s > 0 else D.L[d, q]
                        if v == v and not s * (v - z) <= 0: z = v
                    t2 = NAN
                    for v in (z, D.dH[d - 1] if s > 0 else D.dL[d - 1]):
                        if s * (v - t) > 0 and (t2 != t2 or s * (t2 - v) > 0): t2 = v
                    a0 = n; n = two(E, n, push(E, p, n, d, m, s, st, t, 999), t2)
                    if n > a0: E.f[a0, 5] = abs(t - x) / r
                    break
        order(E, n0, n)
    return n


@njit(**J)
def s603(p, D, A, B, C, P, E, d0, d1, nx):                                   # targets 1 and 2 x p[4] x the risk; 5 RSI length 6 smoothing 7 zone 8 swing of the fine chart
    T, F = A, B; rc, rh, rl = rsi(T.c, int(p[5])) - 50, rsi(T.h, int(p[5])) - 50, rsi(T.l, int(p[5])) - 50; N = len(rc); op, hh, ll, cl = np.full(N, NAN), np.full(N, NAN), np.full(N, NAN), np.full(N, NAN)
    col = np.zeros(N, np.int64); S = swings(F, int(p[8])); n = 0; sm = p[6]
    for i in range(1, N):
        a, b = max(rh[i], rl[i]), min(rh[i], rl[i]); cl[i] = (rc[i - 1] + a + b + rc[i]) / 4
        if cl[i] != cl[i]: continue
        op[i] = (op[i - 1] * sm + cl[i - 1]) / (sm + 1) if op[i - 1] == op[i - 1] else (rc[i - 1] + rc[i]) / 2
        hh[i] = max(a, op[i], cl[i]); ll[i] = min(b, op[i], cl[i]); col[i] = 1 if cl[i] > op[i] else -1 if cl[i] < op[i] else 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = col[i]; j = i - 1
            if not s or col[j] != -s: continue
            hit = False
            while j > 0 and col[j] == -s:
                if (ll[j] <= -p[7]) if s > 0 else (hh[j] >= p[7]): hit = True; break
                j -= 1
            if not hit: continue
            q = F.at[d, m]; a = swp(S, q, -s, 0)
            if a < 0: continue
            c = D.Cf[d, m]; st = stop_by(c, s, ext(F, s, a, q), p[2], p[3]); r = p[4] * abs(c - st); n = two(E, n, push(E, p, n, d, m, s, st, c + s * r, 999), c + 2 * s * r)
    return n


@njit(**J)
def s604(p, D, A, B, C, P, E, d0, d1, nx):                                   # target: p[4] 0 the swing's end, else x the risk; 5 swing 6 tolerance 7 depth 8 least room
    T = A; S = swings(T, int(p[5])); n = 0
    for d in range(d0, d1):
        n0 = n
        for s in (1, -1):
            low = top = NAN; tch = False
            for i in range(max(T.ds[d] - 40, 5), T.ds[d + 1]):
                near, far = (T.l[i], T.h[i]) if s > 0 else (T.h[i], T.l[i])
                if low == low and s * (T.c[i] - low) < 0: low = NAN
                if not tch:
                    b = bos(T, S, i, s)
                    if b == b: low = ext(T, s, swp(S, i - 1, s, 0), i); top = far; continue
                if low != low: tch = False; continue
                if not tch and s * (far - top) > 0: top = far
                lev = top - p[7] * (top - low)
                if s * (near - lev) <= p[6] * abs(top - low): tch = True
                if tch and color(T, i) == s and s * (T.c[i] - lev) > 0:
                    m = T.m[i]
                    if i >= T.ds[d] and s * (top - T.c[i]) >= p[8]:
                        c = D.Cf[d, m]; st = stop_by(c, s, low, p[2], p[3]); n = push(E, p, n, d, m, s, st, top if p[4] == 0 else c + s * p[4] * abs(c - st), 999)
                    low = NAN; tch = False
        order(E, n0, n)
    return n


@njit(**J)
def s605(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 bands 7 tight 8 volume 9 wait 10 candles looked back on
    T = A; lo, mid, hi = bb(T.c, int(p[5]), p[6]); w = (hi - lo) / mid; look = int(p[10]); wt = int(p[9]); v = np.zeros(375 // T.tf + 1); n = 0
    for d in range(d0, d1):
        k = d - d0; free = -1; v[:] = 0
        for m in range(375): v[m // T.tf] += P.volp[k, m]
        for i in range(T.ds[d], T.ds[d + 1]):
            if T.m[i] < p[0] or i <= free: continue
            if T.m[i] > p[1]: break
            s = 1 if T.c[i] > hi[i] and T.c[i - 1] <= hi[i - 1] else -1 if T.c[i] < lo[i] and T.c[i - 1] >= lo[i - 1] else 0
            if not s: continue
            j = T.t0[i] // T.tf
            if j < 3: continue
            a = v[max(j - 10, 0):j].mean()
            if not a > 0 or v[j] < p[8] * a: continue
            ref = quant(w[max(i - look, 0):i], p[7]); ok = False
            for x in range(i - 5, i):
                if w[x] <= ref: ok = True
            if not ok: continue
            for q in range(i + 1, min(i + wt, T.ds[d + 1] - 1) + 1):
                if s * (T.c[q] - mid[q]) < 0: break
                band = hi[q] if s > 0 else lo[q]; back = ((T.l[q] <= band) if s > 0 else (T.h[q] >= band)) and color(T, q) == s and s * (T.c[q] - band) > 0
                if back or (q == i + wt and s * (T.c[q] - (T.h[i] if s > 0 else T.l[i])) > 0):
                    free = q; m = T.m[q]; n = go(E, p, n, D, d, m, s, mid[q], x_line(T, mid, d, m, s)); break
    return n


@njit(**J)
def s606(p, D, A, B, C, P, E, d0, d1, nx):                                   # A fine, B middle, C slow chart; targets 1 and 2 x p[4] x the risk; 5 swing of the middle 6 of the fine 7 wait (minutes) 8 swing of the slow chart
    H, F, G = A, B, C; w = way_of(G, swings(G, int(p[8]))); S = swings(H, int(p[6])); SF = swings(F, int(p[5])); OB = (order_blocks(F, SF, 1, 40), order_blocks(F, SF, -1, 40)); used = np.empty(64, np.int64); n = 0
    for d in range(d0, d1):
        t = -99; zq = -1; zs = 0; far = NAN; nu = 0
        for i in range(H.ds[d], H.ds[d + 1]):
            m = H.m[i]
            if m > p[1]: break
            s = w[G.at[d, m]]; f = F.at[d, m]
            if not s: continue
            end = H.l[i] if s > 0 else H.h[i]; lo, hi, q0, dead, cnt = OB[0 if s > 0 else 1]; seen = 0
            for y in range(cnt[f] - 1, -1, -1):
                if q0[y] < f - 40 or seen == 3: break
                if dead[y] <= f: continue
                seen += 1; bad = False
                for x in used[:nu]:
                    if x == q0[y] * s: bad = True
                if bad or not ((end <= hi[y]) if s > 0 else (end >= lo[y])) or not (H.h[i] >= lo[y] and H.l[i] <= hi[y]): continue
                if zq != q0[y] or zs != s: zq, zs, far = q0[y], s, end
                t = m; break
            if zq < 0 or zs != s or m - t > p[7]: zq = -1; continue
            far = min(far, end) if s > 0 else max(far, end)
            if m >= p[0]:
                b = bos(H, S, i, s)
                if b == b:
                    c = D.Cf[d, m]; st = stop_by(c, s, far, p[2], p[3]); r = p[4] * abs(c - st)
                    if nu < 64: used[nu] = zq * s; nu += 1
                    zq = -1; n = two(E, n, push(E, p, n, d, m, s, st, c + s * r, 999), c + 2 * s * r)
    return n


@njit(**J)
def s607(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 swing of the fine 6 of the slow chart 7 wait 8 far 9 wick
    T, G = A, B; k5, k2 = int(p[5]), int(p[6]); S, SG = swings(T, k5), swings(G, k2); w = int(p[7]); n = 0
    for d in range(d0, d1):
        w0 = G.ds[max(d - 5, 0)] + k2
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0] - T.tf: continue
            if m0 > p[1] - w * T.tf: break
            s = pin(T, i, p[9])
            if not s or rng(T, i) < T.a14[i - 1]: continue
            a, b = (T.l[i] - 1, min(T.o[i], T.c[i]) + 1) if s > 0 else (max(T.o[i], T.c[i]) - 1, T.h[i] + 1); lev = NAN; g = G.at[d, m0]
            for x in (D.dH[d - 1], D.dL[d - 1]):
                if a <= x <= b and not s * (x - lev) >= 0: lev = x
            for side in (1, -1):
                for c in range(nsw(S, i, side) - 1, -1, -1):
                    q = S.hp[c] if side > 0 else S.lp[c]
                    if q < T.ds[d]: break
                    x = T.h[q] if side > 0 else T.l[q]
                    if a <= x <= b and not s * (x - lev) >= 0: lev = x
                for c in range(nsw(SG, g, side) - 1, -1, -1):
                    q = SG.hp[c] if side > 0 else SG.lp[c]
                    if q < w0: break
                    x = G.h[q] if side > 0 else G.l[q]
                    if a <= x <= b and not s * (x - lev) >= 0: lev = x
            if lev != lev: continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, m0, top, s, w * T.tf, end)
            if m < 0 or s * (D.Cf[d, m] - lev) > p[8]: continue
            n = go(E, p, n, D, d, m, s, min(lev, end) if s > 0 else max(lev, end), 999)
    return n


@njit(**J)
def s608(p, D, A, B, C, P, E, d0, d1, nx):                                   # B the slow chart, C the chart of the levels; 5, 6, 7 averages 8 body 9 the next level counts as the target
    T, G = A, B; S3 = swings(C, 3); a, b, l = ema(T.c, int(p[5])), ema(T.c, int(p[6])), ema(T.c, int(p[7])); ga, gb, gl = ema(G.c, int(p[5])), ema(G.c, int(p[6])), ema(G.c, int(p[7])); lev = np.empty(500); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            g = G.at[d, m]; s = 1 if ga[g] > gb[g] else -1
            if not (s * (ga[g] - gb[g]) > 0 and s * (G.c[g] - gl[g]) > 0 and s * (a[i] - b[i]) > 0 and s * (T.c[i] - l[i]) > 0 and s * (T.c[i] - a[i]) > 0): continue
            if not ((T.l[i] <= a[i] or T.l[i - 1] <= a[i - 1]) if s > 0 else (T.h[i] >= a[i] or T.h[i - 1] >= a[i - 1])): continue
            if not (pin(T, i) == s or engulf(T, i) == s or strong(T, i, p[8], 1.0) == s): continue
            c = T.c[i]; st = stop_by(D.Cf[d, m], s, T.l[i] if s > 0 else T.h[i], p[2], p[3]); r = abs(c - st); t = c + s * p[4] * r if p[4] > 0 else NAN
            if p[9] > 0:
                for q in range(sr_levels(D, C, S3, d, m, lev)):
                    if s * (lev[q] - c) > r and not s * (lev[q] - t) >= 0: t = lev[q]
            n = push(E, p, n, d, m, s, st, t, 999)
    return n


@njit(**J)
def s609(p, D, A, B, C, P, E, d0, d1, nx):                                   # targets 1 and 2 x p[4] x the risk; 5, 6 bands 7 tight 8 out 9 wait 10 candles looked back on
    T = A; lo, mid, hi = bb(T.c, int(p[5]), p[6]); v = vwap_bars(D, T); w = hi - lo; look = int(p[10]); wt = int(p[9]); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - wt * T.tf: break
            s = 1 if hi[i] < v[i] else -1 if lo[i] > v[i] else 0
            if not s or not s * (v[i] - T.c[i]) > 0: continue
            b, b0 = (lo[i], lo[i - 1]) if s > 0 else (hi[i], hi[i - 1])
            if s * (T.c[i] - b) <= 0: continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i])
            turn = s * (T.c[i - 1] - b0) < 0 and color(T, i - 1) == -s and color(T, i) == s and s * (T.c[i] - (T.h[i - 1] if s > 0 else T.l[i - 1])) > 0
            if not (turn or (pin(T, i) == s and s * (b - end) >= p[8] * rng(T, i))) or w[i] <= quant(w[max(i - look, 0):i], p[7]): continue
            m = taken(D, d, m0, top, s, wt * T.tf, end)
            if m < 0: continue
            c = D.Cf[d, m]; st = stop_by(c, s, end, p[2], p[3]); r = abs(c - st)
            if s * ((hi[i] if s > 0 else lo[i]) - c) < r: continue
            r *= p[4]; n = two(E, n, push(E, p, n, d, m, s, st, c + s * r, 999), c + 2 * s * r)
    return n


@njit(**J)
def s610(p, D, A, B, C, P, E, d0, d1, nx):                                   # B the chart of the break; targets 1 and 2 x p[4] x the risk; 5 average 6, 7 Supertrend 8 gap 9 minutes of the range 10 only trending days
    T, F = A, B; e = ema(T.c, int(p[5])); dr = supertrend(T.h, T.l, T.c, int(p[6]), p[7])[1]; R = int(p[9]); n = 0
    for d in range(d0, d1):
        hi, lo = frange(D, d, 0, R); a1 = a2 = 999
        for i in range(F.ds[d], F.ds[d + 1]):
            if F.m[i] < R + F.tf - 1: continue
            if a1 == 999 and F.c[i] > hi: a1 = F.m[i]
            if a2 == 999 and F.c[i] < lo: a2 = F.m[i]
        for i in range(T.ds[d], T.ds[d + 1]):
            m, c = T.m[i], T.c[i]
            if m < p[0]: continue
            if m > p[1]: break
            s = 1 if c > D.dC[d - 1] else -1
            if (a1 if s > 0 else a2) >= m or dr[i] * s <= 0: continue
            if p[10] > 0 and not (s * D.gap[d] >= p[8] or s * (c - (D.dH[d - 1] if s > 0 else D.dL[d - 1])) > 0): continue
            near = T.l[i] if s > 0 else T.h[i]
            if s * (near - e[i]) > 0 or s * (c - e[i]) <= 0 or color(T, i) != s: continue
            cf = D.Cf[d, m]; st = stop_by(cf, s, near, p[2], p[3]); r = p[4] * abs(cf - st); n = two(E, n, push(E, p, n, d, m, s, st, cf + s * r, 999), cf + 2 * s * r)
    return n


# ---------------------------------------------------------------------------------------------------------------- s07.py
@njit(**J)
def s701(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 low 6 high 7 most 8 stop 9 target 10 added after a loss (x the stop) 11 most losses
    mk = 2 * P.nK.max(); last, prev = np.empty(mk), np.empty(mk); armed = np.zeros(mk, np.uint8); n = 0
    for d in range(d0, d1):
        k = d - d0; nK = P.nK[k]; r0 = P.row[k]; last[:] = NAN; prev[:] = NAN; armed[:] = 0; pos = -1; p0 = goal = 0.0; lost = 0; end = False
        for m in range(0, int(min(p[1], 374)) + 1):
            c0 = D.Cf[d, m]; best = -1; bp = 0.0; K0 = atm(c0) if c0 == c0 else 0
            for c in range(2 * nK):                                          # puts and calls of the strikes within 10 of the money
                prev[c] = last[c]
                if not P.real[r0 + c, m]: continue
                x = P.px[r0 + c, m, 3] * .05; last[c] = x
                if abs(P.k0[k] + 50 * (c % nK) - K0) > 500: continue
                if x <= p[5]: armed[c] = 1
                elif armed[c] and x >= p[6]:
                    armed[c] = 0
                    if x > p[7]: continue
                    if best >= 0:
                        if x > bp: continue
                        if x == bp and (c < nK or best >= nK): continue       # a tie: the put, then the lower strike
                    best = c; bp = x
            if pos >= 0:
                a, b = prev[pos], last[pos]; o, h, l, z = D.O[d, m], D.H[d, m], D.L[d, m], D.C[d, m]; up, dn = h - max(o, z), min(o, z) - l
                if pos >= nK: up, dn = dn, up
                if not up == up: up = dn = 0.0
                if min(a, b) - .5 * dn <= p0 - p[8]: lost += 1; pos = -1
                elif max(a, b) + .5 * up >= goal: break
            if best < 0 or pos >= 0 or m < p[0] or lost >= p[11]: continue
            t = p[9] + p[8] * p[10] * lost; pos = best; p0 = bp; goal = bp + t; a0 = n; n = push(E, p, n, d, m, 1 if best < nK else -1, NAN, NAN, 999)
            if n > a0: E.i[a0, 3] = P.k0[k] + 50 * (best % nK); E.f[a0, 7] = bp; E.f[a0, 8] = p[8]; E.f[a0, 9] = t
    return n


@njit(**J)
def s702(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages; nx[0 call / 1 put, day, minute]: a candle closed beyond the fast average, for the second lot
    T = A; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); n = 0; nx[:] = 0
    for d in range(d0, d1):
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if T.c[i] < a[i]: nx[0, d - d0, m] = 1
            elif T.c[i] > a[i]: nx[1, d - d0, m] = 1
            if m < p[0] or m > p[1]: continue
            s = 1 if a[i] > b[i] else -1
            if not (s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 1]) > 0) or color(T, i) != -s: continue
            far = T.l[i] if s > 0 else T.h[i]
            if s * (far - a[i]) <= 0 and s * (T.c[i] - a[i]) > 0 and s * (far - b[i]) > 0: n = two(E, n, go(E, p, n, D, d, m, s, b[i], 999), NAN)
    return n


@njit(**J)
def s703(p, D, A, B, C, P, E, d0, d1, nx):                                   # target: p[4] 0 the opposite band, else x the risk; 5, 6 bands 7 RSI length 8 look 9 least reward 10 wait
    T = A; lo, mid, hi = bb(T.c, int(p[5]), p[6]); r = rsi(T.c, int(p[7])); look, wt = int(p[8]), int(p[10]); used = np.zeros(2, np.int64); n = 0
    for d in range(d0, d1):
        n0 = n; used[:] = -1
        for i in range(T.ds[d] + 2, T.ds[d + 1]):
            m0 = T.m[i]
            if m0 > p[1] - wt * T.tf: break
            s = color(T, i)
            if not s: continue
            X, bd = (T.l, lo) if s > 0 else (T.h, hi); z = 0 if s > 0 else 1; j = i - 3
            for x in range(i - 2, i + 1):
                if s * (X[x] - X[j]) < 0: j = x
            if j < T.ds[d] or used[z] == j or not s * (X[j] - bd[j]) <= 0: continue
            q = -1
            for x in range(j - 3, max(j - look, 2) - 1, -1):
                if s * (X[x] - bd[x]) <= 0 and s * (X[x] - X[x - 2]) <= 0 and s * (X[x] - X[x - 1]) <= 0 and s * (X[x] - X[x + 1]) <= 0 and s * (X[x] - X[x + 2]) <= 0: q = x; break
            if q < 0 or s * (X[j] - X[q]) > 0 or not s * (r[j] - r[q]) > 0: continue
            ok = True
            for x in range(q, j):
                if s * (X[x] - X[j]) < 0: ok = False; break
            if not ok: continue
            used[z] = j; end = X[j]; m = taken(D, d, m0, T.h[i] if s > 0 else T.l[i], s, wt * T.tf, end)
            if m < 0: continue
            k = T.at[d, m]; tg = hi[k] if s > 0 else lo[k]; c = D.Cf[d, m]; st = stop_by(c, s, end, p[2], p[3]); rk = abs(c - st)
            if s * (tg - c) >= p[9] * rk: n = push(E, p, n, d, m, s, st, tg if p[4] == 0 else c + s * p[4] * rk, 999)
        order(E, n0, n)
    return n


@njit(**J)
def s704(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 slope 7 wait 8 over how many candles
    T = A; e = ema(T.c, int(p[5])); k = int(p[8]); n = 0
    for d in range(d0, d1):
        n0 = n
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0] - 1: continue
            if m0 > p[1] - T.tf: break
            s = 1 if e[i] > e[i - k] else -1
            if abs(e[i] - e[i - k]) < p[6] * T.a14[i] or s * (e[i] - e[i - 1]) <= 0 or not s * (T.c[i] - e[i]) > 0: continue
            top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i])
            if s * (end - e[i]) > 0 or not (color(T, i) == s or pin(T, i) == s): continue
            m = taken(D, d, m0, top, s, int(p[7]) * T.tf, end)
            if m >= 0: n = go(E, p, n, D, d, m, s, end, 999)
        order(E, n0, n)
    return n


@njit(**J)
def s705(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5, 6 averages 7 scale of the zone's height 8 wait 9 calls at once too
    T = A; a, b = ema(T.c, int(p[5])), ema(T.c, int(p[6])); n = 0
    for d in range(d0, d1):
        lev = NAN; q = -1
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            lo2, hi2 = min(a[i], b[i]), max(a[i], b[i])
            if q >= 0:
                if i - q > p[8] or T.c[i] < b[i]: q = -1
                elif T.l[i] <= max(lev, a[i]) and color(T, i) > 0 and T.c[i] > hi2: n = go(E, p, n, D, d, m, 1, b[i], 999); q = -1; continue
            for z in range(4):
                nn, k = (6, 2.4) if z == 0 else (5, 2.1) if z == 1 else (4, 1.9) if z == 2 else (3, 1.6)
                if i - nn < T.ds[d]: continue
                ok, hi, lo = box(T, i, nn, k * p[7])
                if not ok: continue
                if T.c[i] < lo and T.c[i] < lo2: n = go(E, p, n, D, d, m, -1, T.h[i], 999); q = -1; break
                if T.c[i] > hi and T.c[i] > hi2:
                    if p[9] > 0: n = go(E, p, n, D, d, m, 1, T.l[i], 999); q = -1
                    else: q = i; lev = hi
                    break
    return n


@njit(**J)
def s706(p, D, A, B, C, P, E, d0, d1, nx):                                   # A the slow, B the 1-minute chart; 5 middle line 6 wait (minutes) 7 scale of the range's height 8 average of the trend
    G, H = A, B; mid = sma(H.c, int(p[5])); e = ema(G.c, int(p[8])); n = 0
    for d in range(d0, d1):
        n0 = n
        for i in range(G.ds[d], G.ds[d + 1]):
            m0 = G.m[i]
            if m0 < p[0] - 1: continue
            if m0 > p[1] - 30: break
            s = color(G, i)
            if not s or not (s * (G.c[i] - e[i]) > 0 and s * (e[i] - e[i - 1]) > 0): continue
            for z in range(4):
                nn, k = (8, 3.0) if z == 0 else (6, 2.5) if z == 1 else (5, 2.2) if z == 2 else (4, 2.0)
                ok, hi, lo = box(G, i, nn, k * p[7])
                if not ok: continue
                edge = hi if s > 0 else lo
                if not s * (G.c[i] - edge) > 0 or not lo <= G.o[i] <= hi: continue
                top = G.h[i] if s > 0 else G.l[i]; low = NAN; dip = False
                for m in range(m0 + 1, int(min(m0 + p[6], p[1], 374)) + 1):
                    if not np.isfinite(D.C[d, m]): continue
                    h, l = (D.H[d, m], D.L[d, m]) if s > 0 else (D.L[d, m], D.H[d, m])
                    if s * (h - top) > 0:
                        if dip: n = go(E, p, n, D, d, m, s, min(low, l) if s > 0 else max(low, l), 999); break
                        top = h; low = NAN; continue
                    low = l if low != low else min(low, l) if s > 0 else max(low, l)
                    if s * (D.C[d, m] - edge) < 0: break
                    if s * (l - mid[H.at[d, m]]) <= 0: dip = True
                break
        order(E, n0, n)
    return n


@njit(**J)
def _x707(x, y, i, s, k):
    if not s * (x[i] - y[i]) > 0: return False
    for q in range(i - k, i):
        if s * (x[q] - y[q]) <= 0: return True
    return False


@njit(**J)
def s707(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 RSI length 7 its average 8 near 9 wait
    T = A; e, r = ema(T.c, int(p[5])), rsi(T.c, int(p[6])); a = sma(r, int(p[7])); half = np.full(len(r), 50.0); k = int(p[8]); n = 0
    for d in range(d0, d1):
        n0 = n
        for i in range(T.ds[d], T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0] - 1: continue
            if m0 > p[1] - T.tf: break
            for s in (1, -1):
                if not (_x707(T.c, e, i, s, k) and _x707(r, half, i, s, k) and _x707(r, a, i, s, k)): continue
                if _x707(T.c, e, i - 1, s, k) and _x707(r, half, i - 1, s, k) and _x707(r, a, i - 1, s, k): continue
                top, end = (T.h[i], T.l[i]) if s > 0 else (T.l[i], T.h[i]); m = taken(D, d, m0, top, s, int(p[9]) * T.tf, end)
                if m >= 0: n = go(E, p, n, D, d, m, s, end, 999)
        order(E, n0, n)
    return n


@njit(**J)
def s708(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 body share 7 the trail starts at this many R; both sides (as taught: puts only, a setting of the trade)
    T = A; e = ema(T.c, int(p[5])); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            j = i - 1; s = -1 if T.l[j] > e[j] and T.c[i] < T.l[j] else 1 if T.h[j] < e[j] and T.c[i] > T.h[j] else 0
            if not s or body(T, i) < p[6] * body(T, j): continue
            c = D.Cf[d, m]; st = stop_by(c, s, T.h[j] if s < 0 else T.l[j], p[2], p[3]); goal = c + s * p[7] * abs(st - c); lev = NAN; on = False; xs = 999
            for g in range(i + 1, T.ds[d + 1]):
                for q in range(T.t0[g], min(T.t0[g] + T.tf, 375)):
                    if on and s * ((D.H[d, q] if s < 0 else D.L[d, q]) - lev) < 0: xs = q; break
                    if s * ((D.L[d, q] if s < 0 else D.H[d, q]) - goal) >= 0: on = True
                if xs < 999: break
                if (T.h[g] < e[g]) if s < 0 else (T.l[g] > e[g]): lev = T.h[g] if s < 0 else T.l[g]
            n = push(E, p, n, d, m, s, st, c + s * p[4] * abs(st - c) if p[4] > 0 else NAN, xs)
    return n


@njit(**J)
def s709(p, D, A, B, C, P, E, d0, d1, nx):                                   # stop = p[2] points, target p[4] x that; 5 DMI length 6 swing
    T = A; up, dn = dmi(T.h, T.l, T.c, int(p[5])); v = vwap_bars(D, T); S = swings(T, int(p[6])); n = 0
    for d in range(d0, d1):
        way = 0; over = False
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m > p[1]: break
            w = 1 if up[i] > dn[i] else -1 if up[i] < dn[i] else 0
            if w != way: way = w; over = False
            if not w: continue
            a, b = swv(T, S, i - 1, -w, 0), swv(T, S, i - 1, -w, 1)
            if w * (T.c[i] - a) < 0: over = True
            if over or not w * (a - b) > 0 or not w * (T.c[i] - v[i]) > 0: continue
            x = bos(T, S, i, w)
            if x == x: n = go(E, p, n, D, d, m, w, D.Cf[d, m], 999)
    return n


@njit(**J)
def s710(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 average 6 clean 7 big 8 wait 9 slope over how many candles
    T = A; a = sma(T.c, int(p[5])); k = int(p[6]); wt = int(p[8]); n = 0
    for d in range(d0, d1):
        for i in range(T.ds[d] + 1, T.ds[d + 1]):
            m0 = T.m[i]
            if m0 < p[0]: continue
            if m0 > p[1] - wt * T.tf: break
            s = color(T, i); j = i - 1
            if not s or color(T, j) != -s or not s * (T.c[i] - a[i]) > 0 or not s * (a[i] - a[i - int(p[9])]) > 0 or not s * ((T.l[j] if s > 0 else T.h[j]) - a[j]) <= 0: continue
            ok = True
            for x in range(j - k, j):
                if not s * (T.c[x] - a[x]) > 0: ok = False; break
            if not ok: continue
            top, end = (T.h[i], min(T.l[i], T.l[j])) if s > 0 else (T.l[i], max(T.h[i], T.h[j]))
            if abs(top - end) > p[7]: continue
            m = taken(D, d, m0, top, s, wt * T.tf, end)
            if m >= 0: n = go(E, p, n, D, d, m, s, end, 999)
    return n


# ---------------------------------------------------------------------------------------------------------------- the yardstick
@njit(**J)
def mix(a, b, c):
    """a random number 0 .. 1 from three whole numbers (the same one every time)"""
    x = np.uint64(a) * np.uint64(0x9E3779B97F4A7C15) + np.uint64(b) * np.uint64(0xC2B2AE3D27D4EB4F) + np.uint64(c) * np.uint64(0x165667B19E3779F9)
    x ^= x >> np.uint64(30); x *= np.uint64(0xBF58476D1CE4E5B9); x ^= x >> np.uint64(27); x *= np.uint64(0x94D049BB133111EB); x ^= x >> np.uint64(31)
    return float(x >> np.uint64(11)) / 9007199254740992.0


@njit(**J)
def coin(p, D, A, B, C, P, E, d0, d1, nx):                                   # 5 seed 6 one signal every so many candles on average; stop beyond the candle, target p[4] x the risk
    T = A; n = 0
    for d in range(d0, d1):
        z = P.ix[d - d0]
        for i in range(T.ds[d], T.ds[d + 1]):
            m = T.m[i]
            if m < p[0]: continue
            if m > p[1]: break
            u = mix(p[5], z, m)
            if u * p[6] >= 1: continue
            s = 1 if mix(p[5] + 7919, z, m) < .5 else -1; n = go(E, p, n, D, d, m, s, T.l[i] if s > 0 else T.h[i], 999)
    return n
