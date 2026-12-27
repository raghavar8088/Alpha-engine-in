"""Stocks Intraday Top 10 (paper): one trading day of the ten accounts, worked out from five-minute candles.

This is the backtest's own arithmetic (the search of 26-27 Dec 2026, rounds 1-2,000) written for one day at a time and for a day that is still running:
    known()      what is known about every share at the opening of each candle (only candles already finished)
    simple()     the twelve simple strategies' signals
    desk()       the signals of the eleven strategies that come from the paper desk's own code
    look()       the facts each version filters on, at each signal
    own_day()    one version alone on its own Rs 10 lakh: which orders it places
    shared_day() one account: the orders of its 40 versions share one sum of money, never more than the account holds

No leverage: open positions and waiting orders together are at most 99.5% of the account (a short sale also blocks twice its stop distance). Every position
is closed by 15:10. Costs: Angel One's intraday charges, 0.03% slippage on market orders, 0.05% on stop orders, double before 09:25, none on limit orders.
A stop counts before a target inside one candle; a target must be passed by 0.02%.

One difference from the backtest's program, on purpose: an order that waits for its price reserves the money known when it is placed. The backtest reserved the
money of the later fill, which differs by less than the price of one share.
"""
from __future__ import annotations

import math

import numpy as np

NB = 75                     # five-minute candles of a session: 0 = 09:15 ... 74 = 15:25
LAST = 70                   # every position is closed by the end of this candle (15:10)
CAP = 1_000_000.0
SLIP_MARKET, SLIP_STOP, PAST_TARGET, TOUCH = 0.0003, 0.0005, 0.0002, 2e-6
# ---- places in a version's list of numbers (accounts.json, "g")
(FLIP, SIDES, EMODE, EK, EX, STYPE, SVAL, TR, BE, TRS, TRD, HOLD, XBAR, NPOS, FILL, RISK, MAXDAY, DSTOP, PRIO, PSGN, HALF_, COST, LATE, ONCE, OWNX, TB0, TB1,
 NF, F0) = range(29)
# ---- the facts a version can filter on, in the backtest's order: (name, 1 = turned round for a short sale)
FACTS = [("adv", 0), ("price", 0), ("atrp", 0), ("ret1", 1), ("ret5", 1), ("ret20", 1), ("ret60", 1), ("pos20", 1), ("pos60", 1), ("clpos1", 1), ("rng1", 0), ("vol1", 0),
         ("oc20", 1), ("on20", 1), ("oc1", 1), ("nr7", 0), ("streak", 1), ("gap", 1), ("pgap", 1), ("ngap", 1), ("nret1", 1), ("nret5", 1), ("npos20", 1), ("vix", 0),
         ("vixchg", 0), ("wday", 0), ("mv", 1), ("chg", 1), ("vwd", 1), ("r1", 1), ("r3", 1), ("r6", 1), ("r12", 1), ("pos", 1), ("rsofar", 0), ("rvc", 0), ("rvb", 0),
         ("bvol", 0), ("rs", 1), ("pdm", 1), ("fc", 1), ("per", 1), ("effi", 0), ("pmv", 1), ("prv", 0), ("mva", 1), ("nmv", 1), ("nr6", 1), ("brd", 1), ("tb", 0),
         ("ownp", 0), ("owna", 0), ("rank", 0)]
AT = {n: i for i, (n, _) in enumerate(FACTS)}
TURNS = np.array([s for _, s in FACTS], bool)
DAILY = ("price", "atrp", "ret1", "ret5", "ret20", "ret60", "pos20", "pos60", "clpos1", "rng1", "vol1", "oc20", "on20", "oc1", "nr7", "streak", "gap", "rank")
PERCENT = {"atrp", "ret1", "ret5", "ret20", "ret60", "oc20", "on20", "oc1", "gap"}
INSIDE = {"mv": 0, "chg": 1, "vwd": 2, "r1": 3, "r3": 4, "r6": 5, "r12": 6, "pos": 7, "rsofar": 8, "rvc": 9, "rvb": 10, "bvol": 11, "rs": 12, "pdm": 13, "fc": 14,
          "per": 15, "effi": 16, "pmv": 17, "prv": 18, "mva": 19, "pgap": 20}


