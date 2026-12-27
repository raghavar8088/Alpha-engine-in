"""Options & F&O, the optimized versions: one engine for the two-year test and for the paper trading (27 Dec 2026, the owner's order).

A version takes its original's own signals - same minute, same call or put - and changes only which signals it takes, the strike, and how it leaves
(rules: EXITS, FILTERS, SHIFTS). Prices are looked at once a minute. A position is worth `r` = what closing it at that minute's quote brings, as a share of
the premium; the first minute that breaks a level closes it, at that minute's own quote. Nothing here can place an order: it reads quotes and signals."""
from __future__ import annotations

import math

import numpy as np

CLOSE, LAST, NONE = 365, 375, 9.0             # minutes after 09:15: out by 15:20; the session's last quote; "no such level"
SHIFTS = (-2, -1, 0, 1, 2)                    # strike: steps out of the money (minus: into it); a step is 50 points on Nifty, 100 on Bank Nifty
STEP, LOT = (50, 100), (65, 30)               # Nifty, Bank Nifty
WHY = ("as the original", "stop", "target", "trailing stop", "back at the entry price", "time limit", "day end", "open")
OWN, STOP, TARGET, TRAIL, EVEN, TIME, DAYEND, OPEN = range(8)


def exits() -> np.ndarray:
    """(stop, target, trailing starts at, gives back this share, break-even after, minutes, the original's own exit kept)"""
    out = []
    for keep in (1, 0):
        for s in (NONE, .15, .25, .35, .50):
            for g in (NONE, .20, .40, .75, 1.25):
                out += [(s, g, NONE, 0., NONE, m, keep) for m in (999, 30, 60, 120)]
        for s in (.25, .40):
            for a in (.20, .35, .60):
                out += [(s, NONE, a, b, NONE, 999, keep) for b in (.35, .55)]
        for s in (.20, .30, .40):
            out += [(s, g, NONE, 0., s, 999, keep) for g in (NONE, 1.0)]
    return np.array(out, "f4")


def filters() -> np.ndarray:
    """(from this minute, before this minute, calls 1 / puts -1, with the index's direction 1 / against it -1, only contracts expiring today 1 / none of
    them -1, most signals a day)"""
    base = (0, 999, 0, 0, 0, 99)
    one = [((0, a), (1, b)) for a, b in ((15, 999), (45, 999), (105, 999), (0, 105), (0, 195), (0, 285), (45, 285))]
    one += [((c, v),) for c in (2, 3, 4) for v in (1, -1)] + [((5, v),) for v in (1, 2, 3)]

    def put(f, x):
        f = list(f)
        for c, v in x:
            f[c] = v
        return tuple(f)
    return np.array([base] + [put(base, x) for x in one] + [put(put(base, x), y) for i, x in enumerate(one) for y in one[i + 1:] if x[0][0] != y[0][0]], "i4")


EXITS, FILTERS = exits(), filters()


def fees(buy, sell, qty, orders=2):
    """Angel One's charges on one option bought and sold, in rupees (rates from 1 Apr 2026)."""
    bt, sv = buy * qty, sell * qty
    brk, ex, sebi = 20.0 * orders, (bt + sv) * .0003503, (bt + sv) * 1e-6
    return brk + sv * .0015 + ex + sebi + bt * .00003 + .18 * (brk + ex + sebi)


def ffill(a: np.ndarray) -> np.ndarray:
    ix = np.where(np.isfinite(a), np.arange(a.shape[1]), 0)
    np.maximum.accumulate(ix, axis=1, out=ix)
    return np.take_along_axis(a, ix, 1)


def leave(r, start, end, E, now):
    """r [n, T]: the position's worth at each minute; the first minute looked at is `start`, the last it may reach `end` (its original's exit, 15:20).
    Returns (minute it leaves, reason); OPEN with minute `now` when neither has happened by `now`."""
    n, T = r.shape
    s, g, ta, tb, be = (E[:, i] for i in range(5))
    lim = np.minimum(end, start + E[:, 5].astype(int) - 1)
    timed = lim < end
    x, why, pk = np.full(n, -1), np.full(n, OWN), np.zeros(n)
    stop = np.minimum(lim, now)
    for k in range(int(start.min()) if n else 0, int(stop.max()) + 1 if n else 0):
        v = r[:, k]
        on = (x < 0) & (k >= start) & (k <= stop) & np.isfinite(v)
        if not on.any():
            continue
        pk = np.where(on & (v > pk), v, pk)
        hs, hg = (s < NONE) & (v <= -s), (g < NONE) & (v >= g)
        ht, hb = (ta < NONE) & (pk >= ta) & (v <= pk * (1 - tb)), (be < NONE) & (pk >= be) & (v <= 0)
        hit = on & (hs | hg | ht | hb)
        if hit.any():
            x[hit] = k
            why[hit] = np.select([hs, hb, ht, hg], [STOP, EVEN, TRAIL, TARGET])[hit]
    late = x < 0
    x = np.where(late, stop, x)
    why = np.where(late, np.where(lim > now, OPEN, np.where(timed, TIME, OWN)), why)
    return x, why


