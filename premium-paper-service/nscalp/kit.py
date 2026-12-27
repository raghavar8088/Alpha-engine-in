"""Toolkit for writing the strategies of the new NIFTY videos compactly. Each strategy file s*.py registers its strategies:

    @strat("R1-046", "10:00 candle break", "buy", P=dict(...), notes="...")
    def _(D, Q): ... return [intent, ...]

Times in Q are 'HH:MM' strings; T(x) turns them into minutes from 09:15. All helpers look only at prices up to the
minute they are asked about, except where the name says 'day' (whole-day values are never used for a signal)."""
import math
import sys

import numpy as np

from nscalp import eng as E

M, hm = E.M, E.hm
NAN = float("nan")
REG = {}


class Strat:
    def __init__(self, sid, name, kind, P, fn, notes="", src="", manage=None, filled=""):
        self.ID, self.NAME, self.KIND, self.P, self.signals, self.NOTES, self.SRC, self.manage = sid, name, kind, P, fn, notes, src, manage
        self.FILLED = filled


def strat(sid, name, kind="buy", P=None, GRID=None, fixed=(), notes="", manage=None, filled=""):
    """kind: buy | sell | hedged. notes: the rule as it is played here; filled: what the video leaves open and what was put there.
    manage(D, Q, pos, m): called at the end of every minute while the position is open. (GRID and fixed belong to the study, not used here.)"""
    def deco(fn):
        if sid in REG: raise ValueError(f"{sid} is there twice")
        REG[sid] = Strat(sid, name, kind, dict(P or {}), fn, notes, fn.__module__, manage, filled)
        return fn
    return deco


SKIPPED = {}


def skip(sid, why):
    """a strategy of the cards that is not traded, and why"""
    SKIPPED[sid] = why


ALIAS = {}


def same(sid, other, name="", notes="", filled="", P=None):
    """strategy sid plays exactly the rule of `other` (P changes keys); it is made by resolve(), once every file is loaded"""
    if sid in REG or sid in ALIAS: raise ValueError(f"{sid} is there twice")
    ALIAS[sid] = (other, name, notes, filled, dict(P or {}), sys._getframe(1).f_globals["__name__"])


def resolve():
    """-> the ids whose `other` is not there"""
    left = dict(ALIAS)
    while True:
        ok = [k for k, v in left.items() if v[0] in REG]
        if not ok: return left
        for k in ok:
            other, name, notes, filled, P, src = left.pop(k); b = REG[other]
            if k not in REG: REG[k] = Strat(k, name or b.NAME, b.KIND, {**b.P, **P}, b.signals, notes, src, b.manage, filled)


def T(t):
    return M(t)


# --------------------------------------------------------------------------------------------- building intents
def I(D, s, m, stop=None, rr=None, pts=None, tgt=None, ref=None, **kw):
    """an index-level intent at minute m. stop / tgt: NIFTY levels; rr: target = ref +- rr x |ref - stop|; pts: target
    = ref +- pts. ref = NIFTY's close at m unless given (e.g. a breakout level)."""
    m = int(m); r = float(D.Cf[m] if ref is None else ref)
    it = {"s": int(s), "m": m, "ref": r}
    if stop is not None and np.isfinite(stop): it["istop"] = float(stop)
    if tgt is not None and np.isfinite(tgt): it["itgt"] = float(tgt)
    elif pts is not None: it["itgt"] = float(r + s * pts)
    elif rr is not None and stop is not None and np.isfinite(stop): it["itgt"] = float(r + s * rr * abs(r - stop))
    it.update(kw); return it


def stop_pts(D, s, m, pts):
    return float(D.Cf[m] - s * pts)


# ------------------------------------------------------------------------------------------------ NIFTY minutes
def hl(D, a, b):
    """NIFTY's high and low over minutes [a, b) (a, b: 'HH:MM' or ints) -> (hi, lo), NaN if no prints"""
    a, b = M(a), M(b); h, l = D.H[a:b], D.L[a:b]
    if not np.isfinite(h).any(): return NAN, NAN
    return float(np.nanmax(h)), float(np.nanmin(l))