class Day:
    """One session as far as it is known. bars: shares x 75 x (open, high, low, close, volume), empty (NaN) where a candle is missing or not finished yet;
    upto: the last finished candle that counts (-1 = none); table: what was known about each share before the opening; usual: its average volume per candle;
    hour: its average move of the next hour per candle; nifty: NIFTY's change since its opening at the end of each candle; market: NIFTY and VIX of the days
    before."""

    def __init__(self, names, bars, upto, table, usual, hour, nifty, market):
        self.names, self.upto, self.usual, self.hour, self.market = list(names), int(upto), usual, hour, market
        b = np.array(bars, float)
        b[:, self.upto + 1:] = np.nan
        self.P = b[:, :, :4].astype(np.float32)
        self.V = b[:, :, 4].astype(np.float32)
        self.nifty = np.array(nifty, np.float32)
        self.nifty[self.upto + 1:] = np.nan
        t = {k: np.array(v, np.float32) for k, v in table.items()}
        op = self.P[:, 0, 0]
        with np.errstate(all="ignore"):
            t["gap"] = (op.astype(float) / t["pc"].astype(float) - 1).astype(np.float32)
        self.t = t
        self.atr, self.adv, self.rank = t["atrp"], (t["adv20"] / 75).astype(np.float32), np.where(np.isfinite(t["rank"]), t["rank"], 999).astype(np.float32)
        self._rows: dict = {}

    def rows(self, s: int) -> list:
        """The share's candles as [open, high, low, close] or None."""
        r = self._rows.get(s)
        if r is None:
            r = self._rows[s] = [q if q[3] == q[3] and q[0] == q[0] else None for q in self.P[s].astype(float).tolist()]
        return r


# ── what is known at the opening of each candle ──────────────────────────────────────

def known(D: Day):
    """out[s, b, k] (INSIDE's order) and the market's breadth per candle, from candles 0 .. b-1 only."""
    S = len(D.names)
    out, brd = np.full((S, NB, 21), np.nan, np.float32), np.full(NB, np.nan, np.float32)
    P, V, AV = D.P.astype(float), D.V.astype(float), np.asarray(D.usual, float)
    pc, atr, pdh, pdl, gap = (D.t[k].astype(float) for k in ("pc", "atrp", "pdh", "pdl", "gap"))
    fin = np.isfinite(P[:, :, 0])
    some = fin.any(1)
    o0 = np.where(some, P[np.arange(S), np.argmax(fin, 1), 0], np.nan)
    ok = np.isfinite(pc) & np.isfinite(atr) & some
    z = lambda: np.zeros(S)                                                                    # noqa: E731
    pv, vv, av, sr, path, nr = z(), z(), z(), z(), z(), z()
    hh, ll, fc = np.full(S, -np.inf), np.full(S, np.inf), np.full(S, np.nan)
    closes = [o0.copy()]
    mid, half = 0.5 * (pdh + pdl), 0.5 * (pdh - pdl)
    with np.errstate(all="ignore"):
        for b in range(1, min(D.upto + 1, NB - 1) + 1):
            o, h, l, c = P[:, b - 1].T
            q, v, has = AV[:, b - 1], V[:, b - 1], np.isfinite(c)
            av += np.where(np.isfinite(q), q, 0.0)
            before = closes[-1]
            pv = np.where(has, pv + (h + l + c) / 3 * v, pv)
            vv = np.where(has, vv + v, vv)
            hh, ll = np.where(has, np.maximum(hh, h), hh), np.where(has, np.minimum(ll, l), ll)
            sr, nr = np.where(has, sr + (h - l) / c, sr), nr + has
            path = np.where(has, path + np.abs(c - before), path)
            closes.append(np.where(has, c, before))
            rvb = np.where(has & (q > 0), v / q, np.nan)
            if b == 1:
                fc = np.where(has, c / o0 - 1, np.nan)
            x, on = closes[-1], ok & (nr > 0)
            w = np.full((S, 21), np.nan)
            w[:, 0], w[:, 1] = 100 * (x / o0 - 1), 100 * (x / pc - 1)
            w[:, 2] = np.where(vv > 0, (x / (pv / vv) - 1) / atr, np.nan)
            for k, back in ((3, 1), (4, 3), (5, 6), (6, 12)):
                w[:, k] = 100 * (x / closes[max(b - back, 0)] - 1)
            w[:, 7] = np.where(hh > ll, 2 * (x - ll) / (hh - ll) - 1, 0.0)
            w[:, 8] = (hh - ll) / o0 / atr
            w[:, 9], w[:, 10] = np.where(av > 0, vv / av, np.nan), rvb
            w[:, 11], w[:, 12] = 100 * (sr / nr) / atr, w[:, 0] - 100 * float(D.nifty[b - 1])
            w[:, 13], w[:, 14], w[:, 15] = np.where(half > 0, (x - mid) / half, np.nan), 100 * fc, 100 * np.asarray(D.hour, float)[:, b]
            w[:, 16], w[:, 19] = np.where(path > 0, np.abs(x - o0) / path, 0.0), w[:, 0] / 100 / atr
            w[~on] = np.nan
            out[:, b] = w
    for b in range(NB):
        x = out[:, b, 0]
        n = int(np.isfinite(x).sum())
        if n > 20:
            brd[b] = 2.0 * int((x > 0).sum()) / n - 1
        for src, dst in ((1, 17), (9, 18)):
            if b:
                _place(out[:, b, src], out, b, dst, src == 9)
    if np.isfinite(gap).sum() >= 20:
        _place(gap, out, slice(None), 20, False)
    return out, brd


