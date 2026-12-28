"""Fast building blocks: candles of any timeframe, indicators, chart patterns. The same arithmetic as the live package nscalp (eng.py, pats.py),
on one flat row of candles over all days. Everything is causal: position i uses nothing after i."""
import math
from collections import namedtuple
import numpy as np
from numba import njit

NAN = np.nan
J = dict(cache=True, nogil=True, error_model="numpy")
# o h l c of every finished candle; m / t0 last and first minute of the day; ds[d] first candle of day d; a14 average true range of 14; at[d, m] the last candle finished at minute m
TF = namedtuple("TF", "o h l c m t0 ds a14 at tf")
# one row a day: 1-minute O H L C, Cf carried forward, vw average price so far; dO dH dL dC the whole day (never used for its own signals); open, gap (%)
D1 = namedtuple("D1", "O H L C Cf vw dO dH dL dC open gap")
# the options of the days that are tested (index k): see build.py
OP = namedtuple("OP", "px real row rown k0 nK prow pk0 pnK vix volp exp dte wd ix")
SW = namedtuple("SW", "hp hc lp lc")                     # swing points: hp positions of the highs, hc[i] how many are known at candle i; lp, lc the lows


@njit(**J)
def day_arrays(X):
    N = X.shape[0]; O, H, L, C = X[:, :, 0].copy(), X[:, :, 1].copy(), X[:, :, 2].copy(), X[:, :, 3].copy(); Cf = np.full((N, 375), NAN); vw = np.full((N, 375), NAN); g = np.full((6, N), NAN)
    for d in range(N):
        last = NAN; s = 0.0; n = 0; first = True
        for m in range(375):
            if np.isfinite(C[d, m]):
                if first: g[0, d] = O[d, m]; g[1, d] = H[d, m]; g[2, d] = L[d, m]; first = False
                last = C[d, m]; g[1, d] = max(g[1, d], H[d, m]); g[2, d] = min(g[2, d], L[d, m]); g[3, d] = last; s += (H[d, m] + L[d, m] + last) / 3; n += 1
            Cf[d, m] = last
            if n: vw[d, m] = s / n
        g[4, d] = g[0, d]; g[5, d] = 100 * (g[0, d] - g[3, d - 1]) / g[3, d - 1] if d else NAN
    return O, H, L, C, Cf, vw, g[0].copy(), g[1].copy(), g[2].copy(), g[3].copy(), g[4].copy(), g[5].copy()