def candle(D, t, tf):
    """the tf-minute NIFTY candle that STARTS at t (aligned to 09:15) -> dict o h l c a e j, or None"""
    B = D.bars(tf); a = M(t); j = a // tf
    if a % tf or j >= B.n or not np.isfinite(B.c[j]): return None
    return {"o": float(B.o[j]), "h": float(B.h[j]), "l": float(B.l[j]), "c": float(B.c[j]), "a": int(B.a[j]), "e": int(B.e[j]), "j": j}


def green(B, j): return B.c[j] > B.o[j]
def red(B, j): return B.c[j] < B.o[j]
def body(B, j): return abs(B.c[j] - B.o[j])
def rng(B, j): return B.h[j] - B.l[j]


def first_break(D, hi, lo, m0, m1, tf=1, mode="close", buf=0.0, side=0):
    """the first break of [lo, hi] after minute m0 (signal minutes m0..m1): mode 'close' = a tf-minute candle closes beyond,
    'touch' = a 1-minute high / low trades beyond. side 1 / -1 = only that side. -> (s, m) or None"""
    m0, m1 = M(m0), M(m1)
    if not (np.isfinite(hi) and np.isfinite(lo)): return None
    if mode == "touch":
        for m in range(m0, min(m1, 374) + 1):
            up = D.H[m] > hi + buf if side >= 0 else False; dn = D.L[m] < lo - buf if side <= 0 else False
            if up and dn: return (1 if D.C[m] >= D.O[m] else -1), m
            if up: return 1, m
            if dn: return -1, m
        return None
    B = D.bars(tf)
    for j in range(B.n):
        e = int(B.e[j])
        if e < m0 or not np.isfinite(B.c[j]): continue
        if e > m1: break
        if side >= 0 and B.c[j] > hi + buf: return 1, e
        if side <= 0 and B.c[j] < lo - buf: return -1, e
    return None


def scan(D, tf, up, dn, t0="09:15", t1="15:14", edge=True):
    """candles whose condition is true: up / dn are bool arrays over today's tf candles. edge=True keeps only the candle
    where the condition turns true. -> list of (s, j, m)"""
    B = D.bars(tf); a, b = M(t0), M(t1); out = []; pu = pd = False
    up = np.asarray(up, bool); dn = np.asarray(dn, bool)
    for j in range(B.n):
        if not np.isfinite(B.c[j]): continue
        u, d = bool(up[j]), bool(dn[j]); e = int(B.e[j])
        if a <= e <= b:
            if u and (not edge or not pu): out.append((1, j, e))
            if d and (not edge or not pd): out.append((-1, j, e))
        pu, pd = u, d
    return out


def sig_from(D, tf, mask):
    """an exit-signal array [375] from a bool mask over today's tf candles (True at each candle's last minute)"""
    B = D.bars(tf); s = np.zeros(375, bool); mask = np.asarray(mask, bool)
    for j in range(B.n):
        if mask[j] and np.isfinite(B.c[j]): s[int(B.e[j])] = True
    return s


def sig_min(mask375):
    return np.asarray(mask375, bool)


def swing_low(B, j, n):
    lo = B.l[max(0, j - n + 1): j + 1]; return float(np.nanmin(lo)) if np.isfinite(lo).any() else NAN


def swing_high(B, j, n):
    hi = B.h[max(0, j - n + 1): j + 1]; return float(np.nanmax(hi)) if np.isfinite(hi).any() else NAN


