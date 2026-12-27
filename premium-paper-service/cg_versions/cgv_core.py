"""Crypto, Gold and Equity intraday: the optimized versions. One engine for the two-year test and for the paper trading (27 Dec 2026, the owner's order).

A version takes its original's own signals and changes only which of them it takes, at what price it enters and how it leaves (FILTERS, ENTRIES, EXITS).
Distances are in R, the distance from the original's entry to its stop; times in H, the original's usual time in a trade. Prices are candles (one minute for crypto
and gold, five minutes for shares): when one candle touches the stop and the target, the stop counts. Nothing here can place an order."""
import numpy as np
try:
    from numba import njit; NUMBA = True
except ImportError:                                                            # the server's paper job: the same lines, plain Python
    NUMBA = False
    def njit(*a, **k): return a[0] if a and callable(a[0]) else (lambda f: f)
NONE = 99.
WHY = ("as the original", "stop", "target", "trailing stop", "back at the entry price", "time limit", "longest hold", "open")
OWN, STOP, TARGET, TRAIL, EVEN, TIME, LONG, OPEN = range(8)
ENTRIES = (0., -.3, -.6, .3)                 # 0: at the original's price; minus: waits for a price this many R better; plus: waits until it has gone this many R its way
#         BTC    ETH    gold   share   option
FEE = (.00059, .00059, .000118, 0., 0.)      # a side, on the value (shares: order_fee; options: the original's own charge)
SLIP = (.0002, .0002, 0., .0002, 0.)         # a side, on the price (options: the quotes hold it)
SLIP_USD = (0., 0., .10, 0., 0.)             # a side, in the price's own money


def exits():
    """(stop, target, trailing starts at, gives back this share, break-even after, hours in H, the original's own exit kept)"""
    out = []
    for keep in (1, 0):
        for s in (NONE, .5, 1., 1.5, 2.5):
            for g in (NONE, 1., 1.75, 3., 5.):
                out += [(s, g, NONE, 0., NONE, m, keep) for m in (NONE, .5, 1., 2.)]
        for s in (1., 2.):
            for a in (.75, 1.5, 3.):
                out += [(s, NONE, a, b, NONE, NONE, keep) for b in (.35, .6)]
        for s in (.75, 1., 1.5):
            out += [(s, g, NONE, 0., s, NONE, keep) for g in (NONE, 2.5)]
    return np.array(out, "f8")


# what a filter reads of a signal, all known before the entry (features): minute of the day in India, side, with today's direction 1 / against it -1, with the
# five-day direction 1 / against -1, last hours busier than usual 1 / quieter -1, Saturday or Sunday 1 / not -1; and the number of the signal that day
def filters(share: bool):
    base = (0, 1440, 0, 0, 0, 0, 0, 999); one = []
    for a, b in (((570, 1440), (615, 1440), (675, 1440), (0, 690), (0, 780), (0, 870), (615, 870)) if share else ((330, 810), (810, 1110), (1110, 1440), (0, 330), (750, 1410), (330, 1110))):
        one.append(((0, a), (1, b)))
    for c in (2, 3, 4, 5) + (() if share else (6,)):
        one += [((c, 1),), ((c, -1),)]
    one += [((7, v),) for v in ((2, 4, 8) if share else (1, 2, 4))]
    def put(f, x):
        f = list(f)
        for c, v in x: f[c] = v
        return tuple(f)
    return np.array([base] + [put(base, x) for x in one] + [put(put(base, x), y) for i, x in enumerate(one) for y in one[i + 1:] if x[0][0] != y[0][0] and not (x[0][0] == 0 and y[0][0] == 1)], "i4")


EXITS, FILTERS = exits(), (filters(False), filters(True))


@njit(cache=True)
def leave(T, O, H, L, C, a, z, side, e, R, s, g, ta, tb, be, tmax, slip, st):
    """Candles a..z-1 after an entry at `e`. st: [best so far in R] (kept between passes of the paper job). Returns (candle or -1, reason, price)."""
    pk = st[0]
    ps = e - side * s * R; pg = e + side * g * R
    for k in range(a, z):
        if T[k] >= tmax: st[0] = pk; return k, TIME, O[k] * (1 - side * slip)
        o, w, b = (O[k], L[k], H[k]) if side > 0 else (O[k], H[k], L[k])                       # worst and best price of the candle
        lv = -1e18 * side; why = OWN
        if s < NONE: lv = ps; why = STOP
        if be < NONE and pk >= be and (e - lv) * side > 0: lv = e; why = EVEN
        if ta < NONE and pk >= ta:
            q = e + side * pk * (1 - tb) * R
            if (q - lv) * side > 0: lv = q; why = TRAIL
        if why != OWN and (w - lv) * side <= 0:
            px = o if (o - lv) * side < 0 else lv; st[0] = pk; return k, why, px * (1 - side * slip)
        if g < NONE and (b - pg) * side >= 0:
            px = o if (o - pg) * side > 0 else pg; st[0] = pk; return k, TARGET, px
        v = (b - e) * side / R
        if v > pk: pk = v
    st[0] = pk
    return -1, OPEN, 0.


