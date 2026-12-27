"""The forward book of the NIFTY video strategies (a copy of yt592/book.py, 27 Dec 2026): one position engine for all of them. Paper only: nothing here can reach a broker.

A strategy says what it wants at the end of a minute (an "intent": see README.md); the book turns that into orders on the recorded quotes and
works through a session's minutes once, in order. What it must remember between passes is plain JSON (`Book.s`). A minute is never looked at
twice, so a price corrected later cannot move a trade.

THE PRICES are the app's recorded chain, one snapshot 2-7 seconds after every minute. Minute m is 09:15 + m; what is known at its end is traded
on snapshot m + 1: bought at the ask, sold at the bid. A stop, a target or a resting buy order on the option's own price fills at its level in
the first minute that reached it; the recorder misses what happens between two snapshots, so a minute's low and high are widened with NIFTY's own
candle and the option's delta (REACH, fitted to the exchange's candles by the desk's daily-win study). A held leg whose strike has left the
recorded ones is priced from the volatility of those that are there ("price estimated"). Angel One's option charges, by order."""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np

from nscalp import eng as E

LOT, NAN = E.LOT, float("nan")
WAIT = 5                                                 # snapshots an order may wait for a quote
REACH = (1.2, 0.3)

GEN = {   # what every strategy has; the taught value stands in the strategy's P
    "strike": "atm",      # atm itm1 itm2 otm1 otm2 otm3 | p50 p100 p150 ... (premium nearest) | sig (the intent's own contract)
    "expiry": "near",     # near (this week's) | next_exp (next week's on an expiry day) | next (always next week's)
    "days": "all",        # all | no_exp | exp_only | no_before_exp | before_exp_only | exp_and_before
    "wd_skip": None,      # weekday to skip (0 Monday)
    "vix_max": None, "vix_min": None,      # India VIX at the signal minute
    "gap_max": None, "gap_min": None,      # |today's open vs yesterday's close| in %
    "side": "both",       # both | call | put
    "trend": None,        # None | open | pc | vwap: calls only above it, puts only below
    "t0": None, "t1": None,                # limit on the signal minute ('HH:MM')
    "maxn": 1,            # positions a day
    "pstop": None, "ptgt": None,           # option stop / target as a fraction of the entry price (0.3 = 30%)
    "istop_on": True, "itgt_on": True, "pstop_on": True, "ptgt_on": True, "sig_on": True,
    "rr": None,           # replaces the NIFTY target: entry +- rr x the NIFTY risk
    "trail": None,        # (start, distance) as fractions of the entry price
    "be": None,           # stop to cost once the option is up this fraction
    "tx": "15:15",        # time exit
    "hold": None,         # most minutes a trade may stay open
    "leg_stop": None,     # stop on each sold leg, fraction of its price (0.3 = bought back at +30%)
    "comb_stop": None, "comb_tgt": None,   # whole position, fraction of the premium received (or paid)
}


def params(mod):
    P = dict(GEN); P.update(mod.P); return P


def own(mod, P):
    return {k: v for k, v in P.items() if k not in GEN}


# ------------------------------------------------------------------------------------------------------ option prices
def _cdf(x): return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs(F, K, T, v, cp):
    """(price, delta) from the options' own NIFTY level F"""
    sq = v * math.sqrt(T); d1 = math.log(F / K) / sq + 0.5 * sq; d2 = d1 - sq
    if cp == "C": return F * _cdf(d1) - K * _cdf(d2), _cdf(d1)
    return K * _cdf(-d2) - F * _cdf(-d1), _cdf(d1) - 1.0


def iv_delta(F, K, T, px, cp):
    lo, hi = 0.01, 3.0; p, d = bs(F, K, T, lo, cp)
    if px <= p: return lo, d
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if bs(F, K, T, mid, cp)[0] > px: hi = mid
        else: lo = mid
    v = 0.5 * (lo + hi); return v, bs(F, K, T, v, cp)[1]


def slip(p): return max(.05, .0015 * p)


def fees(bought, sold):
    """Angel One's option charges on one buy order and one sell order (rupees of premium bought and sold)"""
    ex, sebi = (bought + sold) * .0003503, (bought + sold) * 1e-6
    return 40 + sold * .0015 + ex + sebi + bought * 3e-5 + .18 * (40 + ex + sebi)


def key_of(x): return x["exp"], float(x["K"]), "C" if x["cp"] > 0 else "P"