def pivots(D, kind="classic"):
    """from yesterday's high / low / close: dict P BC TC R1 R2 R3 S1 S2 S3 (classic + CPR) or camarilla R1..R4 S1..S4"""
    H, L, C = D.PH, D.PL, D.PC; P = (H + L + C) / 3
    if kind == "camarilla":
        r = H - L; return {"R1": C + r * 1.1 / 12, "R2": C + r * 1.1 / 6, "R3": C + r * 1.1 / 4, "R4": C + r * 1.1 / 2,
                           "S1": C - r * 1.1 / 12, "S2": C - r * 1.1 / 6, "S3": C - r * 1.1 / 4, "S4": C - r * 1.1 / 2, "P": P}
    if kind == "fib":
        r = H - L; return {"P": P, "R1": P + .382 * r, "R2": P + .618 * r, "R3": P + r, "S1": P - .382 * r, "S2": P - .618 * r, "S3": P - r}
    BC = (H + L) / 2; TC = 2 * P - BC
    return {"P": P, "BC": min(BC, TC), "TC": max(BC, TC), "R1": 2 * P - L, "S1": 2 * P - H, "R2": P + (H - L), "S2": P - (H - L),
            "R3": H + 2 * (P - L), "S3": L - 2 * (H - P)}


def vwap_arr(D):
    """the day's average NIFTY price up to each minute (equal weight: NIFTY has no volume) [375]"""
    tp = (D.H + D.L + D.C) / 3; ok = np.isfinite(tp)
    cs = np.cumsum(np.where(ok, tp, 0)); n = np.cumsum(ok)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.where(n > 0, cs / np.maximum(n, 1), np.nan)
    return v


def vwap_bars(D, tf):
    v = vwap_arr(D); B = D.bars(tf); return v[B.e]


