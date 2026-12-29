"""Shared tools of the YouTube Bitcoin strategy test: data, indicators, chart structure, the order simulator, statistics.
Everything is computed on FINISHED candles; an order can only fill from the first minute after the candle that made it."""
import os, json, math, threading
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"): os.environ.setdefault(_k, "1")
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
import numpy as np
from numba import njit
nan, inf = math.nan, math.inf
BASE = 28928160                                                      # the first minute (since 1970): Wednesday 1 January 2025 00:00 UTC
META = dict(T0=BASE, N=1 << 40)                                      # the prices are handed over by the caller (Data(..., arrays=...))
T0 = BASE                                                          # minute of index 0 of the slice in use (set by use(); always a Wednesday 00:00 UTC)
def mi(s): return int(np.datetime64(s, "m").astype(np.int64)) - T0  # minute index of a UTC time
FT, FM, SM, SS = 0.00059, 0.000236, 0.0001, 0.00035                 # taker, maker (GST in), market slip, stop slip

# ---------------------------------------------------------------- indicators
@njit(cache=True, nogil=True)
def ema(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n: return out
    k = 2.0 / (n + 1); e = 0.0
    for i in range(n): e += x[i]
    e /= n; out[n - 1] = e
    for i in range(n, len(x)):
        e += k * (x[i] - e); out[i] = e
    return out
@njit(cache=True, nogil=True)
def rma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n: return out
    e = 0.0
    for i in range(n): e += x[i]
    e /= n; out[n - 1] = e
    for i in range(n, len(x)):
        e += (x[i] - e) / n; out[i] = e
    return out
@njit(cache=True, nogil=True)
def sma(x, n):
    out = np.full(len(x), np.nan); s = 0.0
    for i in range(len(x)):
        s += x[i]
        if i >= n: s -= x[i - n]
        if i >= n - 1: out[i] = s / n
    return out
@njit(cache=True, nogil=True)
def stdev(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        m = 0.0
        for j in range(i - n + 1, i + 1): m += x[j]
        m /= n; s = 0.0
        for j in range(i - n + 1, i + 1): s += (x[j] - m) ** 2
        out[i] = math.sqrt(s / n)
    return out
@njit(cache=True, nogil=True)
def atr(h, l, c, n):
    tr = np.empty(len(h)); tr[0] = h[0] - l[0]
    for i in range(1, len(h)): tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    return rma(tr, n)
@njit(cache=True, nogil=True)
def rsi(c, n):
    u = np.zeros(len(c)); d = np.zeros(len(c))
    for i in range(1, len(c)):
        x = c[i] - c[i - 1]
        if x > 0: u[i] = x
        else: d[i] = -x
    a, b = rma(u, n), rma(d, n); out = np.full(len(c), np.nan)
    for i in range(len(c)):
        if a[i] == a[i]: out[i] = 100.0 if b[i] == 0 else 100 - 100 / (1 + a[i] / b[i])
    return out
@njit(cache=True, nogil=True)
def hhv(x, n):
    out = np.empty(len(x)); q = np.empty(len(x), np.int64); a = b = 0
    for i in range(len(x)):
        while b > a and x[q[b - 1]] <= x[i]: b -= 1
        q[b] = i; b += 1
        if q[a] <= i - n: a += 1
        out[i] = x[q[a]]
    return out
@njit(cache=True, nogil=True)
def llv(x, n):
    out = np.empty(len(x)); q = np.empty(len(x), np.int64); a = b = 0
    for i in range(len(x)):
        while b > a and x[q[b - 1]] >= x[i]: b -= 1
        q[b] = i; b += 1
        if q[a] <= i - n: a += 1
        out[i] = x[q[a]]
    return out
@njit(cache=True, nogil=True)
def supertrend(h, l, c, a, m):
    n = len(c); line = np.full(n, np.nan); d = np.zeros(n, np.int8); up = dn = 0.0; di = 0
    for i in range(n):
        if not a[i] == a[i]: continue
        mid = (h[i] + l[i]) / 2; u, w = mid + m * a[i], mid - m * a[i]
        if di == 0: up, dn, di = u, w, (1 if c[i] >= mid else -1)
        else:
            if u < up or c[i - 1] > up: up = u
            if w > dn or c[i - 1] < dn: dn = w
            if di < 0 and c[i] > up: di = 1; dn = w if w > dn or c[i - 1] < dn else dn
            elif di > 0 and c[i] < dn: di = -1
        line[i] = dn if di > 0 else up; d[i] = di
    return line, d
@njit(cache=True, nogil=True)
def pivots(h, l, L, R):
    """As-of arrays: at bar b the last two confirmed swing highs / lows (a swing at j is known from bar j + R on)."""
    n = len(h)
    ph, ph2, pl, pl2 = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    phi, ph2i, pli, pl2i = np.full(n, -1, np.int64), np.full(n, -1, np.int64), np.full(n, -1, np.int64), np.full(n, -1, np.int64)
    a = a2 = b = b2 = np.nan; ai = a2i = bi = b2i = -1
    for i in range(n):
        j = i - R
        if j >= L:
            x = h[j]; ok = True
            for k in range(j - L, j):
                if h[k] > x: ok = False; break
            if ok:
                for k in range(j + 1, i + 1):
                    if h[k] >= x: ok = False; break
            if ok: a2, a2i, a, ai = a, ai, x, j
            x = l[j]; ok = True
            for k in range(j - L, j):
                if l[k] < x: ok = False; break
            if ok:
                for k in range(j + 1, i + 1):
                    if l[k] <= x: ok = False; break
            if ok: b2, b2i, b, bi = b, bi, x, j
        ph[i], ph2[i], pl[i], pl2[i], phi[i], ph2i[i], pli[i], pl2i[i] = a, a2, b, b2, ai, a2i, bi, b2i
    return ph, phi, ph2, ph2i, pl, pli, pl2, pl2i
@njit(cache=True, nogil=True)
def structure(c, ph, phi, pl, pli):
    """st = +1 after a close above the last swing high, -1 after a close below the last swing low; ev = the breaking bar (+-1),
    flip = 1 when it turned the direction (change of character)."""
    n = len(c); st = np.zeros(n, np.int8); ev = np.zeros(n, np.int8); fl = np.zeros(n, np.int8); s = 0; bh = bl = -1
    for i in range(n):
        if phi[i] >= 0 and phi[i] != bh and c[i] > ph[i]:
            ev[i] = 1; bh = phi[i]
            if s != 1: fl[i] = 1
            s = 1
        elif pli[i] >= 0 and pli[i] != bl and c[i] < pl[i]:
            ev[i] = -1; bl = pli[i]
            if s != -1: fl[i] = 1
            s = -1
        st[i] = s
    return st, ev, fl
@njit(cache=True, nogil=True)
def vwap_day(h, l, c, v, e, step):
    """VWAP and its standard deviation, restarted every `step` minutes (e = minute after the candle)."""
    n = len(c); w = np.full(n, np.nan); s = np.full(n, np.nan); pv = vv = pp = 0.0; key = -1
    for i in range(n):
        k = (e[i] - 1) // step
        if k != key: pv = vv = pp = 0.0; key = k
        p = (h[i] + l[i] + c[i]) / 3; pv += p * v[i]; vv += v[i]; pp += p * p * v[i]
        if vv > 0:
            w[i] = pv / vv; s[i] = math.sqrt(max(pp / vv - w[i] * w[i], 0.0))
        else: w[i] = p; s[i] = 0.0
    return w, s
@njit(cache=True, nogil=True)
def profile(h, l, v, a, b, nb, pct, hist):
    """Volume profile of minutes [a, b): fills hist (nb rows) and returns low edge, row height, POC, VAH, VAL."""
    lo = 1e18; hi = -1e18
    for i in range(a, b):
        if h[i] > hi: hi = h[i]
        if l[i] < lo: lo = l[i]
    hist[:] = 0.0
    if b <= a or hi <= lo: return lo, 0.0, np.nan, np.nan, np.nan
    w = (hi - lo) / nb; tot = 0.0
    for i in range(a, b):
        x = int((l[i] - lo) / w); y = int((h[i] - lo) / w); x = min(max(x, 0), nb - 1); y = min(max(y, 0), nb - 1); q = v[i] / (y - x + 1)
        for k in range(x, y + 1): hist[k] += q
        tot += v[i]
    if tot <= 0: return lo, w, np.nan, np.nan, np.nan
    p = 0
    for k in range(nb):
        if hist[k] > hist[p]: p = k
    x = y = p; s = hist[p]
    while s < pct * tot and (x > 0 or y < nb - 1):
        dn = hist[x - 1] if x > 0 else -1.0; up = hist[y + 1] if y < nb - 1 else -1.0
        if up >= dn: y += 1; s += up
        else: x -= 1; s += dn
    return lo, w, lo + (p + 0.5) * w, lo + (y + 1) * w, lo + x * w
@njit(cache=True, nogil=True)
def span_profiles(h, l, v, A, Bb, nb, pct):
    m = len(A); poc, vah, val = np.full(m, np.nan), np.full(m, np.nan), np.full(m, np.nan); lo, w = np.full(m, np.nan), np.full(m, np.nan)
    H = np.zeros((m, nb)); hh = np.zeros(nb)
    for i in range(m):
        if A[i] < 0 or Bb[i] > len(h): continue
        lo[i], w[i], poc[i], vah[i], val[i] = profile(h, l, v, A[i], Bb[i], nb, pct, hh); H[i] = hh
    return poc, vah, val, lo, w, H

# ---------------------------------------------------------------- data
@njit(cache=True, nogil=True)
def hourly(h, l):
    m = (len(h) + 59) // 60; H = np.empty(m); L = np.empty(m)
    for b in range(m):
        x = -1e18; y = 1e18
        for i in range(60 * b, min(60 * b + 60, len(h))):
            if h[i] > x: x = h[i]
            if l[i] < y: y = l[i]
        H[b] = x; L[b] = y
    return H, L
class Bars:
    __slots__ = ("o", "h", "l", "c", "v", "e", "n", "tf", "off")
class Data:
    """Minute arrays cut at `end` (nothing later exists for the caller) plus cached candles and indicators."""
    def __init__(self, start, stop, cap_mb=150, arrays=None):
        """start, stop: minutes since 1970; start is moved back to a Wednesday 00:00 UTC."""
        global T0, NYO
        a = (start - BASE) // 10080 * 10080; b = min(stop - BASE, META["N"]); assert a >= 0
        T0 = BASE + a; NYO = None; self.T0 = T0
        A = arrays
        self.n = len(A["c"]); self.ath0 = 1163.0
        for k, x in A.items(): setattr(self, k, x)
        self.BH, self.BL = hourly(self.h, self.l)
        self.C = OrderedDict(); self.sz = 0; self.cap = cap_mb * 1e6; self.lock = threading.RLock()
    def at(self, iso): return int(np.datetime64(iso, "m").astype(np.int64)) - self.T0
    def memo(self, key, f):
        with self.lock:
            if key in self.C: self.C.move_to_end(key); return self.C[key][0]
        r = f(); s = sum(x.nbytes for x in (r if isinstance(r, tuple) else (r,)) if isinstance(x, np.ndarray) and x.base is None)
        return self._keep(key, r, s)
    def _keep(self, key, r, s):
        with self.lock:
            if key in self.C: return self.C[key][0]
            self.C[key] = (r, s); self.sz += s
            while self.sz > self.cap and len(self.C) > 1:
                k, (_, q) = next(iter(self.C.items()))
                if k == key: break
                self.C.popitem(last=False); self.sz -= q
        return r
    def b(self, tf, off=0, src=""):
        def f():
            B = Bars(); m = (self.n - off) // tf; B.n, B.tf, B.off = m, tf, off; s = slice(off, off + m * tf)
            o, h, l, c = (getattr(self, src + k) for k in "ohlc"); v = self.v if src == "" else self.dv if src == "d" else self.v
            if tf == 1: B.o, B.h, B.l, B.c, B.v = o[s], h[s], l[s], c[s], v[s]
            else:
                r = lambda a: a[s].reshape(m, tf)
                B.o, B.h, B.l, B.c, B.v = r(o)[:, 0].copy(), r(h).max(1), r(l).min(1), r(c)[:, -1].copy(), r(v).sum(1)
            B.e = off + (np.arange(m, dtype=np.int64) + 1) * tf; return B
        key = ("b", tf, off, src)
        with self.lock:
            if key in self.C: self.C.move_to_end(key); return self.C[key][0]
        B = f(); return self._keep(key, B, 0 if tf == 1 else sum(getattr(B, k).nbytes for k in "ohlcve"))
    def flow(self, tf):
        """Taker delta (buy - sell volume) and volume per candle, Binance perpetual."""
        def f():
            m = self.n // tf; return self.dl[:m * tf].reshape(m, tf).sum(1), self.dv[:m * tf].reshape(m, tf).sum(1)
        return self.memo(("flow", tf), f)
    def ema(self, tf, n, off=0): return self.memo(("ema", tf, n, off), lambda: ema(self.b(tf, off).c, int(n)))
    def sma(self, tf, n): return self.memo(("sma", tf, n), lambda: sma(self.b(tf).c, int(n)))
    def vsma(self, tf, n): return self.memo(("vsma", tf, n), lambda: sma(self.b(tf).v, int(n)))
    def sd(self, tf, n): return self.memo(("sd", tf, n), lambda: stdev(self.b(tf).c, int(n)))
    def atr(self, tf, n=14, off=0):
        def f(): B = self.b(tf, off); return atr(B.h, B.l, B.c, int(n))
        return self.memo(("atr", tf, n, off), f)
    def rsi(self, tf, n): return self.memo(("rsi", tf, n), lambda: rsi(self.b(tf).c, int(n)))
    def macd(self, tf, a=12, b_=26, s=9, off=0):
        def f():
            x = self.ema(tf, a, off) - self.ema(tf, b_, off); k = int(max(a, b_)) - 1; y = np.full(len(x), nan); y[k:] = ema(x[k:], int(s)); return x, y
        return self.memo(("macd", tf, a, b_, s, off), f)
    def st(self, tf, n, m):
        def f(): B = self.b(tf); return supertrend(B.h, B.l, B.c, self.atr(tf, n), float(m))
        return self.memo(("st", tf, n, m), f)
    def piv(self, tf, L, R=None, close=False):
        R = L if R is None else R
        def f(): B = self.b(tf); return pivots(B.c, B.c, int(L), int(R)) if close else pivots(B.h, B.l, int(L), int(R))
        return self.memo(("piv", tf, L, R, close), f)
    def struct(self, tf, L, R=None):
        def f(): p = self.piv(tf, L, R); return structure(self.b(tf).c, p[0], p[1], p[4], p[5])
        return self.memo(("str", tf, L, R), f)
    def hh(self, tf, n): return self.memo(("hh", tf, n), lambda: hhv(self.b(tf).h, int(n)))
    def ll(self, tf, n): return self.memo(("ll", tf, n), lambda: llv(self.b(tf).l, int(n)))
    def vwap(self, tf, step=1440):
        def f(): B = self.b(tf); return vwap_day(B.h, B.l, B.c, B.v, B.e, step)
        return self.memo(("vw", tf, step), f)
    def htf(self, tf, x, htf, off=0, fill=nan):
        """x (one value per htf candle) as seen at each tf candle's close: the last FINISHED htf candle."""
        e = self.b(tf).e; i = (e - off) // htf - 1; i = np.minimum(i, len(x) - 1)
        y = np.full(len(e), fill, dtype=np.asarray(x).dtype if not (isinstance(fill, float) and np.asarray(x).dtype.kind in "iu") else np.float64)
        k = i >= 0; y[k] = np.asarray(x)[i[k]]; return y
    def days(self, pct=0.7, nb=60):
        """Volume profile of every finished UTC day (India 5:30 am to 5:30 am): poc, vah, val, low edge, row height, rows."""
        def f(): m = self.n // 1440; a = np.arange(m, dtype=np.int64) * 1440; return span_profiles(self.h, self.l, self.v, a, a + 1440, nb, pct)
        return self.memo(("days", pct, nb), f)

NYO = None
def ny_opens(n):
    """Minute index of 9:30 New York for each UTC day of the slice (daylight saving handled)."""
    global NYO
    if NYO is None:
        from zoneinfo import ZoneInfo
        z = ZoneInfo("America/New_York"); d0 = (datetime(1970, 1, 1) + timedelta(minutes=T0)).date(); r = []
        for k in range((META["N"] + BASE - T0) // 1440 + 2):
            d = d0 + timedelta(days=k); r.append(int(datetime(d.year, d.month, d.day, 9, 30, tzinfo=z).timestamp()) // 60 - T0)
        NYO = np.array(r, np.int64)
    return NYO

# ---------------------------------------------------------------- orders
NC = 12     # 0 live from minute, 1 side, 2 type (0 market, 1 stop-entry, 2 limit), 3 price, 4 valid until, 5/6 cancel if price falls to / rises to,
            # 7 stop, 8 target 1, 9 target 2, 10 close at minute, 11 price that moves the stop to entry
@njit(cache=True, nogil=True, inline="always")
def put(out, k, ts, sd, typ, px, te, cdn, cup, sl, tp1, tp2, tx, bep):
    if k < len(out):
        r = out[k]; r[0] = ts; r[1] = sd; r[2] = typ; r[3] = px; r[4] = te; r[5] = cdn; r[6] = cup; r[7] = sl; r[8] = tp1; r[9] = tp2; r[10] = tx; r[11] = bep
        return k + 1
    return k
def room(n): return np.empty((min(2 * n + 16, 1200000), NC))

@njit(cache=True, nogil=True)
def triggers(o, h, l, BH, BL, od):
    """Minute and raw price at which each order fills on its own (-1 = never); a cancel level reached first (or in the same minute) kills it."""
    K = len(od); n = len(o); tr = np.full(K, -1, np.int64); fp = np.full(K, np.nan)
    for k in range(K):
        ts = int(od[k, 0]); sd = od[k, 1]; ty = int(od[k, 2]); px = od[k, 3]
        if ts >= n or ts < 0: continue
        if ty == 0: tr[k] = ts; fp[k] = o[ts]; continue
        te = n if not od[k, 4] < n else int(od[k, 4]); cd, cu = od[k, 5], od[k, 6]
        up = (ty == 1) == (sd > 0)                                     # does price have to rise to the level?
        m = ts - 1; nocd = not cd == cd; nocu = not cu == cu
        while True:
            m += 1
            while m % 60 == 0 and m + 60 <= te:
                b = m // 60
                if (BH[b] < px if up else BL[b] > px) and (nocd or BL[b] > cd) and (nocu or BH[b] < cu): m += 60
                else: break
            if m >= te: break
            if up:
                if o[m] >= px: tr[k] = m; fp[k] = o[m]; break
                if l[m] <= cd: break
                if h[m] > px or (ty == 1 and h[m] >= px): tr[k] = m; fp[k] = px; break
                if h[m] >= cu: break
            else:
                if o[m] <= px: tr[k] = m; fp[k] = o[m]; break
                if h[m] >= cu: break
                if l[m] < px or (ty == 1 and l[m] <= px): tr[k] = m; fp[k] = px; break
                if l[m] <= cd: break
    return tr, fp
# management vector
MV = dict(rr1=0, rr2=1, f1=2, bea=3, ber=4, trk=5, trf=6, mh=7, minrr=8, slm=9, slf=10, slc=11, hs=12, dmax=13, doff=14, tlm=15, dirn=16)
MD = dict(rr1=nan, rr2=nan, f1=1.0, bea=0.0, ber=nan, trk=nan, trf=1.0, mh=inf, minrr=0.0, slm=1.0, slf=0.0, slc=inf, hs=nan, dmax=0.0, doff=0.0, tlm=0.0, dirn=0.0)
@njit(cache=True, nogil=True)
def inside(x, tf, off, nh, mode):
    """For charts below one hour: what happens at the candle closes strictly inside each hour (any signal / highest / lowest line value)."""
    r = np.zeros(nh) if mode == 0 else np.full(nh, np.nan)
    if len(x) == 0: return r
    for b in range(nh):
        k = (60 * b - off) // tf + 1; m = off + k * tf
        while m < 60 * b + 60:
            j = m // tf - 1 if off == 0 else (m - off) // tf - 1
            if m > 60 * b and 0 <= j < len(x):
                z = x[j]
                if mode == 0:
                    if z: r[b] = 1
                elif z == z and (not r[b] == r[b] or (z > r[b] if mode == 1 else z < r[b])): r[b] = z
            m += tf
    return r
@njit(cache=True, nogil=True)
def simulate(o, h, l, c, F, BH, BL, od, tr, fp, ix, w0, w1, tf, off, xl, xs, tl, ts_, iL, iS, iT, iU, M, gL, gS, out):
    rr1, rr2, f1, bea, ber, trk, trf, mh, minrr, slm, slf, slc, hs, dmax, doff, tlm, dirn = M
    n = min(len(c), w1); free = w0; k_out = 0; nb = max(len(xl), len(tl)); dkey = -1; dcnt = 0; whole = nb == 0 or (tf % 60 == 0 and off % 60 == 0)
    for q in range(len(ix)):
        k = ix[q]; i0 = tr[k]
        if i0 < free or i0 >= n: continue
        sd = od[k, 1]
        if (dirn == 1 and sd < 0) or (dirn == 2 and sd > 0): continue
        g = i0 // 30
        if sd > 0:
            if not gL[min(g, len(gL) - 1)]: continue
        elif not gS[min(g, len(gS) - 1)]: continue
        if dmax > 0:
            dk = int((i0 - doff) // 1440)
            if dk != dkey: dkey = dk; dcnt = 0
            if dcnt >= dmax: continue
        ty = int(od[k, 2]); raw = fp[k]; sl = od[k, 7]
        if sl == sl:
            risk = sd * (raw - sl)
            if risk <= raw * 1e-5: continue                              # the stop is on the wrong side of the fill
            risk = max(risk * slm, slf * raw)
        elif hs == hs: risk = hs * raw
        else: risk = np.nan
        if risk == risk and risk > slc * raw: continue
        stop = raw - sd * risk if risk == risk else (-1e18 if sd > 0 else 1e18)
        t1 = raw + sd * rr1 * risk if rr1 == rr1 and risk == risk else od[k, 8]
        t2 = raw + sd * rr2 * risk if rr2 == rr2 and risk == risk else od[k, 9]
        if t1 == t1:
            if sd * (t1 - raw) <= raw * 1e-5: continue                     # target already behind the fill
            if minrr > 0 and risk == risk and sd * (t1 - raw) < minrr * risk: continue
            if t2 == t2 and sd * (t2 - t1) < 0: t2 = t1
        ep = raw * (1 + sd * SM) if ty == 0 else raw * (1 + sd * SS) if ty == 1 else raw
        fee = FM if ty == 2 else FT
        left = 1.0; got = 0.0; feeo = 0.0; best = raw; worst = 0.0; bep = od[k, 11]; tx = od[k, 10]; why = 5; hit1 = False
        lim = i0 + mh; m = i0; xm = n - 1; done = False; moved = False; b_ = -1; pm = -1.0; pf = 0.0; pp = np.nan
        while m < n:
            if m > i0:
                if nb > 0 and (m - off) % tf == 0:
                    b_ = (m - off) // tf - 1
                    if b_ < len(xl) and ((sd > 0 and xl[b_]) or (sd < 0 and xs[b_])):
                        px = o[m] * (1 - sd * SM); got += left * sd * (px / ep - 1); feeo += left * FT * px / ep; why = 3; xm = m; done = True; break
                    if b_ < len(tl) and (tlm == 1 or (tlm == 2 and hit1)):
                        z = tl[b_] if sd > 0 else ts_[b_]
                        if z == z and sd * (z - stop) > 0: stop = z; moved = True
                if m >= tx or m >= lim:
                    px = o[m] * (1 - sd * SM); got += left * sd * (px / ep - 1); feeo += left * FT * px / ep; why = 4; xm = m; done = True; break
                if m % 60 == 0 and m + 60 <= n and not m + 60 > tx and m + 60 <= lim:          # can this whole hour be skipped?
                    b = m // 60; adv = BL[b] if sd > 0 else BH[b]; fav = BH[b] if sd > 0 else BL[b]
                    if sd * (stop - adv) < 0 and not (not hit1 and t1 == t1 and sd * (fav - t1) >= 0) and not ((hit1 or t1 != t1) and t2 == t2 and sd * (fav - t2) >= 0) and (whole or not (iL[b] if sd > 0 else iS[b])):
                        s2 = stop; m2 = moved; b2 = fav if sd * (fav - best) > 0 else best
                        if not whole and (tlm == 1 or (tlm == 2 and hit1)):
                            z = iT[b] if sd > 0 else iU[b]
                            if z == z and sd * (z - s2) > 0: s2 = z; m2 = True
                        if ber == ber and risk == risk and sd * (b2 - raw) >= ber * risk and sd * (raw - s2) > 0: s2 = raw; m2 = True
                        if bep == bep and sd * (fav - bep) >= 0 and sd * (raw - s2) > 0: s2 = raw; m2 = True
                        if trk == trk and risk == risk and sd * (b2 - raw) >= trf * risk:
                            z = b2 - sd * trk * risk
                            if sd * (z - s2) > 0: s2 = z; m2 = True
                        if sd * (s2 - adv) < 0:                              # even the tightest stop of this hour is not touched
                            stop = s2; moved = m2; best = b2; z = sd * (adv / ep - 1)
                            if z < worst: worst = z
                            m += 60; continue
            adv = l[m] if sd > 0 else h[m]; fav = h[m] if sd > 0 else l[m]
            z = sd * (adv / ep - 1)
            if z < worst: worst = z
            if sd * (stop - adv) >= 0:
                px = stop
                if m > i0 and sd * (stop - o[m]) > 0: px = o[m]
                px = px * (1 - sd * SS); got += left * sd * (px / ep - 1); feeo += left * FT * px / ep; why = 6 if moved else 1; xm = m; done = True; break
            if m > i0 or ty == 0:
                if not hit1 and t1 == t1 and sd * (fav - t1) >= 0:
                    p = f1; got += p * sd * (t1 / ep - 1); feeo += p * FT * t1 / ep; left -= p; hit1 = True
                    if left < 1e-9: why = 2; xm = m; done = True; break
                    pm = m; pf = p; pp = t1
                    if bea > 0 and sd * (raw - stop) > 0: stop = raw; moved = True
                if left > 0 and (hit1 or t1 != t1) and t2 == t2 and sd * (fav - t2) >= 0:
                    got += left * sd * (t2 / ep - 1); feeo += left * FT * t2 / ep; left = 0; why = 2; xm = m; done = True; break
                if sd * (fav - best) > 0: best = fav
                if ber == ber and risk == risk and sd * (best - raw) >= ber * risk and sd * (raw - stop) > 0: stop = raw; moved = True
                if bep == bep and sd * (fav - bep) >= 0 and sd * (raw - stop) > 0: stop = raw; moved = True
                if trk == trk and risk == risk and sd * (best - raw) >= trf * risk:
                    z = best - sd * trk * risk
                    if sd * (z - stop) > 0: stop = z; moved = True
            m += 1
        if not done:
            px = c[n - 1] * (1 - sd * SM); got += left * sd * (px / ep - 1); feeo += left * FT * px / ep; xm = n - 1
        ret = got - fee - feeo - sd * (F[xm] - F[i0])
        if k_out < len(out):
            r = out[k_out]; r[0] = i0; r[1] = xm; r[2] = sd; r[3] = ep; r[4] = ep * (1 + sd * got); r[5] = ret; r[6] = worst; r[7] = why; r[8] = risk / raw if risk == risk else np.nan
            r[9] = pm; r[10] = pf; r[11] = pp; r[12] = stop; r[13] = t1; r[14] = t2; r[15] = ty; k_out += 1
        dcnt += 1; free = xm if why == 3 or why == 4 else xm + 1
    return out[:k_out]
TC = 16     # 12 the stop at the end, 13 and 14 the targets, 15 the kind of order (only to show them); trade columns: 0 entry minute, 1 exit minute, 2 side, 3 entry, 4 average exit, 5 net return (1x), 6 worst open return, 7 why, 8 stop distance,
            # 9 minute, 10 share and 11 price of the part closed at the first target (-1 / 0 / nan when none)
E0b = np.zeros(0, np.bool_); E0f = np.zeros(0)

# ---------------------------------------------------------------- gates (session, weekday, trend, volatility), one flag per half hour
def gate(D, sess=0, wk=0, trend=0, vol=0):
    def f():
        m = D.n // 30 + 1; i = np.arange(m, dtype=np.int64); t = i * 30; hh = i % 48; ok = np.ones(m, bool)
        rng = {1: (24, 40), 2: (14, 40), 3: (0, 14), 4: (26, 34)}.get(int(sess))
        if rng: ok &= (hh >= rng[0]) & (hh < rng[1])
        dow = (t // 1440 + 2) % 7                                           # 0 = Monday (1 Jan 2020 was a Wednesday)
        if wk == 1: ok &= dow < 5
        if wk == 2: ok &= dow >= 5
        L, S = ok.copy(), ok.copy()
        if trend:
            tf, n = {1: (60, 200), 2: (240, 50), 3: (240, 200), 4: (1440, 20), 5: (1440, 50), 6: (240, 50), 7: (1440, 20), 8: (1440, 100), 9: (1440, 200), 10: (240, 100), 11: (1440, 10)}[int(trend)]
            up = D.b(tf).c - D.ema(tf, n); j = t // tf - 1; j = np.minimum(j, len(up) - 1); x = np.where(j >= 0, up[np.maximum(j, 0)], nan)
            if trend in (6, 7): x = -x
            L &= x > 0; S &= x < 0
        if vol:
            B = D.b(60); a = D.atr(60, 24) / B.c; med = D.memo(("volmed",), lambda: _roll_med(a, 720)); j = np.minimum(t // 60 - 1, len(a) - 1); j0 = np.maximum(j, 0)
            z = np.where(j >= 0, a[j0] - med[j0], nan); g = z < 0 if vol == 1 else z > 0; L &= g; S &= g
        return L, S
    return D.memo(("gate", int(sess), int(wk), int(trend), int(vol)), f)
def _roll_med(a, n):
    out = np.full(len(a), nan); step = 6                                    # refreshed every 6 hours: enough for a 30-day median
    last = nan
    for i in range(len(a)):
        if i >= n and i % step == 0: last = np.nanmedian(a[i - n + 1:i + 1])
        out[i] = last
    return out

# ---------------------------------------------------------------- statistics
@njit(cache=True, nogil=True)
def stats(T, a, b):
    """Trades entered in [a, b): count, wins, net return (compounded at 1x), worst fall of the account, sum of gains, sum of losses, longest hold, mean hold, best trade."""
    E = 1.0; pk = 1.0; dd = 0.0; n = w = 0; gp = gl = 0.0; hs = 0.0; best = -1.0; lg = 0.0
    for i in range(len(T)):
        if T[i, 0] < a or T[i, 0] >= b: continue
        r = max(T[i, 5], -0.999); low = E * (1 + max(min(T[i, 6], r), -0.999))
        if 1 - low / pk > dd: dd = 1 - low / pk
        E *= 1 + r; n += 1; hs += T[i, 1] - T[i, 0]
        if r > 0: w += 1; gp += r
        else: gl -= r
        if r > best: best = r
        if E > pk: pk = E
        if 1 - E / pk > dd: dd = 1 - E / pk
    return n, w, E - 1.0, dd, gp, gl, hs / max(n, 1), best