def _place(x, out, b, dst, zero_to_one) -> None:
    """Each share's place among the day's shares: -1 lowest ... +1 highest (volume: 0 ... 1)."""
    ix = np.flatnonzero(np.isfinite(x))
    m = len(ix)
    if m < 20:
        return
    r = np.empty(m)
    r[np.argsort(np.asarray(x, float)[ix], kind="stable")] = np.arange(m)
    v = r / (m - 1) if zero_to_one else 2.0 * r / (m - 1) - 1
    if isinstance(b, slice):
        out[ix, :, dst] = v[:, None]
    else:
        out[ix, b, dst] = v


# ── signals ──────────────────────────────────────────────────────────────────────────

FIELDS = ("eb", "s", "sd", "er", "inb", "own", "xb", "xr", "xk")
TYPES = dict(eb=np.int64, s=np.int64, sd=np.int64, er=np.float32, inb=np.int64, own=np.float32, xb=np.int64, xr=np.float32, xk=np.int64)


def _tidy(D: Day, rows: list) -> dict:
    """The signals (entry candle, share, side, entry / the candle's opening, inside the candle, own stop distance, own exit: candle, return, kind) that count:
    entry 09:20-15:00 at a price that exists, a stop between 0 and 30%; in time order."""
    keep = []
    for r in rows:
        b, s = r[0], r[1]
        if 1 <= b <= 69 and b <= D.upto and D.P[s, b, 0] == D.P[s, b, 0] and D.atr[s] == D.atr[s] and abs(r[3] - 1) < 0.1 and 0 < r[5] < 0.3:
            keep.append(r)
    keep.sort(key=lambda r: (r[0], r[1]))
    X = {k: np.array([r[i] for r in keep], TYPES[k]) for i, k in enumerate(FIELDS)}
    return X


SIMPLE = ("S02", "S03", "S04", "S05", "S06", "S08", "S09", "N01", "N07", "N10", "N11", "N14")