class Quotes:
    """One session's prices: `sell[row, minute]` what selling a contract brings, `buy[row, minute]` what buying it costs, both after the gap (nan: no quote);
    `spot[u, minute]` the index (nan before the first); `now`: the last minute there is."""

    def __init__(self, sell, buy, spot, now=LAST):
        self.sell, self.buy, self.now = sell, buy, now
        self.spot = ffill(spot)
        self.avg = np.cumsum(np.nan_to_num(self.spot), 1) / np.maximum(np.cumsum(np.isfinite(self.spot), 1), 1)

    def trend(self, u, k):
        s, o = self.spot[u, k], self.spot[u, np.argmax(np.isfinite(self.spot), 1)[u]]
        a = self.avg[u, k]
        return np.where((s > o) & (s > a), 1, np.where((s < o) & (s < a), -1, 0))


def day_versions(L: dict, V: dict, Q: list) -> dict:
    """All versions' trades on the signals of one session. L: that session's legs of every original, sorted by (o, t): arrays o, t, k0, k1, dx, side, cp, u,
    ent, ex, q, today (the contract expires that day), closed, row [n, 5, days] (rows of the five strikes in each held session's Quotes; -1: not there).
    V: first[o] and count[o] into the versions' arrays f, j, e. Q: the session's Quotes, then those of the following sessions (for positions held on).
    Returns one line per leg taken: v, leg, en, x, xd (minute and session it left), out (price), why, sig (the moment), pos (the position: legs with the
    same number are one), b (what one unit of the position is worth at the entry: the stop's share is taken of this)."""
    n = len(L["o"])
    empty = {k: np.zeros(0, t) for k, t in (("v", "i4"), ("leg", "i4"), ("en", "f8"), ("x", "i4"), ("xd", "i4"), ("out", "f8"), ("why", "i4"), ("sig", "i4"), ("pos", "i4"), ("b", "f8"))}
    if not n:
        return empty
    q0 = Q[0]
    new = np.r_[True, (L["o"][1:] != L["o"][:-1]) | (L["t"][1:] != L["t"][:-1])]
    mom = np.cumsum(new) - 1                                                    # legs of one moment
    first = np.flatnonzero(new)
    mixed = (np.minimum.reduceat(L["side"], first) < 0) & (np.maximum.reduceat(L["side"], first) > 0)
    start = np.flatnonzero(new | ~mixed[mom])                                   # a position: legs bought and sold together, else every leg on its own
    size = np.diff(np.r_[start, n])
    o, k0 = L["o"][start], L["k0"][start]
    cp = np.where(size > 1, 0, L["cp"][start])
    d = np.where(size > 1, 0, cp * L["side"][start])
    tr, ex = q0.trend(L["u"][start], k0) * d, L["today"][start]
    F = FILTERS
    ok = np.stack([(k0 >= f[0]) & (k0 < f[1]) & ((f[2] == 0) | (cp == f[2])) & ((f[3] == 0) | (tr == f[3])) & ((f[4] == 0) | (ex == (f[4] > 0))) for f in F])
    cnt = V["count"][o]
    p = np.repeat(np.arange(len(start)), cnt)
    v = V["first"][o][p] + (np.arange(len(p)) - np.repeat(np.cumsum(cnt) - cnt, cnt))
    m = ok[V["f"][v], p]
    p, v = p[m], v[m]
    j, E = V["j"][v], EXITS[V["e"][v]]
    keep = E[:, 6] > 0
    a = start[p]
    dl = np.maximum.reduceat(np.where(L["closed"], L["dx"], len(Q) - 1), start)
    hard = (size[p] > 1) | (keep & (dl[p] > 0))
    X, D, W, en, good = np.zeros(len(p), int), np.zeros(len(p), int), np.zeros(len(p), int), np.full(len(p), np.nan), np.zeros(len(p), bool)
    outp, bas = np.full(len(p), np.nan), np.full(len(p), np.nan)
    # one leg, one session
    i = np.flatnonzero(~hard)
    if len(i):
        l = a[i]
        w, sd, kk, own = L["row"][l, j[i], 0], L["side"][l], k0[p[i]], L["ent"][l].astype("f8")
        up = sd > 0
        px = np.where(up[:, None], q0.sell[np.maximum(w, 0)], q0.buy[np.maximum(w, 0)]).astype("f8")
        px[w < 0] = np.nan
        ask = np.where(up[:, None], q0.buy[np.maximum(w, 0)], q0.sell[np.maximum(w, 0)])
        at = np.arange(len(i))
        e1, e2 = ask[at, kk], ask[at, np.minimum(kk + 1, LAST)]
        e = np.where(j[i] == 2, own, np.where(w < 0, np.nan, np.maximum(np.where(np.isfinite(e1), e1, e2), .05)))
        px[np.arange(LAST + 1)[None, :] <= kk[:, None]] = np.nan
        kp, shut = keep[i], L["closed"][l]
        k1 = L["k1"][l]
        z = kp & shut & (j[i] == 2)
        px[at[z], k1[z]] = L["ex"][l][z]
        px = ffill(px)
        end = np.where(kp, np.where(shut, k1, 999), np.minimum(np.maximum(CLOSE, kk + 1), LAST))
        B = np.maximum(e, .05)
        bas[i] = B
        x, why = leave(sd[:, None] * (px - e[:, None]) / B[:, None], np.minimum(kk + 1, LAST), end, E[i], q0.now)
        why = np.where((why == OWN) & ~kp, DAYEND, why)
        X[i], W[i], en[i], outp[i] = x, why, e, px[at, np.maximum(x, 0)]
        good[i] = np.isfinite(e) & np.isfinite(outp[i]) & (kk < LAST)
    many = {}                                                                   # several legs, or held past the day
    for y in np.flatnonzero(hard):
        s, c, jj, kp = a[y], size[p[y]], j[y], bool(keep[y])
        legs = range(s, s + c)
        nd = min(int(dl[p[y]]) + 1, len(Q), L["row"].shape[2]) if kp else 1
        T = LAST + 1
        e, path, val = [], np.zeros(T * nd), []
        for l in legs:
            up, w0 = L["side"][l] > 0, L["row"][l, jj, 0]
            if jj == 2:
                e.append(float(L["ent"][l]))
            elif w0 < 0:
                e.append(math.nan)
            else:
                z = (q0.buy if up else q0.sell)[w0]
                e.append(max(float(z[k0[p[y]]] if np.isfinite(z[k0[p[y]]]) else z[min(k0[p[y]] + 1, LAST)]), .05))
            c1 = np.concatenate([((Q[g].sell if up else Q[g].buy)[L["row"][l, jj, g]].astype("f8") if L["row"][l, jj, g] >= 0 else np.full(T, np.nan)) for g in range(nd)])
            c1[:k0[p[y]] + 1] = np.nan
            if kp and L["closed"][l] and L["dx"][l] < nd:
                b = T * int(L["dx"][l]) + int(L["k1"][l])
                if jj == 2:
                    c1[b] = L["ex"][l]
                c1[b + 1:] = np.nan
            c1 = ffill(c1[None])[0]
            val.append(c1)
            path += L["side"][l] * (c1 - e[-1])
        tot = float(np.sum(e))
        net = float(np.sum([L["side"][l] * q for l, q in zip(legs, e)]))
        B = max(abs(net), .25 * tot, .05) if c > 1 else max(tot, .05)
        last = [(T * int(L["dx"][l]) + int(L["k1"][l])) if L["closed"][l] else 10 ** 6 for l in legs]
        end = min(max(last), T * nd - 1 if max(last) < 10 ** 6 else 10 ** 6) if kp else min(max(CLOSE, k0[p[y]] + 1), LAST)
        now = T * (nd - 1) + Q[nd - 1].now
        x, why = leave((path / B)[None], np.array([min(k0[p[y]] + 1, LAST)]), np.array([end]), E[y:y + 1], now)
        x, why = int(x[0]), int(why[0])
        if why == OWN and not kp:
            why = DAYEND
        X[y], D[y], W[y], bas[y] = x % T, x // T, why, B
        good[y] = math.isfinite(tot) and math.isfinite(path[x]) and k0[p[y]] < LAST
        many[y] = [(l, e[q], (min(x, last[q]) if kp else x), float(val[q][x])) for q, l in enumerate(legs)]
        if c == 1:
            en[y], outp[y] = e[0], val[0][x]
    # which signals a version takes: at most N a day; none while its last trade still runs after its original's was over
    t_in, t_out, own1 = k0[p], D * 1000 + X, np.maximum.reduceat(np.where(L["closed"], L["dx"] * 1000 + L["k1"], 10 ** 6), start)[p]
    sig = mom[a]
    cap = F[V["f"][v], 5]
    order = np.lexsort((np.arange(len(p)), v))
    taken = np.zeros(len(p), bool)
    cur = lastsig = -1
    used, busy, bown, take = 0, -1, -1, False
    vl, sl, gl, kl, cl, il, ol, wl = (z.tolist() for z in (v, sig, good, keep, cap, t_in, t_out, own1))
    for y in order.tolist():
        if vl[y] != cur:
            cur, lastsig, used, busy, bown = vl[y], -1, 0, -1, -1
        if not gl[y]:
            continue
        if sl[y] != lastsig:
            lastsig = sl[y]
            take = used < cl[y] and not (not kl[y] and busy > il[y] and bown <= il[y])
            used += take
        if not take:
            continue
        taken[y] = True
        if ol[y] > busy:
            busy, bown = ol[y], wl[y]
    y = order[taken[order]]
    rows = []
    sing = y[np.array([q not in many for q in y.tolist()], bool)] if len(y) else y
    res = {"v": v[sing], "leg": a[sing], "en": en[sing], "x": X[sing], "xd": D[sing], "out": outp[sing], "why": W[sing], "sig": sig[sing], "pos": p[sing], "b": bas[sing]}
    for q in y.tolist():
        if q in many:
            for l, e, x, val_ in many[q]:
                rows.append((v[q], l, e, x % (LAST + 1), x // (LAST + 1), val_, W[q], sig[q], p[q], bas[q]))
    if rows:
        z = list(zip(*rows))
        res = {k: np.r_[res[k], np.array(z[i])] for i, k in enumerate(("v", "leg", "en", "x", "xd", "out", "why", "sig", "pos", "b"))}
        o2 = np.lexsort((res["leg"], res["v"]))
        res = {k: b[o2] for k, b in res.items()}
    return {k: res[k].astype(empty[k].dtype) for k in empty}


# -- money: the paper desk's own rules (ledger._size and _size_past_limits for its option markets) ---------------------------------------------------------
ONE_LOT_MAX = .05                             # a lot is still taken when it risks at most this share of the account


def block(legs) -> float:
    """The money one unit of a version's position keeps blocked; legs [(entry, strike, side)]. Bought: the premium. Sold: what a broker really asks, about 9%
    of the contract for one sold alone, 3% (and the bought legs' premium) for one that is hedged."""
    if len(legs) == 1 and legs[0][2] < 0:
        return max(20. * legs[0][0], .09 * legs[0][1])
    return sum(e if s > 0 else .03 * k for e, k, s in legs)


def size(cash, used, blocks, unit, own, u):
    """(quantity, past the limits?, why not taken). `blocks`: the money one unit keeps blocked; `own`: units the strategy chose itself."""
    if cash <= 0:
        return 0, False, "account empty"
    if blocks <= 0 or unit <= 0:
        return 0, False, "no risk unit"
    if own > 0:
        return int(own), False, None
    lot = LOT[u]

    def lots(free):
        per = unit * lot
        k = int(.01 * cash // per)
        if k == 0 and per <= ONE_LOT_MAX * cash:
            k = 1
        return min(k, int(free // (blocks * lot)))
    k = lots(max(cash - used, 0.))
    if k > 0:
        return k * lot, False, None
    return max(lots(max(cash, 0.)), 1) * lot, True, None


def walk(cash, trades):
    """One account's positions in order of entry: (t in, t out or None, unit, own units, index market, blocks, legs [(entry, exit, side)] or [(entry, exit, side, orders)]). Returns the cash
    after the closed ones, one (quantity, [net rupees of each leg], past the limits?, why not) a position, and the money its open ones keep blocked."""
    live, out = [], []
    for t, xt, unit, own, u, blocks, legs in trades:
        keep = []
        for q in live:
            if q[0] is not None and q[0] <= t:
                cash += q[1]
            else:
                keep.append(q)
        live = keep
        q, over, why = size(cash, sum(z[2] for z in live), blocks, unit, own, u)
        if why:
            out.append((0, [0] * len(legs), False, why))
            continue
        pnl = [int(round(sd * (ex - en) * q - (fees(en, ex, q, *n) if sd > 0 else fees(ex, en, q, *n)))) for en, ex, sd, *n in legs]
        live.append((xt, sum(pnl), q * blocks))
        out.append((q, pnl, over, None))
    for q in live:
        if q[0] is not None:
            cash += q[1]
    return cash, out, sum(z[2] for z in live if z[0] is None)