class Px:
    """What contracts are worth on the snapshots of one session (shared by all books of a pass). key: (expiry, strike, 'C' | 'P')"""

    def __init__(self, D):
        self.D, self.T, self._f, self._r, self._sm = D, D.tape, {}, {}, {}
        self.t0 = E.Tape.slots(D.d); X = np.stack([D.O, D.H, D.L, D.C], 1); sp = self.T.spot; last = NAN
        for m in range(375):                                                 # the chain's own NIFTY quotes stand in where NIFTY's minutes end
            if X[m, 3] == X[m, 3]: last = X[m, 3]; continue
            if m > D.upto: break
            a, b = (float(z) if z == z else last for z in (sp[m], sp[m + 1])); X[m] = (a, max(a, b), min(a, b), b); last = b if b == b else last
        self.X = X

    def t_of(self, u):
        t = self.T.t[u] if u < 377 else NAN
        return int(t) if t == t else self.t0 + 60 * u

    def nifty(self, u): return float(self.X[min(u, 375) - 1, 3]) if u > 0 else float(self.X[0, 0])

    def quote(self, key, u):
        a = self.T.q.get(key)
        if a is None or not 0 <= u < 377: return None
        b, s = a[u, 1], a[u, 2]; return (float(b), float(s)) if 0 < b <= s else None

    def on_grid(self, key, u):
        a = self.T.q.get(key); return a is not None and 0 <= u < 377 and bool(np.isfinite(a[u, :3]).any())

    def price(self, key, u):
        p = self.T.px(key); return float(p[u]) if p is not None and 0 <= u < 377 else NAN

    def forward(self, exp, u):
        """the options' own NIFTY level: strike + call - put, the middle of the 5 strikes around NIFTY"""
        k = (exp, u)
        if k not in self._f:
            s, out = self.nifty(u), []
            if s == s:
                atm = int(round(s / 50.0)) * 50
                for K in range(atm - 100, atm + 101, 50):
                    c, p = self.quote((exp, float(K), "C"), u), self.quote((exp, float(K), "P"), u)
                    if c and p: out.append(K + sum(c) / 2 - sum(p) / 2)
            self._f[k] = float(np.median(out)) if out else s
        return self._f[k]

    def years(self, exp, u): return E.years(self.D.d, exp, u - 1)

    def _smile(self, exp, u):
        if (exp, u) not in self._sm:
            F, T, iv = self.forward(exp, u), self.years(exp, u), {}
            for e, k2, c2 in self.T.q:
                if e == exp and c2 == ("C" if k2 >= F else "P") and (q := self.quote((e, k2, c2), u)) and sum(q) >= 1.0:
                    iv[k2] = iv_delta(F, k2, T, sum(q) / 2, c2)[0]
            self._sm[exp, u] = iv
        return self._sm[exp, u]

    def estimate(self, key, u):
        """a price for a strike off the recorded ones: the volatility of the strikes that are there, carried on in a straight line through the
        outermost three (never falling outwards, at most 1.5 times the edge's); in the money by put-call parity"""
        exp, K, cp = key; F, T = self.forward(exp, u), self.years(exp, u)
        if F != F: return NAN
        value = max((F - K) if cp == "C" else (K - F), 0.0); iv = self._smile(exp, u)
        if not iv: return max(value, .05)
        ks = np.array(sorted(iv)); v = np.array([iv[x] for x in ks]); cap = math.inf; out = "C" if K >= F else "P"
        if ks[0] <= K <= ks[-1]: w = float(np.interp(K, ks, v))
        else:
            hi = K > ks[-1]; e = v[::-1][:3] if hi else v[:3]
            g = [e[0] - e[1], e[1] - e[2], (e[0] - e[2]) / 2] if len(e) == 3 else [0.0]; g = max(float(np.median(g)), 0.0)
            fit = float(np.median(e + g * np.arange(len(e)))); edge = float(ks[-1] if hi else ks[0]); w = min(fit + g * abs(K - edge) / 50, 1.5 * fit)
            if (out == "C") == hi: cap = bs(F, edge, T, max(fit, .01), out)[0]             # further out never costs more than the edge
        otm = max(min(bs(F, K, T, max(w, .01), out)[0], cap), 0.0); return max(otm if cp == out else otm + value, .05)

    def worth(self, x, u):
        """(price, estimated) of a held leg on snapshot u; while the recorder is down: its own last volatility with NIFTY's price now"""
        key = key_of(x); p = self.price(key, u)
        if p == p: return p, False
        if u < 377 and self.T.on[u]:
            return (NAN, False) if self.on_grid(key, u) else (self.estimate(key, u), True)
        if not x.get("seen") or self.nifty(u) != self.nifty(u): return NAN, False
        p0, F0, T0, S0 = x["seen"]
        return max(bs(self.nifty(u) + F0 - S0, x["K"], self.years(x["exp"], u), iv_delta(F0, x["K"], T0, p0, key[2])[0], key[2])[0], .05), True

    def value(self, x, u):
        """(what closing the leg gets on snapshot u, estimated); NaN while nobody quotes it"""
        key, s = key_of(x), x["side"]; a = self.T.q.get(key)
        if a is not None and 0 <= u < 377:
            b, k = a[u, 1], a[u, 2]
            if not b > k:
                if (b if s > 0 else k) > 0: return float(b if s > 0 else k), False
                if s > 0 and k > 0: return 0.0, False                       # sellers only: nobody bids for it
        if u < 377 and self.T.on[u] and not self.on_grid(key, u):           # the strike has left the recorded ones
            p = self.estimate(key, u); return max(p - s * slip(p), 0.0), True
        return NAN, False

    def reach(self, x, m):
        """(first, low, high) the contract is taken to have traded at in minute m, or None"""
        key = key_of(x); ck = (key, m)
        if ck in self._r: return self._r[ck]
        (a, ea), (b, eb) = self.worth(x, m), self.worth(x, m + 1)
        if a != a and b != b: return None
        a, b = a if a == a else b, b if b == b else a; lo, hi = min(a, b), max(a, b)
        o, h, l, c = (float(z) for z in self.X[m]); F = self.forward(key[0], m if self.T.on[m] else m + 1)
        if o + h + l + c + F == o + h + l + c + F:
            dl = iv_delta(F, key[1], self.years(key[0], m), a, key[2])[1]; far = [(a + dl * (z - o) + b + dl * (z - c)) / 2 for z in (l, h)]
            lo, hi = lo - REACH[0] * max(lo - min(far), 0) - REACH[1], hi + REACH[0] * max(max(far) - hi, 0) + REACH[1]
        r = (a, max(lo, .05), hi)
        if not (ea or eb): self._r[ck] = r
        return r