def simple(D: Day) -> dict:
    """{strategy: signals} of the twelve simple strategies, candle by candle as far as the day is known."""
    E: dict = {k: [] for k in SIMPLE}
    n_ = D.nifty
    for s in range(len(D.names)):
        a, p0 = float(D.atr[s]), float(D.t["pc"][s])
        Q = D.rows(s)
        if not (a == a and p0 == p0) or Q[0] is None:
            continue
        o0, g, H1, L1 = Q[0][0], float(D.t["gap"][s]), float(D.t["pdh"][s]), float(D.t["pdl"][s])

        def put(k, b, sd, own, lvl=0.0, s=s, Q=Q):
            q = Q[b]
            if q is None:
                return
            o = q[0]
            er, inb = (lvl / o, 1) if lvl > 0 and (o - lvl) * sd < 0 else (1.0, 0)
            E[k].append((b, s, sd, er, inb, own, LAST, 0.0, 0))                      # its own exit: the close of 15:10 (_to_close)

        def last_close(b, Q=Q):
            for q in range(b - 1, -1, -1):
                if Q[q] is not None:
                    return Q[q][3]
            return math.nan
        if Q[1] is not None:
            o1, (_, h0, l0, c0) = Q[1][0], Q[0]
            if abs(g) >= 0.005:
                put("S03", 1, -1 if g > 0 else 1, 0.5 * a)
                put("S04", 1, 1 if g > 0 else -1, 0.5 * a)
            f = c0 / o0 - 1
            if abs(f) >= 0.1 * a:
                put("N01", 1, 1 if f > 0 else -1, max((o1 - l0) / o1 if f > 0 else (h0 - o1) / o1, 0.15 * a))
            for k, key, lim in (("N10", "ret1", 0.01), ("N11", "ret5", 0.03)):
                r = float(D.t[key][s])
                if abs(r) >= lim:
                    put(k, 1, -1 if r > 0 else 1, 0.5 * a)
        if D.upto >= 12:
            c = last_close(12)
            m, q = c / o0 - 1, c / p0 - 1
            if abs(q) >= 0.005:
                put("S05", 12, 1 if q > 0 else -1, 0.5 * a)
            if abs(m) >= 0.005:
                put("S06", 12, -1 if m > 0 else 1, 0.5 * a)
        if D.upto >= 24:
            m = last_close(24) / o0 - 1 - float(n_[23])
            if abs(m) >= 0.005:
                put("N14", 24, 1 if m > 0 else -1, 0.5 * a)
        first = [q for q in Q[:6] if q is not None]
        if len(first) >= 2:                                                          # the first half hour's range
            hh, ll = max(q[1] for q in first), min(q[2] for q in first)
            if hh > ll:
                U, W = hh * 1.0002, ll * 0.9998
                for b in range(6, 61):
                    if Q[b] is None:
                        continue
                    o, h, l, _ = Q[b]
                    up, dn = h >= U, l <= W
                    if up and dn:
                        up, dn = (up, False) if abs(o - U) < abs(o - W) else (False, dn)
                    if up:
                        put("S02", b, 1, (U - W) / U, U)
                        break
                    if dn:
                        put("S02", b, -1, (U - W) / W, W)
                        break
        U, W = H1 * 1.0002, L1 * 0.9998                                              # yesterday's high and low
        if U == U and W == W:
            if o0 < U:
                for b in range(1, 61):
                    if Q[b] is not None and Q[b][1] >= U:
                        if Q[0][1] < U:
                            put("S09", b, 1, 0.4 * a, U)
                        break
            if o0 > W:
                for b in range(1, 61):
                    if Q[b] is not None and Q[b][2] <= W:
                        if Q[0][2] > W:
                            put("S09", b, -1, 0.4 * a, W)
                        break
        pv = vv = ag = al = 0.0
        before, rsi0, cu, n8, n7 = math.nan, 50.0, [], 0, 0
        vol = D.V[s].astype(float).tolist()
        for b in range(1, min(68, D.upto + 2)):
            q = Q[b - 1]
            if q is None:
                continue
            _, h, l, c = q
            v = vol[b - 1]
            pv += (h + l + c) / 3 * v
            vv += v
            cu.append(c)
            if not vv > 0:
                continue
            dv = c / (pv / vv) - 1
            if 3 <= b <= 66 and before == before and abs(dv) >= 0.5 * a and abs(before) < 0.5 * a and n8 < 3:
                if b <= D.upto:
                    put("S08", b, -1 if dv > 0 else 1, 0.3 * a)
                n8 += 1
            nc = len(cu)
            if nc >= 2:                                                              # RSI (14)
                ch, w = cu[-1] - cu[-2], 1 / min(nc - 1, 14)
                ag += w * (max(ch, 0.0) - ag)
                al += w * (max(-ch, 0.0) - al)
                rsi = 100 * ag / (ag + al) if ag + al > 0 else 50.0
                if nc >= 15 and b <= 66 and n7 < 3:
                    sd = 1 if rsi < 25 and rsi0 >= 25 else (-1 if rsi > 75 and rsi0 <= 75 else 0)
                    if sd:
                        if b <= D.upto:
                            put("N07", b, sd, 0.3 * a)
                        n7 += 1
                rsi0 = rsi
            before = dv
    out = {k: _tidy(D, v) for k, v in E.items()}
    for X in out.values():
        _to_close(D, X, range(len(X["eb"])))
    return out


