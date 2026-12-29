"""All strategies in one registry: the 128 bitcoin strategies of the earlier study and ten simple ones; orders, trades, versions."""
import strat_a, strat_e, simple
from base import *
import lib
for _k in sorted(list(REG)): REG.move_to_end(_k)
MK = set(MD) | {"sess", "wk", "trend", "vol", "rk"}           # changed without new orders
def okey(p): return tuple(sorted((k, v) for k, v in p.items() if k not in MK))
def prepare(D, r):
    """Fills of every order on its own, sorted by time, and the candle-close flags inside each hour."""
    if "sim" in r or "tr" in r: return r
    od = r["od"]; tr, fp = triggers(D.o, D.h, D.l, D.BH, D.BL, od); k = np.flatnonzero(tr >= 0); k = k[np.argsort(tr[k], kind="stable")]
    r["od"], r["tr"], r["fp"] = od[k], tr[k], fp[k]; tf, off = r.setdefault("tf", 1), r.setdefault("off", 0)
    for a, z in (("xl", E0b), ("xs", E0b), ("tl", E0f), ("ts", E0f)): r.setdefault(a, z)
    whole = max(len(r["xl"]), len(r["tl"])) == 0 or (tf % 60 == 0 and off % 60 == 0); nh = len(D.BH)
    r["i"] = (E0f, E0f, E0f, E0f) if whole else (inside(r["xl"].astype(np.float64), tf, off, nh, 0), inside(r["xs"].astype(np.float64), tf, off, nh, 0), inside(r["tl"].astype(np.float64), tf, off, nh, 1), inside(r["ts"].astype(np.float64), tf, off, nh, 2))
    return r
def orders(D, S, p): q = dict(p); q["dirn"] = 0; return prepare(D, S["fn"](D, q))
def vec(p): return np.array([float(p.get(x, d)) for x, d in MD.items()])
def trades(D, S, p, w0, w1, r=None):
    r = r or orders(D, S, p)
    if "sim" in r: return special(D, r, p, w0, w1)
    ix = np.arange(np.searchsorted(r["tr"], w0), np.searchsorted(r["tr"], w1)); gL, gS = gate(D, p.get("sess", 0), p.get("wk", 0), p.get("trend", 0), p.get("vol", 0))
    return simulate(D.o, D.h, D.l, D.c, D.F, D.BH, D.BL, r["od"], r["tr"], r["fp"], ix, w0, w1, r["tf"], r["off"], r["xl"], r["xs"], r["tl"], r["ts"], *r["i"], vec(p), gL, gS, np.empty((len(ix) + 1, TC)))
def special(D, r, p, w0, w1):
    q = dict(p); q["boost"] = 1.0                                  # no leverage: never more than the account
    T = r["sim"](D, q, w0, w1); U = np.full((len(T), TC), nan); U[:, :9] = T[:, :9]; U[:, 9] = -1; U[:, 10] = 0; U[:, 12] = T[:, 9] if T.shape[1] > 9 else nan; U[:, 15] = 0; return U
def same(a, b): return (a == b) or (isinstance(a, float) and isinstance(b, float) and a != a and b != b)