@njit(**J)
def bars(O, H, L, C, tf):
    N = O.shape[0]; nb = -(-375 // tf); z = N * nb; o, h, l, c = np.empty(z), np.empty(z), np.empty(z), np.empty(z); m, t0 = np.empty(z, np.int64), np.empty(z, np.int64)
    ds = np.empty(N + 1, np.int64); at = np.empty((N, 375), np.int64); n = 0
    for d in range(N):
        ds[d] = n; q = 0
        for j in range(nb):
            a, b = j * tf, min(j * tf + tf, 375); any_ = False; hh = -np.inf; ll = np.inf
            for k in range(a, b):
                if np.isfinite(C[d, k]):
                    if not any_: o[n] = O[d, k]; any_ = True
                    hh = max(hh, H[d, k]); ll = min(ll, L[d, k]); c[n] = C[d, k]
            if any_:
                h[n], l[n], m[n], t0[n] = hh, ll, b - 1, a
                while q < b - 1: at[d, q] = n - 1; q += 1
                n += 1
        while q < 375: at[d, q] = n - 1; q += 1
    ds[N] = n; a14 = np.empty(n); s = 0.0; tr = np.empty(n)
    for i in range(n):
        tr[i] = h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    for i in range(n):
        s = 0.0; k = max(i - 13, 0)
        for x in range(k, i + 1): s += tr[x]
        a14[i] = s / (i - k + 1)
    return o[:n].copy(), h[:n].copy(), l[:n].copy(), c[:n].copy(), m[:n].copy(), t0[:n].copy(), ds, a14, at


# ------------------------------------------------------------------------------------------------------ indicators
@njit(**J)
def ema(x, n):
    y = np.full(len(x), NAN); i0 = 0
    while i0 < len(x) and not np.isfinite(x[i0]): i0 += 1
    if len(x) - i0 < n: return y
    c = x[i0:i0 + n].mean(); y[i0 + n - 1] = c; a = 2.0 / (n + 1)
    for i in range(i0 + n, len(x)): c = a * x[i] + (1 - a) * c; y[i] = c
    return y


@njit(**J)
def rma(x, n):
    y = np.full(len(x), NAN); i0 = 0
    while i0 < len(x) and not np.isfinite(x[i0]): i0 += 1
    if len(x) - i0 < n: return y
    c = x[i0:i0 + n].mean(); y[i0 + n - 1] = c; a = 1.0 / n
    for i in range(i0 + n, len(x)): c = a * x[i] + (1 - a) * c; y[i] = c
    return y


@njit(**J)
def sma(x, n):
    y = np.full(len(x), NAN); i0 = 0
    while i0 < len(x) and not np.isfinite(x[i0]): i0 += 1
    if len(x) - i0 < n: return y
    s = x[i0:i0 + n].sum(); y[i0 + n - 1] = s / n
    for i in range(i0 + n, len(x)):
        s += x[i] - x[i - n]
        if (i & 1023) == 0: s = x[i - n + 1:i + 1].sum()                    # no drift
        y[i] = s / n
    return y


@njit(**J)
def stdev(x, n):
    y = np.full(len(x), NAN)
    for i in range(n - 1, len(x)):
        mu = 0.0
        for q in range(i - n + 1, i + 1): mu += x[q]
        mu /= n; v = 0.0
        for q in range(i - n + 1, i + 1): v += (x[q] - mu) ** 2
        y[i] = math.sqrt(v / n)
    return y


@njit(**J)
def bb(x, n, k):
    mid = sma(x, n); sd = stdev(x, n); return mid - k * sd, mid, mid + k * sd


@njit(**J)
def rsi(x, n):
    N = len(x); up, dn = np.zeros(N), np.zeros(N)
    for i in range(1, N): d = x[i] - x[i - 1]; up[i] = max(d, 0.0); dn[i] = max(-d, 0.0)
    u, w = rma(up, n), rma(dn, n); r = np.full(N, NAN)
    for i in range(n, N): r[i] = 100.0 if w[i] == 0 else 100 - 100 / (1 + u[i] / w[i])
    return r


@njit(**J)
def trng(h, l, c):
    r = np.empty(len(h))
    for i in range(len(h)): r[i] = h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    return r


@njit(**J)
def atr(h, l, c, n): return rma(trng(h, l, c), n)


@njit(**J)
def supertrend(h, l, c, n, mult):
    """-> line, direction (+1 up, -1 down, 0 not yet)"""
    a = atr(h, l, c, n); N = len(c); line, dr = np.full(N, NAN), np.zeros(N); up = dn = NAN; d = 1
    for i in range(N):
        if not np.isfinite(a[i]): continue
        mid = (h[i] + l[i]) / 2; u, w = mid - mult * a[i], mid + mult * a[i]
        if np.isfinite(up) and c[i - 1] > up: u = max(u, up)
        if np.isfinite(dn) and c[i - 1] < dn: w = min(w, dn)
        if np.isfinite(up) and np.isfinite(dn):
            if d == -1 and c[i] > dn: d = 1
            elif d == 1 and c[i] < up: d = -1
        up, dn = u, w; line[i] = up if d == 1 else dn; dr[i] = d
    return line, dr


@njit(**J)
def dmi(h, l, c, n):
    """-> +DI, -DI"""
    N = len(c); p, q = np.zeros(N), np.zeros(N)
    for i in range(1, N):
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        if u > d and u > 0: p[i] = u
        if d > u and d > 0: q[i] = d
    t = rma(trng(h, l, c), n); return 100 * rma(p, n) / t, 100 * rma(q, n) / t


@njit(**J)
def stoch(h, l, c, n, k, d):
    N = len(c); raw = np.full(N, NAN)
    for i in range(n - 1, N):
        hh, ll = h[i - n + 1:i + 1].max(), l[i - n + 1:i + 1].min(); raw[i] = 100 * (c[i] - ll) / (hh - ll) if hh > ll else NAN
    K = _sma_nan(raw, k); return K, _sma_nan(K, d)


@njit(**J)
def _sma_nan(x, n):
    """simple average over the last n valid values, as the numpy version does (it skips the gaps)"""
    N = len(x); y = np.full(N, NAN); buf = np.zeros(n); k = 0
    for i in range(N):
        if not np.isfinite(x[i]): continue
        buf[k % n] = x[i]; k += 1
        if k >= n: y[i] = buf.sum() / n
    return y


@njit(**J)
def psar(h, l, start, mx):
    N = len(h); out, dr = np.full(N, NAN), np.zeros(N)
    if N < 3: return out, dr
    up = True; af = start; ep = h[0]; sar = l[0]
    for i in range(1, N):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, l[i - 1], l[i - 2] if i >= 2 else l[i - 1])
            if l[i] < sar: up = False; sar = ep; ep = l[i]; af = start
            elif h[i] > ep: ep = h[i]; af = min(af + start, mx)
        else:
            sar = max(sar, h[i - 1], h[i - 2] if i >= 2 else h[i - 1])
            if h[i] > sar: up = True; sar = ep; ep = h[i]; af = start
            elif l[i] < ep: ep = l[i]; af = min(af + start, mx)
        out[i] = sar; dr[i] = 1 if up else -1
    return out, dr


