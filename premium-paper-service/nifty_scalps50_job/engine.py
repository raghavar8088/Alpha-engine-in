"""The trade engine: one version = the signals of a strategy + 29 settings of the trade (G). Real 1-minute candles of the option that is bought, one position at a time, nothing held overnight.

PRICES   A signal is known at the close of minute m. Bought at the first real trade of minutes m+1 .. m+5 (its open) + half the bid-ask gap. Half gap: 0.2% of the price, at least Rs 0.15
         (Rs 0.35 for next week's contract), twice that from 09:15 to 09:20. Stop on the option's price: sold at the stop, or at the minute's open if that is lower, minus TWICE the half gap.
         Limit orders (option target, day's goal): filled at their own price, only in a minute in which the contract really traded, and only when that price goes Rs 0.05 beyond them. NIFTY stop, NIFTY target, exit signal, time: sold at the open of the next minute minus the half gap.
         In one minute the stop always comes first. Trailing and break-even look at closes of earlier minutes only.
CHARGES  Angel One's option charges of 2026 on every lot (one buy order, one sell order), also for the years when they were lower. 1 lot = 65."""
import math
import numpy as np
from numba import njit
from lib import J, NAN, atm
from sig1 import order

LOT, FIX, SR, BR = 65.0, 47.2, 1 - .001914534, 1 + .000444534              # one round trip: 47.20 fixed, 0.1915% of the sale, 0.0445% of the purchase
G = ("side", "strike", "next_exp", "stop", "target", "opt_stop", "opt_target", "trail_from", "trail_by", "cost_from", "cost_R", "hold", "signal", "no_profit", "time", "first", "last", "trades", "goal",
     "max_loss", "trend", "fallback", "fb_side", "again", "again_wait", "lots", "losers", "winners", "one_target")
NG = len(G); INF = 1e9
# stop / target: > 0 times the strategy's own distance, 0 none, < 0 fixed NIFTY points.  cost_R: 0 the strategy's own, -1 never, else after this many R.  lots: 0 the strategy's own, 1, 2


@njit(**J)
def net1(b, p): return LOT * (p * SR - b * BR) - FIX


@njit(**J)
def price_for(x, n, b):
    """the option price at which n lots bought at b bring x rupees after charges"""
    return ((x / n + FIX) / LOT + b * BR) / SR


@njit(**J)
def gap(p, u, nxt): return max(.35 if nxt else .15, .002 * p) * (2.0 if u < 5 else 1.0)


