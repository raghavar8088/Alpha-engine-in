"""One account, several strategies: sizes from the account's value at that minute, open positions together never above the account when a trade is opened."""
import numpy as np
from numba import njit
from lib import FT
MAXK = 40; NS = 8                          # stats: 0 trades, 1 wins, 2 final value, 3 worst fall, 4 minutes held (sum), 5 skipped, 6 hours with a position, 7 largest open value / account
@njit(cache=True, nogil=True)
def account(L, off, ids, wts, rk, o, HL, HR, F, w0, w1, MKS, st, me, rows, cap, ref, cut):
    """L: trades of all members, off[i]:off[i+1] = rows of member i; ids / wts: members of this account by priority (-1 = none); rk[i]: risk size of member i (inf = none)."""
    K = 0
    while K < len(ids) and ids[K] >= 0: K += 1
    p = np.empty(K, np.int64); e = np.empty(K, np.int64); R = np.full(K, -1, np.int64); N = np.zeros(K); cj = np.zeros(K); Aj = np.zeros(K); Gj = np.zeros(K); Hj = np.zeros(K); pm = np.full(K, 1 << 60, np.int64); xm = np.full(K, 1 << 60, np.int64)
    for k in range(K): p[k] = off[ids[k]]; e[k] = off[ids[k] + 1]
    C = 1.0; A = 0.0; G = 0.0; H = 0.0; no = 0; peak = 1.0; dd = 0.0; n = w = sk = 0; held = 0.0; act = 0.0; mxr = 0.0; t = w0; im = 1; me[0] = 1.0; big = 1 << 60; kr = 0; lim = 1.0
    while im < len(MKS):
        te = MKS[im]
        for k in range(K):
            if R[k] >= 0:
                if xm[k] < te: te = xm[k]
                if pm[k] < te: te = pm[k]
        while True:                                                                 # new trades that find no free money are passed over without cutting the hours into pieces
            tn = te
            for k in range(K):
                if p[k] < e[k] and L[p[k], 0] < tn: tn = int(L[p[k], 0])
            if tn >= te: break
            if no == 0: te = tn; break
            eq = C + A * o[tn] - G * F[tn]; room = cap * eq - H * o[tn]; full = True
            for k in range(K):
                if p[k] < e[k] and int(L[p[k], 0]) == tn:
                    i = p[k]; z = 1.0
                    if rk[ids[k]] < 1e9 and L[i, 8] == L[i, 8]: z = min(1.0, rk[ids[k]] / max(L[i, 8], 1e-6))
                    want = wts[k] * z * eq; x = min(want, room)
                    if not (x < .2 * want or x < .01 * eq): full = False; break
            if not full: te = tn; break
            for k in range(K):
                while p[k] < e[k] and int(L[p[k], 0]) == tn: p[k] += 1; sk += 1
        if no > 0:
            m = t
            while m < te:
                if m % 60 == 0 and m + 60 <= te:
                    for b in range(m // 60, te // 60):                               # whole hours in one go
                        z = C - G * HR[b, 3]; x = z + A * HR[b, 2]; hi = HR[b, 0]; y = z + (A * HR[b, 1] if A > 0 else A * hi)
                        if x > peak: peak = x; lim = peak * (1 - dd)
                        if y < lim: dd = 1 - y / peak; lim = y
                        if H * hi > mxr * (z + A * hi): mxr = H * hi / max(z + A * hi, 1e-9)
                    act += te // 60 * 60 - m; m = te // 60 * 60; continue
                m2 = min(te, (m // 60 + 1) * 60); hf = HL[m, 0]; lf = HL[m, 1]
                for q in range(m + 1, m2): hf = max(hf, HL[q, 0]); lf = min(lf, HL[q, 1])
                hi = np.float64(hf); lo = np.float64(lf)
                z = C - G * F[m]; x = z + A * o[m]; y = z + (A * lo if A > 0 else A * hi)
                if x > peak: peak = x; lim = peak * (1 - dd)
                if y < lim: dd = 1 - y / peak; lim = y
                if H * hi > mxr * (z + A * hi): mxr = H * hi / max(z + A * hi, 1e-9)
                act += m2 - m; m = m2
        t = te
        for k in range(K):                                                          # closed at this minute's open by a signal or by time
            if R[k] >= 0 and xm[k] == t and (L[R[k], 7] == 3 or L[R[k], 7] == 4):
                C += N[k] * L[R[k], 5] - cj[k]; A -= Aj[k]; G -= Gj[k]; H -= Hj[k]; R[k] = -1; xm[k] = big; pm[k] = big; no -= 1
        if no == 0:
            A = 0.0; G = 0.0; H = 0.0
            if C > peak: peak = C; lim = peak * (1 - dd)
            if C < lim: dd = 1 - C / peak; lim = C
        if t == MKS[im]:
            me[im] = C + (A * o[t] - G * F[t] if no > 0 else 0.0); im += 1
            if im == len(MKS): break
            if me[im - 1] < cut * ref[im - 1]: st[0] = 0; st[4] = 0; me[len(MKS) - 1] = 1e-6; return kr      # already far behind the account it was copied from: dropped
        for k in range(K):                                                          # new trades, in the order of priority
            while p[k] < e[k] and int(L[p[k], 0]) == t:
                i = p[k]; p[k] += 1
                if R[k] >= 0: continue
                eq = C + A * o[t] - G * F[t]; room = cap * eq - H * o[t]; z = 1.0
                if rk[ids[k]] < 1e9 and L[i, 8] == L[i, 8]: z = min(1.0, rk[ids[k]] / max(L[i, 8], 1e-6))
                want = wts[k] * z * eq; x = min(want, room)
                if x < .2 * want or x < .01 * eq: sk += 1; continue
                sd = L[i, 2]; ep = L[i, 3]; N[k] = x; R[k] = i; xm[k] = int(L[i, 1]); pm[k] = int(L[i, 9]) if L[i, 9] >= 0 else big
                Aj[k] = x * sd / ep; Gj[k] = x * sd; Hj[k] = x / ep; cj[k] = -x * sd - x * FT + x * sd * F[t]; C += cj[k]; A += Aj[k]; G += Gj[k]; H += Hj[k]; no += 1; n += 1; held += L[i, 1] - L[i, 0]
                if L[i, 5] > 0: w += 1
                if kr < len(rows): rows[kr, 0] = i; rows[kr, 1] = k; rows[kr, 2] = x; rows[kr, 3] = eq; kr += 1
        for k in range(K):
            if R[k] >= 0 and pm[k] == t:                                              # part closed at the first target
                i = R[k]; f = L[i, 10]; sd = L[i, 2]; g = L[i, 11] / L[i, 3]; d = N[k] * f * (sd * (g - 1) - FT * g) + N[k] * f * sd
                C += d; cj[k] += d; z = f * Aj[k]; A -= z; Aj[k] -= z; z = f * Hj[k]; H -= z; Hj[k] -= z; pm[k] = big
            if R[k] >= 0 and xm[k] == t:                                              # stop, target or end of the data inside this minute
                C += N[k] * L[R[k], 5] - cj[k]; A -= Aj[k]; G -= Gj[k]; H -= Hj[k]; R[k] = -1; xm[k] = big; pm[k] = big; no -= 1
        if no == 0:
            A = 0.0; G = 0.0; H = 0.0
            if C > peak: peak = C; lim = peak * (1 - dd)
            if C < lim: dd = 1 - C / peak; lim = C
    st[0] = n; st[1] = w; st[2] = me[len(MKS) - 1]; st[3] = dd; st[4] = held; st[5] = sk; st[6] = act / 60; st[7] = mxr
    return kr