@njit(**J)
def heikin(o, h, l, c):
    N = len(c); hc = (o + h + l + c) / 4; ho = np.empty(N); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, N): ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return ho, np.maximum(h, np.maximum(ho, hc)), np.minimum(l, np.minimum(ho, hc)), hc


@njit(**J)
def cross(a, b, i):
    if not (np.isfinite(a[i]) and np.isfinite(b[i]) and np.isfinite(a[i - 1]) and np.isfinite(b[i - 1])): return 0
    return 1 if a[i] > b[i] and a[i - 1] <= b[i - 1] else -1 if a[i] < b[i] and a[i - 1] >= b[i - 1] else 0


@njit(**J)
def vwap_bars(D, T):
    """the day's average price at each candle's end"""
    y = np.empty(len(T.c))
    for d in range(len(T.ds) - 1):
        for i in range(T.ds[d], T.ds[d + 1]): y[i] = D.vw[d, T.m[i]]
    return y


# ------------------------------------------------------------------------------------------------------ candles
@njit(**J)
def color(T, i): return 1 if T.c[i] > T.o[i] else -1 if T.c[i] < T.o[i] else 0


@njit(**J)
def rng(T, i): return T.h[i] - T.l[i]


@njit(**J)
def body(T, i): return abs(T.c[i] - T.o[i])


@njit(**J)
def strong(T, i, share, k):
    r = rng(T, i); return color(T, i) if r > 0 and body(T, i) >= share * r and r >= k * T.a14[i - 1] else 0


@njit(**J)
def pin(T, i, wick=2.0):
    r = rng(T, i)
    if not r > 0: return 0
    b = max(body(T, i), .05 * r); lo, up = min(T.o[i], T.c[i]) - T.l[i], T.h[i] - max(T.o[i], T.c[i])
    return 1 if lo >= wick * b and lo >= 2 * up else -1 if up >= wick * b and up >= 2 * lo else 0


@njit(**J)
def engulf(T, i):
    k = color(T, i)
    if not k or k != -color(T, i - 1): return 0
    a, b = min(T.o[i], T.c[i]), max(T.o[i], T.c[i]); p, q = min(T.o[i - 1], T.c[i - 1]), max(T.o[i - 1], T.c[i - 1])
    return k if a <= p + .02 * (q - p) and b >= q - .02 * (q - p) and b - a > q - p else 0


@njit(**J)
def box(T, i, n, k):
    """(ok, high, low) of the n candles before i, no wider than k average candles"""
    if i - n < 1: return False, NAN, NAN
    hi, lo = -np.inf, np.inf
    for x in range(i - n, i): hi = max(hi, T.h[x]); lo = min(lo, T.l[x])
    return hi - lo <= k * T.a14[i - n], hi, lo


@njit(**J)
def ext(T, s, a, b):
    """the lowest low (s 1) or the highest high (s -1) of candles a .. b"""
    x = T.l[a] if s > 0 else T.h[a]
    for i in range(a, b + 1): x = min(x, T.l[i]) if s > 0 else max(x, T.h[i])
    return x