def px_of(D):
    if "px" not in D._oc: D._oc["px"] = Px(D)
    return D._oc["px"]


# ------------------------------------------------------------------------------------------------------ what a strategy asked for
def _py(v):
    """a value JSON can keep"""
    if isinstance(v, (np.bool_, bool)): return bool(v)
    if isinstance(v, np.integer): return int(v)
    if isinstance(v, np.floating): return float(v)
    if isinstance(v, (list, tuple)): return [_py(z) for z in v]
    if isinstance(v, dict): return {str(k): _py(z) for k, z in v.items()}
    return v


def _plain(it): return {k: _py(v) for k, v in it.items() if not isinstance(v, np.ndarray)}


def day_ok(D, P):
    d = P["days"]
    if (d == "no_exp" and D.is_exp) or (d == "exp_only" and not D.is_exp) or (d == "no_before_exp" and D.before_exp) or \
            (d == "before_exp_only" and not D.before_exp) or (d == "exp_and_before" and not (D.is_exp or D.before_exp)): return False
    if P["wd_skip"] is not None and D.wd == P["wd_skip"]: return False
    g = abs(D.gap) if D.gap == D.gap else 0.0
    return not ((P["gap_max"] is not None and g > P["gap_max"]) or (P["gap_min"] is not None and g < P["gap_min"]))


def sig_ok(D, P, it):
    m, s = it["m"], it.get("dir", it.get("s", 1))
    if (P["t0"] is not None and m < E.M(P["t0"])) or (P["t1"] is not None and m > E.M(P["t1"])): return False
    if (P["side"] == "call" and s < 0) or (P["side"] == "put" and s > 0): return False
    v = D.vix[m] if 0 <= m < 375 else NAN
    if P["vix_max"] is not None and not v <= P["vix_max"]: return False
    if P["vix_min"] is not None and not v >= P["vix_min"]: return False
    if P["trend"] and s != 0:
        ref = D.open if P["trend"] == "open" else D.PC if P["trend"] == "pc" else D.vwap(m)
        if not s * (D.Cf[m] - ref) > 0: return False
    return True


def slot_of(D, P): return 1 if P["expiry"] == "next" or (P["expiry"] == "next_exp" and D.is_exp) else 0


def strike_of(D, P, s, m, e, it):
    r = P["strike"]
    if r == "sig": return it.get("K")
    atm = D.atm(m)
    if r == "atm": return atm
    if r[:3] in ("itm", "otm"): return atm + s * (-50 if r[:3] == "itm" else 50) * int(r[3:])
    if r[0] == "p": return D.by_premium(s, m, float(r[1:]), e)
    raise KeyError(r)


class Pos:
    """An open position as a strategy's `manage(D, Q, pos, m)` sees it. s: its side, m0: the signal minute (-1 if it was opened on an earlier
    day), days: sessions since it was opened, x: a dict the strategy may keep things in (plain values), legs: dicts (cp 1 call / -1 put, K, exp,
    side 1 bought / -1 sold, lots, in = fill price, open = True while held), ref: NIFTY at the signal."""

    def __init__(self, book, D, p):
        self._b, self._D, self._p = book, D, p; self.s, self.x = p["s"], p["x"]; self.days = held(D, p); self.m0 = p["m"] if p["day"] == D.d else -1
        self.ref = p["it"].get("ref"); self.credit = p["credit"]; self.tag = p["it"].get("tag", "")

    @property
    def legs(self): return [{**x, "open": x.get("out") is None, "e": 0 if x["exp"] == self._D.near else 1} for x in self._p["legs"]]

    def price(self, i, m):
        """leg i's price at the end of minute m"""
        return px_of(self._D).worth(self._p["legs"][i], m + 1)[0]

    def pnl(self, m):
        """points of premium made so far at the end of minute m, all legs together (one lot = x 65 rupees)"""
        return self._b.points(self._D, self._p, m + 1)


def held(D, p):
    """sessions since the position was opened (0 on its own day)"""
    i = E.NIFTY.pos.get(p["day"]); return D.ix - i if i is not None else sum(p["day"] < d <= D.d for d in E.NIFTY.dates)