def _to_close(D: Day, X: dict, which) -> None:
    """The own exit of signals that run to 15:10: the return to the close of that candle, or to the last price there is."""
    for i in which:
        b, s = int(X["eb"][i]), int(X["s"][i])
        Q = D.rows(s)
        c = [q[3] for q in Q[b:LAST + 1] if q is not None]
        X["xr"][i] = int(X["sd"][i]) * (c[-1] / (Q[b][0] * float(X["er"][i])) - 1) if c else 0.0


HOW = {"stop": 1, "target": 2, "time": 0, "exit_signal": 0, "trail_stop": 1, "be_stop": 1}


def desk(D: Day, trades: list) -> dict:
    """The desk's own trades of today for one strategy -> signals. A trade: dict(s, eb, side, entry, stop, exit, xb, reason, open): open = not over yet, or held
    past the day on the desk; here it ends at 15:10."""
    rows = []
    for t in trades:
        s, b, sd = t["s"], t["eb"], t["side"]
        q = D.rows(s)[b] if 0 <= b < NB else None
        if q is None:
            continue
        raw = t["entry"] / (1 + sd * 0.0002)                                         # the desk's price already holds 0.02%
        er = raw / t["open_price"]
        inb = int(abs(er - 1) > 1.2e-4)
        kind = HOW.get(t["reason"], 0)
        xb, xr = t["xb"], 0.0
        if t["open"] or xb > LAST:
            xb, kind = LAST, 0
        else:
            xr = sd * ((t["exit"] if kind == 2 else t["exit"] / (1 - sd * 0.0002)) / raw - 1)
        rows.append([b, s, sd, er if inb else 1.0, inb, abs(raw - t["stop"]) / raw, xb, xr, kind, bool(t["open"] or t["xb"] > LAST)])
    X = _tidy(D, [r[:9] for r in rows])
    late = {(r[0], r[1], r[2]) for r in rows if r[9]}
    _to_close(D, X, [i for i, k in enumerate(zip(X["eb"].tolist(), X["s"].tolist(), X["sd"].tolist())) if k in late])
    return X


def look(D: Day, X: dict, inside, brd) -> dict:
    """Adds F (facts x signals): what is known at each signal, turned round for short sales where a fact has a direction."""
    eb, s, sd = X["eb"], X["s"], X["sd"]
    n = len(eb)
    F = X["F"] = np.full((len(FACTS), n), np.nan, np.float32)
    if not n:
        return X
    with np.errstate(all="ignore"):
        for k in DAILY:
            F[AT[k]] = D.t[k][s] * (100 if k in PERCENT else 1)
        F[AT["adv"]] = D.t["adv20"][s] / 1e7
        for k in ("ngap", "nret1", "nret5", "npos20", "vix", "vixchg", "wday"):
            F[AT[k]] = np.float32(D.market[k]) * (100 if k in ("ngap", "nret1", "nret5", "vixchg") else 1)
        N, pb = D.nifty.astype(float), np.maximum(eb - 1, 0)
        F[AT["nmv"]] = 100 * N[pb]
        F[AT["nr6"]] = 100 * (N[pb] - np.where(eb > 6, N[np.maximum(eb - 7, 0)], 0))
        F[AT["tb"]], F[AT["ownp"]], F[AT["owna"]] = eb, 100 * X["own"], X["own"] / D.atr[s]
        for k, i in INSIDE.items():
            F[AT[k]] = inside[s, eb, i]
        F[AT["brd"]] = brd[eb]
        F[TURNS] *= sd.astype(np.float32)
    return X


# ── one version on its own Rs 10 lakh ────────────────────────────────────────────────