# ------------------------------------------------------------------------------------------------------ swings and structure
@njit(**J)
def swings(T, k):
    N = len(T.h); hp, lp = np.empty(N, np.int64), np.empty(N, np.int64); hc, lc = np.zeros(N, np.int64), np.zeros(N, np.int64); a = b = 0
    for q in range(N):
        i = q - k                                                            # candle i is confirmed at candle q
        if i >= k:
            hi = lo = True; h, l = T.h[i], T.l[i]
            for x in range(i - k, i):
                if T.h[x] >= h: hi = False
                if T.l[x] <= l: lo = False
            for x in range(i + 1, i + k + 1):
                if T.h[x] > h: hi = False
                if T.l[x] < l: lo = False
            if hi: hp[a] = i; a += 1
            if lo: lp[b] = i; b += 1
        hc[q] = a; lc[q] = b
    return SW(hp[:a].copy(), hc, lp[:b].copy(), lc)


@njit(**J)
def nsw(S, i, side): return S.hc[i] if side > 0 else S.lc[i]


@njit(**J)
def swp(S, i, side, n):
    """position of the n-th newest swing (0 the newest) known at candle i, -1 without one"""
    c = nsw(S, i, side) - 1 - n
    return -1 if c < 0 else (S.hp[c] if side > 0 else S.lp[c])


@njit(**J)
def swv(T, S, i, side, n):
    p = swp(S, i, side, n); return NAN if p < 0 else (T.h[p] if side > 0 else T.l[p])


@njit(**J)
def bos(T, S, i, s):
    """the level of the last swing that candle i is the first to close beyond in direction s, or NaN"""
    if i < 2: return NAN
    lv = swv(T, S, i - 1, s, 0); return lv if s * (T.c[i] - lv) > 0 and s * (T.c[i - 1] - lv) <= 0 else NAN


@njit(**J)
def way_of(T, S):
    """the running direction of the structure"""
    w = 0; y = np.zeros(len(T.c), np.int64)
    for i in range(3, len(T.c)):
        if np.isfinite(bos(T, S, i, 1)): w = 1
        elif np.isfinite(bos(T, S, i, -1)): w = -1
        y[i] = w
    return y


@njit(**J)
def order_blocks(T, S, s, look):
    """zones (low, high, candle of the break, candle at which it was lost), in order"""
    N = len(T.c); lo, hi = np.empty(N), np.empty(N); q0, dead = np.empty(N, np.int64), np.empty(N, np.int64); n = 0
    for q in range(3, N):
        if not np.isfinite(bos(T, S, q, s)): continue
        j = -1
        for x in range(q - 1, max(q - 12, 0), -1):
            if color(T, x) == -s: j = x; break
        if j < 0: continue
        lo[n], hi[n], q0[n], dead[n] = T.l[j], T.h[j], q, 10 ** 9
        for x in range(q + 1, min(q + look + 2, N)):
            if (T.c[x] < lo[n]) if s > 0 else (T.c[x] > hi[n]): dead[n] = x; break
        n += 1
    cnt = np.zeros(N, np.int64); k = 0
    for i in range(N):
        while k < n and q0[k] <= i: k += 1
        cnt[i] = k
    return lo[:n].copy(), hi[:n].copy(), q0[:n].copy(), dead[:n].copy(), cnt


@njit(**J)
def line_at(T, S, i, side, rise):
    """the line through the last two swings of a side at candle i, only if it rises (rise 1) or falls (0); else NaN"""
    a, b = swp(S, i, side, 0), swp(S, i, side, 1)
    if b < 0: return NAN
    y2, y1 = (T.h[a], T.h[b]) if side > 0 else (T.l[a], T.l[b]); g = (y2 - y1) / (a - b)
    return NAN if (g > 0) != (rise > 0) else y2 + g * (i - a)


@njit(**J)
def line_break(T, S, i, s):
    r = 1 if s < 0 else 0; a, b = line_at(T, S, i, s, r), line_at(T, S, i - 1, s, r)
    return np.isfinite(a) and np.isfinite(b) and s * (T.c[i] - a) > 0 and s * (T.c[i - 1] - b) <= 0


# ------------------------------------------------------------------------------------------------------ minutes, levels, stops
@njit(**J)
def stop_by(c, s, level, least=10.0, most=40.0):
    d = s * (c - level) + 1.0
    return c - s * min(max(d if d == d else least, least), most)