@njit(cache=True)
def at_once(o, h, l, c, side, px, R, s, j, whole):
    """The candle an order is filled in: is the version's stop already hit there? `whole`: the entry was the candle's opening price (then leave() reads it). A waiting
    order counts the candle's worst price, the original's own entry inside a candle its close."""
    if whole or s >= NONE: return False
    w = (l if side > 0 else h) if j != 0 else c
    return (w - (px - side * s * R)) * side <= 0


@njit(cache=True)
def enter(T, O, H, L, a, z, side, e, R, j, tmax, slip):
    """When and where entry `j` is filled, looking at candles a..z-1: (candle, price, -1 given up / 0 waits / 1 filled)."""
    if j == 0.: return a, e, 1
    p = e + side * j * R
    for k in range(a, z):
        if T[k] >= tmax: return k, 0., -1
        if j < 0:
            if (L[k] - p) * side < 0 if side > 0 else (H[k] - p) * side < 0:
                q = min(O[k], p) if side > 0 else max(O[k], p)
                return (k, q, 1) if q > .25 * e else (k, 0., -1)              # an option position that has fallen this far at once is not bought
        elif (H[k] >= p if side > 0 else L[k] <= p): return k, (max(O[k], p) if side > 0 else min(O[k], p)) * (1 + side * slip), 1
    return z, 0., 0


@njit(cache=True)
def features(T, O, H, L, C, lo, i, t, side, out, share):
    """out[0..5] of a signal at time t whose first candle is i (candles lo..i-1 are over)."""
    loc = t + 19800; out[0] = loc % 86400 // 60; out[1] = side; day = loc // 86400; k = i - 1; o = 0.; s = 0.; n = 0; hh = -1e18; ll = 1e18; w = 86400 if share else 14400
    while k >= lo and (T[k] + 19800) // 86400 == day: s += C[k]; n += 1; o = O[k]; k -= 1
    c = C[i - 1] if i > lo else 0.; u = 1 if n and c > o and c > s / n else -1 if n and c < o and c < s / n else 0; out[2] = u * side
    m = 0; s = 0.; back = 7 * 86400 if share else 5 * 86400; k = i - 1; stp = 1 if share else 15
    while k >= lo and T[k] > t - back: s += C[k]; m += 1; k -= stp
    v = 1 if m and c > s / m else -1 if m else 0; out[3] = v * side
    k = i - 1; a = 0.; na = 0; b = 0.; nb = 0; near = 3600 * (1 if share else 4); q = 0
    while k >= lo and T[k] > t - back:                                          # the candles' size of the last hours against the same number of days
        r = (H[k] - L[k]) / C[k]
        if T[k] > t - near: a += r; na += 1
        b += r; nb += 1; k -= 1 if T[k] > t - near else stp
    out[4] = 1 if na and nb and a / na > b / nb else -1; wd = (day + 3) % 7; out[5] = 1 if wd >= 5 else -1


def order_fee(val, sell):
    """Angel One's charges on one intraday share order, in rupees."""
    br = np.minimum(20., val * .0025); ex = val * .0000297; se = val * 1e-6
    return br + np.where(sell, val * .00025, val * .00003) + ex + 2 * se + .18 * (br + ex + 2 * se)