class Rule:
    """One version's numbers with names."""

    def __init__(self, g: dict):
        v = [0.0] * F0 + [0.0] * 24
        for k, x in g.items():
            v[int(k)] = float(x)
        i = lambda k: int(v[k])                                                      # noqa: E731
        self.flip, self.sides, self.emode, self.ek, self.ex = v[FLIP] > 0, i(SIDES), i(EMODE), i(EK), v[EX]
        self.stype, self.sval, self.tr, self.be, self.trs, self.trd = i(STYPE), v[SVAL], v[TR], v[BE], v[TRS], v[TRD]
        self.hold, self.xbar, self.npos, self.fill, self.risk = i(HOLD), i(XBAR), i(NPOS), v[FILL], v[RISK]
        self.maxday, self.dstop, self.prio, self.psgn = i(MAXDAY), v[DSTOP], i(PRIO), v[PSGN]
        self.cost, self.late, self.once, self.ownx = v[COST], i(LATE), v[ONCE] > 0, v[OWNX] > 0
        self.tb0, self.tb1 = i(TB0), i(TB1)
        self.filters = [(int(v[F0 + 3 * q]), np.float32(v[F0 + 3 * q + 1]), np.float32(v[F0 + 3 * q + 2])) for q in range(i(NF))]
        if v[HALF_]:
            raise ValueError("a test-only setting (half of the shares) in an account")

    def passing(self, X: dict):
        """The signals this version trades, in time order."""
        eb, sd, F = X["eb"], X["sd"], X["F"]
        m = (eb >= self.tb0) & (eb <= self.tb1) & (eb < self.xbar)
        if self.sides:
            m &= sd == (1 if self.sides == 1 else -1) * (-1 if self.flip else 1)
        for k, lo, hi in self.filters:
            x = -F[k] if self.flip and TURNS[k] else F[k]
            m &= (x >= lo) & (x <= hi)
        return np.flatnonzero(m)


def charges(bought: float, sold: float) -> float:
    """Angel One, NSE intraday: brokerage, STT on the sale, exchange, SEBI, IPFT, stamp duty, GST."""
    turn = bought + sold
    brok = min(20.0, bought * 0.0025) + min(20.0, sold * 0.0025)
    ex, small = turn * 0.0000297, turn * 2e-6
    return brok + 0.00025 * sold + ex + small + bought * 0.00003 + 0.18 * (brok + ex + small)


def money(qty: float, side: int, px: float, ret: float, sin: float, sout: float) -> tuple[float, float]:
    """(profit after costs, before costs) of a finished trade."""
    a, b = qty * px * (1 + side * sin), qty * px * (1 + side * ret) * (1 - side * sout)
    return side * (b - a) - (charges(a, b) if side > 0 else charges(b, a)), side * (qty * px * (1 + side * ret) - qty * px)


def _fill(Q, bar, side, er, inb, r: Rule, dist, upto):
    """Where an order fills: (candle, price, inside the candle, 0 market / 1 stop order / 2 limit order, last candle it waits in, its known price)."""
    q0 = Q[bar]
    if r.emode <= 1:
        b = bar + (r.ek if r.emode == 1 else 0) + r.late
        if b == bar:
            if q0 is None or q0[1] == q0[2]:
                return -1, 0.0, 0, 0, bar, q0[0] if q0 else 0.0
            return b, q0[0] * er, inb, 1 if inb else 0, b, q0[0] * er
        ref = q0[0] if q0 else 0.0
        if b > r.xbar - 1:
            return -1, 0.0, 0, 0, bar, ref
        q = Q[b] if b <= upto else None
        if q is None or q[1] == q[2]:
            return -1, 0.0, 0, 0, b, ref
        return b, q[0], 0, 0, b, ref
    if q0 is None or dist != dist:
        return -1, 0.0, 0, 0, bar, 0.0
    ref = q0[0] * er
    b0 = bar + r.late + (1 if inb else 0)
    b1 = min(b0 + r.ek - 1, r.xbar - 1)
    lvl = ref * (1 + side * dist) if r.emode == 2 else ref * (1 - side * dist)
    for b in range(b0, min(b1, upto) + 1):
        q = Q[b]
        if q is None or q[1] == q[2]:
            continue
        o, h, l, _ = q
        if r.emode == 2:
            if side * (o - lvl) >= 0:
                return b, o, 0, 1, b, lvl
            if (side > 0 and h >= lvl) or (side < 0 and l <= lvl):
                return b, lvl, 1, 1, b, lvl
        else:
            if side * (o - lvl) <= 0:
                return b, o, 0, 2, b, lvl
            if (side > 0 and l <= lvl * (1 - PAST_TARGET)) or (side < 0 and h >= lvl * (1 + PAST_TARGET)):
                return b, lvl, 1, 2, b, lvl
    return -1, 0.0, 0, 0, max(b1, bar), lvl