@njit(**J)
def trade(P, D, d, k, m, s, r, nxt, lots, ist, itg, itg2, ibe, xs, pabs, tabs, psf, ptf, psp, ptp, g, nx, day, lim, tx, L, X):
    """-> (filled, result in rupees, minute of the exit, sold at a target, money paid). L: a log [rows, 6] of the sales for the check, empty in the search. X: stress (1, 0 = none): factor on the bid-ask gap, minutes after the purchase in which no limit order is filled"""
    ref = D.Cf[d, m]; u = -1; nl = 0
    if lim > 0:                                                              # a resting buy order that was reached in minute xs of the caller: m is that minute
        u = m; o = P.px[r, u, 0] * .05; b = max(o, lim) + 2 * X[0] * gap(lim, u, nxt); ref = D.Cf[d, m]
    else:
        for q in range(m + 1, min(m + 5, 374) + 1):
            if P.real[r, q]: u = q; break
        if u < 0 or u >= tx: return False, 0.0, min(m + 5, 374), False, 0.0
        o = P.px[r, u, 0] * .05; b = o + X[0] * gap(o, u, nxt)
    st = -1.0; t1 = t2 = INF
    if pabs == pabs: st = pabs
    if psf == psf: st = max(st, b * (1 - psf))
    if psp == psp: st = max(st, b - psp)
    if g[5] > 0: st = max(st, b * (1 - g[5]))
    if g[19] > 0: st = max(st, price_for(-g[19] - day, lots, b))
    if tabs == tabs: t1 = tabs
    if ptf == ptf: t1 = min(t1, b * (1 + ptf))
    if ptp == ptp: t1 = min(t1, b + ptp)
    if g[6] > 0: t1 = min(t1, b * (1 + g[6]))
    if t1 < INF: t2 = b + 2 * (t1 - b); t1 = math.ceil(t1 * 20 - 1e-6) / 20; t2 = math.ceil(t2 * 20 - 1e-6) / 20
    goal = g[18]; pg = math.ceil(price_for(goal - day, lots, b) * 20 - 1e-6) / 20 if goal > 0 else INF
    end = tx if g[11] == 0 else min(tx, u + int(g[11])); best = b; nb = ref; o1 = True; o2 = lots == 2; net = 0.0; pts = 0.0; hit = False; q = u
    if lim > 0:
        if st > 0 and P.px[r, u, 3] * .05 <= st:
            p = max(st - 2 * X[0] * gap(st, u, nxt), 0.0)
            for z in range(lots):
                if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = 1; L[nl, 3] = u; L[nl, 4] = b; nl += 1
            return True, lots * net1(b, p), u, False, lots * LOT * b
        best = max(b, P.px[r, u, 3] * .05); nb = max(nb, D.H[d, u]) if s > 0 else min(nb, D.L[d, u]); q = u + 1
    while True:
        o, h, l, c = P.px[r, q, 0] * .05, P.px[r, q, 1] * .05, P.px[r, q, 2] * .05, P.px[r, q, 3] * .05; lv = st; early = lots == 2 and not o1; real = P.real[r, q] > 0 and q >= u + X[1]
        if g[7] > 0 and best >= b * (1 + g[7]): lv = max(lv, best * (1 - g[8]))
        if g[9] > 0 and best >= b * (1 + g[9]): lv = max(lv, b)
        if lv > 0 and l <= lv:                                               # 1 the option's stop
            p = max(min(o, lv) - 2 * X[0] * gap(lv, q, nxt), 0.0); n = int(o1) + int(o2); net += n * net1(b, p); hit = False
            for z in range(n):
                if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = 1; L[nl, 3] = u; L[nl, 4] = b; nl += 1
            break
        d1 = d2 = False; why = 0
        if ist == ist:                                                       # 2 NIFTY's stop
            x = ref if ibe > 0 and s * (nb - ref) >= ibe * abs(ref - ist) else ist
            if (D.L[d, q] <= x) if s > 0 else (D.H[d, q] >= x): d1 = d2 = True; why = 2
        if not d1:
            for z in range(2):                                               # 3 limit orders: the day's goal for everything held, the target of each lot
                n = int(o1) + int(o2)
                if n == 0: break
                t = t1 if o1 else t2
                if pg <= t:
                    if real and h >= pg + .05 - 1e-9:
                        p = pg; net += n * net1(b, p); o1 = o2 = False; hit = True
                        for y in range(n):
                            if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = 3; L[nl, 3] = u; L[nl, 4] = b; nl += 1
                    break
                if t < INF and real and h >= t + .05 - 1e-9:
                    p = t; net += net1(b, p); pts += p - b; hit = True
                    if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = 4; L[nl, 3] = u; L[nl, 4] = b; nl += 1
                    if o1: o1 = False
                    else: o2 = False
                    if goal > 0 and o2: pg = math.ceil(price_for(goal - day - net, 1, b) * 20 - 1e-6) / 20
                else: break
            if not (o1 or o2): break
            if o1 and itg == itg and ((D.H[d, q] >= itg) if s > 0 else (D.L[d, q] <= itg)): d1 = True; why = 5
            if o2 and itg2 == itg2 and ((D.H[d, q] >= itg2) if s > 0 else (D.L[d, q] <= itg2)): d2 = True; why = 5
            w = 0
            if g[12] > 0 and q >= xs: w = 6                                  # 4 the strategy's exit signal
            elif g[13] > 0 and q >= m + g[13] and pts + (int(o1) + int(o2)) * (c - b) <= 1e-6: w = 7      # 5 not in profit after so many minutes
            elif early and o2 and nx.shape[0] == 2 and nx[0 if s > 0 else 1, k, q]: w = 8
            elif q + 1 >= end: w = 9                                         # 6 time
            if w:
                if o1 and not d1: d1 = True; why = w
                if o2 and not d2: d2 = True; why = w
        if (o1 and d1) or (o2 and d2):                                       # sold at the open of the next minute
            y = P.px[r, q + 1, 0] * .05 if q < 374 else c; p = max(y - X[0] * gap(y, min(q + 1, 374), nxt), 0.0)
            if o1 and d1:
                net += net1(b, p); pts += p - b; o1 = False; hit = why == 5
                if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = why; L[nl, 3] = u; L[nl, 4] = b; nl += 1
                if o2 and goal > 0: pg = math.ceil(price_for(goal - day - net, 1, b) * 20 - 1e-6) / 20
            if o2 and d2:
                net += net1(b, p); pts += p - b; o2 = False; hit = why == 5
                if nl < len(L): L[nl, 0] = q; L[nl, 1] = p; L[nl, 2] = why; L[nl, 3] = u; L[nl, 4] = b; nl += 1
            if not (o1 or o2): break
        best = max(best, c); nb = max(nb, D.H[d, q]) if s > 0 else min(nb, D.L[d, q]); q += 1
    return True, net, q, hit, lots * LOT * b