@njit(cache=True)
def version(ids, T, O, H, L, C, F, a, own, hi, R, h, last, start, side, e, xp, net, t0, t1, slp, fee, wait, j, w, keep, one, cap, day, ended, out, why, who, wait_, busy):
    """one version's trades: out[k] = entry time, exit time (-1 open), entry, exit, result a unit of its price; why, who: its reason and its signal; wait_: 1 where the
    order still waits. ended: the signal's prices are over for good (an option that has settled); busy: when the trade before these signals was over"""
    c = 0; cd = -1; nd = 0; st = np.zeros(1)
    for q_ in range(len(ids)):
        i = ids[q_]
        if day[i] != cd: cd = day[i]; nd = 0
        if nd >= cap or (one and not keep and busy > t0[i]): continue
        whole = start[i] == a[i]; k, px, ok = enter(T, O, H, L, start[i], hi[i], side[i], e[i], R[i], ENTRIES[j], t0[i] + max(h[i] * .5, wait), slp[i])
        if ok < 1:
            if ok == 0 and not ended[i]: wait_[q_] = 1
            continue
        s0 = start[i] if j == 0 else k + 1; z = min(own[i], hi[i]) if keep else hi[i]
        if (keep and j > 0 and k >= own[i]) or s0 > hi[i]: continue
        f1 = a[i] if j == 0 else k; f0 = F[max((k if j else start[i]) - 1, 0)]; tm = min((1 << 60) if keep else last[i], t0[i] + w[5] * h[i] if w[5] < NONE else 1e18); st[0] = 0.; ti = t0[i] if j == 0 else T[k]
        if f1 < z and at_once(O[f1], H[f1], L[f1], C[f1], side[i], px, R[i], w[0], ENTRIES[j], j == 0 and whole): x = f1; y = STOP; p = (px - side[i] * w[0] * R[i]) * (1 - side[i] * slp[i])
        else: x, y, p = leave(T, O, H, L, C, s0, z, side[i], px, R[i], w[0], w[1], w[2], w[3], w[4], tm, slp[i], st)
        opn = False
        if x < 0:
            if keep and t1[i] >= 0: x = z; p = xp[i]; te = t1[i]; y = OWN
            else: x = hi[i] - 1; p = C[x] * (1 - side[i] * slp[i]); te = T[x] + 60; opn = not ended[i]; y = OPEN if opn else LONG
        else: te = max(T[x], ti)
        if y == TIME and not keep and te >= last[i]: y = LONG
        r = net[i] / e[i] if y == OWN and j == 0 else side[i] * (p - px) / px - fee[i] - side[i] * (F[min(x, hi[i] - 1)] - f0)
        nd += 1; busy = te if not opn else 1 << 60; out[c, 0] = ti; out[c, 1] = -1 if opn else max(te, ti); out[c, 2] = px; out[c, 3] = p; out[c, 4] = r; why[c] = y; who[c] = i; c += 1
    return c


@njit(cache=True)
def cost(v, s):                                                                # Angel One, one order
    b = min(20., v * .0025); x = v * .0000297; y = v * 1e-6; return b + (v * .00025 if s else v * .00003) + x + 2 * y + .18 * (b + x + 2 * y)
@njit(cache=True)
def walk(n, out, sd, w, risk, dist, lev, step, cap, usd, val, share, mult, qty, pnl, over, skip, live):
    """val: rupees of one unit at its entry price 1.0 (options: a contract's part of a bitcoin). usd[k]: rupees a dollar that day.
    live: trades running before the first one here [over at, result, money it holds]. Rs 10 crore is the most a position may be worth: more would not fill at these prices"""
    cash = cap; ln = len(live); lt = np.zeros(n + ln); lp = np.zeros(n + ln); lm = np.zeros(n + ln)
    for m in range(ln): lt[m] = live[m, 0]; lp[m] = live[m, 1]; lm[m] = live[m, 2]
    for k in range(n):
        t = out[k, 0]; q = 0; used = 0.
        for m in range(ln):
            if lt[m] <= t: cash += lp[m]
            else: lt[q] = lt[m]; lp[q] = lp[m]; lm[q] = lm[m]; used += lm[m]; q += 1
        ln = q
        if cash <= 1.: skip[k] = 1; qty[k] = 0; continue
        one = out[k, 2] * usd[k] * val; free = max(cash - used, 0.); want = (w[k] * cash) if w[k] > 0 else min(risk[k] * cash / dist[k], lev[k] * cash); want = min(want, 1e8)
        L_ = lev[k] if share == 0 else mult; z = np.floor(min(want, free * L_) / one / step + 1e-9) * step
        if z <= 0: z = max(np.floor(min(want, cash * L_) / one / step + 1e-9) * step, step); over[k] = 1
        v = z * one
        if share: g = sd[k] * (out[k, 3] - out[k, 2]) * z; s = sd[k] < 0; p = g - cost(v, s) - cost(z * out[k, 3], not s)
        else: p = max(out[k, 4] * v, -max(v / L_, v / lev[k]) if share == 0 else -1e18)
        qty[k] = z; pnl[k] = np.floor(p + .5); lt[ln] = out[k, 1] if out[k, 1] >= 0 else 1e18; lp[ln] = pnl[k]; lm[ln] = v / L_; ln += 1
    left = np.zeros((ln, 3))
    for m in range(ln): left[m, 0] = lt[m]; left[m, 1] = lp[m]; left[m, 2] = lm[m]
    return cash, left, ln                                                      # the money, and the trades still running after the last one here


def kind(mkt):
    """a market's place in FEE and SLIP"""
    return 4 if mkt.endswith("_OPT") else 0 if mkt.startswith("BTC") else 1 if mkt.startswith("ETH") else 2 if mkt.startswith("XAU") else 3


