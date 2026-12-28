"""The paper desk's recorded prices in the form in which the search's own programs read them. A session of the recorded option chain has one snapshot a minute (best bid, best ask, last price, volume of the
day); what happens between two snapshots is taken from NIFTY's own candle and the option's delta (nscalp/book.py: the desk's rule, fitted to the exchange's candles)."""
import numpy as np
from lib import D1, OP, TF, bars, day_arrays
from nscalp import book as B, eng as E

WARM = 160                                                                   # sessions of NIFTY before today, only to start the averages (the search had 145)


class Market:
    """NIFTY's minutes and charts up to today, and today's options, as sig1.py and sig2.py read them; today is the last day and the only one that signals are wanted for"""
    def __init__(self, D):
        i = D.ix; X = E.NIFTY.X[max(i - WARM, 0):i + 1].copy(); X[-1, D.upto + 1:] = np.nan; self.D = D1(*day_arrays(X)); self.d0, self.d1 = len(X) - 1, len(X); self.P = options(D); self._tf = {}; self.upto = D.upto

    def tf(self, n):
        if n not in self._tf: self._tf[n] = TF(*bars(self.D.O, self.D.H, self.D.L, self.D.C, n), n)
        return self._tf[n]


def options(D):
    """this week's contracts today and, where they were recorded, yesterday: candles in steps of Rs 0.05 (their high and low as the desk takes them), `real` = contracts changed hands in that minute"""
    ks = sorted({int(k[1]) for k in D.tape.q if k[0] == D.near}); k0, n = ks[0], (ks[-1] - ks[0]) // 50 + 1; Y = D.prev(1); e = None if Y is None else 0 if Y.near == D.near else 1 if Y.next == D.near else None
    px = np.zeros((4 * n, 375, 4), np.uint16); real = np.zeros((4 * n, 375), np.uint8); vol = np.zeros((2 * n, 375))
    def put(row, day, s, K, slot):
        o = day.opt(s, K, slot)
        if o is None: return
        ok = np.isfinite(o["c"]); m = np.flatnonzero(ok)
        if not len(m): return
        X = B.px_of(day); x = {"exp": day.exp_slot_date[slot], "K": K, "cp": s, "side": 1}; hi, lo = o["h"].copy(), o["l"].copy()
        for q in m:
            r = X.reach(x, int(q))
            if r is not None: hi[q], lo[q] = max(hi[q], r[2]), min(lo[q], r[1])
        u = lambda v: np.clip(np.floor(np.nan_to_num(v) * 20 + .5), 1, 65535).astype(np.uint16); j = np.maximum.accumulate(np.where(ok, np.arange(375), -1)); has = j >= 0; last = u(o["c"][np.maximum(j, 0)]); px[row][has] = last[has][:, None]
        px[row][ok] = np.stack([u(o["o"][ok]), u(hi[ok]), u(lo[ok]), u(o["c"][ok])], 1); real[row] = ok
        if slot == 0 and day is D: vol[row] = np.where(ok, np.nan_to_num(o["v"]), 0)
    for c, s in ((0, 1), (1, -1)):
        for j in range(n):
            put(c * n + j, D, s, k0 + 50 * j, 0)
            if e is not None: put(2 * n + c * n + j, Y, s, k0 + 50 * j, e)
    j = (D.atm(0, D.open) - k0) // 50; v = sum(vol[c * n + q] for c in (0, 1) for q in range(max(j - 2, 0), min(j + 3, n))) if 0 <= j < n else np.zeros(375); one = lambda z: np.array([z], np.int64)
    return OP(px, real, one(0), one(-1), one(k0), one(n), one(2 * n if e is not None else -1), one(k0), one(n), np.nan_to_num(D.vix)[None].astype(np.float32), np.asarray(v, np.float32)[None], one(int(D.is_exp)), one(D.dte), one(D.wd), one(D.ix))


class Quotes:
    """the recorded quotes behind the walk's interface (walk.py). One for every version: what it remembers of a contract is its own walk's"""
    def __init__(self, D, seen, late):
        self.D, self.X, self.seen, self.late, self.x, self.guess = D, B.px_of(D), seen, late, {}, set()

    def pick(self, s, K, nw, m):
        D = self.D; key = (D.next if nw and D.is_exp and D.next != D.near else D.near, float(K), "C" if s > 0 else "P")
        if key not in D.tape.q: return None
        self.x.setdefault(key, {"exp": key[0], "K": int(K), "cp": int(s), "side": 1}); return key

    def tradable(self, r, m): return self.X.quote(r, m) is not None
    def dealt(self, r, m):
        """did contracts change hands in that minute? A strike that has left the recorded ones: not known, so no"""
        o = self.D.opt(1 if r[2] == "C" else -1, r[1], 0 if r[0] == self.D.near else 1); return o is not None and bool(o["c"][m] == o["c"][m])
    def buy(self, r, m): return round(self.X.quote(r, m)[1], 2)
    def in_time(self, m): return self.seen[m] - (self.X.t0 + 60 * (m + 1)) <= self.late

    def candle(self, r, m):
        X, x = self.X, self.x[r]; w, est = X.worth(x, m + 1); z = X.reach(x, m)
        if w == w and not est: x["seen"] = [w, X.forward(x["exp"], m + 1), X.years(x["exp"], m + 1), X.nifty(m + 1)]
        return (z[0], z[2], z[1], w) if z is not None else (E.NAN, E.NAN, E.NAN, w)

    def sale(self, r, m):
        X, x = self.X, self.x[r]; p, est = X.value(x, m + 1)
        if p != p:                                                           # nobody quotes it on that snapshot: its worth less the usual gap
            w = X.worth(x, m + 1)[0]; w = w if w == w else (x.get("seen") or [0.0])[0]; p, est = max(w - B.slip(w), 0.0), True
        if est: self.guess.add((r, m))
        return round(p, 2)

    def slip(self, r, level, m):
        q = self.X.quote(r, m) or self.X.quote(r, m + 1); return max(B.slip(level), q[1] - q[0] if q else 0.0)