# ------------------------------------------------------------------------------------------------------ one strategy's book
class Book:
    def __init__(self, mod, state=None, start_t=0.0, cut_t=0.0):
        self.mod, self.P = mod, params(mod); self.Q, self.start_t, self.cut_t = own(mod, self.P), start_t, cut_t
        self.s = state or {"day": "", "done": -1, "over": True, "pos": [], "ord": [], "fate": {}}
        self.closed, self.error, self._it = [], None, {}

    # --- a session -----------------------------------------------------------------------------------------------------
    def work(self, D):
        """every minute of the session not worked through yet"""
        s = self.s
        if s["day"] > D.d or (s["day"] == D.d and s["over"]): return
        if s["day"] != D.d:
            s.update(day=D.d, done=-1, over=False, n=0, nl=0, nw=0, id=0, free=-1, end=False, last="", ord=[], fate={})
        if D.upto > s["done"] and not s["pos"] and not s["ord"] and (s["end"] or (self.P["maxn"] is not None and s["n"] >= int(self.P["maxn"]))): s["done"] = D.upto
        if D.upto > s["done"]:
            by = {}
            try:
                ok = (np.isfinite(D.open) and day_ok(D, self.P))
                for it in (self.mod.signals(D, self.Q) or [] if ok else []):
                    if it["m"] > D.upto: continue
                    by.setdefault(int(it["m"]), []).append(it)
            except Exception as exc:                                          # tried again in the next pass; what is held is still looked after
                if not s["pos"] and not D.closed: raise
                self.error, by = exc, {}
            self._bind(D, by); m = s["done"] + 1; ms = sorted(by)
            while m <= D.upto:
                if not s["pos"] and not s["ord"]:
                    m = next((k for k in ms if k >= m), 10 ** 6)
                    if m > D.upto: break
                self._minute(D, m, by.get(m, ())); m += 1
            s["done"] = D.upto
        if D.closed:
            X = px_of(D)
            for p in s["pos"]:
                for x in p["legs"]:
                    if x.get("out") is None and x.get("why"): self._shut_leg(X, p, x, 375, last=True)
                self._settle(D, p, 374)
            s["pos"] = [p for p in s["pos"] if not p.get("shut")]
            if s["ord"]: self._fate(False, "no quote to trade at"); s["ord"] = []
            s["over"] = True

    def _bind(self, D, by):
        """the exit-signal arrays of positions and orders opened today, from the intents they came from"""
        self._it = {}; n = {}
        for m in sorted(by):
            for it in by[m]:
                k = (m, it.get("s", 0), str(it.get("K")), it.get("tag", ""), str(it.get("legs"))); n[k] = n.get(k, 0) + 1; it["_k"] = repr(k + (n[k],)); self._it[it["_k"]] = it

    def _sig(self, D, p, m):
        if p["day"] != D.d or not self.P["sig_on"]: return False
        it = self._it.get(p["k"]); g = it.get("sig") if it is not None else None
        return g is not None and bool(g[m])

    def _fate(self, taken, why=None, D=None, u=None):
        f = self.s["fate"]
        if u is not None: f.update(n_today=(f.get("n_today") or 0) + 1, last_t=px_of(D).t_of(u), today=True)
        f.update(taken=taken, why=why)

    @property
    def busy(self):
        return any(not p.get("shut") and not p["it"].get("overlap") for p in self.s["pos"]) or \
            any(o["kind"] == "mkt" and not o["it"].get("overlap") for o in self.s["ord"])

    def _minute(self, D, m, ints):
        s, X, u = self.s, px_of(D), m + 1
        for p in s["pos"]:
            self._exits(D, X, p, m); self._settle(D, p, m)
        s["pos"] = [p for p in s["pos"] if not p.get("shut")]
        self._resting(D, X, m)
        if X.t_of(u) >= self.start_t:
            for it in ints: self._take(D, X, it, m)
        self._fills(D, X, u)
        for p in s["pos"]:
            for x in p["legs"]:
                if x.get("out") is not None: continue
                w, est = X.worth(x, u)
                if w == w:
                    x["mark"] = round(w, 2); x["hi"], x["lo"] = max(x["hi"], w), min(x["lo"], w)
                    if not est: x["seen"] = [w, X.forward(x["exp"], u), X.years(x["exp"], u), X.nifty(u)]
            h, l = float(X.X[m, 1]), float(X.X[m, 2])
            if p["u0"] <= m or p["day"] != D.d:
                p["nh"] = max(p["nh"], h) if h == h else p["nh"]; p["nl"] = min(p["nl"], l) if l == l else p["nl"]

    # --- entries -------------------------------------------------------------------------------------------------------
    def _take(self, D, X, it, m):
        """turn an intent into an order"""
        s, P = self.s, self.P; maxn = int(P["maxn"]) if P["maxn"] is not None else 99
        if s["end"] or m >= 374 or s["n"] + sum(o["kind"] == "mkt" for o in s["ord"]) >= maxn or not sig_ok(D, P, it): return
        if self.busy and not it.get("overlap"): return
        if it.get("after") and it["after"] not in s["last"]: return
        if it.get("oco") is not None and it["oco"] in s.get("oco", {}).get(D.d, []): return
        self._fate(False, "waiting for a quote", D, m + 1)
        if X.t_of(m + 1) < self.cut_t: return self._fate(False, "the desk saw it too late")
        if it.get("bstop") is None and (way := int(it.get("dir") or (0 if it.get("legs") else it.get("s", 1)))):      # nothing left to trade for, or wrong before it starts
            c = float(D.Cf[m]); st, tg = (it.get("istop") if P["istop_on"] else None), (it.get("itgt") if P["itgt_on"] and P["rr"] is None else None)
            if st is not None and way * (c - st) <= 0: return self._fate(False, "NIFTY is already past the stop")
            if tg is not None and way * (tg - c) <= 0: return self._fate(False, "NIFTY is already past the target")
        o = {"k": it["_k"], "m": m, "it": _plain(it), "kind": "mkt"}; e = slot_of(D, P); sd = int(it.get("s", 1))
        if it.get("legs"):
            o["legs"] = [{"cp": int(g[0]), "K": int(g[1]), "side": int(g[2]), "exp": D.exp_slot_date[int(g[3]) if len(g) > 3 and g[3] is not None else e],
                          "lots": int(g[4]) if len(g) > 4 else 1} for g in it["legs"]]
        else:
            if P["strike"] == "sig":
                e = int(it["e"]) if it.get("e") is not None else e
            K = strike_of(D, P, sd, m, e, it)
            if K is None: return self._fate(False, "no option at that price")
            o["legs"] = [{"cp": sd, "K": int(K), "side": 1, "exp": D.exp_slot_date[e], "lots": int(it.get("lots", 1))}]
            if ("itgt2" in it or "ptgt2" in it): o["legs"].append(dict(o["legs"][0])); o["legs"][1]["part"] = 2
            if it.get("bstop") is not None:
                tx = E.M(it.get("tx") or P["tx"]); u = E.M(it["until"]) if it.get("until") is not None else tx
                o.update(kind="stop", level=float(it["bstop"]), until=min(u, tx))
        s["ord"].append(o)

    def _fills(self, D, X, u):
        """market orders: all legs at once on the first snapshot that quotes every one of them"""
        s = self.s
        for o in list(s["ord"]):
            if o["kind"] != "mkt": continue
            tx = E.M(o["it"].get("tx") or self.P["tx"])
            if u > o["m"] + WAIT or (u >= tx and not (o["it"].get("carry") or o["it"].get("hold_days"))):
                s["ord"].remove(o); self._fate(False, "no quote to trade at"); continue
            qs = [X.quote(key_of(x), u) for x in o["legs"]]
            if not all(qs): continue
            s["ord"].remove(o)
            if X.t_of(u) < self.cut_t: self._fate(False, "the desk saw it too late"); continue
            self._open(D, X, o, u, [q[1] if x["side"] > 0 else q[0] for x, q in zip(o["legs"], qs)])
        for p in s["pos"]:                                                    # legs a strategy added to a position
            for x in [x for x in p.get("add", [])]:
                q = X.quote(key_of(x), u)
                if q is None and u < x["u"] + WAIT: continue
                p["add"].remove(x)
                if q is None: continue
                x.pop("u"); px = q[1] if x["side"] > 0 else q[0]; p["legs"].append(self._leg(D, X, x, u, px)); p["credit"] -= x["side"] * px * x["lots"]

    def _resting(self, D, X, m):
        """buy orders resting at the exchange above the option's price"""
        s = self.s
        for o in [o for o in s["ord"] if o["kind"] == "stop"]:
            if o not in s["ord"] or m <= o["m"]: continue
            if m >= o["until"]: s["ord"].remove(o); continue
            if self.busy and not o["it"].get("overlap"): s["ord"].remove(o); continue
            x = o["legs"][0]; key = key_of(x); r = X.reach(x, m)
            if r is None or r[2] < o["level"]: continue
            s["ord"].remove(o); q = X.quote(key, m) or X.quote(key, m + 1); gap = max(slip(o["level"]), q[1] - q[0] if q else 0.0)
            self._fate(False, "waiting for a quote", D, m + 1)
            if X.t_of(m + 1) < self.cut_t: self._fate(False, "the desk saw it too late"); continue
            px = round(max(r[0], o["level"]) + gap, 2); p = self._open(D, X, o, m + 1, [px] * len(o["legs"])); w = X.price(key, m + 1)
            for x in p["legs"]:                                               # bought and already back through its stop within the minute
                if x["stop"] and w <= x["stop"]: self._out(D, X, p, x, m + 1, x["stop"] - gap, "stop")
            self._settle(D, p, m)
        s["pos"] = [p for p in s["pos"] if not p.get("shut")]

    def _leg(self, D, X, x, u, px, more=()):
        t = X.t_of(u); same = lambda y: (y["exp"], y["K"], y["cp"], y["side"], y["in_t"]) == (x["exp"], x["K"], x["cp"], x["side"], t)
        dup = sum(same(y) for p in self.s["pos"] + self.closed for y in p["legs"]) + sum(same(y) for y in more)
        return {"dup": dup, "cp": x["cp"], "K": x["K"], "exp": x["exp"], "side": x["side"], "lots": x["lots"], "part": x.get("part", 1), "in": round(px, 2),
                               "in_u": u, "in_t": t, "in_day": D.d, "mark": round(px, 2), "hi": px, "lo": px, "stop": None, "tgt": None}

    def _open(self, D, X, o, u, pxs):
        s, P, it = self.s, self.P, o["it"]; s["id"] += 1; sold = bool(it.get("legs"))
        p = {"id": s["id"], "k": o["k"], "day": D.d, "m": o["m"], "u0": u, "s": int(it.get("dir", it.get("s", 0)) or 0), "it": it, "x": {}, "nh": NAN, "nl": NAN,
             "legs": []}
        for x, px in zip(o["legs"], pxs): p["legs"].append(self._leg(D, X, x, u, px, p["legs"]))
        p["credit"] = -sum(x["side"] * x["in"] * x["lots"] for x in p["legs"]); p["nh"] = p["nl"] = float(it.get("ref") or X.nifty(u))
        for i, x in enumerate(p["legs"]):
            px, sd = x["in"], x["side"]
            if not sold:
                st = [it["pstop"]] if it.get("pstop") is not None else []
                if it.get("pstop_pts") is not None: st = [px - it["pstop_pts"]]
                if it.get("pstop_x") is not None: st = [px * (1 - it["pstop_x"])]
                st = st if P["pstop_on"] else []
                if P["pstop"] is not None: st.append(px * (1 - P["pstop"]))
                x["stop"] = round(max(st), 2) if st else None; t2 = x["part"] == 2; tg = it.get("ptgt2") if t2 else it.get("ptgt")
                if not t2:
                    if it.get("ptgt_pts") is not None: tg = px + it["ptgt_pts"]
                    if it.get("ptgt_x") is not None: tg = px * (1 + it["ptgt_x"])
                tg = tg if P["ptgt_on"] else None
                if P["ptgt"] is not None: tg = min(tg if tg is not None else math.inf, px * (1 + P["ptgt"]))
                x["tgt"] = round(float(tg), 2) if tg is not None else None
                g = it.get("itgt2") if t2 else it.get("itgt")
                if P["rr"] is not None and it.get("istop") is not None: g = it["ref"] + p["s"] * P["rr"] * abs(it["ref"] - it["istop"])
                elif not P["itgt_on"]: g = None
                x["itgt"] = g
            else:
                lo, hi = [], []; ls = P["leg_stop"] if P["leg_stop"] is not None else it.get("leg_stop")
                a = lambda name: it[name][i] if it.get(name) is not None and i < len(it[name]) and it[name][i] is not None else None
                if ls is not None and sd < 0: hi.append(px * (1 + ls))
                if P["pstop_on"] and a("lstops") is not None: (hi if sd < 0 else lo).append(a("lstops"))
                if P["pstop_on"] and a("lstop_pts") is not None: hi.append(px + a("lstop_pts")) if sd < 0 else lo.append(px - a("lstop_pts"))
                x["stop"] = round(min(hi) if sd < 0 else max(lo), 2) if (hi or lo) else None
                if P["ptgt_on"] and a("ltgt_pts") is not None: x["tgt"] = round(max(px + sd * a("ltgt_pts"), .05), 2)
        s["pos"].append(p); s["n"] += 1; self._fate(True)
        g = it.get("oco")                                                     # one position at a time: its alternatives and other waiting orders go
        if g is not None: s.setdefault("oco", {}); s["oco"] = {D.d: s["oco"].get(D.d, []) + [g]}
        s["ord"] = [q for q in s["ord"] if (g is None or q["it"].get("oco") != g) and (q["it"].get("overlap") or it.get("overlap"))]
        return p

    # --- exits ---------------------------------------------------------------------------------------------------------
    def points(self, D, p, u):
        """points of premium made so far, all legs (closed ones at their exit), at snapshot u"""
        X, tot = px_of(D), 0.0
        for x in p["legs"]:
            w = x["out"] if x.get("out") is not None else X.worth(x, u)[0]
            tot += x["side"] * ((w if w == w else x["mark"]) - x["in"]) * x["lots"]
        return tot

    def _stop_now(self, p, x):
        """the leg's stop, with the trailing and break-even rules on its best price at the minutes' ends before this one -> (level, moved)"""
        st, P, it, px = x["stop"], self.P, p["it"], x["in"]
        if x["side"] < 0 or it.get("legs"): return st, False
        b = x["hi"]; c = [st] if st is not None else []; tr = P["trail"] if P["trail"] is not None else it.get("trail_x")
        if P["be"] is not None and b >= px * (1 + P["be"]): c.append(px)
        if tr is not None and b >= px * (1 + tr[0]): c.append(b * (1 - tr[1]))
        if P["trail"] is None and it.get("trail_pts") is not None and b >= px + it["trail_pts"][0]: c.append(b - it["trail_pts"][1])
        if not c: return None, False
        return round(max(c), 2), st is None or max(c) > st + 1e-9

    def _exits(self, D, X, p, m):
        P, it, s, u = self.P, p["it"], p["s"], m + 1; today = p["day"] == D.d; legs = [x for x in p["legs"] if x.get("out") is None]
        for x in legs:                                                        # expired while nothing was recorded: worth what NIFTY made it
            if x["exp"] < D.d:
                i = E.NIFTY.pos.get(x["exp"]); c = float(E.NIFTY.daily_all()[i, 3]) if i is not None else NAN
                self._out(D, X, p, x, 0, max(x["cp"] * (c - x["K"]), 0.0) if c == c else x["mark"], "expired", True)
        legs = [x for x in legs if x.get("out") is None]
        if not legs: return
        n = held(D, p); later = bool(it.get("hold_days")) and not today
        if not (today and p["u0"] > m):
            h, l, c = (float(z) for z in X.X[m, 1:]); wait = [x for x in legs if not x.get("why")]
            def touched(x, what, lv, sd):                                     # a level of the option's own price in this minute
                r = X.reach(x, m)
                if r is None or (x["in_day"] == D.d and x["in_u"] > m): return
                q = X.quote(key_of(x), m) or X.quote(key_of(x), u); gap = max(slip(r[0]), q[1] - q[0] if q else 0.0); est = not (X.on_grid(key_of(x), m) or X.on_grid(key_of(x), u))
                if what != "target":
                    if (r[1] <= lv if sd > 0 else r[2] >= lv): self._out(D, X, p, x, u, (min(r[0], lv) if sd > 0 else max(r[0], lv)) - sd * gap, what, est)
                elif (r[2] >= lv + .05 if sd > 0 else r[1] <= lv - .05): self._out(D, X, p, x, u, max(r[0], lv) if sd > 0 else min(r[0], lv), what, est)
            for x in wait:
                lv, moved = self._stop_now(p, x)
                if lv is not None: touched(x, "trailing stop" if moved else "stop", lv, x["side"])
            if it.get("all_out") and any(x.get("out") is not None for x in wait): self._due(p, "a leg was stopped", u)
            lv = it.get("istop") if P["istop_on"] else None; ref = it.get("ref")
            if s and lv is not None:
                best = p["nh"] if s > 0 else p["nl"]; why = "NIFTY stop"
                if it.get("ibe") is not None and ref is not None and s * (best - ref) >= it["ibe"] * abs(ref - lv): lv = max(lv, ref) if s > 0 else min(lv, ref); why = "NIFTY back at the entry"
                if it.get("itrail") is not None and ref is not None and s * (best - ref) >= it["itrail"][0]:
                    t = best - s * it["itrail"][1]
                    if s * (t - lv) > 0: lv, why = t, "NIFTY trailing stop"
                if (l <= lv if s > 0 else h >= lv): self._due(p, why, u)
            if not later:
                for x in wait:
                    if x["tgt"] is not None and x.get("out") is None and not x.get("why"): touched(x, "target", x["tgt"], x["side"])
                    g = x.get("itgt") if not it.get("legs") else (it.get("itgt") if P["itgt_on"] else None)
                    if s and g is not None and x.get("out") is None and not x.get("why") and (h >= g if s > 0 else l <= g): x.update(why="NIFTY target", due=u)
            if it.get("legs") and any(x.get("out") is None and not x.get("why") for x in p["legs"]):
                base = abs(p["credit"]) or 1.0; v = self.points(D, p, u); cs = P["comb_stop"] if P["comb_stop"] is not None else it.get("comb_stop")
                ct = P["comb_tgt"] if P["comb_tgt"] is not None else it.get("comb_tgt"); a, b = it.get("cstop_pts"), it.get("ctgt_pts")
                if (cs is not None and v <= -cs * base) or (a is not None and v <= -a): self._due(p, "position stop", u)
                elif (ct is not None and v >= ct * base) or (b is not None and v >= b): self._due(p, "position target", u)
            if self._sig(D, p, m): self._due(p, "signal", u)
            if getattr(self.mod, "manage", None) and any(x.get("out") is None and not x.get("why") for x in p["legs"]):
                r = self.mod.manage(D, self.Q, Pos(self, D, p), m); p["x"] = _py(p["x"])
                if isinstance(r, str): self._due(p, r, u)
                for act in (r or []) if not isinstance(r, str) else []:
                    if act[0] == "close": p["legs"][act[1]].setdefault("why", act[2] if len(act) > 2 else "closed by the rule"); p["legs"][act[1]].setdefault("due", u)
                    elif act[0] == "open":
                        cp, K, sd, e, lots = (list(act[1:]) + [None, None])[:5]
                        p.setdefault("add", []).append({"cp": int(cp), "K": int(K), "side": int(sd), "exp": D.exp_slot_date[int(e or 0)], "lots": int(lots or 1), "u": u})
        # the time exit
        tx = E.M(it.get("tx") or P["tx"]); first = min(x["exp"] for x in legs); end = None
        if it.get("carry") is not None or it.get("hold_days"):
            N = it.get("hold_days") or it["carry"]; xn = E.M(it.get("x_next") or ("09:25" if it.get("hold_days") else "15:15"))
            if N != "expiry" and n >= int(N): end = xn if n == int(N) else 0
            elif first <= D.d: end = xn if N == "expiry" else tx if not it.get("hold_days") else 374
        elif not today: end = 0
        else: end = tx if P["hold"] is None else min(tx, p["u0"] + int(P["hold"]))
        if it.get("hold_min") and today: end = min(end if end is not None else 10 ** 6, p["u0"] + int(it["hold_min"]))
        if end is not None and u >= end: self._due(p, "time", u)
        for x in p["legs"]:
            if x.get("out") is None and x.get("why"): self._shut_leg(X, p, x, u)

    def _due(self, p, why, u):
        p.pop("add", None)                                                    # the whole position closes: a leg not bought yet is not wanted any more
        for x in p["legs"]:
            if x.get("out") is None and not x.get("why"): x.update(why=why, due=u)

    def _shut_leg(self, X, p, x, u, last=False):
        """close a leg at the quote of snapshot u, or of the first after it that has one"""
        px, est = X.value(x, u)
        if px != px:
            if not (last or u - x["due"] >= WAIT - 1): return
            w = X.worth(x, u)[0]; px, est = max(w - x["side"] * slip(w), 0.0) if w == w else x["mark"], True
        self._out(X.D, X, p, x, u, px, x["why"], est)

    def _out(self, D, X, p, x, u, px, why, est=False):
        x.update(out=round(max(px, 0.0), 2), out_u=u, out_t=X.t_of(u), out_day=D.d, why=why + (" (price estimated)" if est else "")); x.pop("due", None)

    def _settle(self, D, p, m):
        """a position whose legs are all out"""
        if p.get("shut") or any(x.get("out") is None for x in p["legs"]) or p.get("add"): return
        p["shut"] = True; self.closed.append(p); s, it = self.s, p["it"]; s["free"] = m
        net = sum(a - b for a, b in (money(x) for x in p["legs"])); why = p["legs"][-1]["why"]; s["last"] = why + (" win" if net > 0 else " loss")
        s["nl"] += net < 0; s["nw"] += net > 0
        if (it.get("end_on_tgt") and "target" in why) or (it.get("max_losses") and s["nl"] >= it["max_losses"]) or (it.get("max_wins") and s["nw"] >= it["max_wins"]): s["end"] = True

    # --- the ledger ------------------------------------------------------------------------------------------------------
    def docs(self, acct, market):
        """ledger documents, one a leg: the open ones and those closed since the last save. margin_inr is the money a leg blocks: the premium
        paid, or with a sold leg what the whole position blocks (`margin`), carried by its first open leg."""
        out = []
        for p in self.closed + self.s["pos"]:
            sold = any(x["side"] < 0 for x in p["legs"]); mg = margin(p) if sold else 0.0; held_ = [x for x in p["legs"] if x.get("out") is None] or p["legs"]
            for i, x in enumerate(p["legs"], 1):
                is_open, sd = x.get("out") is None, x["side"]; q = LOT * x["lots"]; end = x["mark"] if is_open else x["out"]; gross, fee = money(x, end)
                stop = x["stop"]; unit = x["in"] if sd > 0 else (abs(stop - x["in"]) if stop and stop != x["in"] else 2.0 * x["in"]); unit = round(max(unit, .05), 4)
                sym = f"NIFTY {datetime.strptime(x['exp'], '%Y-%m-%d').strftime('%d%b%y').upper()} {int(x['K'])} {'CE' if x['cp'] > 0 else 'PE'}"
                say = p["it"].get("say") or p["it"].get("tag") or self.mod.NAME; extra = " · second half" if x["part"] == 2 else f" · leg {i} of {len(p['legs'])}" if len(p["legs"]) > 1 and p["it"].get("legs") else ""
                out.append({"_id": f"{acct}|{market}|{sym}|{x['in_t']}|{sd}" + (f"|{x['dup'] + 1}" if x["dup"] else ""), "acct": acct, "book": f"{acct}|{market}", "mkt": market, "sym": sym, "variant": "V0",
                            "side": sd, "date": x["in_day"], "entry_t": int(x["in_t"]), "setup": str(say)[:140] + extra, "exit_t": None if is_open else int(x["out_t"]),
                            "exit_date": self.s["day"] if is_open else x["out_day"], "entry": x["in"], "stop": x["stop"], "target": x["tgt"], "exit": round(end, 2),
                            "reason": "open" if is_open else x["why"], "unit": unit, "fixed_qty": q, "r_net": (gross - fee) / unit / q, "r_gross": gross / unit / q,
                            "cost_r": fee / unit / q, "open": is_open, "last": x["mark"], "rank": None, "margin_inr": round((mg if x is held_[0] else 0.0) if sold else x["in"] * q, 2)})
        return out

    def signal(self, today):
        f = self.s["fate"] if self.s["day"] == today else {}
        return {"n_today": f.get("n_today") or 0, "last_t": f.get("last_t"), "today": bool(f), "taken": f.get("taken"), "why": f.get("why")}


def margin(p):
    """about what a broker blocks for a position with sold legs, in rupees: the most its open legs can lose at the expiry, with NIFTY up to 12% away
    (a legs' expiry counts as the same day), and at least the premium paid"""
    L = [x for x in p["legs"] if x.get("out") is None] or p["legs"]; S0 = float(p["it"].get("ref") or np.mean([x["K"] for x in L]))
    grid = sorted({float(x["K"]) for x in L} | {.88 * S0, 1.12 * S0}); val = lambda x, S: max(x["cp"] * (S - x["K"]), 0.0)
    loss = max(-sum(x["side"] * (val(x, S) - x["in"]) * x["lots"] for x in L) for S in grid); return LOT * max(loss, sum(x["side"] * x["in"] * x["lots"] for x in L), 0.0)


def money(x, end=None):
    """(rupees before charges, charges) of a leg"""
    end = x["out"] if end is None else end; n, sd = LOT * x["lots"], x["side"]
    return sd * (end - x["in"]) * n, fees((x["in"] if sd > 0 else end) * n, (end if sd > 0 else x["in"]) * n)