# -------------------------------------------------------------------------------------------------- options
def opt_bars(o, tf, upto=None):
    """an option's tf-minute candles for today -> dict o h l c v e n (arrays over the day's candles)"""
    if tf == 1:
        return {"o": np.where(np.isfinite(o["o"]), o["o"], o["c"]).astype(float), "h": np.asarray(o["h"], float), "l": np.asarray(o["l"], float),
                "c": np.asarray(o["c"], float), "v": np.nan_to_num(np.asarray(o["v"], float)), "e": np.arange(375), "n": 375}
    nb = -(-375 // tf); pad = nb * tf - 375
    rs = lambda a: np.concatenate([np.asarray(a, float), np.full(pad, np.nan)]).reshape(nb, tf)
    O, H, L, C, V = rs(o["o"]), rs(o["h"]), rs(o["l"]), rs(o["c"]), rs(o["v"]); ok = np.isfinite(C); anyok = ok.any(1)
    first = np.argmax(ok, 1); last = tf - 1 - np.argmax(ok[:, ::-1], 1); r = np.arange(nb)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        Oo = O[r, first]; Oo = np.where(np.isfinite(Oo), Oo, C[r, first]); Oo = np.where(anyok, Oo, np.nan)
        out = {"o": Oo, "h": np.where(anyok, np.nanmax(H, 1), np.nan), "l": np.where(anyok, np.nanmin(L, 1), np.nan), "c": np.where(anyok, C[r, last], np.nan),
               "v": np.nansum(V, 1), "e": np.minimum(np.arange(nb) * tf + tf - 1, 374), "n": nb}
    return out


def opt_vwap(o):
    """the option's own VWAP through the day [375] (it has volume)"""
    tp = (np.nan_to_num(o["h"]) + np.nan_to_num(o["l"]) + np.nan_to_num(o["c"])) / 3; v = np.nan_to_num(o["v"])
    cv = np.cumsum(v); with_ = np.cumsum(tp * v)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(cv > 0, with_ / np.maximum(cv, 1e-9), np.nan)


def buy_stop_intent(s, m, K, e, level, until, stop=None, tgt=None, **kw):
    it = {"s": int(s), "m": int(m), "K": int(K), "e": int(e), "bstop": float(level), "until": until}
    if stop is not None and np.isfinite(stop): it["pstop"] = float(stop)
    if tgt is not None and np.isfinite(tgt): it["ptgt"] = float(tgt)
    it.update(kw); return it


def opt_intent(s, m, K, e=0, stop=None, tgt=None, **kw):
    """buy contract K at the first trade after minute m (market order)"""
    it = {"s": int(s), "m": int(m), "K": int(K), "e": int(e)}
    if stop is not None and np.isfinite(stop): it["pstop"] = float(stop)
    if tgt is not None and np.isfinite(tgt): it["ptgt"] = float(tgt)
    it.update(kw); return it


def legs_intent(m, legs, **kw):
    """legs: (cp, K, side) or (cp, K, side, expiry slot) - side +1 buy, -1 sell"""
    it = {"s": 0, "m": int(m), "legs": [tuple(int(x) for x in lg) for lg in legs]}; it.update(kw); return it


def atm_at(D, m):
    return D.atm(M(m))


def strike_round(x, step=50):
    return int(math.floor(x / step + .5)) * step


def touch_after(D, level, s, m0, m1):
    """first minute in (m0, m1] where NIFTY trades beyond level (s=1 above, -1 below) -> minute or None"""
    m0, m1 = M(m0), min(M(m1), 374)
    if not np.isfinite(level): return None
    for m in range(m0 + 1, m1 + 1):
        if s > 0 and D.H[m] > level: return m
        if s < 0 and D.L[m] < level: return m
    return None


def close_beyond(D, level, s):
    """exit array [375]: True on a 1-minute NIFTY close beyond `level` against a trade of side s"""
    with np.errstate(invalid="ignore"):
        return (D.C < level) if s > 0 else (D.C > level)


def touch_beyond(D, level, s):
    with np.errstate(invalid="ignore"):
        return (D.L < level) if s > 0 else (D.H > level)


def range_rank(D, a, b, n=20):
    """today's NIFTY range over [a, b) against the same window on the n days before: the share of those days with a
    smaller range (0..1). Uses only past days plus today's window, so call it after b."""
    a, b = M(a), M(b); h, l = hl(D, a, b); r = h - l; past = []
    for k in range(1, n + 1):
        X = D.prev_minutes(k)
        if np.isfinite(X[a:b, 1]).any(): past.append(np.nanmax(X[a:b, 1]) - np.nanmin(X[a:b, 2]))
    return float(np.mean([p < r for p in past])) if past else NAN


def opt_hist_bars(D, s, K, e, tf, ndays=1):
    """the contract's tf-minute candles of the previous ndays (same expiry) followed by today's, for indicator warm-up
    -> (closes, highs, lows, opens, n_today): today's candles are the LAST n_today entries"""
    parts = []
    for k in range(ndays, 0, -1):
        p = D.opt_prev(s, K, e, k)
        if p is not None: parts.append(opt_bars(p, tf))
    o = D.opt(s, K, e)
    if o is None: return None
    t = opt_bars(o, tf); parts.append(t)
    cat = lambda f: np.concatenate([x[f] for x in parts])
    return cat("c"), cat("h"), cat("l"), cat("o"), t["n"]


def ha_bars(o, h, l, c):
    return E.heikin(np.asarray(o, float), np.asarray(h, float), np.asarray(l, float), np.asarray(c, float))


_DCACHE = {}
E._ON_SETUP.append(_DCACHE.clear)


def daily_ind(D, name, n, k=1):
    """an indicator on DAILY NIFTY closes, its value k days back (k=1: yesterday's close): ema, sma, rsi"""
    key = (name, n)
    if key not in _DCACHE:
        c = E.daily_all()[:, 3]; _DCACHE[key] = {"ema": E.ema, "sma": E.sma, "rsi": E.rsi}[name](c, n)
    return float(_DCACHE[key][D.ix - k])


def daily_candle(D, k=1):
    o, h, l, c = D.daily(k); return {"o": o, "h": h, "l": l, "c": c}


def prev_close_at(D, minute="15:15"):
    """yesterday's NIFTY price at a clock minute (its last close at or before it)"""
    X = D.prev_minutes(1); m = M(minute); c = X[: m + 1, 3]; ok = np.flatnonzero(np.isfinite(c)); return float(c[ok[-1]]) if len(ok) else NAN


def oi_sum(D, m, center, width, e=0):
    """(call OI, put OI) summed over strikes center-50*width .. center+50*width at minute m (last print at or before)"""
    co = po = 0.0
    for K in range(int(center - 50 * width), int(center + 50 * width) + 1, 50):
        c, p = D.opt(1, K, e), D.opt(-1, K, e)
        if c is not None:
            v = E.last_val(c["oi"], m); co += v if np.isfinite(v) else 0.0
        if p is not None:
            v = E.last_val(p["oi"], m); po += v if np.isfinite(v) else 0.0
    return co, po


def first_oi(o, m=374):
    """the contract's first open-interest print of the day, at or before minute m"""
    v = np.asarray(o["oi"][: m + 1], float); ok = np.flatnonzero(np.isfinite(v)); return float(v[ok[0]]) if len(ok) else NAN


def oi_change(D, m, center, width, e=0):
    """change in call and put OI from each strike's first print of the day to minute m, summed over center +- width strikes"""
    dc = dp = 0.0
    for K in range(int(center - 50 * width), int(center + 50 * width) + 1, 50):
        for s in (1, -1):
            o = D.opt(s, K, e)
            if o is None: continue
            a, b = first_oi(o, m), E.last_val(o["oi"], m)
            if np.isfinite(a) and np.isfinite(b):
                if s > 0: dc += b - a
                else: dp += b - a
    return dc, dp


# ---------------------------------------------------------------------------------------------- option greeks
_ncdf, years_left, bs_price, implied_vol, fresh = E._ncdf, E.years_left, E.bs_price, E.implied_vol, E.fresh


def opt_delta(D, cp, K, m, e=0, r=0.065):
    """Black-Scholes delta of the option from its own last price at minute m (implied volatility from that price)"""
    o = D.opt(cp, K, e)
    if o is None: return NAN
    p = float(o["cf"][m]); S = float(D.Cf[m]); T = years_left(D, m, e); v = implied_vol(p, S, K, T, cp, r)
    if not np.isfinite(v): return NAN
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T))
    return _ncdf(d1) if cp > 0 else _ncdf(d1) - 1