def _walk(Q, b0, side, e, inb, sp, tg, be, trs, trd, lb, xb, xr, xk, upto):
    """The trade's end: (candle, raw return, 0 time or own signal / 1 stop / 2 target, the stop's place at the end). A candle past `upto`: not over yet."""
    lvl, best, rl = -sp + TOUCH, 0.0, 0.0                                            # a price exactly at the stop counts as touched
    for b in range(b0, min(lb, upto) + 1):
        q = Q[b]
        if q is None:
            continue
        o, h, l, c = q
        if side > 0:
            ro, fv, ad, rc = o / e - 1, h / e - 1, l / e - 1, c / e - 1
        else:
            ro, fv, ad, rc = 1 - o / e, 1 - l / e, 1 - h / e, 1 - c / e
        if b == b0 and inb:
            if ad <= lvl:
                return b, lvl, 1, lvl
            if b == xb:
                return b, xr, xk, lvl
            if tg > 0 and rc >= tg + PAST_TARGET:
                return b, tg, 2, lvl
        else:
            if ro <= lvl:
                return b, ro, 1, lvl
            if ad <= lvl:
                return b, lvl, 1, lvl
            if b == xb:
                return b, xr, xk, lvl
            if tg > 0:
                if ro >= tg:
                    return b, ro, 2, lvl
                if fv >= tg + PAST_TARGET:
                    return b, tg, 2, lvl
        best = max(best, fv)
        if be > 0 and best >= be and lvl < TOUCH:
            lvl = TOUCH
        if trs > 0 and best >= trs and best - trd + TOUCH > lvl:
            lvl = best - trd + TOUCH
        rl = rc
    return lb, rl, 0, lvl


class Order:
    """One order of a version: when and what, how it filled and how it ended. until: the last candle its money is blocked (past `upto`: still blocked)."""
    __slots__ = ("bar", "s", "side", "at_once", "known", "bi", "px", "until", "ret", "kind", "sp", "share", "adv", "sin", "sout", "kk", "tg", "lvl", "state", "z", "how")