@njit(**J)
def prep(E, n, d0, nd, ptr):
    """the signals of each day in the order of their minutes; ptr[k]: the first one of day k"""
    a = 0
    for k in range(nd):
        ptr[k] = a; b = a
        while b < n and E.i[b, 0] == d0 + k: b += 1
        order(E, a, b); a = b
    ptr[nd] = a


@njit(**J)
def with_trend(D, d, m, s, how):
    """is the trade on the side of the day's open (1), yesterday's close (2) or the VWAP (3)? 0: does not matter"""
    return how == 0 or s * (D.Cf[d, m] - (D.open[d] if how == 1 else D.dC[d - 1] if how == 2 else D.vw[d, m])) > 0


@njit(**J)
def side_by(D, d, m, how, s):
    """the side of a trade that the strategy did not signal"""
    c = D.Cf[d, m]
    if how == 1: return s
    if how == 2: return -s
    x = c - (D.vw[d, m] if how == 3 else D.Cf[d, max(m - 5, 0)] if how == 4 else D.Cf[d, max(m - 15, 0)] if how == 5 else D.open[d])
    if how == 7: x = -x                                                      # 6 the day's direction, 7 against it
    return 1 if x > 0 else -1


@njit(**J)
def run(E, ptr, g, P, D, d0, nd, nx, out, st, LOG, X):
    """one version: out[k] the rupees of day k; st: trades, winning trades, rupees won, rupees lost, most money paid, exits at a target. LOG [rows, 12]: every sale, for the check"""
    st[:] = 0; tx = int(g[14]); ng = 0; S = np.empty((2, 6))
    for k in range(nd):
        d = d0 + k; day = 0.0; e, b = ptr[k], ptr[k + 1]; free = 0; nt = nl = nw = 0; again = 999; fb = int(g[21]); ls = 0; first = int(g[15]); last = min(int(g[16]), 373)
        a0 = a1 = a2 = NAN; q0 = q1 = q2 = q3 = NAN; two = False             # distances of the last trade, for a second try
        nxt = g[2] > 0 and P.exp[k] > 0 and P.rown[k] >= 0
        while True:
            while e < b:                                                     # the next signal that may be taken
                m = E.i[e, 1]; s = E.i[e, 2]
                if m < free or m < first or (g[0] != 0 and s != g[0]): e += 1; continue
                if not with_trend(D, d, m, s, g[20]): e += 1; continue
                break
            me = 999; be = -1; kind = 0; rests = e < b and E.i[e, 6] > 0
            if e < b and not rests: me = E.i[e, 1]; be = e
            elif rests:                                                      # buy orders resting above the price: the first of the waiting ones that is reached, me = the minute in which it is reached
                for y in range(e, b):
                    if E.i[y, 1] >= me or E.i[y, 1] > last: break
                    if (g[0] != 0 and E.i[y, 2] != g[0]) or not with_trend(D, d, E.i[y, 1], E.i[y, 2], g[20]): continue
                    r = P.row[k] + (0 if E.i[y, 2] > 0 else P.nK[k]) + (E.i[y, 3] - P.k0[k]) // 50
                    for q in range(E.i[y, 1] + 1, min(E.i[y, 6], tx)):
                        if P.real[r, q] and P.px[r, q, 1] * .05 >= E.f[y, 6]:
                            if q < me: me = q; be = y
                            break
            m = me                                                           # what comes first in time: the signal (or the filled order), a second try, the fallback
            if again < m and again <= last: m = again; kind = 1
            if fb > 0 and nt == 0 and fb >= free and fb < m and fb <= last: m = fb; kind = 2
            if m == 999 or (m > last and not (kind == 0 and rests)): break
            lim = 0.0; ibe = 0.0; xs = 999; pa = ta = pf = tf = pp = tp = NAN; ist = itg = itg2 = NAN; K = 0; c = D.Cf[d, m]; own = kind == 0
            if own:
                s = E.i[be, 2]; f = E.f[be]; K = E.i[be, 3]; xs = E.i[be, 4]; two = E.i[be, 5] == 1; ibe = f[5] if f[5] == f[5] else 0.0; a0, a1, a2 = abs(c - f[0]), abs(f[1] - c), abs(f[2] - c)
                if not rests and (s * (c - f[0]) <= 0 or s * (f[1] - c) <= 0): e += 1; continue
                q0, q1 = 1 - f[3] / f[7], f[4] / f[7] - 1; q2, q3 = f[8], f[9]
                if rests: lim = f[6]; xs = max(xs, m + 1)                    # closed under its line before the order was filled: sold at the first check
                if g[3] > 0:
                    if f[3] == f[3]: pa = f[7] - (f[7] - f[3]) * g[3]
                    pp = q2 * g[3]
                if g[4] > 0:
                    if f[4] == f[4]: ta = f[7] + (f[4] - f[7]) * g[4]
                    tp = q3 * g[4]
            else:
                s = side_by(D, d, m, int(g[23]) if kind == 1 else int(g[22]), ls)
                if kind == 2: a0, a1, a2 = 20.0, 40.0, 80.0; fb = 0; two = False
                else: again = 999
                if g[0] != 0 and s != g[0]: free = max(free, m + 1); continue
                if g[3] > 0: pf = q0 * g[3]; pp = q2 * g[3]
                if g[4] > 0: tf = q1 * g[4]; tp = q3 * g[4]
            ist = c - s * a0 * g[3] if g[3] > 0 else c + s * g[3] if g[3] < 0 else NAN
            itg = c + s * a1 * g[4] if g[4] > 0 else c - s * g[4] if g[4] < 0 else NAN
            lots = int(g[25]) if g[25] > 0 else 2 if two else 1
            if lots == 2: itg2 = (c + s * a2 * g[4] if two or a2 == a2 else c + s * 2 * a1 * g[4]) if g[4] > 0 else c - 2 * s * g[4] if g[4] < 0 else NAN
            if g[10] != 0: ibe = max(g[10], 0.0)
            if not c == c: free = m + 1; continue
            if own and K > 0 and g[1] == 0: slot = False
            else: K = atm(c) + int(s * 50 * g[1]); slot = nxt
            j = (K - P.k0[k]) // 50
            if j < 0 or j >= P.nK[k]: free = m + 1; continue
            r = (P.rown[k] if slot else P.row[k]) + (0 if s > 0 else P.nK[k]) + j
            ok, x, q, hit, paid = trade(P, D, d, k, m, s, r, slot, lots, ist, itg, itg2, ibe, xs, pa, ta, pf, tf, pp, tp, g, nx, day, lim, tx, S[:lots if len(LOG) else 0], X)
            free = max(q, m + 1) if not ok else q
            if not ok: continue
            if len(LOG):
                for z in range(lots): LOG[ng, 0] = k; LOG[ng, 1] = m; LOG[ng, 2] = s; LOG[ng, 3] = K; LOG[ng, 4] = kind; LOG[ng, 5:10] = S[z, :5]; LOG[ng, 10] = x; LOG[ng, 11] = r; ng += 1
            day += x; nt += 1; ls = s; st[0] += 1; st[4] = max(st[4], paid); st[5] += hit
            if x > 0: nw += 1; st[1] += 1; st[2] += x
            else: nl += 1; st[3] -= x
            if nt >= g[17] or (g[18] > 0 and day >= g[18] - .001) or (g[19] > 0 and day <= -g[19] + .001) or (g[26] > 0 and nl >= g[26]) or (g[27] > 0 and nw >= g[27]) or (g[28] > 0 and hit): break
            again = max(q + int(g[24]), m + 1) if g[23] > 0 and day <= 0 else 999
        out[k] = day
    return ng