def fits(x, f):
    """which signals (their features, one row each) a filter lets through"""
    m = (x[:, 0] >= f[0]) & (x[:, 0] < f[1])
    for c in range(2, 7):
        if f[c]: m = m & (x[:, c - 1] == f[c])
    return m


# -- the same three readings of the candles without numba (the server's paper job): whole stretches at once; test_cgv.py holds them to the lines above --------
def _leave(T, O, H, L, C, a, z, side, e, R, s, g, ta, tb, be, tmax, slip, st):
    pk0, n = st[0], 512
    while a < z:
        b_ = min(a + n, z); n *= 4; o = O[a:b_].astype("f8"); w, b = (L, H) if side > 0 else (H, L); w, b = w[a:b_].astype("f8"), b[a:b_].astype("f8")
        up = np.maximum.accumulate(np.concatenate(([pk0], (b - e) * side / R))); pk = up[:-1]; lv = np.full(b_ - a, e - side * s * R if s < NONE else -1e18 * side); why = np.full(b_ - a, STOP if s < NONE else OWN)
        if be < NONE: m = (pk >= be) & ((e - lv) * side > 0); lv = np.where(m, e, lv); why = np.where(m, EVEN, why)
        if ta < NONE: q = e + side * pk * (1 - tb) * R; m = (pk >= ta) & ((q - lv) * side > 0); lv = np.where(m, q, lv); why = np.where(m, TRAIL, why)
        late = T[a:b_] >= tmax; hit = (why != OWN) & ((w - lv) * side <= 0); pg = e + side * g * R; won = (b - pg) * side >= 0 if g < NONE else np.zeros(b_ - a, bool); any_ = late | hit | won
        if any_.any():
            k = int(any_.argmax()); st[0] = pk[k]
            if late[k]: return a + k, TIME, o[k] * (1 - side * slip)
            if hit[k]: return a + k, int(why[k]), (o[k] if (o[k] - lv[k]) * side < 0 else lv[k]) * (1 - side * slip)
            return a + k, TARGET, o[k] if (o[k] - pg) * side > 0 else pg
        pk0 = up[-1]; a = b_
    st[0] = pk0
    return -1, OPEN, 0.


def _enter(T, O, H, L, a, z, side, e, R, j, tmax, slip):
    if j == 0.: return a, e, 1
    p = e + side * j * R; z_ = a + int(np.searchsorted(T[a:z], tmax)) if a < z else z
    m = ((L[a:z_] < p) if side > 0 else (H[a:z_] > p)) if j < 0 else ((H[a:z_] >= p) if side > 0 else (L[a:z_] <= p))
    if m.any():
        k = a + int(m.argmax()); o = float(O[k])
        q = min(o, p) if side > 0 else max(o, p)
        if j < 0 and q <= .25 * e: return k, 0., -1
        return (k, q, 1) if j < 0 else (k, (max(o, p) if side > 0 else min(o, p)) * (1 + side * slip), 1)
    return (z_, 0., -1) if z_ < z else (z, 0., 0)


def _features(T, O, H, L, C, lo, i, t, side, out, share):
    loc = t + 19800; day = loc // 86400; out[0] = loc % 86400 // 60; out[1] = side; w = 86400 * 7 if share else 5 * 86400; a = lo + int(np.searchsorted(T[lo:i], day * 86400 - 19800)); f = lambda x: x.astype("f8"); c = float(C[i - 1]) if i > lo else 0.
    n = i - a; o = float(O[a]) if n else 0.; s = float(f(C[a:i]).sum()); out[2] = (1 if n and c > o and c > s / n else -1 if n and c < o and c < s / n else 0) * side
    stp = 1 if share else 15; b0 = lo + int(np.searchsorted(T[lo:i], t - w, "right")); q = np.arange(i - 1, b0 - 1, -stp); m = len(q); out[3] = (1 if m and c > float(f(C[q]).sum()) / m else -1 if m else 0) * side
    n0 = max(lo + int(np.searchsorted(T[lo:i], t - 3600 * (1 if share else 4), "right")), b0); near = np.arange(i - 1, n0 - 1, -1); far = np.arange(n0 - 1, b0 - 1, -stp); r = lambda k: float((((H[k] - L[k]) / C[k]).astype("f8")).sum()); ra, rb = r(near), r(far); nb = len(near) + len(far)
    out[4] = 1 if len(near) and nb and ra / len(near) > (ra + rb) / nb else -1; out[5] = 1 if (day + 3) % 7 >= 5 else -1


if not NUMBA: leave, enter, features = _leave, _enter, _features