def own_day(r: Rule, X: dict, D: Day, E: float) -> tuple[float | None, list]:
    """The version alone, from E rupees at the opening: (its money at the end of the day, None while the day runs; its orders in time order)."""
    idx = r.passing(X)
    orders: list = []
    over = D.upto >= LAST
    if not len(idx):
        return (E if over else None), orders
    eb, st, sd, er, inb, own, xb, xr, xk, F = (X[k] for k in (*FIELDS, "F"))
    ownx = r.ownx and not r.flip and r.emode == 0 and r.late == 0
    psg = r.psgn * ((-1.0 if r.flip else 1.0) if r.prio >= 0 and TURNS[r.prio] else 1.0)
    share, E0 = 0.995 * r.fill / r.npos, E
    live, com, dn, traded = [], 0.0, 0, set()                                        # live: [until, profit, money, share]
    i, n = 0, len(idx)
    while i < n:
        bar = int(eb[idx[i]])
        j = i + 1
        while j < n and eb[idx[j]] == bar:
            j += 1
        group = [int(k) for k in idx[i:j]][:400]
        i = j
        keep = []
        for p in live:
            if p[0] < bar:
                E += p[1]
                com -= p[2]
            else:
                keep.append(p)
        live = keep
        free = r.npos - len(live)
        if r.maxday:
            free = min(free, r.maxday - dn)
        if E < 0.1 * CAP or free <= 0 or (r.dstop > 0 and E - E0 <= -r.dstop / 100 * E0):
            continue

        def worth(k):
            v = -float(D.rank[st[k]]) if r.prio < 0 else float(F[r.prio, k]) * psg
            return v if math.isfinite(v) else -1e30
        for z in sorted(group, key=lambda k: -worth(k)):                             # the best first; equal ones in the order of the shares
            if free <= 0:
                break
            sy = int(st[z])
            if (r.once and sy in traded) or any(p[3] == sy for p in live):
                continue
            side, atr = int(sd[z]) * (-1 if r.flip else 1), float(D.atr[sy])
            sp = float(own[z]) * r.sval if r.stype == 0 else (r.sval / 100 if r.stype == 1 else r.sval * atr)
            adv = float(D.adv[sy])
            if not math.isfinite(sp) or not math.isfinite(adv):
                continue
            sp = min(max(sp, 0.002), 0.10)
            Q = D.rows(sy)
            bi, px, inn, how, wait, price = _fill(Q, bar, side, float(er[z]), int(inb[z]), r, r.ex * atr, D.upto)
            kk = 1.0 if side > 0 else 1 + 2 * sp
            val = E * share / kk
            if r.risk > 0:
                val = min(val, E * r.risk / 100 / sp)
            val = min(val, 0.10 * adv, (0.995 * E - com) / kk)
            if not price > 0:
                continue
            qty = math.floor(val / price)
            if qty < 1 or qty * price < 5000:
                continue
            o = Order()
            o.bar, o.s, o.side, o.at_once, o.known, o.sp, o.adv, o.kk, o.z, o.how = bar, sy, side, r.emode == 0, price, sp, adv, kk, z, how
            o.share, o.tg, o.lvl = min(share / kk, r.risk / 100 / sp if r.risk > 0 else 9.0), r.tr * sp, -sp
            o.bi, o.px, o.until, o.ret, o.kind, o.sin, o.sout, o.state = bi, px, wait, 0.0, -1, 0.0, 0.0, "waiting" if wait > D.upto else "cancelled"
            cm = (qty * price if r.emode == 0 else val) * kk
            dn += 1
            free -= 1
            traded.add(sy)
            com += cm
            orders.append(o)
            pnl = 0.0
            if bi >= 0:
                lb = min(r.xbar, bi + r.hold - 1)
                bo, ret, kd, lvl = _walk(Q, bi, side, px, inn, sp, o.tg, r.be * sp, r.trs * sp, r.trd * sp, lb, int(xb[z]) if ownx else -1, float(xr[z]), int(xk[z]), D.upto)
                sin = 0.0 if how == 2 else (SLIP_STOP if how == 1 else SLIP_MARKET)
                sout = 0.0 if kd == 2 else (SLIP_STOP if kd == 1 else SLIP_MARKET)
                sin *= r.cost * (2.0 if bi < 2 else 1.0)
                sout *= r.cost * (2.0 if bo < 2 else 1.0)
                if r.emode:
                    qty = math.floor(val / px)
                pnl = money(qty, side, px, ret, sin, sout)[0] if qty >= 1 else 0.0
                o.until, o.ret, o.kind, o.sin, o.sout, o.lvl, o.state = bo, ret, kd, sin, sout, lvl, "open" if bo > D.upto else "closed"
            live.append([o.until, pnl, cm, sy])
    if not over:
        return None, orders
    return E + sum(p[1] for p in live), orders


# ── one account ──────────────────────────────────────────────────────────────────────

def shared_day(E: float, members: list, places: int, D: Day) -> tuple[float | None, list]:
    """One account from E rupees at the opening. members: [(its orders today, its share multiplier)] in the account's order. At the same candle the earlier
    member goes first; an order is copied when a place and money are free. (The money at the end, None while the day runs; [(member, order, shares, profit
    after costs, before costs)]: closed and open positions, and waiting orders with their planned shares.)"""
    todo = sorted((o.bar, m, n) for m, (orders, _) in enumerate(members) for n, o in enumerate(orders))
    live, com, out = [], 0.0, []
    for bar, m, n in todo:
        o, scale = members[m][0][n], members[m][1]
        keep = []
        for p in live:
            if p[0] < bar:
                E += p[1]
                com -= p[2]
            else:
                keep.append(p)
        live = keep
        if len(live) >= places or E < 0.1 * CAP or any(p[3] == o.s for p in live):
            continue
        val = min(E * o.share * scale, 0.10 * o.adv, (0.995 * E - com) / o.kk)
        qty = math.floor(val / o.known)
        if qty < 1 or qty * o.known < max(5000.0, 0.01 * E):
            continue
        cm, net, gross = (qty * o.known if o.at_once else val) * o.kk, 0.0, 0.0
        if o.state in ("open", "closed"):
            if not o.at_once:
                qty = math.floor(val / o.px)
            if qty >= 1:
                net, gross = money(qty, o.side, o.px, o.ret, o.sin, o.sout)
        com += cm
        live.append([o.until, net, cm, o.s])
        out.append((m, o, qty, net, gross))
    if D.upto < LAST:
        return None, out
    return E + sum(p[1] for p in live), out