@njit(**J)
def block(E, n, GG, P, D, d0, nd, nx, out, st, X):
    """all versions of one set of signals"""
    ptr = np.empty(nd + 1, np.int64); prep(E, n, d0, nd, ptr); LOG = np.empty((0, 12))
    for v in range(len(GG)): run(E, ptr, GG[v], P, D, d0, nd, nx, out[v], st[v], LOG, X)


@njit(**J)
def measure(out, yr, mo, ny, nm, M):
    """from the days' results: 0 net, 1 days won, 2 days lost, 3 largest fall, 4 worst day, 5 best day, 6 months won, 7 .. 7+ny net of each year, then days won in each year"""
    mm = np.empty(nm)
    for v in range(len(out)):
        x = out[v]; r = M[v]; r[:] = 0; mm[:] = 0; eq = pk = 0.0
        for k in range(len(x)):
            z = float(x[k]); eq += z; pk = max(pk, eq); r[3] = max(r[3], pk - eq); r[4] = min(r[4], z); r[5] = max(r[5], z); mm[mo[k]] += z; r[7 + yr[k]] += z
            if z > 0: r[1] += 1; r[7 + ny + yr[k]] += 1
            elif z < 0: r[2] += 1
        r[0] = eq
        for q in range(nm): r[6] += mm[q] > 0