def by_delta(D, cp, m, target, e=0, otm_only=True):
    """the strike whose |delta| is nearest target at minute m (out-of-the-money strikes only by default)"""
    atm = D.atm(m); best = None
    for K in D.strikes():
        if otm_only and cp * (K - atm) < 0: continue
        o = D.opt(cp, K, e)
        if o is None or not fresh(o, m): continue
        d = opt_delta(D, cp, K, m, e)
        if not np.isfinite(d): continue
        if best is None or abs(abs(d) - target) < best[0]: best = (abs(abs(d) - target), K)
    return None if best is None else best[1]


def vol_profile(o, a, b, va=0.70, step=0.5):
    """an option's volume profile over minutes [a, b): each minute's volume spread evenly over its high-low range.
    -> (POC, VAH, VAL) or None"""
    H, L, V = np.asarray(o["h"][a:b], float), np.asarray(o["l"][a:b], float), np.nan_to_num(np.asarray(o["v"][a:b], float))
    ok = np.isfinite(H) & np.isfinite(L) & (V > 0)
    if ok.sum() < 3: return None
    lo, hi = float(np.min(L[ok])), float(np.max(H[ok])); n = max(int((hi - lo) / step) + 1, 1); prof = np.zeros(n)
    for h, l, v in zip(H[ok], L[ok], V[ok]):
        i0, i1 = int((l - lo) / step), int((h - lo) / step); prof[i0: i1 + 1] += v / (i1 - i0 + 1)
    poc = int(np.argmax(prof)); tot = prof.sum(); i0 = i1 = poc; acc = prof[poc]
    while acc < va * tot and (i0 > 0 or i1 < n - 1):
        up = prof[i1 + 1] if i1 < n - 1 else -1; dn = prof[i0 - 1] if i0 > 0 else -1
        if up >= dn: i1 += 1; acc += up
        else: i0 -= 1; acc += dn
    return lo + poc * step, lo + i1 * step + step, lo + i0 * step