@njit(**J)
def taken(D, d, m0, level, s, n, bad):
    """the first of the n minutes after m0 in which NIFTY trades beyond the level; -1 if it reaches `bad` before (bad NaN: no such limit)"""
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if (D.L[d, m] <= bad) if s > 0 else (D.H[d, m] >= bad): return -1
        if (D.H[d, m] > level) if s > 0 else (D.L[d, m] < level): return m
    return -1


@njit(**J)
def touch(D, d, m0, level, s, n, bad):
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if (D.L[d, m] < bad) if s > 0 else (D.H[d, m] > bad): return -1
        if (D.L[d, m] <= level) if s > 0 else (D.H[d, m] >= level): return m
    return -1


@njit(**J)
def frange(D, d, a, b):
    hi, lo = -np.inf, np.inf
    for m in range(a, b):
        if np.isfinite(D.C[d, m]): hi = max(hi, D.H[d, m]); lo = min(lo, D.L[d, m])
    return (hi, lo) if hi > lo else (NAN, NAN)


@njit(**J)
def atm(c): return int(math.floor(c / 50 + .5)) * 50


@njit(**J)
def sr_levels(D, G, S3, d, m, out):
    """support and resistance on the 15-minute chart: yesterday's high, low, close, today's open and first 15 minutes, swing points of the last 4 days, round hundreds; close ones are one"""
    n = 0; i = G.at[d, m]; w0 = G.ds[max(d - 4, 0)] + 3
    for side in (1, -1):
        for c in range(nsw(S3, i, side) - 1, -1, -1):
            p = S3.hp[c] if side > 0 else S3.lp[c]
            if p < w0: break
            out[n] = G.h[p] if side > 0 else G.l[p]; n += 1
    for x in (D.dH[d - 1], D.dL[d - 1], D.dC[d - 1], D.open[d]): out[n] = x; n += 1
    if m >= 14:
        a, b = frange(D, d, 0, 15)
        if a == a: out[n] = a; out[n + 1] = b; n += 2
    b = np.round(D.Cf[d, m] / 100) * 100
    for q in range(-2, 3): out[n] = b + 100 * q; n += 1
    x = np.sort(out[:n]); k = 0; s = x[0]; c = 1
    for q in range(1, n):
        if x[q] - x[q - 1] <= .0006 * x[q]: s += x[q]; c += 1
        else: out[k] = s / c; k += 1; s = x[q]; c = 1
    out[k] = s / c; return k + 1


@njit(**J)
def quant(x, q):
    """numpy's quantile (linear) of the valid values"""
    y = np.sort(x[np.isfinite(x)]); n = len(y)
    if not n: return NAN
    p = q * (n - 1); a = int(math.floor(p)); b = min(a + 1, n - 1); return y[a] + (p - a) * (y[b] - y[a])


# ------------------------------------------------------------------------------------------------------ an option's own 1-minute chart
@njit(**J)
def opt_chart(P, k, cp, K, X):
    """yesterday's candles of the same contract, then today's 375 minutes (NaN without a trade) into X [4, 750] -> (candles of yesterday, ok)"""
    j = (K - P.k0[k]) // 50
    if not 0 <= j < P.nK[k]: return 0, False
    n = 0
    if P.prow[k] >= 0:
        q = (K - P.pk0[k]) // 50
        if 0 <= q < P.pnK[k]:
            r = P.prow[k] + cp * P.pnK[k] + q
            for m in range(375):
                if P.real[r, m]:
                    for c in range(4): X[c, n] = P.px[r, m, c] * .05
                    n += 1
    r = P.row[k] + cp * P.nK[k] + j; any_ = False
    for m in range(375):
        if P.real[r, m]:
            any_ = True
            for c in range(4): X[c, n + m] = P.px[r, m, c] * .05
        else:
            for c in range(4): X[c, n + m] = NAN
    return n, any_


@njit(**J)
def ema_gap(x, n):
    """the average of a row with gaps: a minute without a trade leaves it unchanged and stays NaN"""
    N = len(x); y = np.full(N, NAN); s = 0.0; k = 0; c = NAN; a = 2.0 / (n + 1)
    for i in range(N):
        if not np.isfinite(x[i]): continue
        k += 1
        if k < n: s += x[i]
        elif k == n: c = (s + x[i]) / n; y[i] = c
        else: c = a * x[i] + (1 - a) * c; y[i] = c
    return y
